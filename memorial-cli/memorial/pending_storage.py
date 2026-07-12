import sqlite3
from typing import Optional
from .models import PendingItem
from .storage import _connect


def init_pending_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_items (
                id                     TEXT PRIMARY KEY,
                source_feed_name       TEXT NOT NULL,
                source_url             TEXT NOT NULL,
                suggested_topic_id     TEXT,
                title                  TEXT NOT NULL,
                summary                TEXT NOT NULL,
                full_text              TEXT NOT NULL,
                classification_reason  TEXT,
                worth_reading_reason   TEXT,
                ai_status              TEXT NOT NULL,
                fetched_at             INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_feed_entries (
                feed_url       TEXT NOT NULL,
                entry_link     TEXT NOT NULL,
                first_seen_at  INTEGER NOT NULL,
                PRIMARY KEY (feed_url, entry_link)
            )
        """)


def count_pending() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM pending_items").fetchone()[0]


def get_pending_items() -> list[PendingItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pending_items ORDER BY fetched_at DESC"
        ).fetchall()
    return [_row_to_pending_item(r) for r in rows]


def get_pending_item(item_id: str) -> Optional[PendingItem]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM pending_items WHERE id = ?", (item_id,)
        ).fetchone()
    return _row_to_pending_item(row) if row else None


def insert_pending_item(item: PendingItem) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT INTO pending_items
               (id, source_feed_name, source_url, suggested_topic_id, title,
                summary, full_text, classification_reason, worth_reading_reason,
                ai_status, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.id, item.source_feed_name, item.source_url, item.suggested_topic_id,
             item.title, item.summary, item.full_text, item.classification_reason,
             item.worth_reading_reason, item.ai_status, item.fetched_at),
        )


def delete_pending_item(item_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM pending_items WHERE id = ?", (item_id,))


def is_entry_seen(feed_url: str, entry_link: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_feed_entries WHERE feed_url = ? AND entry_link = ?",
            (feed_url, entry_link),
        ).fetchone()
    return row is not None


def mark_entry_seen(feed_url: str, entry_link: str, first_seen_at: int) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO seen_feed_entries (feed_url, entry_link, first_seen_at)
               VALUES (?, ?, ?)""",
            (feed_url, entry_link, first_seen_at),
        )


def _row_to_pending_item(row: sqlite3.Row) -> PendingItem:
    return PendingItem(
        id=row["id"],
        source_feed_name=row["source_feed_name"],
        source_url=row["source_url"],
        suggested_topic_id=row["suggested_topic_id"],
        title=row["title"],
        summary=row["summary"],
        full_text=row["full_text"],
        classification_reason=row["classification_reason"],
        worth_reading_reason=row["worth_reading_reason"],
        ai_status=row["ai_status"],
        fetched_at=row["fetched_at"],
    )
