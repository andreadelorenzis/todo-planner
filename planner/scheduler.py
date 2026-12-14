"""Scheduled jobs (a thread in the server). A job missed because the PC was off runs at start-up, if it is still
the same day.

- daily backup at BACKUP_AT
- on the 1st of the month at MONTH_PLAN_AT: the AI prepares the month plan (a proposal): weekly milestones within
  the hours of the season plan, recomputed from the work done
- on Sunday at WEEK_PLAN_AT: the AI prepares the plan of the next week (a proposal), if that week is empty
- every morning at MORNING_AT: a push with today's quests
"""
import threading
import traceback
from datetime import timedelta

from . import backup, config, db, game, push, tools


def _due(at: str, key: str, stamp: str) -> bool:
    hh, mm = (int(x) for x in at.split(":"))
    n = config.now()
    return (n.hour, n.minute) >= (hh, mm) and db.kv_get(key) != stamp


def tick() -> None:
    today = config.today()
    if _due(config.BACKUP_AT, "job_backup", today.isoformat()):
        db.kv_set("job_backup", today.isoformat())
        if db.kv_get("season") is not None:
            backup.create("daily")
    if game.season() is None:
        return
    month = today.strftime("%Y-%m")
    if today.day == 1 and _due(config.MONTH_PLAN_AT, "job_month_plan", month):
        db.kv_set("job_month_plan", month)
        has = db.q1("SELECT COUNT(*) n FROM milestones WHERE month=? AND week IS NOT NULL", (month,))["n"]
        if not has:
            tools.start_plan_job("month", month, "", "system")
    if today.weekday() == 6 and _due(config.WEEK_PLAN_AT, "job_week_plan", today.isoformat()):
        db.kv_set("job_week_plan", today.isoformat())
        nxt = game.monday(today) + timedelta(days=7)
        has = db.q1("SELECT COUNT(*) n FROM tasks WHERE day>=? AND day<=?",
                    (nxt.isoformat(), (nxt + timedelta(days=6)).isoformat()))["n"]
        if not has:
            tools.start_plan_job("week", nxt.isoformat(), "", "system")
    if _due(config.MORNING_AT, "job_morning", today.isoformat()):
        db.kv_set("job_morning", today.isoformat())
        tasks = [t for t in game.today_view(today)["tasks"] if not t["done"]]
        if tasks:
            xp = sum(t["xp"] for t in tasks)
            push.notify("Quest info", f"{len(tasks)} quests today · +{xp} XP available\n"
                        + "\n".join(t["text"] for t in tasks[:5]), url="/", tag="morning")


def start() -> threading.Event:
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                tick()
            except Exception:
                traceback.print_exc()
            stop.wait(60)

    threading.Thread(target=loop, daemon=True, name="scheduler").start()
    return stop
