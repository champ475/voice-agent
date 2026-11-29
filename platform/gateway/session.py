"""Tiny signed-token helper (HMAC-SHA256, JSON payload). Used for session tokens and confirmation tokens.

Prototype-grade stand-in for a JWT library; same idea: payload + signature, verified with a server secret.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

SECRET = os.getenv("PLATFORM_SECRET") or secrets.token_hex(32)   # set it when running more than one instance
SESSION_TTL = 15 * 60


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(payload: dict, secret: str = None) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    sig = _b64(hmac.new((secret or SECRET).encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token: str, secret: str = None) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        good = _b64(hmac.new((secret or SECRET).encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        return json.loads(_unb64(body))
    except Exception:
        return None


def new_session(tenant: str, user_ref: str, now: float = None) -> tuple[str, dict]:
    now = now or time.time()
    claims = {"tenant": tenant, "user_ref": user_ref, "sid": secrets.token_hex(8), "exp": now + SESSION_TTL}
    return sign(claims), claims


def read_session(token: str, now: float = None) -> dict | None:
    claims = verify(token)
    if not claims or claims.get("exp", 0) < (now or time.time()):
        return None
    return claims
