"""Progression engine of the System theme (docs/sistema-progressione.md): pure functions, no I/O.

Everything is computed from the goals and their progress: the same data always gives the same numbers.

A goal, as this module takes it (a dict):
  id, priority (P1|P2|P3), complexity (1-3), tbd (bool), shares ({stat: fraction}), kind ('t'|'m'),
  metric ({start, target} or None), base_xp (int), earned (sum of the frozen XP of its done tasks),
  current (current metric value), completed (bool)
"""
import math

STATS = ("INT", "FOR", "AGI", "CAR", "SPI")
KEY = {"INT": "INT", "FOR": "STR", "AGI": "AGI", "CAR": "CHA", "SPI": "SPI"}
NAME = {"INT": "Intelligence", "FOR": "Strength", "AGI": "Agility", "CAR": "Charisma", "SPI": "Spirit"}
WEIGHT = {"P1": 5, "P2": 3, "P3": 1}
TASK_SHARE = 0.9                      # tasks give at most 90% of X; the rest is the completion bonus
DIFFICULTIES = (1, 2, 3, 5, 8)
RANK_AT = (0.0, 0.2, 0.45, 0.75, 1.0)
ROMAN = ("I", "II", "III", "IV", "V")

# category of the note -> default stat shares (Finances: no stat, level only)
CATEGORY_SHARES = {
    "career": {"INT": 1}, "knowledge": {"INT": 1}, "palestra": {"FOR": 1}, "gym": {"FOR": 1},
    "corsa": {"AGI": 1}, "running": {"AGI": 1}, "looksmaxxing": {"CAR": 1}, "vita sociale": {"CAR": 1},
    "social": {"CAR": 1}, "experiences": {"SPI": 1}, "hobbies": {"SPI": 1}, "finances": {},
}

CLASSES = [
    (("INT",), "Sage", ("Student", "Scholar", "Sage", "Archsage", "Oracle")),
    (("FOR",), "Warrior", ("Recruit", "Warrior", "Veteran", "Warlord", "Titan")),
    (("AGI",), "Hunter", ("Tracker", "Hunter", "Stalker", "Predator", "Windshadow")),
    (("CAR",), "Noble", ("Courtier", "Noble", "Count", "Prince", "Sovereign")),
    (("SPI",), "Pilgrim", ("Wanderer", "Pilgrim", "Ascetic", "Enlightened", "Eternal Spirit")),
    (("INT", "FOR"), "Runeknight", ("Squire", "Knight", "Runeknight", "Rune Master", "Rune Lord")),
    (("INT", "AGI"), "Spellblade", ("Pupil", "Swordsman", "Spellblade", "Twilight Blade", "Eternal Blade")),
    (("INT", "CAR"), "Strategist", ("Counselor", "Tactician", "Strategist", "Grand Vizier", "Mind of the Realm")),
    (("INT", "SPI"), "Mage", ("Novice", "Apprentice Mage", "Mage", "Archmage", "High Archmage")),
    (("FOR", "AGI"), "Gladiator", ("Recruit", "Gladiator", "Champion", "Arena Lord", "Arena Legend")),
    (("FOR", "CAR"), "Paladin", ("Initiate", "Standard-bearer", "Paladin", "Crusader", "Champion of Light")),
    (("FOR", "SPI"), "Monk", ("Novice", "Monk", "Master", "Grandmaster", "Fist of Heaven")),
    (("AGI", "CAR"), "Bard", ("Minstrel", "Bard", "Troubadour", "Court Master", "Voice of the Realms")),
    (("AGI", "SPI"), "Ranger", ("Wanderer", "Scout", "Ranger", "Pathwarden", "Wild Guardian")),
    (("CAR", "SPI"), "Enchanter", ("Charmer", "Enchanter", "Illusionist", "Dreamweaver", "Voice of the Soul")),
]


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


def default_shares(category: str) -> dict:
    return dict(CATEGORY_SHARES.get((category or "").strip().lower(), {"INT": 1}))


def clean_shares(shares) -> dict:
    """Valid shares: known stats, positive, summing to 1 (one stat, or two at half). {} = level only."""
    if not isinstance(shares, dict):
        return {}
    keys = [k for k in STATS if (shares.get(k) or 0) > 0]
    if not keys:
        return {}
    keys = keys[:2]
    return {k: 1.0 / len(keys) for k in keys}


def goal_value(g: dict) -> float:
    """X = 1000 x priority weight x complexity; a quarter while the target is to be defined."""
    c = min(3, max(1, int(g.get("complexity") or 2)))
    x = 1000 * WEIGHT.get(g.get("priority"), 1) * c
    return x * 0.25 if g.get("tbd") else float(x)


def task_cap(g: dict) -> int:
    return math.floor(goal_value(g) * TASK_SHARE)


def metric_fraction(metric: dict, current) -> float:
    a, b = float(metric["start"]), float(metric["target"])
    if a == b or current is None:
        return 1.0 if current is not None and a == b else 0.0
    return max(0.0, min(1.0, (float(current) - a) / (b - a)))


def is_metric(g: dict) -> bool:
    m = g.get("metric")
    return g.get("kind") == "m" and isinstance(m, dict) and m.get("start") is not None and m.get("target") is not None


def goal_xp(g: dict) -> int:
    """XP earned by a goal, between 0 and X; X only when completed."""
    x = goal_value(g)
    if g.get("completed"):
        return int(x)
    if is_metric(g):
        cur = g.get("current")
        if cur is None:
            cur = g["metric"]["start"]
        xp = math.floor(x * metric_fraction(g["metric"], cur))
        # the maximum only with the goal completed: a reached metric stops one XP short until it is marked
        return int(min(xp, x - 1)) if x >= 1 else 0
    earned = int(g.get("base_xp") or 0) + int(g.get("earned") or 0)
    return max(0, min(earned, task_cap(g)))


def task_xp_preview(g: dict, difficulty: int, open_difficulty: int) -> int:
    """XP a task of a non-metric goal gives when done: its share of the XP left by difficulty.

    open_difficulty is the difficulty of the work left (at least the open tasks, this one included)."""
    if not g or is_metric(g) or g.get("completed"):
        return 0
    left = task_cap(g) - goal_xp(g)
    if left <= 0:
        return 0
    d = max(1, int(difficulty or 1))
    rem = max(d, int(open_difficulty or 0))
    return max(1, min(left, round_half_up(left * d / rem)))


def metric_task_xp(g: dict, delta) -> int:
    """XP that a metric step (e.g. +1 problem) moves now."""
    if not g or not is_metric(g) or not delta or g.get("completed"):
        return 0
    cur = g.get("current")
    if cur is None:
        cur = g["metric"]["start"]
    after = dict(g, current=float(cur) + float(delta))
    return abs(goal_xp(after) - goal_xp(g))


def compute(goals: list[dict]) -> dict:
    """Stats, level, class and rank from the goals."""
    tot = 0.0
    tot_max = 0.0
    xs = {s: 0.0 for s in STATS}
    xs_max = {s: 0.0 for s in STATS}
    p1_max = {s: 0.0 for s in STATS}
    per_goal = {}
    for g in goals:
        x = goal_value(g)
        xp = goal_xp(g)
        per_goal[g["id"]] = {"xp": xp, "max": x}
        tot += xp
        tot_max += x
        for s, f in clean_shares(g.get("shares")).items():
            xs[s] += xp * f
            xs_max[s] += x * f
            if g.get("priority") == "P1":
                p1_max[s] += x * f
    stats = {}
    for s in STATS:
        if xs_max[s] > 0:
            cap = 1 + round_half_up(xs_max[s] / 1000)
            v = 1 + math.floor((cap - 1) * xs[s] / xs_max[s] + 1e-9)
            v = min(v, cap) if xs[s] >= xs_max[s] else min(v, cap - 1) if cap > 1 else v
        else:
            cap, v = 1, 1
        stats[s] = {"v": v, "cap": cap, "xp": xs[s], "max": xs_max[s], "key": KEY[s], "name": NAME[s]}
    lmax = 1 + round_half_up(tot_max / 2000) if tot_max > 0 else 1
    if tot_max > 0:
        level = 1 + math.floor((lmax - 1) * tot / tot_max + 1e-9)
        if tot < tot_max:
            level = min(level, lmax - 1) if lmax > 1 else level
    else:
        level = 1
    per = tot_max / (lmax - 1) if lmax > 1 else (tot_max or 1)
    in_level = tot - (level - 1) * per if level < lmax else per

    ranked = sorted((s for s in STATS if xs_max[s] > 0),
                    key=lambda s: (-stats[s]["cap"], -p1_max[s], STATS.index(s)))
    cls = None
    if ranked:
        pure = len(ranked) == 1 or stats[ranked[0]]["cap"] >= 2 * stats[ranked[1]]["cap"]
        keys = (ranked[0],) if pure else tuple(sorted(ranked[:2], key=STATS.index))
        name, ranks = next((c[1], c[2]) for c in CLASSES if c[0] == keys)
        got = sum(xs[k] for k in keys)
        mx = sum(xs_max[k] for k in keys)
        f = got / mx if mx else 0.0
        rank = 4 if f >= 1 - 1e-12 else 3 if f >= 0.75 else 2 if f >= 0.45 else 1 if f >= 0.2 else 0
        cls = {"stats": list(keys), "keys": [KEY[k] for k in keys], "pure": pure, "name": name,
               "ranks": list(ranks), "rank": rank, "rank_name": ranks[rank], "roman": ROMAN[rank], "f": f,
               "caps": {KEY[k]: stats[k]["cap"] for k in ranked[:2]}}
    return {"tot": tot, "tot_max": tot_max, "level": level, "lmax": lmax, "per": per, "in_level": in_level,
            "stats": stats, "order": ranked, "cls": cls, "goals": per_goal}
