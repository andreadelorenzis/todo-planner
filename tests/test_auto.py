"""Automatic progress: what leaves the PC, the minutes, the tasks ticked, the questions and what they teach."""
import json
import os
import sqlite3
from datetime import date

import pytest

from planner import actions, auto, config, db, evidence, game, goals as GO, llm
from .test_flow import add, at

DAY = date(2030, 12, 18)


@pytest.fixture
def pc(tmp_path, monkeypatch, isolated):
    """A day of Time Tracker, a Claude chat, and an AI that gives the answers put in `say`."""
    f = tmp_path / "time.db"
    c = sqlite3.connect(f)
    c.execute("CREATE TABLE device(id, name, kind)")
    c.execute('CREATE TABLE span(device_id, source, start, "end", state, app, title, domain, audible)')
    c.executemany("INSERT INTO device VALUES(?,?,?)", [(1, "home", "pc"), (2, "work", "pc")])
    put = lambda dev, src, a, b, state="", app="", title="", dom="": c.execute(  # noqa: E731
        "INSERT INTO span VALUES(?,?,?,?,?,?,?,?,0)", (dev, src, f"2030-12-18 {a}:00", f"2030-12-18 {b}:00", state, app, title, dom))
    put(1, "afk", "08:00", "11:00", "active")
    put(1, "window", "08:00", "09:00", app="firefox.exe", title="x")
    put(1, "web", "08:00", "08:40", title="Two Sum - NeetCode", dom="neetcode.io")
    put(1, "web", "08:40", "09:00", title="sexy things", dom="example.com")
    put(1, "window", "09:00", "10:00", app="Code.exe", title="Grafi difficili… - planner - Visual Studio Code")
    put(1, "window", "10:00", "10:20", app="Code.exe", title="render.py - splat - Visual Studio Code")
    put(1, "window", "11:00", "12:00", app="Code.exe", title="nobody there - Visual Studio Code")
    put(1, "window", "10:20", "10:40", app="chrome.exe", title="something unknown")
    put(2, "afk", "08:00", "11:00", "active")
    put(2, "window", "08:00", "11:00", app="customer.exe")
    c.commit()
    c.close()
    chat = tmp_path / "claude" / "p"
    chat.mkdir(parents=True)
    lines = [{"type": "ai-title", "aiTitle": "Grafi difficili da capire"},
             {"type": "user", "timestamp": "2030-12-18T09:05:00Z", "cwd": "C:\\x\\planner", "message": {"content": "spiegami neetcode sk-ant-0123456789012345678901234567 a@b.it"}},
             {"type": "user", "timestamp": "2030-12-17T09:05:00Z", "cwd": "C:\\x\\planner", "message": {"content": "ieri"}}]
    (chat / "a.jsonl").write_text("\n".join(json.dumps(x, separators=(",", ":")) for x in lines), encoding="utf-8")
    os.utime(chat / "a.jsonl", (1.95e9, 1.95e9))        # a chat of 2031: the older ones are not opened
    monkeypatch.setenv("TIME_DB", str(f))
    monkeypatch.setenv("CLAUDE_DIR", str(tmp_path / "claude"))
    for k in ("AW_URL", "PROJECTS_DIR", "LEETCODE_URL"):
        monkeypatch.delenv(k, raising=False)
    add("leet", "planned", checks=[{"text": "one", "date": None, "done_at": None}])
    add("thesis", "planned", position=1)
    db.kv_set("auto_profiles", {g: {"pc": True, "apps": [], "sites": [], "words": w, "result": "hours"} for g, w in (("leet", ["neetcode"]), ("thesis", ["tesi"]))})
    at(isolated, 2030, 12, 18)
    say, asked = {"work": [], "steps": [], "todos": [], "questions": []}, []
    monkeypatch.setattr(llm, "ask", lambda system, prompt, schema, timeout=None: asked.append(prompt) or say)
    return say, asked


def n_of(text):
    return next(i["n"] for i in evidence.collect(DAY, auto.words()) if text in i["text"])


def test_what_leaves_the_pc(pc):
    items = evidence.collect(DAY, ["neetcode"])
    assert [(i["text"], i["min"]) for i in items] == [("Two Sum - NeetCode", 40.0), ("Grafi difficili… - planner", 60.0), ("render.py - splat", 20.0)]
    says = items[1]["says"]
    assert len(says) == 1 and "neetcode" in says[0] and "sk-ant" not in says[0] and "a@b" not in says[0]
    assert "says" not in evidence.collect(DAY, ["tesi"])[-1] or not evidence.collect(DAY, ["tesi"])[-1]["says"]


def test_a_day_ticks_its_tasks(pc):
    say, asked = pc
    game.ensure_day()
    todo = actions.add_task("finire one")
    say.update(work=[{"goal_id": "leet", "items": [n_of("Two Sum"), n_of("Grafi"), 99], "did": ["Two Sum risolto"], "sure": "high"},
                     {"goal_id": "nope", "items": [1], "did": ["x"], "sure": "high"}],
               steps=[{"goal_id": "leet", "index": 0}, {"goal_id": "leet", "index": 7}], todos=[todo, 999])
    r = auto.analyze(DAY)
    assert len(asked) == 1 and [(a["goal_id"], a["minutes"], a["what"]) for a in r["activity"]] == [("leet", 100, ["Two Sum risolto"])]
    assert GO.used_hours("leet") == 1.67 and GO.checks(game.need("leet"))[0]["done_at"] and db.get("tasks", todo)["done_at"]
    row = next(t for t in game.today_view()["tasks"] if t.get("did"))
    assert row["done"] and row["kind"] == "plan" and row["did"]["what"] == ["Two Sum risolto"]
    auto.analyze(DAY)       # again: nothing counts twice
    assert GO.used_hours("leet") == 1.67 and len(db.q("SELECT * FROM activity")) == 1
    assert next(t for t in game.today_view()["tasks"] if t.get("id") == todo)["auto"]
    actions.set_task_done(todo, False)
    auto.analyze(DAY)       # opened again by hand: it stays open
    assert not db.get("tasks", todo)["done_at"]
    assert auto._short(["Sessione di 10 min su Lab", "Prova, 28 minuti", "a", "b"]) == ["Sessione su Lab", "Prova", "a"]
    row = next(t for t in game.today_view()["tasks"] if t.get("did"))
    assert auto.untick(row["id"]) and GO.used_hours("leet") == 0 and not db.q("SELECT * FROM activity")


def test_hours_ticked_by_hand_win(pc):
    say, _ = pc
    actions.set_task_done(actions.add_task("leet", goal_id="leet", hours=3), True)
    say["work"] = [{"goal_id": "leet", "items": [n_of("Two Sum")], "did": ["x"], "sure": "high"}]
    auto.analyze(DAY)
    assert GO.used_hours("leet") == 3 and db.q1("SELECT own FROM activity")["own"] == 0


def test_doubts_become_questions_and_rules(pc):
    say, asked = pc
    say["work"] = [{"goal_id": "leet", "items": [n_of("Two Sum")], "did": [], "sure": "high"},
                   {"goal_id": "thesis", "items": [n_of("render.py")], "did": ["x"], "sure": "low"}]
    qs = auto.analyze(DAY)["questions"]
    assert len(qs) == 1 and qs[0]["kind"] == "goal" and qs[0]["options"][0]["id"] == "thesis" and GO.used_hours("thesis") == 0
    auto.answer(qs[0]["id"], "thesis", "primi render")
    assert GO.used_hours("thesis") == 0.33 and not auto.open_questions() and auto.rules() == [{"pattern": "render.py - splat", "goal_id": "thesis"}]
    r = auto.analyze(DAY)       # the answer stays, and is not asked again
    assert {a["goal_id"]: a["what"] for a in r["activity"]} == {"leet": [], "thesis": ["primi render"]} and not r["questions"]
    assert "render.py - splat" in asked[-1].split("Traces:")[0] and "render.py" not in asked[-1].split("Traces:")[1]
    a = next(a for a in r["activity"] if a["goal_id"] == "leet")
    auto.remove(a["id"])
    assert GO.used_hours("leet") == 0
    auto.analyze(DAY)
    assert "Two Sum" not in asked[-1].split("Traces:")[1]


def test_the_same_doubt_is_asked_once(pc):
    game.ensure_day()
    items = lambda m: [{"n": 1, "min": m, "app": "x", "text": "Lab"}]  # noqa: E731
    for ds, kind in (("2030-12-16", "what"), ("2030-12-17", "goal"), ("2030-12-18", "goal")):
        db.insert("questions", {"day": ds, "kind": kind, "goal_id": "leet" if kind == "what" else None, "text": "", "options": ["leet"], "items": items(60),
                                "minutes": 60, "pattern": None, "status": "open", "created_at": "x"})
    auto._add("2030-12-16", "leet", 60, ["guess"], items(60), "ai")
    qs = auto.open_questions()
    assert len(qs) == 1 and qs[0]["minutes"] == 180 and auto.state()["questions"] == 1
    auto.answer(qs[0]["id"], "thesis")
    assert not auto.open_questions() and [(a["day"][-2:], a["goal_id"], a["minutes"]) for a in auto.between("2030-12-01", "2030-12-31")] == \
        [("16", "thesis", 60), ("17", "thesis", 60), ("18", "thesis", 60)]


def test_days_before_the_season_are_only_shown(pc, isolated):
    db.update("seasons", 2031, {"started_at": "2030-12-19"}, pk="year")
    pc[0]["work"] = [{"goal_id": "leet", "items": [n_of("Two Sum")], "did": ["x"], "sure": "high"}]
    auto.analyze(DAY)
    assert GO.used_hours("leet") == 0
    assert [t["kind"] for t in game.week_view(DAY)["days"][2]["tasks"] if t.get("did")] == ["did"]
    with pytest.raises(ValueError):
        auto.analyze(date(2030, 12, 25))


def tried(title, *results):
    """A problem of the Leetcode tracker: (day, interval reached or None when completed)."""
    return {"title": title, "state": "new" if not results else "learning" if results[-1][1] else "done", "next_due": "2030-12-20" if results and results[-1][1] else None,
            "attempts": [{"date": f"2030-12-{d}", "outcome": "aiuto", "result": f"+{n} gg" if n else "completato"} for d, n in results]}


def test_leetcode_counts_steps_not_hours(pc, monkeypatch):
    db.update("goals", "leet", {"hours": 20, "seg": None})
    db.kv_set("auto_profiles", {**db.kv_get("auto_profiles"), "leet": {"pc": True, "apps": [], "sites": [], "words": ["neetcode"], "result": "leetcode"}})
    ps = [tried("A", ("16", 1), ("18", 7)), tried("B", ("18", 3)), tried("C", ("17", 7), ("18", 7)), tried("D")]
    monkeypatch.setattr(evidence, "_tracker", lambda what: {"ladder": [1, 3, 7, 21]} if what == "settings" else ps)
    game.ensure_day()
    auto.count()
    g, c = game.need("leet"), GO.counted("leet")
    x = game.P.goal_value(g)
    assert (c["steps"], c["of"], c["done"]) == (8, 20, 0) and {d[-2:]: v["n"] for d, v in c["days"].items()} == {"16": 1, "17": 3, "18": 4}
    assert c["days"]["2030-12-18"]["what"] == ["A: 1 day → 7 days", "B: new, 3 days", "C: still 7 days"] and c["next"] == "D"
    assert game.P.goal_xp(GO.progress(g)) == int(x * 8 / 20) and GO.used_hours("leet") == 8 and game.goal_row(g, game.plan())["info"] == "8 / 20 steps"
    row = next(t for t in game.today_view()["tasks"] if t["goal_id"] == "leet" and t.get("did"))
    assert row["done"] and row["kind"] == "plan" and row["hours"] is None and row["xp"] == round(x * 4 / 20) and row["did"]["steps"] == 4
    m = next(m for m in game.week_view(DAY)["milestones"] if m["goal_id"] == "leet")
    assert m["text"].startswith("8 / ") and m["text"].endswith(" steps")
    assert not any("leet" in h for h in game.roadmap_view()["hours"].values())
    # the AI reads the same day: the time changes nothing, and the steps are not counted twice
    pc[0]["work"] = [{"goal_id": "leet", "items": [n_of("Two Sum")], "did": ["x"], "sure": "high"}]
    assert [(a["what"][0], a["minutes"]) for a in auto.analyze(DAY)["activity"]] == [("A: 1 day → 7 days", 0)]
    assert GO.used_hours("leet") == 8 and len(db.q("SELECT id FROM tasks WHERE goal_id='leet' AND done_at LIKE '2030-12-18%'")) == 1
    # a problem that goes back takes its XP away, and a day with no step ahead has no task done
    ps[0], ps[1] = tried("A", ("16", 7), ("18", 1)), tried("B")
    auto.count()
    assert game.P.goal_xp(GO.progress(g)) == int(x * 4 / 20) and not db.q("SELECT id FROM tasks WHERE goal_id='leet' AND done_at LIKE '2030-12-18%'")
    lone = next(t for t in game.today_view()["tasks"] if t["kind"] == "did")
    assert lone["xp"] == round(-x * 2 / 20) and lone["did"]["what"][0] == "A: 7 days → 1 day"
    # by hand it gives nothing; every problem completed completes the goal
    tid = actions.add_task("read", goal_id="leet", hours=3)
    assert actions.set_task_done(tid, True)["xp"] == 0 and GO.used_hours("leet") == 4
    ps[:] = [tried(t, ("18", None)) for t in "ABCD"]
    auto.count()
    assert game.need("leet")["completed_at"] and game.P.goal_xp(GO.progress(game.need("leet"))) == x


def test_the_tracker_off_changes_nothing(pc, monkeypatch):
    db.kv_set("auto_profiles", {"leet": {"pc": True, "words": [], "result": "leetcode"}})
    db.kv_set("auto_steps", {"steps": 5, "of": 20, "done": 0, "total": 4, "days": {}, "due": [], "next": ""})
    monkeypatch.setattr(evidence, "_tracker", lambda what: None)
    auto.count()
    assert GO.counted("leet")["steps"] == 5
