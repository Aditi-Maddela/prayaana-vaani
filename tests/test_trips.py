"""End Trip / Start New Trip: per-trip counters vs. the full day-shift waybill,
return trips (route reversed, back to Stop 1), and simulated MeeTicket pass
checks. Run from the project folder:  python -m unittest"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import data, fares
from app.server import make_server
from app.store import Store


class TripStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.now = 1_800_000_000.0
        self.store = Store(os.path.join(self.tmp, "t.db"), clock=lambda: self.now)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def issue(self, route, frm, to, tickets, pay_method=None):
        o = fares.build_order(route, "city_ordinary", frm, to, tickets)
        state = "PAID_CASH" if pay_method == "cash" else "PAID_UPI" if pay_method == "upi" else \
            "NOT_REQUIRED" if o["total"] == 0 else "PENDING"
        self.now += 1
        return self.store.issue(o, "voice", payment_state=state, payment_method=pay_method)

    def test_first_ticket_opens_trip_1(self):
        self.issue("R39", 0, 17, {"full": 2}, "cash")
        trip = self.store.current_trip("R39")
        self.assertEqual((trip["trip_no"], trip["tickets"], trip["route_id"]), (1, 2, "R39"))

    def test_new_trip_snapshots_and_resets(self):
        a = self.issue("R39", 0, 17, {"full": 2}, "cash")
        b = self.issue("R39", 5, 17, {"mahalakshmi": 3})
        c = self.issue("R39", 6, 17, {"full": 1}, "upi")
        self.store.cancel_last(30)                            # c cancelled: not counted
        result = self.store.new_trip("R39-R", "R39")
        done = result["completed"]
        self.assertEqual((done["trip_no"], done["route_id"], done["from"], done["to"]),
                         (1, "R39", "Ashtalakshmi Temple", "CBIT"))
        self.assertEqual((done["tickets"], done["mahalakshmi_zero"], done["cash"], done["upi"]),
                         (5, 3, a["total"], 0))
        self.assertEqual(done["cancelled"], 1)
        self.assertIsNotNone(done["ended_at"])
        new = result["trip"]
        self.assertEqual((new["trip_no"], new["route_id"], new["tickets"], new["cash"]),
                         (2, "R39-R", 0, 0))
        # Tickets now go to Trip #2; Trip #1's snapshot does not change.
        self.issue("R39-R", 0, 10, {"full": 1}, "upi")
        trips = self.store.trips()
        self.assertEqual([(t["trip_no"], t["tickets"]) for t in trips], [(1, 5), (2, 1)])
        # The day-shift waybill still adds up every trip.
        s = self.store.summary()
        self.assertEqual(s["total_tickets"], 6)
        self.assertEqual(s["current_trip"]["trip_no"], 2)
        self.assertEqual(len(s["trips"]), 2)
        self.assertIsNotNone(b)

    def test_occupancy_starts_from_zero_on_a_new_trip(self):
        self.issue("R39", 0, 17, {"full": 4}, "cash")
        self.assertEqual(self.store.occupancy("R39", 5), 4)
        trip = self.store.new_trip("R39", "R39")["trip"]        # same route, reset to 0
        self.assertEqual(self.store.occupancy("R39", 5, trip_no=trip["trip_no"]), 0)
        self.issue("R39", 0, 17, {"full": 1}, "cash")
        self.assertEqual(self.store.occupancy("R39", 5, trip_no=trip["trip_no"]), 1)

    def test_pass_checks_count_per_trip(self):
        self.store.log_pass_check("R39", "Koti", "valid")
        self.store.log_pass_check("R39", "Koti", "invalid")
        with self.assertRaises(ValueError):
            self.store.log_pass_check("R39", "Koti", "maybe")
        self.assertEqual(self.store.current_trip("R39")["pass_checks"], 2)
        self.assertEqual(self.store.summary()["pass_checks"], {"valid": 1, "invalid": 1})

    def test_reset_clears_trips(self):
        self.issue("R39", 0, 17, {"full": 1}, "cash")
        self.store.new_trip("R39-R", "R39")
        self.store.reset()
        self.assertEqual(self.store.trips(), [])


class TripApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.server = make_server("127.0.0.1", 0, os.path.join(cls.tmp, "t.db"), 30)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def setUp(self):
        self.call("POST", "/api/reset", {})

    def test_return_trip_reverses_route(self):
        self.call("POST", "/api/tickets", {"route_id": "R39", "service": "city_ordinary",
                                           "from_index": 0, "to_index": 17, "tickets": {"full": 1},
                                           "method": "voice", "pay_mode": "cash"})
        status, r = self.call("POST", "/api/trips/new", {"route_id": "R39", "reverse_route": True})
        self.assertEqual(status, 201)
        self.assertEqual((r["route_id"], r["stop_index"], r["reversed"]), ("R39-R", 0, True))
        self.assertEqual(r["completed"]["tickets"], 1)
        self.assertEqual((r["trip"]["trip_no"], r["trip"]["from"], r["trip"]["to"]),
                         (2, "CBIT", "Ashtalakshmi Temple"))
        status, r = self.call("POST", "/api/trips/new", {"route_id": "R39-R"})   # same route
        self.assertEqual((r["route_id"], r["trip"]["trip_no"]), ("R39-R", 3))
        _, cur = self.call("GET", "/api/trips/current?route_id=R39-R")
        self.assertEqual(cur["trip"]["trip_no"], 3)
        self.assertEqual(len(cur["trips"]), 3)

    def test_bad_requests(self):
        self.assertEqual(self.call("POST", "/api/trips/new", {"route_id": "NOPE"})[0], 400)
        self.assertEqual(self.call("POST", "/api/trips/new",
                                   {"route_id": "R39", "reverse_route": "yes"})[0], 400)
        self.assertEqual(self.call("POST", "/api/passes/check",
                                   {"route_id": "R39", "stop_index": 99, "result": "valid"})[0], 400)
        self.assertEqual(self.call("POST", "/api/passes/check",
                                   {"route_id": "R39", "stop_index": 3, "result": "fake"})[0], 400)
        status, r = self.call("POST", "/api/passes/check",
                              {"route_id": "R39", "stop_index": 3, "result": "valid"})
        self.assertEqual((status, r["stop"]), (201, "Dilsukhnagar"))


if __name__ == "__main__":
    unittest.main()
