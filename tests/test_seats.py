"""Reserved-coach seat / berth maps, seats by voice, seat conflicts, and the
Govt subsidy value of ₹0 scheme tickets. Run:  python -m unittest"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import fares, nlu
from app.server import make_server


class Layouts(unittest.TestCase):
    def test_only_reserved_coaches_have_a_map(self):
        for sid in ("super_luxury", "rajadhani", "ksrtc_airavat", "ap_super_luxury", "lahari_ac", "lahari_non_ac"):
            self.assertTrue(fares.seat_labels(sid), sid)
        for sid in ("city_ordinary", "metro_express", "palle_velugu", "express", "e_express", "bmtc_ordinary"):
            self.assertEqual(fares.seat_labels(sid), [], sid)

    def test_seater_and_sleeper_shapes(self):
        self.assertEqual(len(fares.seat_labels("super_luxury")), 40)
        berths = fares.seat_labels("lahari_ac")
        self.assertIn("L3", berths)
        self.assertIn("U15", berths)
        self.assertEqual(len(berths), 30)


class SeatsByVoice(unittest.TestCase):
    def parse(self, text):
        return nlu.parse_text(text, route_id="BLR-HBL", current_index=0, service="ksrtc_airavat")

    def test_seat_numbers_are_not_counts(self):
        cases = {"two full Hubballi seats 12 and 13": ["12", "13"],
                 "one full Hubballi seat number 5": ["5"],
                 "two full seat l three and l four Hubballi": ["L3", "L4"],
                 "Two full tickets to Hubballi, seats L3 and L4": ["L3", "L4"],
                 "రెండు ఫుల్ హుబ్బళ్లి సీట్లు 7 8": ["7", "8"],
                 "दो फुल हुब्बल्ली सीट 9 10": ["9", "10"]}
        for text, seats in cases.items():
            r = self.parse(text)
            self.assertEqual(r["status"], "ok", text)
            self.assertEqual(r["seats"], seats, text)
            self.assertEqual({l["type"]: l["count"] for l in r["order"]["lines"]}, {"full": 2 if len(seats) == 2 else 1}, text)

    def test_no_seats_without_seat_word(self):
        self.assertNotIn("seats", self.parse("three full Hubballi"))


class LahariSleeperRoute(unittest.TestCase):
    def test_lahari_ac_listed_fare_and_berths(self):
        from app import data
        r = data.ROUTES_BY_ID["MGBS-BDC"]
        self.assertEqual((r["kind"], r["services"][0]), ("intercity", "lahari_ac"))
        o = fares.build_order("MGBS-BDC", "lahari_ac", 0, 8, {"full": 2})
        self.assertEqual((o["printable"], o["total"]), (True, 2 * 627))
        self.assertIn("AbhiBus", o["fare_basis"])
        self.assertFalse(fares.build_order("MGBS-BDC", "lahari_ac", 0, 5, {"full": 1})["printable"])
        self.assertFalse(fares.build_order("MGBS-BDC", "lahari_non_ac", 0, 8, {"full": 1})["printable"])
        self.assertEqual(fares.eligibility("mahalakshmi", "lahari_ac"), "pays")

    def test_berths_by_voice(self):
        r = nlu.parse_text("two full Bhadrachalam berths L1 and U1", route_id="MGBS-BDC",
                           current_index=0, service="lahari_ac")
        self.assertEqual((r["status"], r["seats"], r["order"]["total"]), ("ok", ["L1", "U1"], 1254))


class Subsidy(unittest.TestCase):
    def test_value_of_zero_tickets(self):
        o = fares.build_order("NLG-MGBS", "express", 0, 8, {"mahalakshmi": 3, "full": 1})
        self.assertEqual(o["subsidy"], 3 * fares.fare("express", 96))
        o = fares.build_order("NLG-MGBS", "express", 0, 8, {"full": 1})
        self.assertEqual(o["subsidy"], 0)
        o = fares.build_order("500D", "bmtc_ordinary", 0, 9, {"mahalakshmi": 2})   # fare not sourced
        self.assertEqual(o["subsidy"], 0)


class SeatApi(unittest.TestCase):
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

    def issue(self, seats, frm=0, to=8, tickets=None, **extra):
        body = {"route_id": "NLG-MGBS", "service": "super_luxury", "from_index": frm, "to_index": to,
                "tickets": tickets or {"full": len(seats) or 1}, "method": "voice", "seats": seats,
                "pay_mode": "cash"}
        body.update(extra)
        return self.call("POST", "/api/tickets", body)

    def test_map_and_taken(self):
        _, m = self.call("GET", "/api/seats?route_id=NLG-MGBS&service=super_luxury&stop_index=0")
        self.assertEqual(m["layout"]["type"], "seater")
        self.assertEqual(m["taken"], [])
        status, t = self.issue(["3", "4"])
        self.assertEqual((status, t["order"]["seats"]), (201, ["3", "4"]))
        _, m = self.call("GET", "/api/seats?route_id=NLG-MGBS&service=super_luxury&stop_index=2")
        self.assertEqual(m["taken"], ["3", "4"])
        _, recent = self.call("GET", "/api/tickets")
        self.assertEqual(recent["recent"][0]["seats"], ["3", "4"])
        _, m = self.call("GET", "/api/seats?route_id=NLG-MGBS&service=express&stop_index=0")
        self.assertIsNone(m["layout"])                                   # unreserved bus: no map

    def test_conflicts_and_bad_requests(self):
        self.assertEqual(self.issue(["3"], frm=0, to=5)[0], 201)
        self.assertEqual(self.issue(["3"], frm=2, to=8)[0], 409)          # overlapping stretch
        self.assertEqual(self.issue(["3"], frm=5, to=8)[0], 201)          # free again after stop 5
        self.assertEqual(self.issue(["99"])[0], 400)                      # no such seat
        self.assertEqual(self.issue(["7", "7"], tickets={"full": 2})[0], 400)   # repeated
        self.assertEqual(self.issue(["8", "9"], tickets={"full": 1})[0], 400)   # more seats than riders
        self.assertEqual(self.issue(["10"], service="express")[0], 400)   # Express has no seat map
        self.assertEqual(self.issue("12")[0], 400)                        # not a list

    def test_retry_of_saved_ticket_is_a_duplicate_not_a_conflict(self):
        status, first = self.issue(["20"], txn_id="seat-retry-0001")
        self.assertEqual(status, 201)
        status, again = self.issue(["20"], txn_id="seat-retry-0001")
        self.assertEqual((status, again["duplicate"], again["batch_id"]), (200, True, first["batch_id"]))
        self.assertEqual(self.issue(["21"], txn_id="seat-retry-0001")[0], 409)   # same txn, other seat

    def test_subsidy_in_trip_and_shift(self):
        self.call("POST", "/api/tickets", {"route_id": "NLG-MGBS", "service": "express", "from_index": 0,
                                           "to_index": 8, "tickets": {"mahalakshmi": 2}, "method": "voice"})
        _, s = self.call("GET", "/api/summary")
        self.assertEqual(s["subsidy_total"], 2 * fares.fare("express", 96))
        self.assertEqual(s["current_trip"]["subsidy"], 2 * fares.fare("express", 96))


if __name__ == "__main__":
    unittest.main()
