"""Pydantic domain models for persisted chat messages and WebSocket events."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Persisted chat message stored in SQLite and broadcast to room members."""

    id: int | None = None
    room: str
    sender: str
    body: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RoomSummary(BaseModel):
    """Overview of active and historical rooms."""

    room: str
    online_users: list[str] = Field(default_factory=list)
    message_count: int = 0
