"""The season plan without AI: the hours of focused work of every week, given to the steps of the goals.

Difficulty sets the hours of a work day and the rest days. Every week, from today to the end of the season:
1. habits (training, routines) get at most half of the week's hours: those already running first, then new ones
   in priority order if their weekly hours fit; a habit with a number of weeks ends after them;
2. the rest goes to the steps of the goals: P1 before P2 before P3, at equal priority the nearest due date first;
   a goal waits for the goals it depends on; one goal takes at most half of these hours while others are
   waiting, then the hours left go to whoever still has work.

A goal's estimate (goals.plan, from the AI):
  {"steps": [{"text", "hours", "due", "source": "note"|"ai"}], "depends_on": [goal ids],
   "habit_hours": hours per week or null, "habit_weeks": weeks or null (until the deadline or the season's end),
   "estimated_at": iso time}
"""
import calendar
from datetime import date, timedelta

MODES = {
    "wanderer": {"name": "Wanderer", "rank": "Steady pace", "tasks": (2, 3), "hours": 2.0, "rest": (5, 6),
                 "desc": "Light days with room to breathe. Goals arrive on a calm, sustainable schedule."},
    "hunter": {"name": "Hunter", "rank": "Full days", "tasks": (4, 5), "hours": 4.0, "rest": (6,),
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


def _day(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10]) if s else None
    except ValueError:
        return None


def _work_days(w: date, start: date, end: date, rest: tuple) -> int:
    return sum(1 for i in range(7) if start <= w + timedelta(days=i) <= end and i not in rest)


def pack(goals: list[dict], mode_id: str, start: date, end: date, done_hours: dict | None = None) -> dict:
    """goals: {id, priority, position, deadline, completed, plan}; done_hours: hours already worked per goal
    (they use up its steps in order). Returns weeks {monday: {goal: hours}}, steps {goal: [{start, end}]},
    finish {goal: date|None}, spans, warnings, p1_by."""
    m = mode(mode_id)
    done_hours = done_hours or {}
    by_id = {g["id"]: g for g in goals}
    work, habits = {}, {}
    for g in goals:
        p = g.get("plan") or {}
        if g.get("completed") or not p:
            continue
        if p.get("habit_hours"):
            weeks_ = p.get("habit_weeks")
            habits[g["id"]] = {"h": float(p["habit_hours"]), "left": int(weeks_) if weeks_ else None,
                               "start": None, "end": None}
            continue
        left = float(done_hours.get(g["id"], 0))
        steps = []
        for i, s in enumerate(p.get("steps") or []):
            h = max(0.0, float(s.get("hours") or 0))
            used = min(h, left)
            left -= used
            steps.append({"i": i, "rem": h - used, "due": _day(s.get("due")), "start": None, "end": None,
                          "done": h - used <= EPS})
        if any(not s["done"] for s in steps):
            work[g["id"]] = steps
    finished = {gid: None for gid in list(work) + list(habits)}
    weeks: dict[str, dict] = {}

    def key(gid):
        g = by_id[gid]
        dues = [s["due"] for s in work[gid] if not s["done"] and s["due"]]
        nxt = min(dues) if dues else (_day(g.get("deadline")) or date.max)
        return PRIO.get(g.get("priority"), 3), nxt, g.get("position") or 0

    def blocked(gid, w):
        for dep in (by_id[gid].get("plan") or {}).get("depends_on") or []:
            if dep in habits and habits[dep]["left"] is None:      # an open-ended habit only has to be running
                if habits[dep]["start"] is None or habits[dep]["start"] >= w:
                    return True
            elif (dep in work or dep in habits) and (finished.get(dep) is None or finished[dep] >= w):
                return True
        return False

    def hkey(gid):
        g = by_id[gid]
        return PRIO.get(g.get("priority"), 3), g.get("position") or 0

    def give(gid, hours, w):
        got = 0.0
        for s in work[gid]:
            if s["done"] or got >= hours - EPS:
                continue
            take = min(s["rem"], hours - got)
            s["rem"] -= take
            got += take
            s["start"] = s["start"] or w
            s["end"] = w
            if s["rem"] <= EPS:
                s["done"] = True
        if all(s["done"] for s in work[gid]):
            finished[gid] = w
        return got

    def need(gid, w, share):
        """Hours the goal needs this week so that no date of its steps, nor its deadline, is missed if it gets
        `share` hours in each of the following weeks; and the first date at stake."""
        targets, cum = [], 0.0
        for s in work[gid]:
            cum += 0 if s["done"] else s["rem"]
            if s["due"] and not s["done"]:
                targets.append((s["due"], cum))
        dl = _day(by_id[gid].get("deadline"))
        if dl:
            targets.append((dl, cum))
        best, first, late = 0.0, date.max, True
        for d, c in targets:
            # the weeks that end by the date (work is counted done on the Sunday of its week)
            weeks_left = (d - (w + timedelta(days=6))).days // 7 + 1 if d >= w + timedelta(days=6) else 0
            n = c if weeks_left <= 0 else c - (weeks_left - 1) * share
            if n > best + EPS:
                best = n
            if n > EPS:
                first, late = min(first, d), late and weeks_left <= 0
        return best, (late, first)          # dates already missed come after the ones that can still be kept

    w = monday(start)
    while w <= end:
        days = _work_days(w, start, end, m["rest"])
        cap = m["hours"] * days
        row = {}
        full = 7 - len(m["rest"]) or 7
        hbudget = cap / 2
        running = [gid for gid in habits if habits[gid]["start"] and finished[gid] is None]
        waiting = [gid for gid in habits if not habits[gid]["start"] and not blocked(gid, w)]
        for gid in sorted(running, key=hkey) + sorted(waiting, key=hkey):
            hb = habits[gid]
            dl = _day(by_id[gid].get("deadline"))
            if dl and dl < w:
                continue
            h = hb["h"] * days / full
            if h <= EPS or (not hb["start"] and h > hbudget + EPS):
                continue
            h = min(h, hbudget)
            if h <= EPS:
                continue
            row[gid] = h
            hbudget -= h
            hb["start"] = hb["start"] or w
            hb["end"] = w
            if hb["left"] is not None and days:
                hb["left"] -= 1
                if hb["left"] <= 0:
                    finished[gid] = w
        avail = cap - sum(row.values())
        active = sorted((gid for gid in work if finished[gid] is None and not blocked(gid, w)), key=key)
        # a date that waiting one more week would miss jumps the queue, whatever the priority
        share = avail / 2
        urgent = []
        for gid in active:
            n, first = need(gid, w, share)
            if n > EPS:
                urgent.append((first, key(gid)[0], by_id[gid].get("position") or 0, gid, n))
        for *_, gid, n in sorted(urgent):
            if avail <= EPS:
                break
            got = give(gid, min(n, avail), w)
            row[gid] = row.get(gid, 0) + got
            avail -= got
        active = [gid for gid in active if finished[gid] is None]
        if active and avail > EPS:
            half = avail / 2 if len(active) > 1 else avail
            for gid in active:
                if avail <= EPS:
                    break
                got = give(gid, min(half, avail), w)
                row[gid] = row.get(gid, 0) + got
                avail -= got
            for gid in active:
                if avail <= EPS:
                    break
                if finished[gid] is None:
                    got = give(gid, avail, w)
                    row[gid] = row.get(gid, 0) + got
                    avail -= got
        weeks[w.isoformat()] = {gid: round(h, 1) for gid, h in row.items() if h > 0.05}
        w += timedelta(days=7)

    sunday = lambda d: d + timedelta(days=6)  # noqa: E731
    steps_out, warnings, finish, spans = {}, [], {}, {}
    for gid, steps in work.items():
        g = by_id[gid]
        plan_steps = (g.get("plan") or {}).get("steps") or []
        out = []
        for s in steps:
            ps = plan_steps[s["i"]]
            out.append({"text": ps.get("text") or "", "source": ps.get("source") or "ai", "hours": ps.get("hours"),
                        "due": s["due"].isoformat() if s["due"] else None,
                        "start": s["start"].isoformat() if s["start"] else None,
                        "end": min(sunday(s["end"]), end).isoformat() if s["end"] else None})
            if s["due"] and not s["done"]:
                warnings.append({"goal_id": gid, "text": f"“{plan_steps[s['i']]['text']}” does not fit before {s['due'].isoformat()}"})
            elif s["due"] and s["end"] and min(sunday(s["end"]), end) > s["due"]:
                warnings.append({"goal_id": gid, "text": f"“{plan_steps[s['i']]['text']}” ends the week of "
                                 f"{s['end'].isoformat()}, after its date {s['due'].isoformat()}"})
        steps_out[gid] = out
        f = finished[gid]
        dues = [x["due"] for x in steps if x["due"] and x["due"] <= end]
        finish[gid] = max([min(sunday(f), end)] + dues).isoformat() if f else None   # an event on a date ends it
        if f is None:
            warnings.append({"goal_id": gid, "text": "does not fit in the season"})
        else:
            dl = _day(g.get("deadline"))
            if dl and sunday(f) > dl:
                warnings.append({"goal_id": gid, "text": f"ends the week of {f.isoformat()}, after the deadline {dl.isoformat()}"})
        starts = [s["start"] for s in steps if s["start"]]
        if starts:
            spans[gid] = {"start": max(min(starts), start).isoformat(), "end": finish[gid] or end.isoformat()}
    for gid, hb in habits.items():
        if not hb["start"]:
            warnings.append({"goal_id": gid, "text": "no room for this habit in the season"})
            continue
        last = sunday(hb["end"]) if hb["left"] is not None and finished[gid] else min(_day(by_id[gid].get("deadline")) or end, end)
        spans[gid] = {"start": max(hb["start"], start).isoformat(), "end": min(last, end).isoformat()}
        if hb["left"] is not None:
            finish[gid] = spans[gid]["end"] if finished[gid] else None
            if not finished[gid]:
                warnings.append({"goal_id": gid, "text": "the habit does not end within the season"})
    p1 = [finish[gid] for gid in finish if by_id[gid].get("priority") == "P1"]
    return {"mode": mode_id, "start": start.isoformat(), "end": end.isoformat(), "week_hours": week_hours(mode_id),
            "weeks": weeks, "steps": steps_out, "finish": finish, "spans": spans, "warnings": warnings,
            "habits": list(habits), "p1_by": (max(p1) if p1 and all(p1) else None)}


def month_of(week: str) -> str:
    return week[:7]


def month_hours(weeks: dict) -> dict:
    """{YYYY-MM: {goal: hours}}: a week counts in the month of its Monday."""
    out: dict[str, dict] = {}
    for w, row in weeks.items():
        mo = out.setdefault(month_of(w), {})
        for gid, h in row.items():
            mo[gid] = round(mo.get(gid, 0) + h, 1)
    return out


def season_end(year: int) -> date:
    return date(year, 12, calendar.monthrange(year, 12)[1])
