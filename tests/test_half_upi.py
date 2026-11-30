"""Half Ticket, UPI QR payments and transaction-safety tests."""

import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import fares, nlu, payments, qr
from app.server import make_server
from app.store import Store

DEMO_VPA, DEMO_NAME = "demo.notreal@example", "Prayaana Vaani Demo"
WGL = "NLG-MGBS-R"          # MGBS(0) ... Chityal(6) Narketpally(7) Nalgonda(8)
HANAMKONDA, KAZIPET, WARANGAL = 7, 6, 8   # names kept: Narketpally, Chityal, Nalgonda


def wgl(text, service="express", current=0, **kw):
    return nlu.parse_text(text, route_id=WGL, current_index=current, service=service, **kw)


def lines_of(result):
    return {l["type"]: (l["count"], l["status"], l["fare_each"]) for l in result["order"]["lines"]}


# ====================================================================== Half Ticket: voice
class HalfTicketWords(unittest.TestCase):
    def assertHalf(self, text, count):
        r = wgl(text + " Narketpally")
        self.assertEqual(r["status"], "ok", (text, r))
        self.assertEqual(lines_of(r)["half"][:2], (count, "paid"), text)

    def test_english(self):
        for text, n in [("one half", 1), ("two half tickets", 2), ("one child", 1),
                        ("two children", 2), ("one half ticket", 1), ("3 kids", 3)]:
            self.assertHalf(text, n)

    def test_telugu_and_tenglish(self):
        for text, n in [("oka half ticket", 1), ("rendu half tickets", 2), ("oka child", 1),
                        ("iddaru pillalu", 2), ("రెండు హాఫ్ టికెట్లు", 2), ("ఒక హాఫ్", 1),
                        ("ముగ్గురు పిల్లలు", 3)]:
            self.assertHalf(text, n)

    def test_hindi(self):
        for text, n in [("ek baccha", 1), ("do bacche", 2), ("ek half ticket", 1),
                        ("do half ticket", 2), ("दो बच्चे", 2), ("एक हाफ टिकट", 1)]:
            self.assertHalf(text, n)

    def test_mixed_command_keeps_each_quantity(self):
        r = wgl("two full, one half, one Mahalakshmi, Narketpally")
        self.assertEqual(lines_of(r), {"mahalakshmi": (1, "free", 0), "full": (2, "paid", 85),
                                       "half": (1, "paid", 45)})
        self.assertEqual(r["order"]["total"], 2 * 85 + 45)

    def test_girl_word_is_not_assumed_half(self):
        # बच्ची (girl) may be a Mahalakshmi passenger: never silently a Half Ticket.
        r = wgl("एक बच्ची Narketpally")
        self.assertNotEqual(r["status"], "ok")


class HalfOrOff(unittest.TestCase):
    def test_off_after_number_asks_instead_of_guessing(self):
        r = wgl("two off Narketpally")
        self.assertEqual((r["status"], r["reason"]), ("low_confidence", "half_or_off"))
        self.assertEqual(r["options"], ["two half narketpally"])
        self.assertNotIn("order", r)

    def test_off_with_other_tickets_offers_both_readings(self):
        r = wgl("one full one of Narketpally")
        self.assertEqual(r["options"], ["one full one half narketpally", "one full narketpally"])

    def test_a_clarified_option_parses(self):
        r = wgl(wgl("two off Narketpally")["options"][0])
        self.assertEqual(lines_of(r)["half"][0], 2)

    def test_lower_speech_guess_cannot_silently_decide(self):
        r = nlu.understand({"route_id": WGL, "current_index": 0, "service": "express",
                            "alternatives": [{"text": "two off Narketpally", "confidence": 0.9},
                                             {"text": "two half Narketpally", "confidence": 0}]})
        self.assertEqual(r["status"], "low_confidence")

    def test_of_inside_a_stop_name_is_untouched(self):
        r = nlu.parse_text("one full Survey of India", route_id="R39")   # "of" stays in the name
        self.assertEqual((r["status"], r["reason"], r["stop"]), ("invalid", "not_on_route", "Survey of India"))

    def test_to_versus_two(self):
        self.assertEqual(lines_of(wgl("to half Narketpally"))["half"][0], 2)
        r = wgl("one half to Narketpally")
        self.assertEqual((lines_of(r)["half"][0], r["order"]["to"]), (1, "Narketpally"))


class Corrections(unittest.TestCase):
    def test_one_half_no_one_full(self):
        r = wgl("one half, no, one full, Narketpally")
        self.assertEqual(lines_of(r), {"full": (1, "paid", 85)})

    def test_correction_does_not_duplicate(self):
        r = wgl("one half no one half Narketpally")
        self.assertEqual(lines_of(r)["half"][0], 1)

    def test_correct_only_the_stop(self):
        r = wgl("one half Narketpally no Chityal")
        self.assertEqual((r["order"]["to"], lines_of(r)["half"][0]), ("Chityal", 1))

    def test_telugu_and_hindi_correction_words(self):
        self.assertEqual(lines_of(wgl("ఒక హాఫ్ వద్దు ఒక ఫుల్ Narketpally")), {"full": (1, "paid", 85)})
        self.assertEqual(lines_of(wgl("ek baccha nahi ek full Narketpally")), {"full": (1, "paid", 85)})

    def test_correction_of_a_draft_keeps_its_stop(self):
        # The browser sends the draft's destination as pending_stop.
        r = wgl("no, one full", pending_stop=HANAMKONDA)
        self.assertEqual((r["order"]["to"], lines_of(r)), ("Narketpally", {"full": (1, "paid", 85)}))

    def test_plain_no_is_still_a_command(self):
        self.assertEqual(wgl("no")["command"], "reject")


# ====================================================================== Half Ticket: fares
class HalfTicketFares(unittest.TestCase):
    def test_palle_velugu_matches_official_child_column(self):
        child = [10, 10, 10, 10, 11, 13, 15, 17, 19, 21, 23, 25, 27, 30, 32, 34, 36, 38, 40,
                 42, 44, 46, 48, 50]                     # Annexure A, 5..120 km
        got = [fares.half_fare("palle_velugu", fares.fare("palle_velugu", 5 * i)) for i in range(1, 25)]
        self.assertEqual(got, child)

    def test_odd_fare_rounding(self):
        self.assertEqual(fares.fare("express", 48), 55)
        self.assertEqual(fares.half_fare("express", 55), 30)          # 27.50 -> next ₹5
        self.assertEqual(fares.half_fare("deluxe", 165), 85)          # 82.50 -> 85
        self.assertEqual(fares.half_fare("palle_velugu", 21), 11)     # 10.50 -> next ₹1

    def test_minimum_fares(self):
        self.assertEqual(fares.half_fare("palle_velugu", 10), 10)     # never below ₹10
        self.assertEqual(fares.half_fare("express", 15), 10)          # 7.50 -> 10
        self.assertEqual(fares.half_fare("rajadhani", 35), 30)        # 75% = 26.25 -> 30

    def test_ac_child_fare_is_75_percent(self):
        # Rajadhani runs on none of the 3 demo routes: check the rule itself.
        full = fares.fare("rajadhani", 142)
        self.assertEqual(fares.half_fare("rajadhani", full), -(-full * 75 // 100 // 10) * 10
                         if (full * 75) % 1000 else full * 75 // 100)
        self.assertIn("75%", fares.half_basis("rajadhani"))

    def test_half_is_never_free(self):
        for service in fares.SERVICES_BY_ID:
            self.assertEqual(fares.eligibility("half", service), "pays")

    def test_blocked_only_where_the_full_fare_is_unknown(self):
        # Half = 50% of the full fare on every bus; without a full fare there is nothing to halve.
        for route, service, to in [("MGBS-BDC", "lahari_non_ac", 8), ("500D", "bmtc_ordinary", 9)]:
            o = fares.build_order(route, service, 0, to, {"half": 1})
            self.assertFalse(o["printable"], service)
            self.assertEqual(o["lines"][0]["status"], "fare_unverified", service)
            self.assertIsNone(o["lines"][0]["fare_each"], service)

    def test_half_on_buses_without_a_published_child_rule(self):
        o = fares.build_order("MGBS-BDC", "lahari_ac", 0, 8, {"half": 1})
        self.assertEqual(o["lines"][0]["fare_each"], 315)            # 50% of ₹627 -> ₹315
        self.assertIn("PROTOTYPE", o["half_basis"])

    def test_city_half_with_full(self):
        o = fares.build_order("R39", "city_ordinary", 10, 17, {"half": 1, "full": 1})
        self.assertTrue(o["printable"])
        self.assertEqual(o["total"], 30 + 15)

    def test_city_half_is_on_by_default_and_labelled(self):
        self.assertTrue(fares.CITY_HALF_ASSUMPTION)                # on unless HALF_FARE_CITY_ASSUMPTION=0
        o = fares.build_order("R39", "city_ordinary", 10, 17, {"half": 1})
        self.assertTrue(o["printable"])
        self.assertEqual(o["lines"][0]["fare_each"], 15)           # ₹30 / 2 -> ₹15
        self.assertIn("PROTOTYPE ASSUMPTION", o["half_basis"])
        fares.CITY_HALF_ASSUMPTION = False                         # the switch still works
        try:
            self.assertFalse(fares.build_order("R39", "city_ordinary", 10, 17, {"half": 1})["printable"])
        finally:
            fares.CITY_HALF_ASSUMPTION = True

class UpiLink(unittest.TestCase):
    cfg = payments.load_config(DEMO_VPA, DEMO_NAME)

    def test_uri_format_and_encoding(self):
        self.assertEqual(payments.upi_uri(self.cfg, 35, "PV-1130-0001"),
                         "upi://pay?pa=demo.notreal@example&pn=Prayaana%20Vaani%20Demo"
                         "&am=35.00&cu=INR&tn=Prayaana%20Vaani%20PV-1130-0001")

    def test_amount_always_two_decimals(self):
        self.assertEqual([payments.amount_text(n) for n in (0, 5, 150)], ["0.00", "5.00", "150.00"])
        for bad in (-1, 1.5, "35", True):
            with self.assertRaises(ValueError):
                payments.amount_text(bad)

    def test_missing_or_invalid_config_disables_upi(self):
        for vpa, name in [(None, DEMO_NAME), ("", DEMO_NAME), ("not-a-vpa", DEMO_NAME),
                          ("a b@okaxis", DEMO_NAME), ("x@1bad", DEMO_NAME),
                          ("pay@ok&am=1", DEMO_NAME), (DEMO_VPA, ""), (DEMO_VPA, "<script>")]:
            self.assertIsNone(payments.load_config(vpa, name), (vpa, name))
            self.assertIsNotNone(payments.config_problem(vpa, name))

    def test_states(self):
        self.assertEqual(payments.initial_state(0, self.cfg), payments.NOT_REQUIRED)
        self.assertEqual(payments.initial_state(35, self.cfg), payments.PENDING)
        self.assertEqual(payments.initial_state(35, None), payments.UPI_UNAVAILABLE)

    def test_zero_fare_never_has_qr(self):
        view = payments.payment_view("PV-1", 0, payments.NOT_REQUIRED, self.cfg)
        self.assertIsNone(view["upi"])

    def test_qr_only_while_pending(self):
        for state in (payments.PAID_CASH, payments.PAID_UPI, payments.UPI_UNAVAILABLE):
            self.assertIsNone(payments.payment_view("PV-1", 35, state, self.cfg)["upi"], state)


class QrEncoder(unittest.TestCase):
    def test_size_grows_with_text(self):
        self.assertEqual(len(qr.encode("HELLO")), 21)                     # version 1
        uri = payments.upi_uri(payments.load_config(DEMO_VPA, DEMO_NAME), 150, "PV-1130-0001")
        rows = qr.encode(uri)
        self.assertEqual((len(rows) - 17) % 4, 0)
        self.assertTrue(all(len(r) == len(rows) for r in rows))
        with self.assertRaises(ValueError):
            qr.encode("x" * 300)

    def test_finder_patterns_in_three_corners(self):
        rows, n = qr.encode("upi://pay?pa=a@b&am=1.00"), None
        n = len(rows)
        for ox, oy in ((0, 0), (n - 7, 0), (0, n - 7)):
            self.assertEqual(rows[oy][ox:ox + 7], "1111111")
            self.assertEqual(rows[oy + 1][ox:ox + 7], "1000001")
            self.assertEqual(rows[oy + 3][ox:ox + 7], "1011101")

    def test_reed_solomon_codewords_are_valid(self):
        # A valid RS codeword polynomial is zero at every root a^0..a^(n-1).
        data = list(b"Prayaana Vaani")
        ecc = qr._rs_remainder(data, qr._rs_divisor(10))
        word = data + ecc
        root = 1
        for _ in range(10):
            acc = 0
            for c in word:
                acc = qr._gf_mul(acc, root) ^ c
            self.assertEqual(acc, 0)
            root = qr._gf_mul(root, 2)

    def test_deterministic(self):
        self.assertEqual(qr.encode("upi://pay?pa=a@b"), qr.encode("upi://pay?pa=a@b"))


# ====================================================================== server
class ServerBase(unittest.TestCase):
    UPI = (DEMO_VPA, DEMO_NAME)

    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.db_path = os.path.join(cls.tmp, "t.db")
        cls.server = make_server("127.0.0.1", 0, cls.db_path, 30, *cls.UPI)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.call("POST", "/api/reset", {})
        self.n = 0

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def issue(self, tickets, to=HANAMKONDA, service="express", txn=None, **extra):
        self.n += 1
        body = {"route_id": WGL, "from_index": 0, "to_index": to, "service": service,
                "tickets": tickets, "method": "voice", "txn_id": txn or "txn-test-%04d" % self.n}
        body.update(extra)
        return self.call("POST", "/api/tickets", body)

    def pay(self, batch_id, action):
        return self.call("POST", "/api/tickets/payment", {"batch_id": batch_id, "action": action})

    def recent(self):
        return self.call("GET", "/api/tickets")[1]["recent"]

    def summary(self):
        return self.call("GET", "/api/summary")[1]


class UpiServer(ServerBase):
    def test_paid_ticket_gets_server_built_qr(self):
        status, body = self.issue({"full": 1, "half": 1})
        self.assertEqual(status, 201)
        self.assertEqual(body["total"], 85 + 45)
        pm = body["payment"]
        self.assertEqual((pm["state"], pm["amount"]), ("PENDING", "130.00"))
        self.assertEqual(pm["upi"]["uri"], payments.upi_uri(payments.load_config(DEMO_VPA, DEMO_NAME),
                                                           130, body["batch_id"]))
        self.assertEqual(pm["upi"]["qr"], qr.encode(pm["upi"]["uri"]))
        self.assertIn("not a TGSRTC merchant account", pm["upi"]["label"])

    def test_free_ticket_has_no_qr(self):
        status, body = self.issue({"mahalakshmi": 3})
        self.assertEqual((status, body["total"], body["payment"]["state"]), (201, 0, "NOT_REQUIRED"))
        self.assertIsNone(body["payment"]["upi"])

    def test_mixed_free_and_paid_qr_for_payable_total_only(self):
        _, body = self.issue({"mahalakshmi": 2, "full": 1}, to=WARANGAL)
        self.assertEqual(body["total"], 105)
        self.assertIn("&am=105.00&", body["payment"]["upi"]["uri"])

    def test_client_cannot_override_merchant_or_amount(self):
        _, body = self.issue({"full": 1}, pa="thief@okaxis", upi_vpa="thief@okaxis",
                             upi_uri="upi://pay?pa=thief@okaxis&am=1.00", total=1, amount="1.00",
                             payee_name="Thief")
        uri = body["payment"]["upi"]["uri"]
        self.assertTrue(uri.startswith("upi://pay?pa=demo.notreal@example&pn=Prayaana%20Vaani%20Demo&am=85.00"))
        self.assertNotIn("thief", json.dumps(body))

    def test_changed_details_give_a_new_qr_and_old_one_is_dead(self):
        _, a = self.issue({"full": 1}, to=HANAMKONDA)
        self.assertEqual(self.call("POST", "/api/tickets/cancel-last", {})[1]["batch_id"], a["batch_id"])
        _, b = self.issue({"full": 1}, to=KAZIPET)                     # new destination
        _, c = self.issue({"full": 2}, to=KAZIPET)                     # new quantity
        uris = {a["payment"]["upi"]["uri"], b["payment"]["upi"]["uri"], c["payment"]["upi"]["uri"]}
        self.assertEqual(len(uris), 3)
        self.assertNotEqual(b["payment"]["amount"], c["payment"]["amount"])
        status, err = self.pay(a["batch_id"], "upi_verified")          # cancelled ticket
        self.assertEqual(status, 409)
        self.assertIn("cancelled", err["error"])

    def test_qr_alone_is_not_payment(self):
        _, body = self.issue({"full": 1})
        self.assertEqual(self.recent()[0]["payment_state"], "PENDING")
        pay = self.summary()["payments"]
        self.assertEqual((pay["cash_received"], pay["upi_verified_manually"], pay["pending_amount"]), (0, 0, 85))

    def test_cash_updates_only_the_named_ticket(self):
        _, a = self.issue({"full": 1})
        _, b = self.issue({"half": 1})
        status, res = self.pay(b["batch_id"], "cash")
        self.assertEqual((status, res["payment_state"], res["payment"]["upi"]), (200, "PAID_CASH", None))
        states = {r["batch_id"]: r["payment_state"] for r in self.recent()}
        self.assertEqual(states, {a["batch_id"]: "PENDING", b["batch_id"]: "PAID_CASH"})
        self.assertEqual(self.summary()["payments"]["cash_received"], 45)

    def test_manual_upi_verification(self):
        _, a = self.issue({"full": 1})
        _, b = self.issue({"full": 2})
        status, res = self.pay(a["batch_id"], "upi_verified")
        self.assertEqual((status, res["payment"]["state"], res["payment"]["verification"]), (200, "PAID_UPI", "manual"))
        states = {r["batch_id"]: r["payment_state"] for r in self.recent()}
        self.assertEqual(states[b["batch_id"]], "PENDING")
        self.assertEqual(self.summary()["payments"]["upi_verified_manually"], 85)
        status, err = self.pay(a["batch_id"], "cash")            # already paid by UPI
        self.assertEqual(status, 409)
        self.assertIn("already marked PAID_UPI", err["error"])

    def test_repeated_and_conflicting_confirmations(self):
        _, a = self.issue({"full": 1})
        self.assertEqual(self.pay(a["batch_id"], "cash")[0], 200)
        status, again = self.pay(a["batch_id"], "cash")
        self.assertEqual((status, again["changed"]), (200, False))     # harmless repeat
        self.assertEqual(self.pay(a["batch_id"], "upi_verified")[0], 409)
        self.assertEqual(self.summary()["payments"]["cash_received"], 85)

    def test_wrong_ids_and_bad_actions(self):
        _, free = self.issue({"mahalakshmi": 1})
        self.assertEqual(self.pay("PV-0000-9999", "cash")[0], 404)
        self.assertEqual(self.pay(free["batch_id"], "cash")[0], 409)          # ₹0 ticket
        self.assertEqual(self.pay(free["batch_id"], "upi_verified")[0], 409)
        _, paid = self.issue({"full": 1})
        self.assertEqual(self.pay(paid["batch_id"], "refund")[0], 400)
        self.assertEqual(self.call("POST", "/api/tickets/payment", {"action": "cash"})[0], 400)

    def test_half_ticket_on_city_is_saved(self):
        body = {"route_id": "R39", "from_index": 10, "to_index": 17, "service": "city_ordinary",
                "tickets": {"half": 1}, "method": "voice", "txn_id": "txn-city-half"}
        status, saved = self.call("POST", "/api/tickets", body)
        self.assertEqual((status, saved["total"]), (201, 15))

class UpiUnavailableServer(ServerBase):
    UPI = (None, None)

    def test_cash_only_when_upi_not_configured(self):
        status, body = self.issue({"full": 1})
        pm = body["payment"]
        self.assertEqual((status, pm["state"], pm["upi"]), (201, "UPI_UNAVAILABLE", None))
        self.assertEqual(pm["unavailable_reason"], "UPI_VPA is not set")
        self.assertEqual(self.pay(body["batch_id"], "upi_verified")[0], 409)   # no QR was shown
        self.assertEqual(self.pay(body["batch_id"], "cash")[1]["payment_state"], "PAID_CASH")
        routes = self.call("GET", "/api/routes")[1]
        self.assertEqual(routes["upi"], {"available": False, "reason": "UPI_VPA is not set", "payee_name": None})

    def test_demo_qr_is_never_a_payment_link(self):
        status, q = self.call("GET", "/api/upi-preview?amount=45&ref=abcdef12-3456")
        self.assertEqual((status, q["available"], q["demo"]), (200, False, True))
        self.assertNotIn("uri", q)                       # no upi:// link, no payee
        self.assertTrue(q["qr"])
        self.assertEqual(self.call("GET", "/api/upi-preview?amount=0&ref=abcdef12-3456")[0], 400)


class TransactionSafety(ServerBase):
    def test_double_click_creates_one_ticket(self):
        s1, a = self.issue({"full": 1}, txn="txn-double-click")
        s2, b = self.issue({"full": 1}, txn="txn-double-click")
        self.assertEqual((s1, s2), (201, 200))
        self.assertEqual((a["batch_id"], b["duplicate"]), (b["batch_id"], True))
        self.assertEqual(len(self.recent()), 1)
        self.assertEqual(self.summary()["total_tickets"], 1)

    def test_simultaneous_duplicate_requests(self):
        results = []
        workers = [threading.Thread(target=lambda: results.append(
            self.issue({"half": 2}, txn="txn-race-0001"))) for _ in range(6)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.assertEqual(sorted(s for s, _ in results), [200] * 5 + [201])
        self.assertEqual(len({b["batch_id"] for _, b in results}), 1)
        self.assertEqual(self.summary()["by_type"]["half"], 2)

    def test_same_txn_id_for_a_different_ticket_is_refused(self):
        self.issue({"full": 1}, txn="txn-reused-01")
        status, err = self.issue({"full": 2}, txn="txn-reused-01")
        self.assertEqual(status, 409)
        self.assertEqual(len(self.recent()), 1)

    def test_bad_txn_id_rejected(self):
        for bad in ("short", "has space in it", "x" * 70, 12345):
            self.assertEqual(self.issue({"full": 1}, txn=bad)[0], 400, bad)

    def test_duplicate_returns_current_payment_state(self):
        _, a = self.issue({"full": 1}, txn="txn-replay-001")
        self.pay(a["batch_id"], "cash")
        _, again = self.issue({"full": 1}, txn="txn-replay-001")
        self.assertEqual(again["payment"]["state"], "PAID_CASH")
        self.assertIsNone(again["payment"]["upi"])               # no QR for a paid ticket

    def test_pending_payment_survives_new_drafts_and_tickets(self):
        _, a = self.issue({"full": 1})
        # Next passenger: a draft (parse only) and a free ticket.
        self.call("POST", "/api/parse", {"text": "two half Chityal", "route_id": WGL,
                                          "current_index": 0, "service": "express"})
        self.issue({"mahalakshmi": 1}, to=KAZIPET)
        states = {r["batch_id"]: r["payment_state"] for r in self.recent()}
        self.assertEqual(states[a["batch_id"]], "PENDING")
        self.assertEqual(self.pay(a["batch_id"], "upi_verified")[1]["payment_state"], "PAID_UPI")

    def test_failed_database_save_leaves_nothing_and_retry_works(self):
        db = sqlite3.connect(self.db_path)
        db.execute("CREATE TRIGGER fail_items BEFORE INSERT ON batch_items "
                   "BEGIN SELECT RAISE(ABORT, 'disk full'); END")
        db.commit()
        try:
            status, err = self.issue({"full": 1, "half": 1}, txn="txn-db-fail-01")
            self.assertEqual(status, 503)
            self.assertIn("NOT saved", err["error"])
            self.assertEqual(self.recent(), [])                 # whole save rolled back
        finally:
            db.execute("DROP TRIGGER fail_items")
            db.commit()
            db.close()
        status, body = self.issue({"full": 1, "half": 1}, txn="txn-db-fail-01")   # same txn retried
        self.assertEqual((status, body["duplicate"]), (201, False))
        self.assertEqual(len(self.recent()), 1)
        self.assertEqual(self.summary()["total_tickets"], 2)


class Migration(unittest.TestCase):
    def test_old_database_is_upgraded_in_place(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "old.db")
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE batches (batch_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                  created_ts REAL NOT NULL, day TEXT NOT NULL, route_id TEXT NOT NULL,
                  service TEXT NOT NULL, from_index INTEGER NOT NULL, to_index INTEGER NOT NULL,
                  from_stop TEXT NOT NULL, to_stop TEXT NOT NULL, method TEXT NOT NULL,
                  status TEXT NOT NULL DEFAULT 'issued', transcript TEXT, total INTEGER NOT NULL);
                CREATE TABLE batch_items (batch_id TEXT NOT NULL, type TEXT NOT NULL,
                  count INTEGER NOT NULL, fare_each INTEGER NOT NULL, total INTEGER NOT NULL);
                INSERT INTO batches VALUES ('PV-OLD-1','x',0,'2026-01-01','R39','city_ordinary',0,5,'A','B','voice','issued',NULL,30);
                INSERT INTO batches VALUES ('PV-OLD-2','x',0,'2026-01-01','R39','city_ordinary',0,5,'A','B','voice','issued',NULL,0);
            """)
            db.commit()
            db.close()
            Store(path)
            db = sqlite3.connect(path)
            rows = dict(db.execute("SELECT batch_id, payment_state FROM batches").fetchall())
            db.close()
            self.assertEqual(rows, {"PV-OLD-1": "LEGACY_UNTRACKED", "PV-OLD-2": "NOT_REQUIRED"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
