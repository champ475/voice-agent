"""How this tenant talks to the voice platform: register what the app can do, and mint a voice session for the app.

The API key lives only here (server side), never in the mobile app.
"""
import asyncio
import json
import os
from pathlib import Path

import httpx

PLATFORM_URL = os.getenv("PLATFORM_URL", "").rstrip("/")
TENANT_KEY = os.getenv("PLATFORM_TENANT_KEY", "")
MANIFEST = json.loads((Path(__file__).resolve().parent.parent / "manifest.json").read_text(encoding="utf-8"))

state = {"registered": False}


async def register() -> bool:
    if not (PLATFORM_URL and TENANT_KEY):
        return False
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.put(f"{PLATFORM_URL}/v1/manifest", json=MANIFEST, headers={"X-Tenant-Key": TENANT_KEY})
            state["registered"] = r.status_code == 200
    except httpx.HTTPError:
        state["registered"] = False
    return state["registered"]


async def register_with_retry():
    for delay in (0, 3, 10, 30, 60):
        await asyncio.sleep(delay)
        if await register():
            return


async def new_voice_url(user_ref: str = "demo-user") -> str:
    """Ask the platform for a short-lived voice session. Self-heals if the platform forgot our manifest (409)."""
    if not (PLATFORM_URL and TENANT_KEY):
        raise RuntimeError("PLATFORM_URL and PLATFORM_TENANT_KEY are not set")
    async with httpx.AsyncClient(timeout=15) as c:
        for attempt in range(2):
            r = await c.post(f"{PLATFORM_URL}/v1/sessions", json={"user_ref": user_ref}, headers={"X-Tenant-Key": TENANT_KEY})
            if r.status_code == 409 and attempt == 0 and await register():
                continue
            r.raise_for_status()
            return r.json()["voice_url"]
