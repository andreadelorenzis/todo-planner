"""One-time migration from the old todo-planner: its open todos (data/todo.txt) become own todos of today."""
import re

from . import config, db, game

LINE = re.compile(r"^\s*-\s*\[ \]\s+(.+?)\s*$")


def old_todos() -> None:
    path = config.DATA_DIR / "todo.txt"
    if db.kv_get("migrated_todo_txt") or not path.exists():
        return
    seen, n = set(), 0
    for line in path.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if m and m.group(1).lower() not in seen:
            seen.add(m.group(1).lower())
            game.add_task(m.group(1), config.today().isoformat(), source="adhoc")
            n += 1
    db.kv_set("migrated_todo_txt", game.now_iso())
    if n:
        game.log("migrate", f"{n} todos from the old planner")
