"""Proposals: every change the AI (assistant chat, MCP clients, scheduled plans) wants to make waits here for the
user's approval. Approved changes are recorded so that they can be undone from the Log.

Kinds and payloads:
  add_todo      {text, day?, goal_id?, minutes?, difficulty?, metric_delta?}
  update_task   {task_id, text?, day?, goal_id?, minutes?, difficulty?, metric_delta?}
  delete_task   {task_id}
  week_plan     {week, tasks: [...], milestones: [...], work_left: [...], summary, plan?, difficulty?}
  month_plan    {month, week, weeks, tasks, milestones, work_left, spans, summary, plan?, difficulty?}
  season_plan   {season, difficulty, plan, month_milestones, + the fields of month_plan for the current month}
                plan = the packer's result (planner/season.py): hours per goal and week, steps, spans
  set_goal      {goal_id, start?, end?, complexity?, work_left?, name?, metric_start?, metric_target?}
  measure       {goal_id, value, note?}
  complete_goal {goal_id, completed}
"""
from datetime import date, timedelta

from . import config, db, game, progression as P, season as SP

KINDS = ("add_todo", "update_task", "delete_task", "week_plan", "month_plan", "season_plan", "set_goal", "measure",
         "complete_goal")
PLANS = ("week_plan", "month_plan", "season_plan")
SOURCES = {"chat": "from chat", "mcp": "via MCP", "system": "scheduled plan", "todo": "new todo"}


class ProposalError(Exception):
    pass


def _goal(gid):
    g = game.goal(gid) if gid else None
    if gid and (not g or g.get("removed_at")):
        raise ProposalError(f"obiettivo '{gid}' non trovato")
    return g


def _task(tid):
    t = db.get("tasks", int(tid)) if str(tid).isdigit() else None
    if not t:
        raise ProposalError(f"attività {tid} non trovata")
    return t


def _day_label(d) -> str:
    x = game.parse_day(d)
    return x.strftime("%a %d/%m") if x else "—"


def _xp_preview(goal_id, difficulty, metric_delta, extra_open: int = 0) -> int:
    g = game.goal(goal_id) if goal_id else None
    if not g:
        return 0
    inp = game.goal_input(g)
    if inp["kind"] == "m":
        return P.metric_task_xp(inp, metric_delta)
    if inp["kind"] != "t":
        return 0
    return P.task_xp_preview(inp, difficulty or 1, game.open_difficulty(goal_id, g.get("work_left")) + extra_open)


def validate(kind: str, p: dict) -> dict:
    """Checks and normalizes a payload; raises ProposalError."""
    if kind not in KINDS:
        raise ProposalError(f"tipo di proposta sconosciuto: {kind}")
    p = dict(p or {})
    if kind == "add_todo":
        if not str(p.get("text") or "").strip():
            raise ProposalError("testo vuoto")
        _goal(p.get("goal_id"))
        if p.get("day") and not game.parse_day(p["day"]):
            raise ProposalError("giorno non valido (YYYY-MM-DD)")
        p["day"] = (game.parse_day(p.get("day")) or config.today()).isoformat()
        if p.get("difficulty") is not None:
            p["difficulty"] = game.normalize_difficulty(p["difficulty"])
    elif kind in ("update_task", "delete_task"):
        t = _task(p.get("task_id"))
        p["task_id"] = t["id"]
        if t["done_at"] and kind == "delete_task":
            raise ProposalError("un'attività fatta non si cancella: prima va annullata")
        if kind == "update_task":
            if t["done_at"]:
                raise ProposalError("le attività fatte non si ripianificano")
            if "goal_id" in p:
                _goal(p.get("goal_id"))
            if p.get("day") and not game.parse_day(p["day"]):
                raise ProposalError("giorno non valido (YYYY-MM-DD)")
            if p.get("difficulty") is not None:
                p["difficulty"] = game.normalize_difficulty(p["difficulty"])
    elif kind in PLANS:
        for m in p.get("month_milestones") or []:
            _goal(m.get("goal_id"))
        for t in p.get("tasks") or []:
            _goal(t.get("goal_id"))
            if not game.parse_day(t.get("day")):
                raise ProposalError("giorno non valido in un'attività")
        for m in p.get("milestones") or []:
            _goal(m.get("goal_id"))
        if kind == "week_plan" and not game.parse_day(p.get("week")):
            raise ProposalError("settimana non valida")
    elif kind == "set_goal":
        _goal(p.get("goal_id"))
        if not p.get("goal_id"):
            raise ProposalError("goal_id mancante")
        for k in ("start", "end"):
            if p.get(k) and not game.parse_day(p[k]):
                raise ProposalError(f"{k} non valida")
        if "metric_start" in p or "metric_target" in p:
            g = game.goal(p["goal_id"])
            if g.get("kind") != "m" or not isinstance(g.get("metric"), dict):
                raise ProposalError("l'obiettivo non ha una metrica")
            for k in ("metric_start", "metric_target"):
                if k in p:
                    try:
                        p[k] = float(p[k])
                    except (TypeError, ValueError):
                        raise ProposalError(f"{k} non valido")
    elif kind == "measure":
        g = _goal(p.get("goal_id"))
        if not g or g.get("kind") != "m":
            raise ProposalError("l'obiettivo non ha una metrica")
        try:
            p["value"] = float(p["value"])
        except (KeyError, TypeError, ValueError):
            raise ProposalError("valore non valido")
    elif kind == "complete_goal":
        if not _goal(p.get("goal_id")):
            raise ProposalError("goal_id mancante")
        p["completed"] = bool(p.get("completed", True))
    return p


def describe(kind: str, p: dict) -> tuple[str, list[dict]]:
    """Title and rows (what, from, to) shown on the card."""
    rows = []
    if kind == "add_todo":
        g = game.goal(p.get("goal_id"))
        xp = _xp_preview(p.get("goal_id"), p.get("difficulty"), p.get("metric_delta"), p.get("difficulty") or 0)
        rows = [{"what": "Day", "from": "—", "to": _day_label(p["day"])},
                {"what": "Goal", "from": "—", "to": g["name"] if g else "none (no XP)"}]
        if g:
            rows.append({"what": "Difficulty" if p.get("metric_delta") is None else "Metric",
                         "from": "—", "to": (f"{p.get('difficulty') or 1}" if p.get("metric_delta") is None
                                             else f"+{p['metric_delta']:g}") + f" (+{xp} XP)"})
        return f"Add todo “{p['text']}”", rows
    if kind in ("update_task", "delete_task"):
        t = db.get("tasks", p["task_id"])
        if kind == "delete_task":
            return f"Delete “{t['text']}”", [{"what": "Day", "from": _day_label(t["day"]), "to": "—"}]
        names = {"text": "Text", "day": "Day", "goal_id": "Goal", "minutes": "Minutes", "difficulty": "Difficulty",
                 "metric_delta": "Metric step"}
        for k, label in names.items():
            if k in p and p[k] != t.get(k):
                a, b = t.get(k), p[k]
                if k == "day":
                    a, b = _day_label(a), _day_label(b)
                if k == "goal_id":
                    ga, gb = game.goal(a), game.goal(b)
                    a, b = ga["name"] if ga else "none", gb["name"] if gb else "none"
                rows.append({"what": label, "from": "—" if a is None else str(a), "to": "—" if b is None else str(b)})
        gid = p.get("goal_id", t.get("goal_id"))
        if gid and ("goal_id" in p or "difficulty" in p or "metric_delta" in p):
            d = p.get("difficulty", t.get("difficulty")) or 1
            xp = _xp_preview(gid, d, p.get("metric_delta", t.get("metric_delta")), d if t.get("goal_id") != gid else 0)
            rows.append({"what": "XP", "from": "", "to": f"+{xp} XP"})
        return f"Change “{t['text']}”", rows
    if kind in PLANS:
        if kind == "week_plan":
            wk = game.parse_day(p["week"])
            title = f"Plan the week {wk.strftime('%d/%m')} – {(wk + timedelta(days=6)).strftime('%d/%m')}"
        elif kind == "month_plan":
            title = f"Plan {game.month_label(p['month'])}"
        else:
            title = f"Plan the season {p.get('season') or ''}".strip()
            rows += _season_rows(p)
        old_open = db.q("SELECT COUNT(*) n FROM tasks WHERE day>=? AND day<=? AND done_at IS NULL AND source='plan'",
                        _range(p))[0]["n"]
        rows.append({"what": "Tasks", "from": f"{old_open} open", "to": f"{len(p.get('tasks') or [])} new"})
        by_day = {}
        for t in p.get("tasks") or []:
            by_day.setdefault(t["day"], []).append(t)
        for d in sorted(by_day):
            rows.append({"what": _day_label(d), "from": "", "to": " · ".join(t["text"] for t in by_day[d])})
        if p.get("milestones"):
            rows.append({"what": "Milestones", "from": "", "to": f"{len(p['milestones'])}"})
        for s in p.get("spans") or []:
            g = game.goal(s["goal_id"])
            rows.append({"what": f"Roadmap · {g['name'] if g else s['goal_id']}", "from": "—",
                         "to": f"{s['start']} → {s['end']}"})
        return title, rows
    if kind == "set_goal":
        g = game.goal(p["goal_id"])
        for k in ("start", "end", "complexity", "work_left", "name"):
            if k in p and p[k] != g.get(k):
                rows.append({"what": k.replace("_", " ").capitalize(), "from": str(g.get(k) or "—"), "to": str(p[k])})
        m = g.get("metric") or {}
        for k, label in (("metric_start", "Metric start"), ("metric_target", "Metric target")):
            if k in p:
                old = m.get(k[7:])
                rows.append({"what": label, "from": "—" if old is None else game.fmt_value(old, m.get("fmt") or "n", m.get("unit") or ""),
                             "to": game.fmt_value(p[k], m.get("fmt") or "n", m.get("unit") or "")})
        return f"Change goal “{g['name']}”", rows
    if kind == "measure":
        g = game.goal(p["goal_id"])
        m, cur = game.metric_state(g)
        fmt, unit = (m or {}).get("fmt") or "n", (m or {}).get("unit") or ""
        return f"Record {g['name']}", [{"what": "Value", "from": game.fmt_value(cur, fmt, unit) if cur is not None else "—",
                                         "to": game.fmt_value(p["value"], fmt, unit)}]
    if kind == "complete_goal":
        g = game.goal(p["goal_id"])
        return (f"Mark “{g['name']}” completed" if p["completed"] else f"Reopen “{g['name']}”"), \
            [{"what": "Status", "from": "open" if p["completed"] else "completed",
              "to": "completed" if p["completed"] else "open"}]
    return kind, rows


def _season_rows(p: dict) -> list[dict]:
    plan = p.get("plan") or {}
    m = SP.mode(p.get("difficulty"))
    names = {g["id"]: g["name"] for g in game.goals()}
    rows = [{"what": "Difficulty", "from": "", "to": f"{m['name']} · {plan.get('week_hours', 0):g} h a week"},
            {"what": "P1 goals by", "from": "", "to": _day_label(plan.get("p1_by")) if plan.get("p1_by") else "not all in the season"}]
    months = {}
    for x in p.get("month_milestones") or []:
        months[x["month"]] = months.get(x["month"], 0) + 1
    if months:
        rows.append({"what": "Month milestones", "from": "", "to": " · ".join(
            f"{game.MONTHS[int(mo[5:7]) - 1][:3]} {n}" for mo, n in sorted(months.items()))})
    for gid, f in sorted((plan.get("finish") or {}).items(), key=lambda x: x[1] or "9999"):
        if f:
            rows.append({"what": names.get(gid, gid), "from": "", "to": f"done by {_day_label(f)}"})
    for w in plan.get("warnings") or []:
        rows.append({"what": "⚠ " + names.get(w["goal_id"], w["goal_id"]), "from": "", "to": w["text"]})
    return rows


def _range(p: dict) -> tuple[str, str]:
    if p.get("week"):
        wk = game.parse_day(p["week"])
        return wk.isoformat(), (wk + timedelta(days=6)).isoformat()
    y, m = int(p["month"][:4]), int(p["month"][5:7])
    first = date(y, m, 1)
    last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return first.isoformat(), last.isoformat()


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
            "rows": r["rows"] or [], "status": r["status"], "decided_at": r["decided_at"], "error": r["error"],
            "summary": (r["payload"] or {}).get("summary") or ""}


def listing(status: str | None = None, limit: int = 100) -> list[dict]:
    if status:
        rows = db.q("SELECT * FROM proposals WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit))
    else:
        rows = db.q("SELECT * FROM proposals ORDER BY id DESC LIMIT ?", (limit,))
    return [view(r) for r in rows]


def _apply(kind: str, p: dict, ch: db.Change) -> None:
    if kind == "add_todo":
        game.add_task(p["text"], p.get("day"), p.get("goal_id"), p.get("minutes"), p.get("difficulty"),
                      p.get("metric_delta"), source="ai", change=ch)
    elif kind == "update_task":
        t = _task(p["task_id"])
        if t["done_at"]:
            raise ProposalError("l'attività è stata fatta nel frattempo")
        data = {k: p[k] for k in ("text", "day", "goal_id", "minutes", "difficulty", "metric_delta") if k in p}
        ch.update("tasks", t["id"], data)
    elif kind == "delete_task":
        t = _task(p["task_id"])
        if t["done_at"]:
            raise ProposalError("l'attività è stata fatta nel frattempo")
        ch.delete("tasks", t["id"])
    elif kind in PLANS:
        if kind == "season_plan":
            first = config.today().strftime("%Y-%m")
            for m in db.q("SELECT id FROM milestones WHERE week IS NULL AND done_at IS NULL AND month>=?", (first,)):
                ch.delete("milestones", m["id"])
            for m in p.get("month_milestones") or []:
                ch.insert("milestones", {"goal_id": m["goal_id"], "month": m["month"], "week": None, "text": m["text"],
                                         "created_at": game.now_iso()})
        if p.get("plan"):
            ch.insert("season_plans", {"created_at": game.now_iso(), "difficulty": p.get("difficulty"),
                                       "payload": {"season": game.season(), "plan": p["plan"]}})
            for gid, sp in (p["plan"].get("spans") or {}).items():
                g = game.goal(gid)
                if g and (g.get("start"), g.get("end")) != (sp["start"], sp["end"]):
                    ch.update("goals", gid, {"start": sp["start"], "end": sp["end"]})
        a, b = _range(p) if kind == "week_plan" else _range({"week": p["week"]})
        # the open planned tasks of the week give way to the new ones; done tasks and own todos stay
        start = max(a, config.today().isoformat())
        if p.get("tasks"):
            for t in db.q("SELECT id FROM tasks WHERE day>=? AND day<=? AND done_at IS NULL AND source='plan'", (start, b)):
                ch.delete("tasks", t["id"])
        for t in p.get("tasks") or []:
            game.add_task(t["text"], t["day"], t.get("goal_id"), t.get("minutes"), t.get("difficulty"),
                          t.get("metric_delta"), source="plan", change=ch)
        weeks = set(p.get("weeks") or [p["week"]])
        goals_with_ms = {(m["goal_id"], m.get("week")) for m in p.get("milestones") or []}
        for m in db.q("SELECT * FROM milestones WHERE month=? AND done_at IS NULL", (p["month"],)):
            if (m["goal_id"], m["week"]) in goals_with_ms and (m["week"] is None or m["week"] in weeks):
                ch.delete("milestones", m["id"])
        for m in p.get("milestones") or []:
            ch.insert("milestones", {"goal_id": m["goal_id"], "month": m.get("month") or p["month"], "week": m.get("week"),
                                     "text": m["text"], "created_at": game.now_iso()})
        # the AI gives the work left after the period: the stored value also counts the open tasks
        for w in p.get("work_left") or []:
            if game.goal(w["goal_id"]):
                open_sum = db.q1("SELECT COALESCE(SUM(difficulty),0) s FROM tasks WHERE goal_id=? AND done_at IS NULL",
                                 (w["goal_id"],))["s"]
                ch.update("goals", w["goal_id"], {"work_left": int(w["work_left"]) + int(open_sum or 0)})
        for s in p.get("spans") or [] if not p.get("plan") else []:
            g = game.goal(s["goal_id"])
            if g and not (g.get("start") and g.get("end")):
                ch.update("goals", s["goal_id"], {"start": s["start"], "end": s["end"]})
        db.kv_set("plan_approved_at", game.now_iso())
    elif kind == "set_goal":
        data = {k: p[k] for k in ("start", "end", "complexity", "work_left", "name") if k in p}
        if "complexity" in data:
            data["complexity"] = min(3, max(1, int(data["complexity"])))
        if "metric_start" in p or "metric_target" in p:
            m = dict(game.goal(p["goal_id"]).get("metric") or {})
            if "metric_start" in p:
                m["start"] = p["metric_start"]
            if "metric_target" in p:
                m["target"] = p["metric_target"]
            data["metric"] = m
        ch.update("goals", p["goal_id"], data)
    elif kind == "measure":
        game.add_measure(p["goal_id"], p["value"], p.get("note") or "", change=ch)
    elif kind == "complete_goal":
        game.set_completed(p["goal_id"], p["completed"], change=ch)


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
        ops = r["undo"] or []
        for op in ops:
            if op["table"] == "tasks" and op["op"] == "insert":
                t = db.get("tasks", op["id"])
                if t and t["done_at"]:
                    raise ProposalError(f"“{t['text']}” è già stata fatta: annullala prima")
        db.undo(ops)
        db.update("proposals", pid, {"status": "undone", "decided_at": game.now_iso()})
        game.log("proposal", f"undone · {r['title']}")
    return view(db.get("proposals", pid))
