"""
store.py - saves issued tickets in SQLite (a single file, built into Python).

Two tables:
  batches      one row per "print" (one passenger group, one destination)
  batch_items  one row per ticket type inside that batch (2 x Mahalakshmi, ...)

Every function opens its own short connection, so the threaded web server
never shares a connection between threads. A lock makes "pick the next
ticket number + insert" happen as one step.

Duplicate protection: the browser gives every ticket a transaction id
(txn_id). Saving the same txn_id again returns the ticket already saved
instead of creating a second one (double tap, retry after a network error).

Payments: every ticket has a payment_state (see payments.py). It only changes
through set_payment(), which checks the ticket id, its status and its state.
"""

import hashlib
import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

from app import data, fares, payments
from app.states import STATES

IST = timezone(timedelta(hours=5, minutes=30))   # India has no daylight saving
METHODS = ("voice", "manual", "card")

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    batch_id    TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,      -- ISO time in IST, shown to people
    created_ts  REAL NOT NULL,      -- seconds since 1970, used for the cancel window
    day         TEXT NOT NULL,      -- YYYY-MM-DD in IST, used for "today"
    route_id    TEXT NOT NULL,
    service     TEXT NOT NULL,
    from_index  INTEGER NOT NULL,
    to_index    INTEGER NOT NULL,
    from_stop   TEXT NOT NULL,
    to_stop     TEXT NOT NULL,
    method      TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'issued',   -- issued | cancelled
    transcript  TEXT,
    total       INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS batch_items (
    batch_id   TEXT NOT NULL REFERENCES batches(batch_id),
    type       TEXT NOT NULL,
    count      INTEGER NOT NULL,
    fare_each  INTEGER NOT NULL,
    total      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_batches_day ON batches(day);
-- Depot voice log: bus condition / delay alerts said by the conductor.
CREATE TABLE IF NOT EXISTS alerts (
    alert_id    TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    created_ts  REAL NOT NULL,
    day         TEXT NOT NULL,
    route_id    TEXT NOT NULL,
    stop        TEXT NOT NULL,      -- stop name where the alert was logged
    kind        TEXT NOT NULL,      -- delay | breakdown | condition | other
    minutes     INTEGER,            -- delay in minutes, if said
    note        TEXT NOT NULL       -- what the conductor said
);
"""
ALERT_KINDS = ("delay", "breakdown", "condition", "other")

# Trips: a shift is several one-way trips (Trip #1 Ashtalakshmi Temple -> CBIT,
# Trip #2 back, ...). Every ticket belongs to the trip that was open when it was
# issued. Ending a trip saves its snapshot; the day-shift waybill adds them up.
TRIP_SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    day         TEXT NOT NULL,
    trip_no     INTEGER NOT NULL,
    route_id    TEXT NOT NULL,
    started_ts  REAL NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    snapshot    TEXT,              -- JSON summary saved when the trip ends
    PRIMARY KEY (day, trip_no)
);
-- MeeTicket digital-pass checks (SIMULATED: the conductor looks at the pass).
CREATE TABLE IF NOT EXISTS pass_checks (
    check_id    TEXT PRIMARY KEY,
    day         TEXT NOT NULL,
    created_ts  REAL NOT NULL,
    created_at  TEXT NOT NULL,
    trip_no     INTEGER,
    route_id    TEXT NOT NULL,
    stop        TEXT NOT NULL,
    result      TEXT NOT NULL      -- valid | invalid
);
"""
PASS_RESULTS = ("valid", "invalid")

# Columns added after the first release. Added in place, so existing databases
# (for example a Docker volume) keep their tickets.
NEW_COLUMNS = [
    ("txn_id", "TEXT"),                          # browser's transaction id (unique)
    ("request_hash", "TEXT"),                    # what that transaction asked for
    ("payment_state", "TEXT NOT NULL DEFAULT 'NOT_REQUIRED'"),
    ("paid_at", "TEXT"),
    ("payment_method", "TEXT"),                  # cash | upi | card | free (NULL = not yet paid)
    ("trip_no", "INTEGER"),                      # trip of the shift the ticket belongs to
    ("seats", "TEXT"),                           # reserved seats / berths, e.g. "L3,L4"
    ("subsidy", "INTEGER NOT NULL DEFAULT 0"),   # fare value of the ₹0 scheme tickets
]
LEGACY = "LEGACY_UNTRACKED"   # paid tickets saved before payment tracking existed


class StoreError(Exception):
    """A request the store refuses, with the HTTP status the server should send."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def request_hash(order):
    """Fingerprint of what was ordered (same txn_id must mean the same ticket)."""
    key = {"route": order["route_id"], "service": order["service"],
           "from": order["from_index"], "to": order["to_index"],
           "tickets": {l["type"]: l["count"] for l in order["lines"]}}
    if order.get("seats"):
        key["seats"] = sorted(order["seats"])
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()


def _type_label(type_id, service_id):
    """Label as the conductor saw it: the free scheme is named per state."""
    svc = fares.SERVICES_BY_ID.get(service_id)
    if type_id == "mahalakshmi" and svc is not None:
        return STATES[svc["state"]]["scheme"]["name"]
    return data.TYPES_BY_ID[type_id]["label"]


class Store:
    def __init__(self, db_path, clock=time.time):
        self.db_path = db_path
        self.clock = clock                 # tests can replace this to "move time"
        self.lock = threading.Lock()
        folder = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(folder, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)
            db.executescript(TRIP_SCHEMA)
            have = {r["name"] for r in db.execute("PRAGMA table_info(batches)")}
            for name, kind in NEW_COLUMNS:
                if name not in have:
                    db.execute("ALTER TABLE batches ADD COLUMN %s %s" % (name, kind))
                    if name == "payment_state":   # old paid tickets: state unknown
                        db.execute("UPDATE batches SET payment_state = ? WHERE total > 0",
                                   (LEGACY,))
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_batches_txn ON batches(txn_id)")

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _now(self):
        ts = self.clock()
        return ts, datetime.fromtimestamp(ts, IST)

    # ------------------------------------------------------------------
    def issue(self, order, method, transcript=None, txn_id=None,
              payment_state=payments.NOT_REQUIRED, payment_method=None):
        """Save an order that fares.build_order() has already priced.
        With a txn_id the call is idempotent: the same txn_id returns the ticket
        already saved ("duplicate": True); a different order under the same
        txn_id is refused (409). Everything happens in ONE database transaction,
        so a failed save leaves nothing behind."""
        if method not in METHODS:
            raise ValueError("method must be voice, manual or card")
        if payment_state not in payments.STATES:
            raise ValueError("bad payment state")
        fingerprint = request_hash(order)
        with self.lock, closing(self._connect()) as db, db:
            if txn_id is not None:
                old = db.execute("SELECT * FROM batches WHERE txn_id = ?", (txn_id,)).fetchone()
                if old is not None:
                    if old["request_hash"] != fingerprint:
                        raise StoreError(409, "this transaction id was already used for a different ticket")
                    return {"batch_id": old["batch_id"], "created_at": old["created_at"],
                            "order": order, "total": old["total"], "txn_id": txn_id,
                            "payment_state": old["payment_state"], "status": old["status"],
                            "duplicate": True}
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            n = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?", (day,)).fetchone()[0]
            batch_id = "PV-%s-%04d" % (now.strftime("%m%d"), n + 1)   # PV-1129-0007
            created_at = now.isoformat(timespec="seconds")
            if order["total"] <= 0:
                payment_method = "free"
            paid_at = created_at if payment_state in (payments.PAID_CASH, payments.PAID_CARD) else None
            db.execute(
                "INSERT INTO batches (batch_id, created_at, created_ts, day, route_id, service,"
                " from_index, to_index, from_stop, to_stop, method, transcript, total,"
                " txn_id, request_hash, payment_state, payment_method, paid_at, trip_no,"
                " seats, subsidy)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (batch_id, created_at, ts, day, order["route_id"], order["service"],
                 order["from_index"], order["to_index"], order["from"], order["to"],
                 method, transcript, order["total"], txn_id, fingerprint, payment_state,
                 payment_method, paid_at, self._open_trip(db, day, ts, now, order["route_id"]),
                 ",".join(order.get("seats") or []) or None, order.get("subsidy") or 0))
            db.executemany(
                "INSERT INTO batch_items (batch_id, type, count, fare_each, total)"
                " VALUES (?,?,?,?,?)",
                [(batch_id, l["type"], l["count"], l["fare_each"], l["total"])
                 for l in order["lines"]])
        return {"batch_id": batch_id, "created_at": created_at,
                "order": order, "total": order["total"], "txn_id": txn_id,
                "payment_state": payment_state, "payment_method": payment_method,
                "status": "issued", "duplicate": False}

    def set_payment(self, batch_id, action):
        """Conductor confirms payment for ONE ticket.
        action: "cash" | "upi_verified" | "card" (card machine, confirmed by the conductor).
        Repeating the same confirmation is harmless; anything else is refused."""
        target = {"cash": payments.PAID_CASH, "upi_verified": payments.PAID_UPI,
                  "card": payments.PAID_CARD, "upi_simulated": payments.PAID_UPI_SIM}.get(action)
        if target is None:
            raise StoreError(400, "action must be cash, upi_verified, upi_simulated or card")
        with self.lock, closing(self._connect()) as db, db:
            row = db.execute("SELECT batch_id, status, total, payment_state, paid_at FROM batches"
                             " WHERE batch_id = ?", (batch_id,)).fetchone()
            if row is None:
                raise StoreError(404, "no ticket with that id")
            state = row["payment_state"]
            if row["status"] != "issued":
                raise StoreError(409, "ticket %s was cancelled" % batch_id)
            if state == payments.NOT_REQUIRED or row["total"] <= 0:
                raise StoreError(409, "ticket %s is free - no payment needed" % batch_id)
            if state == target:                       # same confirmation again
                return {"batch_id": batch_id, "total": row["total"], "payment_state": state,
                        "paid_at": row["paid_at"], "changed": False}
            if state not in payments.OPEN_STATES:
                raise StoreError(409, "ticket %s is already marked %s" % (batch_id, state))
            if target in (payments.PAID_UPI, payments.PAID_UPI_SIM) and state != payments.PENDING:
                raise StoreError(409, "UPI was not available for ticket %s" % batch_id)
            _, now = self._now()
            paid_at = now.isoformat(timespec="seconds")
            db.execute("UPDATE batches SET payment_state = ?, paid_at = ?, payment_method = ?"
                       " WHERE batch_id = ?",
                       (target, paid_at, {payments.PAID_CASH: "cash", payments.PAID_UPI: "upi",
                                          payments.PAID_UPI_SIM: "upi",
                                          payments.PAID_CARD: "card"}[target], batch_id))
        return {"batch_id": batch_id, "total": row["total"], "payment_state": target,
                "paid_at": paid_at, "changed": True}

    def recent(self, limit=10):
        with closing(self._connect()) as db:
            rows = db.execute("SELECT * FROM batches ORDER BY created_ts DESC, rowid DESC"
                              " LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                items = db.execute("SELECT type, count, fare_each, total FROM batch_items"
                                   " WHERE batch_id = ? ORDER BY rowid", (r["batch_id"],))
                out.append({
                    "batch_id": r["batch_id"], "created_at": r["created_at"],
                    "from_stop": r["from_stop"], "to_stop": r["to_stop"],
                    "method": r["method"], "status": r["status"], "service": r["service"],
                    "payment_state": r["payment_state"], "paid_at": r["paid_at"],
                    "payment_method": r["payment_method"],
                    "seats": r["seats"].split(",") if r["seats"] else [],
                    "items": [dict(i, label=_type_label(i["type"], r["service"]))
                              for i in map(dict, items)],
                    "total": r["total"]})
        return out

    def occupancy(self, route_id, stop_index, since_ts=0, trip_no=None):
        """Passengers on the bus now: tickets on this route (direction) issued
        since the trip started, boarded at or before this stop and getting
        down after it. Cancelled tickets are not counted."""
        _, now = self._now()
        with closing(self._connect()) as db:
            n = db.execute(
                "SELECT COALESCE(SUM(i.count), 0) FROM batch_items i"
                " JOIN batches b ON b.batch_id = i.batch_id"
                " WHERE b.status = 'issued' AND b.day = ? AND b.route_id = ?"
                " AND b.from_index <= ? AND b.to_index > ? AND b.created_ts >= ?"
                " AND (? IS NULL OR b.trip_no = ?)",
                (now.strftime("%Y-%m-%d"), route_id, stop_index, stop_index, since_ts,
                 trip_no, trip_no)).fetchone()[0]
        return int(n)

    def log_alert(self, route_id, stop, kind, note, minutes=None):
        if kind not in ALERT_KINDS:
            raise ValueError("kind must be one of " + ", ".join(ALERT_KINDS))
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            n = db.execute("SELECT COUNT(*) FROM alerts WHERE day = ?", (day,)).fetchone()[0]
            alert_id = "AL-%s-%03d" % (now.strftime("%m%d"), n + 1)
            row = {"alert_id": alert_id, "created_at": now.isoformat(timespec="seconds"),
                   "route_id": route_id, "stop": stop, "kind": kind, "minutes": minutes,
                   "note": note}
            db.execute("INSERT INTO alerts (alert_id, created_at, created_ts, day, route_id, stop,"
                       " kind, minutes, note) VALUES (?,?,?,?,?,?,?,?,?)",
                       (alert_id, row["created_at"], ts, day, route_id, stop, kind, minutes, note))
        return row

    def alerts(self, limit=50):
        _, now = self._now()
        with closing(self._connect()) as db:
            rows = db.execute("SELECT alert_id, created_at, route_id, stop, kind, minutes, note"
                              " FROM alerts WHERE day = ? ORDER BY created_ts DESC, rowid DESC"
                              " LIMIT ?", (now.strftime("%Y-%m-%d"), limit)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ trips
    def _open_trip(self, db, day, ts, now, route_id):
        """Number of today's open trip; opens Trip #1 on the first ticket of the day."""
        row = db.execute("SELECT trip_no FROM trips WHERE day = ? AND ended_at IS NULL"
                         " ORDER BY trip_no DESC LIMIT 1", (day,)).fetchone()
        if row:
            return row["trip_no"]
        last = db.execute("SELECT COALESCE(MAX(trip_no), 0) FROM trips WHERE day = ?",
                          (day,)).fetchone()[0]
        db.execute("INSERT INTO trips (day, trip_no, route_id, started_ts, started_at)"
                   " VALUES (?,?,?,?,?)",
                   (day, last + 1, route_id, ts, now.isoformat(timespec="seconds")))
        return last + 1

    def _trip_totals(self, db, day, trip_no):
        """Counters of one trip: tickets, ₹0 Mahalakshmi tickets, money by payment mode."""
        out = {"tickets": 0, "batches": 0, "mahalakshmi_zero": 0, "fares_total": 0, "subsidy": 0,
               "cash": 0, "upi": 0, "card": 0, "pending": 0, "cancelled": 0, "pass_checks": 0}
        for r in db.execute("SELECT b.batch_id, b.status, b.total, b.payment_method,"
                            " b.payment_state, b.subsidy FROM batches b WHERE b.day = ? AND b.trip_no = ?",
                            (day, trip_no)):
            if r["status"] != "issued":
                out["cancelled"] += 1
                continue
            out["batches"] += 1
            out["fares_total"] += r["total"]
            out["subsidy"] += r["subsidy"] or 0
            if r["payment_method"] in ("cash", "upi", "card"):
                out[r["payment_method"]] += r["total"]
            elif r["total"] > 0:
                out["pending"] += r["total"]
            for i in db.execute("SELECT type, count, total FROM batch_items WHERE batch_id = ?",
                                (r["batch_id"],)):
                out["tickets"] += i["count"]
                if i["type"] == "mahalakshmi" and i["total"] == 0:
                    out["mahalakshmi_zero"] += i["count"]
        out["pass_checks"] = db.execute("SELECT COUNT(*) FROM pass_checks WHERE day = ?"
                                        " AND trip_no = ?", (day, trip_no)).fetchone()[0]
        return out

    def _trip_view(self, db, row, day):
        route = data.ROUTES_BY_ID.get(row["route_id"])
        view = {"trip_no": row["trip_no"], "route_id": row["route_id"],
                "route_name": route["name"] if route else row["route_id"],
                "from": data.stop_name(route["stops"][0][0]) if route else "",
                "to": data.stop_name(route["stops"][-1][0]) if route else "",
                "started_at": row["started_at"], "started_ts": row["started_ts"],
                "ended_at": row["ended_at"]}
        totals = self._trip_totals(db, day, row["trip_no"])
        if row["snapshot"]:
            try:                                  # an older version's snapshot may lack fields
                totals.update(json.loads(row["snapshot"]))
            except (ValueError, TypeError):
                pass
        view.update(totals)
        return view

    def current_trip(self, route_id):
        """Today's open trip (opened on `route_id` if there is none yet)."""
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            no = self._open_trip(db, day, ts, now, route_id)
            row = db.execute("SELECT * FROM trips WHERE day = ? AND trip_no = ?", (day, no)).fetchone()
            return self._trip_view(db, row, day)

    def new_trip(self, route_id, current_route_id=None):
        """End the open trip (save its snapshot) and start the next one on route_id."""
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            no = self._open_trip(db, day, ts, now, current_route_id or route_id)
            row = db.execute("SELECT * FROM trips WHERE day = ? AND trip_no = ?", (day, no)).fetchone()
            totals = self._trip_totals(db, day, no)
            ended = now.isoformat(timespec="seconds")
            db.execute("UPDATE trips SET ended_at = ?, snapshot = ? WHERE day = ? AND trip_no = ?",
                       (ended, json.dumps(totals), day, no))
            completed = self._trip_view(db, dict(row, ended_at=ended, snapshot=json.dumps(totals)), day)
            db.execute("INSERT INTO trips (day, trip_no, route_id, started_ts, started_at)"
                       " VALUES (?,?,?,?,?)", (day, no + 1, route_id, ts, ended))
            new = db.execute("SELECT * FROM trips WHERE day = ? AND trip_no = ?",
                             (day, no + 1)).fetchone()
            return {"completed": completed, "trip": self._trip_view(db, new, day)}

    def trips(self):
        _, now = self._now()
        day = now.strftime("%Y-%m-%d")
        with closing(self._connect()) as db:
            rows = db.execute("SELECT * FROM trips WHERE day = ? ORDER BY trip_no", (day,)).fetchall()
            return [self._trip_view(db, r, day) for r in rows]

    def has_txn(self, txn_id):
        with closing(self._connect()) as db:
            return db.execute("SELECT 1 FROM batches WHERE txn_id = ?", (txn_id,)).fetchone() is not None

    def taken_seats(self, route_id, from_index, to_index=None):
        """Seats already sold on this trip that overlap the stretch from_index..to_index
        (a seat is free again after its passenger gets down)."""
        _, now = self._now()
        day = now.strftime("%Y-%m-%d")
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            trip_no = self._open_trip(db, day, ts, now, route_id)
            rows = db.execute(
                "SELECT seats, from_index, to_index FROM batches WHERE day = ? AND trip_no = ?"
                " AND route_id = ? AND status = 'issued' AND seats IS NOT NULL",
                (day, trip_no, route_id)).fetchall()
        end = to_index if to_index is not None else 10 ** 6
        taken = set()
        for r in rows:
            if r["from_index"] < end and r["to_index"] > from_index:
                taken.update(r["seats"].split(","))
        return sorted(taken)

    def log_pass_check(self, route_id, stop, result):
        if result not in PASS_RESULTS:
            raise ValueError("result must be valid or invalid")
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            trip_no = self._open_trip(db, day, ts, now, route_id)
            n = db.execute("SELECT COUNT(*) FROM pass_checks WHERE day = ?", (day,)).fetchone()[0]
            check_id = "PC-%s-%03d" % (now.strftime("%m%d"), n + 1)
            db.execute("INSERT INTO pass_checks (check_id, day, created_ts, created_at, trip_no,"
                       " route_id, stop, result) VALUES (?,?,?,?,?,?,?,?)",
                       (check_id, day, ts, now.isoformat(timespec="seconds"), trip_no, route_id,
                        stop, result))
        return {"check_id": check_id, "trip_no": trip_no, "result": result, "stop": stop}

    def cancel_last(self, window_seconds):
        """Cancel the newest issued batch, but only within the time window."""
        with self.lock, closing(self._connect()) as db, db:
            row = db.execute("SELECT batch_id, created_ts FROM batches WHERE status = 'issued'"
                             " ORDER BY created_ts DESC, rowid DESC LIMIT 1").fetchone()
            if row is None:
                return {"cancelled": False, "reason": "nothing_to_cancel"}
            age = self.clock() - row["created_ts"]
            if age > window_seconds:
                return {"cancelled": False, "reason": "window_expired",
                        "batch_id": row["batch_id"], "age_seconds": int(age)}
            db.execute("UPDATE batches SET status = 'cancelled' WHERE batch_id = ?",
                       (row["batch_id"],))
        return {"batch_id": row["batch_id"], "cancelled": True}

    def summary(self):
        """Today's totals (IST). Cancelled batches are not counted in tickets or cash."""
        _, now = self._now()
        day = now.strftime("%Y-%m-%d")
        by_type = {t: 0 for t in data.TYPE_ORDER}
        by_method = {m: 0 for m in METHODS}       # tickets issued by each method
        with closing(self._connect()) as db:
            for r in db.execute(
                    "SELECT i.type, b.method, SUM(i.count) AS n FROM batch_items i"
                    " JOIN batches b ON b.batch_id = i.batch_id"
                    " WHERE b.day = ? AND b.status = 'issued' GROUP BY i.type, b.method",
                    (day,)):
                # .get: a ticket saved by an older version (other type / method) never
                # breaks the waybill
                by_type[r["type"]] = by_type.get(r["type"], 0) + (r["n"] or 0)
                by_method[r["method"]] = by_method.get(r["method"], 0) + (r["n"] or 0)
            cash = db.execute("SELECT COALESCE(SUM(total), 0) FROM batches"
                              " WHERE day = ? AND status = 'issued'", (day,)).fetchone()[0]
            batches = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?"
                                 " AND status = 'issued'", (day,)).fetchone()[0]
            cancelled = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?"
                                   " AND status = 'cancelled'", (day,)).fetchone()[0]
            split = {m: {"amount": 0, "tickets": 0} for m in ("cash", "upi", "card", "free")}
            for r in db.execute("SELECT b.payment_method AS m, COALESCE(SUM(i.count), 0) AS n,"
                                " COALESCE(SUM(i.total), 0) AS amt FROM batches b"
                                " JOIN batch_items i ON i.batch_id = b.batch_id"
                                " WHERE b.day = ? AND b.status = 'issued'"
                                " AND b.payment_method IS NOT NULL GROUP BY b.payment_method",
                                (day,)):
                if r["m"] in split:
                    split[r["m"]] = {"amount": r["amt"], "tickets": r["n"]}
            pay = {state: [0, 0] for state in payments.STATES + (LEGACY,)}
            for r in db.execute("SELECT payment_state, COUNT(*) AS n, COALESCE(SUM(total), 0) AS amt"
                                " FROM batches WHERE day = ? AND status = 'issued'"
                                " GROUP BY payment_state", (day,)):
                pay.setdefault(r["payment_state"], [0, 0])
                pay[r["payment_state"]] = [r["n"], r["amt"]]
        alerts = self.alerts()
        trips = self.trips()
        with closing(self._connect()) as db:
            checks = {r["result"]: r["n"] for r in db.execute(
                "SELECT result, COUNT(*) AS n FROM pass_checks WHERE day = ? GROUP BY result", (day,))}
        return {"date": day, "by_type": by_type, "total_tickets": sum(by_type.values()),
                "alerts": alerts, "alert_count": len(alerts),
                # Trips of the day: the last one is the open (current) trip.
                "trips": trips, "current_trip": next((t for t in trips if not t["ended_at"]), None),
                "pass_checks": {"valid": checks.get("valid", 0), "invalid": checks.get("invalid", 0)},
                "subsidy_total": sum(t["subsidy"] for t in trips),
                "cash": cash, "by_method": by_method, "batches": batches,
                "cancelled_batches": cancelled,
                # "cash" above = value of all fares issued (kept for compatibility).
                # "payments" = what was actually confirmed by the conductor.
                "payments": {"cash_received": pay[payments.PAID_CASH][1],
                             "upi_verified_manually": pay[payments.PAID_UPI][1],
                             "upi_simulated": pay[payments.PAID_UPI_SIM][1],
                             "pending_amount": pay[payments.PENDING][1] + pay[payments.UPI_UNAVAILABLE][1],
                             "pending_tickets": pay[payments.PENDING][0] + pay[payments.UPI_UNAVAILABLE][0],
                             "free_tickets": pay[payments.NOT_REQUIRED][0],
                             "card_received": pay[payments.PAID_CARD][1],
                             # payment split for the shift: amount and tickets per mode
                             "split": split,
                             "untracked_amount": pay[LEGACY][1]}}

    def reset(self):
        with self.lock, closing(self._connect()) as db, db:
            db.execute("DELETE FROM alerts")
            db.execute("DELETE FROM trips")
            db.execute("DELETE FROM pass_checks")
            db.execute("DELETE FROM batch_items")
            db.execute("DELETE FROM batches")

