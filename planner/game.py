"""The game state from the database: goals with their progress, status, the plan of the season and the views of the
app. The plan is the algorithm of planner/season.py run on the goals as they are now. The user's actions on goals and
tasks are in planner/actions.py."""
import calendar
import math
from datetime import date, timedelta

from . import config, db, goals as GO, notes, progression as P, season as SP
from .goals import closed, deadline

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
monday = SP.monday
parse_day = GO.day


def now_iso() -> str:
    return config.now().replace(microsecond=0).isoformat()


def season() -> int | None:
    return db.kv_get("season")


def log(kind: str, text: str) -> None:
    db.insert("log", {"at": now_iso(), "kind": kind, "text": text})


def stat_label(g: dict, pct: bool = False) -> str:
    """"INT+CHA"; with pct, uneven shares say how much: "STR 70% · CHA 30%"."""
    sh = P.clean_shares(g.get("shares"))
    if pct and len(set(sh.values())) > 1:
        t = sum(sh.values())
        return " · ".join(f"{P.KEY[s]} {round(100 * f / t)}%" for s, f in sorted(sh.items(), key=lambda x: -x[1]))
    return "+".join(P.KEY[s] for s in sh) or "Level only"


# ---------------------------------------------------------------- goals

def goals(state: str | None = "active") -> list[dict]:
    """The goals in the season (completed and failed ones included); "fix": those waiting in To fix; None: all."""
    s = season()
    if s is None:
        return []
    gs = db.q("SELECT * FROM goals WHERE season=? AND removed_at IS NULL ORDER BY position", (s,))
    return [g for g in gs if state is None or (g.get("state") or "active") == state]


def goal(goal_id: str) -> dict | None:
    return db.get("goals", goal_id) if goal_id else None


def need(goal_id: str) -> dict:
    g = goal(goal_id)
    if not g or g.get("removed_at"):
        raise KeyError("obiettivo non trovato")
    return g


def model(gs: list[dict] | None = None) -> tuple[dict, dict]:
    gs = goals() if gs is None else gs
    inputs = {g["id"]: GO.progress(g) for g in gs}
    return P.compute(list(inputs.values())), inputs


def gold() -> dict | None:
    g = next((g for g in goals() if g.get("gold") and g.get("gtype") == "tracked"), None)
    if not g:
        return None
    m, cur = GO.metric_state(g)
    return {"goal_id": g["id"], "value": cur, "target": m.get("target") if m else None, "name": g["name"]}


def status() -> dict:
    gs = goals()
    M, _ = model(gs)
    stats = []
    for s in P.STATS:
        st = M["stats"][s]
        stats.append({"id": s, "key": st["key"], "name": st["name"], "v": st["v"], "cap": st["cap"],
                      "xp": round(st["xp"], 1), "max": st["max"], "has_goals": st["max"] > 0})
    return {"name": config.PLAYER_NAME, "season": season(), "level": M["level"], "lmax": M["lmax"],
            "tot": round(M["tot"], 1), "tot_max": M["tot_max"], "per": M["per"], "in_level": M["in_level"],
            "stats": stats, "cls": M["cls"], "gold": gold(), "goals": len(gs),
            "completed": sum(1 for g in gs if g.get("completed_at"))}


# ---------------------------------------------------------------- the plan

def difficulty() -> str | None:
    return db.kv_get("difficulty")


def season_end() -> date:
    return SP.season_end(season() or config.today().year)


def paused(g: dict) -> str | None:
    """"deadline" or "hours": the goal waits for a decision and gets no work meanwhile."""
    if closed(g):
        return None
    dl = deadline(g)
    if dl and dl < config.today():
        seen = parse_day((g.get("sync") or {}).get("seen")) if g.get("source") else None
        if seen and seen <= dl:     # the other app has no data up to the deadline yet: the goal may be reached already
            return None
        return "deadline"
    if (g.get("gtype") or "planned") == "planned" and (g.get("hours") or 0) > 0 and GO.left_hours(g) <= 0:
        return "hours"
    return None


def pack_input(g: dict) -> dict | None:
    if closed(g):
        return None
    today = config.today()
    t = g.get("gtype") or "planned"
    # the dates the user chose count more than the goals it depends on; an end already passed is no longer a plan
    end_by = parse_day(g.get("end_by")) if t == "planned" else None
    end_by = end_by if end_by and end_by >= today else None
    free = g.get("pulled") or end_by or (t != "planned" and g.get("not_before"))
    base = {"id": g["id"], "priority": g["priority"], "position": g["position"] or 0, "deadline": deadline(g),
            "deps": [] if free else g.get("deps") or [], "end_by": end_by, "pulled": bool(g.get("pulled")),
            "not_before": None if g.get("pulled") else parse_day(g.get("not_before"))}
    if t == "challenge":
        c = GO.challenge(g, today)
        days = {"day": 1, "week": 7, "month": 30.5}[c["unit"]] * (c["count"] - c["streak"])
        return dict(base, kind="habit", hours=float((g.get("chal") or {}).get("hours", 1) or 0), started=bool(c["first"]),
                    weeks=max(1, round(days / 7)), chal=c)
    if t != "planned" or paused(g):
        return dict(base, kind="fixed", until=max(deadline(g) or season_end(), today))
    return dict(base, kind="work", left=GO.left_hours(g), week_max=g.get("week_max"))


def _inputs(change: dict | None = None) -> tuple[dict, dict]:
    gs = {g["id"]: dict(g, **(change or {}).get(g["id"], {})) for g in goals()}
    by_id = {x["id"]: x for x in map(pack_input, gs.values()) if x}
    for x in by_id.values():
        x["deps"] = [d for d in x["deps"] if d in by_id]
    return by_id, gs


def _worked(by_id: dict, wk: date) -> dict:
    return {gid: GO.week_hours(gid, wk) for gid, x in by_id.items() if x["kind"] == "work"}


def _at_start(by_id: dict, worked: dict) -> dict:
    """The goals as they were when the week started."""
    return {gid: dict(x, left=x["left"] + worked[gid]) if gid in worked else x for gid, x in by_id.items()}


def _pack(by_id: dict, start: date, mode_id: str | None = None, first: dict | None = None) -> dict:
    return SP.pack(list(by_id.values()), mode_id or difficulty() or "hunter", start, season_end() + timedelta(days=366), first)


def week_plan(fresh: tuple = (), anew: bool = False) -> dict:
    """The whole hours each goal gets this week: decided when the week starts and kept until it ends, whatever is done
    or not done day by day. A goal that joins in the middle of the week gets a part of its hours; fresh: goals whose
    plan was changed by the user; anew: all the goals again, from today."""
    today = config.today()
    wk = monday(today)
    cur = db.kv_get("week_plan") or {}
    if cur.get("week") != wk.isoformat():
        cur = {}
    by_id, gs = _inputs()
    new = set() if not cur else (set(fresh) | (set(gs) - set(cur["seen"]))) & set(by_id)
    if cur and not new and not anew:
        return cur
    worked = _worked(by_id, wk)
    h = dict(cur.get("h") or {})
    if not cur or anew:
        # the season may have started in the middle of this week
        born = parse_day((db.get("seasons", season(), "year") or {}).get("started_at")) or wk
        a = today if anew else min(today, max(wk, born))
        start = by_id if anew else _at_start(by_id, worked)
        row = _pack(start, a)["weeks"].get(wk.isoformat(), {})
        h = {gid: math.ceil(worked[gid] if anew else 0) + SP.whole(row.get(gid, 0), start[gid]["left"]) for gid in worked}
    else:
        start = _at_start(by_id, worked)
        row = _pack(start, wk)["weeks"].get(wk.isoformat(), {})
        mode_id = difficulty() or "hunter"
        days = [wk + timedelta(days=i) for i in range(7)]
        rest = SP.MODES.get(mode_id, SP.MODES["hunter"])["rest"]
        part = sum(1 for d in days if d >= today and d.weekday() not in rest) / (7 - len(rest))
        now = _pack(by_id, today)["weeks"].get(wk.isoformat(), {}) if any(by_id[x].get("end_by") for x in new) else {}
        for gid in new & set(worked):
            x = SP.whole(row.get(gid, 0), start[gid]["left"])
            if by_id[gid]["end_by"]:        # placed by the user: its part from today on
                x = math.ceil(worked[gid]) + SP.whole(now.get(gid, 0), by_id[gid]["left"])
            elif not h.get(gid):
                x = math.ceil(worked[gid]) + math.floor(x * part + 0.5)
                if start[gid]["pulled"]:
                    x = max(x, math.ceil(worked[gid]) + 1)
            h[gid] = x
    cur = {"week": wk.isoformat(), "h": {gid: x for gid, x in h.items() if x > 0}, "seen": sorted(set(gs) | set(cur.get("seen") or []))}
    db.kv_set("week_plan", cur)
    return cur


def plan(mode_id: str | None = None, change: dict | None = None) -> dict:
    """The season as it looks now. change: {goal id: fields} to try something before saving it.
    info: {goal: {start, end, deadline, slack, crit, late, kind}} for every open goal."""
    if season() is None:
        return {"weeks": {}, "finish": {}, "began": {}, "info": {}}
    today, wk = config.today(), monday(config.today())
    by_id, gs = _inputs(change)
    if mode_id:         # another difficulty: what it would do from today on
        res = _pack(by_id, today, mode_id)
    else:
        week, worked = week_plan(), _worked(by_id, wk)
        first = {gid: max(week["h"].get(gid, 0), h) for gid, h in worked.items()}
        res = _pack(_at_start(by_id, worked), wk, first=first)
    info: dict[str, dict] = {}

    def look(gid: str, seen: tuple = ()) -> dict:
        if gid in info:
            return info[gid]
        x, g = by_id[gid], gs[gid]
        dl = x["deadline"]
        ends = [look(d, seen + (gid,))["end"] for d in x["deps"] if d not in seen and d != gid]
        wait = max((e + timedelta(days=1) for e in ends if e), default=None)
        if x["kind"] == "fixed":
            end = dl or season_end()
            start = min(x["not_before"] or max(GO.began(g), wait or date.min), end)
        elif x["kind"] == "habit":
            c = x["chal"]
            if c["first"]:
                start, end = c["first"], c["end"]
            else:
                start = max(x["not_before"], today) if x["not_before"] else max(d for d in (res["began"].get(gid), wait, today) if d)
                first = GO.period(start, c["unit"])
                end = GO.last_day(GO.step(first, c["unit"], c["count"] - 1), c["unit"])
                if c["total"] and g.get("source"):      # the months still without data can count too
                    start, end = min(start, c["end"]), c["end"]
        else:
            f = db.q1("SELECT MIN(done_at) a FROM tasks WHERE goal_id=? AND done_at IS NOT NULL", (gid,))["a"]
            b = res["began"].get(gid)
            start, end = parse_day(f) or (b and max(b, today)), res["finish"].get(gid)
        info[gid] = {"start": start, "end": end, "deadline": dl, "kind": x["kind"], "crit": False,
                     "slack": (dl - end).days if dl and end else None,
                     "late": bool(dl and x["kind"] != "fixed" and (end is None or end > dl))}
        return info[gid]

    for gid in by_id:
        look(gid)
    for gid, x in by_id.items():
        for d in x["deps"]:
            a, b = info[d], info[gid]
            if a["end"] and b["start"] and b["kind"] != "fixed":    # a goal without work of its own can wait
                gap = (b["start"] - a["end"]).days - 1
                a["slack"] = gap if a["slack"] is None else min(a["slack"], gap)
                if gap <= 0:
                    a["crit"] = b["crit"] = True
    return {**res, "info": info}


def p1_by(mode_id: str) -> str | None:
    pl = plan(mode_id)
    ends = [i["end"] for g in goals() if g["priority"] == "P1" and (i := pl["info"].get(g["id"])) and i["kind"] == "work"]
    return max(ends).isoformat() if ends and all(ends) else None


def _order(gs: list[dict], pl: dict) -> list[str]:
    work = [g for g in gs if pl["info"].get(g["id"], {}).get("kind") == "work"]
    return [g["id"] for g in sorted(work, key=lambda g: (SP.PRIO.get(g["priority"], 3), g.get("deadline") or "9",
                                                         g["position"] or 0))]


def replan(fresh: tuple = (), anew: bool = False) -> None:
    """Makes the tasks of the running week match its hours (week_plan): what was not done moves to today, a task done
    in part leaves the rest to the next day, and nothing disappears before the week ends."""
    if season() is None:
        return
    with db.tx():
        today = config.today()
        wk, ds = monday(today), today.isoformat()
        same = (db.kv_get("week_plan") or {}).get("week") == wk.isoformat() and not anew
        week = week_plan(fresh, anew)
        by_id, gs = _inputs()
        order = [x for x in _order(list(gs.values()), {"info": by_id})]
        todo = {gid: min(math.ceil(max(0, week["h"].get(gid, 0) - GO.week_hours(gid, wk)) - SP.EPS), math.ceil(by_id[gid]["left"] - SP.EPS))
                for gid in order}
        if same:
            db.q("UPDATE tasks SET day=? WHERE source='plan' AND done_at IS NULL AND day<? AND day>=?", (ds, ds, wk.isoformat()))
        db.q("DELETE FROM tasks WHERE source='plan' AND done_at IS NULL" + (" AND day<?" if same else ""), (ds,) if same else ())
        for gid in fresh:       # its dates may have changed: new days for its hours
            db.q("DELETE FROM tasks WHERE source='plan' AND done_at IS NULL AND goal_id=?", (gid,))
        rows: dict[str, list] = {}
        for t in db.q("SELECT * FROM tasks WHERE source='plan' AND done_at IS NULL ORDER BY day, id"):
            mine = rows.setdefault(t["goal_id"], [])
            if t["goal_id"] not in todo or not t["hours"]:
                db.delete("tasks", t["id"])
            elif mine and mine[-1]["day"] == t["day"]:      # moved next to another one of the same goal
                mine[-1]["hours"] += t["hours"]
                db.delete("tasks", t["id"])
            else:
                mine.append(t)
        left = [today + timedelta(days=i) for i in range((SP.sunday(today) - today).days + 1)]
        new = {}
        for gid, n in todo.items():
            mine = rows.get(gid) or []
            extra = n - sum(t["hours"] for t in mine)
            for t in reversed(mine):        # less to do: the last days get lighter
                if extra < 0:
                    cut = min(t["hours"], -extra)
                    t["hours"] -= cut
                    extra += cut
            if extra > 0 and mine:          # more to do: the next day that has this goal, today if it is the only one
                next((t for t in mine if t["day"] > ds), mine[-1])["hours"] += extra
            elif extra > 0:
                new[gid] = extra
            for t in mine:
                if t["hours"] > 0:
                    db.update("tasks", t["id"], {"hours": t["hours"]})
                else:
                    db.delete("tasks", t["id"])
        worked = {t["goal_id"] for t in db.q("SELECT goal_id FROM tasks WHERE done_at LIKE ? AND goal_id IS NOT NULL", (ds + "%",))}
        for later in (False, True):         # a goal already worked on today goes on tomorrow
            part = {gid: h for gid, h in new.items() if (gid in worked and len(left) > 1) == later}
            placed = {gid: (by_id[gid]["not_before"], by_id[gid]["end_by"]) for gid in part if by_id[gid]["not_before"] or by_id[gid]["end_by"]}
            for t in SP.spread(part, order, difficulty() or "hunter", left[1:] if later else left, placed):
                db.insert("tasks", {"text": goal(t["goal_id"])["name"], "day": t["day"], "goal_id": t["goal_id"],
                                    "hours": t["hours"], "source": "plan", "created_at": now_iso(), "position": order.index(t["goal_id"])})
        for gid in order:
            db.q("UPDATE tasks SET text=? WHERE source='plan' AND done_at IS NULL AND goal_id=?", (gs[gid]["name"], gid))
        db.kv_set("planned_day", ds)


def ensure_day() -> None:
    """The first look of the day makes the plan of the day."""
    if season() is not None and db.kv_get("planned_day") != config.today().isoformat():
        replan()


def fmt_h(h: float) -> str:
    return f"{round(h, 1):g}"


def fmt_hm(h: float) -> str:
    """Hours as people say them: "45 min", "1 h 50", "5 h"."""
    m = 5 * round(h * 12)
    return f"{m} min" if 0 < m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def source_text(g: dict) -> str:
    """The running period of a goal read from another app: "6.7 / 20 km", "€400 / €600"."""
    s, y = g.get("source") or {}, g.get("sync") or {}
    if s.get("what") == "spend" and y.get("value") is not None:
        return f"€{y['value']:,.0f} / €{s['max']:,.0f}"
    if s.get("what") == "steps" and y.get("value") is not None:
        return f"{y['value']:,.0f} / {s['min']:,.0f} steps"
    if s.get("what") in ("gym", "diet") and y.get("value") is not None:
        return f"{fmt_h(y['value'])} / {fmt_h(s['min'])}" + (" workouts" if s["what"] == "gym" else "")
    return f"{fmt_h(y['value'])} / {fmt_h(s['min'])} km" if s.get("what") == "run_km" and y.get("value") is not None else ""


def milestones(weeks: list[str], pl: dict) -> list[dict]:
    """What every goal should reach by the end of each week: computed, never written."""
    today, out = config.today(), []
    this = monday(today).isoformat()
    gs = [g for g in goals() if not closed(g)]
    targets = week_plan()["h"]
    used = {g["id"]: GO.used_hours(g["id"]) for g in gs if g.get("gtype") == "planned"}
    cum, upto = dict(used), {}
    for w in sorted(pl["weeks"]):
        for gid, h in pl["weeks"][w].items():
            if gid in cum:
                cum[gid] += h
                upto[(gid, w)] = cum[gid]
    rows = {g["id"]: GO.tracked(g, today)["rows"] for g in gs if g.get("gtype") == "tracked"}
    ch = {g["id"]: GO.challenge(g, today) for g in gs if g.get("gtype") == "challenge"}

    def put(g, w, text, done, n="", check=None, step="", **more):
        out.append({**more, "id": f"{g['id']}:{w}:{n}", "goal_id": g["id"], "goal": g["name"], "week": w, "month": w[:7],
                    "text": text, "done": bool(done), "check": check, "step": step})

    kept = db.kv_get("week_log") or {}
    for w in weeks:
        a = date.fromisoformat(w)
        b = a + timedelta(days=6)
        if w < this and w in kept:
            out += _past_week(w, kept[w])
            continue
        for g in gs:
            t, gid = g.get("gtype"), g["id"]
            if t == "planned":
                h = targets.get(gid) if w == this else upto.get((gid, w))
                if h and (c := GO.counted(gid)):
                    if w == this:
                        put(g, w, *_week_steps(g, c, a, h), step=GO.next_step(g), target=h)
                    else:
                        n = min(c["of"], GO.in_steps(g, c, h))
                        put(g, w, f"{n} of {c['of']} steps", c["steps"] >= n)
                elif h and w == this:
                    got = GO.week_hours(gid, a)
                    put(g, w, f"{fmt_hm(got) if got else 0} / {h} h", got >= h - 0.05, step=GO.next_step(g), target=h)
                elif h:
                    put(g, w, f"{max(1, round(min(h, g['hours'] or h)))} of {fmt_h(g['hours'] or h)} h", used[gid] >= h - 0.05)
            elif t == "tracked":
                for r in rows[gid]:
                    if w <= r["day"] <= b.isoformat():
                        put(g, w, value_text(g, r["expected"]) if r["expected"] is not None else "First value",
                            r["state"] == "done", r["day"])
            elif t == "challenge":
                c, i = ch[gid], pl["info"].get(gid)
                if i and i["start"] and i["start"] <= b and i["end"] >= a:
                    # the periods that should be ticked by the end of the week
                    n, p = 0, GO.period(i["start"], c["unit"])
                    if c["total"]:      # the months that did not count do not move the others
                        n, p = c["streak"], GO.step(GO.period(i["end"], c["unit"]), c["unit"], c["streak"] - c["count"] + 1)
                    ends = None
                    while n < c["count"] and (e := GO.last_day(p, c["unit"]) if c["unit"] == "month" else p) <= b:
                        n, p, ends = n + 1, GO.step(p, c["unit"]), e
                    if n and (c["unit"] != "month" or (ends and ends >= a)):
                        km = source_text(g) if w == this else ""
                        put(g, w, f"{c['unit'].capitalize()} {n} of {c['count']}" + (f" · {km}" if km else ""), c["streak"] >= n, target=n)
            for k, s in enumerate(GO.checks(g)):
                if s.get("date") and w <= s["date"] <= b.isoformat():
                    put(g, w, s["text"], s.get("done_at"), f"c{k}", k)
    return out


def _week_steps(g: dict, c: dict, wk: date, hours: float) -> tuple[str, bool]:
    """The milestone of a week counted in steps: its text, and whether it was reached."""
    got, n = GO.steps_between(c, wk.isoformat(), (wk + timedelta(days=6)).isoformat()), GO.in_steps(g, c, hours)
    return f"{got} / {n} steps", got >= n


def keep_week() -> None:
    """The milestones of the running week are saved as they are now: next week the plan starts from its own Monday, and
    these could not be computed any more."""
    if season() is None:
        return
    wk = monday(config.today()).isoformat()
    log_ = db.kv_get("week_log") or {}
    now = milestones([wk], plan())
    if now != log_.get(wk):
        db.kv_set("week_log", {**log_, wk: now})


def _past_week(w: str, kept: list[dict]) -> list[dict]:
    """The milestones of a week that is over: the targets it had, and what is known today about how it went."""
    a, out = date.fromisoformat(w), []
    b = a + timedelta(days=6)
    for m in kept:
        g = goal(m["goal_id"])
        if not g or g.get("removed_at"):
            continue
        m, src = dict(m, goal=g["name"]), g.get("source") or {}
        if m["check"] is not None:
            m["done"] = m["done"] or any(s["text"] == m["text"] and s.get("done_at") for s in GO.checks(g))
            m["check"] = None       # ticked on its own day or in the goal, not in a week that is over
        elif g.get("gtype") == "planned" and m.get("target") and (c := GO.counted(g["id"])):
            m["text"], m["done"] = _week_steps(g, c, a, m["target"])
        elif g.get("gtype") == "planned" and m.get("target"):
            got = GO.week_hours(g["id"], a)
            m.update(text=f"{fmt_hm(got) if got else 0} / {m['target']} h", done=got >= m["target"] - 0.05)
        elif g.get("gtype") == "challenge" and m.get("target"):
            c = GO.challenge(g, config.today())
            km = ((g.get("sync") or {}).get("past") or {}).get(w)
            if src.get("what") == "run_km" and c["unit"] == "week" and km is not None:
                m["text"] = m["text"].split(" · ")[0] + f" · {fmt_h(km)} / {fmt_h(src['min'])} km"
                m["done"] = a in c["at"] or km >= src["min"]
            else:
                m["done"] = m["done"] or sum(1 for p in c["at"] if p <= b and p not in c["lost"]) >= m["target"]
        out.append(m)
    return out


def season_months() -> list[str]:
    """YYYY-MM from the season start to December of the season year."""
    s = season()
    if s is None:
        return []
    row = db.get("seasons", s, "year")
    start = parse_day((row or {}).get("started_at")) or date(s, 1, 1)
    first = min(start, date(s, 1, 1)).replace(day=1)
    out, y, m = [], first.year, first.month
    while (y, m) <= (s, 12):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def weeks_of_month(month: str) -> list[str]:
    """The Mondays that fall inside the month."""
    y, m = int(month[:4]), int(month[5:7])
    days = calendar.monthrange(y, m)[1]
    return [date(y, m, d).isoformat() for d in range(1, days + 1) if date(y, m, d).weekday() == 0]


# ---------------------------------------------------------------- what waits for the user

def notices(pl: dict | None = None) -> dict:
    """Decisions (counted until decided), alerts (counted until read), and the decision to show by itself: the first
    time a goal stops, then once a week."""
    today = config.today()
    pl = pl or plan()
    decisions, alerts = [], []
    for g in goals():
        if closed(g):
            continue
        t, gid = g.get("gtype"), g["id"]
        why, i = paused(g), pl["info"].get(gid)
        base = {"goal_id": gid, "name": g["name"], "type": t, "deadline": g.get("deadline")}
        if t == "planned":
            base.update(used=GO.used_hours(gid), hours=g.get("hours") or 0, left=GO.left_hours(g), week_max=g.get("week_max"))
            if c := GO.counted(gid):
                base["count_of"] = {"steps": c["steps"], "of": c["of"]}
        if why:
            at = g.get("deadline") if why == "deadline" else g.get("hours")
            decisions.append(dict(base, kind=why, key=f"{gid}:{why}:{at}"))
        if t == "challenge":
            c = GO.challenge(g, today)
            base.update(streak=c["streak"], count=c["count"], unit=c["unit"], total=c["total"])
            if GO.ready(g, c):
                decisions.append(dict(base, kind="reached", key=f"{gid}:reached"))
            elif c["missed"] and not why:
                decisions.append(dict(base, kind="missed", missed=[p.isoformat() for p in c["missed"]],
                                      key=f"{gid}:missed:{c['missed'][-1]}"))
        if t == "tracked":
            s = GO.tracked(g, today)
            if s["reached"] and not why:
                decisions.append(dict(base, kind="reached", value=value_text(g, s["current"]), key=f"{gid}:reached"))
            elif s["late"] and not why and not (g.get("sync") or {}).get("at"):
                alerts.append(dict(base, kind="late", due=s["due"]["day"], key=f"{gid}:late:{s['due']['day']}"))
        if i and i["late"] and not why:
            alerts.append(dict(base, kind="risk", expected=GO.iso(i["end"]), key=f"{gid}:risk:{g.get('deadline')}"))
    seen = set(db.kv_get("alerts_seen") or [])
    for a in alerts:
        a["fresh"] = a["key"] not in seen
    asked = db.kv_get("asked") or {}
    ask = next((d for d in decisions if d["kind"] in ("deadline", "hours") and
                (d["key"] not in asked or (today - (parse_day(asked[d["key"]]) or today)).days >= 7)), None)
    return {"decisions": decisions, "alerts": alerts, "count": len(decisions) + sum(a["fresh"] for a in alerts),
            "ask": ask}


def alerts_read() -> None:
    db.kv_set("alerts_seen", [a["key"] for a in notices()["alerts"]])


def asked(key: str) -> None:
    db.kv_set("asked", {**(db.kv_get("asked") or {}), key: config.today().isoformat()})


# ---------------------------------------------------------------- views

def task_view(t: dict, by_id: dict, inputs: dict) -> dict:
    g = by_id.get(t.get("goal_id")) or goal(t.get("goal_id"))
    h = t.get("worked") if t.get("worked") is not None else t.get("hours")
    v = {"id": t["id"], "kind": "plan" if t["source"] in ("plan", "auto") else "todo", "text": t["text"], "day": t["day"], "time": t.get("time"),
         "goal_id": t.get("goal_id"), "goal": g["name"] if g else "", "hours": h, "planned": t.get("hours"),
         "done": bool(t.get("done_at")), "xp": 0, "source": t.get("source"), "stats": stat_label(g) if g else "",
         "on": (t.get("done_at") or "")[:10], "step": GO.next_step(g) if g and t["source"] == "plan" and not t.get("done_at") else ""}
    if g and (c := GO.counted(g["id"])):
        plan_ = v["kind"] == "plan"
        v.update(hours=None, planned=None, by_steps=plan_, xp=int(t.get("xp") or 0) if v["done"] else 0)
        if plan_ and not v["done"]:
            v.update(_steps_ahead(g, c, t["day"], t.get("hours") or 0))
    elif g and (g.get("gtype") or "planned") == "planned":
        inp = inputs.get(g["id"]) or GO.progress(g)
        v.update(left=round(max(0.0, (g.get("hours") or 0) - inp["used"]), 2), rate=P.hour_rate(inp),
                 xp=int(t.get("xp") or 0) if v["done"] else P.work_xp(inp, t.get("hours") or 0))
    return v


def _steps_ahead(g: dict, c: dict, day: str, hours: float) -> dict:
    """What a day of the Leetcode tracker asks: the steps, their XP, the problems to repeat or the next new one."""
    from . import auto
    n = GO.in_steps(g, c, hours)
    today = config.today().isoformat()
    due = [x["title"] for x in c["due"] if x["day"] == day or (x["day"] < day == today)]
    new = (f"New: {c['next']}" if day == today else "New problems") if c["next"] and n > len(due) else ""
    return {"steps": n, "xp": auto.step_xp(g, c, n), "step": " · ".join(x for x in ("Review: " + ", ".join(due) if due else "", new) if x)}


def tasks_between(a: date, b: date) -> list[dict]:
    return db.q("SELECT * FROM tasks WHERE day>=? AND day<=? ORDER BY day, position, id", (a.isoformat(), b.isoformat()))


def _ask_tick(g: dict, c: dict, d: date) -> bool:
    """Whether Today asks for the tick: a day every day, a week on its Sunday, a month in the first week after it; a goal
    read from another app never, unless periods were missed."""
    if c["missed"]:
        return True
    if g.get("source"):
        return False
    return c["unit"] == "day" or (d.weekday() == 6 if c["unit"] == "week" else d.day <= 7)


def _goal_rows(d: date, pl: dict) -> list[dict]:
    """The rows of today that are not tasks: challenge ticks, check-ins and dated steps."""
    out, ds, soon = [], d.isoformat(), (d + timedelta(days=7)).isoformat()
    for g in goals():
        if closed(g) or paused(g) == "deadline":
            continue
        t, x = g.get("gtype"), P.goal_value(g)
        base = {"goal_id": g["id"], "text": g["name"], "goal": "", "stats": stat_label(g), "done": False, "xp": 0}
        if t == "challenge":
            c, i = GO.challenge(g, d), pl["info"].get(g["id"]) or {}
            due = c["due"]
            row = dict(base, kind="challenge", period=due.isoformat(), streak=c["streak"], count=c["count"],
                       unit=c["unit"], missed=[p.isoformat() for p in c["missed"]], xp=int(x / (1 + len(GO.checks(g))) / c["count"]))
            if due in c["at"]:
                if c["at"][due][:10] == ds and not g.get("source"):
                    out.append(dict(row, done=True))
            elif due >= GO.period(GO.began(g), c["unit"]) and not c["reached"] \
                    and (c["first"] or (i.get("start") and i["start"] <= d)) and _ask_tick(g, c, d):
                out.append(row)
        elif t == "tracked":
            s = GO.tracked(g, d)
            m = s["metric"] or g.get("metric") or {}
            row = dict(base, kind="value", unit=m.get("unit") or "", fmt=m.get("fmt") or "n", last=s["last"],
                       start=m.get("start"), target=m.get("target"), current=s["current"], max=x)
            mine = [v for v in s["measures"] if v["day"] == ds]
            if g.get("source") and (g.get("sync") or {}).get("at") and g["source"]["what"] != "weight":      # who weighs you if not you
                pass
            elif mine:
                out.append(dict(row, done=True, value=mine[-1]["value"]))
            elif (g.get("not_before") or "") <= ds and (s["due"] or (m.get("start") is None and not s["measures"])):
                out.append(dict(row, due=s["due"]["day"] if s["due"] else ds, late=s["late"]))
        cs = GO.checks(g)
        per = 0 if not cs or GO.is_any(g) else int(x / len(cs)) if t == "checklist" else int(x / (1 + len(cs))) if t == "challenge" else 0
        # the steps show up a week before their date; the first one without a date a week before the deadline
        undated = t == "checklist" and bool(g.get("deadline")) and g["deadline"] <= soon
        for k, s in enumerate(cs):
            same = len(cs) == 1 and s["text"] == g["name"]
            row = dict(base, kind="step", index=k, text=s["text"], goal="" if same else g["name"], xp=per,
                       due=s.get("date") or g.get("deadline"), stats=base["stats"] if per else "")
            if s.get("done_at"):
                if s["done_at"][:10] == ds:
                    out.append(dict(row, done=True))
            elif s.get("date"):
                if s["date"] <= soon:
                    out.append(dict(row, late=s["date"] < ds))
            elif undated:
                out.append(row)
                undated = False
    return out


def today_view(d: date | None = None) -> dict:
    ensure_day()
    today = config.today()
    d = d or today
    gs = goals()
    by_id, inputs = {g["id"]: g for g in gs}, {g["id"]: GO.progress(g) for g in gs}
    ds = d.isoformat()
    stopped = {g["id"] for g in gs if paused(g)}
    rows = [task_view(t, by_id, inputs) for t in tasks_between(d, d)
            if t["done_at"] or t["source"] != "plan" or t["goal_id"] not in stopped]
    # the user's own undone todos come along; so do the tasks of other days done today, or a wrong click could not
    # be undone from here
    late = db.q("SELECT * FROM tasks WHERE day<? AND day>=? AND done_at IS NULL AND source<>'plan' ORDER BY day, id",
                (ds, (d - timedelta(days=30)).isoformat()))
    other = db.q("SELECT * FROM tasks WHERE day<>? AND done_at LIKE ? ORDER BY done_at, id", (ds, ds + "%"))
    pl = plan()
    items = ([x for x in rows if x["kind"] == "plan"] + (_goal_rows(d, pl) if d == today else [])
             + [dict(task_view(t, by_id, inputs), late=True) for t in late] + [x for x in rows if x["kind"] != "plan"]
             + [task_view(t, by_id, inputs) for t in other])
    from . import auto
    items += auto.add_to_rows(items, d, d).get(ds, [])
    halted = [x for x in notices(pl)["decisions"] if x["kind"] in ("deadline", "hours")] if d == today else []
    return {"date": ds, "tasks": items, "halted": halted}


def _day_rows(d: date, pl: dict) -> list[dict]:
    """The rows of a day of the week that is not today and that are not tasks. "off": it cannot be ticked yet."""
    out, ds, today = [], d.isoformat(), config.today()
    for g in goals():
        if closed(g) and (g.get("completed_at") or g["failed_at"])[:10] < ds:
            continue
        t, x = g.get("gtype"), P.goal_value(g)
        base = {"id": None, "goal_id": g["id"], "text": g["name"], "goal": "", "day": ds, "done": False, "xp": 0, "off": d > today}
        if t == "challenge":
            c, i = GO.challenge(g, today), pl["info"].get(g["id"]) or {}
            if c["unit"] == "month" or g.get("source") or (c["unit"] == "week" and d.weekday() != 6):
                continue
            p = GO.period(d, c["unit"])
            a = c["first"] or (i.get("start") and GO.period(i["start"], c["unit"]))
            n = (p - a).days // (7 if c["unit"] == "week" else 1) + 1 if a else 0
            if p in c["at"] or p in c["missed"] or (d > today and 0 < n <= c["count"]):
                out.append(dict(base, kind="challenge", period=p.isoformat(), streak=n - 1, count=c["count"], unit=c["unit"],
                                done=p in c["at"], xp=int(x / (1 + len(GO.checks(g))) / c["count"])))
        elif t == "tracked" and not g.get("source") and d > today and any(r["day"] == ds for r in GO.tracked(g, today)["rows"]):
            out.append(dict(base, kind="value"))
        for k, s in enumerate(GO.checks(g)):
            if (s["done_at"][:10] if s.get("done_at") else s.get("date")) == ds and (s.get("done_at") or d > today):
                out.append(dict(base, kind="step", index=k, text=s["text"], goal=g["name"], done=bool(s.get("done_at")), off=False))
    return out


def week_view(start: date) -> dict:
    ensure_day()
    start, today = monday(start), config.today()
    end, old = start + timedelta(days=6), (today - timedelta(days=30)).isoformat()
    gs = goals()
    by_id, inputs = {g["id"]: g for g in gs}, {g["id"]: GO.progress(g) for g in gs}
    stopped = {g["id"] for g in gs if paused(g)}
    pl, rows = plan(), []
    for t in tasks_between(start, end):
        # what is still to do from the days before is in today
        if t["done_at"] or t["day"] > today.isoformat() or t["day"] < old:
            if t["done_at"] or t["source"] != "plan" or t["goal_id"] not in stopped:
                rows.append(task_view(t, by_id, inputs))
    if start > today:      # the weeks to come: the tasks the algorithm would write, not stored yet
        hours = {k: SP.whole(v) for k, v in pl["weeks"].get(start.isoformat(), {}).items() if k in by_id and pl["info"][k]["kind"] == "work"}
        for t in SP.spread(hours, _order(gs, pl), difficulty() or "hunter", [start + timedelta(days=i) for i in range(7)]):
            g = by_id[t["goal_id"]]
            rows.append({"id": None, "kind": "plan", "text": g["name"], "goal": g["name"], "goal_id": g["id"], "day": t["day"],
                         "hours": t["hours"], "done": False, "xp": round(t["hours"] * P.hour_rate(inputs[g["id"]])), "step": ""})
            if c := GO.counted(g["id"]):
                rows[-1].update(_steps_ahead(g, c, t["day"], t["hours"]), hours=None)
    from . import auto
    lone, days = auto.add_to_rows(rows, start, end), []
    for i in range(7):
        d = start + timedelta(days=i)
        ds = d.isoformat()
        mine = [t for t in rows if t["day"] == ds]
        if d == today:
            mine = [t for t in today_view(d)["tasks"] if t.get("day", ds) == ds or not t["done"]]
            mine = [t for t in mine if t["kind"] != "step" or (t["due"] or ds) <= ds or t["done"] or t["due"] > SP.sunday(d).isoformat()]
        else:
            mine = [t for t in mine if t["kind"] == "plan"] + _day_rows(d, pl) + [t for t in mine if t["kind"] != "plan"] + lone.get(ds, [])
        days.append({"date": ds, "tasks": mine})
    return {"start": start.isoformat(), "end": end.isoformat(), "days": days, "milestones": milestones([start.isoformat()], pl)}


def pct(g: dict, inp: dict) -> float:
    if g.get("completed_at"):
        return 1.0
    t = inp["gtype"]
    if t == "planned":
        return min(1.0, inp["used"] / inp["hours"]) if inp["hours"] else 0.0
    if t == "tracked":
        m = inp["metric"]
        return P.metric_fraction(m, inp["current"]) if m and m.get("start") is not None else 0.0
    if t == "challenge":
        return P.challenge_fraction(inp)
    return inp["done"] / max(1, inp["total"])


def roadmap_view() -> dict:
    ensure_day()
    pl, months = plan(), season_months()
    if not months:
        return {"months": [], "weeks": {}, "rows": [], "nodes": [], "milestones": [], "hours": {}, "month_hours": {},
                "difficulty": difficulty()}
    first, last = months[0] + "-01", season_end().isoformat()
    rows, nodes = [], []
    for g in goals():
        i, inp = pl["info"].get(g["id"]), GO.progress(g)
        if g.get("failed_at"):
            continue
        if i:
            a, b = GO.iso(i["start"]) or config.today().isoformat(), GO.iso(i["end"]) or "9999-12-31"
        else:
            a, b = g.get("began") or first, g["completed_at"][:10]
        steps = [{"text": s["text"], "due": s["date"], "done": bool(s.get("done_at"))} for s in GO.checks(g) if s.get("date")]
        item = {"id": g["id"], "name": g["name"], "priority": g["priority"], "type": g.get("gtype"), "start": min(a, b),
                "end": b, "pct": pct(g, inp), "done": bool(g.get("completed_at")), "steps": steps}
        if item["start"] <= last and not (g.get("gtype") == "checklist" and len(GO.checks(g)) < 2):      # one appointment is in the calendar
            # what the user can change by hand: the start of what has not begun yet, the end of what has one
            kind, free = i["kind"] if i else "", bool(i) and not paused(g)
            begun = kind == "work" and GO.used_hours(g["id"]) > 0 or kind == "habit" and bool(GO.challenge(g, config.today())["first"])
            item.update(move=free and not begun, stretch=free and kind != "habit", to=None if b > "9998" else b,
                        left=GO.left_hours(g) if kind == "work" else None)
            if kind == "work" and (c := GO.counted(g["id"])):
                item.update(left=c["of"] - c["steps"], unit="steps")
            rows.append(dict(item, start=max(item["start"], first), end=min(b, last), over=b > last))
        if i:
            nodes.append(dict(item, end=GO.iso(i["end"]), deadline=g.get("deadline"), slack=i["slack"], crit=i["crit"], late=i["late"],
                              deps=[d for d in g.get("deps") or [] if d in pl["info"]],
                              hours=g.get("hours") if g.get("gtype") == "planned" and not GO.counted(g["id"]) else None, used=inp.get("used"),
                              count_of=GO.counted(g["id"]) and {"steps": GO.counted(g["id"])["steps"], "of": GO.counted(g["id"])["of"]}))
    rows.sort(key=lambda r: (r["start"], r["end"], r["priority"]))
    wk = {mo: weeks_of_month(mo) for mo in months}
    steps = {r["id"] for r in rows if r.get("unit")}       # no hours for what is counted in steps
    hours = {w: {gid: round(h) for gid, h in row.items() if pl["info"][gid]["kind"] == "work" and round(h) and gid not in steps}
             for w, row in pl["weeks"].items() if w <= last}
    all_weeks = sorted({w for ws in wk.values() for w in ws})
    return {"months": months, "weeks": wk, "rows": rows, "nodes": nodes, "milestones": milestones(all_weeks, pl),
            "difficulty": difficulty(), "hours": hours, "month_hours": SP.month_hours(hours)}


def calendar_view() -> list[dict]:
    """What has a day: deadlines, dated steps, starts, check-ins and the user's own todos and events. Not the daily plan."""
    today, out = config.today(), []

    def put(day, kind, text, g=None, **more):
        out.append({"day": str(day)[:10], "kind": kind, "text": text, "goal_id": g["id"] if g else None, "goal": g["name"] if g else "",
                    "priority": g["priority"] if g else None, "done": False, "time": None, **more})

    for g in goals():
        if g.get("failed_at"):
            continue
        cs, end = GO.checks(g), bool(g.get("completed_at"))
        one = g.get("gtype") == "checklist" and len(cs) == 1        # one appointment: its day is the deadline
        for k, s in enumerate(cs):
            if s.get("date") or (one and g.get("deadline")):
                put(s.get("date") or g["deadline"], "step", s["text"], g, index=k, done=bool(s.get("done_at")))
        if g.get("deadline") and not one:
            put(g["deadline"], "deadline", g["name"], g, done=end)
        if end:
            continue
        if g.get("not_before") and g["not_before"] > today.isoformat():
            put(g["not_before"], "start", g["name"], g)
        if g.get("gtype") == "tracked" and (not g.get("source") or g["source"]["what"] == "weight"):
            for r in GO.tracked(g, today)["rows"]:
                if r["day"] >= today.isoformat() and r["day"] != g.get("deadline"):
                    put(r["day"], "checkin", g["name"], g, done=r["state"] == "done")
    for t in db.q("SELECT * FROM tasks WHERE source NOT IN ('plan','auto') AND day IS NOT NULL"):
        put(t["day"], "todo", t["text"], goal(t.get("goal_id")), id=t["id"], time=t.get("time"), done=bool(t["done_at"]))
    order = {"deadline": 0, "step": 1, "start": 2, "todo": 3, "checkin": 4}
    return sorted(out, key=lambda e: (e["day"], e["time"] or "", order[e["kind"]], e["priority"] or "P9", e["text"]))


def fmt_value(v, fmt: str, unit: str = "") -> str:
    if v is None:
        return "?"
    if fmt == "time":
        s = int(round(float(v)))
        return f"{s // 60}:{s % 60:02d}"
    if fmt == "eur":
        return f"€{float(v):,.0f}"
    return f"{round(float(v), 1):g} {unit}".strip()


def value_text(g: dict, v) -> str:
    m = g.get("metric") or {}
    return fmt_value(v, m.get("fmt") or "n", m.get("unit") or "")


def goal_row(g: dict, pl: dict) -> dict:
    """A goal as the lists show it."""
    inp = GO.progress(g)
    i, t, why = pl["info"].get(g["id"]) or {}, inp["gtype"], paused(g)
    moved = [h for h in g.get("history") or [] if h["t"] == "deadline"]
    out = {"id": g["id"], "name": g["name"], "text": g.get("fixed_text") or g["text"], "category": g["category"],
           "priority": g["priority"], "type": t, "stats": stat_label(g), "xp": P.goal_xp(inp), "max": P.goal_value(g),
           "pct": pct(g, inp), "deadline": g.get("deadline"), "expected": GO.iso(i.get("end")), "gold": bool(g.get("gold")),
           "done": bool(g.get("completed_at")), "failed": bool(g.get("failed_at")), "late": bool(i.get("late")), "paused": why,
           "closed_on": (g.get("completed_at") or g.get("failed_at") or "")[:10] or None, "was": moved[0]["from"] if moved else None,
           "keep": P.goal_xp(dict(inp, completed=False)),
           "starts": GO.iso(i["start"]) if i.get("start") and i["start"] > config.today() else None,
           "can_start": t == "planned" and not closed(g) and not why and not week_plan()["h"].get(g["id"]),
           "source": g.get("source"), "sync": g.get("sync"),
           "flag": "Overdue" if why == "deadline" else "Hours used up" if why else "At risk" if i.get("late") else ""}
    if t == "planned":
        out.update(used=round(inp["used"], 2), hours=inp["hours"], info=f"{fmt_hm(inp['used']) if inp['used'] else 0} / {fmt_h(inp['hours'])} h")
        if c := GO.counted(g["id"]):
            out.update(count_of={k: c[k] for k in ("steps", "of", "done", "total")}, info=f"{c['steps']} / {c['of']} steps")
    elif t == "tracked":
        m = inp["metric"] or g.get("metric") or {}
        cur = inp["current"]
        out.update(metric=m, current=cur, info=(value_text(g, cur) if cur is not None else "—") + " / " + value_text(g, m.get("target")))
    elif t == "challenge":
        out.update(streak=inp["streak"], count=inp["count"], unit=(g.get("chal") or {}).get("unit") or "day",
                   total=bool((g.get("chal") or {}).get("total")))
        out["info"] = f"{inp['streak']} / {inp['count']} {out['unit']}s" if out["total"] else f"streak {inp['streak']} / {inp['count']}"
        if source_text(g) and not closed(g):
            out["info"] = f"{source_text(g)} · {out['info']}"
    else:
        out.update(any=GO.is_any(g), info=f"{sum(1 for s in GO.checks(g) if s.get('done_at'))} / {inp['total']} milestone{'s' if inp['total'] != 1 else ''}")
        if out["any"] and GO.checks(g):
            s = max(GO.checks(g), key=GO.step_fraction)
            out["info"] = f"{s['text']} · {fmt_h(s.get('value') or 0)} / {fmt_h(s['target'])}" if s.get("target") else s["text"]
    return out


def goals_view() -> dict:
    ensure_day()
    pl, today = plan(), config.today().isoformat()
    rows = [goal_row(g, pl) for g in goals()]
    nxt = sorted((r["deadline"], r["name"]) for r in rows if r["deadline"] and r["deadline"] >= today and not r["closed_on"])
    return {"active": [r for r in rows if not r["closed_on"]],
            "closed": sorted((r for r in rows if r["closed_on"]), key=lambda r: r["closed_on"], reverse=True),
            "fix": [fix_view(g) for g in goals("fix")],
            "next_deadline": {"date": nxt[0][0], "name": nxt[0][1]} if nxt else None}


def fix_view(g: dict) -> dict:
    f = g.get("fix") or {}
    return {"id": g["id"], "category": g["category"], "priority": g["priority"], "orig": g["text"], "miss": f.get("miss") or [],
            "text": f.get("text") or g["text"], "type": g.get("gtype") or "planned", "unit": f.get("unit"),
            "start": f.get("start"), "target": f.get("target")}


def _burn(g: dict, inp: dict) -> dict:
    """The burn-down of a planned goal: hours left day by day."""
    today = config.today()
    if c := GO.counted(g["id"]):
        left, real = c["of"], [[min([GO.began(g).isoformat(), *c["days"]]), c["of"]]]
        for d, x in c["days"].items():
            left -= x["n"]
            real.append([d, left])
        real.append([max(real[-1][0], (g.get("completed_at") or g.get("failed_at") or today.isoformat())[:10]), left])
        return {"start": real[0][0], "total": c["of"], "top": c["of"], "real": real}
    end = min(today, parse_day(g.get("completed_at") or g.get("failed_at")) or today)
    done, jumps = {}, {}
    for t in db.q("SELECT done_at, COALESCE(worked,hours,0) h FROM tasks WHERE goal_id=? AND done_at IS NOT NULL", (g["id"],)):
        done[t["done_at"][:10]] = done.get(t["done_at"][:10], 0) + t["h"]
    for h in g.get("history") or []:
        if h["t"] == "hours":
            jumps[h["at"][:10]] = jumps.get(h["at"][:10], 0) + (h["to"] or 0) - (h["from"] or 0)
    a = min([GO.began(g), end] + [parse_day(k) for k in done])
    left = inp["hours"] - sum(jumps.values())
    total, real = left, [[a.isoformat(), round(left, 2)]]
    for k in sorted(set(done) | set(jumps)):
        if k in done:
            left = max(0.0, left - done[k])
            real.append([k, round(left, 2)])
        if k in jumps:
            left = max(0.0, left + jumps[k])
            real.append([k, round(left, 2)])
    if g.get("completed_at"):
        left = 0.0
    real.append([end.isoformat(), round(left, 2)])
    return {"start": a.isoformat(), "total": round(total, 2), "top": max(x[1] for x in real), "real": real}


def goal_view(goal_id: str) -> dict:
    """The page of a goal."""
    ensure_day()
    g, pl, today = need(goal_id), plan(), config.today()
    if g.get("state") == "fix":
        return dict(fix_view(g), fix=True)
    r, i = goal_row(g, pl), pl["info"].get(goal_id) or {}
    by_id = {x["id"]: x for x in goals()}
    link = lambda x: {"id": x["id"], "name": x["name"], "priority": x["priority"]}  # noqa: E731
    out = {**r, "stats": stat_label(g, True), "complexity": g["complexity"], "note": g["text"], "week_max": g.get("week_max"), "began": g.get("began"),
           "not_before": g.get("not_before"), "end_by": g.get("end_by"), "cadence": g.get("cadence") or "month", "history": list(reversed(g.get("history") or [])),
           # a later date written in the note ("data limite") stays visible
           "hard": max([d for d in notes.dates(g["text"]) if d > (g.get("deadline") or "9")], default=None),
           "checks": [{"i": k, "text": s["text"], "date": s.get("date"), "done": bool(s.get("done_at")), "target": s.get("target"), "value": s.get("value"), "unit": s.get("unit")}
                      for k, s in enumerate(GO.checks(g))],
           "depends": [link(by_id[d]) for d in g.get("deps") or [] if d in by_id],
           "unlocks": [link(x) for x in by_id.values() if goal_id in (x.get("deps") or [])]}
    from . import auto
    out["auto"] = auto.of_goal(goal_id)
    if r["type"] == "planned":
        out["burn"] = _burn(g, GO.progress(g))
        c = GO.counted(goal_id)
        out["next"] = [{"day": t["day"], "text": t["text"], "hours": t["hours"], **(_steps_ahead(g, c, t["day"], t["hours"] or 0) if c else {})} for t in tasks_between(today, SP.sunday(today))
                       if t["goal_id"] == goal_id and not t["done_at"]][:5]
    elif r["type"] == "tracked":
        s = GO.tracked(g, today)
        out["track"] = {k: s[k] for k in ("rows", "due", "late", "last", "no_recent", "ahead", "expected", "next", "reached",
                                          "metric", "current")}
    elif r["type"] == "challenge":
        c = GO.challenge(g, today)
        days = lambda xs: sorted(p.isoformat() for p in xs)  # noqa: E731
        out["chal"] = {"unit": c["unit"], "count": c["count"], "total": c["total"], "began": GO.period(GO.first_day(g), c["unit"]).isoformat(),
                       "now": source_text(g), "streak": c["streak"], "best": c["best"], "first": GO.iso(c["first"]),
                       "missed": days(c["missed"]), "ticks": days(c["at"]), "lost": days(c["lost"]), "due": c["due"].isoformat(),
                       "runs": [{"from": x["from"].isoformat(), "n": x["n"]} for x in reversed(c["runs"])], "reached": c["reached"]}
    return out
