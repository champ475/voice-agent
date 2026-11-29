import json

from conftest import DEMO, call


def test_auth_and_tenant_binding(client):
    assert client.put("/v1/manifest", json=DEMO).status_code == 401
    assert client.put("/v1/manifest", json=DEMO, headers={"X-Tenant-Key": "other-key"}).status_code == 403
    assert client.post("/v1/sessions", json={}, headers={"X-Tenant-Key": "bad"}).status_code == 401
    assert client.post("/v1/invoke", json={"tool": "get_context"}).status_code == 401
    assert client.post("/v1/invoke", json={"tool": "get_context"}, headers={"Authorization": "Bearer x.y"}).status_code == 401


def test_session_without_manifest_is_409_until_registered(client):
    assert client.post("/v1/sessions", json={}, headers={"X-Tenant-Key": "pay-key"}).status_code == 409


def test_invalid_manifest_is_rejected(client):
    bad = json.loads(json.dumps(DEMO))
    bad["screens"]["main"]["controls"].append("ghost")
    assert client.put("/v1/manifest", json=bad, headers={"X-Tenant-Key": "demo-key"}).status_code == 422
    bad = json.loads(json.dumps(DEMO))
    bad["actions"]["erase"]["confirm_template"] = None
    assert client.put("/v1/manifest", json=bad, headers={"X-Tenant-Key": "demo-key"}).status_code == 422


def test_bootstrap_carries_tenant_text_not_tools(client, sess):
    b = client.get("/v1/bootstrap", headers=sess).json()
    assert set(b["dynamic_variables"]) == {"tenant_name", "tenant_prompt", "capabilities", "first_message"}
    assert "Level" in b["dynamic_variables"]["capabilities"]


def test_audit_has_no_argument_values(client, sess):
    call(client, sess, "set_control", {"control": "level", "value": "77777"})
    log = client.get("/v1/audit", headers={"X-Tenant-Key": "demo-key"}).json()
    assert log and "77777" not in json.dumps(log)
