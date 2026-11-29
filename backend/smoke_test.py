"""End-to-end check without ElevenLabs or a phone.

Run the server (uvicorn main:app --port 8000), then:  python smoke_test.py [base_url]
It plays the role of the voice agent (MCP client) and of the phone (WebSocket listener).
"""
import asyncio, json, sys
import websockets
from fastmcp import Client

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
WS = BASE.replace("http", "ws", 1) + "/ws"
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  -> {extra}" if extra else ""))
    fails += 0 if cond else 1


async def main():
    async with websockets.connect(WS) as phone, Client(BASE + "/mcp") as agent:
        first = json.loads(await phone.recv())["state"]
        tools = {t.name for t in await agent.list_tools()}
        check("tools listed", {"set_loan_amount", "open_offer_details", "request_continue", "back_to_offers"} <= tools, f"{len(tools)} tools")

        async def call(name, **args):
            r = await agent.call_tool(name, args)
            text = r.content[0].text
            state = json.loads(await asyncio.wait_for(phone.recv(), 3))["state"] if name not in READ_ONLY else None
            return text, state

        READ_ONLY = {"get_loan_state", "compare_offers"}
        await call("reset_demo")

        t, s = await call("set_loan_amount", amount_inr=5000)
        check("below minimum is rejected, state unchanged", t.startswith("FAILED") and s["amount"] == 315000, t[:80])

        t, s = await call("set_loan_amount", amount_inr=40000)
        check("demo phrase: set 40,000 works", s["amount"] == 40000, t)

        t, s = await call("set_loan_amount", amount_inr=200000)
        check("set 2 lakh -> phone gets new amount", s["amount"] == 200000, t)

        t, s = await call("set_loan_amount", amount_inr=1000000)
        check("10 lakh rejected", t.startswith("FAILED") and s["amount"] == 200000)

        t, s = await call("set_loan_amount", amount_inr=42000)
        check("42,000 snapped to 40,000 and says so", s["amount"] == 40000 and "rounded" in t, t[:90])

        t, s = await call("adjust_loan_amount", change_inr=25000)
        check("increase by 25k", s["amount"] == 65000)

        t, s = await call("open_offer_details")
        check("details open for selected offer", s["screen"] == "details" and s["details_tenure"] == 30, t[:80])

        t, s = await call("go_back")
        check("go back", s["screen"] == "home")

        t, s = await call("open_offer_details", tenure_months=24)
        check("details for 24 months", s["details_tenure"] == 24)
        await call("go_back")

        t, s = await call("show_all_offers")
        check("all offers screen", s["screen"] == "all_offers")
        await call("go_back")

        t, s = await call("select_offer", tenure_months=24)
        check("select 24 months", s["selected"] == 24)

        # guardrail: confirm without request must do nothing
        t, s = await call("confirm_pending_action")
        check("confirm without request does nothing", s["screen"] == "home" and "nothing" in t.lower(), t)

        t, s = await call("request_continue")
        check("request_continue only creates a pending confirmation", s["screen"] == "home" and s["pending"]["action"] == "continue")

        t, s = await call("cancel_pending_action")
        check("cancel clears pending", s["pending"] is None and s["screen"] == "home")

        await call("request_continue")
        t, s = await call("confirm_pending_action")
        check("voice confirm in the same turn is blocked", s["screen"] == "home" and s["pending"] is not None and t.startswith("FAILED"), t[:70])
        await asyncio.sleep(3.2)
        t, s = await call("confirm_pending_action")
        check("confirm after request approves", s["screen"] == "approved", t)

        t, s = await call("set_loan_amount", amount_inr=100000)
        check("actions blocked after approval", t.startswith("FAILED"))

        t, s = await call("back_to_offers")
        check("back_to_offers leaves the result screen", s["screen"] == "home", t[:70])

        await call("reset_demo")
        await call("request_exit")
        await asyncio.sleep(3.2)
        t, s = await call("confirm_pending_action")
        check("exit needs and honours confirmation", s["screen"] == "exited")
        await call("reset_demo")

        t, s = await call("explain_term", term="")
        check("explain_term empty term rejected", t.startswith("FAILED"))
        t, s = await call("set_loan_amount", amount_inr=12500)
        check("12,500 rounds up to 15,000", s["amount"] == 15000 if s else True)
        await call("reset_demo")

        r = await agent.call_tool("get_loan_state", {})
        check("get_loan_state readable", "Loan amount" in r.content[0].text, r.content[0].text[:80])
        r = await agent.call_tool("compare_offers", {})
        check("compare_offers", "saves" in r.content[0].text, r.content[0].text[:120])
        r = await agent.call_tool("explain_term", {"term": "EMI"})
        check("explain_term", "monthly" in r.content[0].text.lower() or "month" in r.content[0].text.lower())

    print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
    sys.exit(1 if fails else 0)


asyncio.run(main())
