import json
import time

from conftest import call
from gateway import confirm


def request(client, sess):
    d = call(client, sess, "perform_action", {"action": "start", "args": json.dumps({"target": "abc"})})
    assert d["decision"] == "confirm", d
    return d


def test_high_risk_does_not_execute_and_builds_question(client, sess):
    d = request(client, sess)
    assert d["summary"] == "Start abc with level 50"
    assert d["token"] in d["spoken"] and "This is a demo." in d["spoken"] and "Nothing has happened" in d["spoken"]


def test_same_turn_confirm_is_blocked_then_allowed(client, sess, monkeypatch):
    d = request(client, sess)
    early = call(client, sess, "confirm", {"token": d["token"]})
    assert not early["ok"] and "Too soon" in early["spoken"]
    real = time.time
    monkeypatch.setattr(confirm.time, "time", lambda: real() + 4)
    ok = call(client, sess, "confirm", {"token": d["token"]})
    assert ok["decision"] == "execute" and ok["call"]["id"] == "start" and ok["call"]["args"] == {"target": "abc"}


def test_tap_is_exempt_from_delay_and_token_is_single_use(client, sess):
    d = request(client, sess)
    assert call(client, sess, "confirm", {"token": d["token"]}, source="tap")["decision"] == "execute"
    assert not call(client, sess, "confirm", {"token": d["token"]}, source="tap")["ok"]


def test_expiry(client, sess, monkeypatch):
    d = request(client, sess)
    real = time.time
    monkeypatch.setattr(confirm.time, "time", lambda: real() + 120)
    assert "expired" in call(client, sess, "confirm", {"token": d["token"]}, source="tap")["spoken"]


def test_other_change_withdraws_pending(client, sess):
    d = request(client, sess)
    call(client, sess, "set_control", {"control": "level", "value": 30})
    assert not call(client, sess, "confirm", {"token": d["token"]}, source="tap")["ok"]


def test_newer_request_supersedes_older(client, sess):
    a = request(client, sess)
    b = request(client, sess)
    assert not call(client, sess, "confirm", {"token": a["token"]}, source="tap")["ok"]
    assert call(client, sess, "confirm", {"token": b["token"]}, source="tap")["ok"]


def test_cancel_and_forged_token(client, sess):
    d = request(client, sess)
    assert "cancelled" in call(client, sess, "cancel", {"token": d["token"]})["spoken"]
    assert not call(client, sess, "confirm", {"token": d["token"]}, source="tap")["ok"]
    assert not call(client, sess, "confirm", {"token": "forged.token"}, source="tap")["ok"]


def test_token_from_another_session_is_rejected(client, sess):
    d = request(client, sess)
    other = client.post("/v1/sessions", json={}, headers={"X-Tenant-Key": "demo-key"}).json()["token"]
    assert not call(client, {"Authorization": f"Bearer {other}"}, "confirm", {"token": d["token"]}, source="tap")["ok"]
