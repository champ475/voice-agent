import json

from conftest import call


def test_get_context_lists_what_is_possible_and_drops_unlisted_fields(client, sess):
    d = call(client, sess, "get_context")
    assert d["decision"] == "say" and "main screen" in d["spoken"] and "Level" in d["spoken"]
    assert "XYZ" not in d["spoken"]            # secret_id is never_send -> dropped on ingest


def test_set_control_in_range_and_rounding(client, sess):
    d = call(client, sess, "set_control", {"control": "level", "value": "42"})
    assert d["decision"] == "execute" and d["call"]["args"] == {"control": "level", "value": 40, "requested": 42}
    d = call(client, sess, "set_control", {"control": "power", "value": "47.5"})   # synonym; half rounds up
    assert d["call"]["args"]["value"] == 50


def test_out_of_range_is_rejected_with_hint(client, sess):
    d = call(client, sess, "set_control", {"control": "level", "value": 5})
    assert d["decision"] == "say" and not d["ok"] and "10 to 100" in d["spoken"]


def test_adjust_uses_current_value_from_context(client, sess):
    d = call(client, sess, "adjust_control", {"control": "level", "delta": "-15"})
    assert d["call"]["args"]["value"] == 35
    assert not call(client, sess, "adjust_control", {"control": "level", "delta": "500"})["ok"]


def test_choice_toggle_text(client, sess):
    assert call(client, sess, "set_control", {"control": "mode", "value": "24 month"})["call"]["args"]["value"] == "24"
    assert not call(client, sess, "set_control", {"control": "mode", "value": "99"})["ok"]
    assert call(client, sess, "set_control", {"control": "flag", "value": "on"})["call"]["args"]["value"] is True
    assert call(client, sess, "set_control", {"control": "label_text", "value": "12 34"})["call"]["args"]["value"] == "1234"
    assert not call(client, sess, "set_control", {"control": "label_text", "value": "abc"})["ok"]


def test_screen_scoping_rejects_what_is_not_here(client, sess):
    d = call(client, sess, "set_control", {"control": "level", "value": 20}, ctx={"screen": "settings"})
    assert d["decision"] == "say" and not d["ok"] and "not available" in d["spoken"]
    assert not call(client, sess, "get_context", ctx={"screen": "nope"})["ok"]
    assert not call(client, sess, "get_context", ctx=None)["ok"]


def test_navigate_global_and_local(client, sess):
    assert call(client, sess, "navigate", {"destination": "settings"})["call"] == {"kind": "navigate", "id": "settings", "args": {}}
    assert call(client, sess, "navigate", {"destination": "back"}, ctx={"screen": "settings"})["call"]["id"] == "back"
    assert not call(client, sess, "navigate", {"destination": "nowhere"})["ok"]


def test_query_args_and_unknown_args(client, sess):
    d = call(client, sess, "query", {"item": "status", "args": json.dumps({"detail": "x"})})
    assert d["call"] == {"kind": "query", "id": "status", "args": {"detail": "x"}}
    assert not call(client, sess, "query", {"item": "status", "args": json.dumps({"bogus": 1})})["ok"]
    assert not call(client, sess, "query", {"item": "status", "args": "{not json"})["ok"]


def test_action_args_validation_and_low_risk_executes(client, sess):
    assert call(client, sess, "perform_action", {"action": "ping"})["decision"] == "execute"
    d = call(client, sess, "perform_action", {"action": "start", "args": "{}"})
    assert not d["ok"] and "Missing 'target'" in d["spoken"]


def test_explain(client, sess):
    assert "thing" in call(client, sess, "explain", {"term": "widget"})["spoken"]
    assert "widget" in call(client, sess, "explain", {"term": "zzz"})["spoken"]


def test_unknown_tool(client, sess):
    assert not call(client, sess, "drop_database")["ok"]
