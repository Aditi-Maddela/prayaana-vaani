"""On-bus operations: voice route / service switch, depot voice log, live
occupancy (load bar), route groups, route 219 and Pushpak airport fares.
Run from the project folder:  python -m unittest"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import data, fares, nlu
from app.server import make_server, seat_status
from app.store import Store


def parse(text, route="R39", current=10):
    return nlu.parse_text(text, route_id=route, current_index=current)


class VoiceRouteSwitch(unittest.TestCase):
    def test_by_number(self):
        for text in ("switch route to 219", "route 219", "change route 219", "route two one nine",
                     "రూట్ 219", "रूट 219"):
            r = parse(text)
            self.assertEqual((r["status"], r["command"], r.get("route_id")), ("command", "route", "219"), text)
        self.assertEqual(parse("route R39", route="219", current=0)["route_id"], "R39")

    def test_by_terminus_and_airport(self):
        self.assertEqual(parse("route Warangal")["route_id"], "MGBS-WGL")
        r = parse("route pushpak")                      # two Pushpak routes: ask which
        self.assertEqual({o["id"] for o in r["options"]}, {"PUSHPAK-AC", "PUSHPAK-MYP"})
        r = parse("route Miryalaguda")                  # two routes end there: ask
        self.assertEqual({o["id"] for o in r["options"]}, {"MGBS-MLG", "NLG-MLG"})

    def test_stays_on_current_direction(self):
        self.assertEqual(parse("route 219", route="219-R", current=0)["route_id"], "219-R")

    def test_unknown_route(self):
        r = parse("route 999")
        self.assertTrue(r["not_found"])
        self.assertNotIn("route_id", r)

    def test_only_routes_of_the_current_state(self):
        self.assertTrue(parse("route 219", route="BLR-MYS", current=0)["not_found"])


class VoiceServiceSwitch(unittest.TestCase):
    def test_longest_name_wins(self):
        r = parse("service Metro Express")
        self.assertEqual((r["command"], r["service"], r["on_route"]), ("service", "metro_express", True))
        self.assertEqual(parse("switch service to ordinary")["service"], "city_ordinary")
        self.assertEqual(parse("సర్వీస్ మెట్రో ఎక్స్‌ప్రెస్")["service"], "metro_express")
        self.assertEqual(parse("service palle velugu", route="MGBS-WGL", current=0)["service"], "palle_velugu")

    def test_category_not_on_route(self):
        r = parse("service deluxe")
        self.assertEqual((r["service"], r["on_route"]), ("deluxe", False))

    def test_unknown_category(self):
        self.assertTrue(parse("service spaceship")["not_found"])


class DepotLog(unittest.TestCase):
    def test_kinds_and_minutes(self):
        cases = {
            "log delay 10 minutes": ("delay", 10),
            "delay 15 minutes traffic at Koti": ("delay", 15),
            "report breakdown tyre puncture": ("breakdown", None),
            "log AC not working": ("condition", None),
            "ఆలస్యం 10 నిమిషాలు": ("delay", 10),
            "डिपो देरी 20 मिनट": ("delay", 20),
            "log driver changed at depot": ("other", None),
        }
        for text, (kind, minutes) in cases.items():
            r = parse(text)
            self.assertEqual(r["command"], "log", text)
            self.assertEqual((r["log"]["kind"], r["log"]["minutes"]), (kind, minutes), text)

    def test_ticket_sentences_are_not_logs(self):
        self.assertEqual(parse("two full CBIT")["status"], "ok")
        self.assertEqual(parse("report")["command"], "summary")     # old command unchanged
        self.assertEqual(parse("one express CBIT")["status"], "need_type")


class NewRoutes(unittest.TestCase):
    def test_groups(self):
        kinds = {r["kind"] for r in data.ROUTES}
        self.assertEqual(kinds, {"city", "district", "airport"})
        self.assertEqual(data.ROUTES_BY_ID["PUSHPAK-AC"]["kind"], "airport")
        self.assertEqual([data.stop_name(s) for s, _ in data.ROUTES_BY_ID["219"]["stops"]][:3],
                         ["Secunderabad", "Paradise", "Bowenpally"])

    def test_pushpak_fares_are_directional_and_pair_only(self):
        last = len(data.ROUTES_BY_ID["PUSHPAK-AC"]["stops"]) - 1
        o = fares.build_order("PUSHPAK-AC", "pushpak_ac", 0, last, {"full": 2})
        self.assertEqual((o["printable"], o["total"]), (True, 400))      # JBS -> airport ₹200
        o = fares.build_order("PUSHPAK-AC-R", "pushpak_ac", 0, last, {"full": 1})
        self.assertEqual(o["total"], 450)                                  # airport -> JBS ₹450
        o = fares.build_order("PUSHPAK-AC", "pushpak_ac", 0, 4, {"full": 1})
        self.assertFalse(o["printable"])                                   # JBS -> Mehdipatnam: no report
        o = fares.build_order("PUSHPAK-AC", "pushpak_ac", 0, last, {"mahalakshmi": 1})
        self.assertEqual(o["lines"][0]["status"], "not_valid")            # AC airport bus: not free
        self.assertTrue(o["can_charge_full"])

    def test_219_electric_ac_has_no_invented_fare(self):
        o = fares.build_order("219", "e_metro_ac", 0, 8, {"full": 1})
        self.assertFalse(o["printable"])
        o = fares.build_order("219", "city_ordinary", 0, 8, {"full": 1, "mahalakshmi": 1})
        self.assertTrue(o["printable"])


class Occupancy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.now = 1_800_000_000.0
        self.store = Store(os.path.join(self.tmp, "t.db"), clock=lambda: self.now)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def issue(self, frm, to, tickets, route="R39"):
        o = fares.build_order(route, "city_ordinary", frm, to, tickets)
        return self.store.issue(o, "voice")

    def test_onboard_between_stops(self):
        self.issue(2, 10, {"full": 2, "mahalakshmi": 1})     # 3 people, stops 2..10
        self.issue(5, 7, {"full": 1})                         # 1 person, stops 5..7
        self.assertEqual(self.store.occupancy("R39", 1), 0)   # not boarded yet
        self.assertEqual(self.store.occupancy("R39", 2), 3)
        self.assertEqual(self.store.occupancy("R39", 6), 4)
        self.assertEqual(self.store.occupancy("R39", 7), 3)   # one got down at 7
        self.assertEqual(self.store.occupancy("R39", 10), 0)
        self.assertEqual(self.store.occupancy("R39-R", 6), 0) # other direction is another bus

    def test_cancelled_and_earlier_trips_not_counted(self):
        self.issue(2, 10, {"full": 2})
        trip_start = self.now + 1
        self.now += 10
        self.issue(3, 9, {"full": 1})
        self.assertEqual(self.store.occupancy("R39", 5, since_ts=trip_start), 1)
        self.store.cancel_last(30)
        self.assertEqual(self.store.occupancy("R39", 5, since_ts=trip_start), 0)

    def test_seat_status(self):                 # reserved coaches: no standing room
        self.assertEqual(seat_status(0, 40), (0, "seats_available"))
        self.assertEqual(seat_status(39, 40), (98, "seats_available"))
        self.assertEqual(seat_status(40, 40), (100, "full"))

    def test_only_reservation_categories_are_tracked(self):
        self.assertTrue({"super_luxury", "rajadhani", "lahari_ac", "ksrtc_airavat"} <= fares.RESERVATION_SERVICES)
        for local in ("city_ordinary", "metro_express", "palle_velugu", "pushpak_ac", "bmtc_ordinary"):
            self.assertNotIn(local, fares.RESERVATION_SERVICES)
        flags = {s["id"]: s["reservation"] for s in fares.public_services()}
        self.assertEqual((flags["super_luxury"], flags["city_ordinary"]), (True, False))

    def test_alerts_in_summary_and_reset(self):
        a = self.store.log_alert("R39", "Koti", "delay", "log delay 10 minutes", 10)
        self.assertTrue(a["alert_id"].startswith("AL-"))
        s = self.store.summary()
        self.assertEqual((s["alert_count"], s["alerts"][0]["minutes"]), (1, 10))
        with self.assertRaises(ValueError):
            self.store.log_alert("R39", "Koti", "explosion", "x")
        self.store.reset()
        self.assertEqual(self.store.summary()["alert_count"], 0)


class OperationsApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.server = make_server("127.0.0.1", 0, os.path.join(cls.tmp, "t.db"), 30, capacity=40)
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

    def test_local_bus_not_tracked(self):
        status, r = self.call("GET", "/api/occupancy?route_id=R39&service=city_ordinary&stop_index=4")
        self.assertEqual((status, r["tracked"]), (200, False))
        self.assertNotIn("taken", r)

    def test_reserved_seats_plus_on_bus_tickets(self):
        q = "/api/occupancy?route_id=MGBS-WGL&service=super_luxury&stop_index=4"
        _, first = self.call("GET", q + "&since=0&reserved=25")
        self.assertEqual((first["tracked"], first["taken"], first["free"], first["capacity"]), (True, 25, 15, 40))
        self.assertIn("not connected to TGSRTC Gamyam", first["note"])
        status, _ = self.call("POST", "/api/tickets", {
            "route_id": "MGBS-WGL", "service": "super_luxury", "from_index": 2, "to_index": 9,
            "tickets": {"full": 15}, "method": "voice"})
        self.assertEqual(status, 201)
        _, r = self.call("GET", q + "&since=%s&reserved=25" % first["now"])
        self.assertEqual((r["on_bus_tickets"], r["taken"], r["percent"], r["status"]), (15, 40, 100, "full"))
        self.assertEqual(self.call("GET", q + "&reserved=41")[0], 400)              # more than the bus
        self.assertEqual(self.call("GET", "/api/occupancy?route_id=NOPE&stop_index=0")[0], 400)
        self.assertEqual(self.call("GET", q.replace("stop_index=4", "stop_index=99"))[0], 400)
        self.assertEqual(self.call("GET", "/api/occupancy?route_id=R39&service=deluxe&stop_index=0")[0], 400)

    def test_alert_endpoints(self):
        status, a = self.call("POST", "/api/alerts", {"route_id": "R39", "stop_index": 7,
                                                      "kind": "breakdown", "note": "tyre puncture"})
        self.assertEqual((status, a["stop"], a["kind"]), (201, "Koti", "breakdown"))
        for bad in ({"kind": "boom"}, {"minutes": -1}, {"note": ""}, {"stop_index": 99}):
            body = {"route_id": "R39", "stop_index": 7, "kind": "delay", "note": "late", "minutes": 5}
            body.update(bad)
            self.assertEqual(self.call("POST", "/api/alerts", body)[0], 400, bad)
        _, listing = self.call("GET", "/api/alerts")
        self.assertEqual(len(listing["alerts"]), 1)
        _, summary = self.call("GET", "/api/summary")
        self.assertEqual(summary["alert_count"], 1)

    def test_routes_report_capacity_and_kinds(self):
        _, body = self.call("GET", "/api/routes")
        self.assertEqual(body["bus_capacity"], 40)
        self.assertIn("airport", {r["kind"] for r in body["routes"]})


if __name__ == "__main__":
    unittest.main()
