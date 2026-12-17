"""The season plan without AI: the hours of focused work of every week, given to the goals.

Difficulty sets the hours of a work day and the rest days. Every week, from today on:
1. challenges with hours (training, routines) get at most half of the week's hours: those already running first,
   then new ones in priority order if their weekly hours fit;
2. the rest goes to the planned goals: P1 before P2 before P3, at equal priority the nearest deadline first; a goal
   waits for the goals it depends on and never takes more than its weekly maximum; one goal takes at most half of
   these hours while others are waiting, then the hours left go to whoever still has work.
A goal the user placed on the roadmap (end_by) comes before all this: its hours are spread evenly between its two dates,
whatever the priorities, the weekly maximum and the hours of a day; the others get what is left.

spread() turns the hours of a week into daily tasks, in whole hours.
"""
import calendar
import math
from datetime import date, timedelta

MODES = {
    "wanderer": {"name": "Steady", "rank": "Calm pace", "tasks": (2, 3), "hours": 2.0, "rest": (5, 6),
                 "desc": "Light days with room to breathe. Goals arrive on a calm, sustainable schedule."},
    "hunter": {"name": "Intense", "rank": "Full days", "tasks": (4, 5), "hours": 4.0, "rest": (6,),
               "desc": "Full, focused days. Every goal lands weeks earlier, evenings stay yours."},
    "brutal": {"name": "Brutal", "rank": "No mercy", "tasks": (6, 8), "hours": 6.0, "rest": (),
               "desc": "Every day packed to the limit. The fastest route to every goal, with no slack."},
}
PRIO = {"P1": 0, "P2": 1, "P3": 2}
EPS = 0.01


def mode(mode_id: str | None) -> dict:
    return MODES.get(mode_id or "", MODES["hunter"])


def week_hours(mode_id: str) -> float:
    m = mode(mode_id)
    return m["hours"] * (7 - len(m["rest"]))


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def sunday(d: date) -> date:
    return monday(d) + timedelta(days=6)


def season_end(year: int) -> date:
    return date(year, 12, calendar.monthrange(year, 12)[1])


def _work_days(a: date, b: date, rest: tuple) -> int:
    return sum(1 for i in range((b - a).days + 1) if (a + timedelta(days=i)).weekday() not in rest)


def pack(goals: list[dict], mode_id: str, start: date, end: date, first: dict | None = None) -> dict:
    """first: {goal: hours} of the first week when they are already decided.
    goals: {id, priority, position, deadline (date|None), deps, not_before (date|None), kind, pulled} and
      kind "work":  left (hours), week_max, end_by (date|None): placed by the user from not_before to end_by
      kind "habit": hours (a week), weeks (still to do), started; with not_before it starts that day in any case
      kind "fixed": until (date): not packed, only goals that depend on it wait for that date
    Returns weeks {monday: {goal: hours}}, spans {goal: (start, end)}, finish {goal: date|None}."""
    m = mode(mode_id)
    by_id = {g["id"]: g for g in goals}
    left = {g["id"]: float(g["left"]) for g in goals if g["kind"] == "work" and g["left"] > EPS}
    habit = {g["id"]: int(g["weeks"]) for g in goals if g["kind"] == "habit" and g["weeks"] > 0}
    finish: dict[str, date] = {g["id"]: g["until"] for g in goals if g["kind"] == "fixed"}
    began: dict[str, date] = {}
    weeks: dict[str, dict] = {}
    waits = set(left) | set(habit) | set(finish)

    def ready(gid, w):
        g = by_id[gid]
        if g.get("not_before") and g["not_before"] > sunday(w):
            return False
        return all(d not in waits or (d in finish and finish[d] < max(w, start)) for d in g.get("deps") or [])

    def key(gid):
        g = by_id[gid]
        return not g.get("pulled"), PRIO.get(g.get("priority"), 3), g.get("deadline") or date.max, g.get("position") or 0

    w = monday(start)
    while w <= end and (left or habit):
        a, b = max(w, start), min(sunday(w), end)
        days = _work_days(a, b, m["rest"])
        cap = m["hours"] * days
        row: dict[str, float] = {}
        # challenges
        budget = cap / 2
        for gid in sorted(habit, key=lambda x: (not (by_id[x].get("started") or x in began),) + key(x)):
            g = by_id[gid]
            running = g.get("started") or gid in began
            if not running and (not ready(gid, w) or (not g.get("not_before") and g["hours"] * days / 7 > budget + EPS)):
                continue
            h = min(g["hours"] * (b - a).days / 6 if (b - a).days < 6 else g["hours"], budget)
            budget -= h
            row[gid] = h
            began.setdefault(gid, a)
            habit[gid] -= 1
            if habit[gid] <= 0:
                finish[gid] = b
        for gid in [x for x in habit if habit[x] <= 0]:
            del habit[gid]
        avail = cap - sum(row.values())

        def room(gid):
            return max(0.0, min(left[gid], (by_id[gid].get("week_max") or 1e9) - row.get(gid, 0)))

        def give(gid, hours):
            nonlocal avail
            h = min(hours, room(gid), avail)
            if h <= EPS:
                return
            row[gid] = row.get(gid, 0) + h
            left[gid] -= h
            avail -= h
            began.setdefault(gid, a)

        fixed = first is not None and w == monday(start)
        if fixed:
            avail = 1e9
            for gid in [x for x in first if x in left]:
                h = min(first[gid], left[gid])
                if h > EPS:
                    row[gid], left[gid] = h, left[gid] - h
                    began.setdefault(gid, max(a, by_id[gid].get("not_before") or a))
        # goals with both dates chosen by the user: a part of their hours for every work day between the two
        placed = [gid for gid in left if by_id[gid].get("end_by")]
        for gid in placed:
            s, e = max(by_id[gid].get("not_before") or a, a), max(by_id[gid]["end_by"], a)
            if s > b:
                continue
            began.setdefault(gid, s)
            if not fixed:
                n, of = _work_days(s, min(e, b), m["rest"]), _work_days(s, e, m["rest"])
                h = left[gid] if e <= b else left[gid] * n / of if of else 0
                row[gid], left[gid], avail = h, left[gid] - h, max(0.0, avail - h)
        active = [] if fixed else sorted((gid for gid in left if gid not in placed and ready(gid, w)), key=key)
        # a deadline that waiting one more week would miss jumps the queue, whatever the priority
        share = avail / 2
        urgent = []
        for gid in active:
            dl = by_id[gid].get("deadline")
            if not dl:
                continue
            after = max(0, (dl - sunday(w)).days // 7)             # whole weeks left after this one
            n = left[gid] - after * min(share, by_id[gid].get("week_max") or share)
            if n > EPS:
                urgent.append((dl < w, dl, key(gid), gid, n))      # dates already missed come last
        for *_, gid, n in sorted(urgent):
            give(gid, n)
        half = avail / 2 if len(active) > 1 else avail
        for gid in active:
            give(gid, half)
        for gid in active:
            give(gid, avail)
        for gid in [x for x in left if left[x] <= EPS]:
            dl = by_id[gid].get("deadline")
            fits = dl and a <= dl <= b and row.get(gid, 0) <= m["hours"] * _work_days(a, dl, m["rest"]) + EPS
            finish[gid] = by_id[gid].get("end_by") or (dl if fits else b)
            del left[gid]
        weeks[w.isoformat()] = {gid: round(h, 2) for gid, h in row.items() if h > 0.05}
        w += timedelta(days=7)
    out = {g["id"]: finish.get(g["id"]) for g in goals}
    return {"weeks": weeks, "finish": out, "began": began}


def whole(h: float, left: float = 1e9) -> int:
    """The hours of a goal in a week as a whole number; what finishes the goal is rounded up."""
    return math.ceil(left - EPS) if h >= left - EPS else math.floor(h + 0.5)


def work_days(days: list[date], mode_id: str) -> list[date]:
    """The days with work; all of them when only rest days are left."""
    return [d for d in days if d.weekday() not in mode(mode_id)["rest"]] or days


def spread(hours: dict, order: list[str], mode_id: str, days: list[date], placed: dict | None = None) -> list[dict]:
    """Daily tasks for whole hours: nothing is left out, so with few days left the days are longer.
    order: the goals by importance. placed: {goal: (first day, last day)}, the dates chosen by the user."""
    rest = {gid: h for gid, h in hours.items() if h > 0}
    work, out = work_days(days, mode_id), []
    for gid, (s, e) in (placed or {}).items():
        mine = [d for d in days if (not s or d >= s) and (not e or d <= e)]
        h = rest.pop(gid, 0) if mine else 0
        mine = work_days(mine, mode_id)
        for i, d in enumerate(mine):
            n = math.ceil(h / (len(mine) - i))
            if n > 0:
                out.append({"day": d.isoformat(), "goal_id": gid, "hours": n})
                h -= n
    for i, d in enumerate(work):
        n = len(work) - i
        cap = math.ceil(sum(rest.values()) / n)
        for gid in sorted(rest, key=lambda x: (-rest[x], order.index(x))):
            h = min(rest[gid], math.ceil(rest[gid] / n), cap)
            if h > 0:
                out.append({"day": d.isoformat(), "goal_id": gid, "hours": h})
                rest[gid] -= h
                cap -= h
        rest = {gid: h for gid, h in rest.items() if h > 0}
    return out


def month_hours(weeks: dict) -> dict:
    """{YYYY-MM: {goal: hours}}: a week counts in the month of its Monday."""
    out: dict[str, dict] = {}
    for w, row in weeks.items():
        mo = out.setdefault(w[:7], {})
        for gid, h in row.items():
            mo[gid] = round(mo.get(gid, 0) + h, 1)
    return out
