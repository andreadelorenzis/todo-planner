"""The "To fix" page: goals of the note that are not measurable or not time-bound. The user corrects them here (the note
is never written); a goal that passes the check is estimated by the AI and joins the season."""
from . import ai, claude, db, game, notes


def _need(goal_id: str) -> dict:
    g = game.need(goal_id)
    if not g.get("fix"):
        raise KeyError("l'obiettivo non è da sistemare")
    return g


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def draft(goal_id: str, text: str | None = None, kind: str | None = None, start=None, target=None) -> dict:
    """Keeps what the user typed."""
    g = _need(goal_id)
    f = dict(g["fix"])
    if text is not None:
        f["text"] = text[:600]
    f["start"], f["target"] = _num(start), _num(target)
    data = {"fix": f}
    if kind in ("planned", "tracked", "challenge", "checklist"):
        data["gtype"] = kind
    db.update("goals", goal_id, data)
    return game.need(goal_id)


def suggest(goal_id: str) -> str:
    """The next suggestion: those of the import first, then a new one from the AI."""
    g = _need(goal_id)
    f = dict(g["fix"])
    if f["n"] + 1 < len(f["sugs"]):
        f["n"] += 1
    else:
        try:
            f["sugs"] = f["sugs"] + [ai.suggest(g, game.season(), f["sugs"][-8:])]
            f["n"] = len(f["sugs"]) - 1
        except claude.ClaudeError:
            if len(f["sugs"]) < 2:
                raise
            f["n"] = 0
    f["text"] = f["sugs"][f["n"]]
    db.update("goals", goal_id, {"fix": f})
    return f["text"]


def check(items: list[dict]) -> dict:
    """items: {id, text, type, start, target}. {"added": [ids], "errors": {id: why}, "warning"}"""
    errors, ok = {}, []
    for it in items:
        g = draft(it["id"], it.get("text"), it.get("type"), it.get("start"), it.get("target"))
        f = g["fix"]
        why = ai.problem(g, f["text"], g["gtype"], f["start"], f["target"])
        if why:
            errors[g["id"]] = why
            continue
        asked = bool(f.get("unit")) and g["gtype"] == "tracked"
        text = f["text"].strip()
        if asked and "→" not in text:
            text = f"{text}: {f['start']:g} → {f['target']:g} {f['unit']}"
        ok.append({"key": g["id"], "category": g["category"], "priority": g["priority"], "text": text, "type": g["gtype"],
                   "steps": g.get("steps") or [], "dates": notes.dates(text), "tbd": False, "context": [],
                   "metric": {"start": f["start"], "target": f["target"], "unit": f["unit"], "fmt": "n"} if asked else None,
                   "est": f["est"] if (f.get("est") or {}).get("type") == g["gtype"] else None, "first": f["text"] == f["sugs"][0]})
    warning = None
    if ok:
        others = [{"key": g["id"], "category": g["category"], "text": g["text"]} for g in game.goals(None)]
        # the first suggestion was estimated at the import: nothing to ask
        keys = {g["key"] for g in others}
        est = {it["key"]: ai.from_stored(it, game.season(), keys) for it in ok if it["est"] and it["first"]}
        more, warning = ai.estimate_goals([it for it in ok if it["key"] not in est], game.season(), others, fixed=True)
        est.update(more)
        with db.tx():
            for it in ok:
                c = {k: v for k, v in est[it["key"]].items() if k not in ("skip", "fix", "guess")}
                g = game.goal(it["key"])
                c["deps"] = list(dict.fromkeys((g.get("deps") or []) + c["deps"]))
                db.update("goals", it["key"], dict(c, fixed_text=it["text"], state="active", updated_at=game.now_iso()))
                game.log("goal", "added to the plan · " + c["name"])
            game.replan()
    return {"added": [it["key"] for it in ok], "errors": errors, "warning": warning}


def back(goal_id: str) -> None:
    """Undo of "Added to the plan"."""
    _need(goal_id)
    db.update("goals", goal_id, {"state": "fix"})
    game.replan()
