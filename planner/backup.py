"""Backups of the database: daily, before every import and restore, and on request. Keeps the last BACKUP_KEEP."""
import re
import sqlite3
from datetime import datetime

from . import config, db

NAME_RE = re.compile(r"^goals-(\d{8}-\d{6})-([a-z]+)(?:-\d+)?\.db$")
REASONS = {"daily": "automatic", "manual": "manual", "import": "before import", "restore": "before restore"}


def create(reason: str = "manual") -> dict:
    reason = reason if reason in REASONS else "manual"
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = config.now().strftime("%Y%m%d-%H%M%S")
    path = config.BACKUP_DIR / f"goals-{stamp}-{reason}.db"
    n = 2
    while path.exists():
        path = config.BACKUP_DIR / f"goals-{stamp}-{reason}-{n}.db"
        n += 1
    with db._lock:
        dst = sqlite3.connect(path)
        try:
            db.conn().backup(dst)
        finally:
            dst.close()
    prune()
    return info(path)


def info(path) -> dict:
    m = NAME_RE.match(path.name)
    at = datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").isoformat() if m else None
    reason = m.group(2) if m else "manual"
    return {"name": path.name, "at": at, "reason": reason, "label": REASONS.get(reason, reason),
            "size": path.stat().st_size if path.exists() else 0}


def listing() -> list[dict]:
    if not config.BACKUP_DIR.exists():
        return []
    files = [p for p in config.BACKUP_DIR.iterdir() if NAME_RE.match(p.name)]
    return [info(p) for p in sorted(files, key=lambda p: p.name, reverse=True)]


def prune() -> None:
    for b in listing()[config.BACKUP_KEEP:]:
        (config.BACKUP_DIR / b["name"]).unlink(missing_ok=True)


def restore(name: str) -> dict:
    if not NAME_RE.match(name or ""):
        raise ValueError("backup non valido")
    src_path = config.BACKUP_DIR / name
    if not src_path.exists():
        raise FileNotFoundError("backup non trovato")
    safety = create("restore")
    with db._lock:
        src = sqlite3.connect(src_path)
        try:
            src.backup(db.conn())
        finally:
            src.close()
    return {"restored": name, "safety_backup": safety["name"]}
