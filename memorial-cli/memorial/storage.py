import os
import sqlite3
from pathlib import Path
from typing import Optional
from .models import KnowledgeItem


def _db_path() -> Path:
    env = os.environ.get("MEMORIAL_DB_PATH")
    if env:
        return Path(env)
    return Path.home() / ".memorial" / "data.db"


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_items (
                id              TEXT PRIMARY KEY,
                topic_id        TEXT NOT NULL,
                content_type    TEXT NOT NULL,
                title           TEXT NOT NULL,
                summary         TEXT NOT NULL,
                full_text       TEXT NOT NULL,
                source_url      TEXT,
                document_format TEXT,
                file_name       TEXT,
                created_at      INTEGER NOT NULL
            )
        """)


def is_empty() -> bool:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM knowledge_items").fetchone()[0] == 0


def get_items_by_ministry(topic_id: str) -> list[KnowledgeItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM knowledge_items WHERE topic_id = ? ORDER BY created_at DESC",
            (topic_id,),
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def get_all_items() -> list[KnowledgeItem]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM knowledge_items ORDER BY created_at DESC"
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def insert_item(item: KnowledgeItem) -> None:
    with _connect() as conn:
        conn.execute(
            """INSERT INTO knowledge_items
               (id, topic_id, content_type, title, summary, full_text,
                source_url, document_format, file_name, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.id, item.topic_id, item.content_type, item.title, item.summary,
             item.full_text, item.source_url, item.document_format,
             item.file_name, item.created_at),
        )


def update_item(item: KnowledgeItem) -> None:
    with _connect() as conn:
        conn.execute(
            """UPDATE knowledge_items SET
               topic_id=?, content_type=?, title=?, summary=?, full_text=?,
               source_url=?, document_format=?, file_name=?
               WHERE id=?""",
            (item.topic_id, item.content_type, item.title, item.summary,
             item.full_text, item.source_url, item.document_format,
             item.file_name, item.id),
        )


def delete_item(item_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM knowledge_items WHERE id = ?", (item_id,))


def approve_pending_item(item: KnowledgeItem, pending_id: str) -> None:
    """Insert the approved knowledge item and remove its pending record in a
    single transaction, so a crash between the two never leaves the item in
    both tables (or leaves neither if the connection is rolled back)."""
    with _connect() as conn:
        conn.execute(
            """INSERT INTO knowledge_items
               (id, topic_id, content_type, title, summary, full_text,
                source_url, document_format, file_name, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (item.id, item.topic_id, item.content_type, item.title, item.summary,
             item.full_text, item.source_url, item.document_format,
             item.file_name, item.created_at),
        )
        conn.execute("DELETE FROM pending_items WHERE id = ?", (pending_id,))


def search_items(query: str) -> list[KnowledgeItem]:
    pattern = f"%{query}%"
    with _connect() as conn:
        rows = conn.execute(
            """SELECT * FROM knowledge_items
               WHERE title LIKE ? OR summary LIKE ? OR full_text LIKE ?
               ORDER BY created_at DESC""",
            (pattern, pattern, pattern),
        ).fetchall()
    return [_row_to_item(r) for r in rows]


def _row_to_item(row: sqlite3.Row) -> KnowledgeItem:
    return KnowledgeItem(
        id=row["id"],
        topic_id=row["topic_id"],
        content_type=row["content_type"],
        title=row["title"],
        summary=row["summary"],
        full_text=row["full_text"],
        source_url=row["source_url"],
        document_format=row["document_format"],
        file_name=row["file_name"],
        created_at=row["created_at"],
    )
