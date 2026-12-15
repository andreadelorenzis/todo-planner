"""Proposals: every change the AI (assistant chat, MCP clients) wants to make waits here for the user's approval.
Approved changes are recorded so that they can be undone from the Log.

Kinds and payloads:
  add_todo      {text, day?, goal_id?, hours?}
  update_task   {task_id, text?, day?, goal_id?, hours?}
  delete_task   {task_id}
  set_goal      {goal_id, name?, deadline?, hours?, week_max?, complexity?, metric_start?, metric_target?}
  measure       {goal_id, value, note?}
  complete_goal {goal_id}
The week, month and season plans of the first releases stay in the log, but can no longer be decided or undone.
"""
from . import actions, config, db, game, goals as GO, progression as P

KINDS = ("add_todo", "update_task", "delete_task", "set_goal", "measure", "complete_goal")
SOURCES = {"chat": "from chat", "mcp": "via MCP", "system": "scheduled plan", "todo": "new todo"}


class ProposalError(Exception):
    pass


def _goal(gid):
    g = game.goal(gid) if gid else None
    if gid and (not g or g.get("removed_at") or g.get("state") == "fix"):
        raise ProposalError(f"obiettivo '{gid}' non trovato")
    return g


def _open_goal(gid, kind: str | None = None) -> dict:
    g = _goal(gid)
    if not g:
        raise ProposalError("goal_id mancante")
    if GO.closed(g):
        raise ProposalError("l'obiettivo è chiuso")
    if kind and g.get("gtype") != kind:
        raise ProposalError("l'obiettivo non ha ore di lavoro" if kind == "planned" else "l'obiettivo non ha una metrica")
    return g


def _task(tid):
    t = db.get("tasks", int(tid)) if str(tid).isdigit() else None
    if not t:
        raise ProposalError(f"attività {tid} non trovata")
    return t


def _day_label(d) -> str:
    x = game.parse_day(d)
    return x.strftime("%a %d/%m") if x else "—"


def _number(p: dict, k: str, positive: bool = True) -> None:
    if p.get(k) is None:
        return
    try:
        p[k] = float(p[k])
    except (TypeError, ValueError):
        raise ProposalError(f"{k} non valido")
    if positive and p[k] <= 0:
        raise ProposalError(f"{k} non valido")


def _xp(goal_id, hours) -> int:
    g = game.goal(goal_id) if goal_id else None
    return P.work_xp(GO.progress(g), hours or 0) if g else 0


def validate(kind: str, p: dict) -> dict:
    """Checks and normalizes a payload; raises ProposalError."""
    if kind not in KINDS:
        raise ProposalError(f"tipo di proposta non più disponibile: {kind}")
    p = dict(p or {})
    if kind in ("add_todo", "update_task"):
        if p.get("goal_id"):
            _open_goal(p["goal_id"], "planned")
        if p.get("day") and not game.parse_day(p["day"]):
            raise ProposalError("giorno non valido (YYYY-MM-DD)")
        _number(p, "hours")
    if kind == "add_todo":
        if not str(p.get("text") or "").strip():
            raise ProposalError("testo vuoto")
        p["day"] = (game.parse_day(p.get("day")) or config.today()).isoformat()
        p["hours"] = (p.get("hours") or 1.0) if p.get("goal_id") else None
    elif kind in ("update_task", "delete_task"):
        t = _task(p.get("task_id"))
        p["task_id"] = t["id"]
        if t["done_at"]:
            raise ProposalError("le attività fatte non si cambiano")
        if t["source"] == "plan":
            raise ProposalError("le attività del piano le scrive l'algoritmo: cambia le ore o la scadenza dell'obiettivo")
    elif kind == "set_goal":
        g = _open_goal(p.get("goal_id"))
        for k, only in (("hours", "planned"), ("week_max", "planned"), ("metric_start", "tracked"), ("metric_target", "tracked")):
            if p.get(k) is not None:
                _open_goal(g["id"], only)
                _number(p, k, positive=only == "planned")
        if p.get("deadline") and not game.parse_day(p["deadline"]):
            raise ProposalError("deadline non valida")
    elif kind == "measure":
        _open_goal(p.get("goal_id"), "tracked")
        if p.get("value") is None:
            raise ProposalError("valore non valido")
        _number(p, "value", positive=False)
    elif kind == "complete_goal":
        _open_goal(p.get("goal_id"))
    return p


def describe(kind: str, p: dict) -> tuple[str, list[dict]]:
    """Title and rows (what, from, to) shown on the card."""
    rows = []
    if kind == "add_todo":
        g = game.goal(p.get("goal_id"))
        rows = [{"what": "Day", "from": "—", "to": _day_label(p["day"])},
                {"what": "Goal", "from": "—", "to": g["name"] if g else "none (no XP)"}]
        if g:
            rows.append({"what": "Hours", "from": "—", "to": f"{p['hours']:g} h (+{_xp(g['id'], p['hours'])} XP)"})
        return f"Add todo “{p['text']}”", rows
    if kind in ("update_task", "delete_task"):
        t = db.get("tasks", p["task_id"])
        if kind == "delete_task":
            return f"Delete “{t['text']}”", [{"what": "Day", "from": _day_label(t["day"]), "to": "—"}]
        for k, label in {"text": "Text", "day": "Day", "goal_id": "Goal", "hours": "Hours"}.items():
            if k in p and p[k] != t.get(k):
                a, b = t.get(k), p[k]
                if k == "day":
                    a, b = _day_label(a), _day_label(b)
                if k == "goal_id":
                    ga, gb = game.goal(a), game.goal(b)
                    a, b = ga["name"] if ga else "none", gb["name"] if gb else "none"
                rows.append({"what": label, "from": "—" if a is None else str(a), "to": "—" if b is None else str(b)})
        gid = p.get("goal_id", t.get("goal_id"))
        if gid and ("goal_id" in p or "hours" in p):
            rows.append({"what": "XP", "from": "", "to": f"+{_xp(gid, p.get('hours') or t.get('hours') or 1.0)} XP"})
        return f"Change “{t['text']}”", rows
    g = game.goal(p["goal_id"])
    if kind == "set_goal":
        m = g.get("metric") or {}
        for k, label in (("name", "Name"), ("deadline", "Deadline"), ("hours", "Hours"), ("week_max", "Hours per week"),
                         ("complexity", "Complexity")):
            if p.get(k) is not None and p[k] != g.get(k):
                rows.append({"what": label, "from": str(g.get(k) or "—"), "to": str(p[k])})
        for k, label in (("metric_start", "Start"), ("metric_target", "Target")):
            if p.get(k) is not None:
                old = m.get(k[7:])
                rows.append({"what": label, "from": "—" if old is None else game.value_text(g, old), "to": game.value_text(g, p[k])})
        return f"Change goal “{g['name']}”", rows
    if kind == "measure":
        _, cur = GO.metric_state(g)
        return f"Record {g['name']}", [{"what": "Value", "from": "—" if cur is None else game.value_text(g, cur),
                                        "to": game.value_text(g, p["value"])}]
    return f"Mark “{g['name']}” completed", [{"what": "Status", "from": "open", "to": "completed"}]


def create(kind: str, payload: dict, source: str = "chat") -> dict:
    p = validate(kind, payload)
    title, rows = describe(kind, p)
    pid = db.insert("proposals", {"created_at": game.now_iso(), "source": source, "kind": kind, "title": title,
                                  "payload": p, "rows": rows, "status": "pending"})
    _notify(title)
    return view(db.get("proposals", pid))


def _notify(title: str) -> None:
    try:
        from . import push
        push.notify("New proposal", title, url="/?asst=prop", tag="proposal")
    except Exception as e:  # push is optional
        print(f"[push] {e!r}", flush=True)


def view(r: dict) -> dict:
    return {"id": r["id"], "created_at": r["created_at"], "source": r["source"],
            "source_label": SOURCES.get(r["source"], r["source"]), "kind": r["kind"], "title": r["title"],
            "rows": r["rows"] or [], "can_undo": r["kind"] in KINDS, "status": r["status"], "decided_at": r["decided_at"], "error": r["error"],
            "summary": (r["payload"] or {}).get("summary") or ""}


def listing(status: str | None = None, limit: int = 100) -> list[dict]:
    if status:
        rows = db.q("SELECT * FROM proposals WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit))
    else:
        rows = db.q("SELECT * FROM proposals ORDER BY id DESC LIMIT ?", (limit,))
    return [view(r) for r in rows]


def _apply(kind: str, p: dict, ch: db.Change) -> None:
    if kind == "add_todo":
        actions.add_task(p["text"], p.get("day"), p.get("goal_id"), p.get("hours"), source="ai", change=ch)
    elif kind == "update_task":
        data = {k: p[k] for k in ("text", "day", "goal_id", "hours") if k in p}
        if data.get("goal_id") and not (data.get("hours") or _task(p["task_id"]).get("hours")):
            data["hours"] = 1.0
        if "goal_id" in data and not data["goal_id"]:
            data["hours"] = None
        ch.update("tasks", p["task_id"], data)
    elif kind == "delete_task":
        ch.delete("tasks", p["task_id"])
    elif kind == "set_goal":
        data = {k: p[k] for k in ("name", "deadline", "hours", "week_max", "complexity") if p.get(k) is not None}
        data.update({k[7:]: p[k] for k in ("metric_start", "metric_target") if p.get(k) is not None})
        actions.edit(p["goal_id"], data, change=ch)
    elif kind == "measure":
        actions.add_measure(p["goal_id"], p["value"], p.get("note") or "", change=ch)
    elif kind == "complete_goal":
        actions.set_completed(p["goal_id"], True, change=ch)


def decide(pid: int, approve: bool) -> dict:
    with db.tx():
        r = db.get("proposals", pid)
        if not r:
            raise ProposalError("proposta non trovata")
        if r["status"] != "pending":
            raise ProposalError("proposta già decisa")
        now = game.now_iso()
        if not approve:
            db.update("proposals", pid, {"status": "rejected", "decided_at": now})
            return view(db.get("proposals", pid))
        ch = db.Change()
        try:
            p = validate(r["kind"], r["payload"])
            _apply(r["kind"], p, ch)
        except (ProposalError, ValueError, KeyError) as e:
            db.undo(ch.dump())
            db.update("proposals", pid, {"status": "failed", "decided_at": now, "error": str(e)})
            return view(db.get("proposals", pid))
        db.update("proposals", pid, {"status": "approved", "decided_at": now, "undo": ch.dump()})
        db.kv_set("last_change", now)
        game.log("proposal", f"approved · {r['title']}")
    return view(db.get("proposals", pid))


def undo(pid: int) -> dict:
    with db.tx():
        r = db.get("proposals", pid)
        if not r or r["status"] != "approved":
            raise ProposalError("si annullano solo le modifiche approvate")
        if r["kind"] not in KINDS:
            raise ProposalError("i piani delle prime versioni non si possono più annullare")
        ops = r["undo"] or []
        for op in ops:
            if op["table"] == "tasks" and op["op"] == "insert":
                t = db.get("tasks", op["id"])
                if t and t["done_at"]:
                    raise ProposalError(f"“{t['text']}” è già stata fatta: annullala prima")
        db.undo(ops)
        game.replan()
        db.update("proposals", pid, {"status": "undone", "decided_at": game.now_iso()})
        game.log("proposal", f"undone · {r['title']}")
    return view(db.get("proposals", pid))
