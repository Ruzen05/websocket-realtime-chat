"""Configuration settings for WebSocket Real-Time Chat."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class ChatServerConfig(BaseModel):
    """Database path and replay history limit."""

    db_path: Path = Field(default_factory=lambda: Path("data/ws_chat.db"))
    history_limit: int = Field(default=50, ge=1, le=500)

    @classmethod
    def from_env(cls) -> ChatServerConfig:
        """Load configuration from environment variables."""
        return cls(
            db_path=Path(os.getenv("WS_CHAT_DB_PATH", "data/ws_chat.db")),
            history_limit=int(os.getenv("WS_CHAT_HISTORY_LIMIT", "50")),
        )
