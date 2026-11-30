"""
server.py - the web server (Python standard library only).

  python -m app.server          -> http://localhost:3000

It does two jobs:
  1. serves the frontend files in app/static/  (index.html, app.js, ...)
  2. answers the JSON API under /api/          (see README for the full list)

Settings come from environment variables, all with safe defaults, so the app
starts with NO .env file and NO keys:
  PORT=3000   HOST=0.0.0.0   DB_PATH=data/prayana_vaani.db   CANCEL_WINDOW_SECONDS=30
"""

import json
import mimetypes
import os
import re
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

from app import data, fares, nlu, payments, states
from app.store import METHODS, Store, StoreError

TXN_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
MAX_BODY_BYTES = 64 * 1024
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8",
                 ".svg": "image/svg+xml", ".json": "application/json", ".ico": "image/x-icon"}


class ApiError(Exception):
    """Raised inside a handler to send {"error": message} with a status code."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# ---------------------------------------------------------------------------
# API handlers. Each takes (app, body) and returns (status_code, json_object).
# ---------------------------------------------------------------------------
def api_health(app, body):
    return 200, {"ok": True}


def api_routes(app, body):
    return 200, {
        "routes": data.public_routes(),
        "ticket_types": [{"id": t["id"], "label": t["label"], "short": t["short"],
                          "te": t["te"], "hi": t["hi"], "group": t["group"],
                          # special tickets: fixed price and the buses it is valid on,
                          # or "manual" when the conductor types the amount
                          "price": fares.FLAT_TICKETS.get(t["id"], {}).get("price"),
                          "valid_on": sorted(fares.FLAT_TICKETS[t["id"]]["valid"])
                          if t["id"] in fares.FLAT_TICKETS else None,
                          "manual": t["id"] in fares.MANUAL_TICKETS,
                          "journey": t["id"] in fares.JOURNEY_TYPES}
                         for t in data.TICKET_TYPES],
        "duty_modes": [{"id": "city", "label": "City Services"},
                       {"id": "district", "label": "District Services"},
                       {"id": "intercity", "label": "Intercity & Airport"}],
        "services": fares.public_services(),
        "fare_note": fares.FARE_NOTE,
        "cancel_window_seconds": app.cancel_window,
        "default_route": data.DEFAULT_ROUTE,
        "states": states.public_states(),
        "default_state": states.DEFAULT_STATE,
        "bus_capacity": app.capacity,
        "upi": {"available": app.upi is not None, "reason": app.upi_problem,
                "payee_name": app.upi["name"] if app.upi else None},
    }


def api_parse(app, body):
    if not isinstance(body.get("text", ""), str) or not isinstance(body.get("alternatives", []), list):
        raise ApiError(400, "send text (string) or alternatives (list)")
    return 200, nlu.understand(body)


def api_issue(app, body):
    """Issue tickets. Prices are ALWAYS recomputed here - any price the
    browser sends is ignored."""
    method = body.get("method", "voice")
    if method not in METHODS:
        raise ApiError(400, "method must be one of: " + ", ".join(METHODS))
    transcript = body.get("transcript")
    if transcript is not None and not isinstance(transcript, str):
        raise ApiError(400, "transcript must be a string")
    service = body.get("service")
    if not isinstance(service, str) or not service:      # never pick a default bus category
        raise ApiError(400, "service is required")
    try:
        order = fares.build_order(body.get("route_id"), service, body.get("from_index"),
                                  body.get("to_index"), body.get("tickets"), body.get("amounts"))
    except ValueError as err:
        raise ApiError(400, str(err))
    seats = body.get("seats") or []          # reserved coaches: seats / berths to assign
    if not isinstance(seats, list) or not all(isinstance(x, str) for x in seats):
        raise ApiError(400, "seats must be a list of seat numbers")
    if seats:
        labels = fares.seat_labels(service)
        if not labels:
            raise ApiError(400, "%s has no seat reservation" % fares.SERVICES_BY_ID[service]["label"])
        if len(set(seats)) != len(seats) or set(seats) - set(labels):
            raise ApiError(400, "unknown or repeated seat number")
        riders = sum(l["count"] for l in order["lines"] if l["type"] in fares.JOURNEY_TYPES)
        if len(seats) > riders:
            raise ApiError(400, "%d seats for %d passengers" % (len(seats), riders))
        busy = set(app.store.taken_seats(order["route_id"], order["from_index"], order["to_index"]))
        # A retry of a ticket already saved holds these seats itself: store.issue()
        # answers it as a duplicate (or 409 if the order differs).
        retry = isinstance(body.get("txn_id"), str) and app.store.has_txn(body["txn_id"])
        if busy & set(seats) and not retry:
            raise ApiError(409, "seat already taken: " + ", ".join(sorted(busy & set(seats))))
        order["seats"] = seats
    pay_mode = body.get("pay_mode")          # optional one-tap print: cash | upi | card
    if pay_mode is not None and pay_mode not in payments.PAY_MODES:
        raise ApiError(400, "pay_mode must be cash, upi or card")
    if not order["printable"]:   # free ticket not valid / eligibility or fare unverified
        raise ApiError(400, "; ".join(w["message"] for w in order["warnings"]))
    txn_id = body.get("txn_id")
    if txn_id is not None and (not isinstance(txn_id, str) or not TXN_ID_RE.match(txn_id)):
        raise ApiError(400, "txn_id must be 8-64 letters, digits or dashes")
    # Merchant details come from server settings only - nothing from the request.
    state = payments.initial_state(order["total"], app.upi)
    pay_method = None
    if order["total"] > 0 and pay_mode == "cash":       # conductor has the cash in hand
        state, pay_method = payments.PAID_CASH, "cash"
    elif order["total"] > 0 and pay_mode == "card":     # paid on the bank's card machine
        state, pay_method = payments.PAID_CARD, "card"
    elif order["total"] > 0 and pay_mode == "upi":      # QR shown (demo QR without a UPI ID)
        state = payments.PENDING
    try:
        saved = app.store.issue(order, method, (transcript or "")[:500] or None, txn_id, state,
                                pay_method)
    except StoreError as err:
        raise ApiError(err.status, err.message)
    except sqlite3.Error as err:
        app.log("database error while saving ticket: %r" % err)
        raise ApiError(503, "ticket NOT saved (database error) - please try again")
    saved["payment"] = _payment_view(app, saved["batch_id"], saved["total"], saved["payment_state"])
    return (200 if saved["duplicate"] else 201), saved


def _payment_view(app, batch_id, total, state):
    return payments.payment_view(batch_id, total, state, app.upi, app.upi_problem)


def api_seats(app, body):
    """GET /api/seats?route_id=&service=&stop_index= - seat/berth map and seats taken
    on this trip from this stop on (reserved coaches only)."""
    route = data.ROUTES_BY_ID.get(body.get("route_id"))
    if route is None:
        raise ApiError(400, "unknown route")
    service = body.get("service")
    layout = fares.SEAT_LAYOUTS.get(service) if service in route["services"] else None
    try:
        stop = int(body.get("stop_index", 0))
    except (TypeError, ValueError):
        raise ApiError(400, "stop_index must be a number")
    if layout is None:
        return 200, {"layout": None, "taken": []}
    return 200, {"layout": layout, "taken": app.store.taken_seats(route["id"], stop),
                 "note": "Typical seat layout for the demo; not a depot's exact coach."}


def api_price(app, body):
    """POST /api/price - price an order without saving it (keypad, amount entry)."""
    service = body.get("service")
    if not isinstance(service, str) or not service:
        raise ApiError(400, "service is required")
    try:
        return 200, {"order": fares.build_order(body.get("route_id"), service,
                                                body.get("from_index"), body.get("to_index"),
                                                body.get("tickets"), body.get("amounts"))}
    except ValueError as err:
        raise ApiError(400, str(err))


def api_upi_preview(app, body):
    """GET /api/upi-preview?amount=35&ref=<txn id> - 'Scan to pay' QR for a draft."""
    ref = body.get("ref", "")
    try:
        amount = int(body.get("amount", ""))
    except (TypeError, ValueError):
        raise ApiError(400, "amount must be whole rupees")
    if not 0 < amount <= 100000 or not TXN_ID_RE.match(ref):
        raise ApiError(400, "amount 1-100000 and a valid ref are required")
    if app.upi is None:
        # No UPI ID configured: a DEMO QR so the screen still shows where the QR goes.
        # It is plain text, not a upi:// link - a UPI app cannot pay anyone with it.
        return 200, dict(payments.demo_qr(amount, ref), available=False, reason=app.upi_problem)
    return 200, dict(payments.preview_qr(app.upi, amount, ref), available=True)


def api_payment(app, body):
    """Conductor confirms payment for one saved ticket: {batch_id, action}.
    action "cash" = cash received; "upi_verified" = conductor checked the UPI app;
    "upi_simulated" = demo auto-confirm (stored as PAID_UPI_SIMULATED, never as real)."""
    batch_id, action = body.get("batch_id"), body.get("action")
    if not isinstance(batch_id, str) or not batch_id:
        raise ApiError(400, "batch_id is required")
    if action == "upi_verified" and app.upi is None:   # only a demo QR was shown
        raise ApiError(409, "UPI is not set up - nothing to verify")
    try:
        result = app.store.set_payment(batch_id, action)
    except StoreError as err:
        raise ApiError(err.status, err.message)
    result["payment"] = _payment_view(app, batch_id, result["total"], result["payment_state"])
    return 200, result


def api_recent(app, body):
    return 200, {"recent": app.store.recent()}


def api_cancel_last(app, body):
    return 200, app.store.cancel_last(app.cancel_window)


def api_summary(app, body):
    try:
        return 200, app.store.summary()
    except Exception as err:      # show WHY on the waybill (and in `docker compose logs`)
        import traceback
        traceback.print_exc()
        raise ApiError(500, "waybill error: %s: %s" % (type(err).__name__, err))


def seat_status(taken, capacity):
    """Reservation buses have no standing passengers: a seat is free or not."""
    percent = round(100 * taken / capacity) if capacity else 0
    return percent, ("seats_available" if taken < capacity else "full")


def api_occupancy(app, body):
    """GET /api/occupancy?route_id=MGBS-WGL&service=super_luxury&stop_index=4&since=…&reserved=12
    Seat occupancy of a RESERVATION bus: seats booked in advance (from the
    reservation chart, entered by the conductor) + tickets issued on the bus
    this trip for passengers still on board. Local buses are not tracked.
    Not connected to TGSRTC Gamyam or any reservation system."""
    route = data.ROUTES_BY_ID.get(body.get("route_id"))
    if route is None:
        raise ApiError(400, "unknown route")
    try:
        stop_index = int(body.get("stop_index", 0))
        since = float(body.get("since", 0) or 0)
        reserved = int(body.get("reserved", 0) or 0)
    except (TypeError, ValueError):
        raise ApiError(400, "stop_index, since and reserved must be numbers")
    if not 0 <= stop_index < len(route["stops"]):
        raise ApiError(400, "stop index out of range")
    service = body.get("service")
    out = {"route_id": route["id"], "service": service, "now": app.store.clock(),
           "stop": data.stop_name(route["stops"][stop_index][0]), "stop_index": stop_index}
    if service not in route["services"]:
        raise ApiError(400, "service does not run on this route")
    if service not in fares.RESERVATION_SERVICES:
        return 200, dict(out, tracked=False,
                         reason="no seat reservation on this bus category - passengers just board")
    capacity = len(fares.seat_labels(service)) or app.capacity     # a seat map knows its size
    if not 0 <= reserved <= capacity:
        raise ApiError(400, "reserved must be 0-%d" % capacity)
    trip_no = app.store.current_trip(route["id"])["trip_no"]      # this trip only
    on_bus = app.store.occupancy(route["id"], stop_index, since, trip_no)
    taken = reserved + on_bus
    percent, status = seat_status(taken, capacity)
    return 200, dict(out, tracked=True, reserved=reserved, on_bus_tickets=on_bus, taken=taken,
                     capacity=capacity, free=max(0, capacity - taken),
                     percent=percent, status=status,
                     note="Prototype: advance bookings are entered by the conductor from the "
                          "reservation chart; not connected to TGSRTC Gamyam or any booking system.")


def api_alert_log(app, body):
    """POST /api/alerts {route_id, stop_index, kind, minutes?, note} - depot voice log."""
    route = data.ROUTES_BY_ID.get(body.get("route_id"))
    if route is None:
        raise ApiError(400, "unknown route")
    stop_index, minutes, note = body.get("stop_index"), body.get("minutes"), body.get("note")
    if not isinstance(stop_index, int) or isinstance(stop_index, bool) \
            or not 0 <= stop_index < len(route["stops"]):
        raise ApiError(400, "stop_index out of range")
    if minutes is not None and (not isinstance(minutes, int) or isinstance(minutes, bool)
                                or not 0 <= minutes <= 600):
        raise ApiError(400, "minutes must be 0-600")
    if not isinstance(note, str) or not note.strip() or len(note) > 200:
        raise ApiError(400, "note must be 1-200 characters")
    try:
        row = app.store.log_alert(route["id"], data.stop_name(route["stops"][stop_index][0]),
                                  body.get("kind"), note.strip(), minutes)
    except ValueError as err:
        raise ApiError(400, str(err))
    return 201, row


def api_trip_current(app, body):
    """GET /api/trips/current?route_id=R39 - the open trip of the shift (Trip #n)."""
    route = data.ROUTES_BY_ID.get(body.get("route_id")) or data.ROUTES_BY_ID[data.DEFAULT_ROUTE]
    return 200, {"trip": app.store.current_trip(route["id"]), "trips": app.store.trips()}


def api_trip_new(app, body):
    """POST /api/trips/new {route_id, reverse_route?} - end this trip, start the next.
    reverse_route: true starts the return trip (CBIT -> Ashtalakshmi Temple) at Stop 1."""
    route = data.ROUTES_BY_ID.get(body.get("route_id"))
    if route is None:
        raise ApiError(400, "unknown route")
    reverse = body.get("reverse_route", False)
    if not isinstance(reverse, bool):
        raise ApiError(400, "reverse_route must be true or false")
    target = data.ROUTES_BY_ID[route["reverse_id"]] if reverse else route
    result = app.store.new_trip(target["id"], route["id"])
    result.update(route_id=target["id"], stop_index=0, reversed=reverse)
    return 201, result


def api_pass_check(app, body):
    """POST /api/passes/check {route_id, stop_index, result: valid|invalid}
    SIMULATED MeeTicket pass check - the app is not connected to MeeTicket."""
    route = data.ROUTES_BY_ID.get(body.get("route_id"))
    if route is None:
        raise ApiError(400, "unknown route")
    i = body.get("stop_index")
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(route["stops"]):
        raise ApiError(400, "stop_index out of range")
    try:
        return 201, app.store.log_pass_check(route["id"], data.stop_name(route["stops"][i][0]),
                                             body.get("result"))
    except ValueError as err:
        raise ApiError(400, str(err))


def api_alerts(app, body):
    return 200, {"alerts": app.store.alerts()}


def api_reset(app, body):
    app.store.reset()
    return 200, {"ok": True}


ROUTES = {
    ("GET", "/api/health"): api_health,
    ("GET", "/api/routes"): api_routes,
    ("POST", "/api/parse"): api_parse,
    ("POST", "/api/tickets"): api_issue,
    ("GET", "/api/tickets"): api_recent,
    ("POST", "/api/tickets/cancel-last"): api_cancel_last,
    ("POST", "/api/tickets/payment"): api_payment,
    ("POST", "/api/price"): api_price,
    ("GET", "/api/seats"): api_seats,
    ("GET", "/api/upi-preview"): api_upi_preview,
    ("GET", "/api/summary"): api_summary,
    ("POST", "/api/reset"): api_reset,
    ("GET", "/api/occupancy"): api_occupancy,
    ("GET", "/api/alerts"): api_alerts,
    ("POST", "/api/alerts"): api_alert_log,
    ("GET", "/api/trips/current"): api_trip_current,
    ("POST", "/api/trips/new"): api_trip_new,
    ("POST", "/api/passes/check"): api_pass_check,
}


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "PrayaanaVaani/1.0"

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if not path.startswith("/api/"):
            if method == "GET":
                return self._serve_static(path)
            return self._send_json(405, {"error": "method not allowed"})

        handler = ROUTES.get((method, path.rstrip("/") or "/"))
        if handler is None:
            known = any(p == path for (_, p) in ROUTES)
            return self._send_json(405 if known else 404,
                                   {"error": "method not allowed" if known else "not found"})
        try:
            body = self._read_json() if method == "POST" else \
                dict(parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else ""))
            status, payload = handler(self.server.app, body)
        except ApiError as err:
            status, payload = err.status, {"error": err.message}
        except Exception as err:                      # never crash the server
            self.log_error("internal error: %r", err)
            status, payload = 500, {"error": "internal server error"}
        self._send_json(status, payload)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "bad Content-Length")
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "request too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "invalid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "JSON body must be an object")
        return body

    def _send_json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _serve_static(self, path):
        if path == "/":
            path = "/index.html"
        # Resolve the real file path and make sure it stays inside STATIC_DIR,
        # so "/../server.py" can never be downloaded.
        full = os.path.realpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep) or not os.path.isfile(full):
            return self._send_json(404, {"error": "not found"})
        ext = os.path.splitext(full)[1].lower()
        ctype = CONTENT_TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            raw = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        if os.environ.get("QUIET") != "1":
            sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))


class App:
    """What every request needs: the database and the settings."""

    def __init__(self, db_path, cancel_window, upi_vpa=None, upi_name=None, capacity=50):
        self.store = Store(db_path)
        self.cancel_window = cancel_window
        self.capacity = capacity if isinstance(capacity, int) and 1 <= capacity <= 200 else 50
        self.upi = payments.load_config(upi_vpa, upi_name)          # None = UPI unavailable
        self.upi_problem = None if self.upi else payments.config_problem(upi_vpa, upi_name)

    def log(self, message):
        sys.stderr.write(message + "\n")


def make_server(host="0.0.0.0", port=3000, db_path="data/prayana_vaani.db", cancel_window=30,
                upi_vpa=None, upi_name=None, capacity=50):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.app = App(db_path, cancel_window, upi_vpa, upi_name, capacity)
    return server


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        print("Ignoring bad %s=%r, using %s" % (name, os.environ.get(name), default))
        return default


def main():
    port = _env_int("PORT", 3000)
    host = os.environ.get("HOST", "0.0.0.0")
    db_path = os.environ.get("DB_PATH", "data/prayana_vaani.db")
    window = _env_int("CANCEL_WINDOW_SECONDS", 30)
    server = make_server(host, port, db_path, window,
                         os.environ.get("UPI_VPA"), os.environ.get("UPI_PAYEE_NAME"),
                         _env_int("BUS_CAPACITY", 50))
    app = server.app
    print("UPI QR: " + ("enabled for %s (%s)" % (app.upi["vpa"], app.upi["name"]) if app.upi
                        else "unavailable - %s (cash only)" % app.upi_problem), flush=True)
    print("Prayaana Vaani running on http://localhost:%d  (database: %s)" % (port, db_path),
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
