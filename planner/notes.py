"""Parser of the goals note (markdown, read only).

The note has a "## YYYY goals" heading (the season), "### Category" headings, and goals marked with
[P1]/[P2]/[P3]: a numbered or bulleted line, or a bold line. The bullets that follow a goal (indented or
not) are its steps, up to the next goal or heading. Text before the first goal of a category is context.
"""
import difflib
import hashlib
import re
from datetime import date

PRI_RE = re.compile(r"\[(P[123])\]")
DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
WIKI_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
SEASON_RE = re.compile(r"^##\s+(\d{4})\b")
BULLET_RE = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")


def _clean(text: str) -> str:
    text = LINK_RE.sub(r"\1", text)
    text = WIKI_RE.sub(lambda m: m.group(2) or m.group(1), text)
    text = text.replace("**", "").replace("__", "")
    text = PRI_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" .").strip()


def dates(text: str) -> list[str]:
    out = []
    for d, m, y in DATE_RE.findall(text):
        try:
            out.append(date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            pass
    return out


def is_tbd(text: str) -> bool:
    t = text.lower()
    if "traguardo da definire" in t or "target da definire" in t or re.search(r"\.\.\.|…", t):
        return True
    return bool(re.match(r"^[^:(]*:\s*da definire\b", t))


def slugify(text: str, n: int = 4) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower().replace("’", "'"))
    stop = {"il", "lo", "la", "i", "gli", "le", "un", "una", "uno", "di", "da", "a", "in", "con", "per", "e",
            "del", "della", "dei", "al", "alla", "entro", "fare", "mi", "con", "su", "the", "of", "to", "and"}
    words = [w for w in words if w not in stop and not w.isdigit()][:n]
    return "-".join(words) or "goal"


def parse(text: str) -> dict:
    """{"season": year or None, "goals": [...], "categories": [...]}; each goal:
    {key, category, priority, text, steps: [{text, date}], dates: [...], deadline, tbd, position}"""
    season = None
    category = None
    categories = []
    context = {}
    goals = []
    cur = None
    in_goals = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = SEASON_RE.match(line)
        if m and "goal" in line.lower():
            season = int(m.group(1))
            in_goals = True
            cur = None
            continue
        if line.startswith("## "):
            in_goals = False
            cur = None
            continue
        if not in_goals:
            continue
        if line.startswith("### "):
            category = _clean(line[4:])
            categories.append(category)
            cur = None
            continue
        if category is None:
            continue
        b = BULLET_RE.match(line)
        body = b.group(2) if b else line.strip()
        indented = bool(b and b.group(1))
        pm = PRI_RE.search(body)
        if pm and not indented:
            goal_text = _clean(body)
            cur = {"category": category, "priority": pm.group(1), "text": goal_text, "steps": [],
                   "dates": dates(body), "tbd": is_tbd(goal_text), "position": len(goals)}
            goals.append(cur)
            continue
        if cur is not None and b:
            st = _clean(body)
            if st:
                ds = dates(body)
                cur["steps"].append({"text": st, "date": ds[-1] if ds else None})
            continue
        if not b:
            cur = None          # a plain text line ends the steps of the goal
        if cur is None and _clean(body):
            context.setdefault(category, []).append(_clean(body))   # e.g. the starting situation
    used = set()
    for g in goals:
        g["deadline"] = max(g["dates"]) if g["dates"] else None
        base = slugify(g["text"])
        key, n = base, 2
        while key in used:
            key, n = f"{base}-{n}", n + 1
        used.add(key)
        g["key"] = key
        g["hash"] = fingerprint(g)
    for g in goals:
        g["context"] = context.get(g["category"], [])
    return {"season": season, "goals": goals, "categories": categories, "context": context}


def fingerprint(g: dict) -> str:
    raw = "|".join([g["category"], g["priority"], g["text"]] + [s["text"] for s in g["steps"]])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def similarity(a: str, b: str) -> float:
    """How close two goals are, whatever their deadline."""
    a, b = (re.sub(r"\b(entro il|by)\s*(?=$|[).,])", "", DATE_RE.sub("", x).lower()).strip() for x in (a, b))
    return difflib.SequenceMatcher(None, a, b).ratio()


def match(parsed: list[dict], existing: list[dict]) -> tuple[dict, list[dict], list[dict]]:
    """Pairs the goals of the note with the stored ones (same category first, then any).

    Returns ({note key: stored goal}, new note goals, stored goals that are gone)."""
    pairs = {}
    free = {e["id"]: e for e in existing}
    # exact text first
    for g in parsed:
        for e in list(free.values()):
            if e["text"] == g["text"]:
                pairs[g["key"]] = e
                del free[e["id"]]
                break
    # then the most similar, above a threshold
    cands = []
    for g in parsed:
        if g["key"] in pairs:
            continue
        for e in free.values():
            s = similarity(g["text"], e["text"])
            if e.get("category") == g["category"]:
                s += 0.1
            cands.append((s, g["key"], e["id"]))
    for s, gk, eid in sorted(cands, reverse=True):
        if s < 0.62 or gk in pairs or eid not in free:
            continue
        pairs[gk] = free.pop(eid)
    new = [g for g in parsed if g["key"] not in pairs]
    return pairs, new, list(free.values())
