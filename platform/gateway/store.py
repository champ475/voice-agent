"""The only mutable state the gateway keeps: the latest pending confirmation per session and used tokens.

In-memory here (single instance). Production: same interface on Redis.
"""
import time


class MemoryStore:
    def __init__(self):
        self.pending: dict[str, str] = {}   # sid -> jti of the latest confirmation request
        self.used: dict[str, float] = {}    # jti -> expiry

    def set_pending(self, sid: str, jti: str):
        self.pending[sid] = jti

    def latest_pending(self, sid: str) -> str | None:
        return self.pending.get(sid)

    def clear_pending(self, sid: str):
        self.pending.pop(sid, None)

    def mark_used(self, jti: str, ttl: float = 300):
        now = time.time()
        self.used = {k: v for k, v in self.used.items() if v > now}
        self.used[jti] = now + ttl

    def is_used(self, jti: str) -> bool:
        return self.used.get(jti, 0) > time.time()
