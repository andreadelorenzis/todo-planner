"""Goals that read their progress from another app of the user, over its MCP server: no AI, read only.
Nothing is asked to the user: the periods are ticked, the values written and the goal completed by themselves.

source of a goal (column `source`):
  {"app": "health", "what": "run_km", "min": 20}       challenge by week or month: the period is ticked at `min` km
  {"app": "health", "what": "best", "distance": 5000}  tracked in seconds: the best time over the distance
  {"app": "expenses", "what": "spend", "max": 600}     challenge by month: a closed month is ticked when its expenses are
                                                       not over `max` (rent included; transfers and investments are not)
sync (column `sync`): {"at": last good answer, "value": km or expenses of the running period, or best time,
"seen": the data is complete before this day, "to": last day of the bank export, "error": why not, or None}
"""
import json
import os
import urllib.request
from datetime import timedelta

from . import actions, config, db, goals as GO, progression as P, push
from .game import goals, keep_week, log, need, now_iso

EVERY = 15      # minutes between two readings
DISTANCES = (1000, 5000, 10000)
APPS = {"health": ("Health Tracker", "MCP_HEALTH"), "expenses": ("Expense Tracker", "MCP_EXPENSES")}
LAG = 3         # days a card payment can take to reach the bank export
# the expenses of each month, and the last day the bank exports reach
SPEND_SQL = ("SELECT substr(date,1,7) AS m, -SUM(CASE WHEN kind='spesa' THEN amount ELSE 0 END) AS spend, "
             "(SELECT MAX(date) FROM tx WHERE import_id IS NOT NULL) AS last FROM tx WHERE date >= '{:%Y-%m-%d}' GROUP BY 1")

# the runs between two moments (UTC)
RUN_DAY_SQL = ("SELECT distance_m/1000 AS km FROM run WHERE exercise_type IN ('running','treadmill') AND duration_s>=60 "
               "AND start_time>='{}' AND start_time<'{}'")


class SourceError(Exception):
    pass


def available() -> bool:
    return any(os.environ.get(env + "_URL") for _, env in APPS.values())


def ask(app: str, tool: str, args: dict) -> dict:
    """The answer of one tool of the app. Raises SourceError."""
    name, env = APPS[app]
    if not os.environ.get(env + "_URL"):
        raise SourceError(f"{name} is not connected")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}).encode()
    req = urllib.request.Request(os.environ[env + "_URL"], body, {
        "Authorization": "Bearer " + os.environ.get(env + "_TOKEN", ""), "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            text = r.read().decode("utf-8")
        if text.lstrip().startswith(("event:", "data:")):
            text = next(x[5:] for x in text.splitlines() if x.startswith("data:"))
        res = json.loads(text)["result"]
        if res.get("isError"):
            raise SourceError(f"{name} refused the request")
        return json.loads(res["content"][0]["text"])
    except SourceError:
        raise
    except Exception as e:  # off, network, an answer of another shape
        raise SourceError(f"{name} does not answer") from e


def clean(g: dict, source: dict | None) -> dict | None:
    """The source the user chose, checked against the goal."""
    if not source:
        return None
    what = source.get("what")
    if what == "run_km" and g.get("gtype") == "challenge" and (g.get("chal") or {}).get("unit") in ("week", "month"):
        km = float(source.get("min") or 0)
        if not 0 < km < 10000:
            raise ValueError("Enter the km")
        return {"app": "health", "what": what, "min": km}
    if what == "spend" and g.get("gtype") == "challenge" and (g.get("chal") or {}).get("unit") == "month":
        top = float(source.get("max") or 0)
        if not 0 < top < 1e7:
            raise ValueError("Enter the euros")
        return {"app": "expenses", "what": what, "max": top}
    if what == "best" and g.get("gtype") == "tracked" and (g.get("metric") or {}).get("fmt") == "time" \
            and source.get("distance") in DISTANCES:
        return {"app": "health", "what": what, "distance": source["distance"]}
    raise ValueError("This source does not fit the goal")


def _tick(g: dict, p, unit: str, app: str) -> None:
    db.insert("ticks", {"goal_id": g["id"], "period": p.isoformat(), "at": now_iso()})
    log("goal", f"{g['name']}: {unit} of {p:%d/%m} reached, from {APPS[app][0]}")


def _run_km(g: dict, data: dict) -> dict:
    c, today = GO.challenge(g, config.today()), config.today()
    km = {GO.day(b["period_start"]): b["distance_m"] / 1000 for b in data["buckets"]}
    begin = GO.period(GO.began(g), c["unit"])
    for p in sorted(km):
        if begin <= p <= c["now"] and km[p] >= g["source"]["min"] and p not in c["at"] and p not in c["lost"]:
            _tick(g, p, c["unit"], "health")
    return {"value": round(km.get(GO.period(today, c["unit"]), 0.0), 2), "seen": today.isoformat(),
            "past": {**((g.get("sync") or {}).get("past") or {}), **{p.isoformat(): round(x, 2) for p, x in km.items() if begin <= p < c["now"]}}}


def _spend(g: dict, data: dict) -> dict:
    c, today = GO.challenge(g, config.today()), config.today()
    rows = [dict(zip(data["columns"], r)) for r in data["rows"]]
    last = GO.day(rows[0]["last"]) if rows else None
    if not last:
        raise SourceError("Expense Tracker has no data for these months")
    seen = last - timedelta(days=LAG)
    month = {GO.day(r["m"] + "-01"): r["spend"] for r in rows}
    for p in sorted(month):
        if GO.period(GO.began(g), "month") <= p and GO.last_day(p, "month") < min(seen, today) and month[p] <= g["source"]["max"] \
                and p not in c["at"] and p not in c["lost"]:
            _tick(g, p, "month", "expenses")
    return {"value": round(month.get(GO.period(today, "month"), 0.0), 2), "seen": seen.isoformat(), "to": last.isoformat()}


def _best(g: dict, data: dict) -> dict:
    v = next((round(b["time_s"]) for b in data["best_efforts"] if round(b["distance_m"]) == g["source"]["distance"]), None)
    if v is None:
        return {"value": None}
    s = GO.tracked(g, config.today())
    last = s["last"]["value"] if s["last"] else None
    m = s["metric"] or {}
    base = last if last is not None else m.get("start")
    better = base is None or (P.metric_fraction(m, v) > P.metric_fraction(m, base) and v != base)
    wrote = bool(s["due"] or better)
    if wrote:       # on the check-in days the record goes in also when it did not move
        db.insert("measures", {"goal_id": g["id"], "value": float(v), "at": now_iso(), "note": "Health Tracker"})
    return {"value": v, "wrote": wrote}


def sync(g: dict) -> None:
    """Reads the source of a goal. An app that does not answer changes nothing but the error shown."""
    old = g.get("sync") or {}
    try:
        what, app = g["source"]["what"], g["source"]["app"]
        if what == "spend":
            read, data = _spend, ask(app, "query_sql", {"sql": SPEND_SQL.format(GO.period(GO.began(g), "month"))})
        elif what == "run_km":
            read, data = _run_km, ask(app, "running_summary", {"period": g["chal"]["unit"], "count": 12})
        else:
            read, data = _best, ask(app, "personal_records", {})
        with db.tx():
            new = {**read(g, data), "at": now_iso(), "error": None}
    except (SourceError, KeyError, TypeError, ValueError) as e:
        new = {**old, "error": str(e) if isinstance(e, SourceError) else f"{APPS[g['source']['app']][0]} gave an unexpected answer"}
    db.update("goals", g["id"], {"sync": new})
    if not new["error"]:
        _finish(need(g["id"]), bool(new.get("wrote")))


def _finish(g: dict, wrote: bool) -> None:
    """Completes a goal that has reached its target. A value that was already there completes nothing, or a goal reopened
    to change its target would close again at once."""
    today = config.today()
    if GO.closed(g) or not (GO.challenge(g, today)["reached"] if g["gtype"] == "challenge" else wrote and GO.tracked(g, today)["reached"]):
        return
    actions.set_completed(g["id"], remember=False)
    try:
        push.notify("Goal completed", g["name"], tag="goal")
    except Exception as e:  # the goal is completed also when the phone cannot be told
        print(f"[sources] push: {e!r}", flush=True)


def sync_all() -> None:
    for g in goals():
        if g.get("source") and not GO.closed(g):
            sync(g)


def tick() -> None:
    """Called every minute by the scheduler."""
    from . import auto
    auto.count()        # the Leetcode tracker is on this PC: every minute
    stamp = int(config.now().timestamp() // (60 * EVERY))
    if db.kv_get("job_sources") != stamp:
        db.kv_set("job_sources", stamp)
        if available():
            sync_all()
        keep_week()
