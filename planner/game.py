"""The game state from the database: goals with their progress, status, task XP, the views of the app."""
import calendar
from datetime import date, datetime, timedelta

from . import config, db, progression as P, season as SP

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def now_iso() -> str:
    return config.now().replace(microsecond=0).isoformat()


def season() -> int | None:
    return db.kv_get("season")


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def parse_day(s) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------- goals

def goals(include_removed: bool = False) -> list[dict]:
    s = season()
    if s is None:
        return []
    sql = "SELECT * FROM goals WHERE season=?" + ("" if include_removed else " AND removed_at IS NULL")
    return db.q(sql + " ORDER BY position", (s,))


def goal(goal_id: str) -> dict | None:
    return db.get("goals", goal_id) if goal_id else None


def _measures(goal_id: str) -> list[dict]:
    return db.q("SELECT * FROM measures WHERE goal_id=? ORDER BY at, id", (goal_id,))


def metric_state(g: dict) -> tuple[dict | None, float | None]:
    """(metric with an effective start, current value); the start may come from the first measure."""
    m = g.get("metric") if g.get("kind") == "m" else None
    if not isinstance(m, dict) or m.get("target") is None:
        return None, None
    ms = _measures(g["id"])
    start = m.get("start")
    if start is None:
        if not ms:
            return dict(m, start=None), None
        start = ms[0]["value"]
    last = ms[-1] if ms else None
    cur = last["value"] if last else float(start)
    since = last["at"] if last else ""
    for t in db.q("SELECT metric_delta, done_at FROM tasks WHERE goal_id=? AND done_at IS NOT NULL "
                  "AND metric_delta IS NOT NULL", (g["id"],)):
        if (t["done_at"] or "") > since:
            cur += t["metric_delta"]
    return dict(m, start=start), cur


def goal_input(g: dict) -> dict:
    """The goal as the progression engine takes it.

    kind: 't' (tasks), 'm' (metric), 'm0' (a metric with no start value yet: no XP until the first measure)."""
    m, cur = metric_state(g)
    base = {"id": g["id"], "priority": g["priority"], "complexity": g["complexity"], "tbd": bool(g["tbd"]),
            "shares": P.clean_shares(g.get("shares")), "completed": bool(g.get("completed_at")),
            "metric": None, "current": None, "base_xp": 0, "earned": 0}
    if m is not None and m.get("start") is not None:
        return dict(base, kind="m", metric=m, current=cur)
    if g.get("kind") == "m":
        return dict(base, kind="m0")
    earned = db.q1("SELECT COALESCE(SUM(xp),0) s FROM tasks WHERE goal_id=? AND done_at IS NOT NULL", (g["id"],))["s"]
    return dict(base, kind="t", base_xp=g.get("base_xp") or 0, earned=earned)


def model(gs: list[dict] | None = None) -> tuple[dict, dict]:
    gs = goals() if gs is None else gs
    inputs = {g["id"]: goal_input(g) for g in gs}
    return P.compute(list(inputs.values())), inputs


def open_difficulty(goal_id: str, work_left: int) -> int:
    s = db.q1("SELECT COALESCE(SUM(difficulty),0) s FROM tasks WHERE goal_id=? AND done_at IS NULL", (goal_id,))["s"]
    return max(int(work_left or 0), int(s or 0))


def task_xp(t: dict, inputs: dict, gs_by_id: dict) -> int:
    """XP of a task: frozen once done; a preview before."""
    if t.get("done_at"):
        return int(t.get("xp") or 0)
    g = inputs.get(t.get("goal_id"))
    if not g:
        return 0
    if g["kind"] == "m":
        return P.metric_task_xp(g, t.get("metric_delta"))
    if g["kind"] != "t":
        return 0
    return P.task_xp_preview(g, t.get("difficulty") or 1,
                             open_difficulty(t["goal_id"], gs_by_id[t["goal_id"]].get("work_left")))


def gold() -> dict | None:
    g = db.q1("SELECT * FROM goals WHERE season=? AND removed_at IS NULL AND gold=1 ORDER BY position LIMIT 1",
              (season(),)) if season() is not None else None
    if not g:
        return None
    m, cur = metric_state(g)
    return {"goal_id": g["id"], "value": cur, "target": m.get("target") if m else None, "name": g["name"]}


def status() -> dict:
    gs = goals()
    M, inputs = model(gs)
    stats = []
    for s in P.STATS:
        st = M["stats"][s]
        stats.append({"id": s, "key": st["key"], "name": st["name"], "v": st["v"], "cap": st["cap"],
                      "xp": round(st["xp"], 1), "max": st["max"], "has_goals": st["max"] > 0})
    return {"name": config.PLAYER_NAME, "season": season(), "level": M["level"], "lmax": M["lmax"],
            "tot": round(M["tot"], 1), "tot_max": M["tot_max"], "per": M["per"], "in_level": M["in_level"],
            "stats": stats, "cls": M["cls"], "gold": gold(), "goals": len(gs),
            "completed": sum(1 for g in gs if g.get("completed_at"))}


# ---------------------------------------------------------------- views

def _goal_label(g: dict | None) -> str:
    return g["name"] if g else ""


def task_view(t: dict, inputs: dict, gs_by_id: dict) -> dict:
    g = gs_by_id.get(t.get("goal_id"))
    shares = P.clean_shares(g.get("shares")) if g else {}
    return {"id": t["id"], "text": t["text"], "day": t["day"], "goal_id": t.get("goal_id"), "goal": _goal_label(g),
            "minutes": t.get("minutes"), "difficulty": t.get("difficulty"), "metric_delta": t.get("metric_delta"),
            "done": bool(t.get("done_at")), "xp": task_xp(t, inputs, gs_by_id), "source": t.get("source"),
            "stats": "+".join(P.KEY[s] for s in shares) if g else "",
            "unit": ((g.get("metric") or {}).get("unit") if g else None)}


def tasks_between(a: date, b: date) -> list[dict]:
    return db.q("SELECT * FROM tasks WHERE day>=? AND day<=? ORDER BY day, position, id", (a.isoformat(), b.isoformat()))


def today_view(d: date | None = None) -> dict:
    d = d or config.today()
    gs = goals()
    by_id = {g["id"]: g for g in gs}
    _, inputs = model(gs)
    rows = tasks_between(d, d)
    # undone tasks of the last 7 days come along
    late = db.q("SELECT * FROM tasks WHERE day<? AND day>=? AND done_at IS NULL ORDER BY day, position, id",
                (d.isoformat(), (d - timedelta(days=7)).isoformat()))
    items = [dict(task_view(t, inputs, by_id), late=True) for t in late] + [task_view(t, inputs, by_id) for t in rows]
    return {"date": d.isoformat(), "tasks": items}


def week_view(start: date) -> dict:
    start = monday(start)
    end = start + timedelta(days=6)
    gs = goals()
    by_id = {g["id"]: g for g in gs}
    _, inputs = model(gs)
    days = []
    rows = tasks_between(start, end)
    for i in range(7):
        d = start + timedelta(days=i)
        days.append({"date": d.isoformat(), "tasks": [task_view(t, inputs, by_id) for t in rows if t["day"] == d.isoformat()]})
    ms = db.q("SELECT * FROM milestones WHERE week=? ORDER BY id", (start.isoformat(),))
    milestones = [{"id": m["id"], "text": m["text"], "goal_id": m["goal_id"], "goal": _goal_label(by_id.get(m["goal_id"])),
                   "done": bool(m["done_at"])} for m in ms]
    return {"start": start.isoformat(), "end": end.isoformat(), "days": days, "milestones": milestones}


def season_months() -> list[str]:
    """YYYY-MM from the season start to December of the season year."""
    s = season()
    if s is None:
        return []
    row = db.get("seasons", s, "year")
    start = parse_day((row or {}).get("started_at")) or date(s, 1, 1)
    first = min(start, date(s, 1, 1)).replace(day=1)
    out, y, m = [], first.year, first.month
    while (y, m) <= (s, 12):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def weeks_of_month(month: str) -> list[str]:
    """The Mondays that fall inside the month."""
    y, m = int(month[:4]), int(month[5:7])
    days = calendar.monthrange(y, m)[1]
    return [date(y, m, d).isoformat() for d in range(1, days + 1) if date(y, m, d).weekday() == 0]


# ---------------------------------------------------------------- season plan

def difficulty() -> str | None:
    return db.kv_get("difficulty")


def season_plan() -> dict | None:
    """The approved season plan (the last one): its payload has the packer result under 'plan'."""
    s = season()
    r = db.q1("SELECT * FROM season_plans ORDER BY id DESC LIMIT 1")
    if not r or not r["payload"] or (r["payload"].get("season") not in (None, s)):
        return None
    return r


def done_hours(g: dict) -> float:
    """Hours of the goal's tasks done since its steps were estimated (minutes, else 45 per task)."""
    since = (g.get("plan") or {}).get("estimated_at") or ""
    rows = db.q("SELECT minutes FROM tasks WHERE goal_id=? AND done_at IS NOT NULL AND done_at>=?", (g["id"], since))
    return sum((r["minutes"] or 45) for r in rows) / 60


def pack_now(mode_id: str | None = None, start: date | None = None, end: date | None = None) -> dict | None:
    """The packer on the goals as they are now, from today to the end of the season (or to end)."""
    s = season()
    if s is None:
        return None
    gs = goals()
    inputs = [{"id": g["id"], "priority": g["priority"], "position": g["position"], "deadline": g.get("deadline"),
               "completed": bool(g.get("completed_at")), "plan": g.get("plan")} for g in gs]
    return SP.pack(inputs, mode_id or difficulty() or "hunter", start or config.today(), end or SP.season_end(s),
                   {g["id"]: done_hours(g) for g in gs if g.get("plan")})


def unestimated() -> list[dict]:
    return [g for g in goals() if not g.get("completed_at") and not g.get("plan")]


def roadmap_view() -> dict:
    gs = goals()
    M, inputs = model(gs)
    months = season_months()
    rows, undated = [], []
    for g in gs:
        pct = M["goals"][g["id"]]["xp"] / M["goals"][g["id"]]["max"] if M["goals"][g["id"]]["max"] else 0
        item = {"id": g["id"], "name": g["name"], "priority": g["priority"], "category": g["category"],
                "start": g.get("start"), "end": g.get("end"), "pct": pct, "done": bool(g.get("completed_at"))}
        (rows if g.get("start") and g.get("end") else undated).append(item)
    rows.sort(key=lambda r: (r["start"], r["end"], r["priority"]))
    ms = db.q("SELECT m.* FROM milestones m JOIN goals g ON g.id=m.goal_id WHERE g.season=? ORDER BY m.month, m.week, m.id",
              (season(),)) if season() is not None else []
    by_id = {g["id"]: g for g in gs}
    milestones = [{"id": m["id"], "goal_id": m["goal_id"], "goal": _goal_label(by_id.get(m["goal_id"])),
                   "month": m["month"], "week": m["week"], "text": m["text"], "done": bool(m["done_at"])}
                  for m in ms if m["goal_id"] in by_id]
    sp = season_plan()
    plan = (sp or {}).get("payload", {}).get("plan") or {}
    steps = {gid: [x for x in st if x.get("start")] for gid, st in (plan.get("steps") or {}).items() if gid in by_id}
    weeks = {w: {gid: h for gid, h in row.items() if gid in by_id} for w, row in (plan.get("weeks") or {}).items()}
    return {"months": months, "weeks": {mo: weeks_of_month(mo) for mo in months}, "rows": rows,
            "undated": undated, "milestones": milestones, "plan_approved": db.kv_get("plan_approved_at"),
            "difficulty": difficulty(), "steps": steps, "hours": weeks, "month_hours": SP.month_hours(weeks),
            "warnings": [w for w in plan.get("warnings") or [] if w["goal_id"] in by_id],
            "finish": plan.get("finish") or {}, "habits": plan.get("habits") or []}


def metric_text(g: dict) -> str:
    m, cur = metric_state(g)
    if not m:
        return ""
    fmt, unit, tgt = m.get("fmt") or "n", m.get("unit") or "", m.get("target")
    if cur is None:
        return "no measure yet → " + fmt_value(tgt, fmt, unit)
    return fmt_value(cur, fmt, unit) + " → " + fmt_value(tgt, fmt, unit)


def fmt_value(v, fmt: str, unit: str = "") -> str:
    if v is None:
        return "?"
    if fmt == "time":
        s = int(round(float(v)))
        return f"{s // 60}:{s % 60:02d}"
    if fmt == "eur":
        return f"€{float(v) / 1000:.1f}k" if abs(float(v)) >= 1000 else f"€{float(v):.0f}"
    num = f"{float(v):g}"
    return f"{num} {unit}".strip()


def goals_view() -> dict:
    gs = goals()
    M, inputs = model(gs)
    out = []
    for g in gs:
        x = M["goals"][g["id"]]
        shares = P.clean_shares(g.get("shares"))
        m, cur = metric_state(g)
        out.append({"id": g["id"], "name": g["name"], "text": g["text"], "category": g["category"],
                    "priority": g["priority"], "complexity": g["complexity"], "tbd": bool(g["tbd"]),
                    "stats": [P.KEY[s] for s in shares], "kind": inputs[g["id"]]["kind"], "metric": m,
                    "current": cur, "metric_text": metric_text(g) if m else "", "xp": x["xp"], "max": x["max"],
                    "done": bool(g.get("completed_at")), "deadline": g.get("deadline"), "start": g.get("start"),
                    "end": g.get("end"), "steps": g.get("steps") or [], "gold": bool(g.get("gold")),
                    "work_left": g.get("work_left")})
    nxt = db.q1("SELECT * FROM goals WHERE season=? AND removed_at IS NULL AND completed_at IS NULL AND deadline>=? "
                "ORDER BY deadline LIMIT 1", (season(), config.today().isoformat())) if season() is not None else None
    cats = []
    for g in gs:
        if g["category"] not in cats:
            cats.append(g["category"])
    return {"goals": out, "categories": cats,
            "next_deadline": {"date": nxt["deadline"], "name": nxt["name"]} if nxt else None}


# ---------------------------------------------------------------- user actions (direct, not proposals)

def log(kind: str, text: str) -> None:
    db.insert("log", {"at": now_iso(), "kind": kind, "text": text})


def set_task_done(task_id: int, done: bool) -> dict:
    with db.tx():
        t = db.get("tasks", task_id)
        if not t:
            raise KeyError("attività non trovata")
        if bool(t["done_at"]) == done:
            return t
        g = goal(t.get("goal_id"))
        if done:
            gs = goals()
            by_id = {x["id"]: x for x in gs}
            _, inputs = model(gs)
            xp = task_xp(t, inputs, by_id) if g else 0
            db.update("tasks", task_id, {"done_at": now_iso(), "xp": xp})
            if g and g.get("kind") != "m":
                db.update("goals", g["id"], {"work_left": max(0, int(g.get("work_left") or 0) - int(t.get("difficulty") or 0))})
            log("task", f"+{xp} XP · {t['text']}")
        else:
            db.update("tasks", task_id, {"done_at": None, "xp": None})
            if g and g.get("kind") != "m":
                db.update("goals", g["id"], {"work_left": int(g.get("work_left") or 0) + int(t.get("difficulty") or 0)})
            log("task", f"undone · {t['text']}")
        return db.get("tasks", task_id)


def add_task(text: str, day: str | None = None, goal_id: str | None = None, minutes: int | None = None,
             difficulty: int | None = None, metric_delta=None, source: str = "adhoc", change: db.Change | None = None) -> int:
    text = (text or "").strip()
    if not text:
        raise ValueError("testo vuoto")
    if goal_id and not goal(goal_id):
        raise ValueError(f"obiettivo {goal_id} non trovato")
    day = (parse_day(day) or config.today()).isoformat()
    data = {"text": text[:300], "day": day, "goal_id": goal_id or None, "minutes": minutes,
            "difficulty": normalize_difficulty(difficulty) if goal_id else None,
            "metric_delta": metric_delta, "source": source, "created_at": now_iso()}
    return change.insert("tasks", data) if change else db.insert("tasks", data)


def normalize_difficulty(d) -> int:
    try:
        d = int(d)
    except (TypeError, ValueError):
        return 2
    return min(P.DIFFICULTIES, key=lambda x: (abs(x - d), x))


def add_measure(goal_id: str, value: float, note: str = "", change: db.Change | None = None) -> int:
    g = goal(goal_id)
    if not g or g.get("kind") != "m":
        raise ValueError("obiettivo senza metrica")
    data = {"goal_id": goal_id, "value": float(value), "at": now_iso(), "note": note}
    rid = change.insert("measures", data) if change else db.insert("measures", data)
    log("measure", f"{g['name']}: {value:g}")
    return rid


def set_completed(goal_id: str, completed: bool, change: db.Change | None = None) -> None:
    g = goal(goal_id)
    if not g:
        raise KeyError("obiettivo non trovato")
    data = {"completed_at": now_iso() if completed else None}
    (change.update if change else lambda t, k, d: db.update(t, k, d))("goals", goal_id, data)
    log("goal", ("completed · " if completed else "reopened · ") + g["name"])


def set_milestone_done(mid: int, done: bool) -> None:
    db.update("milestones", mid, {"done_at": now_iso() if done else None})


def set_goal_span(goal_id: str, start: str | None, end: str | None) -> None:
    a, b = parse_day(start), parse_day(end)
    if (start and not a) or (end and not b):
        raise ValueError("data non valida")
    if a and b and b < a:
        a, b = b, a
    db.update("goals", goal_id, {"start": a.isoformat() if a else None, "end": b.isoformat() if b else None})


def month_label(month: str) -> str:
    return f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}"


def to_dt(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
