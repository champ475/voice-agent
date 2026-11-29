"""Two-step confirmation for high-risk actions, owned by the platform so every tenant gets it.

perform_action on a risk=high action does NOT run. It returns a signed token bound to the exact call.
`confirm(token)` runs it only if: signature ok, same session, not expired, not used, latest request,
and (for voice) at least MIN_VOICE_DELAY seconds passed so the agent cannot ask and confirm in one turn.
A tap on the app's own dialog (source="tap") is exempt from the delay.
"""
import secrets
import time

from .session import sign, verify

TTL = 60
MIN_VOICE_DELAY = 3.0


def issue(sid: str, call: dict, store, now: float = None) -> tuple[str, int]:
    now = now or time.time()
    jti = secrets.token_hex(6)
    token = sign({"sid": sid, "call": call, "jti": jti, "created": now, "exp": now + TTL})
    store.set_pending(sid, jti)
    return token, TTL


def redeem(token: str, sid: str, source: str, store, now: float = None) -> tuple[dict | None, str | None]:
    """Returns (call, None) when allowed, else (None, spoken_reason). A refusal never consumes the token."""
    now = now or time.time()
    t = verify(token or "")
    if not t or t.get("sid") != sid:
        return None, "That confirmation is not valid. Nothing was done."
    if t["exp"] < now:
        return None, "That confirmation expired. Nothing was done. Ask the user again if they still want it."
    if store.is_used(t["jti"]):
        return None, "That confirmation was already used. Nothing more was done."
    if store.latest_pending(sid) != t["jti"]:
        return None, "A newer request replaced that confirmation. Nothing was done."
    if source != "tap" and now - t["created"] < MIN_VOICE_DELAY:
        return None, ("Too soon. The user has not had time to answer. Nothing was done and the confirmation is still waiting. "
                      "Read the question to the user, wait for their reply, then confirm.")
    store.mark_used(t["jti"])
    store.clear_pending(sid)
    return t["call"], None


def cancel(sid: str, store) -> str:
    had = store.latest_pending(sid) is not None
    store.clear_pending(sid)
    return "Okay, cancelled. Nothing was changed." if had else "Nothing was waiting for confirmation."
