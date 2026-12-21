"""SQLite store: goals, tasks, milestones, measures, proposals, log, chat, settings.

One connection behind a lock (the app is small: one user). JSON columns are decoded by `row()`.
`Change` records every write of an approved proposal, so that it can be undone.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS seasons(
  year INTEGER PRIMARY KEY, started_at TEXT, closed_at TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS goals(
  id TEXT PRIMARY KEY, season INTEGER, position INTEGER, category TEXT, priority TEXT, text TEXT, name TEXT,
  steps TEXT, deadline TEXT, complexity INTEGER, tbd INTEGER DEFAULT 0, shares TEXT, kind TEXT DEFAULT 't',
  metric TEXT, gold INTEGER DEFAULT 0, base_xp INTEGER DEFAULT 0, work_left INTEGER DEFAULT 0,
  start TEXT, end TEXT, completed_at TEXT, removed_at TEXT, hash TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT, day TEXT, text TEXT, minutes INTEGER, difficulty INTEGER,
  metric_delta REAL, xp INTEGER, done_at TEXT, source TEXT, created_at TEXT, position INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS tasks_day ON tasks(day);
CREATE TABLE IF NOT EXISTS milestones(
  id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT, month TEXT, week TEXT, text TEXT, done_at TEXT,
  created_at TEXT);
CREATE TABLE IF NOT EXISTS measures(
  id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT, value REAL, at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS ticks(
  goal_id TEXT, period TEXT, at TEXT, PRIMARY KEY(goal_id, period));
CREATE TABLE IF NOT EXISTS proposals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, source TEXT, kind TEXT, title TEXT, payload TEXT,
  rows TEXT, status TEXT, decided_at TEXT, undo TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, kind TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, role TEXT, content TEXT);
CREATE TABLE IF NOT EXISTS imports(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, payload TEXT, status TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, started_at TEXT, finished_at TEXT, status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
-- what the app understood of a day (planner/auto.py): minutes of a goal and what was done; task_id the task it ticked
CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, goal_id TEXT, minutes REAL, what TEXT, items TEXT, how TEXT, task_id INTEGER,
  own INTEGER DEFAULT 0, created_at TEXT);
CREATE INDEX IF NOT EXISTS activity_day ON activity(day);
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, kind TEXT, goal_id TEXT, text TEXT, options TEXT, items TEXT, minutes REAL,
  pattern TEXT, status TEXT DEFAULT 'open', created_at TEXT);
CREATE TABLE IF NOT EXISTS season_plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, difficulty TEXT, payload TEXT);
"""
# columns added after the first release: (table, column, type)
COLUMNS = [("goals", "plan", "TEXT")] + [("goals", c, t) for c, t in (
    ("gtype", "TEXT"),          # planned | tracked | challenge | checklist
    ("state", "TEXT"),          # active | fix (not SMART yet: waits in the "To fix" page)
    ("failed_at", "TEXT"), ("hours", "REAL"), ("week_max", "REAL"),
    ("seg", "TEXT"),            # {"xp", "hours"}: XP and hours already there at the last change of the estimate
    ("fixed_text", "TEXT"),     # the corrected text, when it differs from the note
    ("fix", "TEXT"),            # {"miss", "sugs", "n", "text", "unit", "start", "target"}: the form of "To fix"
    ("chal", "TEXT"),           # {"unit": day|week|month, "count", "hours", "lost": [periods], "total": not in a row}
    # [{"text", "date", "done_at"}]: steps of a checklist, dated steps of the others. A checklist with chal {"any": true}
    # is done with one step only; there a step can have {"target", "value", "unit"}: done over the target
    ("checks", "TEXT"),
    ("history", "TEXT"),        # [{"at", "t", "from", "to"}]
    ("deps", "TEXT"), ("began", "TEXT"), ("not_before", "TEXT"), ("cadence", "TEXT"),
    # deleted in the app (removed_at is set too): the same line of the note does not bring it back
    ("deleted_at", "TEXT"),
    ("source", "TEXT"), ("sync", "TEXT"),      # the app the progress comes from (planner/sources.py)
    ("pulled", "TEXT"),        # the day the user started it before the plan did
    ("end_by", "TEXT"),        # planned: the end the user chose on the roadmap; the hours are spread up to that day
    ("added_at", "TEXT"))] + [     # added in the app: it is not in the note, so an import leaves it alone
    ("tasks", "hours", "REAL"), ("tasks", "worked", "REAL"), ("tasks", "time", "TEXT")]        # time: HH:MM of an event

JSON_COLS = {"steps", "shares", "metric", "payload", "rows", "undo", "content", "summary", "plan", "seg", "fix",
             "chal", "checks", "history", "deps", "source", "sync", "what", "items", "options"}
TABLES = {"seasons", "goals", "tasks", "milestones", "measures", "ticks", "proposals", "log", "chat", "imports", "jobs",
          "kv", "season_plans", "activity", "questions"}

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_path = None


def conn() -> sqlite3.Connection:
    global _conn, _path
    with _lock:
        if _conn is None or _path != config.DB_PATH:
            if _conn is not None:
                _conn.close()
            config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=OFF")
            _conn.executescript(SCHEMA)
            for table, col, typ in COLUMNS:
                if col not in {r[1] for r in _conn.execute(f"PRAGMA table_info({table})")}:
                    _conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            _path = config.DB_PATH
        return _conn


def close() -> None:
    global _conn, _path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn, _path = None, None


@contextmanager
def tx():
    """A transaction under the lock (nested calls join the outer one)."""
    with _lock:
        c = conn()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


def row(r) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        if isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except ValueError:
                pass
    return d


def q(sql: str, args=()) -> list[dict]:
    with _lock:
        return [row(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql: str, args=()) -> dict | None:
    with _lock:
        return row(conn().execute(sql, args).fetchone())


def _enc(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


def insert(table: str, data: dict) -> int:
    assert table in TABLES
    cols = list(data)
    with _lock:
        cur = conn().execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                             [_enc(data[c]) for c in cols])
        return cur.lastrowid


def update(table: str, key, data: dict, pk: str = "id") -> None:
    assert table in TABLES
    if not data:
        return
    with _lock:
        conn().execute(f"UPDATE {table} SET {','.join(f'{c}=?' for c in data)} WHERE {pk}=?",
                       [_enc(v) for v in data.values()] + [key])


def delete(table: str, key, pk: str = "id") -> None:
    assert table in TABLES
    with _lock:
        conn().execute(f"DELETE FROM {table} WHERE {pk}=?", (key,))


def get(table: str, key, pk: str = "id") -> dict | None:
    assert table in TABLES
    return q1(f"SELECT * FROM {table} WHERE {pk}=?", (key,))


def kv_get(key: str, default=None):
    r = q1("SELECT value FROM kv WHERE key=?", (key,))
    if r is None:
        return default
    try:
        return json.loads(r["value"])
    except ValueError:
        return r["value"]


def kv_set(key: str, value) -> None:
    with _lock:
        conn().execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (key, json.dumps(value, ensure_ascii=False)))


class Change:
    """Writes that remember how to undo themselves (inserted rows, previous versions of changed rows)."""

    def __init__(self):
        self.ops: list[dict] = []

    def insert(self, table: str, data: dict) -> int:
        rid = insert(table, data)
        self.ops.append({"op": "insert", "table": table, "id": rid})
        return rid

    def update(self, table: str, key, data: dict) -> None:
        before = get(table, key)
        if before is None:
            raise ValueError(f"{table} {key} non esiste")
        update(table, key, data)
        self.ops.append({"op": "update", "table": table, "id": key, "before": {k: before.get(k) for k in data}})

    def delete(self, table: str, key) -> None:
        before = get(table, key)
        if before is None:
            return
        delete(table, key)
        self.ops.append({"op": "delete", "table": table, "id": key, "before": before})

    def dump(self) -> list[dict]:
        return self.ops


def undo(ops: list[dict]) -> None:
    """Reverses the recorded writes, last first."""
    for op in reversed(ops or []):
        t = op["table"]
        if op["op"] == "insert":
            delete(t, op["id"])
        elif op["op"] == "update":
            if get(t, op["id"]) is not None:
                update(t, op["id"], op["before"])
        elif op["op"] == "delete":
            if get(t, op["id"]) is None:
                insert(t, op["before"])
