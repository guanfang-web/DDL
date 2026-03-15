from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from app.models import Event, EventGroup, ReviewEntry


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS event_groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    due_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    priority INTEGER NOT NULL DEFAULT 3,
                    group_id INTEGER,
                    folder_path TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(group_id) REFERENCES event_groups(id)
                );

                CREATE INDEX IF NOT EXISTS idx_events_due_at ON events(due_at);
                CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
                CREATE INDEX IF NOT EXISTS idx_events_group_id ON events(group_id);

                CREATE TABLE IF NOT EXISTS review_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    review_date TEXT NOT NULL UNIQUE,
                    status_color TEXT NOT NULL DEFAULT 'blue',
                    done_today TEXT NOT NULL DEFAULT '',
                    plan_tomorrow TEXT NOT NULL DEFAULT '',
                    ideas TEXT NOT NULL DEFAULT '',
                    summary_line TEXT NOT NULL DEFAULT '',
                    llm_summarized_at TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_review_entries_date ON review_entries(review_date DESC);

                CREATE TABLE IF NOT EXISTS app_usage_stats (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    prompt_tokens_total INTEGER NOT NULL DEFAULT 0,
                    completion_tokens_total INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self._migrate_if_needed(conn)

    def _migrate_if_needed(self, conn: sqlite3.Connection) -> None:
        cols = {str(row["name"]).lower() for row in conn.execute("PRAGMA table_info(events)").fetchall()}
        if "folder_path" not in cols:
            conn.execute("ALTER TABLE events ADD COLUMN folder_path TEXT")
        conn.execute(
            """
            INSERT INTO app_usage_stats(id, prompt_tokens_total, completion_tokens_total, updated_at)
            VALUES (1, 0, 0, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (datetime.now().isoformat(timespec="seconds"),),
        )

    def list_groups(self) -> list[EventGroup]:
        with self._conn() as conn:
            rows = conn.execute("SELECT id, name, summary FROM event_groups ORDER BY name").fetchall()
        return [EventGroup(id=row["id"], name=row["name"], summary=row["summary"]) for row in rows]

    def get_or_create_group(self, name: str, summary: str = "") -> int:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("group name cannot be empty")
        with self._conn() as conn:
            row = conn.execute("SELECT id FROM event_groups WHERE name = ?", (clean_name,)).fetchone()
            if row:
                return int(row["id"])
            cur = conn.execute(
                "INSERT INTO event_groups(name, summary) VALUES (?, ?)",
                (clean_name, summary.strip()),
            )
            return int(cur.lastrowid)

    def add_event(
        self,
        title: str,
        due_at: datetime,
        description: str = "",
        status: str = "open",
        priority: int = 3,
        group_id: Optional[int] = None,
        folder_path: Optional[str] = None,
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO events(
                    title, description, due_at, status, priority, group_id, folder_path, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title.strip(),
                    description.strip(),
                    due_at.isoformat(timespec="seconds"),
                    status,
                    int(priority),
                    group_id,
                    folder_path,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_event(self, event_id: int) -> Event | None:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    e.id, e.title, e.description, e.due_at, e.status, e.priority,
                    e.group_id, COALESCE(g.name, 'General') AS group_name, e.folder_path
                FROM events e
                LEFT JOIN event_groups g ON g.id = e.group_id
                WHERE e.id = ?
                """,
                (event_id,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_event(row)

    def get_event_by_folder_path(self, folder_path: str) -> Event | None:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    e.id, e.title, e.description, e.due_at, e.status, e.priority,
                    e.group_id, COALESCE(g.name, 'General') AS group_name, e.folder_path
                FROM events e
                LEFT JOIN event_groups g ON g.id = e.group_id
                WHERE e.folder_path = ?
                LIMIT 1
                """,
                (folder_path,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_event(row)

    def list_upcoming(self, limit: int = 8) -> list[Event]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    e.id, e.title, e.description, e.due_at, e.status, e.priority,
                    e.group_id, COALESCE(g.name, 'General') AS group_name, e.folder_path
                FROM events e
                LEFT JOIN event_groups g ON g.id = e.group_id
                WHERE e.status != 'done'
                ORDER BY e.due_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def list_recent_done(self, limit: int = 12) -> list[Event]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    e.id, e.title, e.description, e.due_at, e.status, e.priority,
                    e.group_id, COALESCE(g.name, 'General') AS group_name, e.folder_path
                FROM events e
                LEFT JOIN event_groups g ON g.id = e.group_id
                WHERE e.status = 'done'
                ORDER BY e.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def list_all_open(self) -> list[Event]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT
                    e.id, e.title, e.description, e.due_at, e.status, e.priority,
                    e.group_id, COALESCE(g.name, 'General') AS group_name, e.folder_path
                FROM events e
                LEFT JOIN event_groups g ON g.id = e.group_id
                WHERE e.status != 'done'
                ORDER BY e.due_at ASC
                """
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def count_open_events(self) -> int:
        with self._conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM events WHERE status != 'done'").fetchone()
        return int(row["c"]) if row else 0

    def count_events(self) -> int:
        with self._conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM events").fetchone()
        return int(row["c"]) if row else 0

    def mark_done(self, event_id: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE events SET status = 'done', updated_at = ? WHERE id = ?",
                (datetime.now().isoformat(timespec="seconds"), event_id),
            )

    def delete_event(self, event_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM events WHERE id = ?", (event_id,))

    def update_folder_path(self, event_id: int, folder_path: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE events SET folder_path = ?, updated_at = ? WHERE id = ?",
                (folder_path, datetime.now().isoformat(timespec="seconds"), event_id),
            )

    def update_event_core(self, event_id: int, title: str, due_at: datetime, group_id: int | None) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE events
                SET title = ?, due_at = ?, group_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    title.strip(),
                    due_at.isoformat(timespec="seconds"),
                    group_id,
                    datetime.now().isoformat(timespec="seconds"),
                    event_id,
                ),
            )

    def update_event_group(self, event_id: int, group_id: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE events SET group_id = ?, updated_at = ? WHERE id = ?",
                (group_id, datetime.now().isoformat(timespec="seconds"), event_id),
            )

    def import_event(
        self,
        title: str,
        due_at: datetime,
        status: str,
        group_id: int | None,
        folder_path: str,
        preferred_id: int | None = None,
        description: str = "",
        priority: int = 3,
    ) -> tuple[int, bool]:
        now = datetime.now().isoformat(timespec="seconds")
        normalized_due = due_at.isoformat(timespec="seconds")
        clean_title = title.strip()
        with self._conn() as conn:
            row = None
            if preferred_id:
                row = conn.execute("SELECT id FROM events WHERE id = ?", (preferred_id,)).fetchone()
            if not row:
                row = conn.execute("SELECT id FROM events WHERE folder_path = ?", (folder_path,)).fetchone()
            if not row:
                row = conn.execute(
                    """
                    SELECT id
                    FROM events
                    WHERE title = ? AND due_at = ? AND status = ? AND COALESCE(group_id, -1) = COALESCE(?, -1)
                    ORDER BY id
                    LIMIT 1
                    """,
                    (clean_title, normalized_due, status, group_id),
                ).fetchone()

            if row:
                event_id = int(row["id"])
                conn.execute(
                    """
                    UPDATE events
                    SET title = ?, description = ?, due_at = ?, status = ?, priority = ?, group_id = ?, folder_path = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_title,
                        description.strip(),
                        normalized_due,
                        status,
                        int(priority),
                        group_id,
                        folder_path,
                        now,
                        event_id,
                    ),
                )
                return event_id, False

            cur = conn.execute(
                """
                INSERT INTO events(
                    title, description, due_at, status, priority, group_id, folder_path, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_title,
                    description.strip(),
                    normalized_due,
                    status,
                    int(priority),
                    group_id,
                    folder_path,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid), True

    def get_usage_totals(self) -> tuple[int, int]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT prompt_tokens_total, completion_tokens_total FROM app_usage_stats WHERE id = 1"
            ).fetchone()
        if not row:
            return 0, 0
        return int(row["prompt_tokens_total"]), int(row["completion_tokens_total"])

    def set_usage_totals(self, prompt_tokens_total: int, completion_tokens_total: int) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO app_usage_stats(id, prompt_tokens_total, completion_tokens_total, updated_at)
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    prompt_tokens_total = excluded.prompt_tokens_total,
                    completion_tokens_total = excluded.completion_tokens_total,
                    updated_at = excluded.updated_at
                """,
                (
                    int(prompt_tokens_total),
                    int(completion_tokens_total),
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        return str(row["value"])

    def set_setting(self, key: str, value: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    def get_int_setting(self, key: str, default: int) -> int:
        value = self.get_setting(key)
        if value is None:
            return int(default)
        try:
            return int(value)
        except ValueError:
            return int(default)

    def add_or_update_review_entry(
        self,
        review_date: date,
        done_today: str,
        plan_tomorrow: str,
        ideas: str,
        status_color: str = "blue",
        summary_line: str = "",
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id, created_at FROM review_entries WHERE review_date = ?",
                (review_date.isoformat(),),
            ).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE review_entries
                    SET status_color = ?, done_today = ?, plan_tomorrow = ?, ideas = ?, summary_line = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status_color,
                        done_today,
                        plan_tomorrow,
                        ideas,
                        summary_line,
                        now,
                        int(row["id"]),
                    ),
                )
                return int(row["id"])

            cur = conn.execute(
                """
                INSERT INTO review_entries(
                    review_date, status_color, done_today, plan_tomorrow, ideas, summary_line, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_date.isoformat(),
                    status_color,
                    done_today,
                    plan_tomorrow,
                    ideas,
                    summary_line,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_review_entry(self, entry_id: int) -> ReviewEntry | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM review_entries WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            return None
        return self._row_to_review(row)

    def get_review_entry_by_date(self, review_date: date) -> ReviewEntry | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM review_entries WHERE review_date = ?",
                (review_date.isoformat(),),
            ).fetchone()
        if not row:
            return None
        return self._row_to_review(row)

    def list_review_entries(self, limit: int) -> list[ReviewEntry]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM review_entries
                ORDER BY review_date DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_review(row) for row in rows]

    def list_all_review_entries(self) -> list[ReviewEntry]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM review_entries ORDER BY review_date DESC").fetchall()
        return [self._row_to_review(row) for row in rows]

    def count_review_entries(self) -> int:
        with self._conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM review_entries").fetchone()
        return int(row["c"]) if row else 0

    def set_review_summary(self, entry_id: int, summary_line: str, llm_summarized_at: datetime | None) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE review_entries
                SET summary_line = ?, llm_summarized_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    summary_line.strip(),
                    llm_summarized_at.isoformat(timespec="seconds") if llm_summarized_at else None,
                    datetime.now().isoformat(timespec="seconds"),
                    entry_id,
                ),
            )

    def set_review_color(self, entry_id: int, status_color: str) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE review_entries
                SET status_color = ?, updated_at = ?
                WHERE id = ?
                """,
                (status_color, datetime.now().isoformat(timespec="seconds"), entry_id),
            )

    def delete_review_entry(self, entry_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM review_entries WHERE id = ?", (entry_id,))

    def save_review_entry(
        self,
        entry_id: int,
        review_date: date,
        done_today: str,
        plan_tomorrow: str,
        ideas: str,
        status_color: str,
        summary_line: str,
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as conn:
            current = None
            if entry_id > 0:
                current = conn.execute(
                    "SELECT id, review_date FROM review_entries WHERE id = ?",
                    (entry_id,),
                ).fetchone()

            conflict = conn.execute(
                "SELECT id FROM review_entries WHERE review_date = ?",
                (review_date.isoformat(),),
            ).fetchone()

            if current and str(current["review_date"]) != review_date.isoformat():
                conn.execute("DELETE FROM review_entries WHERE id = ?", (entry_id,))
                entry_id = 0

            if conflict and int(conflict["id"]) != entry_id:
                conn.execute(
                    """
                    UPDATE review_entries
                    SET status_color = ?, done_today = ?, plan_tomorrow = ?, ideas = ?, summary_line = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status_color,
                        done_today,
                        plan_tomorrow,
                        ideas,
                        summary_line,
                        now,
                        int(conflict["id"]),
                    ),
                )
                return int(conflict["id"])

            if entry_id > 0:
                conn.execute(
                    """
                    UPDATE review_entries
                    SET review_date = ?, status_color = ?, done_today = ?, plan_tomorrow = ?, ideas = ?, summary_line = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        review_date.isoformat(),
                        status_color,
                        done_today,
                        plan_tomorrow,
                        ideas,
                        summary_line,
                        now,
                        entry_id,
                    ),
                )
                return entry_id

            cur = conn.execute(
                """
                INSERT INTO review_entries(
                    review_date, status_color, done_today, plan_tomorrow, ideas, summary_line, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_date.isoformat(),
                    status_color,
                    done_today,
                    plan_tomorrow,
                    ideas,
                    summary_line,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Event:
        return Event(
            id=int(row["id"]),
            title=str(row["title"]),
            description=str(row["description"]),
            due_at=datetime.fromisoformat(str(row["due_at"])),
            status=str(row["status"]),
            priority=int(row["priority"]),
            group_id=row["group_id"],
            group_name=str(row["group_name"]),
            folder_path=row["folder_path"],
        )

    @staticmethod
    def _row_to_review(row: sqlite3.Row) -> ReviewEntry:
        summarized_at = row["llm_summarized_at"]
        return ReviewEntry(
            id=int(row["id"]),
            review_date=date.fromisoformat(str(row["review_date"])),
            status_color=str(row["status_color"]),
            done_today=str(row["done_today"]),
            plan_tomorrow=str(row["plan_tomorrow"]),
            ideas=str(row["ideas"]),
            summary_line=str(row["summary_line"]),
            llm_summarized_at=datetime.fromisoformat(str(summarized_at)) if summarized_at else None,
            created_at=datetime.fromisoformat(str(row["created_at"])),
            updated_at=datetime.fromisoformat(str(row["updated_at"])),
        )
