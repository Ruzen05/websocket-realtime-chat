"""In-memory multi-room WebSocket connection hub managing presence & typing state."""

from __future__ import annotations

import contextlib
from collections import defaultdict

from fastapi import WebSocket

from websocket_realtime_chat.models import ChatMessage, RoomSummary
from websocket_realtime_chat.services.storage import ChatStorage


class RoomConnectionHub:
    """Broadcasts room chats, typing indicators, presence updates, & history replays."""

    def __init__(self, storage: ChatStorage, history_limit: int = 50) -> None:
        self.storage = storage
        self.history_limit = history_limit
        self._rooms: dict[str, dict[WebSocket, str]] = defaultdict(dict)
        self._typing: dict[str, set[str]] = defaultdict(set)

    async def connect(self, room: str, username: str, websocket: WebSocket) -> str:
        """Accept connection, replay history, register user, and broadcast presence."""
        clean_room = room.strip().lower().lstrip("#") or "general"
        clean_user = username.strip() or "guest"
        await websocket.accept()

        self._rooms[clean_room][websocket] = clean_user
        history = self.storage.get_history(clean_room, limit=self.history_limit)
        await websocket.send_json(
            {
                "type": "history",
                "room": clean_room,
                "messages": [m.model_dump(mode="json") for m in history],
            }
        )

        await self.broadcast(
            clean_room,
            {"type": "system", "room": clean_room, "message": f"{clean_user} joined #{clean_room}"},
        )
        await self._broadcast_presence(clean_room)
        return clean_room

    async def disconnect(self, room: str, websocket: WebSocket) -> None:
        """Remove disconnected socket, clear typing indicator, & notify room."""
        users = self._rooms.get(room)
        if not users or websocket not in users:
            return
        username = users.pop(websocket)
        self._typing[room].discard(username)
        if not users:
            self._rooms.pop(room, None)
            self._typing.pop(room, None)
        else:
            await self.broadcast(
                room,
                {"type": "system", "room": room, "message": f"{username} left #{room}"},
            )
            await self._broadcast_typing(room)
            await self._broadcast_presence(room)

    async def handle_payload(self, room: str, username: str, data: dict[str, object]) -> None:
        """Route incoming JSON event (`message` or `typing`) across room members."""
        ev_type = str(data.get("type", "message")).lower()
        if ev_type == "typing":
            is_typing = bool(data.get("is_typing", False))
            if is_typing:
                self._typing[room].add(username)
            else:
                self._typing[room].discard(username)
            await self._broadcast_typing(room)
            return

        body = str(data.get("body", "")).strip()
        if not body:
            return

        # Clear sender's typing status once message is posted
        if username in self._typing[room]:
            self._typing[room].discard(username)
            await self._broadcast_typing(room)

        saved = self.storage.save_message(ChatMessage(room=room, sender=username, body=body))
        await self.broadcast(
            room,
            {
                "type": "message",
                "room": room,
                "message": saved.model_dump(mode="json"),
            },
        )

    async def _broadcast_presence(self, room: str) -> None:
        online = sorted(set(self._rooms.get(room, {}).values()))
        await self.broadcast(room, {"type": "presence", "room": room, "users": online})

    async def _broadcast_typing(self, room: str) -> None:
        typing_users = sorted(self._typing.get(room, set()))
        await self.broadcast(room, {"type": "typing", "room": room, "users": typing_users})

    async def broadcast(self, room: str, payload: dict[str, object]) -> None:
        """Send JSON payload to every active WebSocket in `room`."""
        for ws in list(self._rooms.get(room, {}).keys()):
            with contextlib.suppress(Exception):
                await ws.send_json(payload)

    def list_rooms(self) -> list[RoomSummary]:
        """Combine active in-memory rooms and persisted message counts."""
        counts = self.storage.room_counts()
        all_names = sorted(set(counts.keys()) | set(self._rooms.keys()) | {"general"})
        return [
            RoomSummary(
                room=name,
                online_users=sorted(set(self._rooms.get(name, {}).values())),
                message_count=counts.get(name, 0),
            )
            for name in all_names
        ]
