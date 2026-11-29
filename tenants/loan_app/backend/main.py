"""Loan app backend (the TENANT's own backend). Owns all loan data and rules.

  /api/*          REST used by the phone for touch actions and by the app's voice handlers (same code path)
  /ws             WebSocket that pushes state to the phone
  /api/voice-session   mints a voice session at the voice platform (the API key stays here, never in the app)
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import platform_client
from hub import act, manager, session


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(platform_client.register_with_retry())   # tell the platform what this app can do
    yield
    task.cancel()


app = FastAPI(title="Loan app backend", lifespan=lifespan)


class Amount(BaseModel):
    amount: int


class Change(BaseModel):
    change: int


class Tenure(BaseModel):
    tenure: int | None = None


async def rest(fn, source: str, *args):
    ok, message = await act(fn, *args, source=source)
    return {"ok": ok, "message": message, "state": session.snapshot()}


def src(x_source: str | None) -> str:
    return "voice" if x_source == "voice" else "app"


@app.get("/health")
async def health():
    return {"status": "ok", "platform_registered": platform_client.state["registered"]}


@app.get("/api/state")
async def get_state():
    return session.snapshot()


@app.get("/api/audit")
async def audit():
    return session.audit


@app.post("/api/amount")
async def set_amount(b: Amount, x_source: str = Header(None)):
    return await rest(session.set_amount, src(x_source), b.amount)


@app.post("/api/adjust")
async def adjust(b: Change, x_source: str = Header(None)):
    return await rest(session.adjust_amount, src(x_source), b.change)


@app.post("/api/select")
async def select(b: Tenure, x_source: str = Header(None)):
    return await rest(session.select_offer, src(x_source), b.tenure)


@app.post("/api/details")
async def details(b: Tenure, x_source: str = Header(None)):
    return await rest(session.open_details, src(x_source), b.tenure)


@app.post("/api/all-offers")
async def all_offers(x_source: str = Header(None)):
    return await rest(session.show_all_offers, src(x_source))


@app.post("/api/back")
async def back(x_source: str = Header(None)):
    return await rest(session.go_back, src(x_source))


@app.post("/api/compare")
async def compare(x_source: str = Header(None)):
    return await rest(session.compare, src(x_source))


@app.post("/api/continue")
async def approve(x_source: str = Header(None)):
    return await rest(session.approve, src(x_source))


@app.post("/api/exit")
async def exit_app(x_source: str = Header(None)):
    return await rest(session.exit_application, src(x_source))


@app.post("/api/reopen")
async def reopen(x_source: str = Header(None)):
    return await rest(session.back_to_offers, src(x_source))


@app.post("/api/reset")
async def reset(x_source: str = Header(None)):
    return await rest(session.reset, src(x_source))


@app.post("/api/voice-session")
async def voice_session():
    try:
        return {"voice_url": await platform_client.new_voice_url()}
    except Exception as e:
        raise HTTPException(503, f"Voice is unavailable: {e}")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # the phone sends nothing; this just detects disconnects
    except WebSocketDisconnect:
        manager.disconnect(ws)


@app.get("/", response_class=HTMLResponse)
async def home():
    return ("<body style='font-family:sans-serif;background:#111;color:#eee;padding:24px'>"
            "<h3>Loan app backend</h3><p><a style='color:#b57bff' href='/health'>/health</a> · "
            "<a style='color:#b57bff' href='/api/state'>/api/state</a> · <a style='color:#b57bff' href='/api/audit'>/api/audit</a></p></body>")
