"""
payments.py - UPI payment link + QR for a saved ticket, and payment states.

The merchant details come ONLY from server settings (environment variables):
    UPI_VPA          e.g. yourname@okaxis   (the account that receives money)
    UPI_PAYEE_NAME   e.g. Prayaana Vaani Demo
There is NO default: without a valid UPI_VPA the app shows "UPI unavailable"
and the conductor collects cash. Nothing here is a TGSRTC merchant account.

IMPORTANT: showing a QR is NOT payment. A ticket only becomes PAID_UPI when the
conductor checks their UPI app and taps "Payment Verified" (manual check -
there is no payment-gateway confirmation in this prototype).

SIMULATED auto-confirm (demo): real automatic detection needs a payment gateway
(API keys + webhook), which this prototype does not use. So the screen SIMULATES
"payment received" a few seconds after the QR is shown and stores the ticket as
PAID_UPI_SIMULATED - never as PAID_UPI - so no report mistakes it for real money.
"""

import re
from urllib.parse import quote

from app import qr

# Payment states stored with every ticket.
NOT_REQUIRED = "NOT_REQUIRED"        # total is ₹0
PENDING = "PENDING"                  # QR shown / cash not yet confirmed
PAID_CASH = "PAID_CASH"              # conductor confirmed cash received
PAID_UPI = "PAID_UPI"                # conductor manually verified UPI payment
UPI_UNAVAILABLE = "UPI_UNAVAILABLE"  # no valid UPI settings: cash only
PAID_CARD = "PAID_CARD"              # conductor confirmed a card payment on the bank's
                                     # card machine (no card terminal is connected here)
PAID_UPI_SIM = "PAID_UPI_SIMULATED"  # demo auto-confirm: NOT detected from any bank / gateway
STATES = (NOT_REQUIRED, PENDING, PAID_CASH, PAID_UPI, UPI_UNAVAILABLE, PAID_CARD, PAID_UPI_SIM)

# How a ticket was paid, for the shift summary: cash | upi | card | free
PAY_MODES = ("cash", "upi", "card")
OPEN_STATES = (PENDING, UPI_UNAVAILABLE)          # still waiting for money

# name@handle - letters, digits, dot, dash, underscore before @; letters/digits after.
VPA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}@[A-Za-z][A-Za-z0-9]{1,63}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .&'()-]{0,49}$")


def load_config(vpa, name):
    """Validated UPI settings, or None (=> UPI unavailable). Never guesses."""
    vpa = (vpa or "").strip()
    name = (name or "").strip()
    if not VPA_RE.match(vpa) or not NAME_RE.match(name):
        return None
    return {"vpa": vpa, "name": name}


def config_problem(vpa, name):
    """Human-readable reason UPI is unavailable (for the UI and logs)."""
    if not (vpa or "").strip():
        return "UPI_VPA is not set"
    if not VPA_RE.match(vpa.strip()):
        return "UPI_VPA is not a valid UPI ID"
    if not NAME_RE.match((name or "").strip()):
        return "UPI_PAYEE_NAME is missing or invalid"
    return None


def initial_state(total, config):
    if total <= 0:
        return NOT_REQUIRED
    return PENDING if config else UPI_UNAVAILABLE


def amount_text(total):
    """Rupees -> '35.00' (always two decimals)."""
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise ValueError("amount must be whole rupees")
    return "%d.00" % total


def upi_uri(config, total, batch_id):
    """upi://pay?pa=..&pn=..&am=35.00&cu=INR&tn=Prayaana Vaani PV-....
    Every value is percent-encoded; '@' stays readable in the VPA."""
    params = [("pa", quote(config["vpa"], safe="@.-_")),
              ("pn", quote(config["name"], safe="")),
              ("am", amount_text(total)),
              ("cu", "INR"),
              ("tn", quote("Prayaana Vaani " + batch_id, safe=""))]
    return "upi://pay?" + "&".join("%s=%s" % kv for kv in params)


def preview_qr(config, total, ref):
    """QR for the DRAFT on the ticket preview ('Scan to pay'). Scanning is not
    payment: the ticket is marked paid only when the conductor verifies it."""
    uri = upi_uri(config, total, "draft " + ref[:8])
    return {"uri": uri, "qr": qr.encode(uri), "payee_name": config["name"], "vpa": config["vpa"],
            "amount": amount_text(total), "label": "Prototype QR - not a TGSRTC merchant account"}


def demo_qr(total, ref):
    """Placeholder QR when no UPI ID is configured. Plain text (no upi:// link, no payee),
    so scanning it can never send money to anyone."""
    text = "PRAYAANA VAANI DEMO - NOT A PAYMENT QR - Rs %s - %s" % (amount_text(total), ref[:8])
    return {"demo": True, "qr": qr.encode(text), "text": text,
            "label": "Demo QR - set UPI_VPA in .env to receive real UPI payments"}


def payment_view(batch_id, total, state, config, problem=None):
    """What the receipt needs to show. The QR is built here, on the server,
    from the saved ticket's server-calculated total."""
    view = {"batch_id": batch_id, "state": state, "amount": amount_text(total),
            "currency": "INR", "upi": None, "unavailable_reason": None,
            "verification": "manual" if state == PAID_UPI
                            else "simulated" if state == PAID_UPI_SIM else None}
    if state == PENDING and config and total > 0:
        uri = upi_uri(config, total, batch_id)
        view["upi"] = {"uri": uri, "payee_name": config["name"], "vpa": config["vpa"],
                       "qr": qr.encode(uri),
                       "label": "Prototype QR - not a TGSRTC merchant account"}
    elif state == PENDING and total > 0:            # UPI chosen, no UPI ID set: demo QR only
        view["upi"] = dict(demo_qr(total, batch_id), payee_name=None, vpa=None)
    elif state == UPI_UNAVAILABLE:
        view["unavailable_reason"] = problem or "UPI is not configured"
    return view
