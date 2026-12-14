"""Tools shared by the assistant chat and the MCP server. Read tools answer from the database; write tools never
change it: they create a proposal that the user approves in the app."""
import threading
from datetime import timedelta

from . import ai, claude, config, db, game, proposals


def _status(_a, _s):
    st = game.status()
    return {"level": st["level"], "max_level": st["lmax"], "season": st["season"],
            "class": (st["cls"] or {}).get("name"), "rank": (st["cls"] or {}).get("rank_name"),
            "stats": {s["key"]: f"{s['v']}/{s['cap']}" for s in st["stats"]},
            "gold": (st["gold"] or {}).get("value"), "goals": st["goals"], "completed": st["completed"]}


def _goals(a, _s):
    gv = game.goals_view()["goals"]
    if a.get("category"):
        gv = [g for g in gv if g["category"].lower() == str(a["category"]).lower()]
    return [{"id": g["id"], "name": g["name"], "priority": g["priority"], "category": g["category"],
             "progress": round(g["xp"] / g["max"], 3) if g["max"] else 0, "xp": g["xp"], "max_xp": g["max"],
             "metric": g["metric_text"] or None, "work_left": g["work_left"] if g["kind"] == "t" else None,
             "deadline": g["deadline"], "roadmap": [g["start"], g["end"]] if g["start"] else None,
             "completed": g["done"], "note": g["text"], "steps": [s["text"] for s in g["steps"]]} for g in gv]


def _day(a, _s):
    d = game.parse_day(a.get("date")) or config.today()
    return game.today_view(d)


def _week(a, _s):
    return game.week_view(game.parse_day(a.get("week")) or config.today())


def _roadmap(a, _s):
    r = game.roadmap_view()
    month = a.get("month")
    ms = [m for m in r["milestones"] if not month or m["month"] == month]
    return {"months": r["months"], "goals": r["rows"], "undated_goals": [u["id"] for u in r["undated"]],
            "milestones": ms, "difficulty": r["difficulty"], "hours_per_month": r["month_hours"],
            "steps": r["steps"], "finish": r["finish"], "warnings": r["warnings"]}


def _proposals(a, _s):
    return proposals.listing(a.get("status") or "pending", 30)


def _propose(kind):
    def run(a, source):
        p = proposals.create(kind, a, source)
        return {"proposal": p["id"], "title": p["title"], "status": "pending approval in the app"}
    return run


def _week_plan(a, source):
    wk = game.monday(game.parse_day(a.get("week")) or config.today())
    payload = ai.clean_plan({"tasks": a.get("tasks") or [], "milestones": a.get("milestones") or [],
                             "work_left": a.get("work_left") or [], "summary": a.get("summary") or ""},
                            month=wk.strftime("%Y-%m"), week=wk.isoformat(), weeks=[wk.isoformat()])
    if not payload["tasks"] and not payload["milestones"]:
        return {"error": "no valid task or milestone (days must be inside the week and not in the past)"}
    p = proposals.create("week_plan", payload, source)
    return {"proposal": p["id"], "title": p["title"], "status": "pending approval in the app"}


_jobs_lock = threading.Lock()


def ensure_estimates() -> int:
    """The AI estimates the steps and hours of the goals that have none yet (goals imported before the season
    plan existed, or estimated without AI). They are estimates like those of the import: stored directly."""
    gs = game.unestimated()
    for i in range(0, len(gs), 12):
        part = gs[i:i + 12]
        plans = ai.estimate_plans(part)
        with db.tx():
            for gid, plan in plans.items():
                db.update("goals", gid, {"plan": plan})
    return len(gs)


def running(kind: str) -> bool:
    return db.q1("SELECT COUNT(*) n FROM jobs WHERE kind=? AND status='running' AND started_at>=?",
                 (kind, (config.now() - timedelta(minutes=30)).replace(microsecond=0).isoformat()))["n"] > 0


def start_plan_job(scope: str, period: str, instructions: str, source: str) -> dict:
    """Runs the planner in the background; the plan arrives as a proposal.
    scope: season | month | week | estimate (only the steps and hours of goals without them)."""
    why = claude.available()
    if why:
        return {"error": why}
    if scope in ("season", "estimate") and (running("plan_season") or running("plan_estimate")):
        return {"error": "the planner is already working on the season"}
    jid = db.insert("jobs", {"kind": f"plan_{scope}", "started_at": game.now_iso(), "status": "running",
                             "detail": period})

    def work():
        try:
            if scope in ("season", "estimate"):
                ensure_estimates()
            if scope == "estimate":
                detail = "estimates ready"
            else:
                if scope == "season":
                    p = proposals.create("season_plan", ai.plan_season(instructions), source)
                elif scope == "month":
                    p = proposals.create("month_plan", ai.plan_month(period, instructions), source)
                else:
                    p = proposals.create("week_plan", ai.plan_week(period, instructions), source)
                detail = f"proposal {p['id']}"
            db.update("jobs", jid, {"status": "done", "finished_at": game.now_iso(), "detail": detail})
        except Exception as e:
            db.update("jobs", jid, {"status": "failed", "finished_at": game.now_iso(), "detail": str(e)[:300]})
            print(f"[plan] {e!r}", flush=True)

    threading.Thread(target=work, daemon=True).start()
    return {"job": jid, "status": "the planner is working: the plan will appear in Proposals in a minute or two"}


def _request_plan(a, source):
    scope = a.get("scope") if a.get("scope") in ("week", "month", "season") else "week"
    today = config.today()
    if scope == "season":
        if not game.difficulty():
            return {"error": "the user has not chosen a difficulty yet: ask them to choose it in the app"}
        period = str(game.season())
    elif scope == "month":
        period = str(a.get("period") or today.strftime("%Y-%m"))[:7]
        if not game.parse_day(period + "-01"):
            return {"error": "period must be YYYY-MM"}
    else:
        d = game.parse_day(a.get("period")) or today
        period = game.monday(d).isoformat()
    return start_plan_job(scope, period, str(a.get("instructions") or ""), source)


S = {"type": "string"}
I = {"type": "integer"}
N = {"type": "number"}
TASK_ARGS = {"text": S, "day": {"type": "string", "description": "YYYY-MM-DD"},
             "goal_id": {"type": ["string", "null"]}, "minutes": I,
             "difficulty": {"type": "integer", "description": "1, 2, 3, 5 or 8"},
             "metric_delta": {"type": ["number", "null"], "description": "for metric goals: how much the task moves the number"}}

TOOLS = [
    {"name": "get_status", "write": False, "fn": _status,
     "description": "Level, class, rank, stats (value/cap), gold (net worth) of the character.",
     "params": {}},
    {"name": "list_goals", "write": False, "fn": _goals,
     "description": "The goals of the season with priority, progress, XP, metric, work left (difficulty points), "
                    "deadline, roadmap span and the text of the note. Optional category filter.",
     "params": {"category": S}},
    {"name": "get_day", "write": False, "fn": _day,
     "description": "Tasks of a day (default today) with XP; undone tasks of the last week come along.",
     "params": {"date": {"type": "string", "description": "YYYY-MM-DD"}}},
    {"name": "get_week", "write": False, "fn": _week,
     "description": "Tasks day by day and milestones of the week containing the given date (default this week).",
     "params": {"week": {"type": "string", "description": "any date of the week, YYYY-MM-DD"}}},
    {"name": "get_roadmap", "write": False, "fn": _roadmap,
     "description": "Months of the season, goals on the roadmap (start/end), undated goals, milestones (optionally of one month YYYY-MM).",
     "params": {"month": S}},
    {"name": "list_proposals", "write": False, "fn": _proposals,
     "description": "Proposals by status: pending (default), approved, rejected, failed, undone.",
     "params": {"status": S}},
    {"name": "add_todo", "write": True, "fn": _propose("add_todo"),
     "description": "Proposes a new todo/task. Link it to a goal (goal_id) to give XP; difficulty 1-8 for goals without metric.",
     "params": TASK_ARGS, "required": ["text"]},
    {"name": "update_task", "write": True, "fn": _propose("update_task"),
     "description": "Proposes changing an open task: text, day (move), goal, minutes, difficulty. Done tasks never change.",
     "params": dict(TASK_ARGS, task_id=I), "required": ["task_id"]},
    {"name": "delete_task", "write": True, "fn": _propose("delete_task"),
     "description": "Proposes deleting an open task.", "params": {"task_id": I}, "required": ["task_id"]},
    {"name": "propose_week_plan", "write": True, "fn": _week_plan,
     "description": "Proposes a full plan for one week written by you: daily tasks (replacing the open planned tasks "
                    "of that week from today on), weekly milestones, work left per goal. For small changes prefer "
                    "add_todo / update_task / delete_task.",
     "params": {"week": {"type": "string", "description": "the Monday, YYYY-MM-DD"},
                "tasks": {"type": "array", "items": {"type": "object", "properties": TASK_ARGS}},
                "milestones": {"type": "array", "items": {"type": "object", "properties": {
                    "goal_id": S, "week": S, "text": S}}},
                "work_left": {"type": "array", "items": {"type": "object", "properties": {"goal_id": S, "work_left": I}}},
                "summary": S},
     "required": ["week", "tasks"]},
    {"name": "request_plan", "write": True, "fn": _request_plan,
     "description": "Asks the planner to (re)plan in the background; the result arrives as a proposal. scope: season "
                    "(hours of every week to the end of the season from the user's difficulty, a milestone per goal and "
                    "month, then the current month), month (weekly milestones and this week's tasks), week (daily "
                    "tasks); period: a date of the week or YYYY-MM; instructions: what the user wants.",
     "params": {"scope": {"type": "string", "enum": ["season", "month", "week"]}, "period": S, "instructions": S},
     "required": ["scope"]},
    {"name": "set_goal", "write": True, "fn": _propose("set_goal"),
     "description": "Proposes changing a goal: roadmap start/end (YYYY-MM-DD), complexity 1-3, work_left, short name, "
                    "and for metric goals the start value or the target (metric_start, metric_target).",
     "params": {"goal_id": S, "start": S, "end": S, "complexity": I, "work_left": I, "name": S,
                "metric_start": N, "metric_target": N},
     "required": ["goal_id"]},
    {"name": "record_measure", "write": True, "fn": _propose("measure"),
     "description": "Proposes recording a new value of a metric goal (e.g. a 5k time in seconds, net worth in euro, a weight).",
     "params": {"goal_id": S, "value": N, "note": S}, "required": ["goal_id", "value"]},
    {"name": "complete_goal", "write": True, "fn": _propose("complete_goal"),
     "description": "Proposes marking a goal completed (completed=true) or reopening it (false).",
     "params": {"goal_id": S, "completed": {"type": "boolean"}}, "required": ["goal_id"]},
]
BY_NAME = {t["name"]: t for t in TOOLS}


def schema(t: dict) -> dict:
    return {"type": "object", "properties": t["params"], "required": t.get("required", [])}


def call(name: str, args: dict, source: str):
    t = BY_NAME.get(name)
    if not t:
        return {"error": f"unknown tool {name}"}
    try:
        return t["fn"](args or {}, source)
    except proposals.ProposalError as e:
        return {"error": str(e)}
    except (ValueError, KeyError, TypeError) as e:
        return {"error": f"invalid arguments: {e}"}


def week_after(d):
    return game.monday(d) + timedelta(days=7)
