"""Tests for WebSocket rooms, typing indicators, presence, history replay, & CLI."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from websocket_realtime_chat.cli import app as cli_app
from websocket_realtime_chat.config import ChatServerConfig
from websocket_realtime_chat.services.hub import RoomConnectionHub
from websocket_realtime_chat.services.storage import ChatStorage
from websocket_realtime_chat.web import create_web_app


class _FakeWebSocket:
    def __init__(self) -> None:
        self.accepted = False
        self.sent: list[dict[str, object]] = []

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, data: dict[str, object]) -> None:
        self.sent.append(data)


@pytest.mark.asyncio
async def test_hub_multiuser_typing_presence_and_isolation(tmp_path: Path) -> None:
    storage = ChatStorage(tmp_path / "hub.db")
    hub = RoomConnectionHub(storage=storage, history_limit=20)
    ws_alice = _FakeWebSocket()
    ws_bob = _FakeWebSocket()
    ws_carol = _FakeWebSocket()

    room_a = await hub.connect("eng", "alice", ws_alice)  # type: ignore[arg-type]
    room_b = await hub.connect("eng", "bob", ws_bob)  # type: ignore[arg-type]
    await hub.connect("random", "carol", ws_carol)  # type: ignore[arg-type]

    assert room_a == "eng" and room_b == "eng"
    assert any(
        ev.get("type") == "presence" and set(ev.get("users", [])) == {"alice", "bob"}  # type: ignore[arg-type]
        for ev in ws_alice.sent
    )

    # Typing broadcast stays within #eng (Carol in #random never sees it)
    await hub.handle_payload("eng", "alice", {"type": "typing", "is_typing": True})
    assert any(ev.get("type") == "typing" and ev.get("users") == ["alice"] for ev in ws_bob.sent)
    assert not any(ev.get("type") == "typing" for ev in ws_carol.sent)

    # Sending message clears typing state and broadcasts saved message
    await hub.handle_payload("eng", "alice", {"type": "message", "body": "Deploy ready"})
    assert any(
        ev.get("type") == "message" and ev["message"]["body"] == "Deploy ready"  # type: ignore[index]
        for ev in ws_bob.sent
    )
    assert ws_bob.sent[-2]["type"] == "typing"
    assert ws_bob.sent[-2]["users"] == []

    await hub.disconnect("eng", ws_bob)  # type: ignore[arg-type]
    assert any(
        ev.get("type") == "system" and "bob left #eng" in str(ev.get("message"))
        for ev in ws_alice.sent
    )


def test_fastapi_websocket_history_replay_search_and_cli(tmp_path: Path) -> None:
    cfg = ChatServerConfig(db_path=tmp_path / "chat.db", history_limit=20)
    client = TestClient(create_web_app(config=cfg))
    assert client.get("/").status_code == 200

    with client.websocket_connect("/ws/eng/alice") as ws_a:
        hist = ws_a.receive_json()
        assert hist["type"] == "history"
        assert hist["messages"] == []

        ws_a.send_json({"type": "typing", "is_typing": True})
        while True:
            ev = ws_a.receive_json()
            if ev["type"] == "typing":
                assert ev["users"] == ["alice"]
                break

        ws_a.send_json({"type": "message", "body": "Ship v0.1 today!"})
        while True:
            ev = ws_a.receive_json()
            if ev["type"] == "message":
                assert ev["message"]["body"] == "Ship v0.1 today!"
                break

    # New user joining #eng receives persisted message history replay
    with client.websocket_connect("/ws/eng/bob") as ws_b:
        replay = ws_b.receive_json()
        assert replay["type"] == "history"
        assert len(replay["messages"]) == 1
        assert replay["messages"][0]["body"] == "Ship v0.1 today!"

    assert client.get("/api/rooms/eng/history").json()["messages"][0]["sender"] == "alice"
    assert client.get("/api/search", params={"q": "Ship"}).json()["count"] == 1
    assert any(r["room"] == "eng" for r in client.get("/api/rooms").json()["rooms"])

    runner = CliRunner()
    res = runner.invoke(cli_app, ["history", "eng", "--db-path", str(cfg.db_path)])
    assert res.exit_code == 0
    assert "Ship v0.1 today!" in res.output
