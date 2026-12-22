"""The planner from the note to the XP: import, goals to fix, the four types, decisions, proposals, API."""
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from planner import actions, ai, backup, config, db, fix, game, goals as GO, importer, llm, migrate, notes, proposals, \
    scheduler, tools
from planner.server import app

H = {"Authorization": "Bearer t0k"}
MASTER, GOLD = "finire-master", "ottenere-20k-patrimonio"


def do_import():
    pv = importer.preview()
    importer.apply(pv["id"])
    return pv


def add(gid, gtype, **k):
    """A goal straight into the season of the tests (2031, today is Saturday 2030-12-14)."""
    if db.get("seasons", 2031, "year") is None:
        db.insert("seasons", {"year": 2031, "started_at": "2030-12-14"})
        db.kv_set("season", 2031)
        db.kv_set("difficulty", "hunter")
    data = {"id": gid, "season": 2031, "position": len(game.goals(None)), "category": "Career", "priority": "P1", "text": gid,
            "name": gid, "steps": [], "complexity": 3, "shares": {"INT": 1}, "state": "active", "gtype": gtype, "deps": [],
            "began": "2030-12-14", "history": [], "checks": [], "deadline": "2031-06-30", "gold": 0, "hash": gid}
    if gtype == "planned":
        data.update(hours=20, week_max=8)
    db.insert("goals", {**data, **k})
    return gid


def at(isolated, y, m, d):
    isolated["clock"]["now"] = datetime(y, m, d, 10, 0, tzinfo=config.LOCAL_TZ)


def rows(kind=None):
    return [t for t in game.today_view()["tasks"] if not kind or t["kind"] == kind]


# ---------------------------------------------------------------- import

def test_parse_and_first_import():
    pv = importer.preview()
    assert pv["season"] == 2031 and len(pv["new"]) == 11 and not pv["changed"] and not pv["removed"]
    assert pv["skipped"] and "scherma" in pv["skipped"][0]["name"]
    assert pv["warning"]                      # no AI in the tests: heuristics
    assert game.goals(None) == []             # nothing written before the confirmation
    res = importer.apply(pv["id"])
    assert res["goals"] == 11 and res["backup"].endswith("-import.db")
    gs = {g["id"]: g for g in game.goals(None)}
    assert gs[MASTER]["deadline"] == "2031-02-28" and gs[MASTER]["state"] == "active"
    assert [s["date"] for s in gs[MASTER]["checks"]] == ["2031-01-15", "2031-02-20"]
    tbd = gs["imparare-elettronica-traguardo-definire"]
    assert tbd["state"] == "fix" and tbd["fix"]["miss"] == ["measurable", "time"]
    fence = next(g for g in gs.values() if g["gtype"] == "challenge" and "scherma" in g["text"])
    assert fence["chal"] == {"unit": "month", "count": 3, "hours": 2.0, "lost": []} and fence["deadline"] == "2031-12-31"
    assert game.status()["level"] == 1


def test_reimport_keeps_untouched_goals_and_the_note_wins(isolated):
    do_import()
    note = isolated["note"]
    actions.edit(MASTER, {"hours": 33})
    actions.edit("ottenere-certificazione-cloud", {"hours": 44})
    text = note.read_text(encoding="utf-8")
    assert "31/12" not in text
    text = text.replace("entro il 28/02/2031", "entro il 15/03/2031").replace("- **[P3]** Fare 3 mesi di scherma\n", "")
    text = text.replace("### Corsa\n", "### Corsa\n\n- **[P3]** Correre una mezza maratona entro il 01/10/2031\n")
    note.write_text(text, encoding="utf-8")
    pv = importer.preview()
    assert len(pv["changed"]) == 1 and "deadline 2031-02-28 → 2031-03-15" in pv["changed"][0]["text"]
    assert len(pv["removed"]) == 1 and len(pv["new"]) == 1
    note.write_text(text + "\n", encoding="utf-8")
    with pytest.raises(importer.ImportError_):     # the note changed after the preview
        importer.apply(pv["id"])
    do_import()
    assert game.goal(MASTER)["hours"] == 33               # no AI: what was known is better than a guess
    assert game.goal("ottenere-certificazione-cloud")["hours"] == 44
    assert game.goal(MASTER)["history"][-1]["to"] == "2031-03-15"


def test_deleted_goal_stays_deleted_until_its_line_changes(isolated):
    do_import()
    pend = importer.preview()
    n, lmax = len(game.goals(None)), game.status()["lmax"]
    done, todo = actions.add_task("a", goal_id=MASTER, hours=5), actions.add_task("b", goal_id=MASTER, hours=2)
    actions.set_task_done(done, True)
    tot = game.status()["tot"]
    other = "ottenere-certificazione-cloud"
    actions.set_dep(other, MASTER, True)
    actions.delete(MASTER)
    assert len(game.goals(None)) == n - 1 and game.status()["lmax"] < lmax and game.status()["tot"] < tot
    assert not db.q("SELECT id FROM tasks WHERE goal_id=? AND done_at IS NULL", (MASTER,))
    assert db.get("tasks", todo)["goal_id"] is None
    assert game.goal_view(other)["depends"] == []
    game.today_view(), game.week_view(config.today()), game.roadmap_view()
    with pytest.raises(KeyError):
        actions.delete(MASTER)
    with pytest.raises(importer.ImportError_):
        importer.apply(pend["id"])
    actions.undo_goal(MASTER)
    assert game.status()["tot"] == tot and db.get("tasks", todo)["hours"] == 2 and len(game.goals(None)) == n
    assert [x["id"] for x in game.goal_view(other)["depends"]] == [MASTER]
    actions.delete(MASTER)
    pv = do_import()
    assert not pv["new"] and not pv["removed"] and len(game.goals(None)) == n - 1
    assert any(s["text"] == "deleted in the app" for s in pv["skipped"])
    note = isolated["note"]
    note.write_text(note.read_text(encoding="utf-8").replace("entro il 28/02/2031", "entro il 15/03/2031"), encoding="utf-8")
    assert len(do_import()["new"]) == 1 and len(game.goals(None)) == n
    fid = game.goals("fix")[0]["id"]
    actions.delete(fid)
    assert fid not in [g["id"] for g in game.goals("fix")]
    actions.undo_goal(fid)
    assert fid in [g["id"] for g in game.goals("fix")]


def test_goal_added_in_the_app(isolated):
    with pytest.raises(ValueError):
        importer.add_goal("x", "Career", "P1", "planned", "2031-06-30")     # no season yet
    do_import()
    n, lmax = len(game.goals(None)), game.status()["lmax"]
    for args, why in ((("", "Career", "P2", "planned", "2031-06-30"), "empty"), (("Leggere 12 libri", "Career", "P2", "planned"), "Deadline"),
                      (("Pesare meno", "Career", "P2", "tracked", "2031-06-30"), "Measure"), (("a", "", "P2", "planned", "2031-06-30"), "category"),
                      (("Leggere 12 libri entro il 01/05/2031", "Career", "P2", "planned", "2031-06-30"), "date in the text"),
                      (("Leggere 12 libri", "Career", "P2", "planned", "2020-06-30"), "passed")):
        with pytest.raises(ValueError, match=why):
            importer.add_goal(*args)
    assert len(game.goals(None)) == n
    r = importer.add_goal("Leggere 12 libri", "Career", "P2", "planned", "2031-06-30")
    g = game.goal(r["id"])
    assert g["state"] == "active" and g["gtype"] == "planned" and g["deadline"] == "2031-06-30" and g["hours"] > 0
    assert r["warning"] and game.status()["lmax"] >= lmax and game.goal_view(r["id"])["burn"]
    with pytest.raises(ValueError, match="already"):
        importer.add_goal("Leggere 12 libri", "Career", "P1", "planned", "2031-06-30")
    for kind, text in (("tracked", "Arrivare a 70 kg"), ("challenge", "30 giorni di yoga"), ("checklist", "Viaggio")):
        x = importer.add_goal(text, "Career", "P3", kind, "2031-08-30")["id"]
        assert game.goal(x)["gtype"] == kind and game.goal_view(x)
    pv = do_import()
    assert not pv["removed"] and not pv["new"] and len(game.goals(None)) == n + 4
    # a line like it is another goal; the same line takes it over
    note, text = isolated["note"], isolated["note"].read_text(encoding="utf-8")
    note.write_text(text.replace("### Corsa\n", "### Corsa\n\n- **[P2]** Leggere 13 libri entro il 30/06/2031\n"), encoding="utf-8")
    assert len(importer.preview()["new"]) == 1
    note.write_text(text.replace("### Corsa\n", "### Corsa\n\n- **[P2]** Leggere 12 libri entro il 30/06/2031\n"), encoding="utf-8")
    assert not do_import()["new"] and game.goal(r["id"])["added_at"] is None
    note.write_text(text, encoding="utf-8")
    assert len(do_import()["removed"]) == 1 and len(game.goals(None)) == n + 3


def test_new_season_carries_over_open_goals(isolated):
    do_import()
    tid = actions.add_task("x", goal_id=MASTER, hours=5)
    actions.set_task_done(tid, True)
    actions.edit(MASTER, {"deadline": "2032-02-28"})
    note = isolated["note"]
    note.write_text("## 2032 goals\n\n### Career\n\n- **[P1]** Scrivere un libro entro il 30/06/2032\n", encoding="utf-8")
    pv = do_import()
    assert pv["new_season"] and not pv["removed"]
    assert {g["name"] for g in game.goals()} == {"Scrivere un libro", game.goal(MASTER)["name"]}
    assert game.goal("ottenere-certificazione-cloud")["season"] == 2031


def test_fix_page(isolated, monkeypatch):
    do_import()
    gid = "imparare-elettronica-traguardo-definire"
    r = fix.check([{"id": gid, "text": "Imparare elettronica", "type": "planned"}])
    assert r["errors"] == {gid: "Deadline missing"}
    assert "Measure" in fix.check([{"id": gid, "text": "Imparare elettronica entro il 30/09/2031", "type": "planned"}])["errors"][gid]
    assert "passed" in fix.check([{"id": gid, "text": "Finire 2 corsi entro il 30/09/2029", "type": "planned"}])["errors"][gid]
    r = fix.check([{"id": gid, "text": "Finire 2 corsi entro il 30/09/2031", "type": "planned"}])
    assert r["added"] == [gid]
    g = game.goal(gid)
    assert g["state"] == "active" and g["deadline"] == "2031-09-30" and g["fixed_text"].startswith("Finire")
    assert importer.preview()["changed"] == []            # the note did not change: the correction stays
    fix.back(gid)
    assert game.goal(gid)["state"] == "fix"
    # a goal with blank values asks for the two numbers
    neck = next(g for g in game.goals("fix") if "Collo" in g["text"])
    assert neck["fix"]["unit"] == "cm"
    t = "Spalle entro il 30/06/2031"
    assert "values" in fix.check([{"id": neck["id"], "text": t, "type": "tracked"}])["errors"][neck["id"]]
    assert "same" in fix.check([{"id": neck["id"], "text": t, "type": "tracked", "start": 38, "target": 38}])["errors"][neck["id"]]
    assert fix.check([{"id": neck["id"], "text": t, "type": "tracked", "start": 38, "target": 41}])["added"]
    assert game.goal(neck["id"])["metric"] == {"start": 38, "target": 41, "unit": "cm", "fmt": "n"}


def test_suggestions_cycle_then_ask_the_ai(monkeypatch):
    add("a", "planned", state="fix", fix={"miss": ["time"], "sugs": ["one", "two"], "n": 0, "text": "one", "unit": None})
    assert fix.suggest("a") == "two"
    monkeypatch.setattr(llm, "ask", lambda *a, **k: {"text": "three"})
    assert fix.suggest("a") == "three" and game.goal("a")["fix"]["text"] == "three"


def test_the_note_wins_when_the_ai_evaluates_a_changed_line(isolated, monkeypatch):
    do_import()
    actions.edit(MASTER, {"hours": 33})
    note = isolated["note"]
    note.write_text(note.read_text(encoding="utf-8").replace("Finire il master", "Finire bene il master"), encoding="utf-8")
    g = {"key": "finire-bene-master", "category": "Career", "priority": "P1", "text": "Finire bene il master"}
    monkeypatch.setattr(llm, "ask", lambda *a, **k: {"goals": [dict(ai.heuristic(g), hours=50, deadline="2031-02-28")]})
    do_import()
    assert game.goal(MASTER)["hours"] == 50


def test_the_first_suggestion_costs_no_tokens(monkeypatch):
    e = dict(ai.heuristic({"key": "a", "category": "Career", "text": "Studiare"}), hours=70, week_max=7)
    add("a", "planned", state="fix", fix={"miss": ["time"], "sugs": ["Finire 1 corso entro il 30/06/2031"], "n": 0, "text": "",
                                          "unit": None, "est": e})
    monkeypatch.setattr(llm, "ask", lambda *a, **k: pytest.fail("no AI needed"))
    assert fix.check([{"id": "a", "text": "Finire 1 corso entro il 30/06/2031", "type": "planned"}])["added"] == ["a"]
    assert game.goal("a")["hours"] == 70


def test_ai_answer_is_checked():
    g = {"key": "k", "category": "Career", "priority": "P1", "text": "Master entro il 28/02/2031, al massimo 31/03/2031",
         "steps": [], "dates": ["2031-02-28", "2031-03-31"], "tbd": False}
    e = dict(ai.heuristic(g), deadline="2031-02-28", hours=9999, depends_on=["k", "x", "y"], measurable=True)
    c = ai.columns(e, g, 2031, {"k", "x"})
    assert c["deadline"] == "2031-02-28" and c["hours"] == 1000 and c["deps"] == ["x"] and c["state"] == "active"
    assert ai.columns(dict(e, deadline="2031-05-01"), g, 2031, set())["deadline"] == "2031-03-31"    # not in the text
    g = dict(g, text="Praticare", dates=[])
    c = ai.columns(dict(e, deadline=None, measurable=False, suggestions=["A", "B"]), g, 2031, set())
    assert c["state"] == "fix" and c["fix"]["miss"] == ["measurable", "time"] and c["fix"]["text"] == "A"


# ---------------------------------------------------------------- planned

def test_tasks_of_the_day_and_hours_worked():
    add("a", "planned")
    add("b", "planned", priority="P2", position=1)
    ts = rows("plan")
    assert ts and sum(t["hours"] for t in ts) <= 4 and {t["text"] for t in ts} <= {"a", "b"}
    t = next(t for t in ts if t["goal_id"] == "a")
    assert t["left"] == 20 and t["xp"] == round(t["hours"] * 600)
    actions.set_task_done(t["id"], True, 5)
    assert GO.used_hours("a") == 5 and game.status()["tot"] == 3000
    actions.set_task_done(t["id"], False)
    assert GO.used_hours("a") == 0 and game.status()["tot"] == 0


def test_undone_tasks_come_back_as_hours_and_plan_is_regular(isolated):
    add("a", "planned")
    n = len(db.q("SELECT * FROM tasks")) or len(rows("plan"))
    assert n
    at(isolated, 2030, 12, 16)
    ts = rows("plan")
    assert all(t["day"] == "2030-12-16" for t in ts) and sum(t["hours"] for t in ts) > 0
    assert db.q1("SELECT COUNT(*) n FROM tasks WHERE day<'2030-12-16'")["n"] == 0
    assert db.q1("SELECT SUM(hours) h FROM tasks")["h"] == 8                       # the weekly maximum


def test_hours_used_up_add_complete_reopen():
    add("a", "planned")
    tid = actions.add_task("all of it", goal_id="a", hours=20)
    actions.set_task_done(tid, True)
    n = game.notices()
    assert [d["kind"] for d in n["decisions"]] == ["hours"] and n["ask"]["goal_id"] == "a" and n["count"] == 1
    game.asked(n["ask"]["key"])
    assert game.notices()["ask"] is None
    assert not rows("plan") and game.today_view()["halted"]
    p = actions.preview("a", {"add_hours": 10})
    assert p["rate"] == 240 and p["bonus"] == 600
    actions.edit("a", {"add_hours": 10})
    assert game.status()["tot"] == 12000 and game.goal("a")["hours"] == 30 and not game.notices()["decisions"]
    actions.undo_goal("a")
    assert game.goal("a")["hours"] == 20
    actions.set_completed("a")
    assert game.status()["tot"] == 15000
    with pytest.raises(ValueError):
        actions.reopen("a", None, None)
    actions.reopen("a", 5, "2031-07-31")
    g = game.goal("a")
    assert game.status()["tot"] == 12000 and g["hours"] == 25 and not g["completed_at"] and g["deadline"] == "2031-07-31"
    assert [h["t"] for h in g["history"]] == ["completed", "reopened", "deadline", "hours"]


def test_deadline_reached(isolated):
    add("a", "planned", deadline="2030-12-20")
    add("b", "planned", deps=["a"])
    at(isolated, 2030, 12, 21)
    assert [d["kind"] for d in game.notices()["decisions"]] == ["deadline"]
    assert game.goals_view()["active"][0]["flag"] == "Overdue" and "a" not in {t["goal_id"] for t in rows()}
    actions.edit("a", {"deadline": "2031-01-31"})
    assert not game.notices()["decisions"]
    actions.fail("a")
    v = game.goals_view()["closed"][0]
    assert v["failed"] and v["was"] == "2030-12-20"


def test_at_risk_is_an_alert_until_read():
    add("a", "planned", hours=200, deadline="2031-01-15")
    n = game.notices()
    assert [a["kind"] for a in n["alerts"]] == ["risk"] and n["count"] == 1 and n["ask"] is None
    game.alerts_read()
    assert game.notices()["count"] == 0 and game.notices()["alerts"]


def test_todo_elabora(monkeypatch):
    add("a", "planned")
    with TestClient(app) as c:
        tid = c.post("/api/tasks", headers=H, json={"text": "comprare il pane"}).json()["id"]
        t = next(t for t in rows("todo"))
        assert t["xp"] == 0 and t["hours"] is None
        monkeypatch.setattr(llm, "ask", lambda *a, **k: {"goal_id": "a", "hours": 1.4})
        assert c.post(f"/api/tasks/{tid}/suggest", headers=H).json() == {"goal_id": "a", "hours": 1}
        assert c.post(f"/api/tasks/{tid}/link", headers=H, json={"goal_id": "a", "hours": 1.5}).status_code == 200
        assert GO.used_hours("a") == 0 and next(t for t in rows("todo"))["xp"] == 900
        r = c.post(f"/api/tasks/{tid}/done", headers=H, json={"done": True, "hours": 2}).json()
        assert r["result"] == {"goal": "a", "before": 20, "left": 18}


# ---------------------------------------------------------------- tracked, challenge, checklist

def test_tracked_check_ins(isolated):
    add("w", "tracked", metric={"start": 0, "target": 100, "unit": "", "fmt": "n"}, cadence="month", gold=1)
    assert not rows("value")
    at(isolated, 2031, 1, 1)
    assert not rows("value")[0]["late"]
    at(isolated, 2031, 1, 5)
    assert rows("value")[0]["late"] and [a["kind"] for a in game.notices()["alerts"]] == ["late"]
    actions.add_measure("w", 50)
    assert game.status()["tot"] == 7500 and rows("value")[0]["done"] and game.gold()["value"] == 50
    at(isolated, 2031, 1, 20)
    actions.add_measure("w", 40)
    assert game.status()["tot"] == 6000 and not rows("value")[0].get("late")
    at(isolated, 2031, 4, 2)          # February and March missed, April due
    v = game.goal_view("w")["track"]
    assert [r["state"] for r in v["rows"]][:5] == ["done", "missed", "missed", "due", "todo"] and v["no_recent"]


def test_first_value_of_a_tracked_goal():
    add("w", "tracked", metric={"start": None, "target": 5, "unit": "km", "fmt": "n"}, cadence="month")
    assert rows("value")[0]["due"] == "2030-12-14"
    actions.add_measure("w", 2)
    assert game.status()["tot"] == 0 and game.goal_view("w")["track"]["metric"]["start"] == 2


def test_challenge_streak_missed_and_restart(isolated):
    add("c", "challenge", chal={"unit": "day", "count": 10, "hours": 0, "lost": []}, priority="P3", complexity=1)
    assert rows("challenge")[0]["period"] == "2030-12-14"
    actions.set_tick("c", "2030-12-14", True)
    assert game.status()["tot"] == 100 and rows("challenge")[0]["done"]
    at(isolated, 2030, 12, 17)
    d = game.notices()["decisions"][0]
    assert d["kind"] == "missed" and d["missed"] == ["2030-12-15", "2030-12-16"] and game.notices()["ask"] is None
    assert not rows("challenge")[0]["done"]                    # still tickable today
    actions.set_tick("c", "2030-12-15", True)
    actions.set_tick("c", "2030-12-16", True)
    assert game.goal_view("c")["chal"]["streak"] == 3 and not game.notices()["decisions"]
    actions.set_tick("c", "2030-12-15", False)
    actions.restart("c")
    v = game.goal_view("c")["chal"]
    assert v["streak"] == 1 and [r["n"] for r in v["runs"]] == [1, 1] and v["best"] == 1       # from the 16th on
    actions.undo_goal("c")
    assert game.goal_view("c")["chal"]["missed"] == ["2030-12-15"]
    with pytest.raises(ValueError):
        actions.set_tick("c", "2030-12-18", True)


def test_restart_loses_the_streak(isolated):
    add("c", "challenge", chal={"unit": "day", "count": 10, "hours": 0, "lost": []}, priority="P3", complexity=1)
    actions.set_tick("c", "2030-12-14", True)
    at(isolated, 2030, 12, 16)
    actions.restart("c")
    assert game.status()["tot"] == 0 and game.goal_view("c")["chal"]["streak"] == 0


def test_monthly_challenge_is_ticked_once_the_month_is_over(isolated):
    add("m", "challenge", chal={"unit": "month", "count": 2, "hours": 0, "lost": []}, deadline="2031-12-31")
    assert not rows("challenge")
    at(isolated, 2031, 1, 2)
    assert rows("challenge")[0]["period"] == "2030-12-01"
    actions.set_tick("m", "2030-12-01", True)
    at(isolated, 2031, 2, 1)
    actions.set_tick("m", "2031-01-01", True)
    assert [d["kind"] for d in game.notices()["decisions"]] == ["reached"]


def test_checklist_completes_itself():
    add("t", "checklist", checks=[{"text": "x", "date": "2030-12-18", "done_at": None}, {"text": "y", "date": None, "done_at": None}])
    assert [t["text"] for t in rows("step")] == ["x"]
    assert not actions.set_check("t", 0, True)
    assert game.status()["tot"] == 7500
    assert actions.set_check("t", 1, True) and game.goal("t")["completed_at"]
    actions.undo_goal("t")
    assert not game.goal("t")["completed_at"]


# ---------------------------------------------------------------- the plan

def test_dependencies_and_loops():
    add("a", "planned")
    add("b", "planned")
    add("c", "planned", state="fix", fix={"miss": ["time"]})
    actions.set_dep("b", "a", True)
    n = {x["id"]: x for x in game.roadmap_view()["nodes"]}
    assert set(n) == {"a", "b"} and n["b"]["start"] > n["a"]["end"] and n["a"]["slack"] == 0 and n["a"]["crit"]
    with pytest.raises(ValueError, match="wait for each other"):
        actions.set_dep("a", "b", True)
    actions.set_dep("b", "a", False)
    assert game.goal("b")["deps"] == []


def test_milestones_are_computed():
    add("a", "planned")
    add("w", "tracked", metric={"start": 0, "target": 100, "unit": "", "fmt": "n"}, cadence="month")
    add("c", "challenge", chal={"unit": "day", "count": 10, "hours": 0, "lost": []})
    ms = {m["goal_id"]: m for m in game.week_view(date(2030, 12, 16))["milestones"]}
    assert ms["a"]["text"].endswith("of 20 h") and ms["c"]["text"] == "Day 9 of 10"
    assert any(m["goal_id"] == "w" for m in game.week_view(date(2030, 12, 30))["milestones"])
    assert game.week_view(date(2030, 12, 16))["days"][0]["tasks"][0]["id"] is None     # the weeks to come are not stored


def week(isolated=None):
    """{goal: hours still to do this week}, and the same by day."""
    by, days = {}, {}
    for t in db.q("SELECT * FROM tasks WHERE source='plan' AND done_at IS NULL"):
        by[t["goal_id"]] = by.get(t["goal_id"], 0) + t["hours"]
        days.setdefault(t["day"], {})[t["goal_id"]] = t["hours"]
    return by, days


def three(isolated):
    for i, gid in enumerate("abc"):
        add(gid, "planned", hours=60, week_max=[10, 9, 8][i], priority=f"P{i + 1}", position=i)
    at(isolated, 2030, 12, 16)      # a Monday
    game.ensure_day()
    return week()[0]


def test_what_is_not_done_moves_on_until_sunday(isolated):
    start = three(isolated)
    assert set(start) == {"a", "b", "c"} and sum(start.values()) == 24 and all(h == int(h) for h in start.values())
    monday = week()[1]["2030-12-16"]
    tuesday = week()[1]["2030-12-17"]
    at(isolated, 2030, 12, 17)
    ts = {t["goal_id"]: t["hours"] for t in rows("plan")}
    assert ts == {g: monday.get(g, 0) + tuesday.get(g, 0) for g in {*monday, *tuesday}}      # one row for each goal
    for d in range(18, 23):
        at(isolated, 2030, 12, d)
        v = game.week_view(config.today())
        assert week()[0] == start and {m["text"] for m in v["milestones"]} == {f"0 / {h:g} h" for h in start.values()}
        assert not [t for x in v["days"] if x["date"] < f"2030-12-{d}" for t in x["tasks"] if not t["done"]]
    assert {t["goal_id"]: t["hours"] for t in rows("plan")} == start                        # Sunday: all of it
    for t in rows("plan"):
        actions.set_task_done(t["id"], True)
    assert not week()[0] and all(m["done"] for m in game.week_view(config.today())["milestones"])
    at(isolated, 2030, 12, 23)
    assert sum(week()[0].values()) == 0 and rows("plan") and sum(week()[0].values()) == 24


def test_a_task_done_in_part_or_before_its_day(isolated):
    start = three(isolated)
    t = next(t for t in rows("plan") if t["goal_id"] == "a")
    actions.set_task_done(t["id"], True, 1)
    assert week()[0]["a"] == start["a"] - 1 and "a" not in week()[1].get("2030-12-16", {})
    actions.set_task_done(t["id"], False)
    assert week()[0] == start
    later = [x for x in db.q("SELECT * FROM tasks WHERE source='plan' AND goal_id='a' ORDER BY day")][-1]
    actions.set_task_done(later["id"], True)
    assert week()[0]["a"] == start["a"] - later["hours"]
    actions.set_task_done(actions.add_task("extra", goal_id="b", hours=3), True)        # a todo counts for the week
    assert week()[0]["b"] == start["b"] - 3
    actions.set_completed("c")                      # the others do not get more work
    assert week()[0] == {"a": start["a"] - later["hours"], "b": start["b"] - 3}


def test_a_change_of_a_goal_does_not_touch_the_others(isolated):
    start = three(isolated)
    at(isolated, 2030, 12, 19)
    game.ensure_day()
    actions.edit("a", {"name": "A"})
    assert week()[0] == start and any(t["text"] == "A" for t in rows("plan"))
    actions.edit("a", {"week_max": 4})
    assert week()[0] == {**start, "a": 4}
    actions.delete("a")
    assert week()[0] == {k: v for k, v in start.items() if k != "a"}
    actions.undo_goal("a")
    assert week()[0] == {**start, "a": 4}


def test_start_a_goal_before_the_plan(isolated):
    for i in range(3):
        add("abc"[i], "planned", hours=60, week_max=12, position=i)
    add("late", "planned", priority="P3", hours=40, week_max=8, deadline="2031-12-31", deps=["a"], position=9,
        checks=[{"text": "first", "date": None, "done_at": None}, {"text": "second", "date": None, "done_at": None}])
    at(isolated, 2030, 12, 18)
    game.ensure_day()
    start = week()[0]
    v = game.goal_view("late")
    assert "late" not in start and v["starts"] > "2030-12-22" and v["can_start"]
    # a todo of a goal that has not started gives progress anyway
    actions.set_task_done(actions.add_task("x", goal_id="late", hours=2), True)
    assert GO.used_hours("late") == 2 and game.status()["tot"] > 0
    actions.start("late")
    v = game.goal_view("late")
    assert week()[0]["late"] >= 1 and not v["starts"] and not v["can_start"] and {**week()[0], "late": 0} == {**start, "late": 0}
    assert next(t for t in game.week_view(config.today())["days"][3]["tasks"] if t["goal_id"] == "late")["step"] == "first"
    assert any(t["goal_id"] == "late" for d in game.week_view(date(2030, 12, 23))["days"] for t in d["tasks"])
    actions.undo_goal("late")
    assert week()[0] == start
    with pytest.raises(ValueError):
        actions.start(add("w", "tracked", metric={"start": 0, "target": 1, "unit": "", "fmt": "n"}))


def test_week_shows_challenges_steps_and_todos(isolated):
    add("skin", "challenge", chal={"unit": "day", "count": 30, "hours": 0, "lost": []})
    add("trip", "checklist", checks=[{"text": "book", "date": "2030-12-20", "done_at": None}, {"text": "go", "date": "2031-05-01", "done_at": None}])
    at(isolated, 2030, 12, 16)
    actions.add_task("pane")
    actions.set_tick("skin", "2030-12-16", True)
    at(isolated, 2030, 12, 18)
    days = {d["date"][-2:]: {t["text"]: t for t in d["tasks"]} for d in game.week_view(config.today())["days"]}
    assert days["16"]["skin"]["done"] and not days["17"]["skin"]["done"] and not days["17"]["skin"]["off"]     # can be ticked late
    assert "pane" not in days["16"] and "pane" in days["18"] and "skin" in days["18"] and days["19"]["skin"]["off"]
    assert "book" in days["20"] and "book" not in days["18"]
    actions.set_check("trip", 0, True)
    assert [t["text"] for d in game.week_view(config.today())["days"] for t in d["tasks"]].count("book") == 1


def test_whole_hours_and_steps_of_old_goals():
    add("a", "planned", hours=23.5, steps=[{"text": "x", "date": None}, {"text": "y", "date": "2031-01-01"}, {"text": "gone", "date": "2031-01-02"}],
        checks=[{"text": "y", "date": "2031-01-01", "done_at": "2030-12-01"}])
    migrate.run()
    g = game.goal("a")
    assert g["hours"] == 24 and [(c["text"], bool(c["done_at"])) for c in g["checks"]] == [("x", False), ("y", True)]


def test_link_a_todo_to_a_goal_without_hours():
    add("run", "challenge", chal={"unit": "week", "count": 8, "hours": 2, "lost": []})
    tid = actions.add_task("corsa 10 km", goal_id="run")
    t = rows("todo")[0]
    assert t["goal"] == "run" and t["hours"] is None and t["xp"] == 0
    actions.set_task_done(tid, True)
    assert rows("todo")[0]["done"]


# ---------------------------------------------------------------- proposals, API

def test_proposals():
    add("a", "planned")
    p = proposals.create("add_todo", {"text": "prenotare esame", "goal_id": "a", "hours": 2}, "mcp")
    assert p["status"] == "pending" and p["source_label"] == "via MCP"
    proposals.decide(p["id"], True)
    assert db.q1("SELECT * FROM tasks WHERE source='ai'")["hours"] == 2
    assert proposals.undo(p["id"])["status"] == "undone" and not db.q("SELECT * FROM tasks WHERE source='ai'")
    p = proposals.create("set_goal", {"goal_id": "a", "hours": 30, "deadline": "2031-08-01"}, "chat")
    assert [r["what"] for r in p["rows"]] == ["Deadline", "Hours"]
    proposals.decide(p["id"], True)
    assert game.goal("a")["hours"] == 30
    proposals.undo(p["id"])
    assert game.goal("a")["hours"] == 20 and game.goal("a")["history"] == []
    planned = db.q1("SELECT id FROM tasks WHERE source='plan'")["id"]
    assert "error" in tools.call("update_task", {"task_id": planned, "day": "2030-12-20"}, "chat")
    with pytest.raises(proposals.ProposalError):
        proposals.create("week_plan", {"week": "2030-12-16"}, "chat")
    for t in tools.TOOLS:
        if not t["write"]:
            assert "error" not in (r := tools.call(t["name"], {}, "chat")) or isinstance(r, list), t["name"]


def test_old_goals_get_a_type():
    add("old", None, kind="t", deadline=None, plan={"steps": [{"text": "s", "hours": 12}], "depends_on": ["run"]})
    add("run", None, kind="t", plan={"steps": [], "habit_hours": 3, "habit_weeks": 13})
    add("eur", None, kind="m", metric={"start": 1, "target": 2, "unit": "€", "fmt": "eur"})
    db.insert("tasks", {"text": "ai", "day": "2030-12-14", "goal_id": "old", "source": "plan", "created_at": "x"})
    db.insert("tasks", {"text": "done", "day": "2030-12-14", "goal_id": "old", "source": "plan", "minutes": 90, "done_at": "2030-12-14T09:00"})
    migrate.run()
    g = {x["id"]: x for x in game.goals()}
    assert (g["old"]["gtype"], g["old"]["hours"], g["old"]["deadline"], g["old"]["deps"]) == ("planned", 12, "2031-12-31", ["run"])
    assert g["run"]["chal"]["count"] == 13 and g["eur"]["gtype"] == "tracked"
    assert GO.used_hours("old") == 1.5 and not db.q("SELECT * FROM tasks WHERE text='ai'")


def test_backup_and_restore():
    add("a", "planned")
    b = backup.create("manual")
    actions.set_completed("a")
    backup.restore(b["name"])
    assert not game.goal("a")["completed_at"]
    assert any(x["reason"] == "restore" for x in backup.listing())


def test_api():
    with TestClient(app) as c:
        assert c.get("/api/health").json() == {"ok": True, "auth": True}
        assert c.get("/api/status").status_code == 401
        pv = c.post("/api/import/preview", headers=H).json()
        assert c.post(f"/api/import/{pv['id']}/apply", headers=H, json={"confirm": False}).status_code == 400
        assert c.post(f"/api/import/{pv['id']}/apply", headers=H, json={"confirm": True}).json()["choose_difficulty"]
        by = {m["id"]: m["p1_by"] for m in c.get("/api/difficulty", headers=H).json()["modes"]}
        assert by["brutal"] <= by["hunter"] <= by["wanderer"]
        assert c.post("/api/difficulty", json={"mode": "easy"}, headers=H).status_code == 400
        assert c.post("/api/difficulty", json={"mode": "hunter"}, headers=H).status_code == 200
        for path in ("status", "today", "week", "roadmap", "goals", "note", "proposals", "chat", "notices", "difficulty"):
            assert c.get("/api/" + path, headers=H).status_code == 200, path
        for g in game.goals(None):
            assert c.get("/api/goals/" + g["id"], headers=H).status_code == 200, g["id"]
        assert c.get("/api/goals/nope", headers=H).status_code == 404
        new = {"text": "Leggere 12 libri", "category": "Career", "priority": "P2", "type": "planned"}
        assert c.post("/api/goals", headers=H, json=new).status_code == 400
        gid = c.post("/api/goals", headers=H, json={**new, "deadline": "2031-06-30"}).json()["result"]["id"]
        assert c.delete("/api/goals/" + gid, headers=H).status_code == 200
        u = f"/api/goals/{MASTER}"
        assert c.post(u + "/preview", headers=H, json={"hours": 40}).json()["hours"] == 40
        assert c.patch(u, headers=H, json={"week_max": 12}).json()["status"]["level"] == 1 and game.goal(MASTER)["week_max"] == 12
        assert c.post(u + "/check", headers=H, json={"index": 0}).status_code == 200
        assert c.post(u + "/complete", headers=H).json()["status"]["tot"] == 10000
        assert c.post(u + "/hours", headers=H).status_code == 503            # no AI in the tests
        assert c.post(u + "/reopen", headers=H, json={"hours": 3}).status_code == 200
        assert c.delete(u, headers=H).status_code == 200 and c.get(u, headers=H).status_code == 404
        assert c.delete(u, headers=H).status_code == 404
        assert c.post(u + "/undo", headers=H).status_code == 200 and c.get(u, headers=H).status_code == 200
        assert c.post("/api/notices/read", headers=H).status_code == 200
        assert c.get("/").status_code == 200
        assert all(c.get(f).headers["cache-control"] == "no-cache" for f in ("/app.js", "/goals.js", "/sw.js"))


def test_mcp_lists_and_calls_tools():
    add("a", "planned")
    with TestClient(app) as c:
        hdr = dict(H, Accept="application/json, text/event-stream")
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
        assert c.post("/mcp", json=init, headers={"Accept": hdr["Accept"]}).status_code == 401
        assert c.post("/mcp", json=init, headers=hdr).status_code == 200
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=hdr)
        assert {"get_status", "add_todo", "set_goal", "get_notices"} <= {t["name"] for t in r.json()["result"]["tools"]}
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "add_todo", "arguments": {"text": "da MCP", "goal_id": "a", "hours": 1}}}, headers=hdr)
        assert "pending" in r.json()["result"]["content"][0]["text"]
        assert proposals.listing("pending")[0]["source"] == "mcp"


def test_old_todos_are_migrated_once():
    (config.DATA_DIR / "todo.txt").write_text("- [x] fatto\n- [ ] lavare\n- [ ] lavare\nAcquisti:\n- roba\n", encoding="utf-8")
    migrate.run()
    migrate.run()
    assert [t["text"] for t in db.q("SELECT * FROM tasks")] == ["lavare"]


def test_late_task_done_today_stays_in_today():
    """A late todo completed by mistake can be undone from Today."""
    add("a", "planned")
    tid = actions.add_task("late one", "2030-12-12")
    actions.set_task_done(tid, True)
    assert [t["done"] for t in rows("todo")] == [True]
    actions.set_task_done(tid, False)
    assert [t["done"] for t in rows("todo")] == [False]


def test_morning_push(monkeypatch, isolated):
    add("a", "planned", deadline="2030-12-13")
    sent = []
    monkeypatch.setattr(scheduler.push, "notify", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(llm, "ask", lambda *a, **k: pytest.fail("no AI on a schedule"))
    scheduler.tick()
    scheduler.tick()
    assert len(sent) == 1 and "a: deadline reached" in sent[0][1]


def test_dates_of_a_text():
    assert notes.dates("entro il 28/02/2031, max 31/03/2031") == ["2031-02-28", "2031-03-31"]


def test_bars_of_the_roadmap(isolated):
    add("a", "planned", hours=60, week_max=12)
    add("b", "planned", hours=30, week_max=5, position=1, deps=["a"])
    add("t", "tracked", metric={"start": 0, "target": 5, "unit": "", "fmt": "n"})
    add("c", "challenge", chal={"unit": "day", "count": 10, "hours": 0, "lost": []})
    at(isolated, 2030, 12, 18)
    bar = lambda gid: next(r for r in game.roadmap_view()["rows"] if r["id"] == gid)  # noqa: E731
    dates = lambda gid: (bar(gid)["start"], bar(gid)["end"])  # noqa: E731
    was = dates("b")
    assert bar("b")["move"] and bar("b")["stretch"] and bar("c")["move"] and not bar("c")["stretch"]
    # both ends stay where they are put, also before the goal it depends on, and the next days too
    actions.edit("b", {"not_before": "2030-12-19", "end_by": "2031-01-10"})
    assert dates("b") == ("2030-12-19", "2031-01-10")
    mine = [t for t in game.tasks_between(date(2030, 12, 16), date(2030, 12, 22)) if t["goal_id"] == "b"]
    assert mine and min(t["day"] for t in mine) == "2030-12-19"
    at(isolated, 2030, 12, 24)
    game.ensure_day()
    assert dates("b")[1] == "2031-01-10"
    at(isolated, 2030, 12, 18)
    # begun: only the end can change
    actions.set_task_done(actions.add_task("x", goal_id="b", hours=2), True)
    assert not bar("b")["move"] and bar("b")["stretch"]
    actions.edit("b", {"end_by": "2031-03-10"})
    assert dates("b")[1] == "2031-03-10"
    actions.undo_goal("b")
    assert dates("b")[1] == "2031-01-10"
    # an empty end, or another weekly maximum, gives the choice back to the plan
    actions.edit("b", {"week_max": 6})
    assert game.need("b")["end_by"] is None and was
    with pytest.raises(ValueError):
        actions.edit("a", {"not_before": "2031-02-01", "end_by": "2031-01-20"})
    actions.edit("t", {"not_before": "2031-01-05", "deadline": "2031-04-01"})
    assert dates("t") == ("2031-01-05", "2031-04-01")
    actions.edit("c", {"not_before": "2031-02-03"})
    assert dates("c") == ("2031-02-03", "2031-02-12")


def test_a_placed_end_that_passes_goes_on(isolated):
    add("a", "planned", hours=60, week_max=12)
    at(isolated, 2030, 12, 18)
    actions.edit("a", {"not_before": "2030-12-18", "end_by": "2030-12-20"})
    assert sum(t["hours"] for t in game.tasks_between(date(2030, 12, 18), date(2030, 12, 20))) == 60
    for d in (21, 24):
        at(isolated, 2030, 12, d)
        game.ensure_day()
        assert any(t["goal_id"] == "a" for t in rows("plan")) and game.plan()["info"]["a"]["end"] >= config.today()


def test_the_milestones_of_a_past_week_stay(isolated):
    at(isolated, 2030, 12, 16)
    add("a", "planned", hours=60)
    add("b", "planned", position=1, hours=60)
    game.ensure_day()
    game.keep_week()
    was = {m["goal_id"]: m["target"] for m in game.week_view(config.today())["milestones"]}
    assert was["a"] > 2
    actions.set_task_done(actions.add_task("a", goal_id="a", hours=2), True)
    at(isolated, 2030, 12, 25)
    game.ensure_day()
    actions.delete("b")
    ms = game.week_view(date(2030, 12, 16))["milestones"]
    assert [(m["goal_id"], m["text"], m["done"]) for m in ms] == [("a", f"2 h / {was['a']} h", False)]
    assert [m["text"] for m in game.roadmap_view()["milestones"] if m["week"] == "2030-12-16"] == [ms[0]["text"]]
    assert not game.week_view(date(2030, 12, 9))["milestones"]


def test_one_of_the_steps_is_enough():
    add("biz", "checklist", chal={"any": True}, checks=[{"text": "Stars", "date": None, "done_at": None, "target": 100, "value": 0},
                                                         {"text": "Followers", "date": None, "done_at": None, "target": 1000, "value": 0}])
    x = game.P.goal_value(game.goal("biz"))
    actions.set_check("biz", 0, True, 50)
    actions.set_check("biz", 1, True, 100)
    r = game.goal_row(game.goal("biz"), game.plan())
    assert r["xp"] == int(x * 50 / 101) and r["info"] == "Stars · 50 / 100" and not r["done"]
    actions.edit("biz", {"steps": [{"text": "GitHub stars", "date": None}, {"text": "Followers", "date": "2031-01-01"}]})     # renamed: the numbers stay
    assert [(s["text"], s["value"], s["target"]) for s in GO.checks(game.goal("biz"))] == [("GitHub stars", 50, 100), ("Followers", 100, 1000)]
    actions.set_check("biz", 0, True, 100)      # more than 100, not 100
    assert not game.goal("biz")["completed_at"]
    actions.set_check("biz", 0, True, 101)
    assert game.goal("biz")["completed_at"] and game.P.goal_xp(GO.progress(game.goal("biz"))) == x


def test_levels_to_reach():
    add("otw", "checklist", shares={"INT": 0.7, "CAR": 0.3}, checks=[{"text": "Bandit", "date": None, "done_at": None, "target": 34, "value": 12, "unit": "levels", "reach": True},
                                                                   {"text": "Natas", "date": None, "done_at": None, "target": 34, "value": 0, "unit": "levels", "reach": True}])
    x = game.P.goal_value(game.goal("otw"))
    assert game.P.goal_xp(GO.progress(game.goal("otw"))) == int(x * 12 / 34 / 2) and game.goal_view("otw")["stats"] == "INT 70% · CHA 30%"
    actions.set_check("otw", 0, True, 34)       # at the last level, done
    assert [s["done_at"] is not None for s in GO.checks(game.goal("otw"))] == [True, False] and game.goal_row(game.goal("otw"), game.plan())["stats"] == "INT+CHA"


def test_a_challenge_with_steps():
    add("skin", "challenge", chal={"unit": "day", "count": 2, "hours": 0, "lost": []}, began="2030-12-10",
        checks=[{"text": "visit", "date": "2031-03-31", "done_at": None}])
    x = game.P.goal_value(game.goal("skin"))
    for d in ("2030-12-11", "2030-12-12"):
        actions.set_tick("skin", d, True)
    assert game.P.goal_xp(GO.progress(game.goal("skin"))) == x // 2
    assert not game.notices()["decisions"] and not rows("challenge")        # the days are there, the visit is not
    actions.set_check("skin", 0, True)
    assert [d["kind"] for d in game.notices()["decisions"]] == ["reached"] and game.P.goal_xp(GO.progress(game.goal("skin"))) == x


def test_calendar(isolated):
    add("teeth", "checklist", checks=[{"text": "visit", "date": "2031-01-31", "done_at": None}, {"text": "cleaning", "date": "2031-12-10", "done_at": None}])
    add("blood", "checklist", deadline="2031-03-31", checks=[{"text": "Blood test", "date": None, "done_at": None}])
    add("late", "challenge", chal={"unit": "week", "count": 2, "hours": 0, "lost": []}, not_before="2031-02-03")
    tid = actions.add_task("Dentist", "2031-01-31", time="09:30")
    ev = lambda: [(e["day"][2:], e["kind"], e["text"], e["time"]) for e in game.calendar_view()]  # noqa: E731
    assert ev() == [("31-01-31", "step", "visit", None), ("31-01-31", "todo", "Dentist", "09:30"), ("31-02-03", "start", "late", None),
                    ("31-03-31", "step", "Blood test", None), ("31-06-30", "deadline", "late", None), ("31-06-30", "deadline", "teeth", None),
                    ("31-12-10", "step", "cleaning", None)]
    actions.edit_task(tid, {"day": "2031-02-01", "time": None})
    assert ("31-02-01", "todo", "Dentist", None) in ev()
    for bad in ({"time": "9:30"}, {"day": "x"}, {"text": " "}):
        with pytest.raises(ValueError):
            actions.edit_task(tid, bad)
    assert {r["id"] for r in game.roadmap_view()["rows"]} == {"teeth", "late"}      # one appointment is not a bar
