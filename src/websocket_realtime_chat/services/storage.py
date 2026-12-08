"""SQLite persistence for WebSocket chat rooms, message history, and search."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from websocket_realtime_chat.models import ChatMessage


class ChatStorage:
    """Thread-safe SQLite repository for room message history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_room_id ON messages(room, id);
                """
            )

    def save_message(self, msg: ChatMessage) -> ChatMessage:
        """Insert a message into history and attach its auto-increment ID."""
        clean_room = msg.room.strip().lower().lstrip("#") or "general"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (room, sender, body, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (clean_room, msg.sender.strip(), msg.body, msg.created_at.isoformat()),
            )
            msg.id = cur.lastrowid
            msg.room = clean_room
        return msg

    def get_history(self, room: str, limit: int = 50) -> list[ChatMessage]:
        """Return the latest `limit` messages for `room` in chronological order."""
        clean_room = room.strip().lower().lstrip("#") or "general"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM messages WHERE room = ? ORDER BY id DESC LIMIT ?
                ) sub ORDER BY id ASC
                """,
                (clean_room, limit),
            ).fetchall()
        return [
            ChatMessage(
                id=r["id"],
                room=r["room"],
                sender=r["sender"],
                body=r["body"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def search_messages(
        self, query: str, room: str | None = None, limit: int = 50
    ) -> list[ChatMessage]:
        """Search persisted messages by case-insensitive substring."""
        clauses = ["body LIKE ?"]
        params: list[object] = [f"%{query}%"]
        if room:
            clauses.append("room = ?")
            params.append(room.strip().lower().lstrip("#"))
        sql = f"SELECT * FROM messages WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [
            ChatMessage(
                id=r["id"],
                room=r["room"],
                sender=r["sender"],
                body=r["body"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def room_counts(self) -> dict[str, int]:
        """Return `{room: message_count}` across all persisted rooms."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT room, COUNT(*) AS cnt FROM messages GROUP BY room ORDER BY cnt DESC"
            ).fetchall()
        return {r["room"]: int(r["cnt"]) for r in rows}
