"""The season packer: hours by difficulty, priorities, the half rule, dependencies, deadlines, challenges; daily tasks."""
from datetime import date, timedelta

from planner import season as SP

MON = date(2031, 1, 6)          # a Monday
END = date(2031, 12, 31)


def goal(gid, left=10, prio="P1", pos=0, **k):
    return {"id": gid, "kind": "work", "left": left, "priority": prio, "position": pos, "deadline": None, "deps": [],
            "week_max": None, **k}


def habit(gid, hours, weeks, prio="P2", **k):
    return goal(gid, prio=prio, kind="habit", hours=hours, weeks=weeks, **k)


def first(r):
    return r["weeks"][MON.isoformat()]


def test_week_hours_by_difficulty():
    assert [SP.week_hours(m) for m in ("wanderer", "hunter", "brutal")] == [10, 24, 42]


def test_p1_first_and_half_rule():
    r = SP.pack([goal("p3", 10, "P3"), goal("a", 100, pos=1), goal("b", 100, pos=2)], "hunter", MON, END)
    assert first(r) == {"a": 12.0, "b": 12.0}          # two P1 share the week, the P3 waits


def test_leftover_goes_on_and_weekly_maximum():
    assert first(SP.pack([goal("a", 2), goal("b", 100, "P2")], "hunter", MON, END)) == {"a": 2.0, "b": 22.0}
    assert first(SP.pack([goal("a", 50, week_max=3), goal("b", 100, "P2")], "hunter", MON, END)) == {"a": 3.0, "b": 21.0}


def test_dependency_waits():
    r = SP.pack([goal("thesis", 24), goal("job", 10, deps=["thesis"])], "hunter", MON, END)
    assert "job" not in first(r) and r["finish"]["thesis"] < r["finish"]["job"]
    # a goal without hours is waited for until its date
    r = SP.pack([goal("app", kind="fixed", until=date(2031, 2, 2)), goal("job", 10, deps=["app"])], "hunter", MON, END)
    assert r["began"]["job"] == date(2031, 2, 3)


def test_not_before():
    r = SP.pack([goal("a", 10, not_before=date(2031, 3, 5))], "hunter", MON, END)
    assert r["began"]["a"] == date(2031, 3, 3)


def test_harder_difficulty_finishes_earlier():
    gs = [goal("a", 120), goal("b", 80, pos=1)]
    by = {m: max(SP.pack(gs, m, MON, END)["finish"].values()) for m in SP.MODES}
    assert by["brutal"] < by["hunter"] < by["wanderer"]


def test_a_deadline_at_stake_jumps_the_queue():
    gs = [goal("a", 200), goal("b", 200, pos=1), goal("visit", 3, "P2", deadline=date(2031, 1, 31))]
    r = SP.pack(gs, "hunter", MON, END)
    assert r["finish"]["visit"] <= date(2031, 1, 31) and "visit" not in first(r)


def test_challenges_have_a_cap_and_an_order():
    gs = [habit("box", 3, 2, "P3"), habit("thai", 3, 2, "P3", deps=["box"], pos=1), habit("run", 4, 50, pos=2)]
    r = SP.pack(gs, "wanderer", MON, END)                  # 10 h a week, at most 5 for challenges
    assert first(r) == {"run": 4.0}                        # P2 first; a P3 of 3 h no longer fits
    r = SP.pack(gs, "brutal", MON, END)
    assert set(first(r)) == {"run", "box"}                 # thai waits for box
    assert r["finish"]["box"] == date(2031, 1, 19) and r["began"]["thai"] == date(2031, 1, 20)


def test_goal_that_does_not_fit_has_no_end():
    assert SP.pack([goal("a", 500)], "wanderer", date(2031, 11, 3), END)["finish"]["a"] is None


def test_daily_tasks_fit_the_day():
    days = [MON + timedelta(days=i) for i in range(7)]
    ts = SP.spread({"a": 12, "b": 8, "c": 4}, ["a", "b", "c"], "hunter", days)
    assert sum(t["hours"] for t in ts) == 24 and all(date.fromisoformat(t["day"]).weekday() != 6 for t in ts)
    for d in days:
        mine = [t["hours"] for t in ts if t["day"] == d.isoformat()]
        assert sum(mine) <= 4 and len(mine) <= 5
    assert all(isinstance(t["hours"], int) for t in ts)
    # few days left: longer days, nothing left out, also on the rest day
    assert sum(t["hours"] for t in SP.spread({"a": 12, "b": 8}, ["a", "b"], "hunter", days[5:])) == 20
    assert [(t["day"], t["hours"]) for t in SP.spread({"a": 9}, ["a"], "hunter", days[6:])] == [("2031-01-12", 9)]


def test_a_goal_placed_by_the_user():
    placed = goal("p", 40, "P3", week_max=2, not_before=date(2031, 1, 15), end_by=date(2031, 2, 12))
    r = SP.pack([goal("a", 300), placed], "hunter", MON, END)
    assert r["began"]["p"] == date(2031, 1, 15) and r["finish"]["p"] == date(2031, 2, 12)
    mine = [r["weeks"][(MON + timedelta(days=7 * i)).isoformat()].get("p", 0) for i in range(7)]
    assert mine[0] == mine[6] == 0 and round(sum(mine)) == 40 and mine[2] == mine[3] == mine[4] == 9.6
    assert round(r["weeks"]["2031-01-20"]["a"] + 9.6, 1) == 24
    days = SP.spread({"p": 5, "a": 4}, ["a", "p"], "hunter", [MON + timedelta(days=i) for i in range(7)], {"p": (date(2031, 1, 9), date(2031, 1, 10))})
    assert {t["day"]: t["hours"] for t in days if t["goal_id"] == "p"} == {"2031-01-09": 3, "2031-01-10": 2}
