"""What the AI estimates and plans (through claude.ask), with deterministic fallbacks where they make sense.

- estimate_goals: name, complexity, stats, metric, dates, work left and the plan (steps with hours, habit hours,
  dependencies) of the goals of the note (at import); estimate_plans: the plan of stored goals that lack one
- plan_season: a milestone per goal and month within the hours of the season plan (planner/season.py), then the
  current month
- plan_month / plan_week: weekly milestones and daily tasks within the weeks' hours and the daily load
- classify_todo: goal and difficulty of an ad-hoc todo
"""
from concurrent.futures import ThreadPoolExecutor
import json
import re
from datetime import date, timedelta

from . import claude, config, db, game, progression as P, season as SP

STAT_ENUM = list(P.STATS)

ESTIMATE_SYSTEM = """You set up the goals of a personal goal planner with an RPG progression system.
Write every name and step in the same language as the goals' text (English goals: English; Italian goals: Italian). Answer only with the requested JSON.

For each goal return:
- name: a short display name in the same language as the goals' text (English goals: English; Italian goals: Italian) (max 40 characters), e.g. "Laurea entro il 28/02" or "5k sotto 22 minuti" for Italian goals, "Graduate by 28/02" or "5k under 22 minutes" for English ones.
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
""" + "{plan_rules}"

PLAN_RULES = """
The plan of each goal (the planner spreads these hours over the calendar by itself):
- Hours are hours of focused work, not calendar time, for a motivated person working focused, with no buffers or
  safety margins: the planner adds none. AI estimates usually come out 3-5 times too high: stay lean.
  Calibration for this user (a software developer): AWS Solutions Architect Associate 40-60 h in all; learning
  Blind 75 with spaced repetition 40 h; reading a 500-page technical book with notes 25 h; writing a thesis
  chapter 15-25 h; updating CV and LinkedIn 4 h; booking a visit 0.5 h; a small web app MVP 30-50 h.
- steps: the steps listed under the goal in the note, in their order, each with note_index (its number in the list
  given, from 0) and hours. Add steps of yours (note_index null) only where the note's steps leave work out; a goal
  with no steps in the note gets 2-5 steps of yours. Step texts in the same language as the goals' text (English goals: English; Italian goals: Italian), short (max 60 characters).
- habit_hours: for a goal that moves through a routine repeated every week (training, running, gym, a diet,
  saving every month, a daily practice) the hours per week of the routine, with no steps (empty list);
  otherwise null. habit_weeks: how many weeks the routine must last to reach the goal (e.g. "3 mesi di pugilato"
  13, "30 giorni di fila" 5); null when it runs until the deadline or the end of the season.
- depends_on: the keys of goals of this list that must be finished before this one can start (the note says it,
  e.g. "(dipende da 1-5)" = the goals n=1 to n=5 of the same category); otherwise an empty list.
"""
ESTIMATE_SYSTEM = ESTIMATE_SYSTEM.replace("{plan_rules}", PLAN_RULES)

STEP_ITEM = {"type": "object", "additionalProperties": False, "required": ["text", "hours", "note_index"],
             "properties": {"text": {"type": "string"}, "hours": {"type": "number"},
                            "note_index": {"type": ["integer", "null"]}}}
PLAN_PROPS = {"steps": {"type": "array", "items": STEP_ITEM},
              "habit_hours": {"type": ["number", "null"]},
              "habit_weeks": {"type": ["integer", "null"]},
              "depends_on": {"type": "array", "items": {"type": "string"}}}

ESTIMATE_SCHEMA = {
    "type": "object", "required": ["goals"], "additionalProperties": False,
    "properties": {"goals": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["key", "name", "complexity", "stats", "kind", "metric", "tbd", "gold", "skip", "work_left",
                     "start", "end", "steps", "habit_hours", "habit_weeks", "depends_on"],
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
            "start": {"type": ["string", "null"]}, "end": {"type": ["string", "null"]}, **PLAN_PROPS}}}}}
PLANS_SYSTEM = """You estimate the work of the goals of a personal goal planner. Write in the same language as the goals' text (English goals: English; Italian goals: Italian).
Answer only with the requested JSON.
""" + PLAN_RULES
PLANS_SCHEMA = {
    "type": "object", "required": ["goals"], "additionalProperties": False,
    "properties": {"goals": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["key", "steps", "habit_hours", "habit_weeks", "depends_on"],
        "properties": {"key": {"type": "string"}, **PLAN_PROPS}}}}}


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
    if len(note_goals) > 12:
        # whole categories together (dependencies are mostly within one), at most ~12 goals a call, in parallel
        chunks, cur = [], []
        for cat in dict.fromkeys(g["category"] for g in note_goals):
            part = [g for g in note_goals if g["category"] == cat]
            if cur and len(cur) + len(part) > 12:
                chunks.append(cur); cur = []
            cur += part
        chunks.append(cur)
        if len(chunks) > 1:
            with ThreadPoolExecutor(max_workers=4) as ex:
                outs = list(ex.map(lambda c: _estimate_chunk(c, note_goals), chunks))
            result = {k: v for r, _ in outs for k, v in r.items()}
            warns = [w for _, w in outs if w]
            return result, ("; ".join(dict.fromkeys(warns)) if warns else None)
    return _estimate_chunk(note_goals, note_goals)


def _estimate_chunk(note_goals: list[dict], all_goals: list[dict]) -> tuple[dict, str | None]:
    today = config.today()
    lines = goal_lines(note_goals)
    contexts = {g["category"]: g["context"] for g in note_goals if g.get("context")}
    ctx = "".join(f"\nNotes of the category {c} (e.g. the starting situation, use it for metric start values):\n"
                  + "\n".join(f"  {line}" for line in lines_) for c, lines_ in contexts.items())
    prompt = (f"Today is {today.isoformat()}. Goals of the note:\n" + "\n".join(lines) + ctx)
    try:
        out = claude.ask(ESTIMATE_SYSTEM, prompt, ESTIMATE_SCHEMA)
        got = {e["key"]: e for e in out.get("goals", []) if isinstance(e, dict) and e.get("key")}
        result, missing = {}, 0
        keys = {g["key"] for g in all_goals}
        for g in note_goals:
            e = got.get(g["key"])
            if e is None:
                missing += 1
                result[g["key"]] = dict(sanitize_estimate(heuristic_estimate(g), g), plan=None)
            else:
                result[g["key"]] = dict(sanitize_estimate(e, g), plan=sanitize_plan(e, g, keys))
        return result, (f"{missing} goals estimated without AI" if missing else None)
    except claude.ClaudeError as e:
        return ({g["key"]: dict(sanitize_estimate(heuristic_estimate(g), g), plan=None) for g in note_goals},
                f"AI not available: {e}")


def goal_lines(gs: list[dict]) -> list[str]:
    """The goals for a prompt: key, number in the category, priority, text, numbered steps with their dates."""
    lines, n = [], {}
    for g in gs:
        n[g["category"]] = n.get(g["category"], 0) + 1
        steps = "".join(f"\n    {i}. {s['text']}" for i, s in enumerate(g.get("steps") or []))
        lines.append(f"- key={g.get('key') or g['id']} | category={g['category']} | n={n[g['category']]} | "
                     f"{g['priority']} | {g['text']}{steps}")
    return lines


def sanitize_plan(e: dict, g: dict, keys: set) -> dict:
    """The goal's plan from the AI's answer: the note's steps keep their text and date, the AI's are marked."""
    note_steps = g.get("steps") or []
    habit = e.get("habit_hours")
    habit = round(min(40.0, max(0.25, float(habit))), 2) if isinstance(habit, (int, float)) and habit > 0 else None
    steps = []                                      # (note index or None, step)
    for st in e.get("steps") or []:
        try:
            hours = round(min(400.0, max(0.25, float(st.get("hours") or 0))), 2)
        except (TypeError, ValueError):
            continue
        i = st.get("note_index")
        if isinstance(i, int) and 0 <= i < len(note_steps) and i not in {x[0] for x in steps}:
            steps.append((i, {"text": note_steps[i]["text"][:200], "hours": hours, "due": note_steps[i].get("date"),
                              "source": "note"}))
        elif str(st.get("text") or "").strip():
            steps.append((None, {"text": str(st["text"]).strip()[:80], "hours": hours, "due": None, "source": "ai"}))
    if habit:
        steps = []
    else:
        sizes = sorted(x[1]["hours"] for x in steps) or [4.0]
        for i, ns in enumerate(note_steps):            # a note step the AI left out goes back after its predecessor
            if i in {x[0] for x in steps}:
                continue
            at = max([k + 1 for k, x in enumerate(steps) if x[0] is not None and x[0] < i], default=0)
            steps.insert(at, (i, {"text": ns["text"][:200], "hours": sizes[len(sizes) // 2], "due": ns.get("date"),
                                  "source": "note"}))
        if not steps:
            steps = [(None, {"text": "Lavoro sull'obiettivo", "hours": 10.0, "due": None, "source": "ai"})]
    steps = [x[1] for x in steps]
    deps = [d for d in e.get("depends_on") or [] if d in keys and d != (g.get("key") or g.get("id"))]
    hw = e.get("habit_weeks")
    hw = max(1, min(60, int(hw))) if habit and isinstance(hw, (int, float)) and hw > 0 else None
    return {"steps": steps, "habit_hours": habit, "habit_weeks": hw, "depends_on": deps, "estimated_at": game.now_iso()}


def estimate_plans(gs: list[dict]) -> dict:
    """{goal id: plan} for stored goals (without a plan yet). Raises claude.ClaudeError."""
    if not gs:
        return {}
    all_gs = game.goals()
    keys = {g["id"] for g in all_gs}
    prompt = (f"Today is {config.today().isoformat()}. All the goals of the season, for the dependencies:\n"
              + "\n".join(f"- key={g['id']} | {g['category']} | {g['priority']} | {g['name']}" for g in all_gs)
              + "\n\nEstimate these goals:\n" + "\n".join(goal_lines(gs)))
    out = claude.ask(PLANS_SYSTEM, prompt, PLANS_SCHEMA, timeout=max(config.CLAUDE_TIMEOUT, 600))
    got = {e["key"]: e for e in out.get("goals", []) if isinstance(e, dict) and e.get("key")}
    return {g["id"]: sanitize_plan(got.get(g["id"]) or {}, g, keys) for g in gs}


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
planner. Write task and milestone texts in the same language as the goals' text (English goals: English; Italian goals: Italian), short and concrete (max 70 characters), like
"Tesi: rileggere il capitolo 3" for Italian goals, "Thesis: reread chapter 3" for English ones, "Blind 75: Two Sum, Valid Anagram". Answer only with the requested JSON.

Rules:
- The hours of each goal in each period are already decided by the planner: they are a budget. Plan what fits in
  those hours, as early as possible; never promise more work than the hours allow, and never pad.
- A milestone is a concrete, checkable result (done or not done at the end of the period), not an activity.
- Respect the daily load given: the number of tasks per work day and no planned tasks on rest days.
- Goals with a metric (kind m) progress through measures: give their tasks a metric_delta only when doing the
  task moves the number by a known amount (e.g. +1 problem solved, +20 words); otherwise null.
- Tasks of goals without a metric need a difficulty in points: 1, 2, 3, 5 or 8 (1 = a quick errand, 8 = a big
  piece of work), and minutes of focused work.
- work_left: for each goal you plan, the total difficulty still left after this period, in the same points.
- Never repeat tasks already done. Use only the goal ids given.
"""

TASK_ITEM = {"type": "object", "additionalProperties": False,
             "required": ["day", "goal_id", "text", "minutes", "difficulty", "metric_delta"],
             "properties": {"day": {"type": "string"}, "goal_id": {"type": ["string", "null"]},
                            "text": {"type": "string"}, "minutes": {"type": "integer"},
                            "difficulty": {"type": "integer", "enum": list(P.DIFFICULTIES)},
                            "metric_delta": {"type": ["number", "null"]}}}
MONTH_MS_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "month", "text"],
                 "properties": {"goal_id": {"type": "string"}, "month": {"type": "string"}, "text": {"type": "string"}}}
SEASON_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "milestones"],
                 "properties": {"summary": {"type": "string"},
                                "milestones": {"type": "array", "items": MONTH_MS_ITEM}}}
MILESTONE_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "week", "text"],
                  "properties": {"goal_id": {"type": "string"}, "week": {"type": ["string", "null"]},
                                 "text": {"type": "string"}}}
WORK_ITEM = {"type": "object", "additionalProperties": False, "required": ["goal_id", "work_left"],
             "properties": {"goal_id": {"type": "string"}, "work_left": {"type": "integer"}}}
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


DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load_text(mode_id: str | None) -> str:
    m = SP.mode(mode_id)
    rest = ", ".join(DAY_NAMES[i] for i in m["rest"]) or "none"
    return (f"Daily load (difficulty {m['name']}): {m['tasks'][0]}-{m['tasks'][1]} planned tasks and about "
            f"{m['hours']:g} hours of focused work per work day; rest days with no planned tasks: {rest}.")


def _names() -> dict:
    return {g["id"]: g["name"] for g in game.goals()}


def _budget(row: dict, names: dict, habits=()) -> str:
    return ", ".join(f"{names.get(gid, gid)} [{gid}] {h:g} h" + (" (habit)" if gid in habits else "")
                     for gid, h in sorted(row.items(), key=lambda x: -x[1])) or "none"


def _active_steps(plan: dict, gid: str, a: str, b: str) -> list[dict]:
    return [st for st in (plan.get("steps") or {}).get(gid, [])
            if st.get("start") and st["start"] <= b and (st.get("end") or "9999") >= a]


def plan_season(instructions: str = "") -> dict:
    """The whole season: the packer's hours (already in the payload), a milestone per goal and month written by
    the AI within those hours, then the weekly milestones and this week's tasks of the current month."""
    today = config.today()
    mode_id = game.difficulty() or "hunter"
    plan = game.pack_now(mode_id)
    names = _names()
    months = SP.month_hours(plan["weeks"])
    habits = set(plan.get("habits") or [])
    blocks = []
    for mo in sorted(months):
        row = {gid: h for gid, h in months[mo].items() if gid not in habits}
        if not row:
            continue
        first, last = f"{mo}-01", f"{mo}-31"
        lines = []
        for gid, h in sorted(row.items(), key=lambda x: -x[1]):
            st = _active_steps(plan, gid, first, last)
            lines.append(f"  - {names.get(gid, gid)} [{gid}] {h:g} h; steps: "
                         + ("; ".join(f"{x['text']} ({x['hours']:g} h{', due ' + x['due'] if x.get('due') else ''})" for x in st) or "-"))
        blocks.append(f"{game.month_label(mo)} ({mo}):\n" + "\n".join(lines))
    prompt = (f"{context(today)}\n\nThe season plan: hours of focused work per goal and month, with the steps the "
              f"planner puts in that month.\n" + "\n".join(blocks)
              + "\n\nFor every goal in every month above write one milestone (two only for 25 h or more): what is "
              "finished at the end of that month with those hours. month = YYYY-MM. Habits are not listed: skip them."
              + (f"\n\nThe user asks: {instructions}" if instructions else ""))
    out = claude.ask(PLAN_SYSTEM, prompt, SEASON_SCHEMA, timeout=max(config.CLAUDE_TIMEOUT, 900))
    ids = set(names)
    month_ms = [{"goal_id": m["goal_id"], "month": m["month"][:7], "week": None, "text": str(m["text"]).strip()[:200]}
                for m in out.get("milestones") or []
                if m.get("goal_id") in ids and str(m.get("month") or "")[:7] in months and str(m.get("text") or "").strip()]
    cur = today.strftime("%Y-%m")
    month = plan_month(cur, instructions, plan=plan,
                       month_ms=[m for m in month_ms if m["month"] == cur])
    return dict(month, kind="season", season=game.season(), difficulty=mode_id, month_milestones=month_ms,
                summary=(str(out.get("summary") or "")[:400] + " " + month.get("summary", "")).strip()[:900])


def plan_month(month: str, instructions: str = "", plan: dict | None = None, month_ms: list | None = None) -> dict:
    """A proposal payload for the month: weekly milestones within the weeks' hours, the tasks of the week to plan."""
    y, m = int(month[:4]), int(month[5:7])
    first = date(y, m, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    today = config.today()
    mode_id = game.difficulty() or "hunter"
    plan = plan or game.pack_now(mode_id)
    names = _names()
    # the weeks still to come of the month; the week to fill with tasks: the current one if the month is running
    weeks = [w for w in game.weeks_of_month(month) if date.fromisoformat(w) + timedelta(days=6) >= today]
    if first <= today <= last and game.monday(today).isoformat() not in weeks:
        weeks.insert(0, game.monday(today).isoformat())
    wk = game.monday(today) if first <= today <= last else game.monday(first)
    wk_end = wk + timedelta(days=6)
    if month_ms is None:
        month_ms = [{"goal_id": x["goal_id"], "text": x["text"]} for x in
                    db.q("SELECT goal_id, text FROM milestones WHERE month=? AND week IS NULL AND done_at IS NULL", (month,))]
    mtext = "\n".join(f"- {names.get(x['goal_id'], x['goal_id'])} [{x['goal_id']}]: {x['text']}" for x in month_ms) or "none"
    habits = set(plan.get("habits") or [])
    budget = "\n".join(f"- week of {w}: {_budget((plan.get('weeks') or {}).get(w, {}), names, habits)}" for w in weeks)
    prompt = (f"{context(today)}\n\n{load_text(mode_id)}\n\nPlan {game.month_label(month)} ({first} to {last}).\n"
              f"Milestones of the month:\n{mtext}\n"
              f"Hours per goal in each week (the budget):\n{budget}\n"
              f"1. milestones: for each goal with hours in a week, one milestone for that week (week = its Monday), "
              f"leading to the milestones of the month. Habits get tasks but no milestones.\n"
              f"2. tasks: daily tasks for the week {wk} – {wk_end} only, not before {today}, within that week's hours.\n"
              f"Tasks already in that week:\n{_existing_tasks(wk, wk_end)}\n"
              + (f"\nThe user asks: {instructions}\n" if instructions else ""))
    out = claude.ask(PLAN_SYSTEM, prompt, WEEK_SCHEMA)
    res = clean_plan(out, month=month, week=wk.isoformat(), weeks=weeks)
    return dict(res, plan=plan, difficulty=mode_id)


def plan_week(week: str, instructions: str = "") -> dict:
    wk = game.monday(game.parse_day(week) or config.today())
    wk_end = wk + timedelta(days=6)
    today = config.today()
    month = wk.strftime("%Y-%m")
    mode_id = game.difficulty() or "hunter"
    plan = game.pack_now(mode_id, start=max(today, wk))
    names = _names()
    ms = game.roadmap_view()["milestones"]
    mtext = "\n".join(f"- {m['goal']}: {m['text']}" for m in ms if m["week"] == wk.isoformat()) or "none"
    month_text = "\n".join(f"- {m['goal']}: {m['text']}" for m in ms if m["month"] == month and not m["week"]) or "none"
    prompt = (f"{context(today)}\n\n{load_text(mode_id)}\n\nPlan the week {wk} – {wk_end} with daily tasks "
              f"(not before {today}).\n"
              f"Hours per goal this week (the budget): "
              f"{_budget((plan.get('weeks') or {}).get(wk.isoformat(), {}), names, set(plan.get('habits') or []))}\n"
              f"Milestones of the month:\n{month_text}\n"
              f"Milestones already set for this week:\n{mtext}\n"
              f"Tasks already in the week (keep the done ones, you may replace the open ones):\n"
              f"{_existing_tasks(wk, wk_end)}\n"
              f"Return milestones only if the week has none yet (week = {wk}); habits get none.\n"
              + (f"\nThe user asks: {instructions}\n" if instructions else ""))
    out = claude.ask(PLAN_SYSTEM, prompt, WEEK_SCHEMA)
    res = clean_plan(out, month=month, week=wk.isoformat(), weeks=[wk.isoformat()])
    return dict(res, plan=plan, difficulty=mode_id)


def fit_days(tasks: list[dict], wk: date, mode_id: str | None, keep: dict | None = None) -> list[dict]:
    """The daily load in code: no planned task on rest days, at most the difficulty's tasks per day; the extra
    ones move to the next work day of the week with room (else the previous one), or are dropped."""
    m = SP.mode(mode_id)
    today = config.today()
    cap = m["tasks"][1]
    days = [wk + timedelta(days=i) for i in range(7)]
    open_days = [d for d in days if d >= today and d.weekday() not in m["rest"]]
    count = {d.isoformat(): (keep or {}).get(d.isoformat(), 0) for d in days}
    out = []
    for t in sorted(tasks, key=lambda t: t["day"]):
        d = date.fromisoformat(t["day"])
        cands = [x for x in open_days if x >= d] + [x for x in reversed(open_days) if x < d]
        for x in cands:
            if count[x.isoformat()] < cap:
                count[x.isoformat()] += 1
                out.append(dict(t, day=x.isoformat()))
                break
    return out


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
    keep = {}
    for t in game.tasks_between(wk, wk + timedelta(days=6)):
        if t["done_at"] or t["source"] != "plan":
            keep[t["day"]] = keep.get(t["day"], 0) + 1
    tasks = fit_days(tasks, wk, game.difficulty(), keep)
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
