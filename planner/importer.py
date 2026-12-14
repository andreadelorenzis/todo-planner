"""Import of the goals note: a preview of new / changed / removed goals and of the effect on the character,
then, after an explicit confirmation, a backup and the import. The note is never written."""
import hashlib
from datetime import datetime

from . import ai, backup, config, db, game, notes, progression as P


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


def _row_from(ng: dict, est: dict, season: int, old: dict | None) -> dict:
    """The goal row the import would store."""
    keep = old or {}
    return {"id": keep.get("id") or ng["key"], "season": season, "position": ng["position"],
            "category": ng["category"], "priority": ng["priority"], "text": ng["text"], "name": est["name"],
            "steps": ng["steps"], "deadline": ng["deadline"], "complexity": est["complexity"],
            "tbd": 1 if est["tbd"] else 0, "shares": est["shares"], "kind": est["kind"], "metric": est["metric"],
            "gold": 1 if est["gold"] else 0, "base_xp": keep.get("base_xp") or 0,
            "work_left": keep.get("work_left") if old else est["work_left"],
            "start": keep.get("start") or est["start"], "end": keep.get("end") or est["end"],
            "completed_at": keep.get("completed_at"), "removed_at": None, "hash": ng["hash"],
            "plan": est.get("plan") if "plan" in est else keep.get("plan"),
            "updated_at": game.now_iso()}


def _stats_label(shares: dict) -> str:
    return " + ".join(P.KEY[s] for s in P.clean_shares(shares)) or "level only"


CPLX = {1: "low", 2: "medium", 3: "high"}


def _describe_new(r: dict) -> str:
    x = P.goal_value({"priority": r["priority"], "complexity": r["complexity"], "tbd": r["tbd"]})
    bits = [r["priority"], _stats_label(r["shares"]), f"{CPLX[r['complexity']]} complexity"]
    if r["kind"] == "m" and r["metric"]:
        m = r["metric"]
        bits.append(f"metric → {game.fmt_value(m['target'], m['fmt'], m['unit'])}")
    if r["tbd"]:
        bits.append("target to define")
    if r["end"]:
        bits.append(f"roadmap {r['start']} → {r['end']}")
    return ", ".join(bits) + f" (+{x:,.0f} max XP)"


def _describe_change(old: dict, new: dict) -> list[str]:
    out = []
    if old["priority"] != new["priority"]:
        out.append(f"priority {old['priority']} → {new['priority']}")
    if old["text"] != new["text"]:
        out.append(f"text: “{new['text'][:90]}”")
    if (old.get("deadline") or "") != (new.get("deadline") or ""):
        out.append(f"deadline {old.get('deadline') or 'none'} → {new.get('deadline') or 'none'}")
    if [s["text"] for s in old.get("steps") or []] != [s["text"] for s in new.get("steps") or []]:
        out.append(f"steps {len(old.get('steps') or [])} → {len(new.get('steps') or [])}")
    if old["complexity"] != new["complexity"]:
        out.append(f"complexity {CPLX.get(old['complexity'])} → {CPLX[new['complexity']]}")
    if bool(old["tbd"]) != bool(new["tbd"]):
        out.append("target defined" if not new["tbd"] else "target to define")
    if P.clean_shares(old.get("shares")) != P.clean_shares(new["shares"]):
        out.append(f"stats {_stats_label(old.get('shares'))} → {_stats_label(new['shares'])}")
    if old.get("category") != new["category"]:
        out.append(f"category {old.get('category')} → {new['category']}")
    om, nm = old.get("metric") or {}, new.get("metric") or {}
    if (om.get("target"), old.get("kind")) != (nm.get("target"), new["kind"]):
        out.append("metric " + (game.fmt_value(om.get("target"), om.get("fmt") or "n", om.get("unit") or "") if om else "none")
                   + " → " + (game.fmt_value(nm.get("target"), nm.get("fmt") or "n", nm.get("unit") or "") if nm else "none"))
    vo = P.goal_value(old)
    vn = P.goal_value(new)
    if vo != vn:
        out.append(f"max XP {vo:,.0f} → {vn:,.0f}")
    return out


def _effect(before_rows: list[dict], after_rows: list[dict]) -> dict:
    b = P.compute([game.goal_input(r) for r in before_rows])
    a = P.compute([game.goal_input(r) for r in after_rows])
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
    existing = [] if new_season else game.goals()
    pairs, new, gone = notes.match(parsed["goals"], existing)
    # the AI estimates the new goals and the changed ones; the unchanged keep what was approved, unless they have no plan yet
    to_estimate = [g for g in parsed["goals"] if g["key"] not in pairs or pairs[g["key"]].get("hash") != g["hash"]
                   or not pairs[g["key"]].get("plan")]
    estimates, warning = ai.estimate_goals(to_estimate)
    rows, row_keys, new_items, changed_items, skipped = [], [], [], [], []
    used_ids = {g["id"] for g in db.q("SELECT id FROM goals")}
    for ng in parsed["goals"]:
        old = pairs.get(ng["key"])
        if ng["key"] in estimates:
            est = estimates[ng["key"]]
        else:
            est = {"name": old["name"], "complexity": old["complexity"], "tbd": bool(old["tbd"]),
                   "shares": old.get("shares") or {}, "kind": old.get("kind") or "t", "metric": old.get("metric"),
                   "gold": bool(old.get("gold")), "skip": None, "work_left": old.get("work_left"),
                   "start": old.get("start"), "end": old.get("end")}
        if est.get("skip") and not old:
            skipped.append({"name": ng["text"][:80], "text": f"skipped: {est['skip']}"})
            continue
        row_keys.append(ng["key"])
        if old is None:
            rid, n = ng["key"], 2
            while rid in used_ids:
                rid, n = f"{ng['key']}-{n}", n + 1
            used_ids.add(rid)
            ng = dict(ng, key=rid)
        row = _row_from(ng, est, season_new, old)
        rows.append(row)
        if old is None:
            new_items.append({"id": row["id"], "name": row["name"], "text": _describe_new(row)})
        else:
            diff = _describe_change(old, row)
            if diff:
                changed_items.append({"id": row["id"], "name": row["name"], "text": " · ".join(diff)})
    removed_items = [{"id": g["id"], "name": g["name"],
                      "text": f"removed from the season (−{P.goal_value(g):,.0f} max XP)"} for g in gone]
    # dependencies name note keys: they become goal ids
    key_to_id = {k: r["id"] for k, r in zip(row_keys, rows)}
    for r in rows:
        if r.get("plan") and r["plan"].get("depends_on"):
            r["plan"] = dict(r["plan"], depends_on=[key_to_id.get(d, d) for d in r["plan"]["depends_on"]])
    golds = [r for r in rows if r["gold"]]
    for r in golds[1:]:
        r["gold"] = 0
    effect = _effect(existing, rows)
    payload = {"sha": sha, "season": season_new, "new_season": new_season, "rows": rows,
               "removed": [g["id"] for g in gone]}
    with db.tx():
        db.q("UPDATE imports SET status='expired' WHERE status='pending'")
        iid = db.insert("imports", {"created_at": game.now_iso(), "payload": payload, "status": "pending"})
    return {"id": iid, "season": season_new, "new_season": new_season, "previous_season": season_cur,
            "new": new_items, "changed": changed_items, "removed": removed_items, "skipped": skipped,
            "effect": effect, "warning": warning, "unchanged": len(rows) - len(new_items) - len(changed_items)}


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
    return {"ok": True, "backup": bk["name"], "goals": len(p["rows"])}


def cancel(import_id: int) -> None:
    db.update("imports", import_id, {"status": "cancelled", "decided_at": game.now_iso()})
