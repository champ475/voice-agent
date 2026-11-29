"""MCP server: the loan app's capabilities exposed as tools for the ElevenLabs voice agent.

Design rules for voice tools:
  * few, clearly named, one job each; the docstring is what the LLM reads to choose a tool
  * results are short sentences that can be read aloud, never raw JSON
  * validation lives HERE (server side), not in the prompt, so the model cannot talk its way past it
  * high-risk actions are two-step: request_* (nothing happens) -> confirm_pending_action
"""
import os
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from hub import act, session
from loan import MAX_AMOUNT, MIN_AMOUNT, STEP, spoken

STRICT_TAP_CONFIRM = os.getenv("STRICT_TAP_CONFIRM", "0") == "1"

mcp = FastMCP(
    "Loan Assistant",
    instructions="Tools to control a personal-loan screen: change the amount, open offer details, compare offers, and (with confirmation) approve or exit.",
)

READ = {"readOnlyHint": True}


def _say(ok: bool, message: str) -> str:
    return message if ok else f"FAILED: {message}"


# ---------------- read-only ----------------
@mcp.tool(annotations=READ)
async def get_loan_state() -> str:
    """Read what is on the user's screen right now: loan amount, selected offer, current screen and any pending confirmation.
    Call this when the user asks 'what is my loan amount' or before acting if you are unsure of the context."""
    return session.describe()


@mcp.tool(annotations=READ)
async def compare_offers() -> str:
    """Compare the two offers shown on the main screen (EMI, total interest, which is cheaper overall).
    Use for 'which offer is better' or 'what is the difference between the offers'."""
    return _say(*await act(session.compare, source="voice"))


@mcp.tool(annotations=READ)
async def explain_term(term: Annotated[str, Field(description="One of: EMI, interest, tenure, processing fee, total payable, prepayment")]) -> str:
    """Explain a loan term in simple words. Use when the user asks what something means."""
    return _say(*await act(session.explain, term, source="voice"))


# ---------------- change the amount ----------------
SET_AMOUNT_DESC = (
    f"Set the loan amount (the slider) to an exact value in INR. Allowed range is {MIN_AMOUNT:,} to {MAX_AMOUNT:,} rupees "
    f"({spoken(MIN_AMOUNT)} to {spoken(MAX_AMOUNT)}), in steps of {STEP:,}; other values are rounded to the nearest step. "
    "Use for 'change the loan amount to 40,000' or 'set it to 3 lakh'. 40,000 is valid. The EMIs update automatically. "
    "The server validates the range, so call this even if you are unsure; do not refuse on your own."
)


@mcp.tool(description=SET_AMOUNT_DESC)
async def set_loan_amount(
    amount_inr: Annotated[int, Field(description="Loan amount in rupees as a plain integer. Convert spoken forms: '3 lakh' = 300000, 'two and a half lakh' = 250000, '40 thousand' = 40000.")],
) -> str:
    return _say(*await act(session.set_amount, amount_inr, source="voice"))


@mcp.tool()
async def adjust_loan_amount(
    change_inr: Annotated[int, Field(description="Rupees to add (positive) or subtract (negative). 'increase by 25 thousand' = 25000, 'reduce by 1 lakh' = -100000.")],
) -> str:
    """Increase or decrease the loan amount relative to the current value.
    Use for 'increase it a bit', 'add 25,000', 'reduce by 1 lakh' (same as the plus and minus buttons)."""
    return _say(*await act(session.adjust_amount, change_inr, source="voice"))


# ---------------- offers and navigation ----------------
@mcp.tool()
async def select_offer(tenure_months: Annotated[int, Field(description="Offer tenure in months, e.g. 30 or 24")]) -> str:
    """Select an offer (the radio button). Use for 'choose the 24 month plan'."""
    return _say(*await act(session.select_offer, tenure_months, source="voice"))


@mcp.tool()
async def open_offer_details(
    tenure_months: Annotated[int | None, Field(description="Which offer, in months. Omit to use the currently selected offer ('this offer').")] = None,
) -> str:
    """Open the 'View details' screen of an offer and get a spoken summary (rate, EMI, total payable, fees).
    Use for 'show me details about this offer' or 'show details of the 24 month offer'."""
    return _say(*await act(session.open_details, tenure_months, source="voice"))


@mcp.tool()
async def show_all_offers() -> str:
    """Open the 'View all offers' list. Use for 'show me all offers' or 'any other options?'."""
    return _say(*await act(session.show_all_offers, source="voice"))


@mcp.tool()
async def go_back() -> str:
    """Close the details or the offers list and return to the main screen. Use for 'go back' or 'close this'."""
    return _say(*await act(session.go_back, source="voice"))


# ---------------- high-risk actions: two-step confirmation ----------------
@mcp.tool()
async def request_continue() -> str:
    """User wants to approve the selected offer and continue ('continue', 'proceed', 'accept this offer', 'apply').
    This does NOT approve anything. It only prepares a confirmation which you must read to the user."""
    return _say(*await act(session.request_action, "continue", source="voice"))


@mcp.tool()
async def request_exit() -> str:
    """User wants to leave or close the loan application ('exit', 'cancel my application', 'quit').
    This does NOT exit. It only prepares a confirmation which you must read to the user."""
    return _say(*await act(session.request_action, "exit", source="voice"))


@mcp.tool()
async def confirm_pending_action() -> str:
    """Execute the pending approve/exit ONLY after the user has clearly said yes to the confirmation question in this conversation.
    Never call this on your own initiative, and never in the same turn as request_continue or request_exit.
    The server rejects a confirmation that arrives within a few seconds of the request."""
    if STRICT_TAP_CONFIRM:
        return "Voice confirmation is disabled for safety. Ask the user to tap Confirm on the screen."
    return _say(*await act(session.confirm_pending, source="voice"))


@mcp.tool()
async def cancel_pending_action() -> str:
    """Cancel the pending approve/exit when the user says no, wait, or changes their mind."""
    return _say(*await act(session.cancel_pending, source="voice"))


@mcp.tool()
async def back_to_offers() -> str:
    """Leave the 'Offer approved' or 'Application closed' result screen and return to the offers (amount and selected offer are kept).
    Use for 'go back to my offers', 'resume my application', 'I changed my mind'."""
    return _say(*await act(session.back_to_offers, source="voice"))


@mcp.tool()
async def reset_demo() -> str:
    """Reset the demo to its starting state (3 lakh 15 thousand rupees, 30 month offer). Use only if the user asks to start over."""
    return _say(*await act(session.reset, source="voice"))
