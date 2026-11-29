"""The proof: ONE platform, ONE agent tool list, TWO different apps at the same time, no code shared between them."""
import json
import time

import httpx
import pytest

from e2e_harness import open_voice, start_platform, start_tenant


@pytest.fixture(scope="module")
def stack():
    plat = start_platform("loan=loan-e2e,pay=pay-e2e")
    loan = start_tenant("loan_app", plat, "loan-e2e")
    pay = start_tenant("pay_app", plat, "pay-e2e")
    for t in (loan, pay):
        end = time.time() + 10
        while time.time() < end and not httpx.get(t.url + "/health").json()["platform_registered"]:
            time.sleep(0.2)
    yield plat, loan, pay
    for p in (pay, loan, plat):
        p.stop()


def page(plat, tenant, screen, values=None):
    return open_voice(tenant, plat, host=lambda call: {"status": "done", "spoken": f"ran {call['kind']}:{call['id']}"},
                      context=lambda: {"screen": screen, "values": values or {}, "display": {}})


def test_same_tools_serve_both_domains(stack):
    plat, loan, pay = stack
    tools = httpx.get(plat.url + "/v1/tools").json()["tools"]
    assert len(tools) == 9
    lp, pp, ph = page(plat, loan, "home", {"amount": 315000}), page(plat, pay, "send"), page(plat, pay, "home")
    # identical tool names, different vocabulary
    assert lp.tool("set_control", control="loan amount", value="40000") == "ran set_control:amount"
    assert pp.tool("set_control", control="amount", value="500") == "ran set_control:amount"
    assert lp.tool("navigate", destination="all offers") == "ran navigate:all_offers"
    assert ph.tool("navigate", destination="scan qr") == "ran navigate:scan_qr"
    assert lp.tool("query", item="compare offers") == "ran query:compare"
    assert ph.tool("query", item="check balance") == "ran query:balance"


def test_each_tenant_only_gets_its_own_vocabulary(stack):
    plat, loan, pay = stack
    lp, pp = page(plat, loan, "home", {"amount": 315000}), page(plat, pay, "home")
    assert lp.tool("perform_action", action="send money").startswith("FAILED")      # a loan app cannot send money
    assert pp.tool("perform_action", action="continue").startswith("FAILED")        # a payments app has no 'continue'
    assert "loan amount" in lp.tool("get_context").lower()
    assert "scan any qr" in pp.tool("get_context").lower()
    assert pp.bootstrap()["dynamic_variables"]["capabilities"] != lp.bootstrap()["dynamic_variables"]["capabilities"]


def test_confirmation_engine_is_shared_and_isolated(stack):
    plat, loan, pay = stack
    lp, pp = page(plat, loan, "home", {"amount": 315000}), page(plat, pay, "home")
    lp.tool("perform_action", action="continue")
    pp.tool("perform_action", action="send money", args=json.dumps({"to": "Rohan", "amount": 5}))
    # a token minted in one tenant's session is useless in the other's
    assert lp.tool("confirm", source="tap", token=pp.pending).startswith("FAILED")
    assert pp.tool("confirm", source="tap", token=lp.pending).startswith("FAILED")
    assert lp.tool("confirm", source="tap", token=lp.pending) == "ran action:continue"
    assert pp.tool("confirm", source="tap", token=pp.pending) == "ran action:send_money"


def test_audit_trails_are_separate(stack):
    plat, loan, pay = stack
    la = httpx.get(plat.url + "/v1/audit", headers={"X-Tenant-Key": "loan-e2e"}).json()
    pa = httpx.get(plat.url + "/v1/audit", headers={"X-Tenant-Key": "pay-e2e"}).json()
    assert la and pa
    assert not any(e.get("id") == "send_money" for e in la)
    assert not any(e.get("id") == "continue" for e in pa)
    assert httpx.get(plat.url + "/v1/audit", headers={"X-Tenant-Key": "nope"}).status_code == 401
