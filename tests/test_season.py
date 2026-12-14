"""The season packer: hours by difficulty, priorities, the half rule, dependencies, dates, habits."""
from datetime import date

from planner import season as SP

MON = date(2031, 1, 6)          # a Monday


def goal(gid, prio="P1", steps=None, deps=None, habit=None, deadline=None, pos=0):
    return {"id": gid, "priority": prio, "position": pos, "deadline": deadline, "completed": False,
            "plan": {"steps": steps if steps is not None else [{"text": gid, "hours": 10, "due": None, "source": "ai"}],
                     "depends_on": deps or [], "habit_hours": habit}}


def test_week_hours_by_difficulty():
    assert SP.week_hours("wanderer") == 10      # 2 h x 5 days
    assert SP.week_hours("hunter") == 24        # 4 h x 6 days
    assert SP.week_hours("brutal") == 42        # 6 h x 7 days


def test_p1_first_and_half_rule():
    gs = [goal("p3", "P3", pos=0), goal("a", "P1", [{"text": "x", "hours": 100}], pos=1),
          goal("b", "P1", [{"text": "y", "hours": 100}], pos=2)]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    w = r["weeks"][MON.isoformat()]
    assert w == {"a": 12.0, "b": 12.0}          # two P1 share the week, the P3 waits
    assert "p3" not in w


def test_leftover_goes_on_when_one_goal_is_left():
    gs = [goal("a", "P1", [{"text": "x", "hours": 2}]), goal("b", "P2", [{"text": "y", "hours": 100}], pos=1)]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    assert r["weeks"][MON.isoformat()] == {"a": 2.0, "b": 22.0}


def test_dependency_waits_and_finish_dates():
    gs = [goal("thesis", "P1", [{"text": "t", "hours": 24}]),
          goal("job", "P1", [{"text": "j", "hours": 10}], deps=["thesis"], pos=1)]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    assert "job" not in r["weeks"][MON.isoformat()]
    assert r["finish"]["thesis"] < r["finish"]["job"]
    assert r["p1_by"] == r["finish"]["job"]


def test_harder_difficulty_finishes_earlier():
    gs = [goal("a", "P1", [{"text": "x", "hours": 120}]), goal("b", "P1", [{"text": "y", "hours": 80}], pos=1)]
    by = {m: SP.pack(gs, m, MON, date(2031, 12, 31))["p1_by"] for m in SP.MODES}
    assert by["brutal"] < by["hunter"] < by["wanderer"]


def test_nearest_due_first_and_missed_due_is_a_warning():
    gs = [goal("late", "P1", [{"text": "far", "hours": 50, "due": "2031-06-30"}], pos=0),
          goal("soon", "P1", [{"text": "near", "hours": 50, "due": "2031-01-12"}], pos=1),
          goal("other", "P1", [{"text": "o", "hours": 50}], pos=2)]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    first = r["weeks"][MON.isoformat()]
    assert first == {"soon": 24.0}                 # its date is at stake: it takes the whole week
    assert any(w["goal_id"] == "soon" and "near" in w["text"] for w in r["warnings"])


def test_habits_take_their_hours_first_and_rest_days_count():
    gs = [goal("run", "P2", steps=[], habit=3), goal("a", "P1", [{"text": "x", "hours": 200}], pos=1)]
    r = SP.pack(gs, "wanderer", MON, date(2031, 12, 31))
    assert r["weeks"][MON.isoformat()] == {"run": 3.0, "a": 7.0}
    assert r["spans"]["run"]["end"] == "2031-12-31"
    # a week cut by the start: Thursday to Sunday of a Wanderer week has 2 work days
    r = SP.pack([goal("a", "P1", [{"text": "x", "hours": 200}])], "wanderer", date(2031, 1, 9), date(2031, 12, 31))
    assert r["weeks"][MON.isoformat()] == {"a": 4.0}


def test_done_hours_use_up_the_first_steps():
    gs = [goal("a", "P1", [{"text": "one", "hours": 10}, {"text": "two", "hours": 10}])]
    r = SP.pack(gs, "brutal", MON, date(2031, 12, 31), {"a": 10})
    assert r["steps"]["a"][0]["start"] is None and r["steps"]["a"][1]["start"] == MON.isoformat()
    assert SP.month_hours(r["weeks"])["2031-01"]["a"] == 10.0


def test_goal_that_does_not_fit_in_the_season():
    r = SP.pack([goal("a", "P1", [{"text": "x", "hours": 500}])], "wanderer", date(2031, 11, 3), date(2031, 12, 31))
    assert r["finish"]["a"] is None and r["p1_by"] is None
    assert any("does not fit" in w["text"] for w in r["warnings"])


def test_habits_have_a_cap_a_length_and_an_order():
    def habit(gid, prio, h, weeks=None, deps=None, pos=0):
        g = goal(gid, prio, steps=[], habit=h, deps=deps, pos=pos)
        g["plan"]["habit_weeks"] = weeks
        return g
    gs = [habit("box", "P3", 3, weeks=2, pos=0), habit("thai", "P3", 3, weeks=2, deps=["box"], pos=1),
          habit("run", "P2", 4, pos=2), habit("chinese", "P3", 4, pos=3)]
    r = SP.pack(gs, "wanderer", MON, date(2031, 12, 31))          # 10 h a week, at most 5 for habits
    w = lambda i: r["weeks"][date.fromordinal(MON.toordinal() + 7 * i).isoformat()]  # noqa: E731
    assert w(0) == {"run": 4.0}                                    # P2 first; a P3 of 3 h no longer fits
    assert "box" not in w(2) and "chinese" not in w(5)
    r = SP.pack(gs, "brutal", MON, date(2031, 12, 31))            # 42 h, 21 for habits
    assert set(w(0)) == {"run", "box", "chinese"}                  # thai waits for box
    assert "box" not in w(2) and w(2)["thai"] == 3.0 and "thai" not in w(4)
    assert r["finish"]["box"] == "2031-01-19" and r["spans"]["thai"]["start"] == "2031-01-20"


def test_a_date_at_stake_jumps_the_queue():
    gs = [goal("a", "P1", [{"text": "x", "hours": 200}], pos=0), goal("b", "P1", [{"text": "y", "hours": 200}], pos=1),
          goal("visit", "P2", [{"text": "book", "hours": 3}], deadline="2031-01-31", pos=2)]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    assert r["finish"]["visit"] <= "2031-01-31"
    assert not any(w["goal_id"] == "visit" for w in r["warnings"])
    assert "visit" not in r["weeks"][MON.isoformat()]            # not before it is needed: the P1 go first


def test_an_event_date_ends_the_goal():
    gs = [goal("deg", "P1", [{"text": "write", "hours": 5}, {"text": "defend", "hours": 1, "due": "2031-02-18"}])]
    r = SP.pack(gs, "hunter", MON, date(2031, 12, 31))
    assert r["finish"]["deg"] == "2031-02-18" and r["spans"]["deg"]["end"] == "2031-02-18"
