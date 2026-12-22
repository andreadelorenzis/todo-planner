"""What the user does to goals and tasks (directly, not through proposals). After a change of a goal the plan of the
week is made again by the algorithm, without AI."""
import re

from . import config, db, goals as GO, progression as P
from .game import goal, goals, log, need, now_iso, parse_day, plan, replan
from .goals import closed, deadline

EPS = 0.01
PLANNING = {"priority", "deadline", "hours", "week_max", "not_before", "end_by", "pulled"}        # the fields that move the plan


def _remember(g: dict) -> None:
    """The last change of a goal can be undone."""
    db.kv_set("undo_goal", {"goal": g, "ticks": db.q("SELECT * FROM ticks WHERE goal_id=?", (g["id"],))})


def undo_goal(goal_id: str) -> None:
    u = db.kv_get("undo_goal")
    if not u or u["goal"]["id"] != goal_id:
        raise ValueError("niente da annullare")
    with db.tx():
        db.update("goals", goal_id, {k: v for k, v in u["goal"].items() if k != "id"})
        db.q("DELETE FROM ticks WHERE goal_id=?", (goal_id,))
        for t in u["ticks"]:
            db.insert("ticks", t)
        db.q("DELETE FROM kv WHERE key='undo_goal'")
        for t in u.get("todos") or []:
            if db.get("tasks", t["id"]):
                db.update("tasks", t["id"], {"goal_id": goal_id, "hours": t["hours"]})
        log("goal", f"undone · {u['goal']['name']}")
        replan((goal_id,))


def _hist(g: dict, *events: tuple) -> list:
    """The history of the goal with new (type, from, to) events."""
    return (g.get("history") or []) + [{"at": now_iso(), "t": t, "from": a, "to": b} for t, a, b in events]


# ---------------------------------------------------------------- tasks

def set_task_done(task_id: int, done: bool, hours: float | None = None) -> dict:
    """hours: the hours really worked; the planned ones when they are not given."""
    with db.tx():
        t = db.get("tasks", task_id)
        if not t:
            raise KeyError("attività non trovata")
        if bool(t["done_at"]) == done:
            return t
        g = goal(t.get("goal_id"))
        if done:
            h = hours if hours and hours > 0 else t.get("hours")
            if g and GO.counted(g["id"]):       # its progress comes only from the tracker
                h = None
            xp = P.work_xp(GO.progress(g), h or 0) if g else 0
            db.update("tasks", task_id, {"done_at": now_iso(), "xp": xp, "worked": h if g else None})
            log("task", f"+{xp} XP · {t['text']}")
        else:
            db.update("tasks", task_id, {"done_at": None, "xp": None, "worked": None})
            log("task", f"undone · {t['text']}")
        if g:
            replan()
        return db.get("tasks", task_id)


def add_task(text: str, day: str | None = None, goal_id: str | None = None, hours: float | None = None,
             source: str = "adhoc", change: db.Change | None = None, time: str | None = None) -> int:
    text = (text or "").strip()
    if not text:
        raise ValueError("testo vuoto")
    if goal_id:
        g = goal(goal_id)
        if not g:
            raise ValueError(f"obiettivo {goal_id} non trovato")
        hours = None if g.get("gtype") != "planned" or GO.counted(goal_id) else float(hours) if hours and float(hours) > 0 else 1.0
    data = {"text": text[:300], "day": (parse_day(day) or config.today()).isoformat(), "goal_id": goal_id or None,
            "hours": hours if goal_id else None, "source": source, "created_at": now_iso(),
            "time": _time(time)}
    return change.insert("tasks", data) if change else db.insert("tasks", data)


def _time(t: str | None) -> str | None:
    if not t:
        return None
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        raise ValueError("ora non valida")
    return t


def edit_task(task_id: int, p: dict) -> None:
    """The text, the day and the time of a todo of the user."""
    t = db.get("tasks", task_id)
    if not t or t["source"] in ("plan", "auto"):
        raise KeyError("attività non trovata")
    data = {}
    if "text" in p:
        data["text"] = str(p["text"] or "").strip()[:300]
        if not data["text"]:
            raise ValueError("testo vuoto")
    if "day" in p:
        if not parse_day(p["day"]):
            raise ValueError("data non valida")
        data["day"] = parse_day(p["day"]).isoformat()
    if "time" in p:
        data["time"] = _time(p["time"])
    db.update("tasks", task_id, data)


def link_task(task_id: int, goal_id: str, hours: float | None = None) -> None:
    """A todo becomes extra work of a goal: the plan changes only when it is done. Only planned goals take hours."""
    t, g = db.get("tasks", task_id), goal(goal_id)
    if not t or t["done_at"]:
        raise ValueError("attività non trovata")
    plan_ = bool(g) and g.get("gtype") == "planned" and not GO.counted(goal_id)
    if not g or closed(g) or (plan_ and not (hours and hours > 0)):
        raise ValueError("servono un obiettivo aperto e le ore")
    db.update("tasks", task_id, {"goal_id": goal_id, "hours": float(hours) if plan_ else None})


# ---------------------------------------------------------------- values, ticks, steps

def add_measure(goal_id: str, value: float, note: str = "", change: db.Change | None = None) -> int:
    g = goal(goal_id)
    if not g or g.get("gtype") != "tracked":
        raise ValueError("obiettivo senza un valore da aggiornare")
    data = {"goal_id": goal_id, "value": float(value), "at": now_iso(), "note": note}
    rid = change.insert("measures", data) if change else db.insert("measures", data)
    log("measure", f"{g['name']}: {value:g}")
    return rid


def drop_measures(goal_id: str) -> None:
    """Takes back the values entered today."""
    db.q("DELETE FROM measures WHERE goal_id=? AND at LIKE ?", (goal_id, config.today().isoformat() + "%"))


def set_tick(goal_id: str, p: str, done: bool) -> None:
    g, d = need(goal_id), parse_day(p)
    if g.get("gtype") != "challenge" or not d:
        raise ValueError("periodo non valido")
    c = g.get("chal") or {}
    d = GO.period(d, c.get("unit") or "day")
    if d > config.today():
        raise ValueError("non si può spuntare il futuro")
    k = d.isoformat()
    with db.tx():
        db.q("DELETE FROM ticks WHERE goal_id=? AND period=?", (goal_id, k))
        if done:
            db.insert("ticks", {"goal_id": goal_id, "period": k, "at": now_iso()})
        if k in (c.get("lost") or []):
            db.update("goals", goal_id, {"chal": dict(c, lost=[x for x in c["lost"] if x != k])})


def restart(goal_id: str) -> None:
    """A challenge with missed periods starts over: the streak and its XP are gone."""
    g = need(goal_id)
    c = GO.challenge(g, config.today())
    if not c["missed"]:
        raise ValueError("nessun periodo saltato")
    _remember(g)
    lost = set(g["chal"].get("lost") or []) | {p.isoformat() for p in c["missed"]}
    db.update("goals", goal_id, {"chal": dict(g["chal"], lost=sorted(lost)), "history": _hist(g, ("restart", c["streak"], 0))})
    log("goal", f"started over · {g['name']}")


def set_check(goal_id: str, i: int, done: bool, value: float | None = None) -> bool:
    """Ticks a step; the last one of a checklist completes the goal, the first one when one is enough. value: where a
    step with a target is, done over it. Returns whether the goal was completed."""
    g = need(goal_id)
    cs = GO.checks(g)
    if not 0 <= i < len(cs):
        raise ValueError("passo non trovato")
    new = {}
    if value is not None:
        if not cs[i].get("target") or value < 0:
            raise ValueError("valore non valido")
        done, new = (value >= cs[i]["target"] if cs[i].get("reach") else value > cs[i]["target"]), {"value": value}
    cs = [dict(s, **new, done_at=(s.get("done_at") or now_iso()) if done else None) if k == i else s for k, s in enumerate(cs)]
    db.update("goals", goal_id, {"checks": cs})
    if g.get("gtype") == "checklist" and not closed(g) and (any if GO.is_any(g) else all)(s.get("done_at") for s in cs):
        _remember(g)
        set_completed(goal_id, True, remember=False)
        return True
    return False


# ---------------------------------------------------------------- goals

def set_completed(goal_id: str, completed: bool = True, change: db.Change | None = None, remember: bool = True) -> None:
    g = need(goal_id)
    if not completed:
        raise ValueError("per riaprire un obiettivo servono le ore o una nuova scadenza")
    if remember and not change:
        _remember(g)
    (change.update if change else db.update)("goals", goal_id, {
        "completed_at": now_iso(), "failed_at": None, "history": _hist(g, ("completed", None, None))})
    log("goal", "completed · " + g["name"])
    replan()


def fail(goal_id: str) -> None:
    g = need(goal_id)
    _remember(g)
    db.update("goals", goal_id, {"failed_at": now_iso(), "completed_at": None, "history": _hist(g, ("failed", None, None))})
    log("goal", "failed · " + g["name"])
    replan()


def delete(goal_id: str) -> None:
    """The goal leaves the season with its XP. The note is not written: an import skips the same line from now on."""
    g, now = need(goal_id), now_iso()
    with db.tx():
        _remember(g)
        todos = db.q("SELECT id, hours FROM tasks WHERE goal_id=? AND done_at IS NULL AND source<>'plan'", (goal_id,))
        db.kv_set("undo_goal", dict(db.kv_get("undo_goal"), todos=todos))
        for t in todos:         # the user's own todos stay, without the goal
            db.update("tasks", t["id"], {"goal_id": None, "hours": None})
        db.update("goals", goal_id, {"removed_at": now, "deleted_at": now})
        db.q("UPDATE imports SET status='expired' WHERE status='pending'")      # its preview still has the goal
        log("goal", "deleted · " + g["name"])
        replan()


def _seg(g: dict) -> dict:
    """The XP earned with the hours so far: what is left is split again over the new hours."""
    inp = dict(GO.progress(g), completed=False)
    return {"xp": round(P.planned_xp(inp), 2), "hours": inp["used"]}


def _total(g: dict, total: float, events: list) -> dict:
    if not total > 0:
        raise ValueError("ore non valide")
    if abs(total - (g.get("hours") or 0)) < EPS:
        return {}
    events.append(("hours", g.get("hours"), round(total, 2)))
    return {"hours": round(total, 2), "seg": _seg(g)}


def edit_fields(g: dict, p: dict) -> tuple[dict, list]:
    """The columns a change of the user gives, and the events of the history."""
    data, ev = {}, []
    t = g.get("gtype") or "planned"
    if str(p.get("name") or "").strip():
        data["name"] = str(p["name"]).strip()[:80]
    if p.get("priority") in P.WEIGHT:
        data["priority"] = p["priority"]
    if p.get("complexity") in (1, 2, 3):
        data["complexity"] = p["complexity"]
    if p.get("deadline"):
        d = parse_day(p["deadline"])
        if not d:
            raise ValueError("data non valida")
        if d != deadline(g):
            ev.append(("deadline", g.get("deadline"), d.isoformat()))
            data["deadline"] = d.isoformat()
    if "not_before" in p:
        data.update(not_before=GO.iso(parse_day(p["not_before"])), pulled=None)
    if t == "planned":
        if "end_by" in p:
            e, s = parse_day(p["end_by"]), parse_day(data.get("not_before", g.get("not_before")))
            if e and (e < config.today() or (s and e < s)):
                raise ValueError("la fine viene prima dell'inizio")
            data["end_by"] = GO.iso(e)
        if p.get("add_hours"):
            data.update(_total(g, (GO.used_hours(g["id"]) if closed(g) else max(g.get("hours") or 0, GO.used_hours(g["id"])))
                               + float(p["add_hours"]), ev))
        elif p.get("hours") is not None:
            data.update(_total(g, float(p["hours"]), ev))
        if "week_max" in p:
            data["week_max"] = float(p["week_max"]) if p["week_max"] else None
            if data["week_max"] != g.get("week_max") and "end_by" not in p:
                data["end_by"] = None       # the pace decides the end again
    elif t == "tracked":
        m = dict(g.get("metric") or {}, **{k: float(p[k]) for k in ("start", "target") if p.get(k) is not None})
        if m != g.get("metric"):
            data["metric"] = m
        if p.get("cadence") in ("week", "month"):
            data["cadence"] = p["cadence"]
    elif t == "challenge" and (p.get("count") or p.get("total") is not None):
        c = dict(g.get("chal") or {})
        if p.get("count"):
            c["count"] = max(1, int(p["count"]))
        if p.get("total") is not None:
            c["total"] = bool(p["total"])
        data["chal"] = c
    if "source" in p:
        from . import sources       # it reads the goals through game, like this module
        data["source"] = sources.clean(dict(g, **data), p["source"])
        if data["source"] != g.get("source"):
            data["sync"] = None
    if t in ("checklist", "planned", "challenge") and isinstance(p.get("steps"), list):
        was, now = GO.checks(g), {str(x.get("text") or "").strip()[:200] for x in p["steps"]}
        old = {s["text"]: s for s in was}
        for k, x in enumerate(p["steps"]):      # the same place with another text: the step was renamed
            if k < len(was) and len(was) == len(p["steps"]) and was[k]["text"] not in now:
                old.setdefault(str(x.get("text") or "").strip()[:200], was[k])
        cs = [(str(x.get("text") or "").strip()[:200], GO.iso(parse_day(x.get("date")))) for x in p["steps"]]
        data["checks"] = [{**(old.get(x) or {"done_at": None}), "text": x, "date": d} for x, d in cs if x]
        if not data["checks"] and t == "checklist":
            raise ValueError("serve almeno un passo")
    return data, ev


def edit(goal_id: str, p: dict, change: db.Change | None = None) -> None:
    g = need(goal_id)
    data, ev = edit_fields(g, p)
    if not data:
        return
    if ev:
        data["history"] = _hist(g, *ev)
    if not change:
        _remember(g)
    (change.update if change else db.update)("goals", goal_id, data)
    log("goal", "changed · " + g["name"])
    if data.get("source"):
        from . import sources
        sources.sync(need(goal_id))
    replan((goal_id,) if PLANNING & set(data) else ())


def start(goal_id: str) -> None:
    """The user starts a goal before the plan does: it gets hours from this week on, before the others."""
    g = need(goal_id)
    if g.get("gtype") != "planned" or closed(g) or g.get("state") == "fix":
        raise ValueError("solo un obiettivo a ore aperto si può iniziare")
    _remember(g)
    db.update("goals", goal_id, {"pulled": config.today().isoformat()})
    log("goal", "started · " + g["name"])
    replan((goal_id,))


def reopen(goal_id: str, hours: float | None = None, new_deadline: str | None = None) -> None:
    """A closed goal goes back to work: the completion bonus is taken back and split again over the new hours; a
    challenge starts from zero."""
    g, today = need(goal_id), config.today()
    if not closed(g):
        raise ValueError("l'obiettivo è già aperto")
    dl = parse_day(new_deadline) or deadline(g)
    if not dl or dl <= today:
        raise ValueError("serve una nuova scadenza")
    data, ev = edit_fields(g, {"deadline": dl.isoformat()})
    t = g.get("gtype") or "planned"
    if t == "planned" and not GO.counted(goal_id):
        if not hours or not hours > 0:
            raise ValueError("servono le ore ancora da fare")
        more, e2 = edit_fields(g, {"add_hours": hours})
        data.update(more, seg=_seg(g))
        ev += e2
    _remember(g)
    if t == "challenge":
        c = GO.challenge(g, today)
        cut = GO.step(c["now"], c["unit"], -1).isoformat()
        data["chal"] = dict(g["chal"], lost=sorted(set(g["chal"].get("lost") or []) | {cut}))
        db.q("DELETE FROM ticks WHERE goal_id=? AND period>=?", (goal_id, cut))
    elif t == "checklist":
        cs = GO.checks(g)
        if GO.is_any(g):
            data["checks"] = [dict(s, done_at=None) for s in cs]
        elif cs and all(s.get("done_at") for s in cs):
            data["checks"] = cs[:-1] + [dict(cs[-1], done_at=None)]
    db.update("goals", goal_id, dict(data, completed_at=None, failed_at=None, history=_hist(g, ("reopened", None, None), *ev)))
    log("goal", "reopened · " + g["name"])
    replan((goal_id,))


def preview(goal_id: str, p: dict) -> dict:
    """What a change would do, before saving it: the expected end, the XP per hour, the goals that move."""
    g = need(goal_id)
    before = plan()["info"]
    data, _ = edit_fields(g, p)
    if closed(g):
        data.update(completed_at=None, failed_at=None)
    after = plan(change={goal_id: data})["info"]
    names = {x["id"]: x["name"] for x in goals()}
    a = after.get(goal_id) or {}
    moved = [{"name": names[k], "from": GO.iso(before[k]["end"]), "to": GO.iso(v["end"])} for k, v in after.items()
             if k != goal_id and k in before and v["kind"] != "fixed" and v["end"] and before[k]["end"] and v["end"] > before[k]["end"]]
    out = {"expected": GO.iso(a.get("end")), "late": bool(a.get("late")), "moved": moved[:4], "max": P.goal_value(g)}
    if g.get("gtype") == "planned":
        inp = dict(GO.progress(dict(g, **data)), completed=False)
        full = P.planned_xp(dict(inp, used=max(inp["used"], inp["hours"])))
        out.update(rate=round(P.hour_rate(inp)), hours=inp["hours"], used=inp["used"], bonus=round(P.goal_value(g) - full))
    return out


def set_dep(goal_id: str, dep: str, on: bool) -> None:
    """goal_id starts after dep (or no longer)."""
    g = need(goal_id)
    need(dep)
    deps = [d for d in g.get("deps") or [] if d != dep]
    if on:
        links = {x["id"]: x.get("deps") or [] for x in goals()}

        def reaches(a: str, seen: tuple = ()) -> bool:
            return a == goal_id or any(reaches(d, seen + (a,)) for d in links.get(a, []) if d not in seen)
        if reaches(dep):
            raise ValueError("These two goals would wait for each other")
        deps.append(dep)
    db.update("goals", goal_id, {"deps": deps})
    replan((goal_id,))
