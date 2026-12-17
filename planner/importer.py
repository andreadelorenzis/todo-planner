"""Import of the goals note: a preview of new / changed / removed goals and of the effect on the character,
then, after an explicit confirmation, a backup and the import. The note is never written."""
import hashlib
from datetime import datetime

from . import actions, ai, backup, config, db, game, goals as GO, notes, progression as P


class ImportError_(Exception):
    pass


def note_info() -> dict:
    p = config.GOALS_NOTE
    info = {"path": config.GOALS_NOTE_LABEL, "exists": p.exists(), "modified": None,
            "last_import": db.kv_get("last_import"), "last_change": db.kv_get("last_change")}
    if p.exists():
        info["modified"] = datetime.fromtimestamp(p.stat().st_mtime, config.LOCAL_TZ).replace(microsecond=0).isoformat()
    return info


def _read_note() -> tuple[str, str]:
    p = config.GOALS_NOTE
    if not p.exists():
        raise ImportError_(f"nota non trovata: {config.GOALS_NOTE_LABEL}")
    text = p.read_text(encoding="utf-8")
    return text, hashlib.sha1(text.encode("utf-8")).hexdigest()


COLS = ("name", "gtype", "complexity", "shares", "hours", "week_max", "metric", "cadence", "chal", "deps", "checks",
        "deadline", "gold", "state", "fix")


def _row_from(ng: dict, est: dict, season: int, old: dict | None) -> dict:
    """The goal row the import would store: the note wins, the progress already made stays."""
    r = {"id": old["id"] if old else ng["key"], "season": season, "position": ng["position"], "category": ng["category"],
         "priority": ng["priority"], "text": ng["text"], "steps": ng["steps"], "hash": ng["hash"], "fixed_text": None,
         "removed_at": None, "added_at": None, "updated_at": game.now_iso(), **{k: est[k] for k in COLS}}
    if not old:
        return dict(r, began=config.today().isoformat(), history=[])
    r["began"] = old.get("began") or config.today().isoformat()
    for k in ("completed_at", "failed_at", "not_before", "end_by", "pulled"):
        r[k] = old.get(k)
    done = {s["text"]: s.get("done_at") for s in old.get("checks") or []}
    r["checks"] = [dict(s, done_at=done.get(s["text"])) for s in r["checks"] or []]
    r["history"] = old.get("history") or []
    if old.get("hash") and old.get("deadline") and r["deadline"] and r["deadline"] != old["deadline"]:
        r["history"] = r["history"] + [{"at": game.now_iso(), "t": "deadline", "from": old["deadline"], "to": r["deadline"]}]
    same = old.get("gtype") == r["gtype"]
    if same and r["gtype"] == "challenge":
        a, b = old.get("chal") or {}, r["chal"]
        if a.get("unit") == b["unit"]:
            b["lost"], b["total"] = a.get("lost") or [], bool(a.get("total"))
    if same and old.get("source") and r["gtype"] == "tracked" and r["metric"] and old.get("metric"):
        r["metric"] = dict(r["metric"], start=old["metric"].get("start"))      # measured by the other app
    if same and r["gtype"] == "planned" and GO.used_hours(old["id"]):
        r["seg"] = actions._seg(old)
        r["hours"] = round(max(r["hours"], GO.used_hours(old["id"])), 2)
    else:
        r["seg"] = None
    return r


def _stats_label(shares: dict) -> str:
    return " + ".join(P.KEY[s] for s in P.clean_shares(shares)) or "level only"


CPLX = {1: "low", 2: "medium", 3: "high"}


def _size(r: dict) -> str:
    """What the goal asks, by type."""
    t = r.get("gtype") or "planned"
    if t == "planned":
        return f"{game.fmt_h(r.get('hours') or 0)} h"
    if t == "tracked":
        return "→ " + game.value_text(r, (r.get("metric") or {}).get("target"))
    if t == "challenge":
        c = r.get("chal") or {}
        return f"{c.get('count')} {c.get('unit')}s in a row"
    n = len(r.get("checks") or [])
    return f"{n} step{'s' if n != 1 else ''}"


def _describe_new(r: dict) -> str:
    if r["state"] == "fix":
        return "to fix: " + ", ".join({"measurable": "not measurable", "time": "not time-bound"}[m] for m in r["fix"]["miss"])
    bits = [r["gtype"], r["priority"], _size(r), _stats_label(r["shares"]), f"{CPLX[r['complexity']]} complexity"]
    if r["deadline"]:
        bits.append(f"deadline {r['deadline']}")
    return ", ".join(bits) + f" (+{P.goal_value(r):,.0f} max XP)"


def _describe_change(old: dict, new: dict) -> list[str]:
    out = []
    if (old.get("state") or "active") != new["state"]:
        out.append("to fix" if new["state"] == "fix" else "added to the plan")
    if old["priority"] != new["priority"]:
        out.append(f"priority {old['priority']} → {new['priority']}")
    if old["text"] != new["text"]:
        out.append(f"text: “{new['text'][:90]}”")
    if new["state"] == "fix":
        return out
    if old.get("gtype") != new["gtype"]:
        out.append(f"type {old.get('gtype')} → {new['gtype']}")
    if (old.get("deadline") or "") != (new.get("deadline") or ""):
        out.append(f"deadline {old.get('deadline') or 'none'} → {new.get('deadline') or 'none'}")
    if old.get("gtype") == new["gtype"] and _size(old) != _size(new):
        out.append(f"{_size(old)} → {_size(new)}")
    if old["complexity"] != new["complexity"]:
        out.append(f"complexity {CPLX.get(old['complexity'])} → {CPLX[new['complexity']]}")
    if P.clean_shares(old.get("shares")) != P.clean_shares(new["shares"]):
        out.append(f"stats {_stats_label(old.get('shares'))} → {_stats_label(new['shares'])}")
    if old.get("category") != new["category"]:
        out.append(f"category {old.get('category')} → {new['category']}")
    vo, vn = P.goal_value(old), P.goal_value(new)
    if vo != vn:
        out.append(f"max XP {vo:,.0f} → {vn:,.0f}")
    return out


def _effect(before_rows: list[dict], after_rows: list[dict]) -> dict:
    b = P.compute([GO.progress(r) for r in before_rows if (r.get('state') or 'active') == 'active'])
    a = P.compute([GO.progress(r) for r in after_rows if (r.get('state') or 'active') == 'active'])
    caps = []
    for s in P.STATS:
        cb, ca = b["stats"][s]["cap"], a["stats"][s]["cap"]
        if cb != ca:
            caps.append(f"{P.KEY[s]} cap {cb} → {ca}")
    cb = b["cls"]["name"] if b["cls"] else "none"
    ca = a["cls"]["name"] if a["cls"] else "none"
    return {"caps": caps, "lmax": [b["lmax"], a["lmax"]], "level": [b["level"], a["level"]],
            "class": [cb, ca], "text": " · ".join(caps + [f"max level {b['lmax']} → {a['lmax']}" if b["lmax"] != a["lmax"] else f"max level {a['lmax']}",
                                                          f"class {cb} → {ca}" if cb != ca else f"class unchanged ({ca})"])}


def preview() -> dict:
    text, sha = _read_note()
    parsed = notes.parse(text)
    if not parsed["goals"]:
        raise ImportError_("nessun obiettivo trovato nella nota (righe con [P1], [P2] o [P3])")
    season_new = parsed["season"] or config.today().year
    season_cur = game.season()
    new_season = season_cur is not None and season_new != season_cur
    existing = game.goals(None)
    if new_season:      # the open goals whose deadline is in the new year go on, with their progress
        existing = [dict(g, season=season_new) for g in existing if not GO.closed(g) and (g.get("state") or "active") == "active"
                    and (g.get("deadline") or "") >= f"{season_new}-01-01"]
    skipped = []
    if not new_season:      # a goal deleted in the app stays deleted as long as its line is the same
        live = {g["text"] for g in existing}
        dead = {g["text"] for g in db.q("SELECT text FROM goals WHERE season=? AND deleted_at IS NOT NULL AND added_at IS NULL",
                                          (season_new,))} - live
        skipped = [{"name": g["text"][:80], "text": "deleted in the app"} for g in parsed["goals"] if g["text"] in dead]
        parsed["goals"] = [g for g in parsed["goals"] if g["text"] not in dead]
    # a goal added in the app is not in the note: it stays, unless the note now has the same line
    texts = {g["text"] for g in parsed["goals"]}
    app = [g for g in existing if g.get("added_at") and g["text"] not in texts]
    pairs, _, gone = notes.match(parsed["goals"], [g for g in existing if g not in app])
    # the goals of this season that are over, or carried over from the last one, stay without their line
    stay = [g for g in gone if new_season or GO.closed(g)]
    gone = [g for g in gone if g not in stay]
    stay += app
    # the AI estimates the new goals and the changed ones; the others keep what was approved or corrected
    ask = [g for g in parsed["goals"] if g["key"] not in pairs or pairs[g["key"]].get("hash") != g["hash"]]
    estimates, warning = ai.estimate_goals(ask, season_new, parsed["goals"])
    rows, kept, key_to_id, new_items, changed_items = [], set(), {}, [], []
    used_ids = {g["id"] for g in db.q("SELECT id FROM goals")}
    for ng in parsed["goals"]:
        old, est = pairs.get(ng["key"]), estimates.get(ng["key"])
        if est and est["skip"]:
            skipped.append({"name": ng["text"][:80], "text": f"skipped: {est['skip']}"})
            gone += [old] if old and not GO.closed(old) else []
            continue
        if not est:
            row = dict(old, season=season_new, position=ng["position"], steps=ng["steps"], added_at=None)
            kept.add(old["id"])
        else:
            if old and est.get("guess") and old.get("gtype"):       # no AI: what was known is better than a guess
                est = {**est, **{k: old.get(k) for k in ("name", "gtype", "complexity", "shares", "hours", "week_max", "metric",
                                                         "cadence", "chal", "gold", "deps")},
                       "deadline": est["deadline"] or old.get("deadline")}
            rid, n = ng["key"], 2
            while not old and rid in used_ids:
                rid, n = f"{ng['key']}-{n}", n + 1
            used_ids.add(rid)
            row = _row_from(dict(ng, key=rid), est, season_new, old)
        key_to_id[ng["key"]] = row["id"]
        rows.append(row)
        if old is None:
            new_items.append({"id": row["id"], "name": row["name"], "text": _describe_new(row)})
        elif est and (diff := _describe_change(old, row)):
            changed_items.append({"id": row["id"], "name": row["name"], "text": " · ".join(diff)})
    ids = {r["id"] for r in rows} | {g["id"] for g in stay}
    for r in rows:      # dependencies name note keys: they become goal ids
        r["deps"] = [d for d in dict.fromkeys(key_to_id.get(d, d) for d in r.get("deps") or []) if d in ids and d != r["id"]]
    touched = {r["id"] for r in rows if r["id"] not in kept}
    rows += stay
    removed_items = [{"id": g["id"], "name": g["name"],
                      "text": f"removed from the season (−{P.goal_value(g):,.0f} max XP)"} for g in gone]
    golds = [r for r in rows if r.get("gold")]
    for r in golds[1:]:
        r["gold"] = 0
    effect = _effect(existing, rows)
    payload = {"sha": sha, "season": season_new, "new_season": new_season,
               # an untouched goal only moves: what the user does to it before the confirmation is not lost
               "rows": [r if r["id"] in touched else {k: r.get(k) for k in ("id", "season", "position", "steps", "gold", "state", "added_at")}
                        for r in rows],
               "removed": [g["id"] for g in gone]}
    with db.tx():
        db.q("UPDATE imports SET status='expired' WHERE status='pending'")
        iid = db.insert("imports", {"created_at": game.now_iso(), "payload": payload, "status": "pending"})
    return {"id": iid, "season": season_new, "new_season": new_season, "previous_season": season_cur,
            "new": new_items, "changed": changed_items, "removed": removed_items, "skipped": skipped,
            "effect": effect, "warning": warning, "unchanged": len(rows) - len(new_items) - len(changed_items)}


def add_goal(text: str, category: str, priority: str, kind: str, deadline: str | None = None) -> dict:
    """A goal written in the app: the checks of "To fix", the estimate of the AI, then it joins the season.
    The note is never written. {"id", "name", "warning"}"""
    season = game.season()
    if season is None:
        raise ValueError("No season yet: import the note first")
    if kind not in ("planned", "tracked", "challenge", "checklist") or priority not in P.WEIGHT or not (category or "").strip():
        raise ValueError("Choose category, priority and type")
    text = " ".join((text or "").split())[:400].strip(" .")
    day = game.parse_day(deadline)
    if text and day and day.isoformat() not in notes.dates(text):
        if notes.dates(text):
            raise ValueError("The date in the text is not the deadline")
        text += f" entro il {day:%d/%m/%Y}"
    why = ai.problem({}, text, kind, None, None)
    if why:
        raise ValueError(why)
    others = game.goals(None)
    if any(g["text"].lower() == text.lower() for g in others):
        raise ValueError("This goal is already there")
    used, base, n = {g["id"] for g in db.q("SELECT id FROM goals")}, notes.slugify(text), 2
    key = base
    while key in used:
        key, n = f"{base}-{n}", n + 1
    g = {"key": key, "category": category.strip()[:60], "priority": priority, "text": text, "type": kind, "steps": [],
         "dates": notes.dates(text), "tbd": False, "context": [], "position": max([x["position"] or 0 for x in others], default=-1) + 1}
    g["hash"] = notes.fingerprint(g)
    ests, warning = ai.estimate_goals([g], season, [{"key": x["id"], "category": x["category"], "text": x["text"]} for x in others]
                                      + [g], fixed=True)
    row = dict(_row_from(g, ests[key], season, None), state="active", fix=None, added_at=game.now_iso())
    if any(x.get("gold") for x in others):
        row["gold"] = 0
    with db.tx():
        db.insert("goals", row)
        db.q("UPDATE imports SET status='expired' WHERE status='pending'")
        game.log("goal", "added · " + row["name"])
        game.replan()
    return {"id": key, "name": row["name"], "warning": warning}


def apply(import_id: int) -> dict:
    imp = db.get("imports", import_id)
    if not imp or imp["status"] != "pending":
        raise ImportError_("anteprima scaduta: rifai l'anteprima")
    _, sha = _read_note()
    p = imp["payload"]
    if sha != p["sha"]:
        raise ImportError_("la nota è cambiata dopo l'anteprima: rifai l'anteprima")
    bk = backup.create("import")
    now = game.now_iso()
    with db.tx():
        cur = game.season()
        if p["new_season"] and cur is not None:
            st = game.status()
            db.update("seasons", cur, {"closed_at": now, "summary": {
                "level": st["level"], "lmax": st["lmax"], "class": (st["cls"] or {}).get("name"),
                "rank": (st["cls"] or {}).get("rank_name"), "completed": st["completed"], "goals": st["goals"]}}, "year")
        if db.get("seasons", p["season"], "year") is None:
            db.insert("seasons", {"year": p["season"], "started_at": config.today().isoformat()})
        db.kv_set("season", p["season"])
        for r in p["rows"]:
            if db.get("goals", r["id"]) is None:
                db.insert("goals", r)
            else:
                db.update("goals", r["id"], {k: v for k, v in r.items() if k != "id"})
        for gid in p["removed"]:
            db.update("goals", gid, {"removed_at": now})
        db.update("imports", import_id, {"status": "applied", "decided_at": now})
        db.kv_set("last_import", now)
        db.kv_set("last_change", now)
        game.log("import", f"note imported: {len(p['rows'])} goals")
        game.replan()
    return {"ok": True, "backup": bk["name"], "goals": len(p["rows"]),
            "to_fix": sum(1 for r in p["rows"] if r.get("state") == "fix")}


def cancel(import_id: int) -> None:
    db.update("imports", import_id, {"status": "cancelled", "decided_at": game.now_iso()})
