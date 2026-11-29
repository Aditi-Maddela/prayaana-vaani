"""
store.py - saves issued tickets in SQLite (a single file, built into Python).

Two tables:
  batches      one row per "print" (one passenger group, one destination)
  batch_items  one row per ticket type inside that batch (2 x Mahalakshmi, ...)

Every function opens its own short connection, so the threaded web server
never shares a connection between threads. A lock makes "pick the next
ticket number + insert" happen as one step.
"""

import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

from app import data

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
"""


class Store:
    def __init__(self, db_path, clock=time.time):
        self.db_path = db_path
        self.clock = clock                 # tests can replace this to "move time"
        self.lock = threading.Lock()
        folder = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(folder, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _now(self):
        ts = self.clock()
        return ts, datetime.fromtimestamp(ts, IST)

    # ------------------------------------------------------------------
    def issue(self, order, method, transcript=None):
        """Save an order that fares.build_order() has already priced."""
        if method not in METHODS:
            raise ValueError("method must be voice, manual or card")
        with self.lock, closing(self._connect()) as db, db:
            ts, now = self._now()
            day = now.strftime("%Y-%m-%d")
            n = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?", (day,)).fetchone()[0]
            batch_id = "PV-%s-%04d" % (now.strftime("%m%d"), n + 1)   # PV-1129-0007
            created_at = now.isoformat(timespec="seconds")
            db.execute(
                "INSERT INTO batches (batch_id, created_at, created_ts, day, route_id, service,"
                " from_index, to_index, from_stop, to_stop, method, transcript, total)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (batch_id, created_at, ts, day, order["route_id"], order["service"],
                 order["from_index"], order["to_index"], order["from"], order["to"],
                 method, transcript, order["total"]))
            db.executemany(
                "INSERT INTO batch_items (batch_id, type, count, fare_each, total)"
                " VALUES (?,?,?,?,?)",
                [(batch_id, l["type"], l["count"], l["fare_each"], l["total"])
                 for l in order["lines"]])
        return {"batch_id": batch_id, "created_at": created_at,
                "order": order, "total": order["total"]}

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
                    "items": [dict(i, label=data.TYPES_BY_ID[i["type"]]["label"])
                              for i in map(dict, items)],
                    "total": r["total"]})
        return out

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
                by_type[r["type"]] += r["n"]
                by_method[r["method"]] += r["n"]
            cash = db.execute("SELECT COALESCE(SUM(total), 0) FROM batches"
                              " WHERE day = ? AND status = 'issued'", (day,)).fetchone()[0]
            batches = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?"
                                 " AND status = 'issued'", (day,)).fetchone()[0]
            cancelled = db.execute("SELECT COUNT(*) FROM batches WHERE day = ?"
                                   " AND status = 'cancelled'", (day,)).fetchone()[0]
        return {"date": day, "by_type": by_type, "total_tickets": sum(by_type.values()),
                "cash": cash, "by_method": by_method, "batches": batches,
                "cancelled_batches": cancelled}

    def reset(self):
        with self.lock, closing(self._connect()) as db, db:
            db.execute("DELETE FROM batch_items")
            db.execute("DELETE FROM batches")

