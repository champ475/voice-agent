"""Shared plumbing for the REST API: one session, one place that runs an action and pushes the new state to the phone."""
from fastapi import WebSocket

from loan import LoanSession

session = LoanSession()


class ConnectionManager:
    """Pushes the full state to every connected phone whenever anything changes (UI-sync plane)."""

    def __init__(self):
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)
        await ws.send_json({"type": "state", "state": session.snapshot()})

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast(self):
        payload = {"type": "state", "state": session.snapshot()}
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(ws)


manager = ConnectionManager()


async def act(fn, *args, source: str):
    """Run a LoanSession action, then push the new state to the app."""
    ok, message = fn(*args, source=source)
    await manager.broadcast()
    return ok, message
