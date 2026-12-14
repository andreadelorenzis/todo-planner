from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from planner import backup, db, game, importer, proposals, tools
from planner.server import app

H = {"Authorization": "Bearer t0k"}


def do_import():
    pv = importer.preview()
    importer.apply(pv["id"])
    return pv


def test_parse_and_first_import():
    pv = importer.preview()
    assert pv["season"] == 2031 and not pv["new_season"]
    assert len(pv["new"]) == 11 and not pv["changed"] and not pv["removed"]
    assert pv["skipped"] and "scherma" in pv["skipped"][0]["name"]
    assert pv["warning"]                      # no AI in the tests: heuristics
    assert game.goals() == []                 # nothing written before the confirmation
    res = importer.apply(pv["id"])
    assert res["goals"] == 11 and res["backup"].endswith("-import.db")
    gs = {g["id"]: g for g in game.goals()}
    assert gs["finire-master"]["deadline"] == "2031-02-28"
    assert gs["imparare-elettronica-traguardo-definire"]["tbd"] == 1
    assert gs["ottenere-20k-patrimonio"]["gold"] == 1
    assert game.status()["level"] == 1


def test_reimport_detects_changes_and_removals(isolated):
    do_import()
    note = isolated["note"]
    text = note.read_text(encoding="utf-8")
    text = text.replace("**[P2]** Studiare statistica", "**[P1]** Studiare statistica")
    text = text.replace("- **[P3]** Fare 3 mesi di scherma\n", "")
    text = text.replace("### Corsa\n", "### Corsa\n\n- **[P3]** Correre una mezza maratona\n")
    note.write_text(text, encoding="utf-8")
    pv = importer.preview()
    assert [c["name"] for c in pv["changed"]] and "priority P2 → P1" in pv["changed"][0]["text"]
    assert len(pv["removed"]) == 1 and len(pv["new"]) == 1
    note.write_text(text + "\n", encoding="utf-8")
    with pytest.raises(importer.ImportError_):     # the note changed after the preview
        importer.apply(pv["id"])
    pv = importer.preview()
    importer.apply(pv["id"])
    assert len(game.goals()) == 11


def test_task_xp_is_frozen_and_undo_removes_it():
    do_import()
    tid = game.add_task("scrivere capitolo 1", "2030-12-14", "finire-master", difficulty=5)
    t = game.today_view()["tasks"][0]
    assert t["xp"] > 0
    xp = t["xp"]
    game.set_task_done(tid, True)
    assert db.get("tasks", tid)["xp"] == xp
    before = game.status()["tot"]
    # a later replan of the goal does not change the XP already written
    db.update("goals", "finire-master", {"work_left": 3})
    assert game.status()["tot"] == before
    game.set_task_done(tid, False)
    assert game.status()["tot"] == 0


def test_metric_goal_and_gold():
    do_import()
    gid = "ottenere-20k-patrimonio"
    assert game.gold()["value"] is None
    game.add_measure(gid, 10000)                 # the first measure is the start
    assert game.status()["tot"] == 0
    game.add_measure(gid, 15000)
    st = game.status()
    assert st["gold"]["value"] == 15000 and st["tot"] == 5000
    game.add_measure(gid, 12000)                 # it can go down
    assert game.status()["tot"] == 2000


def test_complete_goal_gives_full_value():
    do_import()
    game.set_completed("finire-master", True)
    assert game.status()["tot"] == 15000 * 2 / 3 * 1 or game.status()["tot"] == 10000


def test_proposal_approve_and_undo():
    do_import()
    p = proposals.create("add_todo", {"text": "prenotare esame", "goal_id": "ottenere-certificazione-cloud",
                                      "difficulty": 2, "day": "2030-12-15"}, "mcp")
    assert p["status"] == "pending" and p["source_label"] == "via MCP"
    assert not db.q("SELECT * FROM tasks")
    p = proposals.decide(p["id"], True)
    assert p["status"] == "approved"
    assert len(db.q("SELECT * FROM tasks")) == 1
    p = proposals.undo(p["id"])
    assert p["status"] == "undone" and not db.q("SELECT * FROM tasks")


def test_week_plan_replaces_open_planned_tasks_only():
    do_import()
    keep_done = game.add_task("fatto", "2030-12-16", "finire-master", difficulty=2, source="plan")
    game.set_task_done(keep_done, True)
    own = game.add_task("mio todo", "2030-12-16")
    old = game.add_task("vecchio piano", "2030-12-17", "finire-master", difficulty=2, source="plan")
    res = tools.call("propose_week_plan", {"week": "2030-12-16", "tasks": [
        {"day": "2030-12-16", "goal_id": "finire-master", "text": "nuovo", "minutes": 60, "difficulty": 3},
        {"day": "2030-12-01", "goal_id": "finire-master", "text": "nel passato", "minutes": 60, "difficulty": 3}],
        "milestones": [{"goal_id": "finire-master", "week": "2030-12-16", "text": "bozza"}]}, "chat")
    pid = res["proposal"]
    proposals.decide(pid, True)
    texts = {t["text"] for t in db.q("SELECT * FROM tasks")}
    assert texts == {"fatto", "mio todo", "nuovo"}
    assert db.q("SELECT text FROM milestones")[0]["text"] == "bozza"
    proposals.undo(pid)
    texts = {t["text"] for t in db.q("SELECT * FROM tasks")}
    assert texts == {"fatto", "mio todo", "vecchio piano"} and not db.q("SELECT * FROM milestones")
    assert own and old


def test_done_tasks_cannot_be_replanned():
    do_import()
    tid = game.add_task("x", "2030-12-14", "finire-master", difficulty=2)
    game.set_task_done(tid, True)
    assert "error" in tools.call("update_task", {"task_id": tid, "day": "2030-12-20"}, "chat")


def test_backup_and_restore():
    do_import()
    b = backup.create("manual")
    game.set_completed("finire-master", True)
    backup.restore(b["name"])
    assert not game.goal("finire-master")["completed_at"]
    assert any(x["reason"] == "restore" for x in backup.listing())


def test_api_auth_and_views():
    with TestClient(app) as c:
        assert c.get("/api/health").json() == {"ok": True, "auth": True}
        assert c.get("/api/status").status_code == 401
        assert c.post("/api/import/preview", headers=H).status_code == 200
        pv = c.post("/api/import/preview", headers=H).json()
        assert c.post(f"/api/import/{pv['id']}/apply", headers=H, json={"confirm": False}).status_code == 400
        assert c.post(f"/api/import/{pv['id']}/apply", headers=H, json={"confirm": True}).status_code == 200
        r = c.post("/api/tasks", headers=H, json={"text": "comprare il pane"})
        tid = r.json()["id"]
        assert c.get("/api/today", headers=H).json()["tasks"][0]["xp"] == 0
        assert c.post(f"/api/tasks/{tid}/done", headers=H, json={"done": True}).json()["status"]["level"] == 1
        for path in ("/api/week", "/api/roadmap", "/api/goals", "/api/note", "/api/proposals", "/api/chat"):
            assert c.get(path, headers=H).status_code == 200, path
        assert c.patch("/api/goals/finire-master/span", headers=H, json={"start": "2031-01-01", "end": "2031-02-28"}).status_code == 200
        assert c.get("/").status_code == 200


def test_mcp_lists_and_calls_tools():
    do_import()
    with TestClient(app) as c:
        hdr = dict(H, Accept="application/json, text/event-stream")
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
        assert c.post("/mcp", json=init, headers={"Accept": hdr["Accept"]}).status_code == 401
        assert c.post("/mcp", json=init, headers=hdr).status_code == 200
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=hdr)
        names = {t["name"] for t in r.json()["result"]["tools"]}
        assert {"get_status", "add_todo", "request_plan"} <= names
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "add_todo", "arguments": {"text": "da MCP", "goal_id": "finire-master", "difficulty": 3}}}, headers=hdr)
        assert "pending" in r.json()["result"]["content"][0]["text"]
        assert proposals.listing("pending")[0]["source"] == "mcp"


def test_old_todos_are_migrated_once(isolated):
    from planner import config, migrate
    (config.DATA_DIR / "todo.txt").write_text("- [x] fatto\n- [ ] lavare\n- [ ] lavare\nAcquisti:\n- roba\n", encoding="utf-8")
    migrate.old_todos()
    migrate.old_todos()
    assert [t["text"] for t in db.q("SELECT * FROM tasks")] == ["lavare"]


def test_set_goal_metric_start_and_undo():
    do_import()
    gid = "ottenere-20k-patrimonio"
    game.add_measure(gid, 15000)
    p = proposals.create("set_goal", {"goal_id": gid, "metric_start": 10000}, "chat")
    assert p["rows"][0]["what"] == "Metric start"
    proposals.decide(p["id"], True)
    assert game.status()["tot"] == 5000
    proposals.undo(p["id"])
    assert game.goal(gid)["metric"]["start"] is None


def fake_claude(monkeypatch):
    """A stand-in for Claude that answers each schema from the prompt it gets."""
    import re
    from planner import ai, claude

    def ask(system, prompt, schema, timeout=None):
        if schema is ai.PLANS_SCHEMA:
            part = prompt.split("Estimate these goals:")[1]
            keys = re.findall(r"key=([\w-]+)", part)
            return {"goals": [{"key": k, "habit_hours": 2 if "corsa" in k or "collo" in k else None,
                               "depends_on": ["finire-master"] if k.startswith("ottenere-certificazione") else [],
                               "steps": [{"text": "parte uno", "hours": 12, "note_index": 0},
                                         {"text": "ripasso", "hours": 6, "note_index": None}]} for k in keys]}
        if schema is ai.SEASON_SCHEMA:
            ms, month = [], None
            for line in prompt.split("\n"):
                m = re.match(r"^\w+ \d{4} \((\d{4}-\d{2})\):$", line)
                if m:
                    month = m.group(1)
                g = re.search(r"\[([\w-]+)\] [\d.]+ h; steps", line)
                if g and month:
                    ms.append({"goal_id": g.group(1), "month": month, "text": f"traguardo {month}"})
            return {"summary": "stagione", "milestones": ms}
        if schema is ai.WEEK_SCHEMA:
            wk = re.search(r"tasks: daily tasks for the week (\d{4}-\d{2}-\d{2})", prompt) or \
                re.search(r"Plan the week (\d{4}-\d{2}-\d{2})", prompt)
            d = date.fromisoformat(wk.group(1))
            tasks = [{"day": (d + timedelta(days=6)).isoformat(), "goal_id": "finire-master", "text": f"t{i}",
                      "minutes": 60, "difficulty": 2, "metric_delta": None} for i in range(9)]
            return {"summary": "mese", "tasks": tasks, "work_left": [],
                    "milestones": [{"goal_id": "finire-master", "week": d.isoformat(), "text": "settimana"}]}
        raise AssertionError("unexpected schema")

    monkeypatch.setattr(claude, "ask", ask)
    monkeypatch.setattr(claude, "available", lambda: None)


def test_season_plan_flow(monkeypatch):
    from planner import ai, season as SP
    do_import()
    fake_claude(monkeypatch)
    db.kv_set("difficulty", "hunter")
    assert len(game.unestimated()) == len(game.goals())
    tools.ensure_estimates()
    assert not game.unestimated()
    master = game.goal("finire-master")["plan"]
    assert master["steps"][0] == {"text": "scrivere la tesi (entro 15/01/2031)", "hours": 12, "due": "2031-01-15",
                                  "source": "note"}
    assert [s["source"] for s in master["steps"]] == ["note", "note", "ai"]     # the forgotten note step is back
    assert master["steps"][1]["due"] == "2031-02-20"
    payload = ai.plan_season()
    # the week's tasks fit the daily load: never on the rest day (Sunday for Intense), at most 5 a day
    days = [t["day"] for t in payload["tasks"]]
    assert all(date.fromisoformat(d).weekday() != 6 for d in days)
    assert max(days.count(d) for d in days) <= SP.MODES["hunter"]["tasks"][1]
    assert payload["month_milestones"] and all(m["week"] is None for m in payload["month_milestones"])
    p = proposals.create("season_plan", payload, "system")
    assert p["title"] == "Plan the season 2031"
    proposals.decide(p["id"], True)
    r = game.roadmap_view()
    assert r["difficulty"] == "hunter" and r["steps"]["finire-master"]
    assert sum(r["month_hours"]["2030-12"].values()) > 0
    cert = next(g for g in game.goals() if g["id"].startswith("ottenere-certificazione"))
    assert cert["start"] > game.goal("finire-master")["start"]          # it waits for the master
    assert db.q("SELECT COUNT(*) n FROM milestones WHERE week IS NULL")[0]["n"] == len(payload["month_milestones"])
    proposals.undo(p["id"])
    assert game.season_plan() is None and not db.q("SELECT * FROM milestones")


def test_difficulty_api(monkeypatch):
    do_import()
    c = TestClient(app)
    r = c.get("/api/difficulty", headers=H).json()
    assert r["current"] is None and r["missing"] == len(game.goals())
    assert [m["id"] for m in r["modes"]] == ["wanderer", "hunter", "brutal"] and r["modes"][0]["p1_by"] is None
    fake_claude(monkeypatch)
    tools.ensure_estimates()
    r = c.get("/api/difficulty", headers=H).json()
    by = {m["id"]: m["p1_by"] for m in r["modes"]}
    assert by["brutal"] <= by["hunter"] <= by["wanderer"]
    monkeypatch.setattr(tools, "start_plan_job", lambda *a: {"job": 1})
    r = c.post("/api/difficulty", json={"mode": "brutal"}, headers=H).json()
    assert r["plan_job"] == {"job": 1} and game.difficulty() == "brutal"
    assert c.post("/api/difficulty", json={"mode": "easy"}, headers=H).status_code == 400
