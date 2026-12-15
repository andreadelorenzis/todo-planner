"""The XP of the four goal types, the stats and the level."""
import random

from planner import progression as P

BASE = {"id": "a", "priority": "P1", "complexity": 3, "shares": {"INT": 1}}


def planned(hours, used, seg=None, **k):
    return dict(BASE, gtype="planned", hours=hours, used=used, seg=seg, **k)


def test_hours_give_80_percent_and_completion_the_rest():
    assert P.goal_xp(planned(50, 25)) == 6000
    assert P.goal_xp(planned(50, 50)) == 12000
    assert P.goal_xp(planned(50, 70)) == 12000                      # more hours than planned give nothing more
    assert P.goal_xp(planned(50, 10, completed=True)) == 15000
    assert P.work_xp(planned(50, 25), 2) == 480


def test_added_hours_split_what_is_left_again():
    # 50 h worked (12,000 XP), 10 more: 3,000 left, 80% on the hours
    g = planned(60, 50, {"xp": 12000, "hours": 50})
    assert P.goal_xp(g) == 12000 and round(P.hour_rate(g)) == 240
    assert P.goal_xp(dict(g, used=60)) == 14400                      # 600 wait for the completion


def test_reopened_goal():
    # a completed 9,000 XP goal after 45 h: back to 7,200, 6 more hours give 240 each, 360 on completion
    g = dict(planned(51, 45, {"xp": 7200, "hours": 45}), complexity=3, priority="P2")
    assert P.goal_xp(g) == 7200 and P.hour_rate(g) == 240 and P.goal_xp(dict(g, used=51)) == 8640


def test_tracked_moves_both_ways_and_never_reaches_max_open():
    g = {"id": "r", "priority": "P2", "complexity": 2, "shares": {"AGI": 1}, "gtype": "tracked",
         "metric": {"start": 1500, "target": 1320}, "current": 1410}
    assert P.goal_xp(g) == 3000
    assert P.goal_xp(dict(g, current=1600)) == 0
    assert P.goal_xp(dict(g, current=1300)) == 5999
    assert P.goal_xp(dict(g, current=1300, completed=True)) == 6000
    assert P.goal_xp(dict(g, metric={"start": None, "target": 1320})) == 0


def test_challenge_and_checklist():
    assert P.goal_xp(dict(BASE, gtype="challenge", streak=13, count=30, priority="P3", complexity=1)) == 433
    assert P.goal_xp(dict(BASE, gtype="checklist", done=1, total=3, priority="P3", complexity=1)) == 333


def test_stats_class_and_level():
    gs = [planned(10, 0, id="a", completed=True), dict(planned(10, 0), id="b", shares={"FOR": 1}, priority="P2")]
    m = P.compute(gs)
    assert m["stats"]["INT"]["v"] == m["stats"]["INT"]["cap"] == 16 and m["stats"]["AGI"]["cap"] == 1
    assert m["level"] < m["lmax"] and m["cls"]["name"] == "Runeknight"
    m = P.compute([dict(g, completed=True) for g in gs])
    assert m["level"] == m["lmax"] and m["cls"]["rank"] == 4


def test_random_invariants():
    rnd = random.Random(7)
    for _ in range(300):
        gs = []
        for i in range(rnd.randint(1, 12)):
            g = {"id": str(i), "priority": rnd.choice(["P1", "P2", "P3"]), "complexity": rnd.randint(1, 3),
                 "shares": {s: 1 for s in rnd.sample(P.STATS, rnd.choice([0, 1, 1, 2]))}, "completed": rnd.random() < .4,
                 "gtype": rnd.choice(["planned", "tracked", "checklist"])}
            g.update(metric={"start": 0, "target": 10}, current=rnd.uniform(-5, 15), hours=20, used=rnd.uniform(0, 40),
                     done=rnd.randint(0, 2), total=3)
            gs.append(g)
        m = P.compute(gs)
        assert (m["level"] == m["lmax"]) == all(g["completed"] for g in gs)
        for s in P.STATS:
            assert 1 <= m["stats"][s]["v"] <= m["stats"][s]["cap"]
        for g in gs:
            x = m["goals"][g["id"]]
            assert 0 <= x["xp"] <= x["max"] and (x["xp"] == x["max"]) == g["completed"]
