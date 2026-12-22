"""Goals that read their progress from Health Tracker, challenges in total, and what Today asks for."""
from datetime import datetime

import pytest

from planner import actions, config, db, game, goals as GO, scheduler, sources
from tests.test_flow import add, at, rows


@pytest.fixture
def health(monkeypatch):
    """Health Tracker with the km of each week and the best 5 km."""
    box = {"km": {}, "best": 1762.561, "off": False}

    def ask(app, tool, args):
        if box["off"]:
            raise sources.SourceError("Health Tracker does not answer")
        if tool == "running_summary":
            return {"buckets": [{"period_start": k, "distance_m": v * 1000} for k, v in box["km"].items()]}
        return {"best_efforts": [{"distance_m": 5000, "time_s": box["best"]}]}
    monkeypatch.setattr(sources, "ask", ask)
    monkeypatch.setattr(sources, "available", lambda: True)
    return box


WEEKS = {"unit": "week", "count": 8, "hours": 2.0, "lost": []}


def test_weekly_km(isolated, health):
    add("run", "challenge", chal=WEEKS, deadline="2031-12-31")
    with pytest.raises(ValueError):
        actions.edit("run", {"source": {"what": "run_km", "min": 0}})
    health["km"] = {"2030-12-02": 30, "2030-12-09": 6.7}       # the week before the goal does not count
    actions.edit("run", {"source": {"what": "run_km", "min": 20}})
    g = game.goal("run")
    assert g["sync"]["value"] == 6.7 and not GO.challenge(g, config.today())["streak"]
    assert rows("challenge") == [] and game.goal_view("run")["chal"]["now"] == "6.7 / 20 km"
    assert any("6.7 / 20 km" in m["text"] for m in game.week_view(config.today())["milestones"])
    health["km"]["2030-12-09"] = 20.1
    sources.sync_all()
    sources.sync_all()
    assert GO.challenge(game.goal("run"), config.today())["streak"] == 1
    game.keep_week()
    # the week after has too few km: missed only when Health Tracker has answered after its end
    at(isolated, 2030, 12, 23)
    health["off"] = True
    sources.sync_all()
    g = game.goal("run")
    assert g["sync"]["error"] and g["sync"]["value"] == 20.1 and not game.notices()["decisions"]
    health.update(off=False, km={"2030-12-16": 12, "2030-12-23": 0})
    sources.sync_all()
    assert game.goal("run")["sync"]["error"] is None
    assert [d["kind"] for d in game.notices()["decisions"]] == ["missed"] and rows("challenge")[0]["missed"] == ["2030-12-16"]
    assert [(m["text"], m["done"]) for m in game.week_view(datetime(2030, 12, 9).date())["milestones"]] == [("Week 1 of 8 · 20.1 / 20 km", True)]
    actions.restart("run")
    health["km"]["2030-12-16"] = 25
    sources.sync_all()
    assert GO.challenge(game.goal("run"), config.today())["streak"] == 0      # a week given up stays so
    actions.edit("run", {"source": None})
    assert game.goal("run")["source"] is None and game.goal("run")["sync"] is None


def test_best_time(isolated, health):
    add("5k", "tracked", metric={"start": 1762, "target": 1320, "unit": "", "fmt": "time"}, cadence="month")
    with pytest.raises(ValueError):
        actions.edit("5k", {"source": {"what": "run_km", "min": 20}})
    health["best"] = 1762.4
    actions.edit("5k", {"source": {"what": "best", "distance": 5000}})
    assert GO.measures("5k") == [] and rows("value") == []
    health["best"] = 1700.2
    sources.sync_all()
    sources.sync_all()
    assert [m["value"] for m in GO.measures("5k")] == [1700]
    at(isolated, 2031, 1, 1)        # a check-in day: the record is written also when it is the same, and nobody asks
    sources.sync_all()
    sources.sync_all()
    assert [m["value"] for m in GO.measures("5k")] == [1700, 1700] and rows("value") == []
    assert not game.notices()["alerts"]


def test_scheduler_reads_every_15_minutes(isolated, health, monkeypatch):
    add("5k", "tracked", metric={"start": 1800, "target": 1320, "unit": "", "fmt": "time"},
        source={"app": "health", "what": "best", "distance": 5000})
    n = []
    monkeypatch.setattr(sources, "sync", lambda g: n.append(g["id"]))
    scheduler.tick()
    scheduler.tick()
    assert n == ["5k"]
    isolated["clock"]["now"] = datetime(2030, 12, 14, 10, 16, tzinfo=config.LOCAL_TZ)
    scheduler.tick()
    assert n == ["5k", "5k"]


def test_months_in_total(isolated):
    add("spend", "challenge", chal={"unit": "month", "count": 3, "hours": 0.0, "lost": []}, deadline="2031-12-31")
    actions.edit("spend", {"total": True})
    at(isolated, 2031, 2, 3)
    actions.set_tick("spend", "2031-01-01", True)
    at(isolated, 2031, 5, 4)        # February and March did not count: nothing is missed
    c = GO.challenge(game.goal("spend"), config.today())
    assert c["total"] and not c["missed"] and c["streak"] == 1 and c["end"].isoformat() == "2031-05-31"
    assert not game.notices()["decisions"] and len(rows("challenge")) == 1
    game.goal_view("spend"), game.week_view(config.today()), game.roadmap_view()
    at(isolated, 2031, 5, 20)
    assert rows("challenge") == []
    for p in ("2031-03-01", "2031-04-01"):
        actions.set_tick("spend", p, True)
    assert [d["kind"] for d in game.notices()["decisions"]] == ["reached"]


def test_monthly_expenses(isolated, monkeypatch):
    box = {"last": "2030-12-13", "m": {"2030-12": 659.33}}
    monkeypatch.setattr(sources, "ask", lambda app, tool, args: {"columns": ["m", "spend", "last"],
                                                                 "rows": [[m, v, box["last"]] for m, v in box["m"].items()]})
    add("spend", "challenge", chal={"unit": "month", "count": 3, "hours": 0.0, "lost": [], "total": True}, deadline="2031-12-31")
    with pytest.raises(ValueError):
        actions.edit("spend", {"source": {"what": "spend", "max": 0}})
    actions.edit("spend", {"source": {"what": "spend", "max": 600}})
    v = game.goal_view("spend")
    assert v["chal"]["now"] == "€659 / €600" and v["sync"]["to"] == "2030-12-13"

    def read(last, **m):
        box["last"] = last
        box["m"].update({k.replace("_", "-").strip("m"): x for k, x in m.items()})
        sources.sync_all()
        return GO.challenge(game.goal("spend"), config.today())
    at(isolated, 2031, 1, 10)
    assert read("2031-01-09", m2031_01=80)["streak"] == 0           # December was over the limit
    assert GO.challenge(game.goal("spend"), config.today())["end"].isoformat() == "2031-03-31"
    at(isolated, 2031, 2, 3)
    assert read("2031-02-02", m2031_01=590, m2031_02=10)["streak"] == 0      # the export may still miss some payments
    at(isolated, 2031, 2, 6)
    assert read("2031-02-05")["streak"] == 1 and rows("challenge") == []
    assert not game.notices()["decisions"]
    actions.edit("spend", {"total": False})
    at(isolated, 2031, 3, 10)
    assert not read("2031-02-20", m2031_02=700)["missed"]           # no export of the end of February yet
    assert [p.isoformat() for p in read("2031-03-09")["missed"]] == ["2031-02-01"]


def test_a_week_is_asked_on_sunday(isolated):
    add("climb", "challenge", chal=WEEKS, deadline="2031-12-31")
    assert rows("challenge") == []          # Saturday
    at(isolated, 2030, 12, 15)
    assert len(rows("challenge")) == 1


def test_three_months_under_the_limit_complete_the_goal(isolated, monkeypatch):
    """Any three months from the one the goal began in, also far from each other: nobody ticks or confirms anything."""
    spent = {}
    monkeypatch.setattr(sources, "ask", lambda app, tool, args: {
        "columns": ["m", "spend", "last"], "rows": [[m, v, config.today().isoformat()] for m, v in spent.items()]})
    add("spend", "challenge", chal={"unit": "month", "count": 3, "hours": 0.0, "lost": [], "total": True}, deadline="2031-12-31",
        source={"app": "expenses", "what": "spend", "max": 600})
    under = {1: 591, 5: 600, 11: 420.5}
    months = [(2030, 11, 300), (2030, 12, 659.33)] + [(2031, m, under.get(m, 900)) for m in range(1, 12)]     # November is too early
    done = 0
    for y, m, v in months:
        spent[f"{y}-{m:02d}"] = v
        at(isolated, y + m // 12, m % 12 + 1, 6)       # the bank export reaches the 6th of the month after
        sources.sync_all()
        done += y == 2031 and m in under
        g = game.goal("spend")
        assert GO.challenge(g, config.today())["streak"] == done, (y, m)
        assert bool(g["completed_at"]) == (done == 3), (y, m)
        assert rows("challenge") == [] and not game.notices()["decisions"], (y, m)
    assert done == 3 and game.goals_view()["closed"][0]["xp"] == game.goals_view()["closed"][0]["max"]
    assert actions.need("spend")["failed_at"] is None


def test_two_months_are_not_enough(isolated, monkeypatch):
    spent = {"2031-01": 500, "2031-02": 600.01, "2031-03": 600}
    monkeypatch.setattr(sources, "ask", lambda app, tool, args: {
        "columns": ["m", "spend", "last"], "rows": [[m, v, "2031-04-06"] for m, v in spent.items()]})
    add("spend", "challenge", chal={"unit": "month", "count": 3, "hours": 0.0, "lost": [], "total": True}, deadline="2031-12-31",
        source={"app": "expenses", "what": "spend", "max": 600})
    at(isolated, 2031, 4, 6)
    sources.sync_all()
    g = game.goal("spend")
    assert GO.challenge(g, config.today())["streak"] == 2 and not g["completed_at"]


def test_a_record_completes_the_goal(isolated, health):
    add("5k", "tracked", metric={"start": 1762, "target": 1320, "unit": "", "fmt": "time"},
        source={"app": "health", "what": "best", "distance": 5000})
    health["best"] = 1321
    sources.sync_all()
    assert not game.goal("5k")["completed_at"]
    health["best"] = 1319
    sources.sync_all()
    assert game.goal("5k")["completed_at"]
    actions.reopen("5k", new_deadline="2031-08-30")
    sources.sync_all()
    assert not game.goal("5k")["completed_at"]          # reopened to choose a harder target


@pytest.mark.parametrize("under, completed", [((2, 6, 9), True), ((2, 6, 12), True), ((2, 6), False)])
def test_one_bank_export_for_the_whole_year(isolated, monkeypatch, under, completed):
    """No import for a year, then all the months together: each one is evaluated, and nothing is asked meanwhile."""
    box = {"rows": [["2030-12", 659.33, "2030-12-13"]]}
    monkeypatch.setattr(sources, "ask", lambda app, tool, args: {"columns": ["m", "spend", "last"], "rows": box["rows"]})
    add("spend", "challenge", chal={"unit": "month", "count": 3, "hours": 0.0, "lost": [], "total": True}, deadline="2031-12-31",
        source={"app": "expenses", "what": "spend", "max": 600})
    for y, m, d in [(2031, m, 20) for m in range(1, 13)] + [(2032, 1, 10)]:
        at(isolated, y, m, d)
        sources.sync_all()
        n = game.notices()
        assert not n["decisions"] and not n["alerts"] and rows("challenge") == [], (y, m)
    last = "2032-01-09"
    box["rows"] = [["2030-12", 900, last]] + [[f"2031-{m:02d}", 550 if m in under else 900, last] for m in range(1, 13)] + [["2032-01", 50, last]]
    sources.sync_all()
    g = game.goal("spend")
    assert sorted(t["period"] for t in db.q("SELECT period FROM ticks")) == [f"2031-{m:02d}-01" for m in under]
    assert bool(g["completed_at"]) == completed
    if not completed:
        assert [d["kind"] for d in game.notices()["decisions"]] == ["deadline"]       # now the year is known


@pytest.fixture
def answers(monkeypatch):
    """What each tool of the other apps answers."""
    box = {}
    monkeypatch.setattr(sources, "ask", lambda app, tool, args: box[tool])
    monkeypatch.setattr(sources, "available", lambda: True)
    return box


def test_workouts_nights_and_diet(isolated, answers):
    add("gym", "challenge", chal={"unit": "week", "count": 2, "hours": 0, "lost": [], "total": True}, not_before="2030-12-16")
    add("bed", "challenge", chal={"unit": "day", "count": 45, "hours": 0, "lost": [], "total": True})
    add("diet", "challenge", chal={"unit": "week", "count": 8, "hours": 0, "lost": [], "total": True})
    answers["query_sql"] = {"rows": [["2030-12-10 10:00:00.1"], ["2030-12-11 10:00:00"], ["2030-12-12 10:00:00"]]}
    answers["sleep_summary"] = {"nights": [{"date": "2030-12-13", "bedtime": "23:00"}, {"date": "2030-12-14", "bedtime": "00:31"}]}
    answers["diet_score"] = {"weeks": [{"week_start": "2030-12-02", "total": 99}, {"week_start": "2030-12-09", "total": 90}]}
    actions.edit("gym", {"source": {"what": "gym", "min": 3}})
    actions.edit("bed", {"source": {"what": "bed", "before": "00:30"}})
    actions.edit("diet", {"source": {"what": "diet", "min": 85}})
    n = lambda gid: GO.challenge(game.goal(gid), config.today())["streak"]  # noqa: E731
    # before their start, too late, and a week still running
    assert (n("gym"), n("bed"), n("diet")) == (0, 0, 0) and game.source_text(game.goal("diet")) == "90 / 85"
    assert game.plan()["info"]["gym"]["end"].isoformat() == "2030-12-29"
    at(isolated, 2030, 12, 17)
    answers["query_sql"]["rows"] += [["2030-12-15 23:30:00"], ["2030-12-16 10:00:00"], ["2030-12-17 08:00:00"]]     # 00:30 of Monday in Rome
    answers["sleep_summary"]["nights"] += [{"date": "2030-12-15", "bedtime": "00:30"}, {"date": "2030-12-16", "bedtime": "23:50"},
                                           {"date": "2030-12-17", "bedtime": None}]
    sources.sync_all()
    sources.sync_all()
    assert (n("gym"), n("bed"), n("diet")) == (1, 2, 1) and not rows("challenge") and not game.notices()["decisions"]
    for bad in ({"what": "bed", "before": "25:00"}, {"what": "gym", "min": 3}):
        with pytest.raises(ValueError):
            actions.edit("bed", {"source": bad})


def test_steps(isolated, answers):
    add("walk", "challenge", chal={"unit": "day", "count": 60, "hours": 0, "lost": [], "total": True})
    answers["metric_series"] = {"points": [{"t": "2030-12-13", "v": 9000}, {"t": "2030-12-14", "v": 8000}, {"t": "2030-12-15", "v": 7000}, {"t": "2030-12-16", "v": 3000}]}
    actions.edit("walk", {"source": {"what": "steps", "min": 7000}})      # before the start, and days to come
    at(isolated, 2030, 12, 16)
    sources.sync_all()
    assert GO.challenge(game.goal("walk"), config.today())["streak"] == 2 and game.source_text(game.goal("walk")) == "3,000 / 7,000 steps"
    with pytest.raises(ValueError):
        actions.edit("walk", {"source": {"what": "steps", "min": 0}})


def test_lifts_and_weight(isolated, answers):
    add("squat", "tracked", metric={"start": 120, "target": 140, "unit": "kg", "fmt": "n"}, cadence="month")
    add("weight", "tracked", metric={"start": 74, "target": 76.5, "unit": "kg", "fmt": "n"}, cadence="week")
    answers["query_sql"] = {"rows": [[126.04]]}
    answers["weight_history"] = {"entries": [{"day": "2030-11-14", "avg": 74.0}]}
    with pytest.raises(ValueError):
        actions.edit("squat", {"source": {"what": "lift", "exercise": "x' OR 1"}})
    actions.edit("squat", {"source": {"what": "lift", "exercise": "Barbell_Full_Squat"}})
    actions.edit("weight", {"source": {"what": "weight"}})
    assert [m["value"] for m in GO.measures("squat")] == [126.0] and not GO.measures("weight")
    at(isolated, 2030, 12, 16)      # nobody else can step on the scale: Today asks for it
    sources.sync_all()
    assert [t["goal_id"] for t in rows("value")] == ["weight"]
    answers["weight_history"]["entries"].append({"day": "2030-12-16", "avg": 74.64})
    sources.sync_all()
    sources.sync_all()
    assert [m["value"] for m in GO.measures("weight")] == [74.6] and all(t["done"] for t in rows("value"))
    answers["query_sql"]["rows"] = [[140.0]]
    sources.sync_all()
    assert game.goal("squat")["completed_at"]
