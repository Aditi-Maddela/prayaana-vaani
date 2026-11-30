"""Multi-state tests: Telangana (Mahalakshmi), Karnataka (Shakti), Andhra Pradesh
(Stree Shakti). Run from the project folder:  python -m unittest"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import data, fares, nlu, phonetic, states
from app.server import make_server

MYS = len(data.ROUTES_BY_ID["MYS-BLR-R"]["stops"]) - 1      # Mysuru
MANDYA = [s for s, _ in data.ROUTES_BY_ID["MYS-BLR-R"]["stops"]].index("mandya")


def status_of(o, type_id):
    return next(l["status"] for l in o["lines"] if l["type"] == type_id)


class Config(unittest.TestCase):
    """The per-state table is consistent, so adding a state stays data-only."""

    def test_every_service_and_route_belongs_to_a_known_state(self):
        for s in fares.SERVICES:
            self.assertIn(s["state"], states.STATES, s["id"])
        for r in data.ROUTES:
            self.assertIn(r["state"], states.STATES, r["id"])
            for sid in r["services"]:            # no bus from another state on a route
                self.assertEqual(fares.SERVICES_BY_ID[sid]["state"], r["state"], (r["id"], sid))

    def test_default_routes_exist_in_their_state(self):
        for st in states.STATES.values():
            self.assertEqual(data.ROUTES_BY_ID[st["default_route"]]["state"], st["id"])

    def test_scheme_lists_use_only_own_services(self):
        for st in states.STATES.values():
            own = {sid for sid, s in fares.SERVICES_BY_ID.items() if s["state"] == st["id"]}
            sch = st["scheme"]
            self.assertLessEqual(sch["free"] | sch["not_covered"], own, st["id"])
            self.assertFalse(sch["free"] & sch["not_covered"], st["id"])
            self.assertIn(sch["source"], fares.SOURCES)

    def test_telangana_unchanged(self):
        self.assertEqual(states.DEFAULT_STATE, "TG")
        self.assertEqual(data.DEFAULT_ROUTE, "505")
        self.assertEqual(fares.MAHALAKSHMI_FREE,
                         {"city_ordinary", "metro_express", "palle_velugu", "express", "e_express"})


class Eligibility(unittest.TestCase):
    def test_shakti(self):
        for sid in ("bmtc_ordinary", "ksrtc_express"):
            self.assertEqual(fares.eligibility("mahalakshmi", sid), "free", sid)
        for sid in ("bmtc_vajra", "ksrtc_rajahamsa", "ksrtc_airavat"):
            self.assertEqual(fares.eligibility("mahalakshmi", sid), "pays", sid)

    def test_stree_shakti(self):
        for sid in ("ap_palle_velugu", "ap_express"):
            self.assertEqual(fares.eligibility("mahalakshmi", sid), "free", sid)
        for sid in ("ap_ultra_deluxe", "ap_super_luxury"):
            self.assertEqual(fares.eligibility("mahalakshmi", sid), "pays", sid)

    def test_passes_and_half_never_free_in_any_state(self):
        for sid in fares.SERVICES_BY_ID:
            self.assertEqual(fares.eligibility("senior", sid), "unverified")
            self.assertEqual(fares.eligibility("student", sid),
                             "free" if sid in fares.STUDENT_PASS_VALID else "unverified")
            self.assertEqual(fares.eligibility("half", sid), "pays")


class Fares(unittest.TestCase):
    def test_no_telangana_rate_borrowed(self):
        for sid, s in fares.SERVICES_BY_ID.items():
            if s["state"] == "TG":
                continue
            for km in (1, 2, 10, 33, 143):
                self.assertIsNone(fares.fare(sid, km), (sid, km))   # km alone never prices

    def test_reported_pair_both_directions(self):
        o = fares.build_order("MYS-BLR-R", "ksrtc_express", 0, MYS, {"full": 2, "mahalakshmi": 1})
        self.assertTrue(o["printable"], o["warnings"])
        self.assertEqual(o["total"], 2 * 197)
        self.assertEqual(status_of(o, "mahalakshmi"), "free")
        self.assertEqual(o["lines"][0]["label"], "Shakti")
        self.assertEqual((o["state"], o["scheme_label"]), ("KA", "Shakti"))
        self.assertIn("Reported fare", o["fare_basis"])
        back = fares.build_order("MYS-BLR", "ksrtc_express", 0, MYS, {"full": 1})
        self.assertEqual(back["total"], 197)

    def test_unreported_pair_free_ticket_issued_paid_blocked(self):
        o = fares.build_order("MYS-BLR-R", "ksrtc_express", 0, MANDYA, {"mahalakshmi": 1})
        self.assertTrue(o["printable"])                 # ₹0 Shakti: coverage is sourced
        self.assertIn("not verified", o["zero_value_note"])
        o = fares.build_order("MYS-BLR-R", "ksrtc_express", 0, MANDYA, {"full": 1})
        self.assertFalse(o["printable"])
        self.assertFalse(o["can_charge_full"])
        self.assertIn("fare_unverified", [w["code"] for w in o["warnings"]])
        self.assertIn("No reported fare", o["fare_basis"])

    def test_excluded_bus_needs_paid_ticket_but_has_no_fare(self):
        o = fares.build_order("BLR-HBL", "ksrtc_airavat", 0, 5, {"mahalakshmi": 1})
        self.assertFalse(o["printable"])
        self.assertEqual(status_of(o, "mahalakshmi"), "not_valid")
        self.assertFalse(o["can_charge_full"])

    def test_andhra_and_bmtc_blocked(self):
        for route, sid in [("GNT-VJA-R", "ap_express"), ("GNT-VJA-R", "ap_palle_velugu"),
                           ("500D", "bmtc_ordinary")]:
            last = len(data.ROUTES_BY_ID[route]["stops"]) - 1
            o = fares.build_order(route, sid, 0, last, {"mahalakshmi": 1, "full": 1})
            self.assertFalse(o["printable"], sid)
            self.assertEqual(status_of(o, "mahalakshmi"), "free")
            self.assertEqual(status_of(o, "full"), "fare_unverified")
            self.assertEqual(o["total"], 0)

    def test_scheme_label_per_state(self):
        o = fares.build_order("GNT-VJA-R", "ap_express", 0, 4, {"mahalakshmi": 1})
        self.assertEqual(o["lines"][0]["label"], "Stree Shakti")
        o = fares.build_order("R39", "city_ordinary", 0, 5, {"mahalakshmi": 1})
        self.assertEqual(o["lines"][0]["label"], "Mahalakshmi")

    def test_service_from_other_state_rejected(self):
        with self.assertRaises(ValueError):
            fares.build_order("R39", "bmtc_ordinary", 0, 5, {"full": 1})
        with self.assertRaises(ValueError):
            fares.build_order("MYS-BLR-R", "express", 0, MYS, {"full": 1})


class Voice(unittest.TestCase):
    def parse(self, text, route, current=0):
        return nlu.parse_text(text, route_id=route, current_index=current)

    def test_shakti_words(self):
        r = self.parse("two shakti one full Mysuru", "MYS-BLR-R")
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["order"]["to"], "Mysuru")
        self.assertEqual({l["type"]: l["count"] for l in r["order"]["lines"]},
                         {"mahalakshmi": 2, "full": 1})
        self.assertEqual(r["order"]["total"], 197)

    def test_telugu_stree_shakti(self):
        r = self.parse("రెండు స్త్రీ శక్తి గుంటూరు", "GNT-VJA-R")
        self.assertIn(r["status"], ("ok",), r)
        self.assertEqual(r["order"]["to"], "Guntur")
        self.assertEqual(r["order"]["lines"][0]["count"], 2)

    def test_kannada_stop_names(self):
        self.assertEqual(phonetic.transliterate("ಮಂಡ್ಯ"), phonetic.transliterate("మండ్య"))
        r = self.parse("one full ಮೈಸೂರು", "MYS-BLR-R")
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(r["order"]["to"], "Mysuru")

    def test_old_names_and_aliases(self):
        r = self.parse("one full mysore", "MYS-BLR-R")
        self.assertEqual(r["order"]["to"], "Mysuru")

    def test_karnataka_stop_not_on_telangana_route(self):
        r = self.parse("one full Mysuru", "R39")
        self.assertEqual(r["status"], "invalid", r)
        self.assertEqual(r["reason"], "not_on_route")


class Api(unittest.TestCase):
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

    def test_routes_lists_states(self):
        status, body = self.call("GET", "/api/routes")
        self.assertEqual(status, 200)
        self.assertEqual(body["default_state"], "TG")
        self.assertEqual([s["id"] for s in body["states"]], ["TG", "KA", "AP"])
        ka = body["states"][1]
        self.assertEqual(ka["scheme"]["name"], "Shakti")
        self.assertIn("bmtc_ordinary", ka["scheme"]["free"])
        self.assertTrue(all("state" in r for r in body["routes"]))
        self.assertTrue(all("state" in s for s in body["services"]))

    def test_issue_karnataka(self):
        body = {"route_id": "MYS-BLR-R", "service": "ksrtc_express", "from_index": 0,
                "to_index": MYS, "tickets": {"mahalakshmi": 1}, "method": "voice"}
        status, res = self.call("POST", "/api/tickets", body)
        self.assertEqual(status, 201, res)
        body["to_index"] = MANDYA                      # ₹0 Shakti ticket: scheme coverage is sourced
        status, res = self.call("POST", "/api/tickets", body)
        self.assertEqual((status, res["total"]), (201, 0), res)
        body["tickets"] = {"full": 1}                   # a PAID ticket there has no sourced fare
        status, res = self.call("POST", "/api/tickets", body)
        self.assertEqual(status, 400)
        self.assertIn("needs verification", res["error"])


if __name__ == "__main__":
    unittest.main()
