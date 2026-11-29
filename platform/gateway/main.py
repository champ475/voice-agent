"""Voice platform gateway (generic, multi-tenant). Holds no tenant data and no tenant logic.

  PUT  /v1/manifest   tenant backend registers what its app can do          (X-Tenant-Key)
  POST /v1/sessions   tenant backend mints a short-lived voice session       (X-Tenant-Key)
  GET  /v1/bootstrap  voice page gets agent start parameters                 (Bearer session)
  POST /v1/invoke     one tool call: validate, confirm, audit -> decision    (Bearer session)
  POST /v1/complete   page reports the outcome for the audit trail           (Bearer session)
  GET  /v1/audit      tenant reads its audit trail                           (X-Tenant-Key)
  GET  /voice         the generic voice page loaded in the app's WebView
"""
import json
import os
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from . import audit, confirm, policy, registry, session
from .manifest import Manifest
from .store import MemoryStore

ROOT = Path(__file__).resolve().parent.parent
AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID", "")
EL_KEY = os.getenv("ELEVENLABS_API_KEY", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
store = MemoryStore()

app = FastAPI(title="Voice platform gateway")


# ---------- auth ----------
def tenant_auth(x_tenant_key: str = Header(None)) -> str:
    t = registry.authenticate(x_tenant_key)
    if not t:
        raise HTTPException(401, "Invalid tenant key")
    return t


def session_auth(authorization: str = Header(None)) -> dict:
    token = (authorization or "").removeprefix("Bearer ").strip()
    claims = session.read_session(token)
    if not claims:
        raise HTTPException(401, "Session expired or invalid")
    m = registry.get(claims["tenant"])
    if not m:
        raise HTTPException(409, "Tenant manifest is not registered")
    claims["manifest"] = m
    return claims


# ---------- tenant-facing ----------
@app.get("/health")
async def health():
    return {"status": "ok", "tenants": list(registry.tenant_keys()), "agent_configured": bool(AGENT_ID)}


@app.put("/v1/manifest")
async def put_manifest(m: Manifest, tenant: str = Depends(tenant_auth)):
    if m.tenant != tenant:
        raise HTTPException(403, "Manifest tenant does not match the API key")
    registry.put(m)
    return {"ok": True, "tenant": tenant, "screens": len(m.screens)}


class SessionReq(BaseModel):
    user_ref: str = "anonymous"      # opaque id chosen by the tenant; never a name or phone number


@app.post("/v1/sessions")
async def create_session(body: SessionReq, request: Request, tenant: str = Depends(tenant_auth)):
    if not registry.get(tenant):
        raise HTTPException(409, "Register your manifest first (PUT /v1/manifest)")
    token, claims = session.new_session(tenant, body.user_ref)
    base = PUBLIC_URL or str(request.base_url).rstrip("/")
    audit.record(tenant, claims["sid"], event="session_created")
    return {"token": token, "expires_at": claims["exp"], "voice_url": f"{base}/voice#token={token}"}


@app.get("/v1/audit")
async def get_audit(tenant: str = Depends(tenant_auth)):
    return audit.recent(tenant)


# ---------- voice-page-facing ----------
@app.get("/v1/bootstrap")
async def bootstrap(s: dict = Depends(session_auth)):
    m: Manifest = s["manifest"]
    out = {
        "dynamic_variables": {
            "tenant_name": m.name,
            "tenant_prompt": m.prompt_fragment,
            "capabilities": policy.describe_all(m),
            "first_message": m.first_message,
        },
        "agent_id": AGENT_ID,
        "signed_url": None,
    }
    if EL_KEY and AGENT_ID:   # private agent: hand out a short-lived signed URL instead of the id
        try:
            async with httpx.AsyncClient(timeout=8) as c:
                r = await c.get("https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
                                params={"agent_id": AGENT_ID}, headers={"xi-api-key": EL_KEY})
                r.raise_for_status()
                out["signed_url"] = r.json().get("signed_url")
        except Exception:
            pass   # fall back to the agent id
    return out


class Invoke(BaseModel):
    tool: str
    args: dict = {}
    context: dict | None = None
    source: str = "voice"            # "voice" | "tap" (a tap on the app's own confirmation dialog)


@app.post("/v1/invoke")
async def invoke(body: Invoke, s: dict = Depends(session_auth)):
    m: Manifest = s["manifest"]
    sid, tenant = s["sid"], s["tenant"]
    tool, p = body.tool, body.args or {}

    if tool == "confirm":
        call, why = confirm.redeem(p.get("token", ""), sid, body.source, store)
        out = policy.say("FAILED: " + why, ok=False) if why else {"decision": "execute", "ok": True, "call": call, "confirmed": True}
    elif tool == "cancel":
        out = policy.say(confirm.cancel(sid, store))
    else:
        raw = p.get("destination") if tool == "navigate" else p
        out = policy.evaluate(m, tool, raw, body.context)
        if out["decision"] == "confirm":
            token, ttl = confirm.issue(sid, out["call"], store)
            note = f"Before asking, tell the user: {out['disclosure']} " if out.get("disclosure") else ""
            out.update(token=token, expires_in=ttl, spoken=(
                f"CONFIRMATION REQUIRED. Nothing has happened yet. {note}Ask the user clearly: '{out['summary']}. Shall I go ahead?' "
                f"Wait for their answer. If they clearly say yes, call confirm with token '{token}'. If no, call cancel."))
        elif out["decision"] == "execute" and out["call"]["kind"] in policy.STATE_CHANGING:
            store.clear_pending(sid)   # any other change withdraws a waiting confirmation

    call = out.get("call") or {}
    audit.record(tenant, sid, event="invoke", tool=tool, kind=call.get("kind"), id=call.get("id"),
                 decision=out["decision"], ok=out["ok"], source=body.source, arg_keys=sorted(p))
    return out


class Complete(BaseModel):
    tool: str
    kind: str | None = None
    id: str | None = None
    status: str = "done"
    source: str = "voice"


@app.post("/v1/complete")
async def complete(body: Complete, s: dict = Depends(session_auth)):
    audit.record(s["tenant"], s["sid"], event="complete", tool=body.tool, kind=body.kind, id=body.id, status=body.status, source=body.source)
    return {"ok": True}


@app.get("/v1/tools")
async def tools():
    return json.loads((ROOT / "agent" / "tools.json").read_text(encoding="utf-8"))


@app.get("/voice", response_class=HTMLResponse)
async def voice():
    return (ROOT / "voice" / "voice.html").read_text(encoding="utf-8")


@app.get("/", response_class=HTMLResponse)
async def home():
    return ("<body style='font-family:sans-serif;background:#111;color:#eee;padding:24px'>"
            "<h3>Voice platform gateway</h3><p><a style='color:#b57bff' href='/health'>/health</a> · "
            "<a style='color:#b57bff' href='/v1/tools'>/v1/tools</a></p></body>")
