"""Fare and eligibility safety tests.

Rules checked here (see app/fares.py for sources):
  * a fare is calculated only for bus categories with a sourced rule;
  * a passenger rides free only where eligibility is sourced (Mahalakshmi on
    City Ordinary / Metro Express / Palle Velugu / Express);
  * everything else is blocked (not printable) - never guessed, never borrowed;
  * the server re-prices every ticket and never saves a blocked one.
"""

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

# The app has exactly 3 routes per state. Bus categories that run on none of
# them (Rajadhani, Lahari, electric premium, Pushpak, ...) are still in the fare
# engine, so their rules are tested on a TEST-ONLY highway added for this module.
TEST_ROUTE = {"id": "TEST-HWY", "kind": "district", "state": "TG", "name": "Test highway",
              "reverse_id": "TEST-HWY", "services": [
                  "e_deluxe", "rajadhani", "e_super_luxury", "lahari_ac", "lahari_non_ac",
                  "e_metro_ac", "pushpak_ac", "e_garuda", "e_express"],
              "stops": [("mgbs", 0), ("choutuppal", 50), ("nalgonda", 96), ("warangal", 142)]}


def setUpModule():
    data.ROUTES_BY_ID[TEST_ROUTE["id"]] = TEST_ROUTE


def tearDownModule():
    data.ROUTES_BY_ID.pop(TEST_ROUTE["id"], None)


# One route on which each bus category runs (first stop -> last stop).
ROUTE_FOR = {
    "city_ordinary": "R39", "metro_express": "R39", "e_express": "TEST-HWY",
    "metro_deluxe": "R39", "metro_luxury_ac": "R39",
    "palle_velugu": "NLG-MGBS", "express": "NLG-MGBS", "deluxe": "NLG-MGBS",
    "super_luxury": "NLG-MGBS",
    "e_deluxe": "TEST-HWY", "rajadhani": "TEST-HWY", "e_super_luxury": "TEST-HWY",
    "lahari_ac": "MGBS-BDC", "lahari_non_ac": "MGBS-BDC", "e_metro_ac": "TEST-HWY",
    "pushpak_ac": "TEST-HWY", "e_garuda": "TEST-HWY",
    # Karnataka and Andhra Pradesh routes
    "bmtc_ordinary": "500D", "bmtc_vajra": "500D", "ksrtc_express": "MYS-BLR",
    "ksrtc_rajahamsa": "MYS-BLR", "ksrtc_airavat": "BLR-HBL", "ap_palle_velugu": "GNT-VJA",
    "ap_express": "GNT-VJA", "ap_ultra_deluxe": "VJA-VSKP", "ap_super_luxury": "VJA-VSKP",
    "ap_city_ordinary": "VJA-CITY", "ap_metro_express": "VJA-CITY",
}
# Telangana's own categories (the TGSRTC fare circular applies only to these).
TG_SERVICES = {sid for sid, s in fares.SERVICES_BY_ID.items() if s["state"] == "TG"}
SOURCED_FARE = {"city_ordinary", "metro_express", "palle_velugu", "express", "deluxe",
                "super_luxury", "rajadhani"}
NO_FARE = {"e_express", "e_deluxe", "e_super_luxury", "lahari_non_ac", "e_metro_ac",
           "metro_luxury_ac", "e_garuda"}
KM_TABLE_FARE = {"metro_deluxe"}  # reported km bands up to 20 km (see test_conductor_ops.py)
PAIR_FARE = {"pushpak_ac", "lahari_ac"}      # only reported stop pairs are priced (see test_routes_voice.py)
MAHALAKSHMI_FREE = {"city_ordinary", "metro_express", "palle_velugu", "express", "e_express"}


def order(service, tickets):
    route = ROUTE_FOR[service]
    last = len(data.ROUTES_BY_ID[route]["stops"]) - 1
    return fares.build_order(route, service, 0, last, tickets)


def status_of(o, type_id):
    return next(l["status"] for l in o["lines"] if l["type"] == type_id)


class FareSources(unittest.TestCase):
    def test_every_category_is_classified(self):
        self.assertEqual(SOURCED_FARE | NO_FARE | PAIR_FARE | KM_TABLE_FARE, TG_SERVICES)
        self.assertEqual(set(ROUTE_FOR), set(fares.SERVICES_BY_ID))
        for service, route in ROUTE_FOR.items():
            self.assertIn(service, data.ROUTES_BY_ID[route]["services"], service)

    def test_no_fare_without_a_source(self):
        for service in NO_FARE:
            self.assertIsNone(fares.SERVICES_BY_ID[service]["fare_source"], service)
            for km in (1, 10, 100, 300):
                self.assertIsNone(fares.fare(service, km), (service, km))

    def test_no_borrowed_fare(self):
        # E-Express used to copy Metro Express; it must not any more.
        self.assertIsNotNone(fares.fare("metro_express", 10))
        self.assertIsNone(fares.fare("e_express", 10))

    def test_sourced_fares_still_calculated(self):
        for service in SOURCED_FARE:
            self.assertIsInstance(fares.fare(service, 20), int, service)

    def test_city_beyond_20_stages_not_invented(self):
        self.assertEqual(fares.fare("city_ordinary", 40), 45)    # stage 20: last table row
        self.assertIsNone(fares.fare("city_ordinary", 41))       # stage 21: no source
        self.assertIsNone(fares.fare("metro_express", 60))

    def test_fare_basis_discloses_limits(self):
        o = order("express", {"full": 1})
        self.assertIn("Indicative", o["fare_basis"])
        self.assertIn("excludes cess/GST", o["fare_basis"])
        self.assertIn("approximate", o["fare_basis"])
        self.assertIn("2025 city infrastructure fare (news reports)",
                      order("city_ordinary", {"full": 1})["fare_basis"])

    def test_mahalakshmi_source_labelled_secondary(self):
        self.assertIn("news reports", fares.SOURCES["M2023"])
        self.assertIn("not an official circular", fares.SOURCES["M2023"])


class MahalakshmiMatrix(unittest.TestCase):
    def test_free_on_covered_services(self):
        for service in MAHALAKSHMI_FREE:
            o = order(service, {"mahalakshmi": 2})
            self.assertTrue(o["printable"], service)
            self.assertEqual((status_of(o, "mahalakshmi"), o["total"]), ("free", 0), service)

    def test_not_valid_on_uncovered_services_with_known_fare(self):
        for service in ("deluxe", "super_luxury", "rajadhani"):
            o = order(service, {"mahalakshmi": 1})
            self.assertFalse(o["printable"], service)
            self.assertEqual(status_of(o, "mahalakshmi"), "not_valid", service)
            self.assertTrue(o["can_charge_full"], service)
            self.assertEqual(o["total"], 0)

    def test_blocked_without_full_fare_option_on_unsourced_services(self):
        for service in ("e_deluxe", "e_super_luxury", "lahari_non_ac"):
            o = order(service, {"mahalakshmi": 1})
            self.assertFalse(o["printable"], service)
            self.assertFalse(o["can_charge_full"], service)
            self.assertIn("fare_unverified", [w["code"] for w in o["warnings"]], service)

    def test_e_express_mahalakshmi_is_zero_fare(self):
        # Scheme coverage is reported (E2024); the fare is not, so the ₹0 ticket is
        # issued with its reimbursement value marked "not verified" ...
        o = order("e_express", {"mahalakshmi": 1})
        self.assertTrue(o["printable"])
        self.assertEqual((status_of(o, "mahalakshmi"), o["total"]), ("free", 0))
        self.assertIn("not verified", o["zero_value_note"])
        # ... but a PAID ticket on e-Express still needs a sourced fare.
        o = order("e_express", {"mahalakshmi": 1, "full": 1})
        self.assertFalse(o["printable"])
        self.assertEqual(status_of(o, "full"), "fare_unverified")

    def test_eligibility_function_never_guesses_free(self):
        for service in TG_SERVICES:
            expected = "free" if service in MAHALAKSHMI_FREE else "pays"
            self.assertEqual(fares.eligibility("mahalakshmi", service), expected, service)


class PassMatrix(unittest.TestCase):
    """Senior and Student pass rules have no source: never free, never printable."""

    def test_senior_never_free_and_student_only_where_the_pass_is_valid(self):
        for service in fares.SERVICES_BY_ID:
            self.assertEqual(fares.eligibility("senior", service), "unverified")
            o = order(service, {"senior": 1})
            self.assertFalse(o["printable"], service)
            self.assertEqual(status_of(o, "senior"), "eligibility_unverified")
            self.assertIn("needs verification", o["warnings"][0]["message"])
            student = fares.eligibility("student", service)
            self.assertEqual(student, "free" if service in fares.STUDENT_PASS_VALID else "unverified", service)
        o = order("city_ordinary", {"student": 2})
        self.assertEqual((o["printable"], o["total"], status_of(o, "student")), (True, 0, "free"))
        self.assertEqual(o["subsidy"], 2 * fares.fare("city_ordinary", o["km"]))   # govt pays the fare
        o = order("express", {"student": 1})
        self.assertFalse(o["printable"])

    def test_charge_full_fare_when_conductor_chooses(self):
        o = order("city_ordinary", {"senior": 1})
        self.assertTrue(o["can_charge_full"])
        charged = order("city_ordinary", {"full": 1})       # what "Charge full fare" sends
        self.assertTrue(charged["printable"])
        self.assertEqual(charged["total"], fares.fare("city_ordinary", charged["km"]))


class FullTicketMatrix(unittest.TestCase):
    def test_full_ticket_paid_where_fare_sourced(self):
        for service in SOURCED_FARE:
            o = order(service, {"full": 2})
            self.assertTrue(o["printable"], service)
            self.assertEqual(status_of(o, "full"), "paid")
            self.assertEqual(o["total"], 2 * fares.fare(service, o["km"]), service)

    def test_full_ticket_blocked_where_fare_unsourced(self):
        for service in NO_FARE:
            o = order(service, {"full": 1})
            self.assertFalse(o["printable"], service)
            self.assertEqual(status_of(o, "full"), "fare_unverified", service)
            self.assertIsNone(o["lines"][0]["fare_each"])
            self.assertFalse(o["can_charge_full"])

    def test_mixed_order_blocked_if_any_line_unverified(self):
        o = order("city_ordinary", {"mahalakshmi": 2, "senior": 1, "full": 1})
        self.assertFalse(o["printable"])
        self.assertEqual([l["status"] for l in o["lines"]], ["free", "eligibility_unverified", "paid"])


class InvalidCombinations(unittest.TestCase):
    def test_service_not_on_route(self):
        with self.assertRaises(ValueError):
            fares.build_order("R39", "rajadhani", 0, 5, {"full": 1})
        with self.assertRaises(ValueError):
            fares.build_order("NLG-MGBS", "city_ordinary", 0, 5, {"full": 1})

    def test_unknown_or_missing_service(self):
        for service in (None, "", "rocket", 5):
            with self.assertRaises(ValueError, msg=service):
                fares.build_order("R39", service, 0, 5, {"full": 1})

    def test_parse_rejects_service_not_on_route(self):
        from app import nlu
        r = nlu.parse_text("one full CBIT", route_id="R39", service="deluxe")
        self.assertEqual((r["status"], r["reason"]), ("invalid", "bad_order"))
        self.assertIn("does not run on this route", r["detail"])


class ServerSafety(unittest.TestCase):
    """The server re-prices everything and never saves a blocked ticket."""

    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.server = make_server("127.0.0.1", 0, os.path.join(cls.tmp, "fares.db"), 30)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.call("POST", "/api/reset", {})

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def issue(self, service, tickets, **extra):
        route = ROUTE_FOR.get(service, "R39")
        body = {"route_id": route, "from_index": 0,
                "to_index": len(data.ROUTES_BY_ID[route]["stops"]) - 1,
                "tickets": tickets, "method": "voice", "service": service}
        body.update(extra)
        return self.call("POST", "/api/tickets", body)

    def snapshot(self):
        return self.call("GET", "/api/summary")[1], self.call("GET", "/api/tickets")[1]

    def test_server_price_ignores_client_for_every_sourced_service(self):
        for service in SOURCED_FARE:
            status, body = self.issue(service, {"full": 1}, total=1, fare_each=1,
                                      lines=[{"type": "full", "count": 1, "total": 1}])
            self.assertEqual(status, 201, service)
            o = body["order"]
            self.assertEqual(body["total"], fares.fare(service, o["km"]), service)

    def test_missing_service_rejected_and_not_saved(self):
        before = self.snapshot()
        body = {"route_id": "R39", "from_index": 0, "to_index": 5, "tickets": {"full": 1},
                "method": "voice"}
        status, err = self.call("POST", "/api/tickets", body)
        self.assertEqual((status, err["error"]), (400, "service is required"))
        self.assertEqual(self.snapshot(), before)

    def test_blocked_transactions_never_saved(self):
        before = self.snapshot()
        attempts = [("city_ordinary", {"senior": 1}),
                    ("express", {"student": 2}),
                    ("e_express", {"full": 1}),
                    ("deluxe", {"mahalakshmi": 1}),
                    ("lahari_non_ac", {"full": 1}),
                    ("e_super_luxury", {"full": 1}),
                    ("city_ordinary", {"mahalakshmi": 2, "senior": 1}),
                    ("rajadhani", {"full": 1, "student": 1})]
        for service, tickets in attempts:
            status, body = self.issue(service, tickets)
            self.assertEqual(status, 400, (service, tickets))
            self.assertIn("error", body)
        status, _ = self.issue("rajadhani", {"full": 1}, route_id="R39")   # wrong route
        self.assertEqual(status, 400)
        self.assertEqual(self.snapshot(), before)          # dashboard unchanged

    def test_valid_free_and_paid_tickets_saved(self):
        self.assertEqual(self.issue("express", {"mahalakshmi": 2, "full": 1})[0], 201)
        summary = self.call("GET", "/api/summary")[1]
        self.assertEqual(summary["by_type"]["mahalakshmi"], 2)
        self.assertEqual(summary["cash"], fares.fare("express", 96))      # Nalgonda -> MGBS

    def test_routes_api_reports_fare_and_eligibility_status(self):
        services = {s["id"]: s for s in self.call("GET", "/api/routes")[1]["services"]}
        self.assertFalse(services["lahari_non_ac"]["fare_verified"])
        self.assertTrue(services["lahari_ac"]["fare_partial"])            # one listed stop pair
        self.assertTrue(services["express"]["fare_verified"])
        self.assertEqual(services["e_express"]["mahalakshmi"], "free")
        self.assertEqual(services["deluxe"]["mahalakshmi"], "pays")


if __name__ == "__main__":
    unittest.main()
