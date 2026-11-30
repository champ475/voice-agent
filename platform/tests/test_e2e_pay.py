"""Payments tenant end to end, using the SAME 9 tools as the loan tenant. Nothing in platform/ was changed for it."""
import json
import re
import time

import httpx
import pytest

from e2e_harness import ROOT, open_voice, start_platform, start_tenant


class FakeApp:
    """Plays the mobile app: its own UI state (screen, form) plus the router in tenants/pay_app/app/App.js."""

    def __init__(self, pay):
        self.pay = pay
        self.screen, self.stack = "home", []
        self.form = {}
        self.pin_mode = None
        self.last_event = ""
        self.result = None

    def get(self, p):
        return httpx.get(self.pay.url + p).json()

    def post(self, p, b=None):
        return httpx.post(self.pay.url + p, json=b or {}, timeout=10).json()

    # ---- what the user does by tapping ----
    def enter_pin(self, pin="1234"):
        assert self.screen == "pin", f"PIN screen not open (on {self.screen})"
        if self.pin_mode == "balance":
            r = self.post("/api/balance/verify", {"pin": pin})
            assert r["ok"]
            self.screen = self.stack.pop() if self.stack else "home"
        else:
            r = self.post("/api/send", {"to": self.form.get("mobile") or self.form["to"], "amount": int(self.form["amount"]), "note": self.form.get("note", ""), "pin": pin})
            self.result = r
            self.last_event = f"Payment {'completed' if r['ok'] else 'failed: ' + r['message']}"
            self.stack, self.screen = [], "result"
        self.pin_mode = None

    def open_pin(self, mode):
        self.pin_mode = mode
        self.stack.append(self.screen)
        self.screen = "pin"

    def go(self, screen):
        if screen == "home":
            self.stack, self.pin_mode, self.screen = [], None, "home"
        elif screen != self.screen:
            self.stack.append(self.screen)
            self.screen = screen

    # ---- the bridge router (mirror of App.js) ----
    def host(self, call):
        k, i, a = call["kind"], call["id"], call["args"]
        ok = lambda t: {"status": "done", "spoken": t}
        if k == "set_control":
            self.form[{"recipient": "to", "amount": "amount", "note": "note"}[i]] = str(a["value"])
            return ok(f"{i} set.")
        if k == "action" and i == "send_money":
            who = self.post("/api/resolve", {"to": a["to"]})
            if not who["ok"]:
                return {"status": "failed", "spoken": f"I could not find {a['to']}."}
            self.form = {"to": who["name"], "mobile": who["mobile"], "name": who["name"], "amount": str(a["amount"]), "note": a.get("note", "")}
            self.open_pin("pay")
            return {"status": "needs_user_input", "spoken": f"Payment of {a['amount']} rupees to {who['name']} is ready. Ask the user to enter their UPI PIN on the screen."}
        if k == "action" and i == "hide_balance":
            self.post("/api/balance/hide")
            return ok("Balance hidden.")
        if k == "query" and i == "balance":
            h = self.get("/api/home")
            if h["balance_visible"]:
                return ok(f"Your balance is {h['balance']:,} rupees.")
            self.open_pin("balance")
            return {"status": "needs_user_input", "spoken": "The balance is hidden. Ask the user to enter their UPI PIN on the screen."}
        if k == "query" and i == "recent_transactions":
            return ok(self.get("/api/transactions")["spoken"])
        if k == "query" and i == "account_info":
            return ok(self.get("/api/account")["spoken"])
        if k == "navigate":
            target = {"scan_qr": "qr", "send": "send", "history": "history", "account": "account", "home": "home"}.get(i)
            if i == "back":
                if not self.stack:
                    return {"status": "failed", "spoken": "Already at the start."}
                self.screen = self.stack.pop()
                return ok("Went back.")
            self.go(target)
            return ok(f"Opened {i}.")
        raise AssertionError(f"app has no handler for {call}")

    def context(self):
        values = {}
        if self.form.get("to"):
            values["recipient"] = self.form["to"]
        if self.form.get("amount"):
            values["amount"] = int(self.form["amount"])
        h = self.get("/api/home")
        display = {"balance_status": "shown" if h["balance_visible"] else "hidden"}
        if self.last_event:
            display["last_event"] = self.last_event
        return {"screen": self.screen, "values": values, "display": display, "mobile_number": "SHOULD-BE-DROPPED"}


@pytest.fixture(scope="module")
def stack():
    plat = start_platform("loan=loan-e2e,pay=pay-e2e")
    pay = start_tenant("pay_app", plat, "pay-e2e")
    deadline = time.time() + 10
    while time.time() < deadline and not httpx.get(pay.url + "/health").json()["platform_registered"]:
        time.sleep(0.2)
    yield plat, pay
    pay.stop()
    plat.stop()


@pytest.fixture()
def app(stack):
    plat, pay = stack
    httpx.post(pay.url + "/api/reset")
    fake = FakeApp(pay)
    fake.page = open_voice(pay, plat, fake.host, fake.context)
    return fake


def test_bootstrap_describes_this_tenant_with_no_tool_changes(stack, app):
    b = app.page.bootstrap()
    assert "UPI payments app" in b["dynamic_variables"]["tenant_prompt"]
    assert "Scan any QR" in b["dynamic_variables"]["capabilities"]
    assert "tools" not in b                       # tools are shared, never per tenant


def test_get_context_on_home(app):
    t = app.page.tool("get_context")
    assert "home screen" in t and "Account balance" in t and "SHOULD-BE-DROPPED" not in t


def test_balance_needs_the_pin_by_tap_then_is_spoken(app):
    t = app.page.tool("query", item="check balance")
    assert t.startswith("ACTION NEEDED ON THE SCREEN") and app.screen == "pin"
    assert "24,580" not in t                                   # nothing leaked before the PIN
    app.enter_pin()
    assert app.screen == "home"
    assert "24,580" in app.page.tool("query", item="balance")


def test_navigation_by_voice(app):
    assert "Opened" in app.page.tool("navigate", destination="open QR")
    assert app.screen == "qr"
    app.page.tool("navigate", destination="to mobile number")
    assert app.screen == "send"
    assert "Went back" in app.page.tool("navigate", destination="back")
    assert app.screen == "qr"
    app.page.tool("navigate", destination="home")
    assert app.screen == "home"
    assert "Priya" in app.page.tool("query", item="recent payments")


def test_form_controls_are_validated_by_the_platform(app):
    app.page.tool("navigate", destination="send")
    assert "set" in app.page.tool("set_control", control="recipient", value="Rohan")
    assert "set" in app.page.tool("set_control", control="amount", value="500")
    assert app.page.tool("set_control", control="amount", value="0").startswith("FAILED")
    assert app.page.tool("set_control", control="amount", value="200000").startswith("FAILED")
    assert app.page.tool("set_control", control="recipient", value="12345").startswith("FAILED")
    assert app.form["amount"] == "500"
    # controls of the send screen are not available on home
    app.page.tool("navigate", destination="home")
    assert app.page.tool("set_control", control="amount", value="10").startswith("FAILED")


def test_payment_flow_confirm_then_pin_by_tap(app):
    app.page.tool("query", item="balance"); app.enter_pin()      # make the balance visible
    t = app.page.tool("perform_action", action="send money", args=json.dumps({"to": "Rohan", "amount": 500}))
    assert "CONFIRMATION REQUIRED" in t and "Send 500 rupees to Rohan" in t and "demo app" in t
    assert app.screen == "home" and app.get("/api/home")["balance"] == 24580     # nothing moved yet
    token = app.page.pending
    assert app.page.tool("confirm", token=token).startswith("FAILED: Too soon")
    time.sleep(3.2)
    t = app.page.tool("confirm", token=token)
    assert t.startswith("ACTION NEEDED ON THE SCREEN") and app.screen == "pin"
    assert app.get("/api/home")["balance"] == 24580                              # still nothing: PIN is tap-only
    app.enter_pin("4821")
    assert app.screen == "result" and app.result["ok"]
    assert app.get("/api/home")["balance"] == 24080
    assert "completed" in app.context()["display"]["last_event"]
    assert "500 rupees to Rohan" in app.page.tool("query", item="transactions")


def test_tap_confirmation_and_unknown_contact(app):
    app.page.tool("perform_action", action="pay", args=json.dumps({"to": "9876501234", "amount": 100, "note": "tea"}))
    out = app.page.tool("confirm", source="tap", token=app.page.pending)
    assert out.startswith("ACTION NEEDED") and app.screen == "pin"
    app.enter_pin()
    assert app.result["ok"] and "9876501234" in app.result["message"]

    app.go("home")
    app.page.tool("perform_action", action="pay", args=json.dumps({"to": "Nobody", "amount": 10}))
    assert app.page.tool("confirm", source="tap", token=app.page.pending).startswith("FAILED")


def test_voice_has_no_way_to_enter_a_pin(app):
    app.page.tool("query", item="balance")
    assert app.screen == "pin"
    for tool, kw in [("perform_action", {"action": "enter pin", "args": json.dumps({"pin": "1234"})}),
                     ("set_control", {"control": "pin", "value": "1234"}),
                     ("perform_action", {"action": "confirm payment"})]:
        assert app.page.tool(tool, **kw).startswith("FAILED"), tool
    assert app.screen == "pin"
    assert "Back" in app.page.tool("get_context")


def test_overlimit_and_insufficient_funds_fail_safely(app):
    app.page.tool("perform_action", action="pay", args=json.dumps({"to": "Rohan", "amount": 90000}))
    time.sleep(3.2)
    app.page.tool("confirm", token=app.page.pending)
    app.enter_pin()                                                   # balance is 24,580: the backend refuses
    assert not app.result["ok"] and "Not enough balance" in app.result["message"]
    assert "failed" in app.context()["display"]["last_event"]


def test_app_router_covers_every_manifest_item(stack):
    m = json.loads((ROOT / "tenants" / "pay_app" / "backend" / "manifest.json").read_text(encoding="utf-8"))
    js = (ROOT / "tenants" / "pay_app" / "app" / "App.js").read_text(encoding="utf-8")
    start = js.index("createRouter({")
    block = js[start: js.index("}, []);", start)]
    for group in ("controls", "actions", "queries", "destinations"):
        for item in m[group]:
            assert re.search(rf"\b{item}\b\s*:", block), f"App.js router has no {group[:-1]} handler for '{item}'"
