"""Typer + Rich CLI for starting the WebSocket chat server and querying history."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from websocket_realtime_chat.config import ChatServerConfig
from websocket_realtime_chat.services.storage import ChatStorage
from websocket_realtime_chat.web import create_web_app

app = typer.Typer(
    name="ws-chat",
    help="Real-time WebSocket chat rooms with typing indicators and message history.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def rooms(db_path: Annotated[Path | None, typer.Option()] = None) -> None:
    """List persisted chat rooms and message counts."""
    cfg = ChatServerConfig.from_env()
    st = ChatStorage(db_path or cfg.db_path)
    table = Table(title="Chat Rooms")
    table.add_column("Room", style="cyan")
    table.add_column("Messages", justify="right", style="green")
    for name, cnt in st.room_counts().items():
        table.add_row(f"#{name}", str(cnt))
    console.print(table)


@app.command()
def history(
    room: Annotated[str, typer.Argument()] = "general",
    limit: Annotated[int, typer.Option()] = 25,
    db_path: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Print stored chat messages for a room."""
    cfg = ChatServerConfig.from_env()
    st = ChatStorage(db_path or cfg.db_path)
    for m in st.get_history(room, limit=limit):
        console.print(
            f"[dim]{m.created_at.strftime('%H:%M:%S')}[/dim] [cyan]{m.sender}[/cyan]: {m.body}"
        )


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:
    """Launch the FastAPI WebSocket chat server & UI."""
    uvicorn.run(create_web_app(), host=host, port=port)
