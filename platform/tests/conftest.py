import os
import sys
import tempfile
from pathlib import Path

PLATFORM = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLATFORM))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["TENANT_KEYS"] = "demo=demo-key,other=other-key,loan=loan-key,pay=pay-key"
os.environ["PLATFORM_SECRET"] = "test-secret"

import pytest
from fastapi.testclient import TestClient

from gateway.main import app, store


# A neutral manifest used to test the engine on its own (the real tenants are tested in test_e2e_two_tenants.py).
DEMO = {
    "tenant": "demo", "name": "Demo", "locale": "en-IN",
    "screens": {
        "*": {"label": "any", "destinations": ["back"]},
        "main": {"label": "main", "controls": ["level", "mode", "label_text", "flag"], "actions": ["start", "erase", "ping"],
                 "queries": ["status"], "destinations": ["settings"]},
        "settings": {"label": "settings", "controls": [], "actions": [], "queries": [], "destinations": []},
    },
    "controls": {
        "level": {"type": "number", "label": "Level", "synonyms": ["power"], "min": 10, "max": 100, "step": 5, "range_spoken": "10 to 100"},
        "mode": {"type": "choice", "label": "Mode", "options": ["12", "24", "36"]},
        "label_text": {"type": "text", "label": "Code", "pattern": "\\d{4}"},
        "flag": {"type": "toggle", "label": "Flag"},
    },
    "actions": {
        "start": {"label": "Start", "risk": "high", "args": {"target": "string", "count": "number?"},
                  "confirm_template": "Start {args.target} with level {ctx.level}", "step_up": "device_pin", "disclosure": "This is a demo."},
        "erase": {"label": "Erase", "risk": "high", "confirm_template": "Erase everything"},
        "ping": {"label": "Ping", "risk": "write"},
    },
    "queries": {"status": {"label": "Status", "args": {"detail": "string?"}}},
    "destinations": {"settings": {"label": "Settings"}, "back": {"label": "Back"}},
    "glossary": {"widget": "A widget is a thing."},
    "context_schema": {"level": "spoken_ok", "level_spoken": "spoken_ok", "secret_id": "never_send"},
}

CTX = {"screen": "main", "values": {"level": 50, "secret_id": "XYZ"}, "display": {"level_spoken": "fifty"}}


@pytest.fixture()
def client():
    store.pending.clear()
    store.used.clear()
    c = TestClient(app)
    r = c.put("/v1/manifest", json=DEMO, headers={"X-Tenant-Key": "demo-key"})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture()
def sess(client):
    r = client.post("/v1/sessions", json={"user_ref": "u1"}, headers={"X-Tenant-Key": "demo-key"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def call(client, sess, tool, args=None, ctx=CTX, source="voice"):
    r = client.post("/v1/invoke", json={"tool": tool, "args": args or {}, "context": ctx, "source": source}, headers=sess)
    assert r.status_code == 200, r.text
    return r.json()
