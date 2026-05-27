# core/storage.py
"""
SQLite persistence layer for tasks.
"""
import os
import logging
import sqlite3
from contextlib import contextmanager
from typing import Iterable, Tuple, Optional

logger = logging.getLogger(__name__)

DB_PATH = os.environ.get(
    "SMART_TODO_DB",
    os.path.join(os.path.dirname(__file__), "..", "smart_todo.db"),
)
DB_PATH = os.path.abspath(DB_PATH)

# Module-level guard so init_db() only runs the full check once per process
_initialized = False


@contextmanager
def _conn(readonly: bool = False):
    """Yield a SQLite connection; auto-commits writes, skips commit for reads."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    try:
        yield conn
    finally:
        if not readonly:
            conn.commit()
        conn.close()


def _table_exists(conn) -> bool:
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'"
    )
    return cur.fetchone() is not None


def _migrate_if_needed(conn):
    """Add any missing columns to an existing 'tasks' table."""
    cur = conn.execute("PRAGMA table_info(tasks)")
    cols = {row[1] for row in cur.fetchall()}
    wanted = {"id", "text", "category", "deadline", "entities", "source", "created_at", "completed"}
    missing = wanted - cols
    if not missing:
        return

    if _table_exists(conn):
        if "entities" in missing:
            conn.execute("ALTER TABLE tasks ADD COLUMN entities TEXT")
        if "source" in missing:
            conn.execute("ALTER TABLE tasks ADD COLUMN source TEXT")
        if "created_at" in missing:
            conn.execute(
                "ALTER TABLE tasks ADD COLUMN created_at TEXT DEFAULT (datetime('now'))"
            )
        if "completed" in missing:
            conn.execute("ALTER TABLE tasks ADD COLUMN completed INTEGER DEFAULT 0")


def init_db():
    """Create the tasks table if it doesn't exist; run migrations once."""
    global _initialized
    if _initialized:
        return
    with _conn() as conn:
        if not _table_exists(conn):
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    category TEXT,
                    deadline TEXT,              -- 'YYYY-MM-DD HH:MM'
                    entities TEXT,              -- JSON string
                    source TEXT,                -- typed / ocr / pdf / typed-bulk
                    created_at TEXT DEFAULT (datetime('now')),
                    completed INTEGER DEFAULT 0
                )
                """
            )
        _migrate_if_needed(conn)
    _initialized = True


def insert_task(
    text: str,
    category: str,
    deadline: str,
    entities_json: str,
    source: str = "typed",
) -> int:
    """Insert a new task and return its row ID."""
    init_db()
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (text, category, deadline, entities, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (text, category, deadline or "", entities_json or "{}", source or "typed"),
        )
        return cur.lastrowid


def update_task(
    task_id: int,
    text: str,
    category: str,
    deadline: str,
    entities_json: str,
):
    """Update an existing task by ID."""
    init_db()
    with _conn() as conn:
        conn.execute(
            "UPDATE tasks SET text=?, category=?, deadline=?, entities=? WHERE id=?",
            (text, category, deadline or "", entities_json or "{}", int(task_id)),
        )


def delete_task(task_id: int):
    """Delete a task by ID."""
    init_db()
    with _conn() as conn:
        conn.execute("DELETE FROM tasks WHERE id=?", (int(task_id),))


def list_tasks(limit: Optional[int] = None) -> Iterable[Tuple]:
    """Return all tasks, newest first. Optionally limit the count.
    Columns: id, text, category, deadline, entities, source, created_at, completed
    """
    init_db()
    with _conn(readonly=True) as conn:
        if limit is None:
            rows = conn.execute(
                "SELECT id, text, category, deadline, entities, source, created_at, completed "
                "FROM tasks ORDER BY id DESC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, text, category, deadline, entities, source, created_at, completed "
                "FROM tasks ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
    return rows


def complete_task(task_id: int, completed: bool = True):
    """Mark a task as completed (or undo it)."""
    init_db()
    with _conn() as conn:
        conn.execute(
            "UPDATE tasks SET completed=? WHERE id=?",
            (1 if completed else 0, int(task_id)),
        )
