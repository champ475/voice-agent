"""Mock loan domain (single user). THIS is the tenant's own business logic and data.

The voice platform never imports or sees this. The mobile app is only a view of this state; both touch (REST)
and voice (the app's bridge handlers, which call the same REST API) change it through the same methods.

Every action returns (ok, message). `message` is written to be read aloud.
"""
import time

# Min is 10,000 (the real screen shows 50,000) so the demo phrase "change the loan amount to 40,000" works.
MIN_AMOUNT, MAX_AMOUNT, STEP = 10_000, 350_000, 5_000
DEFAULT_AMOUNT, DEFAULT_TENURE = 315_000, 30
LENDER = "Piramal Finance"
# tenure in months -> interest % per month (mock data)
OFFER_TERMS = {36: 2.10, 30: 2.08, 24: 2.08, 18: 2.05, 12: 2.00}
HOME_OFFERS = [30, 24]  # the two cards on the main screen, as in the design
PROCESSING_FEE_PCT = 2.0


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
        if log:
            self._log(source, "reset_demo", "Demo reset to defaults")
        return True, "Demo reset. Loan amount is 3 lakh 15 thousand rupees with the 30 month offer selected."

    def visible_offers(self) -> list[int]:
        if self.selected in HOME_OFFERS:
            return list(HOME_OFFERS)
        return [HOME_OFFERS[0], self.selected]

    def snapshot(self) -> dict:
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
            "activity": self.audit[-6:][::-1],
        }

    def _log(self, source: str, action: str, detail: str):
        self.audit.append({"ts": time.strftime("%H:%M:%S"), "source": source, "action": action, "detail": detail})
        del self.audit[:-200]

    def _guard(self):
        if self.screen == "approved":
            return "The offer has already been approved. Go back to the offers, or start over."
        if self.screen == "exited":
            return "The application was closed. Resume it to continue, or start over."
        return None

    def _offer_line(self, tenure: int) -> str:
        o = build_offer(self.amount, tenure)
        return f"{o['emi']:,} rupees a month for {tenure} months"

    # ---------- amount ----------
    def set_amount(self, amount: int, source: str = "app"):
        if (g := self._guard()):
            return False, g
        amount = int(amount)
        if amount < MIN_AMOUNT or amount > MAX_AMOUNT:
            self._log(source, "set_loan_amount", f"rejected {inr(amount)} (out of range)")
            return False, (
                f"{spoken(amount)} is outside the allowed range. The loan amount can be between "
                f"{spoken(MIN_AMOUNT)} and {spoken(MAX_AMOUNT)}. Nothing was changed."
            )
        snapped = min(MAX_AMOUNT, max(MIN_AMOUNT, int(amount / STEP + 0.5) * STEP))  # half rounds up (not banker's rounding)
        self.amount = snapped
        self._log(source, "set_loan_amount", f"amount = {inr(snapped)}")
        note = "" if snapped == amount else f" (rounded from {spoken(amount)} because the slider moves in steps of {spoken(STEP)})"
        others = " and ".join(self._offer_line(t) for t in self.visible_offers())
        return True, f"Loan amount set to {spoken(snapped)}{note}. Offers are now {others}."

    def adjust_amount(self, change: int, source: str = "app"):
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
    def select_offer(self, tenure: int, source: str = "app"):
        if (g := self._guard()):
            return False, g
        if tenure is None:
            return False, f"Which offer? Available tenures are {', '.join(map(str, OFFER_TERMS))} months."
        tenure = int(tenure)
        if tenure not in OFFER_TERMS:
            return False, f"There is no {tenure} month offer. Available tenures are {', '.join(map(str, OFFER_TERMS))} months."
        self.selected = tenure
        self._log(source, "select_offer", f"selected {tenure} months")
        return True, f"Selected the {tenure} month offer: {self._offer_line(tenure)}."

    def open_details(self, tenure: int | None = None, source: str = "app"):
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

    def show_all_offers(self, source: str = "app"):
        if (g := self._guard()):
            return False, g
        self.screen, self.details_tenure = "all_offers", None
        self._log(source, "show_all_offers", "opened all offers")
        lines = "; ".join(f"{t} months at {self._offer_line(t).split(' for ')[0]}" for t in OFFER_TERMS)
        return True, f"Showing all {len(OFFER_TERMS)} offers: {lines}."

    def go_back(self, source: str = "app"):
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
        return False, "Already on the main screen."

    def back_to_offers(self, source: str = "app"):
        """Leave the approved/exited result screen and return to the offers (amount and offer are kept)."""
        if self.screen not in ("approved", "exited"):
            return False, "Already on the offers screen."
        was = self.screen
        self.screen, self.details_tenure = "home", None
        self._log(source, "back_to_offers", f"returned to offers after {was}")
        return True, f"Back on the offers screen. Loan amount is {spoken(self.amount)} with the {self.selected} month offer selected."

    def compare(self, source: str = "app"):
        a, b = (build_offer(self.amount, t) for t in self.visible_offers())
        longer, shorter = (a, b) if a["tenure"] > b["tenure"] else (b, a)
        self._log(source, "compare_offers", f"{a['tenure']} vs {b['tenure']} months")
        return True, (
            f"For {spoken(self.amount)}: the {longer['tenure']} month offer has an EMI of {longer['emi']:,} rupees and total interest of "
            f"{spoken(longer['total_interest'])}. The {shorter['tenure']} month offer has an EMI of {shorter['emi']:,} rupees and total interest of "
            f"{spoken(shorter['total_interest'])}. The {shorter['tenure']} month offer saves {spoken(longer['total_interest'] - shorter['total_interest'])} "
            f"in interest but costs {spoken(shorter['emi'] - longer['emi'])} more every month."
        )

    # ---------- the two decisions. Confirmation is NOT here: the app asks the user (touch dialog) or the voice platform does. ----------
    def approve(self, source: str = "app"):
        if (g := self._guard()):
            return False, g
        self.screen, self.details_tenure = "approved", None
        self._log(source, "approve", f"approved {self.selected} month offer, {inr(self.amount)}")
        return True, f"Done. The {self.selected} month offer of {spoken(self.amount)} is approved and the application continues."

    def exit_application(self, source: str = "app"):
        if (g := self._guard()):
            return False, g
        self.screen, self.details_tenure = "exited", None
        self._log(source, "exit", "application closed")
        return True, "The application has been closed."
