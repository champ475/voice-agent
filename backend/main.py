"""Loan voice demo backend.

  /mcp         MCP server (streamable HTTP)  <- ElevenLabs agent calls tools here
  /ws          WebSocket                     -> pushes state to the phone
  /api/*       REST                          <- the phone's normal (touch) actions
  /voice       small page loaded in the app's WebView; talks to ElevenLabs
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from hub import act, expiry_loop, manager, session
from mcp_server import mcp

STATIC = Path(__file__).parent / "static"
AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID", "")

# stateless: every MCP request stands alone, so it works behind free hosting that may restart or sleep.
# host_origin_protection off: the public hostname (e.g. *.onrender.com) must be accepted.
mcp_app = mcp.http_app(path="/mcp", stateless_http=True, host_origin_protection=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        task = asyncio.create_task(expiry_loop())
        yield
        task.cancel()


app = FastAPI(title="Loan voice demo", lifespan=lifespan)


# ---------- REST (touch UI) ----------
class Amount(BaseModel):
    amount: int


class Change(BaseModel):
    change: int


class Tenure(BaseModel):
    tenure: int | None = None


async def rest(fn, *args):
    ok, message = await act(fn, *args, source="app")
    return {"ok": ok, "message": message, "state": session.snapshot()}


@app.get("/health")
async def health():
    return {"status": "ok", "voice_configured": bool(AGENT_ID)}


@app.get("/api/state")
async def get_state():
    return session.snapshot()


@app.get("/api/audit")
async def audit():
    return session.audit


@app.post("/api/amount")
async def set_amount(b: Amount):
    return await rest(session.set_amount, b.amount)


@app.post("/api/adjust")
async def adjust(b: Change):
    return await rest(session.adjust_amount, b.change)


@app.post("/api/select")
async def select(b: Tenure):
    return await rest(session.select_offer, b.tenure)


@app.post("/api/details")
async def details(b: Tenure):
    return await rest(session.open_details, b.tenure)


@app.post("/api/all-offers")
async def all_offers():
    return await rest(session.show_all_offers)


@app.post("/api/back")
async def back():
    return await rest(session.go_back)


@app.post("/api/request/{action}")
async def request_action(action: str):
    return await rest(session.request_action, "exit" if action == "exit" else "continue")


@app.post("/api/confirm")
async def confirm():
    return await rest(session.confirm_pending)


@app.post("/api/cancel")
async def cancel():
    return await rest(session.cancel_pending)


@app.post("/api/reopen")
async def reopen():
    return await rest(session.back_to_offers)


@app.post("/api/reset")
async def reset():
    return await rest(session.reset)


# ---------- live sync ----------
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # the phone sends nothing; this just detects disconnects
    except WebSocketDisconnect:
        manager.disconnect(ws)


# ---------- voice page for the WebView ----------
def _page(name: str, conn: str) -> HTMLResponse:
    html = (STATIC / name).read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__AGENT_ID__", AGENT_ID).replace("__CONN__", conn))


@app.get("/voice", response_class=HTMLResponse)
async def voice(conn: str = "websocket"):
    return _page("voice.html", "webrtc" if conn == "webrtc" else "websocket")


@app.get("/voice-widget", response_class=HTMLResponse)
async def voice_widget():
    return _page("voice_widget.html", "")


@app.get("/", response_class=HTMLResponse)
async def home():
    return (
        "<body style='font-family:sans-serif;background:#111;color:#eee;padding:24px'>"
        "<h3>Loan voice demo backend</h3><p>MCP endpoint: <code>/mcp</code></p>"
        "<p><a style='color:#b57bff' href='/health'>/health</a> · <a style='color:#b57bff' href='/api/state'>/api/state</a> · "
        "<a style='color:#b57bff' href='/api/audit'>/api/audit</a></p></body>"
    )


# MCP last so the routes above win; it only answers /mcp
app.mount("/", mcp_app)
