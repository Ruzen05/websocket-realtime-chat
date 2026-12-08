# websocket-realtime-chat

[![CI](https://github.com/Ruzen05/websocket-realtime-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Ruzen05/websocket-realtime-chat/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A real-time multi-room WebSocket chat application built with FastAPI and SQLite, featuring instant room switching, live typing indicators, online user presence rosters, automatic message history replay upon joining, message search API, and an interactive browser client UI.

## Architecture

```mermaid
flowchart LR
    Browser["WebSocket Clients (/ws/{room}/{user})"] <--> Hub["RoomConnectionHub (Presence & Typing State)"]
    Hub --> Broadcast["Room Broadcast (Messages / Typing / Join-Leave)"]
    Hub <--> SQLite["SQLite Persistent History & Replay"]
    SQLite --> REST["REST History & Search API (/api/rooms, /api/search)"]
```

## Quickstart

```bash
uv sync --dev

# Launch WebSocket chat server & browser client at http://127.0.0.1:8000
uv run ws-chat serve

# Inspect stored chat rooms & message logs via CLI
uv run ws-chat rooms
uv run ws-chat history general
```

## Running Tests

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
```
