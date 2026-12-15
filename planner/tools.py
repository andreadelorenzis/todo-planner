"""Tools shared by the assistant chat and the MCP server. Read tools answer from the database; write tools never
change it: they create a proposal that the user approves in the app."""
from . import config, game, proposals


def _status(_a, _s):
    st = game.status()
    return {"level": st["level"], "max_level": st["lmax"], "season": st["season"],
            "class": (st["cls"] or {}).get("name"), "rank": (st["cls"] or {}).get("rank_name"),
            "stats": {s["key"]: f"{s['v']}/{s['cap']}" for s in st["stats"]},
            "gold": (st["gold"] or {}).get("value"), "goals": st["goals"], "completed": st["completed"]}


def _goals(a, _s):
    gv = game.goals_view()
    gs = gv["active"] + (gv["closed"] if a.get("closed") else [])
    if a.get("category"):
        gs = [g for g in gs if g["category"].lower() == str(a["category"]).lower()]
    out = [{"id": g["id"], "name": g["name"], "type": g["type"], "priority": g["priority"], "category": g["category"],
            "progress": round(g["pct"], 3), "state": g["info"], "xp": g["xp"], "max_xp": g["max"], "deadline": g["deadline"],
            "expected_end": g["expected"], "flag": g["flag"] or None, "completed": g["done"], "failed": g["failed"],
            "text": g["text"]} for g in gs]
    return {"goals": out, "to_fix": [{"text": f["orig"], "missing": f["miss"]} for f in gv["fix"]]}


def _notices(_a, _s):
    n = game.notices()
    return {"to_decide": n["decisions"], "alerts": n["alerts"]}


def _day(a, _s):
    d = game.parse_day(a.get("date")) or config.today()
    return game.today_view(d)


def _week(a, _s):
    return game.week_view(game.parse_day(a.get("week")) or config.today())


def _roadmap(a, _s):
    r = game.roadmap_view()
    month = a.get("month")
    ms = [{"week": m["week"], "goal": m["goal"], "target": m["text"], "done": m["done"]} for m in r["milestones"]
          if not month or m["month"] == month]
    return {"difficulty": r["difficulty"], "goals": [{k: g[k] for k in ("id", "name", "start", "end", "deadline", "slack", "late", "deps")}
                                                     for g in r["nodes"]],
            "milestones": ms, "hours_per_month": r["month_hours"]}


def _proposals(a, _s):
    return proposals.listing(a.get("status") or "pending", 30)


def _propose(kind):
    def run(a, source):
        p = proposals.create(kind, a, source)
        return {"proposal": p["id"], "title": p["title"], "status": "pending approval in the app"}
    return run


S = {"type": "string"}
I = {"type": "integer"}
N = {"type": "number"}
TASK_ARGS = {"text": S, "day": {"type": "string", "description": "YYYY-MM-DD"},
             "goal_id": {"type": ["string", "null"]}, "hours": {"type": "number", "description": "hours of work, only with a goal"}}

TOOLS = [
    {"name": "get_status", "write": False, "fn": _status,
     "description": "Level, class, rank, stats (value/cap), gold (net worth) of the character.",
     "params": {}},
    {"name": "list_goals", "write": False, "fn": _goals,
     "description": "The open goals with type (planned: hours of work; tracked: a value; challenge: a streak; checklist: "
                    "steps), priority, progress, XP, deadline, expected end; and the goals still to fix. Optional category "
                    "filter; closed=true adds the completed and failed ones.",
     "params": {"category": S, "closed": {"type": "boolean"}}},
    {"name": "get_notices", "write": False, "fn": _notices,
     "description": "What waits for the user: goals past their deadline or with the hours used up, missed challenge days, "
                    "late check-ins, goals at risk.",
     "params": {}},
    {"name": "get_day", "write": False, "fn": _day,
     "description": "The quests of a day (default today): tasks with hours and XP, challenge days, check-ins, steps.",
     "params": {"date": {"type": "string", "description": "YYYY-MM-DD"}}},
    {"name": "get_week", "write": False, "fn": _week,
     "description": "Tasks day by day and milestones of the week containing the given date (default this week).",
     "params": {"week": {"type": "string", "description": "any date of the week, YYYY-MM-DD"}}},
    {"name": "get_roadmap", "write": False, "fn": _roadmap,
     "description": "The plan made by the algorithm: start and expected end of every goal, slack, dependencies, the target "
                    "of every week (optionally of one month YYYY-MM), hours per month.",
     "params": {"month": S}},
    {"name": "list_proposals", "write": False, "fn": _proposals,
     "description": "Proposals by status: pending (default), approved, rejected, failed, undone.",
     "params": {"status": S}},
    {"name": "add_todo", "write": True, "fn": _propose("add_todo"),
     "description": "Proposes a new todo. Link it to a planned goal (goal_id, hours) to give XP when it is done.",
     "params": TASK_ARGS, "required": ["text"]},
    {"name": "update_task", "write": True, "fn": _propose("update_task"),
     "description": "Proposes changing an open todo of the user: text, day (move), goal, hours. The tasks of the plan are written by "
                    "the algorithm and cannot be changed.",
     "params": dict(TASK_ARGS, task_id=I), "required": ["task_id"]},
    {"name": "delete_task", "write": True, "fn": _propose("delete_task"),
     "description": "Proposes deleting an open todo of the user.", "params": {"task_id": I}, "required": ["task_id"]},
    {"name": "set_goal", "write": True, "fn": _propose("set_goal"),
     "description": "Proposes changing a goal: short name, deadline (YYYY-MM-DD), complexity 1-3; planned goals: total "
                    "hours, most hours a week (week_max); tracked goals: metric_start, metric_target. The plan follows.",
     "params": {"goal_id": S, "name": S, "deadline": S, "complexity": I, "hours": N, "week_max": N, "metric_start": N,
                "metric_target": N},
     "required": ["goal_id"]},
    {"name": "record_measure", "write": True, "fn": _propose("measure"),
     "description": "Proposes recording a new value of a tracked goal (e.g. a 5k time in seconds, net worth in euro, a weight).",
     "params": {"goal_id": S, "value": N, "note": S}, "required": ["goal_id", "value"]},
    {"name": "complete_goal", "write": True, "fn": _propose("complete_goal"),
     "description": "Proposes marking a goal completed.",
     "params": {"goal_id": S}, "required": ["goal_id"]},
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

