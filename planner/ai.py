"""What the AI is asked (through llm.ask), only when the user starts it, with deterministic fallbacks:

- estimate_goals: type, value, hours, weekly maximum, metric, steps, dependencies of the goals of the note (at the
  import, and when the user fixes a goal that was not measurable or time-bound)
- suggest: another wording for a goal of "To fix"
- estimate_hours: the hours still needed by a goal
- link_todo: the goal and the hours of a todo ("Elabora")

The plan of the season costs nothing: it is the algorithm of planner/season.py.
"""
import math
import re
from concurrent.futures import ThreadPoolExecutor

from . import llm, config, db, goals as GO, notes, progression as P, season as SP

ESTIMATE_SYSTEM = """You set up the goals of a personal goal planner with an RPG progression system.
Write names, steps and suggestions in the same language as the goals' text (English goals: English; Italian goals: Italian).
Answer only with the requested JSON, one item for each goal asked.

- name: a short display name (max 40 characters), e.g. "Certificazione entro giugno" or "10k sotto 50 minuti".
- type:
  "planned": hours of focused work move it (an exam, a certification, studying, building software, a job search)
  "tracked": a number that changes over time and is measured now and then, with no tasks (a body measure, a race
     time, the longest distance, net worth, dates gone on, haircuts tried)
  "challenge": the same thing for a number of days, weeks or months IN A ROW, or a routine of a fixed length (30 days
     of a routine, 3 months under a spending limit, 3 months of boxing, a weekly running volume kept for weeks)
  "checklist": one or a few things to do, with no real hours of work (a trip, a medical visit, an appointment)
- complexity: 1 low, 2 medium, 3 high: how much work and time the goal needs. Calibration: finishing a degree or
  passing a professional certification 3; saving +50% of net worth in a year 2; cutting 3 minutes from a 5k time 2;
  preparing a CV and interview stories 2; booking a medical visit or keeping a 30-day routine 1.
- stats: the stats the goal trains (0, 1 or 2; two means half each). Defaults by category: Career and Knowledge INT;
  Palestra/Gym FOR; Corsa/Running AGI; Looksmaxxing and Vita sociale CAR; Experiences and Hobbies SPI; Finances none
  (empty list: level XP only). Exceptions: a SWE job and a software app INT only; interview preparation INT+CAR; a
  software project for an instrument and learning a foreign language INT+SPI; boxing and muay thai FOR+AGI;
  climbing AGI.
- gold: true only for the net-worth goal (the money the user has).
- skip: a short reason when the line only points to another goal of the note (e.g. "vedi Vita sociale"), else null.
- deadline: ISO date the goal must be reached by, when the text gives one: the date of the goal itself, not a later
  hard limit (for a window like "maggio-giugno 2027", its end). Null when the text gives none: never invent it.
- measurable: true when anyone could tell if the goal is reached: a number, or a clear result (graduate, sign a job,
  pass an exam, book a visit, finish a book, take a trip). False when the target is still to be defined
  ("da definire", "...") or the text is only an activity (practice, study, improve).
- ask_unit: for a tracked goal whose current and target values are left blank in the text ("... cm → ... cm"), the
  unit of the two numbers to ask the user; otherwise null.
- suggestions: when measurable is false or deadline is null (and the type is not challenge): two different rewritings
  of the goal, each one measurable, with a deadline written dd/mm/yyyy inside the season and a realistic target; if
  ask_unit is set leave the numbers out of them. Otherwise an empty list. All the other fields describe the goal as
  the first suggestion puts it.
- hours (planned only, else null): hours of focused work the whole goal needs from now on, lean, with no buffers or
  safety margins. AI estimates usually come out 3-5 times too high. Calibration for this user (a software developer):
  AWS Solutions Architect Associate 40-60; learning Blind 75 with spaced repetition 40; reading a 500-page technical
  book with notes 25; writing a thesis chapter 15-25; updating CV and LinkedIn 4; a small web app MVP 30-50.
- week_max (planned only, else null): the most hours a week worth spending on it: spaced practice (problems, a
  language, an instrument) 2-5, steady study 6-10, a project or a thesis 10-20.
- metric (tracked only, else null): start (the value now; null if the text does not say it; 0 when counting from
  nothing), target, unit (short), fmt: "n" number, "eur" money in euro, "time" seconds (22 min = 1320).
- cadence (tracked only, else null): how often to measure: "month", or "week" for things that move every week.
- challenge (challenge only, else null): unit day | week | month; count: how many in a row ("3 mesi di yoga":
  week 13; "sotto 550 euro per 3 mesi di fila": month 3); hours_week: hours of training a week, 0 if it takes none.
- steps (checklist only, and only if the note lists no steps under the goal; otherwise empty): 1 to 6 short steps.
- depends_on: keys of the goals that must be finished before this one can start, only when the text says it
  ("(dipende da 1-5)" = the goals n=1 to n=5 of the same category); otherwise empty.
"""

_N = {"type": ["number", "null"]}
_S = {"type": ["string", "null"]}


def _obj(props: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def _or_null(x: dict) -> dict:
    return {"anyOf": [{"type": "null"}, x]}


ESTIMATE_SCHEMA = _obj({"goals": {"type": "array", "items": _obj({
    "key": {"type": "string"}, "name": {"type": "string"}, "type": {"type": "string", "enum": list(GO.TYPES)},
    "complexity": {"type": "integer", "enum": [1, 2, 3]},
    "stats": {"type": "array", "items": {"type": "string", "enum": list(P.STATS)}, "maxItems": 2},
    "gold": {"type": "boolean"}, "skip": _S, "deadline": _S, "measurable": {"type": "boolean"}, "ask_unit": _S,
    "suggestions": {"type": "array", "items": {"type": "string"}},
    "hours": _N, "week_max": _N,
    "metric": _or_null(_obj({"start": _N, "target": {"type": "number"}, "unit": {"type": "string"},
                             "fmt": {"type": "string", "enum": ["n", "eur", "time"]}})),
    "cadence": _or_null({"type": "string", "enum": ["week", "month"]}),
    "challenge": _or_null(_obj({"unit": {"type": "string", "enum": ["day", "week", "month"]},
                                "count": {"type": "integer"}, "hours_week": {"type": "number"}})),
    "steps": {"type": "array", "items": {"type": "string"}},
    "depends_on": {"type": "array", "items": {"type": "string"}}})}})


def _short_name(text: str) -> str:
    t = re.split(r"[(:,]", text)[0].strip()
    t = re.sub(r"\s+(entro il|by) .*$", "", t)
    return (t[:40].rsplit(" ", 1)[0] + "…") if len(t) > 42 else t


def _num(x, lo: float, hi: float):
    return round(min(hi, max(lo, float(x))), 2) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


# ---------------------------------------------------------------- without AI

CHALLENGE_RE = re.compile(r"(\d+)\s+(giorn|settiman|mes|day|week|month)\w*(?=.*(?:di fila|consecutiv|in a row|straight))"
                          r"|(?:per|for|fare)\s+(\d+)\s+(giorn|settiman|mes|day|week|month)", re.I)
CHECK_RE = re.compile(r"\b(viaggio|trip|travel|visita|visit|appuntamento|appointment|prenota\w*|book an?)\b", re.I)
UNITS = {"giorn": "day", "day": "day", "settiman": "week", "week": "week", "mes": "month", "month": "month"}


def heuristic(g: dict) -> dict:
    """Used when Claude is not reachable: neutral values the user can change later."""
    text = notes.DATE_RE.sub("", g["text"])
    low = text.lower()
    gold = g["category"].lower() == "finances" and ("patrimonio" in low or "net worth" in low)
    metric = chal = None
    m = CHALLENGE_RE.search(text)
    nums = [float(a.replace(",", ".")) * (1000 if k else 1) for a, k in re.findall(r"(\d+(?:[.,]\d+)?)\s*(k\b)?", low)]
    if gold and nums:
        kind, metric = "tracked", {"start": None, "target": nums[0], "unit": "€", "fmt": "eur"}
    elif m:
        kind = "challenge"
        chal = {"unit": UNITS[(m.group(2) or m.group(4)).lower()], "count": int(m.group(1) or m.group(3)), "hours_week": 2}
    elif CHECK_RE.search(text):
        kind = "checklist"
    else:
        kind = "tracked" if "→" in text else "planned"
    return {"key": g["key"], "name": _short_name(g["text"]), "type": kind, "complexity": 2,
            "stats": list(P.default_shares(g["category"])), "gold": gold,
            "skip": "points to another goal" if "(vedi " in low else None, "deadline": g.get("deadline"),
            "measurable": not g.get("tbd"), "ask_unit": "cm" if kind == "tracked" and " cm" in low and not nums else None,
            "suggestions": [], "hours": 20, "week_max": 6, "metric": metric, "cadence": "month", "challenge": chal,
            "steps": [], "depends_on": []}


# ---------------------------------------------------------------- the estimate

def estimate_goals(gs: list[dict], year: int, others: list[dict] = (), fixed: bool = False) -> tuple[dict, str | None]:
    """{key: goal columns} for goals shaped as notes.parse gives them, and a warning if the AI did not answer.
    others: all the goals of the season, for the dependencies. fixed: the goals were corrected by the user: their
    type (g["type"]) and text are final, they always come out active."""
    if not gs:
        return {}, None
    chunks, cur = [], []        # whole categories together, at most ~12 goals a call, in parallel
    for cat in dict.fromkeys(g["category"] for g in gs):
        part = [g for g in gs if g["category"] == cat]
        if cur and len(cur) + len(part) > 12:
            chunks.append(cur)
            cur = []
        cur += part
    chunks.append(cur)
    with ThreadPoolExecutor(max_workers=4) as ex:
        outs = list(ex.map(lambda c: _estimate(c, year, list(others) or gs, fixed), chunks))
    warns = [w for _, w in outs if w]
    return {k: v for r, _ in outs for k, v in r.items()}, "; ".join(dict.fromkeys(warns)) or None


def from_stored(g: dict, year: int, keys: set) -> dict:
    """A corrected goal from the estimate kept since the import (g["est"]), without asking the AI again."""
    e = dict(g["est"])
    m = e.get("metric")
    nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", notes.DATE_RE.sub("", g["text"]))]
    if m and m.get("fmt") == "n" and not g.get("metric") and nums and m["target"] not in nums:
        e["metric"] = dict(m, target=nums[-1])
    return columns(e, g, year, keys, True)


def _estimate(gs: list[dict], year: int, others: list[dict], fixed: bool) -> tuple[dict, str | None]:
    n: dict[str, int] = {}
    for g in others:
        n[g["category"]] = n.get(g["category"], 0) + 1
        g["n"] = n[g["category"]]
    number = {g["key"]: g["n"] for g in others}
    mine = {g["key"] for g in gs}
    lines = [f"- key={g['key']} | category={g['category']} | n={number.get(g['key'], '-')} | {g['priority']} | {g['text']}"
             + (f" | type={g['type']}" if fixed else "") + "".join(f"\n    - {s['text']}" for s in g.get("steps") or [])
             for g in gs]
    rest = [f"- key={g['key']} | {g['category']} | n={g['n']} | {g['text'][:80]}" for g in others if g["key"] not in mine]
    ctx = {g["category"]: g["context"] for g in gs if g.get("context")}
    prompt = (f"Today is {config.today().isoformat()}. The season ends on {SP.season_end(year).isoformat()}.\nGoals:\n"
              + "\n".join(lines)
              + "".join(f"\nNotes of the category {c} (e.g. the starting situation, for the metric start):\n"
                        + "\n".join(f"  {x}" for x in xs) for c, xs in ctx.items())
              + ("\n\nOther goals of the season (do not return them, only for depends_on):\n" + "\n".join(rest) if rest else "")
              + ("\n\nThe user has already corrected these goals: keep the type given for each one and fill the fields "
                 "of that type." if fixed else ""))
    keys = {g["key"] for g in others}
    got, why = {}, None
    try:
        out = llm.ask(ESTIMATE_SYSTEM, prompt, ESTIMATE_SCHEMA)
        got = {e["key"]: e for e in out.get("goals") or [] if isinstance(e, dict) and e.get("key")}
        missing = sum(1 for g in gs if g["key"] not in got)
        why = f"{missing} goals estimated without AI" if missing else None
    except llm.AIError as e:
        why = f"AI not available: {e}"
    out = {}
    for g in gs:
        if g["key"] in got:
            out[g["key"]] = columns(got[g["key"]], g, year, keys, fixed)
        elif g.get("est"):
            out[g["key"]] = from_stored(g, year, keys)
        else:
            out[g["key"]] = dict(columns(heuristic(g), g, year, keys, fixed), guess=True)
    return out, why


def columns(e: dict, g: dict, year: int, keys: set, fixed: bool = False) -> dict:
    """The columns of the goal from an answer, checked: a goal that is not measurable or not time-bound is "to fix".
    Besides the columns: skip, and guess when the AI did not answer."""
    kind = g["type"] if fixed else e.get("type") if e.get("type") in GO.TYPES else "planned"
    stats = [s for s in e.get("stats") or [] if s in P.STATS][:2]
    end = SP.season_end(year).isoformat()
    ds = g.get("dates") or []
    dl = GO.iso(GO.day(e.get("deadline")))
    if ds and dl not in ds:
        dl = max(ds)
    if fixed and not ds:
        dl = None
    out = {"name": (str(e.get("name") or "").strip() or _short_name(g["text"]))[:60], "gtype": kind,
           "complexity": min(3, max(1, int(e.get("complexity") or 2))), "shares": {s: 1.0 / len(stats) for s in stats},
           "hours": None, "week_max": None, "metric": None, "cadence": None, "chal": None,
           "deps": [d for d in e.get("depends_on") or [] if d in keys and d != g["key"]], "skip": e.get("skip") or None}
    steps = [{"text": s["text"][:200], "date": s.get("date"), "done_at": None} for s in g.get("steps") or []]
    measurable = fixed or (bool(e.get("measurable", True)) and not (kind != "checklist" and g.get("tbd")))
    ask = None
    if kind == "planned":
        out["hours"] = float(math.ceil(_num(e.get("hours"), 0.5, 1000) or 20))
        out["week_max"] = _num(e.get("week_max"), 0.5, 60) or 6.0
    elif kind == "tracked":
        out["cadence"] = e.get("cadence") if e.get("cadence") in ("week", "month") else "month"
        out["metric"] = _metric(g.get("metric") or e.get("metric"))
        if fixed and not out["metric"]:
            nums = re.findall(r"\d+(?:[.,]\d+)?", notes.DATE_RE.sub("", g["text"]))
            out["metric"] = {"start": None, "target": float(nums[-1].replace(",", ".")) if nums else 1.0, "unit": "", "fmt": "n"}
        if not out["metric"] or not measurable:
            measurable, ask = False, str(e.get("ask_unit") or (e.get("metric") or {}).get("unit") or "")[:12] or None
            out["metric"] = out["metric"] if fixed else None
    elif kind == "challenge":
        c = e.get("challenge") or (heuristic(g).get("challenge")) or {}
        out["chal"] = {"unit": c.get("unit") if c.get("unit") in ("day", "week", "month") else "day",
                       "count": max(1, min(400, int(c.get("count") or 30))),
                       "hours": _num(c.get("hours_week"), 0, 40) or 0.0, "lost": []}
        dl = dl or end
    if kind == "checklist":
        texts = [str(x).strip() for x in e.get("steps") or [] if str(x).strip()]
        out["checks"] = steps or [{"text": x[:200], "date": None, "done_at": None} for x in texts] \
            or [{"text": out["name"], "date": None, "done_at": None}]
    else:
        out["checks"] = [s for s in steps if s["date"] or (kind == "planned" and not s["text"].upper().startswith("BONUS"))]
    out["deadline"] = dl
    out["gold"] = 1 if e.get("gold") and out["metric"] else 0
    miss = ([] if measurable else ["measurable"]) + ([] if dl else ["time"])
    out["state"], out["fix"] = "active", None
    if miss and not fixed:
        sugs = [str(x).strip()[:400] for x in e.get("suggestions") or [] if str(x).strip()] or [fallback_text(g, year)]
        out["state"] = "fix"
        out["fix"] = {"miss": miss, "sugs": sugs, "n": 0, "text": sugs[0], "unit": ask, "start": None, "target": None,
                      "est": e}
    return out


def _metric(m) -> dict | None:
    if not isinstance(m, dict):
        return None
    try:
        out = {"start": None if m.get("start") is None else float(m["start"]), "target": float(m["target"]),
               "unit": str(m.get("unit") or "")[:20], "fmt": m.get("fmt") if m.get("fmt") in ("n", "eur", "time") else "n"}
    except (TypeError, ValueError, KeyError):
        return None
    return None if out["start"] == out["target"] else out


def fallback_text(g: dict, year: int) -> str:
    """The text with a deadline, when there is no suggestion."""
    t = g["text"] if len(g["text"]) < 160 else _short_name(g["text"])
    return t if notes.dates(t) else f"{t} — {SP.season_end(year):%d/%m/%Y}"


# ---------------------------------------------------------------- the other questions

def suggest(g: dict, year: int, seen: list[str]) -> str:
    """Another wording of a goal of "To fix". Raises llm.AIError."""
    out = llm.ask("You rewrite personal goals so that they are measurable and time-bound: a number or a clear result, "
                     "and a deadline written dd/mm/yyyy. One sentence, in the language of the goal, close to what the user "
                     "meant, with a realistic target. Answer only with the requested JSON.",
                     f"Today is {config.today().isoformat()}; the season ends on {SP.season_end(year).isoformat()}.\n"
                     f"Goal ({g['category']}): {g['text']}\n"
                     + ("Leave the current and target numbers out: the user types them in two fields.\n"
                        if (g.get("fix") or {}).get("unit") else "")
                     + "Already proposed, give a different one:\n" + "\n".join(f"- {s}" for s in seen),
                     _obj({"text": {"type": "string"}}), timeout=120)
    text = str(out.get("text") or "").strip()[:400]
    if not text:
        raise llm.AIError("no suggestion")
    return text


def estimate_hours(g: dict) -> int:
    """The hours of focused work still needed. Raises llm.AIError."""
    done = db.q("SELECT text, COALESCE(worked,hours,0) h FROM tasks WHERE goal_id=? AND done_at IS NOT NULL AND source<>'plan' "
                "ORDER BY done_at DESC LIMIT 20", (g["id"],))
    out = llm.ask("You estimate the focused work still needed by a personal goal: lean, with no buffers. Answer only with "
                     "the requested JSON.",
                     f"Today is {config.today().isoformat()}.\nGoal: {g.get('fixed_text') or g['text']}\n"
                     + "".join(f"- {s['text']}\n" for s in g.get("steps") or [])
                     + f"Deadline: {g.get('deadline')}. Estimated so far: {g.get('hours')} h. Worked: {GO.used_hours(g['id'])} h, "
                     "and the user says it is not finished yet.\n"
                     + ("Work done:\n" + "\n".join(f"- {t['text']} ({t['h']:g} h)" for t in done) + "\n" if done else "")
                     + "hours: how many more hours it needs.", _obj({"hours": {"type": "number"}}), timeout=120)
    return max(1, math.floor((_num(out.get("hours"), 0.5, 500) or 5) + 0.5))


def link_todo(text: str, gs: list[dict]) -> dict:
    """The planned goal a todo moves forward, with its hours; goal_id None if it belongs to none."""
    lst = "\n".join(f"- id={g['id']} | {g['category']} | {g['name']} | {(g.get('fixed_text') or g['text'])[:120]}" for g in gs)
    out = llm.ask("You link a todo to the goal it moves forward. Answer only with the requested JSON.",
                     f"Goals:\n{lst}\n\nTodo: {text}\n\ngoal_id: the goal this todo moves forward, null if none (an errand "
                     "unrelated to the goals). hours: hours of focused work the todo takes.",
                     _obj({"goal_id": _S, "hours": {"type": "number"}}), timeout=120)
    ok = out.get("goal_id") in {g["id"] for g in gs}
    return {"goal_id": out["goal_id"] if ok else None, "hours": max(1, math.floor((_num(out.get("hours"), 0.5, 100) or 1) + 0.5))}


# ---------------------------------------------------------------- the check of "To fix"

def problem(g: dict, text: str, kind: str, start, target) -> str | None:
    """Why a corrected goal still cannot join the season (shown next to it), or None."""
    f = g.get("fix") or {}
    ask = bool(f.get("unit")) and kind == "tracked"
    if not text.strip():
        return "The goal is empty"
    if ask and (not isinstance(start, (int, float)) or not isinstance(target, (int, float)) or target <= 0):
        return "Enter the current and target values"
    if ask and start == target:
        return "Current and target are the same"
    ds = notes.dates(text)
    if not ds and kind != "challenge":
        return "Deadline missing"
    if ds and max(ds) <= config.today().isoformat():
        return "The deadline has passed"
    bare = notes.DATE_RE.sub("", text)
    if not ask and kind != "checklist" and not re.search(r"\d", bare) and \
            ("measurable" in (f.get("miss") or []) or kind in ("tracked", "challenge")):
        return "Measure missing"
    return None
