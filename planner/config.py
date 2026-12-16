"""Settings from the environment (.env of docker compose)."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
DB_PATH = Path(os.environ.get("DB_PATH", DATA_DIR / "goals.db"))
BACKUP_DIR = Path(os.environ.get("BACKUP_DIR", DATA_DIR / "backups"))
BACKUP_KEEP = int(os.environ.get("BACKUP_KEEP", "30"))
BACKUP_AT = os.environ.get("BACKUP_AT", "03:00")
# push keys and subscriptions (JSON files, kept from the old planner so the devices stay subscribed)
STATE_DIR = Path(os.environ.get("STATE_DIR", DATA_DIR / "planner"))

# Bearer token of the API and the PWA; the MCP endpoint uses MCP_TOKEN, or the same token
ACCESS_TOKEN = os.environ.get("TODO_TOKEN", "")
# NO_AUTH=1: no token asked (a demo on the local network); never on an instance with real data exposed
NO_AUTH = os.environ.get("NO_AUTH", "").strip().lower() in ("1", "true", "yes", "on")
MCP_TOKEN = os.environ.get("MCP_TOKEN", "") or ACCESS_TOKEN
LOCAL_TZ = ZoneInfo(os.environ.get("TZ_NAME", "Europe/Rome"))
WEB_DIR = Path(__file__).resolve().parent / "web"

# the goals note (read only): in the container the Goals folder of the vault is mounted on /goals
GOALS_NOTE = Path(os.environ.get("GOALS_NOTE", "/goals/00 - Goals.md"))
# the path shown in Settings (the note on the PC)
GOALS_NOTE_LABEL = os.environ.get("GOALS_NOTE_LABEL", str(GOALS_NOTE))
PLAYER_NAME = os.environ.get("PLAYER_NAME", "Player")

# the AI: "claude" (Claude Code with the subscription) or "gemini" (API key)
AI_PROVIDER = os.environ.get("AI_PROVIDER", "").strip().lower() or "claude"
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT") or os.environ.get("CLAUDE_TIMEOUT") or "300")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-flash-latest"

CLAUDE_BIN = os.environ.get("CLAUDE_BIN", "claude")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "").strip() or "haiku"      # the cheapest; an alias of Claude Code or a model id
CLAUDE_ENABLED = os.environ.get("CLAUDE_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")

# scheduler (local time)
SCHEDULER = os.environ.get("SCHEDULER", "1").strip().lower() not in ("0", "false", "no", "off")
MORNING_AT = os.environ.get("MORNING_AT", "07:30")           # push with today's quests

# Web Push (VAPID): keys from .env, or generated once into STATE_DIR/vapid.json
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
# contact of the VAPID claims: mailto:… or https://host with no path (py_vapid refuses a path)
VAPID_SUBJECT = os.environ.get("VAPID_SUBJECT", "https://github.com")


# a demo instance can live on another day: FAKE_TODAY=YYYY-MM-DD keeps the clock time, moves the date
FAKE_TODAY = os.environ.get("FAKE_TODAY", "").strip()


def now():
    """Local time now (patched in the tests)."""
    from datetime import date, datetime
    t = datetime.now(LOCAL_TZ)
    if FAKE_TODAY:
        d = date.fromisoformat(FAKE_TODAY)
        t = t.replace(year=d.year, month=d.month, day=d.day)
    return t


def today():
    return now().date()
