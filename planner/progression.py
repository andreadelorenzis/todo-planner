"""Progression engine of the System theme (docs/sistema-progressione.md): pure functions, no I/O.

Everything is computed from the goals and their progress: the same data always gives the same numbers.

A goal, as this module takes it (a dict):
  id, priority (P1|P2|P3), complexity (1-3), shares ({stat: fraction}), completed (bool), gtype and its progress:
  planned    hours (the estimate), used (hours worked), seg ({xp, hours} at the last change of the estimate);
             steps: the work is counted in steps, `used` is the part of the hours they are worth and can go down
  tracked    metric ({start, target}), current: the XP follow the value, also when it gets worse
  challenge  streak, count; parts, parts_done: its steps, each worth as much as the whole streak
  checklist  done, total (done can be a fraction)
"""
import math

STATS = ("INT", "FOR", "AGI", "CAR", "SPI")
KEY = {"INT": "INT", "FOR": "STR", "AGI": "AGI", "CAR": "CHA", "SPI": "SPI"}
NAME = {"INT": "Intelligence", "FOR": "Strength", "AGI": "Agility", "CAR": "Charisma", "SPI": "Spirit"}
WEIGHT = {"P1": 5, "P2": 3, "P3": 1}
HOURS_SHARE = 0.8                     # the hours of a planned goal give 80% of its XP, the completion the rest
RANK_AT = (0.0, 0.2, 0.45, 0.75, 1.0)
ROMAN = ("I", "II", "III", "IV", "V")

# category of the note -> default stat shares (Finances: no stat, level only)
CATEGORY_SHARES = {
    "career": {"INT": 1}, "knowledge": {"INT": 1}, "palestra": {"FOR": 1}, "gym": {"FOR": 1},
    "dieta": {"FOR": 1}, "diet": {"FOR": 1}, "salute": {"FOR": 1}, "health": {"FOR": 1},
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
    """Valid shares: up to three known stats, positive, summing to 1 in the proportions given: {"FOR": .7, "CAR": .3}.
    {} = level only."""
    if not isinstance(shares, dict):
        return {}
    keys = [k for k in STATS if isinstance(shares.get(k), (int, float)) and shares[k] > 0][:3]
    t = sum(shares[k] for k in keys)
    return {k: shares[k] / t for k in keys}


def goal_value(g: dict) -> float:
    """X = 1000 x priority weight x complexity: the most a goal can ever give."""
    c = min(3, max(1, int(g.get("complexity") or 2)))
    return float(1000 * WEIGHT.get(g.get("priority"), 1) * c)


def metric_fraction(metric: dict, current) -> float:
    a, b = float(metric["start"]), float(metric["target"])
    if a == b or current is None:
        return 1.0 if current is not None and a == b else 0.0
    return max(0.0, min(1.0, (float(current) - a) / (b - a)))


def hour_rate(g: dict) -> float:
    """XP of an hour of work of a planned goal: 80% of the XP not earned yet over the hours left at the last
    change of the estimate. With steps every one is worth the same, up to the whole goal."""
    if g.get("steps"):
        return goal_value(g) / float(g["hours"]) if g.get("hours") else 0.0
    seg = g.get("seg") or {}
    h0, xp0 = float(seg.get("hours") or 0), float(seg.get("xp") or 0)
    left = float(g.get("hours") or 0) - h0
    return (goal_value(g) - xp0) * HOURS_SHARE / left if left > 0 else 0.0


def planned_xp(g: dict) -> float:
    if g.get("steps"):
        return hour_rate(g) * min(float(g.get("used") or 0), float(g.get("hours") or 0))
    seg = g.get("seg") or {}
    h0, xp0 = float(seg.get("hours") or 0), min(float(seg.get("xp") or 0), goal_value(g))
    used = float(g.get("used") or 0)
    if used < h0:
        return xp0 * used / h0
    return xp0 + hour_rate(g) * min(used - h0, max(0.0, float(g.get("hours") or 0) - h0))


def challenge_fraction(g: dict) -> float:
    return (min(1.0, (g.get("streak") or 0) / max(1, g.get("count") or 1)) + (g.get("parts_done") or 0)) / (1 + (g.get("parts") or 0))


def goal_xp(g: dict) -> int:
    """XP earned by a goal, between 0 and X."""
    x = goal_value(g)
    if g.get("completed"):
        return int(x)
    t = g.get("gtype") or "planned"
    if t == "tracked":
        m = g.get("metric") or {}
        if m.get("start") is None or m.get("target") is None:
            return 0
        # the maximum only with the goal completed: a reached value stops one XP short until it is marked
        return int(min(math.floor(x * metric_fraction(m, g.get("current")) + 1e-6), x - 1))
    if t == "challenge":
        return int(x * challenge_fraction(g) + 1e-6)
    if t == "checklist":
        return int(x * (g.get("done") or 0) / max(1, g.get("total") or 1) + 1e-6)
    return int(planned_xp(g) + 1e-6)


def work_xp(g: dict, hours: float) -> int:
    """XP that these hours of work give now to a planned goal."""
    if g.get("completed") or (g.get("gtype") or "planned") != "planned":
        return 0
    return goal_xp(dict(g, used=float(g.get("used") or 0) + max(0.0, float(hours or 0)))) - goal_xp(g)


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
