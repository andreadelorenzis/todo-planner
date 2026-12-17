"""One-time migrations, at start-up and after a restore: the open todos of the old todo-planner (data/todo.txt), and
the goals stored before the four goal types existed."""
import math
import re

from . import actions, config, db, game, season as SP

LINE = re.compile(r"^\s*-\s*\[ \]\s+(.+?)\s*$")


def old_todos() -> None:
    path = config.DATA_DIR / "todo.txt"
    if db.kv_get("migrated_todo_txt") or not path.exists():
        return
    seen, n = set(), 0
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if m and m.group(1).lower() not in seen:
            seen.add(m.group(1).lower())
            actions.add_task(m.group(1), config.today().isoformat(), source="adhoc")
            n += 1
    db.kv_set("migrated_todo_txt", game.now_iso())
    if n:
        game.log("migrate", f"{n} todos from the old planner")


def goal_types() -> None:
    """Goals of the first releases (kind t/m, plan with steps) get a type without AI. Their hash is emptied, so the
    next import evaluates them again."""
    old = db.q("SELECT * FROM goals WHERE gtype IS NULL")
    if not old:
        return
    with db.tx():
        for g in old:
            row = db.get("seasons", g["season"], "year") or {}
            plan, m = g.get("plan") or {}, g.get("metric") or {}
            data = {"state": "active", "gtype": "planned", "hash": "", "began": (row.get("started_at") or config.today().isoformat())[:10],
                    "deps": plan.get("depends_on") or [], "history": [], "gold": 0,
                    "checks": [{"text": s["text"], "date": s["date"], "done_at": None} for s in g.get("steps") or [] if s.get("date")]}
            if m.get("target") is not None and g.get("kind") == "m":
                data.update(gtype="tracked", cadence="month", gold=g.get("gold"))
            elif plan.get("habit_weeks"):
                data.update(gtype="challenge", chal={"unit": "week", "count": plan["habit_weeks"], "hours": plan.get("habit_hours") or 0,
                                                     "lost": []})
            else:
                data.update(hours=round(sum(s.get("hours") or 0 for s in plan.get("steps") or []), 1) or 20.0, week_max=10.0)
            if not g.get("deadline"):
                data["deadline"] = SP.season_end(g["season"]).isoformat()
            db.update("goals", g["id"], data)
        # the hours of the tasks; the open ones written by the AI give way to the generic ones
        db.q("UPDATE tasks SET hours=ROUND(COALESCE(minutes,45)/60.0,2) WHERE hours IS NULL AND goal_id IS NOT NULL")
        db.q("DELETE FROM tasks WHERE source='plan' AND done_at IS NULL")
        db.q("UPDATE proposals SET status='rejected', decided_at=? WHERE status='pending' AND kind LIKE '%_plan'", (game.now_iso(),))
        db.q("DELETE FROM kv WHERE key='planned_day'")
        game.log("migrate", f"{len(old)} goals given a type")


def whole_hours_and_steps() -> None:
    """The plan works in whole hours, and a planned goal shows all its steps, not only the dated ones."""
    if db.kv_get("migrated_steps"):
        return
    with db.tx():
        for g in db.q("SELECT * FROM goals WHERE gtype='planned' AND completed_at IS NULL AND failed_at IS NULL"):
            have = {c["text"]: c for c in g.get("checks") or []}
            cs = [c for s in g.get("steps") or [] if s.get("text") and (c := have.pop(s["text"][:200], None) or (
                None if s.get("date") or s["text"].upper().startswith("BONUS") else {"text": s["text"][:200], "date": None, "done_at": None}))]
            db.update("goals", g["id"], {"checks": cs + list(have.values()), "hours": float(math.ceil(g.get("hours") or 0))})
        db.q("DELETE FROM tasks WHERE source='plan' AND done_at IS NULL")        # the week is planned again
        db.q("DELETE FROM kv WHERE key IN ('planned_day','week_targets')")
        db.kv_set("migrated_steps", game.now_iso())


def run() -> None:
    old_todos()
    goal_types()
    whole_hours_and_steps()
