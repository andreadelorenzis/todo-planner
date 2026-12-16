import shutil
from datetime import datetime
from pathlib import Path

import pytest

from planner import config, db

FIXTURE = Path(__file__).parent / "fixtures" / "goals.md"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """No real AI, no scheduler; database, backups and note in a temporary folder; a fixed 'now'."""
    db.close()
    note = tmp_path / "goals.md"
    shutil.copy(FIXTURE, note)
    monkeypatch.setattr(config, "CLAUDE_ENABLED", False)
    monkeypatch.setattr(config, "AI_PROVIDER", "claude")
    monkeypatch.setattr(config, "SCHEDULER", False)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "goals.db")
    monkeypatch.setattr(config, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(config, "GOALS_NOTE", note)
    monkeypatch.setattr(config, "ACCESS_TOKEN", "t0k")
    monkeypatch.setattr(config, "MCP_TOKEN", "t0k")
    clock = {"now": datetime(2030, 12, 14, 10, 0, tzinfo=config.LOCAL_TZ)}
    monkeypatch.setattr(config, "now", lambda: clock["now"])
    yield {"note": note, "clock": clock}
    db.close()
