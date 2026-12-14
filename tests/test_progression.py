import random

from planner import progression as P

# priorities, complexities, tbd and stat shares of a full season (33 goals): the numbers of the spec
SEASON = [
    ("P1", 3, 0, {"INT": 1}), ("P1", 3, 0, {"INT": 1}), ("P1", 3, 0, {"INT": 1}), ("P1", 2, 0, {"INT": 1}),
    ("P1", 2, 0, {"INT": .5, "CAR": .5}), ("P1", 3, 0, {"INT": 1}), ("P2", 3, 0, {"INT": 1}),
    ("P3", 2, 1, {"INT": 1}), ("P3", 1, 0, {"INT": 1}), ("P3", 2, 1, {"INT": 1}), ("P3", 2, 0, {"INT": .5, "SPI": .5}),
    ("P3", 2, 0, {"SPI": 1}), ("P3", 2, 0, {"INT": .5, "SPI": .5}), ("P2", 1, 1, {"FOR": 1}), ("P2", 1, 1, {"FOR": 1}),
    ("P2", 2, 0, {"FOR": 1}), ("P2", 2, 0, {"AGI": 1}), ("P3", 1, 1, {"AGI": 1}), ("P3", 1, 1, {"AGI": 1}),
    ("P3", 2, 0, {"CAR": 1}), ("P2", 1, 0, {"CAR": 1}), ("P3", 1, 0, {"CAR": 1}), ("P3", 1, 0, {"CAR": 1}),
    ("P2", 1, 0, {"CAR": 1}), ("P3", 1, 0, {"CAR": 1}), ("P2", 2, 0, {"CAR": 1}), ("P3", 2, 0, {"FOR": .5, "AGI": .5}),
    ("P3", 2, 0, {"FOR": .5, "AGI": .5}), ("P3", 1, 0, {"AGI": 1}), ("P1", 2, 0, {}), ("P2", 2, 0, {"INT": 1}),
    ("P2", 2, 0, {}), ("P2", 3, 0, {"SPI": 1}),
]


def season(completed=False, skip=()):
    return [{"id": f"g{i}", "priority": p, "complexity": c, "tbd": bool(t), "shares": s, "kind": "t",
             "earned": 10 ** 9, "completed": completed and i not in skip} for i, (p, c, t, s) in enumerate(SEASON)]


def test_spec_numbers():
    m = P.compute(season())
    caps = {s: m["stats"][s]["cap"] for s in P.STATS}
    assert caps == {"INT": 95, "CAR": 23, "SPI": 14, "FOR": 11, "AGI": 11}
    assert m["tot_max"] == 164000 and m["lmax"] == 83
    assert m["cls"]["name"] == "Sage" and m["cls"]["pure"]


def test_all_completed_is_max_level_and_caps():
    m = P.compute(season(completed=True))
    assert m["level"] == m["lmax"] == 83
    assert all(m["stats"][s]["v"] == m["stats"][s]["cap"] for s in P.STATS)
    assert m["cls"]["rank"] == 4


def test_stats_capped_without_finances_is_level_75():
    finance = {i for i, g in enumerate(SEASON) if not g[3]}
    gs = season(completed=True, skip=finance)
    for i in finance:
        gs[i]["earned"] = 0
    m = P.compute(gs)
    assert all(m["stats"][s]["v"] == m["stats"][s]["cap"] for s in P.STATS)
    assert m["level"] == 75


def test_one_goal_missing_is_not_max():
    m = P.compute(season(completed=True, skip={25}))      # a CHA goal, not completed, tasks at 90%
    assert m["level"] == 82 and m["stats"]["CAR"]["v"] == 22


def test_tasks_give_at_most_90_percent():
    g = {"id": "a", "priority": "P1", "complexity": 3, "tbd": False, "shares": {"INT": 1}, "kind": "t",
         "earned": 10 ** 6}
    assert P.goal_xp(g) == 13500
    assert P.goal_xp(dict(g, completed=True)) == 15000


def test_metric_moves_both_ways_and_never_reaches_max_open():
    g = {"id": "r", "priority": "P2", "complexity": 2, "tbd": False, "shares": {"AGI": 1}, "kind": "m",
         "metric": {"start": 1500, "target": 1320}, "current": 1410}
    assert P.goal_xp(g) == 3000
    assert P.goal_xp(dict(g, current=1450)) < 3000
    assert P.goal_xp(dict(g, current=1600)) == 0
    assert P.goal_xp(dict(g, current=1300)) == 5999
    assert P.goal_xp(dict(g, current=1300, completed=True)) == 6000


def test_tbd_is_a_quarter():
    assert P.goal_value({"priority": "P3", "complexity": 2, "tbd": True}) == 500


def test_stat_without_goals_has_cap_one_and_no_class():
    m = P.compute([{"id": "x", "priority": "P1", "complexity": 1, "tbd": False, "shares": {"FOR": 1}, "kind": "t"}])
    assert m["stats"]["INT"]["cap"] == 1 and m["stats"]["INT"]["v"] == 1
    assert m["cls"]["name"] == "Warrior"


def test_dual_class_when_caps_are_close():
    gs = [{"id": "a", "priority": "P1", "complexity": 2, "tbd": False, "shares": {"INT": 1}, "kind": "t"},
          {"id": "b", "priority": "P1", "complexity": 2, "tbd": False, "shares": {"FOR": 1}, "kind": "t"}]
    assert P.compute(gs)["cls"]["name"] == "Runeknight"


def test_random_invariants():
    rnd = random.Random(7)
    for _ in range(300):
        gs = []
        for i in range(rnd.randint(1, 12)):
            stats = rnd.sample(P.STATS, rnd.choice([0, 1, 1, 2]))
            g = {"id": str(i), "priority": rnd.choice(["P1", "P2", "P3"]), "complexity": rnd.randint(1, 3),
                 "tbd": rnd.random() < .2, "shares": {s: 1 for s in stats}, "completed": rnd.random() < .4}
            if rnd.random() < .5:
                g.update(kind="m", metric={"start": 0, "target": 10}, current=rnd.uniform(-5, 15))
            else:
                g.update(kind="t", earned=rnd.randint(0, 20000))
            gs.append(g)
        m = P.compute(gs)
        all_done = all(g.get("completed") for g in gs)
        assert (m["level"] == m["lmax"]) == all_done
        for s in P.STATS:
            mine = [g for g in gs if s in P.clean_shares(g["shares"])]
            st = m["stats"][s]
            assert 1 <= st["v"] <= st["cap"]
            if mine:
                assert (st["v"] == st["cap"]) == all(g.get("completed") for g in mine) or st["cap"] == 1
        stat_sum = sum(m["stats"][s]["xp"] for s in P.STATS)
        level_only = sum(m["goals"][g["id"]]["xp"] for g in gs if not P.clean_shares(g["shares"]))
        assert abs(stat_sum + level_only - m["tot"]) < 1e-6
        for g in gs:
            x = m["goals"][g["id"]]
            assert 0 <= x["xp"] <= x["max"]
            assert (x["xp"] == x["max"]) == bool(g.get("completed"))


def test_task_preview_shares_xp_by_difficulty():
    g = {"id": "a", "priority": "P1", "complexity": 2, "tbd": False, "shares": {"INT": 1}, "kind": "t", "earned": 0}
    assert P.task_xp_preview(g, 2, 20) == 900          # 9000 left x 2/20
    assert P.task_xp_preview(g, 8, 4) == 9000          # never more than what is left
    assert P.task_xp_preview(dict(g, earned=9000), 2, 20) == 0
