"""The four goal types and their progress, computed from the database.

planned    hours of work: generic tasks made by the algorithm (planner/season.py). The goal of the Leetcode tracker
           counts the steps of its problems instead (counted): the hours stay only inside the plan, as the room it takes
tracked    a value entered at check-ins on fixed days (the 1st of the month, or every Monday, and the deadline)
challenge  the same thing for N days, weeks or months, in a row or in total: one tick per period
checklist  steps to tick, no hours
"""
from datetime import date, timedelta

from . import config, db, progression as P, season as SP

TYPES = ("planned", "tracked", "challenge", "checklist")


def iso(d) -> str | None:
    return d.isoformat() if d else None


def day(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10]) if s else None
    except ValueError:
        return None


def closed(g: dict) -> bool:
    return bool(g.get("completed_at") or g.get("failed_at"))


def deadline(g: dict) -> date | None:
    return day(g.get("deadline"))


def began(g: dict) -> date:
    return day(g.get("began")) or config.today()


def first_day(g: dict) -> date:
    """The first day that counts: a goal with a start to come counts nothing before it."""
    return max(began(g), day(g.get("not_before")) or began(g))


# ---------------------------------------------------------------- planned

def counted(gid: str) -> dict | None:
    """The steps of a goal that follows the Leetcode tracker (evidence.steps), None for the others."""
    p = (db.kv_get("auto_profiles") or {}).get(gid) or {}
    c = db.kv_get("auto_steps") if p.get("result") == "leetcode" else None
    return c if c and c.get("of") else None


def steps_between(c: dict, a: str, b: str) -> int:
    """The steps from day a to day b, both included; below zero when problems went back."""
    return sum(x["n"] for d, x in c["days"].items() if a <= d <= b)


def _hours_of(gid: str, c: dict, n: int) -> float:
    return ((db.get("goals", gid) or {}).get("hours") or 0) * n / c["of"]


def in_steps(g: dict, c: dict, hours: float) -> int:
    """Hours of the plan as steps, at least one."""
    return max(1, P.round_half_up(hours * c["of"] / g["hours"])) if hours > 0 and g.get("hours") else 0


def used_hours(gid: str) -> float:
    if c := counted(gid):
        return round(_hours_of(gid, c, c["steps"]), 2)
    return round(db.q1("SELECT COALESCE(SUM(COALESCE(worked,hours,0)),0) s FROM tasks WHERE goal_id=? AND done_at "
                       "IS NOT NULL", (gid,))["s"], 2)


def week_hours(gid: str, monday: date) -> float:
    """The hours worked in the week of that Monday."""
    if c := counted(gid):
        return round(_hours_of(gid, c, steps_between(c, iso(monday), iso(monday + timedelta(days=6)))), 2)
    return round(db.q1("SELECT COALESCE(SUM(COALESCE(worked,hours,0)),0) s FROM tasks WHERE goal_id=? AND done_at>=? AND done_at<?",
                       (gid, iso(monday), iso(monday + timedelta(days=7))))["s"], 2)


def left_hours(g: dict, used: float | None = None) -> float:
    return max(0.0, round(float(g.get("hours") or 0) - (used_hours(g["id"]) if used is None else used), 2))


# ---------------------------------------------------------------- tracked

def measures(gid: str) -> list[dict]:
    return db.q("SELECT * FROM measures WHERE goal_id=? ORDER BY at, id", (gid,))


def metric_state(g: dict, ms: list | None = None) -> tuple[dict | None, float | None]:
    """(metric with an effective start, current value); the start may come from the first measure."""
    m = g.get("metric")
    if g.get("gtype") != "tracked" or not isinstance(m, dict) or m.get("target") is None:
        return None, None
    ms = measures(g["id"]) if ms is None else ms
    start = m.get("start")
    if start is None:
        if not ms:
            return dict(m, start=None), None
        start = ms[0]["value"]
    return dict(m, start=start), (ms[-1]["value"] if ms else float(start))


def slots(g: dict) -> list[date]:
    """The check-in days, from the day after the goal began to its deadline included."""
    a, b = began(g), deadline(g)
    if not b:
        return []
    out, d = [], a + timedelta(days=1)
    while d < b:
        if d.weekday() == 0 if g.get("cadence") == "week" else d.day == 1:
            out.append(d)
        d += timedelta(days=1)
    return out + [b]


def tracked(g: dict, today: date) -> dict:
    ms = measures(g["id"])
    m, cur = metric_state(g, ms)
    a, b = began(g), deadline(g)
    ss = slots(g)

    def expected(d: date) -> float | None:
        if not m or m.get("start") is None or not b or b <= a:
            return None
        f = max(0.0, min(1.0, (d - a).days / (b - a).days))
        return m["start"] + (m["target"] - m["start"]) * f

    rows = []
    for i, s in enumerate(ss):
        nxt = ss[i + 1] if i + 1 < len(ss) else date.max
        v = next((x["value"] for x in reversed(ms) if s <= day(x["at"]) < nxt), None)
        st = "done" if v is not None else "todo" if s > today else "missed" if nxt <= today else "due"
        rows.append({"day": iso(s), "value": v, "expected": expected(s), "state": st})
    due = next((r for r in rows if r["state"] == "due"), None)
    past = [r["state"] for r in rows if r["state"] in ("done", "missed")]
    last = ms[-1] if ms else None
    no_recent = past[-2:] == ["missed", "missed"]
    ahead = None
    if last and not no_recent and m and m["start"] is not None and m["target"] != m["start"] and b and b > a:
        on_line = (cur - m["start"]) / (m["target"] - m["start"]) * (b - a).days
        ahead = round(on_line - (day(last["at"]) - a).days)
    return {"metric": m, "current": cur, "rows": rows, "due": due, "late": bool(due and due["day"] < today.isoformat()),
            "last": {"value": last["value"], "day": last["at"][:10]} if last else None, "no_recent": no_recent,
            "ahead": ahead, "expected": expected(today), "measures": [{"id": x["id"], "value": x["value"], "day": x["at"][:10]} for x in ms],
            "reached": bool(last and m and m["start"] is not None and P.metric_fraction(m, cur) >= 1),
            "next": next((r["day"] for r in rows if r["state"] in ("due", "todo")), None)}


# ---------------------------------------------------------------- challenge

def period(d: date, unit: str) -> date:
    return d if unit == "day" else SP.monday(d) if unit == "week" else d.replace(day=1)


def step(p: date, unit: str, n: int = 1) -> date:
    if unit != "month":
        return p + timedelta(days=n * (7 if unit == "week" else 1))
    k = p.year * 12 + p.month - 1 + n
    return date(k // 12, k % 12 + 1, 1)


def last_day(p: date, unit: str) -> date:
    return step(p, unit) - timedelta(days=1)


def challenge(g: dict, today: date) -> dict:
    """The streak starts at the first tick after the last restart. A past period without a tick waits for a decision:
    it is ticked late, or the challenge starts over (the periods missed go in chal.lost). With chal.total the periods
    need not be in a row: nothing is ever missed."""
    c = g.get("chal") or {}
    unit, count = c.get("unit") or "day", max(1, int(c.get("count") or 30))
    at = {day(t["period"]): t["at"] for t in db.q("SELECT * FROM ticks WHERE goal_id=?", (g["id"],))}
    lost = {day(x) for x in c.get("lost") or []}
    now = period(today, unit)
    due = step(now, unit, -1) if unit == "month" else now       # a month is ticked once it is over
    floor = max(lost) if lost else None
    ticks = sorted(p for p in at if floor is None or p > floor)
    first = ticks[0] if ticks else None
    y = g.get("sync") or {}
    seen = day(y.get("seen") or y.get("at")) if g.get("source") else None       # the other app knows everything before it
    missed, p = [], first
    while p and (p < due or (seen and p == due and last_day(p, unit) < seen)):
        if p not in at:
            missed.append(p)
        p = step(p, unit)
    total = bool(c.get("total"))
    if total:
        missed = []
    elif g.get("source"):       # a period is missed only once the other app has answered after its end
        missed = [p for p in missed if seen and last_day(p, unit) < seen]
    runs = []
    for t in sorted(at):
        if runs and not any(runs[-1]["from"] < x < t for x in lost):
            runs[-1]["n"] += 1
        else:
            runs.append({"from": t, "n": 1})
    start = first or max(due if unit != "month" else now, period(day(g.get("not_before")) or today, unit))
    end = last_day(step(start, unit, count - 1), unit)
    if total:
        p = max(due if due not in at else step(due, unit), period(first_day(g), unit))
        if seen:        # the months the other app has not given yet can all still count
            p = period(first_day(g), unit)
            while p in at or last_day(p, unit) < seen:
                p = step(p, unit)
        left = count - len(ticks)
        end = last_day(step(p, unit, left - 1), unit) if left > 0 else last_day(ticks[-1], unit)
    if len(ticks) >= count:     # what comes after the last period needed is not missed
        missed = [p for p in missed if p < ticks[count - 1]]
    return {"total": total, "unit": unit, "count": count, "streak": min(count, len(ticks)), "first": first, "missed": missed, "due": due,
            "now": now, "at": at, "lost": lost, "runs": runs, "best": max([r["n"] for r in runs], default=0), "end": end,
            "reached": len(ticks) >= count}


# ---------------------------------------------------------------- checklist

def checks(g: dict) -> list[dict]:
    return g.get("checks") or []


def is_any(g: dict) -> bool:
    """A checklist done with one of its steps."""
    return g.get("gtype") == "checklist" and bool((g.get("chal") or {}).get("any"))


def step_fraction(s: dict) -> float:
    """How far a step is: the ones with a target move with their value and are done over it, or at it with "reach"."""
    if s.get("done_at"):
        return 1.0
    if not s.get("target"):
        return 0.0
    return max(0.0, min(1.0, (s.get("value") or 0) / (s["target"] + (0 if s.get("reach") else 1))))


def ready(g: dict, c: dict) -> bool:
    """A challenge is over with its periods and its steps."""
    return c["reached"] and all(s.get("done_at") for s in checks(g))


def next_step(g: dict) -> str:
    """The first step still to do."""
    return next((c["text"] for c in checks(g) if not c.get("done_at")), "")


def progress(g: dict) -> dict:
    """The goal as the progression engine takes it."""
    base = {"id": g["id"], "priority": g["priority"], "complexity": g["complexity"], "gtype": g.get("gtype") or "planned",
            "shares": P.clean_shares(g.get("shares")), "completed": bool(g.get("completed_at"))}
    t = base["gtype"]
    if t == "tracked":
        m, cur = metric_state(g)
        return dict(base, metric=m, current=cur)
    if t == "challenge":
        c = challenge(g, config.today())
        return dict(base, streak=c["streak"], count=c["count"], parts=len(checks(g)), parts_done=sum(1 for s in checks(g) if s.get("done_at")))
    if t == "checklist":
        cs = checks(g)
        if is_any(g):
            return dict(base, done=max(map(step_fraction, cs), default=0.0), total=1)
        return dict(base, done=sum(map(step_fraction, cs)), total=len(cs))      # a step with a number counts its part
    if c := counted(g["id"]):
        return dict(base, hours=g.get("hours") or 0, used=(g.get("hours") or 0) * c["steps"] / c["of"], steps=c["of"])
    return dict(base, hours=g.get("hours") or 0, used=used_hours(g["id"]), seg=g.get("seg"))
