"""FastAPI WebSocket server, interactive browser chat client, and history API."""

from __future__ import annotations

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from websocket_realtime_chat.config import ChatServerConfig
from websocket_realtime_chat.services.hub import RoomConnectionHub
from websocket_realtime_chat.services.storage import ChatStorage


def create_web_app(config: ChatServerConfig | None = None) -> FastAPI:
    """Create the FastAPI Real-Time WebSocket Chat application."""
    cfg = config or ChatServerConfig.from_env()
    storage = ChatStorage(cfg.db_path)
    hub = RoomConnectionHub(storage=storage, history_limit=cfg.history_limit)
    app = FastAPI(title="WebSocket Real-Time Chat", version="0.1.0")
    app.state.hub = hub
    app.state.storage = storage

    @app.get("/", response_class=HTMLResponse)
    def chat_ui() -> str:
        return """<!doctype html>
<html><head><meta charset="utf-8"><title>WebSocket Real-Time Chat</title>
<style>
body{font-family:system-ui,sans-serif;max-width:900px;margin:1.5rem auto;padding:0 1rem;
background:#0f172a;color:#e2e8f0}.bar{display:flex;gap:.5rem;margin-bottom:.75rem}
input,button{padding:.5rem;border-radius:6px;border:1px solid #334155;
background:#1e293b;color:#f8fafc}
#log{height:340px;overflow-y:auto;background:#020617;padding:1rem;border-radius:8px;
border:1px solid #334155;margin-bottom:.5rem}#typing{height:20px;font-size:.85rem;color:#38bdf8}
</style></head><body>
<h1>Real-Time WebSocket Chat</h1>
<div class="bar">
  <input id="room" value="general" placeholder="Room" />
  <input id="user" value="alice" placeholder="Username" />
  <button onclick="connect()">Join Room</button>
  <span id="presence" style="align-self:center;color:#94a3b8"></span>
</div>
<div id="log"></div>
<div id="typing"></div>
<div class="bar">
  <input id="msg" style="flex:1" placeholder="Type a message..." oninput="sendTyping()" />
  <button onclick="sendMsg()">Send</button>
</div>
<script>
let ws = null, typingTimer = null;
function addLine(txt){const el=document.getElementById('log');const p=document.createElement('div');
p.textContent=txt;el.appendChild(p);el.scrollTop=el.scrollHeight;}
function connect(){
  if(ws) ws.close();
  const r=document.getElementById('room').value||'general';
  const u=document.getElementById('user').value||'guest';
  const proto=location.protocol==='https:'?'wss':'ws';
  ws=new WebSocket(`${proto}://${location.host}/ws/${r}/${u}`);
  document.getElementById('log').innerHTML='';
  ws.onmessage=(e)=>{
    const d=JSON.parse(e.data);
    if(d.type==='history') d.messages.forEach(m=>addLine(`[${m.sender}] ${m.body}`));
    else if(d.type==='message') addLine(`[${d.message.sender}] ${d.message.body}`);
    else if(d.type==='system') addLine(`* ${d.message}`);
    else if(d.type==='presence') {
      document.getElementById('presence').textContent='Online: '+d.users.join(', ');
    }
    else if(d.type==='typing') {
      document.getElementById('typing').textContent=d.users.length
        ? d.users.join(', ')+' typing...' : '';
    }
  };
}
function sendTyping(){
  if(!ws||ws.readyState!==1) return;
  ws.send(JSON.stringify({type:'typing',is_typing:true}));
  clearTimeout(typingTimer);
  typingTimer=setTimeout(()=>{
    if(ws&&ws.readyState===1) ws.send(JSON.stringify({type:'typing',is_typing:false}));
  },1200);
}
function sendMsg(){
  const inp=document.getElementById('msg');
  if(ws&&ws.readyState===1&&inp.value.trim()){
    ws.send(JSON.stringify({type:'message',body:inp.value}));
    inp.value='';
  }
}
</script></body></html>"""

    @app.websocket("/ws/{room}/{username}")
    async def ws_room(websocket: WebSocket, room: str, username: str) -> None:
        clean_room = await hub.connect(room, username, websocket)
        clean_user = username.strip() or "guest"
        try:
            while True:
                payload = await websocket.receive_json()
                if isinstance(payload, dict):
                    await hub.handle_payload(clean_room, clean_user, payload)
        except WebSocketDisconnect:
            await hub.disconnect(clean_room, websocket)

    @app.get("/api/rooms")
    def list_rooms() -> dict[str, object]:
        return {"rooms": [r.model_dump(mode="json") for r in hub.list_rooms()]}

    @app.get("/api/rooms/{room}/history")
    def room_history(room: str, limit: int = 50) -> dict[str, object]:
        msgs = storage.get_history(room, limit=limit)
        return {"room": room, "messages": [m.model_dump(mode="json") for m in msgs]}

    @app.get("/api/search")
    def search_chat(q: str, room: str | None = None) -> dict[str, object]:
        hits = storage.search_messages(q, room=room)
        return {"count": len(hits), "messages": [m.model_dump(mode="json") for m in hits]}

    return app
