"""Mock UPI wallet domain (single demo user). THIS is the tenant's own data and rules. No real money, no real bank.

Rules that matter for the voice demo:
  * the balance is hidden until the user enters a (mock) UPI PIN on the screen
  * a payment needs the PIN too; any 4 digits are accepted in the demo
  * the voice platform never sees the balance or the PIN: the app speaks results itself
"""
import time

USER = {"name": "Demo User", "mobile": "9800000010", "upi_id": "demo@upi", "bank": "Demo Bank", "account_tail": "4321"}
MAX_PAYMENT = 100_000
DEFAULT_BALANCE = 24_580

CONTACTS = [
    {"name": "Rohan", "mobile": "9876543210"},
    {"name": "Priya", "mobile": "9123456780"},
    {"name": "Mom", "mobile": "9811122233"},
    {"name": "Landlord", "mobile": "9988776655"},
]


def inr(n) -> str:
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


def contact_name(mobile: str) -> str:
    return next((c["name"] for c in CONTACTS if c["mobile"] == mobile), mobile)


class Wallet:
    def __init__(self):
        self.audit: list[dict] = []
        self.reset()

    def reset(self):
        self.balance = DEFAULT_BALANCE
        self.balance_visible = False
        self.txns = [
            {"id": 1, "to": "Priya", "mobile": "9123456780", "amount": 450, "note": "Lunch", "ts": "Yesterday"},
            {"id": 2, "to": "Landlord", "mobile": "9988776655", "amount": 12000, "note": "Rent share", "ts": "28 Nov"},
            {"id": 3, "to": "Mom", "mobile": "9811122233", "amount": 2000, "note": "", "ts": "25 Nov"},
        ]
        return True, "Demo reset."

    def _log(self, action, detail):
        self.audit.append({"ts": time.strftime("%H:%M:%S"), "action": action, "detail": detail})
        del self.audit[:-100]

    @staticmethod
    def _pin_ok(pin) -> bool:
        return isinstance(pin, str) and len(pin) == 4 and pin.isdigit()

    # ---------- reads ----------
    def home(self) -> dict:
        return {"user": USER, "balance_visible": self.balance_visible,
                "balance": self.balance if self.balance_visible else None,
                "recent": self.txns[:3], "contacts": CONTACTS}

    # ---------- balance (needs the PIN on screen) ----------
    def verify_balance(self, pin):
        if not self._pin_ok(pin):
            return False, "Enter your 4 digit UPI PIN."
        self.balance_visible = True
        self._log("balance_viewed", "after PIN")
        return True, f"Your balance is {self.balance:,} rupees."

    def hide_balance(self):
        self.balance_visible = False
        return True, "Balance hidden."

    # ---------- payment ----------
    def resolve(self, to: str):
        """A contact name or a 10 digit number -> (mobile, display name) or None."""
        t = str(to).strip()
        digits = "".join(ch for ch in t if ch.isdigit())
        if len(digits) == 10 and digits == t.replace(" ", "").replace("-", ""):
            return digits, contact_name(digits)
        c = next((c for c in CONTACTS if c["name"].lower() == t.lower()), None)
        return (c["mobile"], c["name"]) if c else None

    def send(self, to, amount, note, pin):
        who = self.resolve(to)
        if not who:
            return False, f"I could not find {to} in your contacts. Say a 10 digit mobile number or a saved contact name."
        mobile, name = who
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            return False, "The amount must be a number."
        if amount < 1 or amount > MAX_PAYMENT:
            return False, f"The amount must be between 1 and {MAX_PAYMENT:,} rupees."
        if mobile == USER["mobile"]:
            return False, "You cannot send money to yourself."
        if amount > self.balance:
            return False, "Not enough balance for this payment. Nothing was sent."
        if not self._pin_ok(pin):
            return False, "Enter your 4 digit UPI PIN."
        self.balance -= amount
        self.txns.insert(0, {"id": len(self.txns) + 1, "to": name, "mobile": mobile, "amount": amount, "note": note or "", "ts": "Just now"})
        self._log("payment", f"sent to {name}")
        return True, f"Sent {amount:,} rupees to {name}. This is a demo; no real money moved."

    # ---------- spoken summaries ----------
    def recent_spoken(self) -> str:
        if not self.txns:
            return "You have no transactions yet."
        parts = [f"{t['amount']:,} rupees to {t['to']} ({t['ts']})" for t in self.txns[:3]]
        return "Your latest payments: " + "; ".join(parts) + "."

    def account_spoken(self) -> str:
        return (f"Your account is {USER['bank']} ending {USER['account_tail']}, UPI ID {USER['upi_id']}, "
                f"registered mobile ending {USER['mobile'][-4:]}.")
