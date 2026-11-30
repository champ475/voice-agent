"""Loan tenant end to end: platform + loan backend as separate processes; fake page + fake app handlers."""
import json
import re
import time
from pathlib import Path

import httpx
import pytest

from e2e_harness import ROOT, open_voice, start_platform, start_tenant


def inr_spoken(n):
    lakh, rem = divmod(n, 100000)
    th, rest = divmod(rem, 1000)
    parts = ([f"{lakh} lakh"] if lakh else []) + ([f"{th} thousand"] if th else []) + ([str(rest)] if rest or not (lakh or th) else [])
    return " ".join(parts) + " rupees"


@pytest.fixture(scope="module")
def stack():
    plat = start_platform("loan=loan-e2e,pay=pay-e2e")
    loan = start_tenant("loan_app", plat, "loan-e2e")
    deadline = time.time() + 10
    while time.time() < deadline and not httpx.get(loan.url + "/health").json()["platform_registered"]:
        time.sleep(0.2)
    yield plat, loan
    loan.stop()
    plat.stop()


def make_page(plat, loan):
    """The fake app: same mapping as the router in tenants/loan_app/app/App.js, calling the app's own backend."""
    def post(path, body=None):
        j = httpx.post(loan.url + path, json=body or {}, headers={"X-Source": "voice"}, timeout=10).json()
        return {"status": "done" if j["ok"] else "failed", "spoken": j["message"]}

    def host(call):
        a, i = call["args"], call["id"]
        table = {
            ("set_control", "amount"): lambda: post("/api/amount", {"amount": a["value"]}),
            ("set_control", "offer"): lambda: post("/api/select", {"tenure": int(a["value"])}),
            ("action", "view_details"): lambda: post("/api/details", {"tenure": a.get("tenure")}),
            ("action", "continue"): lambda: post("/api/continue"),
            ("action", "exit"): lambda: post("/api/exit"),
            ("action", "resume"): lambda: post("/api/reopen"),
            ("action", "start_over"): lambda: post("/api/reset"),
            ("query", "compare"): lambda: post("/api/compare"),
            ("navigate", "all_offers"): lambda: post("/api/all-offers"),
            ("navigate", "back"): lambda: post("/api/back"),
        }
        return table[(call["kind"], i)]()

    def context():
        st = httpx.get(loan.url + "/api/state").json()
        o = next(x for x in st["offers"] if x["tenure"] == st["selected"])
        return {"screen": st["screen"], "values": {"amount": st["amount"], "offer": str(st["selected"])},
                "display": {"amount": inr_spoken(st["amount"]), "offer_spoken": f"{st['selected']} month offer of {inr_spoken(st['amount'])} (EMI {o['emi']:,} rupees a month)"},
                "account_no": "SHOULD-BE-DROPPED"}

    return open_voice(loan, plat, host, context)


def state(loan):
    return httpx.get(loan.url + "/api/state").json()


def test_loan_backend_registered_its_manifest_and_bootstrap_has_tenant_text(stack):
    plat, loan = stack
    page = make_page(plat, loan)
    b = page.bootstrap()
    assert "loan" in b["dynamic_variables"]["tenant_prompt"].lower()
    assert "Loan amount" in b["dynamic_variables"]["capabilities"]
    assert b["agent_id"] == "agent_test"


def test_voice_flow_matches_the_old_demo(stack):
    plat, loan = stack
    page = make_page(plat, loan)
    httpx.post(loan.url + "/api/reset")

    assert "loan offers" in page.tool("get_context")
    assert "SHOULD-BE-DROPPED" not in page.tool("get_context")

    t = page.tool("set_control", control="loan amount", value="40000")
    assert state(loan)["amount"] == 40000 and "40 thousand" in t

    t = page.tool("set_control", control="amount", value="5000")          # below minimum: rejected by the platform
    assert t.startswith("FAILED") and state(loan)["amount"] == 40000

    t = page.tool("set_control", control="amount", value="42000")          # rounded to the step by the platform
    assert state(loan)["amount"] == 40000

    page.tool("adjust_control", control="amount", delta="25000")
    assert state(loan)["amount"] == 65000

    page.tool("set_control", control="offer", value="24 month")
    assert state(loan)["selected"] == 24

    assert "Opened details" in page.tool("perform_action", action="view details", args="{}")
    assert state(loan)["screen"] == "details"
    assert page.tool("navigate", destination="back") == "Closed the details."
    assert "Showing all" in page.tool("navigate", destination="all offers")
    assert state(loan)["screen"] == "all_offers"
    page.tool("navigate", destination="back")
    assert "saves" in page.tool("query", item="compare")
    assert "EMI is the fixed amount" in page.tool("explain", term="emi")

    # screen scoping: 'back' is not a destination on the home screen
    assert page.tool("navigate", destination="back").startswith("FAILED")


def test_approval_needs_confirmation_and_the_early_confirm_is_blocked(stack):
    plat, loan = stack
    page = make_page(plat, loan)
    httpx.post(loan.url + "/api/reset")

    t = page.tool("perform_action", action="continue")
    assert "CONFIRMATION REQUIRED" in t and state(loan)["screen"] == "home"
    token = page.pending
    assert page.tool("confirm", token=token).startswith("FAILED: Too soon")
    assert state(loan)["screen"] == "home"
    time.sleep(3.2)
    assert "approved" in page.tool("confirm", token=token)
    assert state(loan)["screen"] == "approved"

    # while approved, normal controls are not available
    assert page.tool("set_control", control="amount", value="50000").startswith("FAILED")
    assert "Back on the offers" in page.tool("perform_action", action="resume")
    assert state(loan)["screen"] == "home"


def test_tap_confirmation_and_cancel(stack):
    plat, loan = stack
    page = make_page(plat, loan)
    httpx.post(loan.url + "/api/reset")

    page.tool("perform_action", action="exit")
    assert "closed" in page.tool("confirm", source="tap", token=page.pending)      # dialog tap: no delay
    assert state(loan)["screen"] == "exited"
    page.tool("perform_action", action="resume")

    page.tool("perform_action", action="continue")
    assert "cancelled" in page.tool("cancel", token=page.pending)
    assert state(loan)["screen"] == "home"


def test_activity_feed_marks_voice_actions(stack):
    plat, loan = stack
    assert any(a["source"] == "voice" for a in httpx.get(loan.url + "/api/audit").json())


def test_platform_audit_has_no_values(stack):
    plat, loan = stack
    log = httpx.get(plat.url + "/v1/audit", headers={"X-Tenant-Key": "loan-e2e"}).json()
    assert log and "40000" not in json.dumps(log)


def test_app_router_covers_every_manifest_item(stack):
    """Every control/action/query/destination the manifest promises has a handler in the app's router."""
    m = json.loads((ROOT / "tenants" / "loan_app" / "backend" / "manifest.json").read_text(encoding="utf-8"))
    js = (ROOT / "tenants" / "loan_app" / "app" / "App.js").read_text(encoding="utf-8")
    block = js[js.index("createRouter({"): js.index("}, [api]);")]
    for group in ("controls", "actions", "queries", "destinations"):
        for item in m[group]:
            assert re.search(rf"\b{item}\b\s*:", block), f"App.js router has no {group[:-1]} handler for '{item}'"
