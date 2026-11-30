"""Edge cases for live demos: Half Tickets in every input mode, the Miryalaguda
routes, origin = destination, unknown stop then a valid one, free vs paid
tickets, cancel-last window, shift totals, and a key-free Docker start.
Run from the project folder:  python -m unittest"""

import math
import os
import re
import shutil
import tempfile
import unittest

from app import data, fares, nlu, payments
from app.store import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NLG = "NLG-MGBS"
MEHDIPATNAM, CBIT = 10, 17


def parse(text, route="R39", current=MEHDIPATNAM, **kw):
    return nlu.parse_text(text, route_id=route, current_index=current, **kw)


def lines_of(res):
    return {l["type"]: (l["count"], l["status"]) for l in res["order"]["lines"]}


class CityHalfAssumption:
    """Turns the Docker-default prototype city half fare on for one test."""

    def setUp(self):
        self._saved = fares.CITY_HALF_ASSUMPTION
        fares.CITY_HALF_ASSUMPTION = True

    def tearDown(self):
        fares.CITY_HALF_ASSUMPTION = self._saved


class HalfTicketEveryInput(CityHalfAssumption, unittest.TestCase):
    SENTENCES = [
        ("two half one full CBIT", {"half": 2, "full": 1}),
        ("one Mahalakshmi one half CBIT", {"mahalakshmi": 1, "half": 1}),
        ("ఒక హాఫ్ ఒక ఫుల్ సిబిఐటి", {"half": 1, "full": 1}),
        ("రెండు పిల్లలు సిబిఐటి", {"half": 2}),
        ("दो बच्चे एक फुल सीबीआईटी", {"half": 2, "full": 1}),
        ("एक हाफ टिकट सीबीआईटी", {"half": 1}),
        ("rendu half oka full CBIT", {"half": 2, "full": 1}),
        ("one adult one child CBIT", {"full": 1, "half": 1}),
    ]

    def test_voice_and_typed_city(self):           # typed text uses the same parser
        for text, want in self.SENTENCES:
            r = parse(text)
            self.assertEqual(r["status"], "ok", text)
            self.assertTrue(r["order"]["printable"], (text, r["order"]["warnings"]))
            self.assertEqual({k: v[0] for k, v in lines_of(r).items()}, want, text)
            half = [l for l in r["order"]["lines"] if l["type"] == "half"]
            if half:
                full = fares.fare("city_ordinary", r["order"]["km"])
                self.assertEqual(half[0]["fare_each"], math.ceil(full / 2 / 5) * 5, text)  # 50%, up to ₹5
                self.assertIn("PROTOTYPE ASSUMPTION", r["order"]["half_basis"])

    def test_keypad_order(self):                     # keypad sends tickets straight to build_order
        o = fares.build_order("R39", "metro_express", 0, CBIT, {"half": 3, "full": 1})
        self.assertTrue(o["printable"])
        half = next(l for l in o["lines"] if l["type"] == "half")
        self.assertEqual(half["total"], 3 * half["fare_each"])

    def test_district_half_needs_no_assumption(self):
        fares.CITY_HALF_ASSUMPTION = False
        r = parse("two half one full MGBS", route=NLG, current=0)
        self.assertTrue(r["order"]["printable"])
        self.assertIn("TSRTC circular", r["order"]["half_basis"])

    def test_off_soundalike_still_asks(self):
        self.assertEqual(parse("one off CBIT")["reason"], "half_or_off")


class NineRoutes(unittest.TestCase):
    """Telangana 8 routes (city, rural, district, intercity, airport); KA and AP 3 each.
    Every route has its return trip."""
    EXPECTED = {
        "TG": [("505", "city", "Mehdipatnam", "Shankarpally"),
               ("113M", "city", "Uppal X Road", "Mehdipatnam"),
               ("NLG-MLG", "rural", "Nalgonda", "Miryalaguda"),
               ("IBP-HYT", "rural", "Ibrahimpatnam", "Hayathnagar"),
               ("NLG-MGBS", "district", "Nalgonda", "MGBS"),
               ("PUSHPAK", "airport", "JBS", "RGIA Airport"),
               ("PUSHPAK-MYP", "airport", "Miyapur", "RGIA Airport"),
               ("MGBS-BDC", "intercity", "MGBS", "Bhadrachalam")],
        "KA": [("500D", "city", "Silk Board", "Hebbal"),
               ("MYS-BLR", "district", "Mysuru", "Majestic"),
               ("BLR-HBL", "intercity", "Majestic", "Hubballi")],
        "AP": [("VJA-CITY", "city", "Benz Circle", "Gannavaram"),
               ("GNT-VJA", "district", "Guntur", "Vijayawada"),
               ("VJA-VSKP", "intercity", "Vijayawada", "Visakhapatnam")],
    }

    def test_structure(self):
        self.assertEqual(len(data.ROUTES), 28)
        for st, routes in self.EXPECTED.items():
            mine = [r for r in data.ROUTES if r["state"] == st and not r["id"].endswith("-R")]
            self.assertEqual(len(mine), len(routes), st)
            for rid, kind, first, last in routes:
                r = data.ROUTES_BY_ID[rid]
                names = [data.stop_name(s) for s, _ in r["stops"]]
                self.assertEqual((r["kind"], names[0], names[-1]), (kind, first, last), rid)
                kms = [km for _, km in r["stops"]]
                self.assertEqual(kms, sorted(set(kms)), rid)          # strictly increasing
                back = data.ROUTES_BY_ID[rid + "-R"]
                self.assertEqual(data.stop_name(back["stops"][0][0]), last, rid)

    def test_sourced_tiers_issue_tickets(self):
        for rid, sid in [("505", "city_ordinary"), ("113M", "metro_express"), ("NLG-MGBS", "palle_velugu"),
                         ("NLG-MGBS", "express"), ("NLG-MGBS", "palle_velugu"), ("NLG-MGBS", "deluxe"),
                         ("NLG-MGBS", "super_luxury")]:
            last = len(data.ROUTES_BY_ID[rid]["stops"]) - 1
            o = fares.build_order(rid, sid, 0, min(last, 5), {"full": 1})
            self.assertTrue(o["printable"], (rid, sid))
            self.assertGreater(o["total"], 0)

    def test_voice_on_new_routes(self):
        r = parse("rendu ladies oka full MGBS", route=NLG, current=0)
        self.assertEqual((r["status"], r["order"]["to"]), ("ok", "MGBS"))
        self.assertEqual(lines_of(r)["mahalakshmi"], (2, "free"))
        r = parse("ఒక ఫుల్ నల్గొండ", route="NLG-MGBS-R", current=1)
        self.assertEqual((r["order"]["from"], r["order"]["to"]), ("Dilsukhnagar", "Nalgonda"))
        r = parse("one ladies Shankarpally", route="505", current=0)
        self.assertEqual((r["order"]["to"], r["order"]["total"]), ("Shankarpally", 0))
        r = parse("two full Mehdipatnam", route="113M", current=0)
        self.assertEqual(r["order"]["to"], "Mehdipatnam")
        r = parse("one full Hebbal", route="500D", current=0)
        self.assertEqual(r["order"]["to"], "Hebbal")


class StopEdgeCases(unittest.TestCase):
    def test_origin_equals_destination(self):
        r = parse("one full Mehdipatnam")
        self.assertEqual((r["status"], r["reason"], r["same_stop"]), ("invalid", "not_ahead", True))
        self.assertEqual(r["tickets"], {"full": 1})        # passengers kept for the retry
        r = parse("one full from Koti to Koti", current=0)
        self.assertTrue(r["same_stop"])
        self.assertFalse(parse("one full Koti")["same_stop"])   # behind the bus
        with self.assertRaises(ValueError):
            fares.build_order("R39", "city_ordinary", 5, 5, {"full": 1})

    def test_unknown_stop_then_valid_stop(self):
        r = parse("two full Xyzabad")
        self.assertEqual(r["status"], "need_stop")
        self.assertEqual(r["tickets"], {"full": 2})
        r2 = parse("CBIT", pending_tickets=r["tickets"])
        self.assertEqual(r2["status"], "ok")
        self.assertEqual(lines_of(r2), {"full": (2, "paid")})

    def test_valid_stop_in_second_speech_guess_wins(self):
        r = nlu.understand({"route_id": "R39", "current_index": MEHDIPATNAM, "service": "city_ordinary",
                            "alternatives": [{"text": "two full qxzv", "confidence": 0.9},
                                             {"text": "two full CBIT", "confidence": 0.5}]})
        self.assertEqual((r["status"], r["used_alternative"]), ("ok", 1))

    def test_stop_from_another_route(self):
        r = parse("one full Miryalaguda")
        self.assertEqual((r["status"], r["reason"]), ("invalid", "not_on_route"))


class ShiftEdgeCases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.now = 1_800_000_000.0
        self.store = Store(os.path.join(self.tmp, "t.db"), clock=lambda: self.now)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def issue(self, tickets, to=CBIT, upi=None):
        o = fares.build_order("R39", "city_ordinary", MEHDIPATNAM, to, tickets)
        return self.store.issue(o, "voice", payment_state=payments.initial_state(o["total"], upi))

    def test_free_vs_paid_payment_states(self):
        free = self.issue({"mahalakshmi": 2})
        self.assertEqual((free["total"], free["payment_state"]), (0, payments.NOT_REQUIRED))
        cash = self.issue({"full": 1})
        self.assertEqual(cash["payment_state"], payments.UPI_UNAVAILABLE)
        upi = self.issue({"full": 1}, upi={"vpa": "demo@upi", "name": "Demo"})
        self.assertEqual(upi["payment_state"], payments.PENDING)
        self.store.set_payment(cash["batch_id"], "cash")
        self.store.set_payment(upi["batch_id"], "upi_verified")
        p = self.store.summary()["payments"]
        self.assertEqual((p["cash_received"], p["upi_verified_manually"], p["free_tickets"]),
                         (cash["total"], upi["total"], 1))
        self.assertEqual(p["pending_amount"], 0)

    def test_cancel_window_and_totals(self):
        kept = self.issue({"full": 2})
        self.now += 5
        gone = self.issue({"full": 1, "mahalakshmi": 1})
        self.now += 29                               # still inside 30 s of the last ticket
        self.assertTrue(self.store.cancel_last(30)["cancelled"])
        s = self.store.summary()
        self.assertEqual(s["total_tickets"], 2)      # the cancelled batch is not counted
        self.assertEqual(s["cash"], kept["total"])
        self.assertEqual(s["by_type"]["mahalakshmi"], 0)
        self.assertEqual(s["cancelled_batches"], 1)
        self.assertNotEqual(gone["batch_id"], kept["batch_id"])
        self.now += 31                               # the earlier ticket is now too old
        r = self.store.cancel_last(30)
        self.assertEqual((r["cancelled"], r["reason"]), (False, "window_expired"))
        self.assertEqual(self.store.summary()["total_tickets"], 2)

    def test_scheme_name_in_ticket_list(self):
        o = fares.build_order("MYS-BLR-R", "ksrtc_express", 0, 8, {"mahalakshmi": 1})
        self.store.issue(o, "voice")
        self.assertEqual(self.store.recent()[0]["items"][0]["label"], "Shakti")


class ServiceAudit(unittest.TestCase):
    """No surprise dead ends: every Telangana route opens on a bus with a fare,
    and every bus category is used by some route."""

    def test_tg_routes_have_a_priced_service(self):
        for r in data.ROUTES:
            if r["state"] != "TG":
                continue
            self.assertTrue(any(fares.SERVICES_BY_ID[s]["fare_source"] for s in r["services"]), r["id"])

    def test_route_services_are_known_and_tg_has_all_free_tiers(self):
        used = {s for r in data.ROUTES for s in r["services"]}
        self.assertLessEqual(used, set(fares.SERVICES_BY_ID))
        tg = {s for r in data.ROUTES if r["state"] == "TG" for s in r["services"]}
        self.assertLessEqual({"city_ordinary", "metro_express", "express", "palle_velugu"}, tg)
        self.assertLessEqual({"metro_deluxe", "metro_luxury_ac", "deluxe", "pushpak_ac", "rajadhani",
                              "lahari_ac", "lahari_non_ac"}, tg)
        # e-Express does not run on Telangana's city routes
        for rid in ("505", "113M"):
            self.assertNotIn("e_express", data.ROUTES_BY_ID[rid]["services"])

    def test_public_services_have_icons(self):
        icons = {s["icon"] for s in fares.public_services()}
        self.assertLessEqual(icons, {"city", "intercity", "ac", "electric", "sleeper", "premium",
                                     "airport"})
        by_id = {s["id"]: s["icon"] for s in fares.public_services()}
        self.assertEqual(by_id["e_express"], "electric")
        self.assertEqual(by_id["lahari_ac"], "sleeper")
        self.assertEqual(by_id["rajadhani"], "ac")


class DockerStartsWithoutKeys(unittest.TestCase):
    def test_compose_needs_no_env_file_or_secret(self):
        with open(os.path.join(ROOT, "docker-compose.yml"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("env_file", text)
        self.assertIn('"3000:3000"', text.replace("'", '"'))
        for var in re.findall(r"\$\{([A-Z_]+)([^}]*)\}", text):
            self.assertTrue(var[1].startswith(":-"), var[0])     # every variable has a default
        self.assertIn("HALF_FARE_CITY_ASSUMPTION: ${HALF_FARE_CITY_ASSUMPTION:-1}", text)
        self.assertNotRegex(text.lower(), r"api[_-]?key|secret|token")


if __name__ == "__main__":
    unittest.main()
