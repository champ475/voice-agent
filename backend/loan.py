"""Mock loan domain (single user).

Everything the app shows lives here. The mobile app is only a *view* of this state,
and both the voice agent (via MCP tools) and the touch UI (via REST) change it
through the same methods, so they can never disagree.

Every action returns (ok, message). `message` is written to be read aloud.
"""
import time

# Min is ₹10,000 (the real screen shows ₹50,000) so the demo phrase "change the loan amount to 40,000" works.
MIN_AMOUNT, MAX_AMOUNT, STEP = 10_000, 350_000, 5_000
DEFAULT_AMOUNT, DEFAULT_TENURE = 315_000, 30
LENDER = "Piramal Finance"
# tenure in months -> interest % per month (mock data)
OFFER_TERMS = {36: 2.10, 30: 2.08, 24: 2.08, 18: 2.05, 12: 2.00}
HOME_OFFERS = [30, 24]  # the two cards on the main screen, as in the design
PROCESSING_FEE_PCT = 2.0
PENDING_TTL_SECONDS = 60
# A voice "confirm" must come at least this long after the request, so the agent cannot request and
# confirm in one turn: it has to ask the user and wait for an answer. Taps on the screen are exempt.
VOICE_CONFIRM_MIN_DELAY = 3.0

TERMS = {
    "emi": "EMI is the fixed amount you pay every month. It covers part of the loan and part of the interest.",
    "interest": "The interest rate is charged every month on the amount you still owe, not on the original amount.",
    "tenure": "Tenure is how many months you take to repay. A longer tenure lowers the EMI but costs more interest overall.",
    "processing fee": f"The processing fee is a one-time charge of {PROCESSING_FEE_PCT:g} percent of the loan amount (mock figure).",
    "total payable": "Total payable is the EMI multiplied by the number of months. It is the principal plus all the interest.",
    "prepayment": "Prepayment means paying the loan off early. In this mock, early closure is allowed after 6 months with a 4 percent charge.",
}


# ---------- formatting helpers ----------
def inr(n: int) -> str:
    """₹3,15,000 (Indian digit grouping)."""
    s = str(abs(int(n)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return ("-" if n < 0 else "") + "₹" + s


def spoken(n: int) -> str:
    """'3 lakh 15 thousand rupees' – friendlier for text-to-speech than digits."""
    n = int(n)
    lakh, rem = divmod(n, 100_000)
    thousand, rest = divmod(rem, 1_000)
    parts = []
    if lakh:
        parts.append(f"{lakh} lakh")
    if thousand:
        parts.append(f"{thousand} thousand")
    if rest or not parts:
        parts.append(str(rest))
    return " ".join(parts) + " rupees"


def calc_emi(principal: int, monthly_rate_pct: float, months: int) -> int:
    r = monthly_rate_pct / 100
    return round(principal * r / (1 - (1 + r) ** -months))


def build_offer(amount: int, tenure: int) -> dict:
    rate = OFFER_TERMS[tenure]
    emi = calc_emi(amount, rate, tenure)
    total = emi * tenure
    return {
        "lender": LENDER,
        "tenure": tenure,
        "rate": rate,
        "emi": emi,
        "total_payable": total,
        "total_interest": total - amount,
        "processing_fee": round(amount * PROCESSING_FEE_PCT / 100),
        "recommended": tenure == DEFAULT_TENURE,
    }


class LoanSession:
    def __init__(self):
        self.audit: list[dict] = []
        self.reset(log=False)

    # ---------- state ----------
    def reset(self, source: str = "app", log: bool = True):
        self.amount = DEFAULT_AMOUNT
        self.selected = DEFAULT_TENURE
        self.screen = "home"  # home | details | all_offers | approved | exited
        self.details_tenure = None
        self.details_from = "home"
        self.pending = None  # {"action", "summary", "expires"}
        if log:
            self._log(source, "reset_demo", "Demo reset to defaults")
        return True, "Demo reset. Loan amount is 3 lakh 15 thousand rupees with the 30 month offer selected."

    def visible_offers(self) -> list[int]:
        if self.selected in HOME_OFFERS:
            return list(HOME_OFFERS)
        return [HOME_OFFERS[0], self.selected]

    def expire_pending(self) -> bool:
        if self.pending and time.time() > self.pending["expires"]:
            self.pending = None
            return True
        return False

    def snapshot(self) -> dict:
        self.expire_pending()
        pending = None
        if self.pending:
            pending = {
                "action": self.pending["action"],
                "summary": self.pending["summary"],
                "seconds_left": max(0, int(self.pending["expires"] - time.time())),
            }
        return {
            "amount": self.amount,
            "min": MIN_AMOUNT,
            "max": MAX_AMOUNT,
            "step": STEP,
            "selected": self.selected,
            "screen": self.screen,
            "details_tenure": self.details_tenure,
            "visible": self.visible_offers(),
            "offers": [build_offer(self.amount, t) for t in OFFER_TERMS],
            "pending": pending,
            "activity": self.audit[-6:][::-1],
        }

    def _log(self, source: str, action: str, detail: str):
        self.audit.append({"ts": time.strftime("%H:%M:%S"), "source": source, "action": action, "detail": detail})
        del self.audit[:-200]

    def _guard(self):
        if self.screen == "approved":
            return "The offer has already been approved. Use back_to_offers to return to the offers, or reset_demo to start again."
        if self.screen == "exited":
            return "The application was closed. Use back_to_offers to resume it, or reset_demo to start again."
        return None

    def _offer_line(self, tenure: int) -> str:
        o = build_offer(self.amount, tenure)
        return f"{o['emi']:,} rupees a month for {tenure} months"

    # ---------- read ----------
    def describe(self) -> str:
        s = self.selected
        o = build_offer(self.amount, s)
        base = (
            f"Loan amount is {spoken(self.amount)}. Selected offer: {s} months at {o['rate']:g} percent per month, "
            f"EMI {o['emi']:,} rupees. Current screen: {self.screen.replace('_', ' ')}."
        )
        if self.details_tenure:
            base += f" Details are open for the {self.details_tenure} month offer."
        if self.pending:
            base += f" A confirmation is pending for: {self.pending['summary']}"
        return base

    # ---------- amount ----------
    def set_amount(self, amount: int, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        amount = int(amount)
        if amount < MIN_AMOUNT or amount > MAX_AMOUNT:
            self._log(source, "set_loan_amount", f"rejected {inr(amount)} (out of range)")
            return False, (
                f"{spoken(amount)} is outside the allowed range. The loan amount can be between "
                f"{spoken(MIN_AMOUNT)} and {spoken(MAX_AMOUNT)}. Nothing was changed. Ask the user for an amount in that range."
            )
        snapped = min(MAX_AMOUNT, max(MIN_AMOUNT, int(amount / STEP + 0.5) * STEP))  # half rounds up (not banker's rounding)
        self.amount, self.pending = snapped, None
        self._log(source, "set_loan_amount", f"amount = {inr(snapped)}")
        note = "" if snapped == amount else f" (rounded from {spoken(amount)} because the slider moves in steps of {spoken(STEP)})"
        others = " and ".join(self._offer_line(t) for t in self.visible_offers())
        return True, f"Loan amount set to {spoken(snapped)}{note}. Offers are now {others}."

    def adjust_amount(self, change: int, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        if int(change) == 0:
            return False, f"No change requested. The current amount is {spoken(self.amount)}."
        target = self.amount + int(change)
        if target < MIN_AMOUNT or target > MAX_AMOUNT:
            self._log(source, "adjust_loan_amount", f"rejected {change:+,} (would be {inr(target)})")
            over = target > MAX_AMOUNT
            edge = MAX_AMOUNT if over else MIN_AMOUNT
            return False, (
                f"That would go {'above the maximum' if over else 'below the minimum'} of {spoken(edge)}. "
                f"The current amount is {spoken(self.amount)}. Nothing was changed."
            )
        return self.set_amount(target, source)

    # ---------- offers ----------
    def select_offer(self, tenure: int, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        if tenure is None:
            return False, f"Which offer? Available tenures are {', '.join(map(str, OFFER_TERMS))} months."
        tenure = int(tenure)
        if tenure not in OFFER_TERMS:
            return False, f"There is no {tenure} month offer. Available tenures are {', '.join(map(str, OFFER_TERMS))} months."
        self.selected, self.pending = tenure, None
        self._log(source, "select_offer", f"selected {tenure} months")
        return True, f"Selected the {tenure} month offer: {self._offer_line(tenure)}."

    def open_details(self, tenure: int | None = None, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        tenure = self.selected if tenure is None else int(tenure)
        if tenure not in OFFER_TERMS:
            return False, f"There is no {tenure} month offer. Available tenures are {', '.join(map(str, OFFER_TERMS))} months."
        if self.screen != "details":
            self.details_from = self.screen
        self.screen, self.details_tenure = "details", tenure
        o = build_offer(self.amount, tenure)
        self._log(source, "open_offer_details", f"{tenure} month offer")
        return True, (
            f"Opened details for the {tenure} month offer from {o['lender']}. Interest is {o['rate']:g} percent per month. "
            f"EMI is {o['emi']:,} rupees. Total payable is {spoken(o['total_payable'])}, of which interest is "
            f"{spoken(o['total_interest'])}. Processing fee is {spoken(o['processing_fee'])}."
        )

    def show_all_offers(self, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        self.screen, self.details_tenure = "all_offers", None
        self._log(source, "show_all_offers", "opened all offers")
        lines = "; ".join(f"{t} months at {self._offer_line(t).split(' for ')[0]}" for t in OFFER_TERMS)
        return True, f"Showing all {len(OFFER_TERMS)} offers: {lines}."

    def go_back(self, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        if self.screen == "details":
            self.screen, self.details_tenure = self.details_from, None
            self._log(source, "go_back", f"back to {self.screen}")
            return True, "Closed the details."
        if self.screen == "all_offers":
            self.screen = "home"
            self._log(source, "go_back", "back to home")
            return True, "Closed the list of offers."
        return False, "Already on the main screen. Leaving the application is possible but needs the user's confirmation."

    def back_to_offers(self, source: str = "voice"):
        """Leave the approved/exited result screen and return to the offers (amount and offer are kept)."""
        if self.screen not in ("approved", "exited"):
            return False, "Already on the offers screen."
        was = self.screen
        self.screen, self.details_tenure, self.pending = "home", None, None
        self._log(source, "back_to_offers", f"returned to offers after {was}")
        return True, (
            f"Back on the offers screen. Loan amount is {spoken(self.amount)} with the {self.selected} month offer selected."
        )

    def compare(self, source: str = "voice"):
        a, b = (build_offer(self.amount, t) for t in self.visible_offers())
        longer, shorter = (a, b) if a["tenure"] > b["tenure"] else (b, a)
        self._log(source, "compare_offers", f"{a['tenure']} vs {b['tenure']} months")
        return True, (
            f"For {spoken(self.amount)}: the {longer['tenure']} month offer has an EMI of {longer['emi']:,} rupees and total interest of "
            f"{spoken(longer['total_interest'])}. The {shorter['tenure']} month offer has an EMI of {shorter['emi']:,} rupees and total interest of "
            f"{spoken(shorter['total_interest'])}. The {shorter['tenure']} month offer saves {spoken(longer['total_interest'] - shorter['total_interest'])} "
            f"in interest but costs {spoken(shorter['emi'] - longer['emi'])} more every month."
        )

    def explain(self, term: str, source: str = "voice"):
        t = term.strip().lower()
        key = next((k for k in TERMS if len(t) >= 3 and (k in t or t in k)), None)
        self._log(source, "explain_term", term)
        if not key:
            return False, f"I can explain: {', '.join(TERMS)}."
        return True, TERMS[key]

    # ---------- high-risk actions: two-step ----------
    def request_action(self, action: str, source: str = "voice"):
        if (g := self._guard()):
            return False, g
        if action == "continue":
            o = build_offer(self.amount, self.selected)
            summary = f"Approve and continue with the {self.selected} month offer of {spoken(self.amount)} (EMI {o['emi']:,} rupees)"
        else:
            summary = "Exit the loan application"
        now = time.time()
        self.pending = {"action": action, "summary": summary, "created": now, "expires": now + PENDING_TTL_SECONDS}
        self._log(source, f"request_{action}", "waiting for user confirmation")
        return True, (
            f"CONFIRMATION REQUIRED. Nothing has happened yet. Ask the user clearly: '{summary}. Shall I go ahead?' "
            f"Only call confirm_pending_action if they clearly say yes. If they say no, call cancel_pending_action."
        )

    def confirm_pending(self, source: str = "voice"):
        self.expire_pending()
        if not self.pending:
            return False, "There is nothing waiting for confirmation (it may have expired). Nothing was done."
        wait = VOICE_CONFIRM_MIN_DELAY - (time.time() - self.pending["created"])
        if source == "voice" and wait > 0:
            self._log(source, "confirm_too_soon", "blocked: no time for the user to answer")
            return False, (
                "Too soon. The user has not had time to answer. Nothing was done and the confirmation is still pending. "
                "Read the confirmation question to the user, wait for their reply, and only then call confirm_pending_action."
            )
        action = self.pending["action"]
        self.pending = None
        if action == "continue":
            self.screen, self.details_tenure = "approved", None
            self._log(source, "confirm_continue", f"approved {self.selected} month offer, {inr(self.amount)}")
            return True, f"Done. The {self.selected} month offer of {spoken(self.amount)} is approved and the application continues."
        self.screen, self.details_tenure = "exited", None
        self._log(source, "confirm_exit", "application closed")
        return True, "The application has been closed."

    def cancel_pending(self, source: str = "voice"):
        if not self.pending:
            return True, "Nothing was waiting for confirmation."
        what = self.pending["action"]
        self.pending = None
        self._log(source, "cancel_pending", f"cancelled {what}")
        return True, "Okay, cancelled. Nothing was changed."
