"""Payments demo backend (the TENANT's own backend). Mock UPI wallet: no real money, no real bank.

  /api/*               REST used by the phone (touch and the app's voice handlers share it)
  /api/voice-session   mints a voice session at the voice platform (API key stays here, never in the app)
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import platform_client
from wallet import CONTACTS, USER, Wallet

wallet = Wallet()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(platform_client.register_with_retry())
    yield
    task.cancel()


app = FastAPI(title="Payments demo backend", lifespan=lifespan)


class Pin(BaseModel):
    pin: str


class Send(BaseModel):
    to: str
    amount: int
    note: str = ""
    pin: str


@app.get("/health")
async def health():
    return {"status": "ok", "platform_registered": platform_client.state["registered"]}


@app.get("/api/home")
async def home():
    return wallet.home()


@app.get("/api/transactions")
async def transactions():
    return {"transactions": wallet.txns, "spoken": wallet.recent_spoken()}


@app.get("/api/account")
async def account():
    return {"user": USER, "spoken": wallet.account_spoken()}


@app.get("/api/contacts")
async def contacts():
    return CONTACTS


@app.post("/api/balance/verify")
async def verify_balance(b: Pin):
    ok, message = wallet.verify_balance(b.pin)
    return {"ok": ok, "message": message, "home": wallet.home()}


@app.post("/api/balance/hide")
async def hide_balance():
    ok, message = wallet.hide_balance()
    return {"ok": ok, "message": message, "home": wallet.home()}


@app.post("/api/send")
async def send(b: Send):
    ok, message = wallet.send(b.to, b.amount, b.note, b.pin)
    return {"ok": ok, "message": message, "home": wallet.home()}


@app.post("/api/resolve")
async def resolve(b: dict):
    who = wallet.resolve(b.get("to", ""))
    return {"ok": bool(who), "mobile": who[0] if who else None, "name": who[1] if who else None}


@app.post("/api/reset")
async def reset():
    ok, message = wallet.reset()
    return {"ok": ok, "message": message, "home": wallet.home()}


@app.get("/api/audit")
async def audit():
    return wallet.audit


@app.post("/api/voice-session")
async def voice_session():
    try:
        return {"voice_url": await platform_client.new_voice_url()}
    except Exception as e:
        raise HTTPException(503, f"Voice is unavailable: {e}")


@app.get("/", response_class=HTMLResponse)
async def root():
    return ("<body style='font-family:sans-serif;background:#012b72;color:#eee;padding:24px'>"
            "<h3>Payments demo backend (mock)</h3><p><a style='color:#00baf2' href='/health'>/health</a> · "
            "<a style='color:#00baf2' href='/api/home'>/api/home</a></p></body>")
