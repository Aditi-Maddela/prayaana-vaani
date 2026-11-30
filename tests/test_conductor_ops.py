"""Conductor operations: duty modes (City / District / Intercity & Airport),
service-tier fares, Half tickets, T-24 passes, pass upgrades, luggage /
penalty / excess tickets, Mahalakshmi eligibility per tier, and payment modes
(cash / UPI / card / free) with the shift payment split.
Run from the project folder:  python -m unittest"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import data, fares, nlu, payments
from app.server import make_server
from app.store import Store


def order(route, service, frm, to, tickets, amounts=None):
    return fares.build_order(route, service, frm, to, tickets, amounts)


def line(o, type_id):
    return next(l for l in o["lines"] if l["type"] == type_id)


class Categories(unittest.TestCase):
    def test_each_state_has_its_categories(self):
        kinds = {st: sorted(r["kind"] for r in data.ROUTES if r["state"] == st and not r["id"].endswith("-R"))
                 for st in ("TG", "KA", "AP")}
        self.assertEqual(kinds["TG"], ["airport", "airport", "city", "city", "district", "intercity",
                                       "rural", "rural"])
        self.assertEqual(kinds["KA"], ["city", "district", "intercity"])
        self.assertEqual(kinds["AP"], ["city", "district", "intercity"])

    def test_route_names(self):
        self.assertEqual(data.ROUTES_BY_ID["NLG-MGBS"]["name"], "Nalgonda → MGBS")
        self.assertEqual(data.ROUTES_BY_ID["NLG-MGBS-R"]["name"], "MGBS → Nalgonda")
        self.assertEqual(data.ROUTES_BY_ID["500D"]["name"], "500D · Silk Board → Hebbal")

class TierFares(unittest.TestCase):
    def test_city_tiers(self):
        o = order("R39", "city_ordinary", 0, 8, {"full": 1})
        self.assertTrue(o["printable"])
        o = order("R39", "metro_deluxe", 0, 11, {"full": 2})                # 19 km -> ₹45 band
        self.assertEqual((o["total"], line(o, "full")["fare_each"]), (90, 45))
        self.assertIn("Metro Deluxe", o["fare_basis"])
        self.assertEqual([fares.fare("metro_deluxe", km) for km in (1, 2, 3, 6, 8, 14, 20)],
                         [15, 15, 25, 30, 40, 40, 45])
        self.assertIsNone(fares.fare("metro_deluxe", 21))                   # beyond the reported table
        self.assertFalse(order("R39", "metro_luxury_ac", 0, 11, {"full": 1})["printable"])

    def test_rural_and_district_tiers(self):
        self.assertTrue(order("NLG-MGBS", "palle_velugu", 0, 4, {"full": 1})["printable"])
        for service in ("palle_velugu", "express", "deluxe", "super_luxury"):
            o = order("NLG-MGBS", service, 0, 8, {"full": 1})
            self.assertTrue(o["printable"], service)
            self.assertGreater(o["total"], 0)

    def test_pushpak_zone_fares(self):
        for stop, price in (("miyapur", 250), ("allwyn_x_road", 200), ("kothaguda", 150),
                            ("shilparamam", 150), ("gachibowli", 150), ("jntu", 200)):
            self.assertEqual(fares.fare("pushpak_ac", 30, (stop, "rgia")), price, stop)
        self.assertIsNone(fares.fare("pushpak_ac", 5, ("miyapur", "kothaguda")))

    def test_intercity_unsourced_blocked(self):
        self.assertIsNone(fares.fare("e_garuda", 275))
        self.assertFalse(order("BLR-HBL", "ksrtc_airavat", 0, 5, {"full": 1})["printable"])
        self.assertFalse(order("VJA-VSKP", "ap_super_luxury", 0, 5, {"full": 1})["printable"])

class MahalakshmiPerTier(unittest.TestCase):
    def test_free_only_on_ordinary_express_and_palle(self):
        free = {"city_ordinary", "metro_express", "palle_velugu", "express"}
        paid = {"metro_deluxe", "metro_luxury_ac", "deluxe", "pushpak_ac", "super_luxury",
                "e_garuda"}
        for s in free:
            self.assertEqual(fares.eligibility("mahalakshmi", s), "free", s)
        for s in paid:
            self.assertEqual(fares.eligibility("mahalakshmi", s), "pays", s)

    def test_warns_on_ineligible_tier(self):
        o = order("R39", "metro_deluxe", 0, 11, {"mahalakshmi": 1})
        self.assertEqual(line(o, "mahalakshmi")["status"], "not_valid")
        self.assertIn("Mahalakshmi is not valid on Metro Deluxe",
                      " ".join(w["message"] for w in o["warnings"]))
        self.assertTrue(o["can_charge_full"])


class HalfTickets(unittest.TestCase):
    def test_district_half_is_half(self):
        o = order("NLG-MGBS-R", "express", 0, 8, {"half": 2, "full": 1})
        self.assertEqual(line(o, "half")["fare_each"], fares.half_fare("express", line(o, "full")["fare_each"]))

    def test_voice_words(self):
        for text in ("two half Nalgonda", "two children Nalgonda", "రెండు హాఫ్ నల్గొండ",
                     "రెండు పిల్లలు నల్గొండ", "do baccha Nalgonda"):
            r = nlu.parse_text(text, route_id="NLG-MGBS-R", current_index=0, service="express")
            self.assertEqual(r["status"], "ok", text)
            self.assertEqual(line(r["order"], "half")["count"], 2, text)


class SpecialTickets(unittest.TestCase):
    def test_t24_non_ac(self):
        o = order("R39", "city_ordinary", 3, 3, {"t24": 2})          # no destination needed
        self.assertEqual((o["printable"], o["total"]), (True, 300))
        self.assertIn("T-24", o["special_basis"])
        for bad in ("metro_luxury_ac",):
            o = order("R39", bad, 0, 0, {"t24": 1})
            self.assertEqual(line(o, "t24")["status"], "not_valid")

    def test_t24_ac(self):
        o = order("R39", "metro_luxury_ac", 0, 0, {"t24_ac": 1})
        self.assertEqual((o["printable"], o["total"]), (True, 160))
        self.assertNotIn("pushpak_ac", fares.FLAT_TICKETS["t24_ac"]["valid"])   # not valid on Pushpak
        o = order("NLG-MGBS", "express", 0, 0, {"t24_ac": 1})          # nor on district buses
        self.assertFalse(o["printable"])

    def test_pass_upgrade(self):
        self.assertEqual(order("NLG-MGBS", "express", 0, 5, {"upgrade": 1})["total"], 20)
        self.assertEqual(order("NLG-MGBS", "deluxe", 0, 5, {"upgrade": 1})["total"], 20)
        o = order("NLG-MGBS", "palle_velugu", 0, 5, {"upgrade": 1})     # nothing to upgrade from
        self.assertEqual(line(o, "upgrade")["status"], "not_valid")

    def test_luggage_and_penalty_need_conductor_amount(self):
        o = order("R39", "city_ordinary", 2, 2, {"luggage": 1, "penalty": 1})
        self.assertFalse(o["printable"])
        self.assertEqual({w["code"] for w in o["warnings"]}, {"amount_needed"})
        self.assertFalse(o["can_charge_full"])
        o = order("R39", "city_ordinary", 2, 2, {"luggage": 2, "penalty": 1}, {"luggage": 30, "penalty": 500})
        self.assertEqual((o["printable"], o["total"]), (True, 560))
        for bad in (0, -5, 5001, "40", True):
            o = order("R39", "city_ordinary", 2, 2, {"luggage": 1}, {"luggage": bad})
            self.assertFalse(o["printable"], bad)

    def test_excess_is_full_fare_for_the_stretch(self):
        o = order("R39", "city_ordinary", 10, 17, {"excess": 1})
        self.assertEqual(line(o, "excess")["fare_each"], fares.fare("city_ordinary", o["km"]))
        with self.assertRaises(ValueError):                              # needs a stretch
            order("R39", "city_ordinary", 10, 10, {"excess": 1})

    def test_journey_tickets_still_need_a_destination(self):
        with self.assertRaises(ValueError):
            order("R39", "city_ordinary", 4, 4, {"full": 1, "t24": 1})

    def test_voice(self):
        cases = {"two t24": {"t24": 2}, "one t-24 ac": {"t24_ac": 1}, "రెండు టీ 24": {"t24": 2},
                 "one combi": {"upgrade": 1}, "one luggage": {"luggage": 1},
                 "एक जुर्माना": {"penalty": 1}, "one excess CBIT": {"excess": 1}}
        for text, want in cases.items():
            r = nlu.parse_text(text, route_id="R39", current_index=10, service="city_ordinary")
            self.assertEqual(r["status"], "ok", text)
            self.assertEqual({l["type"]: l["count"] for l in r["order"]["lines"]}, want, text)

    def test_pass_ignores_remembered_destination(self):
        r = nlu.parse_text("two t24", route_id="R39", current_index=5, service="city_ordinary",
                           pending_stop=12)
        self.assertEqual(r["order"]["to_index"], 5)


class PaymentModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.server = make_server("127.0.0.1", 0, os.path.join(cls.tmp, "t.db"), 30,
                                 "demo.conductor@upi", "Prayaana Vaani Demo")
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

    def issue(self, tickets, pay_mode=None, **extra):
        body = {"route_id": "R39", "service": "city_ordinary", "from_index": 10, "to_index": 17,
                "tickets": tickets, "method": "voice"}
        if pay_mode:
            body["pay_mode"] = pay_mode
        body.update(extra)
        return self.call("POST", "/api/tickets", body)

    def test_three_one_tap_modes_and_free(self):
        s, cash = self.issue({"full": 2}, "cash")
        self.assertEqual((s, cash["payment_state"], cash["payment_method"]), (201, "PAID_CASH", "cash"))
        s, card = self.issue({"full": 1}, "card")
        self.assertEqual((card["payment_state"], card["payment_method"]), ("PAID_CARD", "card"))
        s, upi = self.issue({"full": 1}, "upi")
        self.assertEqual(upi["payment_state"], "PENDING")            # QR shown, not yet paid
        self.assertTrue(upi["payment"]["upi"]["uri"].startswith("upi://pay?pa=demo.conductor@upi"))
        self.call("POST", "/api/tickets/payment", {"batch_id": upi["batch_id"], "action": "upi_verified"})
        s, free = self.issue({"mahalakshmi": 2}, "cash")              # ₹0: mode ignored
        self.assertEqual((free["payment_state"], free["payment_method"]), ("NOT_REQUIRED", "free"))
        split = self.call("GET", "/api/summary")[1]["payments"]["split"]
        self.assertEqual(split["cash"], {"amount": cash["total"], "tickets": 2})
        self.assertEqual(split["card"]["amount"], card["total"])
        self.assertEqual(split["upi"]["amount"], upi["total"])
        self.assertEqual(split["free"], {"amount": 0, "tickets": 2})

    def test_bad_mode_and_blocked_orders(self):
        self.assertEqual(self.issue({"full": 1}, "bitcoin")[0], 400)
        s, body = self.issue({"luggage": 1}, "cash", to_index=10)      # amount missing
        self.assertEqual(s, 400)
        s, body = self.issue({"luggage": 1}, "cash", to_index=10, amounts={"luggage": 25})
        self.assertEqual((s, body["total"]), (201, 25))

    def test_preview_qr_and_price(self):
        s, q = self.call("GET", "/api/upi-preview?amount=500&ref=abcdef12-3456")
        self.assertTrue(q["available"])
        self.assertIn("am=500.00", q["uri"])
        self.assertIn("pa=demo.conductor@upi", q["uri"])
        self.assertEqual(self.call("GET", "/api/upi-preview?amount=0&ref=abcdef12-3456")[0], 400)
        # Without a UPI ID: a demo QR that is not a payment link
        from app import payments
        d = payments.demo_qr(500, "abcdef12-3456")
        self.assertTrue(d["demo"])
        self.assertNotIn("upi://", d["text"])
        self.assertNotIn("@", d["text"])
        s, p = self.call("POST", "/api/price", {"route_id": "R39", "service": "city_ordinary",
                                                "from_index": 3, "to_index": 3, "tickets": {"t24": 1}})
        self.assertEqual((s, p["order"]["total"]), (200, 150))

    def test_card_confirmation_on_pending_ticket(self):
        s, t = self.issue({"full": 1})                                 # old flow: pending
        s, r = self.call("POST", "/api/tickets/payment", {"batch_id": t["batch_id"], "action": "card"})
        self.assertEqual(r["payment_state"], "PAID_CARD")


class NoHardcodedMerchant(unittest.TestCase):
    def test_no_default_vpa(self):
        self.assertIsNone(payments.load_config("", ""))
        self.assertIsNone(payments.load_config(None, None))

    def test_upi_mode_without_settings_is_demo_only(self):
        """No UPI ID: choosing UPI shows a DEMO QR (no payee, no upi:// link). It can only be
        settled by the labelled simulation - never recorded as a real verified UPI payment."""
        tmp = tempfile.mkdtemp()
        try:
            server = make_server("127.0.0.1", 0, os.path.join(tmp, "t.db"), 30)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = "http://127.0.0.1:%d" % server.server_address[1]

            def post(path, body):
                req = urllib.request.Request(base + path, method="POST", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, json.loads(resp.read())
                except urllib.error.HTTPError as err:
                    return err.code, json.loads(err.read())

            status, t = post("/api/tickets", {
                "route_id": "R39", "service": "city_ordinary", "from_index": 10, "to_index": 17,
                "tickets": {"full": 1}, "method": "voice", "pay_mode": "upi"})
            pm = t["payment"]
            self.assertEqual((status, pm["state"], pm["upi"]["demo"], pm["upi"]["vpa"]),
                             (201, "PENDING", True, None))
            self.assertNotIn("uri", pm["upi"])
            self.assertEqual(post("/api/tickets/payment", {"batch_id": t["batch_id"],
                                                           "action": "upi_verified"})[0], 409)
            status, r = post("/api/tickets/payment", {"batch_id": t["batch_id"], "action": "upi_simulated"})
            self.assertEqual((status, r["payment_state"], r["payment"]["verification"]),
                             (200, "PAID_UPI_SIMULATED", "simulated"))
            server.shutdown()
            server.server_close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_simulated_upi_is_kept_apart_in_the_summary(self):
        tmp = tempfile.mkdtemp()
        try:
            store = Store(os.path.join(tmp, "t.db"))
            o = fares.build_order("505", "city_ordinary", 0, 5, {"full": 2})
            saved = store.issue(o, "voice", None, None, payments.PENDING)
            store.set_payment(saved["batch_id"], "upi_simulated")
            pay = store.summary()["payments"]
            self.assertEqual((pay["upi_simulated"], pay["upi_verified_manually"]), (o["total"], 0))
            with self.assertRaises(Exception):                   # already settled
                store.set_payment(saved["batch_id"], "upi_verified")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
