"""Scheduled jobs (a thread in the server). A job missed because the PC was off runs at start-up, if it is still
the same day.

- daily backup at BACKUP_AT
- after midnight: the algorithm writes the tasks of the day
- every 15 minutes: the goals read from another app (planner/sources.py)
- every morning at MORNING_AT: a push with today's quests and the goals that wait for a decision
"""
import threading
import traceback
from datetime import timedelta

from . import backup, config, db, game, push, sources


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
    game.ensure_day()
    sources.tick()
    if _due(config.MORNING_AT, "job_morning", today.isoformat()):
        db.kv_set("job_morning", today.isoformat())
        morning(today)


WHY = {"deadline": "deadline reached", "hours": "hours used up", "risk": "at risk", "missed": "days missed"}


def morning(today) -> None:
    tasks = [t for t in game.today_view(today)["tasks"] if not t["done"]]
    n = game.notices()
    lines = [f"{d['name']}: {WHY[d['kind']]}" for d in n["decisions"] + n["alerts"] if d["kind"] in WHY]
    tomorrow = (today + timedelta(days=1)).isoformat()
    ahead = [f"{'Tomorrow' if e['day'] == tomorrow else 'Today'}{' ' + e['time'] if e['time'] else ''}: {e['text']}" for e in game.calendar_view()
             if not e["done"] and e["kind"] != "checkin" and (e["day"] == tomorrow or (e["day"] == today.isoformat() and e["time"]))]
    if not tasks and not lines and not ahead:
        return
    xp = sum(max(0, t.get("xp") or 0) for t in tasks)
    head = f"{len(tasks)} quest{'s' if len(tasks) != 1 else ''} today · +{xp} XP available"
    push.notify("Quest info", "\n".join([head] + ahead[:4] + lines[:4] + [t["text"] for t in tasks[:5]]), url="/", tag="morning")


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
