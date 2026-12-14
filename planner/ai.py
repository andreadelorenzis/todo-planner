"""What the AI estimates and plans (through claude.ask), with deterministic fallbacks where they make sense.

- estimate_goals: name, complexity, stats, metric, dates, work left of the goals of the note (at import)
- plan_month / plan_week: milestones and tasks with difficulty, returned as proposal payloads
- classify_todo: goal and difficulty of an ad-hoc todo
"""
import json
import re
from datetime import date, timedelta

from . import claude, config, game, progression as P

STAT_ENUM = list(P.STATS)

ESTIMATE_SYSTEM = """You set up the goals of a personal goal planner with an RPG progression system.
The user writes the goals in Italian: keep names in Italian. Answer only with the requested JSON.

For each goal return:
- name: a short Italian display name (max 40 characters), e.g. "Laurea entro il 28/02", "5k sotto 22 minuti".
- complexity: 1 low, 2 medium, 3 high: how much work and time the goal needs. Calibration: finishing a degree
  or passing a professional certification 3; saving +50% of net worth in a year 2; cutting 3 minutes from a 5k
  time 2; preparing a CV and interview stories 2; booking a medical visit or keeping a 30-day routine 1.
- stats: the stats the goal trains (0, 1 or 2; two means half each). Defaults by category: Career and Knowledge INT;
  Palestra/Gym STR (key FOR); Corsa/Running AGI; Looksmaxxing and Vita sociale CHA (key CAR); Experiences and
  Hobbies SPI; Finances none (empty list: the goal gives level XP only). Known exceptions: a SWE job and a
  software app give INT only; interview preparation INT+CAR; a software project for an instrument and learning a
  foreign language INT+SPI; boxing and muay thai FOR+AGI; climbing AGI.
- kind: "m" when progress is a number measured over time that moves gradually (net worth, a time, a weight, a
  count of problems, words, dates, days or months in a row), otherwise "t" (progress from tasks). A job offer, a
  salary, an exam, a booking or a trip are "t". A goal whose target is still to be defined is "t".
- metric (kind m only): start (the value now, or null if the note does not say it), target, unit (short, English),
  fmt: "n" number, "eur" money in euro, "time" seconds (for times like 22 min: 1320), "kg", "cm".
  Lower-is-better goals simply have target < start.
- tbd: true when the target itself is still to be defined ("da definire", "..."); details like a duration to
  decide do not count.
- gold: true only for the net-worth goal (the money the user has).
- skip: a short reason when the line only points to another goal of the note (e.g. "vedi Vita sociale"), else null.
- work_left: total difficulty of the work still to do, in points where one task is 1, 2, 3, 5 or 8
  (a typical goal: 15-60).
- start, end: ISO dates for the roadmap only when the text gives a date or a time window: end = the deadline
  (for a window, its end), start = when work should start (not before today); otherwise both null.
"""

ESTIMATE_SCHEMA = {
    "type": "object", "required": ["goals"], "additionalProperties": False,
    "properties": {"goals": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["key", "name", "complexity", "stats", "kind", "metric", "tbd", "gold", "skip", "work_left",
                     "start", "end"],
        "properties": {
            "key": {"type": "string"}, "name": {"type": "string"},
            "complexity": {"type": "integer", "enum": [1, 2, 3]},
            "stats": {"type": "array", "items": {"type": "string", "enum": STAT_ENUM}, "maxItems": 2},
            "kind": {"type": "string", "enum": ["t", "m"]},
            "metric": {"anyOf": [{"type": "null"}, {"type": "object", "additionalProperties": False,
                                                    "required": ["start", "target", "unit", "fmt"],
                                                    "properties": {"start": {"type": ["number", "null"]},
                                                                   "target": {"type": "number"},
                                                                   "unit": {"type": "string"},
                                                                   "fmt": {"type": "string",
                                                                           "enum": ["n", "eur", "time", "kg", "cm"]}}}]},
            "tbd": {"type": "boolean"}, "gold": {"type": "boolean"},
            "skip": {"type": ["string", "null"]},
            "work_left": {"type": "integer"},
            "start": {"type": ["string", "null"]}, "end": {"type": ["string", "null"]}}}}}}


def _short_name(text: str) -> str:
    t = re.split(r"[(:,]", text)[0].strip()
    t = re.sub(r"\s+entro il .*$", "", t)
    return (t[:40].rsplit(" ", 1)[0] + "…") if len(t) > 42 else t


def heuristic_estimate(g: dict) -> dict:
    """Used when Claude is not reachable: neutral values the user can fix later."""
    text = g["text"]
    low = text.lower()
    gold = g["category"].lower() == "finances" and "patrimonio" in low
    metric = None
    if gold:
        nums = [float(n) * 1000 for n in re.findall(r"(\d+)k", low)]
        if nums:
            metric = {"start": None, "target": nums[0], "unit": "€", "fmt": "eur"}
    today = config.today()
    end = g.get("deadline")
    return {"key": g["key"], "name": _short_name(text), "complexity": 2, "stats": list(P.default_shares(g["category"])),
            "kind": "m" if metric else "t", "metric": metric, "tbd": g["tbd"], "gold": gold,
            "skip": "points to another goal" if "(vedi " in low else None, "work_left": 26,
            "start": today.isoformat() if end else None, "end": end}


def estimate_goals(note_goals: list[dict]) -> tuple[dict, str | None]:
    """{key: estimate} for the goals; falls back to heuristics (and says why) when Claude fails."""
    if not note_goals:
        return {}, None
    today = config.today()
    lines, contexts = [], {}
    for g in note_goals:
        steps = "".join(f"\n    - {s['text']}" for s in g["steps"])
        lines.append(f"- key={g['key']} | category={g['category']} | {g['priority']} | {g['text']}{steps}")
        if g.get("context"):
            contexts[g["category"]] = g["context"]
    ctx = "".join(f"\nNotes of the category {c} (e.g. the starting situation, use it for metric start values):\n"
                  + "\n".join(f"  {line}" for line in lines_) for c, lines_ in contexts.items())
    prompt = (f"Today is {today.isoformat()}. Goals of the note:\n" + "\n".join(lines) + ctx)
    try:
        out = claude.ask(ESTIMATE_SYSTEM, prompt, ESTIMATE_SCHEMA)
        got = {e["key"]: e for e in out.get("goals", []) if isinstance(e, dict) and e.get("key")}
        result, missing = {}, 0
        for g in note_goals:
            e = got.get(g["key"])
            if e is None:
                missing += 1
                e = heuristic_estimate(g)
            result[g["key"]] = sanitize_estimate(e, g)
        return result, (f"{missing} goals estimated without AI" if missing else None)
    except claude.ClaudeError as e:
        return {g["key"]: sanitize_estimate(heuristic_estimate(g), g) for g in note_goals}, f"AI not available: {e}"


def _iso(s) -> str | None:
    d = game.parse_day(s)
    return d.isoformat() if d else None


def sanitize_estimate(e: dict, g: dict) -> dict:
    stats = [s for s in (e.get("stats") or []) if s in P.STATS][:2]
    metric = e.get("metric") if e.get("kind") == "m" and isinstance(e.get("metric"), dict) and not e.get("tbd") else None
    if metric is not None:
        try:
            metric = {"start": None if metric.get("start") is None else float(metric["start"]),
                      "target": float(metric["target"]), "unit": str(metric.get("unit") or "")[:20],
                      "fmt": metric.get("fmt") if metric.get("fmt") in ("n", "eur", "time", "kg", "cm") else "n"}
        except (TypeError, ValueError, KeyError):
            metric = None
    if metric is not None and metric["start"] is not None and metric["start"] == metric["target"]:
        metric = None
    start, end = _iso(e.get("start")), _iso(e.get("end"))
    if start and end and end < start:
        start, end = end, start
    if bool(start) != bool(end):
        start = start or (config.today().isoformat() if end else None)
        end = end or None
        if not end:
            start = None
    return {"name": (str(e.get("name") or "").strip() or _short_name(g["text"]))[:60],
            "complexity": min(3, max(1, int(e.get("complexity") or 2))),
            "shares": {s: 1.0 / len(stats) for s in stats},
            "kind": "m" if metric else "t", "metric": metric, "tbd": bool(e.get("tbd")),
            "gold": bool(e.get("gold")) and bool(metric), "skip": e.get("skip") or None,
            "work_left": max(1, min(400, int(e.get("work_left") or 26))), "start": start, "end": end}


# ---------------------------------------------------------------- planning

PLAN_SYSTEM = """You plan the goals of the user, a software developer studying for a degree, in an RPG-style goal
planner. Write task and milestone texts in Italian, short and concrete (max 70 characters), like
"Tesi: rileggere il capitolo 3" or "Blind 75: Two Sum, Valid Anagram". Answer only with the requested JSON.

Rules:
- Respect deadlines and priorities (P1 first). Spread the work; keep days realistic (weekday evenings about
  1-2 hours of goal work, weekends more) and leave some days lighter.
- Goals with a metric (kind m) progress through measures: give their tasks a metric_delta only when doing the
  task moves the number by a known amount (e.g. +1 problem solved, +20 words); otherwise null.
- Tasks of goals without a metric need a difficulty in points: 1, 2, 3, 5 or 8 (1 = a quick errand, 8 = a big
  piece of work).
- work_left: for each goal you plan, the total difficulty still left after this period, in the same points.
- Never repeat tasks already done. Use only the goal ids given.
"""

TASK_ITEM = {"type": "object", "additionalProperties": False,
             "required": ["day", "goal_id", "text", "minutes", "difficulty", "metric_delta"],
             "properties": {"day": {"type": "string"}, "goal_id": {"type": ["string", "null"]},
                            "text": {"type": "string"}, "minutes": {"type": "integer"},
                            "difficulty": {"type": "integer", "enum": list(P.DIFFICULTIES)},
                            "metric_delta": {"type": ["number", "null"]}}}
MILESTONE_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "week", "text"],
                  "properties": {"goal_id": {"type": "string"}, "week": {"type": ["string", "null"]},
                                 "text": {"type": "string"}}}
WORK_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "work_left"],
             "properties": {"goal_id": {"type": "string"}, "work_left": {"type": "integer"}}}
SPAN_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "start", "end"],
             "properties": {"goal_id": {"type": "string"}, "start": {"type": "string"}, "end": {"type": "string"}}}

MONTH_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["summary", "milestones", "tasks", "work_left", "spans"],
                "properties": {"summary": {"type": "string"},
                               "milestones": {"type": "array", "items": MILESTONE_ITEM},
                               "tasks": {"type": "array", "items": TASK_ITEM},
                               "work_left": {"type": "array", "items": WORK_ITEM},
                               "spans": {"type": "array", "items": SPAN_ITEM}}}
WEEK_SCHEMA = {"type": "object", "additionalProperties": False,
               "required": ["summary", "milestones", "tasks", "work_left"],
               "properties": {"summary": {"type": "string"},
                              "milestones": {"type": "array", "items": MILESTONE_ITEM},
                              "tasks": {"type": "array", "items": TASK_ITEM},
                              "work_left": {"type": "array", "items": WORK_ITEM}}}


def context(today: date | None = None) -> str:
    """The goals with progress, dates and work left, for the planning prompts and the assistant."""
    today = today or config.today()
    gv = game.goals_view()
    out = [f"Today: {today.isoformat()} ({today.strftime('%A')})."]
    for g in gv["goals"]:
        prog = f"{100 * g['xp'] / g['max']:.0f}%" if g["max"] else "0%"
        bits = [f"id={g['id']}", g["priority"], g["category"], g["name"], f"progress {prog}"]
        if g["done"]:
            bits.append("COMPLETED")
        if g["kind"] in ("m", "m0"):
            bits.append(f"metric {g['metric_text']}")
        else:
            bits.append(f"work_left {g['work_left']}")
        if g["start"] and g["end"]:
            bits.append(f"roadmap {g['start']}→{g['end']}")
        if g["deadline"]:
            bits.append(f"deadline {g['deadline']}")
        if g["tbd"]:
            bits.append("target to define")
        line = " | ".join(bits) + f"\n    note: {g['text']}"
        for s in g["steps"]:
            line += f"\n    - {s['text']}"
        out.append(line)
    return "\n".join(out)


def _existing_tasks(a: date, b: date) -> str:
    rows = game.tasks_between(a, b)
    if not rows:
        return "none"
    return "\n".join(f"- {t['day']} [{'done' if t['done_at'] else 'open'}] {t['text']} (goal {t['goal_id'] or '-'})"
                     for t in rows)


def plan_month(month: str, instructions: str = "") -> dict:
    """A proposal payload for the month: weekly milestones, the tasks of the first week to plan, work left."""
    y, m = int(month[:4]), int(month[5:7])
    first = date(y, m, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    today = config.today()
    weeks = game.weeks_of_month(month)
    # the week to fill with daily tasks: the current one if the month is running, else the first of the month
    wk = game.monday(today) if first <= today <= last else game.monday(first)
    wk_end = wk + timedelta(days=6)
    prompt = (f"{context(today)}\n\nPlan the month {game.month_label(month)} ({first} to {last}).\n"
              f"Weeks of the month (Mondays): {', '.join(weeks)}.\n"
              f"1. milestones: for each goal to work on this month, one milestone per week (week = its Monday) "
              f"and optionally one for the whole month (week null).\n"
              f"2. tasks: daily tasks for the week {wk} – {wk_end} only, not before {today}.\n"
              f"3. spans: roadmap start/end dates for goals that have a deadline but no roadmap yet.\n"
              f"Tasks already in that week:\n{_existing_tasks(wk, wk_end)}\n"
              + (f"\nThe user asks: {instructions}\n" if instructions else ""))
    out = claude.ask(PLAN_SYSTEM, prompt, MONTH_SCHEMA)
    return clean_plan(out, month=month, week=wk.isoformat(), weeks=weeks)


def plan_week(week: str, instructions: str = "") -> dict:
    wk = game.monday(game.parse_day(week) or config.today())
    wk_end = wk + timedelta(days=6)
    today = config.today()
    month = wk.strftime("%Y-%m")
    ms = game.roadmap_view()["milestones"]
    mtext = "\n".join(f"- {m['goal']}: {m['text']}" for m in ms if m["week"] == wk.isoformat()) or "none"
    prompt = (f"{context(today)}\n\nPlan the week {wk} – {wk_end} with daily tasks (not before {today}).\n"
              f"Milestones already set for this week:\n{mtext}\n"
              f"Tasks already in the week (keep the done ones, you may replace the open ones):\n"
              f"{_existing_tasks(wk, wk_end)}\n"
              f"Return milestones only if the week has none yet (week = {wk}).\n"
              + (f"\nThe user asks: {instructions}\n" if instructions else ""))
    out = claude.ask(PLAN_SYSTEM, prompt, WEEK_SCHEMA)
    return clean_plan(out, month=month, week=wk.isoformat(), weeks=[wk.isoformat()])


def clean_plan(out: dict, month: str, week: str, weeks: list[str]) -> dict:
    ids = {g["id"] for g in game.goals()}
    wk = date.fromisoformat(week)
    today = config.today()
    tasks = []
    for t in out.get("tasks") or []:
        d = game.parse_day(t.get("day"))
        if not d or d < max(wk, today) or d > wk + timedelta(days=6) or not str(t.get("text") or "").strip():
            continue
        gid = t.get("goal_id") if t.get("goal_id") in ids else None
        tasks.append({"day": d.isoformat(), "goal_id": gid, "text": str(t["text"]).strip()[:200],
                      "minutes": max(5, min(600, int(t.get("minutes") or 30))),
                      "difficulty": game.normalize_difficulty(t.get("difficulty")),
                      "metric_delta": t.get("metric_delta") if isinstance(t.get("metric_delta"), (int, float)) else None})
    mss = []
    for m in out.get("milestones") or []:
        if m.get("goal_id") not in ids or not str(m.get("text") or "").strip():
            continue
        w = m.get("week")
        w = game.monday(game.parse_day(w)).isoformat() if game.parse_day(w) else None
        if w is not None and w not in weeks:
            continue
        mss.append({"goal_id": m["goal_id"], "week": w, "month": month, "text": str(m["text"]).strip()[:200]})
    work = [{"goal_id": w["goal_id"], "work_left": max(1, min(400, int(w.get("work_left") or 1)))}
            for w in out.get("work_left") or [] if w.get("goal_id") in ids]
    spans = []
    for s in out.get("spans") or []:
        a, b = game.parse_day(s.get("start")), game.parse_day(s.get("end"))
        if s.get("goal_id") in ids and a and b:
            spans.append({"goal_id": s["goal_id"], "start": min(a, b).isoformat(), "end": max(a, b).isoformat()})
    return {"month": month, "week": week, "weeks": weeks, "summary": str(out.get("summary") or "")[:600],
            "tasks": tasks, "milestones": mss, "work_left": work, "spans": spans}


CLASSIFY_SCHEMA = {"type": "object", "additionalProperties": False,
                   "required": ["goal_id", "difficulty", "metric_delta"],
                   "properties": {"goal_id": {"type": ["string", "null"]},
                                  "difficulty": {"type": "integer", "enum": list(P.DIFFICULTIES)},
                                  "metric_delta": {"type": ["number", "null"]}}}


def classify_todo(text: str) -> dict | None:
    """The goal an ad-hoc todo belongs to, with its difficulty; None if it belongs to none."""
    gs = game.goals()
    if not gs:
        return None
    lst = "\n".join(f"- id={g['id']} | {g['category']} | {g['name']} | {g['text'][:120]}"
                    + (" | metric" if g.get("kind") == "m" else "") for g in gs if not g.get("completed_at"))
    prompt = (f"Goals:\n{lst}\n\nTodo: {text}\n\nWhich goal does this todo move forward? goal_id null if none "
              f"(an errand unrelated to the goals). difficulty 1, 2, 3, 5 or 8. metric_delta: for a metric goal, "
              f"how much the todo moves the number if known, else null.")
    out = claude.ask(PLAN_SYSTEM, prompt, CLASSIFY_SCHEMA, timeout=120)
    ids = {g["id"] for g in gs}
    if out.get("goal_id") not in ids:
        return None
    return {"goal_id": out["goal_id"], "difficulty": game.normalize_difficulty(out.get("difficulty")),
            "metric_delta": out.get("metric_delta") if isinstance(out.get("metric_delta"), (int, float)) else None}


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False)
