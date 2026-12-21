"""What the user did in a day, read from the other apps without AI and made short enough for one prompt.

Sources, each one optional (an environment variable that is not set switches it off), all read only:
  TIME_DB        the database of Time Tracker: windows, sites and videos of the PCs, apps of the phone
  AW_URL         ActivityWatch on the PC: when the user was there (without it, what Time Tracker knows)
  CLAUDE_DIR     ~/.claude/projects: the titles and the user's messages of the Claude Code chats
  PROJECTS_DIR   the folder of the projects: the commits, from .git/logs/HEAD
  LEETCODE_URL   the Leetcode tracker: the problems tried

Private things never leave this file: see PRIVATE, SKIP_APPS, SKIP_SITES and the PRIVATE_WORDS variable. The sites
that are not in WORK_SITES, the phone apps and what was written to Claude pass only when they have a word of a goal. The devices
whose titles are hidden by Time Tracker (a work PC) are left out.
"""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from . import config

SOURCES = {"time": ("Time Tracker", "TIME_DB"), "claude": ("Claude Code", "CLAUDE_DIR"), "git": ("Git", "PROJECTS_DIR"),
           "leetcode": ("Leetcode Tracker", "LEETCODE_URL")}
MAX_ITEMS = 90
MIN_SECONDS = 45
BROWSERS = re.compile(r"^(firefox|chrome|msedge|brave|opera|vivaldi)\.exe$|^browser$", re.I)
SKIP_APPS = re.compile(r"lockapp|explorer\.exe|pickerhost|shellhost|searchhost|startmenu|taskmgr|photos\.exe|whatsapp|telegram|signal|"
                       r"olk\.exe|outlook|thunderbird|media\.player|vlc|keepass|bitwarden|1password|python\w*\.exe|systemsettings|"
                       r"applicationframe|launcher|dialer|contacts|messag|gallery|camera|mms|gmail", re.I)
SKIP_SITES = re.compile(r"reddit|instagram|facebook|tiktok|twitter|^x\.com|threads\.|tinder|bumble|hinge|whatsapp|telegram|discord|"
                        r"anime|netflix|primevideo|disneyplus|crunchyroll|twitch|openfront|mail\.|outlook|proton|bank|paypal|revolut|"
                        r"pluxee|^privato$|fascicolo|sanitar|about:|newtab|aiornot|civitai", re.I)
# the sites whose titles can leave without a word of a goal: any other site may be private, whatever its name
WORK_SITES = re.compile(r"^(localhost|127\.0\.0\.1|(.+\.)?(github\.com|gitlab\.com|stackoverflow\.com|overleaf\.com|arxiv\.org|"
                        r"huggingface\.co|kaggle\.com|coursera\.org|udemy\.com|edx\.org|developer\.mozilla\.org|readthedocs\.io))$", re.I)
PRIVATE = re.compile(r"porn|xxx|xhamster|xvideo|xnxx|onlyfans|hentai|nsfw|erotic|sexy|\bsex|\bsess[ou]|\bnud(?!ge)|naked|censur|uncensor|deepfake|foto dataset|"
                     r"milf|fetish|escort|horny|password|passwd|\bpin\b|\biban\b|incognit|privat[ea] brows", re.I)
IMAGE = re.compile(r"\.(png|jpe?g|webp|gif|bmp|mp4|mov)\b", re.I)
SECRET = re.compile(r"[A-Za-z0-9_\-+/=]{28,}|\b[\w.+-]+@[\w-]+\.\w+\b|\b\d{9,}\b")


def private(text: str) -> bool:
    words = [w.strip() for w in os.environ.get("PRIVATE_WORDS", "").split(",") if w.strip()]
    return bool(PRIVATE.search(text) or any(re.search(r"\b" + re.escape(w), text, re.I) for w in words))


def clean(text: str, n: int) -> str:
    """One line, without tokens, addresses and long numbers."""
    text = " ".join(SECRET.sub("…", text).split())
    return text[:n - 1] + "…" if len(text) > n else text


def about(text: str, words: list[str]) -> bool:
    return any(re.search(r"(?<!\w)" + re.escape(w), text, re.I) for w in words)


def connected() -> list[dict]:
    def there(env):
        v = os.environ.get(env, "")
        return bool(v) and (v.startswith("http") or Path(v).exists())
    return [{"id": k, "name": name, "on": there(env)} for k, (name, env) in SOURCES.items()]


def bounds(d: date) -> tuple[datetime, datetime]:
    """The local day in naive UTC."""
    a, b = (datetime.combine(x, time(), config.LOCAL_TZ).astimezone(timezone.utc).replace(tzinfo=None) for x in (d, d + timedelta(days=1)))
    return a, b


# ---------------------------------------------------------------- Time Tracker

def _rows(d: date) -> tuple[list, list]:
    src = Path(os.environ["TIME_DB"])
    a, b = (x.isoformat(sep=" ") for x in bounds(d))
    with tempfile.TemporaryDirectory() as tmp:      # a copy with its journal: the app may be writing
        for p in (src, Path(f"{src}-wal")):
            if p.exists():
                shutil.copy(p, Path(tmp) / p.name)
        c = sqlite3.connect(Path(tmp) / src.name)
        c.row_factory = sqlite3.Row
        devices = [dict(r) for r in c.execute("SELECT id, name, kind FROM device")]
        rows = [dict(r) for r in c.execute("SELECT * FROM span WHERE start<? AND \"end\">? ORDER BY start", (b, a))]
        c.close()
    return devices, rows


def _presence(d: date) -> list[dict]:
    """The moments with input, from ActivityWatch itself; empty if it does not answer."""
    url = os.environ.get("AW_URL", "").rstrip("/")
    if not url:
        return []
    def get(path):
        req = urllib.request.Request(f"{url}/api/0/buckets/{path}", headers={"Host": "localhost:5600"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    try:
        out, (a, b) = [], bounds(d)
        for bucket in [k for k in get("") if k.startswith("aw-watcher-afk_")]:
            for e in get(f"{bucket}/events?start={a.isoformat()}Z&end={b.isoformat()}Z&limit=-1"):
                if e["data"].get("status") == "not-afk":
                    t = datetime.fromisoformat(e["timestamp"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
                    out.append({"source": "afk", "state": "active", "start": t.isoformat(), "end": (t + timedelta(seconds=e["duration"])).isoformat()})
        return out
    except (OSError, ValueError, KeyError):
        return []


def seconds_of(rows: list[dict], d: date) -> list[tuple]:
    """(app, site, title, seconds, first second, last second) of what had the focus while the user was there: keyboard
    or mouse, or something playing."""
    lo, hi = bounds(d)
    size = int((hi - lo).total_seconds())
    lanes = {k: [None] * size for k in ("active", "window", "web", "sound", "media", "phone")}
    for i, r in enumerate(rows):
        lane = {"afk": "active" if r["state"] == "active" else "", "window": "window", "web": "web",
                "media": "media" if r["state"] == "playing" else "", "phone_app": "phone"}.get(r["source"])
        if not lane:
            continue
        x, y = (int((datetime.fromisoformat(r[k]) - lo).total_seconds()) for k in ("start", "end"))
        x, y = max(0, x), min(size, y + (3 if lane in ("window", "web") else 0))       # the watchers leave short holes
        if y > x:
            lanes[lane][x:y] = [i] * (y - x)
            if lane == "web" and r["audible"]:
                lanes["sound"][x:y] = [i] * (y - x)
    out: dict[tuple, list] = {}
    for s in range(size):
        if lanes["active"][s] is not None:
            w = lanes["window"][s]
            if w is None:
                continue
            app, site, title = rows[w]["app"], "", rows[w]["title"]
            if BROWSERS.match(app) and (v := lanes["web"][s]) is not None:
                site, title = rows[v]["domain"], rows[v]["title"]
        else:
            k = next((lanes[x][s] for x in ("sound", "media", "phone") if lanes[x][s] is not None), None)
            if k is None:
                continue
            app, site, title = rows[k]["app"] or "browser", rows[k]["domain"], rows[k]["title"]
        e = out.setdefault((app, site, title), [0, s, s])
        e[0] += 1
        e[2] = s
    return [(*k, *v) for k, v in out.items()]


def tidy(title: str) -> str:
    title = re.sub(r"^(\(\d+\)|[●*✳◇\s]|[⠀-⣿])+", "", title)
    return re.sub(r"\s+[-–—]\s+(Visual Studio Code|Mozilla Firefox|Google Chrome|Obsidian [\d.]+)$", "", title).strip()


def screen(d: date, words: list[str]) -> list[dict]:
    """The windows and the sites of the day, the private ones left out."""
    if not os.environ.get("TIME_DB"):
        return []
    devices, rows = _rows(d)
    out: dict[tuple, dict] = {}
    for dev in devices:
        mine = [r for r in rows if r["device_id"] == dev["id"]]
        if dev["kind"] == "pc" and not any(r["title"] for r in mine if r["source"] == "window"):
            continue
        here = _presence(d) if dev["kind"] == "pc" else []
        if here:
            mine = [r for r in mine if r["source"] != "afk"] + here
        for app, site, title, sec, a, b in seconds_of(mine, d):
            title = tidy(title)
            if SKIP_APPS.search(app) or (site and SKIP_SITES.search(site)) or private(f"{site} {title}") or IMAGE.search(title):
                continue
            if BROWSERS.match(app) and not site:        # a page the tracker could not read: nothing to say it is not private
                continue
            if (dev["kind"] == "phone" or (site and not WORK_SITES.match(site))) and not about(f"{site} {app} {title}", words):
                continue
            if "ComfyUI" in title or re.match(r"\[\d+%\]", title):
                title = "ComfyUI"
            name = site or (app if dev["kind"] == "phone" else re.sub(r"\.exe$", "", app, flags=re.I))
            e = out.setdefault((name, title), {"app": name, "title": title, "sec": 0, "a": a, "b": b, "phone": dev["kind"] == "phone", "web": bool(site)})
            e["sec"] += sec
            e["a"], e["b"] = min(e["a"], a), max(e["b"], b)
    return [e for e in out.values() if e["sec"] >= MIN_SECONDS]


# ---------------------------------------------------------------- Claude Code

_chats: dict[str, tuple] = {}


def _chat(path: Path) -> dict:
    """{title, project, says: {day: [messages]}, private} of a chat file, read again only when it changes."""
    st = path.stat()
    key = (st.st_mtime, st.st_size)
    if path.as_posix() in _chats and _chats[path.as_posix()][0] == key:
        return _chats[path.as_posix()][1]
    c = {"title": "", "project": "", "says": {}, "private": False}
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"ai-title"' not in line and '"type":"user"' not in line:
                continue
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("type") == "ai-title":
                c["title"] = o.get("aiTitle") or o.get("title") or c["title"]
            if o.get("type") != "user" or o.get("isMeta") or o.get("isSidechain") or o.get("isCompactSummary"):
                continue
            c["project"] = c["project"] or re.split(r"[\\/]", (o.get("cwd") or "").rstrip("\\/"))[-1]
            m = (o.get("message") or {}).get("content")
            text = m if isinstance(m, str) else " ".join(b.get("text") or "" for b in m or [] if b.get("type") == "text")
            text = re.sub(r"<([\w-]+)[^>]*>.*?</\1>", " ", text, flags=re.S).strip()
            if not text or text.startswith(("<", "This session is being continued", "[Request interrupted", "Tool loaded")):
                continue
            day = datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).astimezone(config.LOCAL_TZ).date().isoformat()
            c["says"].setdefault(day, []).append(text)
    c["private"] = private(c["title"]) or any(private(t) for ts in c["says"].values() for t in ts)
    _chats[path.as_posix()] = (key, c)
    return c


def chats(d: date) -> tuple[list[dict], list[str]]:
    """The chats of the day, and the titles of the private ones."""
    root = os.environ.get("CLAUDE_DIR")
    if not root:
        return [], []
    old = bounds(d)[0].replace(tzinfo=timezone.utc).timestamp()
    cs = [_chat(p) for p in Path(root).glob("*/*.jsonl") if p.stat().st_mtime >= old]
    return ([dict(c, says=c["says"][d.isoformat()]) for c in cs if d.isoformat() in c["says"] and not c["private"]],
            [c["title"] for c in cs if c["private"] and c["title"]])


# ---------------------------------------------------------------- commits and problems

def commits(d: date) -> list[dict]:
    root, out = os.environ.get("PROJECTS_DIR"), []
    for p in Path(root).glob("*/.git/logs/HEAD") if root else []:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.search(r"> (\d+) [+-]\d{4}\tcommit[^:]*: (.*)", line)
            if m and datetime.fromtimestamp(int(m[1]), config.LOCAL_TZ).date() == d and not private(m[2]):
                out.append({"project": p.parts[-4], "text": m[2]})
    return out


OUTCOME = {"solo": "solved alone", "aiuto": "solved with help", "fail": "not solved"}


def _tracker(what: str):
    url = os.environ.get("LEETCODE_URL")
    if not url:
        return None
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/{what}", timeout=10) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return None


def problems() -> list[dict]:
    return _tracker("problems") or []


def steps() -> dict | None:
    """The progress of the Leetcode tracker, with or without help: a problem is worth a step for every interval of the
    repetition it has reached (the first one when it is tried) and one when it is completed. A problem that goes back
    to a shorter interval gives them back.
    {steps, of, done, total, days: {day: {n, what}}, due: [{title, day}], next}; None if the tracker does not answer."""
    ps, ladder = problems(), (_tracker("settings") or {}).get("ladder")
    if not ps or not ladder:
        return None
    top, days, now, due = len(ladder) + 1, {}, 0, []
    gap = lambda k: "completed" if k == top else f"{ladder[k - 1]} day" + ("s" if ladder[k - 1] > 1 else "")  # noqa: E731
    for p in ps:
        at = 0
        for a in p["attempts"]:
            m = re.search(r"\d+", a["result"])
            to = ladder.index(int(m[0])) + 1 if m else top
            d = days.setdefault(a["date"], {"n": 0, "what": []})
            d["n"] += to - at
            d["what"].append(f"{p['title']}: " + (f"new, {gap(to)}" if not at else f"{gap(at)} → {gap(to)}" if to != at else f"still {gap(to)}"))
            at = to
        now += at
        if p.get("next_due"):
            due.append({"title": p["title"], "day": p["next_due"]})
    return {"steps": now, "of": top * len(ps), "done": sum(1 for p in ps if p["state"] == "done"), "total": len(ps),
            "days": dict(sorted(days.items())), "due": sorted(due, key=lambda x: x["day"]),
            "next": next((p["title"] for p in ps if not p["attempts"]), "")}


# ---------------------------------------------------------------- the day

def collect(d: date, words: list[str]) -> list[dict]:
    """The numbered items of the day: {n, min, from, to, app, text, says?}."""
    cs, hidden = chats(d)

    def same(window: str, chat: str) -> bool:
        """VS Code cuts the title of a chat: "Planner obiettivi con IA… - folder"."""
        t = re.split(r"…|\.\.\.| - ", window)[0].strip().lower()
        return len(t) > 5 and chat.lower().startswith(t)
    shown = [e for e in screen(d, words) if e["web"] or not any(same(e["title"], t) for t in hidden)]
    shown = sorted(sorted(shown, key=lambda e: -e["sec"])[:MAX_ITEMS], key=lambda e: e["a"])
    hm = lambda s: f"{s // 3600:02d}:{s % 3600 // 60:02d}"  # noqa: E731
    out = [{"min": round(e["sec"] / 60, 1), "from": hm(e["a"]), "to": hm(e["b"]), "app": e["app"] + (" (phone)" if e["phone"] else ""),
            "text": clean(e["title"], 110), "web": e["web"]} for e in shown]
    for c in cs:
        told = " ".join([c["title"], c["project"], *c["says"]])
        says = [clean(t, 220) for t in (c["says"] if len(c["says"]) <= 5 else c["says"][:2] + c["says"][-3:])] if about(told, words) else []
        mine = [i for i in out if not i.get("web") and same(i["text"], c["title"])]
        if mine:
            max(mine, key=lambda i: i["min"])["says"] = says
        else:
            out.append({"min": 0, "app": "Claude Code", "text": clean(f"{c['title']} - {c['project']}", 110), "says": says})
    out += [{"min": 0, "app": "Git commit", "text": clean(f"{c['project']}: {c['text']}", 130)} for c in commits(d)[:12]]
    out += [{"min": 0, "app": "Leetcode Tracker", "text": f"{p['title']}: {OUTCOME[a['outcome']]}"}
            for p in problems() for a in p["attempts"] if a["date"] == d.isoformat()]
    for i in out:
        i.pop("web", None)
    return [dict(i, n=k) for k, i in enumerate(out, 1)]
