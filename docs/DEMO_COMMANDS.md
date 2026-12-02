# Demo commands: same 9 tools, two apps, zero platform changes

**What to show:** the ElevenLabs agent has exactly 9 client tools (`platform/agent/tools.json`). They are identical for the loan app and the pay app. Nothing in `platform/` knows what a loan or a payment is. Each app's `manifest.json` tells the platform what its screens, controls, actions and queries are. So the *same tool* behaves differently per app.

Say each line out loud (or type it in the voice panel). The "Tool" column is what the agent calls. The "Loan" and "Pay" columns are what you should see.

Start each app on its home screen. Run Loan first, then Pay, then do the side-by-side section.

---

## Part 1. Loan app (`com.demo.loanvoice`)

| # | Say | Tool called | Expected behaviour |
|---|---|---|---|
| L1 | "What can I do here?" | `get_context` | Agent lists: loan amount slider, offer choice, view details / continue / exit, compare, all offers. Comes from the loan manifest. |
| L2 | "Change the loan amount to 40,000" | `set_control(amount, 40000)` | Slider moves to 40,000, EMIs recalculate. |
| L3 | "Set it to 10 lakh" | `set_control(amount, 1000000)` | **Rejected** by the platform: allowed range is 10 thousand to 3 lakh 50 thousand. Nothing changes. Agent explains the range. |
| L4 | "Increase it by 20,000" | `adjust_control(amount, 20000)` | Slider goes 40,000 to 60,000. |
| L5 | "Select the 24 month plan" | `set_control(offer, 24)` | 24-month offer selected. |
| L6 | "Select the 99 month plan" | `set_control(offer, 99)` | **Rejected**: offer must be one of 12, 18, 24, 30, 36. |
| L7 | "Which offer is better?" | `query(compare)` | Agent compares the two offers shown (EMI, interest, total payable). |
| L8 | "What does EMI mean?" | `explain(emi)` | Agent reads the loan glossary definition. |
| L9 | "What is prepayment?" | `explain(prepayment)` | Loan glossary: early closure after 6 months, 4 percent charge. |
| L10 | "Show me details about this offer" | `perform_action(view_details)` | Details screen opens (low risk, runs directly). |
| L11 | "Go back" | `navigate(back)` | Returns to the offers screen. |
| L12 | "Show all offers" | `navigate(all_offers)` | All-offers screen opens. |
| L13 | "Continue" | `perform_action(continue)` | **High risk**: agent asks "Approve and continue with the ...?" Nothing happens yet. |
| L14 | "No, wait" | `cancel` | Pending action dropped. Screen unchanged. |
| L15 | "Continue" then "Yes" | `perform_action(continue)` then `confirm(token)` | After the yes, the offer is approved. Screen shows approved. |
| L16 | "Go back to the offers" | `perform_action(resume)` | Returns to offers from the approved screen. |
| L17 | "Exit the application" then "Yes" | `perform_action(exit)` then `confirm` | Confirmation first, then application closes. |

---

## Part 2. Pay app (`com.demo.payvoice`)

| # | Say | Tool called | Expected behaviour |
|---|---|---|---|
| P1 | "What can I do here?" | `get_context` | Agent lists: send money, hide balance, balance, recent transactions, account info, scan QR, history, account. Comes from the pay manifest. |
| P2 | "What's my balance?" | `query(balance)` | Balance is **not** read. Agent says: enter your UPI PIN on screen. Platform never sees the balance or PIN. |
| P3 | (tap any 4 digits on screen), then "Okay, I did it. What's my balance?" | `query(balance)` | Agent now reads the balance (24,580 rupees at start). |
| P4 | "Hide my balance" | `perform_action(hide_balance)` | Balance hidden again (low risk, runs directly). |
| P5 | "Show my recent transactions" | `query(recent_transactions)` | Agent reads the last payments. |
| P6 | "What's my UPI ID?" | `query(account_info)` | Agent reads account and UPI ID details. |
| P7 | "Open the QR scanner" | `navigate(scan_qr)` | QR screen opens. |
| P8 | "Go to payment history" | `navigate(history)` | History screen opens. |
| P9 | "Go back" / "Go home" | `navigate(back)` / `navigate(home)` | Navigates. `home` and `back` work on every screen (the `*` entry in the manifest). |
| P10 | "What is UPI?" | `explain(upi)` | Agent reads the pay glossary definition. |
| P11 | "What is a UPI PIN?" | `explain(upi pin)` | Pay glossary: secret code, type it on screen, never say it aloud. |
| P12 | "Go to the send money screen", then "Set the amount to 500" | `navigate(send)`, `set_control(amount, 500)` | Amount field filled with 500. |
| P13 | "Set the amount to 5 lakh" | `set_control(amount, 500000)` | **Rejected**: allowed range is 1 to 1 lakh rupees. |
| P14 | "Send 500 rupees to Rohan" | `perform_action(send_money, {to: Rohan, amount: 500})` | **High risk**: agent asks "Send 500 rupees to Rohan?" Nothing happens yet. |
| P15 | "Yes" | `confirm(token)` | PIN screen opens. Agent tells you to enter the PIN on the screen. It never asks for or hears the PIN. |
| P16 | (tap any 4 digits) | n/a (app handles it) | Payment completes (mock). Balance drops by 500. Agent hears the "last event" screen update. |
| P17 | "Send 500 rupees to Rohan" then "No, cancel" | `perform_action`, then `cancel` | Pending payment dropped. No PIN screen. No money moves. |
| P18 | "Send 100 rupees to Zorblax" | `perform_action(send_money)` | App refuses: can't find Zorblax in contacts. Asks for a saved name or 10 digit number. |
| P19 | "Send 50 rupees to 9876543210" | `perform_action(send_money)` | Works with a raw mobile number too, same confirm then PIN flow. |

---

## Part 3. Side by side: one tool, two apps

Do these back to back to make the point. The tool and the agent are the same. Only the manifest differs.

| Tool | In the Loan app | In the Pay app |
|---|---|---|
| `get_context` ("What can I do here?") | Slider, offers, details, continue, exit | Balance, send money, QR, history, account |
| `set_control` ("Set the amount to ...") | `amount` range 10k to 3.5 lakh, step 5k. "10 lakh" rejected. | `amount` range 1 to 1 lakh, step 1. "5 lakh" rejected. |
| `adjust_control` ("Increase it by ...") | Moves the loan slider | Adjusts the payment amount on the send screen |
| `perform_action` ("Continue" / "Send money") | `continue` approves a loan | `send_money` starts a payment |
| `navigate` ("Go back") | Back from details or all offers | Back or home from any screen |
| `query` ("Compare" / "Balance") | `compare` offers | `balance`, `recent_transactions`, `account_info` |
| `explain` ("What is ...") | EMI, tenure, interest, prepayment | UPI, UPI PIN, QR, UPI ID |
| `confirm` ("Yes") | Approves the loan or exits | Opens the PIN screen to finish the payment |
| `cancel` ("No, wait") | Drops approve or exit | Drops the payment |

### Three lines to say out loud during the demo
1. **"Set the amount to 10 lakh"** in both apps. Same tool, same words. Loan rejects (max 3.5 lakh). Pay rejects (max 1 lakh). Each one quotes its own app's range, and the platform code has no number in it.
2. **"Yes" after a high-risk request** in both apps. Same `confirm` tool. Loan approves a loan. Pay moves on to the PIN screen. Different business, same safety gate.
3. **"What can I do here?"** in both apps. The agent gives a completely different answer from the same `get_context` tool, because it reads each app's manifest.

---

## Proof it is unmodified (optional, for the technical audience)
```bash
# the tool list the agent has: 9 tools, no domain words
cat platform/agent/tools.json

# the platform has no tenant words, the second app added zero platform changes
cd platform && python -m pytest tests/test_contract.py tests/test_two_tenants_one_platform.py -q

# both apps end to end on the same platform
python -m pytest tests/test_e2e_loan.py tests/test_e2e_pay.py -q
```
Each app's behaviour comes only from its own `tenants/<app>/backend/manifest.json`.

## Tips
- If a command does nothing, check the page log in the voice panel: it shows each tool call and result.
- Spoken numbers work: "forty thousand", "50k", "3 lakh" are all converted to digits by the agent.
- Pay PIN: any 4 digits are accepted in the demo. No real money moves.
- Reset the Loan app after approval or exit with "Start over" (`start_over` action). Pay balance resets when the backend restarts.
