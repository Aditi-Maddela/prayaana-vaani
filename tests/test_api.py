"""API tests: start the real server on a free port with a temporary database,
then talk to it over HTTP exactly like the browser does."""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app.server import make_server

MEHDIPATNAM, CBIT = 10, 17


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["QUIET"] = "1"
        cls.tmp = tempfile.mkdtemp()
        cls.server = make_server("127.0.0.1", 0, os.path.join(cls.tmp, "test.db"), 30)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.store = self.server.app.store
        self.store.clock = __import__("time").time       # undo any time travel
        self.call("POST", "/api/reset", {})

    # -- helpers -----------------------------------------------------------
    def call(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def issue(self, **overrides):
        body = {"route_id": "R39", "from_index": MEHDIPATNAM, "to_index": CBIT,
                "tickets": {"mahalakshmi": 2}, "method": "voice", "service": "city_ordinary"}
        body.update(overrides)
        return self.call("POST", "/api/tickets", body)

    # -- basic endpoints ---------------------------------------------------
    def test_health(self):
        self.assertEqual(self.call("GET", "/api/health"), (200, {"ok": True}))

    def test_routes(self):
        status, body = self.call("GET", "/api/routes")
        self.assertEqual(status, 200)
        ids = [r["id"] for r in body["routes"] if r["state"] == "TG"]   # Telangana routes
        self.assertEqual(ids[:2], ["505", "505-R"])           # every route has a return trip
        # Telangana: 8 routes; Karnataka and Andhra Pradesh: 3 each (all with return trips).
        self.assertEqual(ids, ["505", "505-R", "113M", "113M-R", "NLG-MLG", "NLG-MLG-R",
                               "IBP-HYT", "IBP-HYT-R", "NLG-MGBS", "NLG-MGBS-R",
                               "PUSHPAK", "PUSHPAK-R", "PUSHPAK-MYP", "PUSHPAK-MYP-R",
                               "MGBS-BDC", "MGBS-BDC-R"])
        self.assertEqual(len(body["routes"]), 28)
        for st, n in (("TG", 8), ("KA", 3), ("AP", 3)):
            forward = [r for r in body["routes"] if r["state"] == st and not r["id"].endswith("-R")]
            self.assertEqual(len(forward), n, st)
        r505 = body["routes"][0]
        self.assertEqual(r505["id"], "505")
        names = [st["name"] for st in r505["stops"]]
        self.assertEqual((names[0], names[-1]), ("Mehdipatnam", "Shankarpally"))
        self.assertIn("CBIT", names)
        self.assertEqual({t["id"] for t in body["ticket_types"]},
                         {"mahalakshmi", "senior", "student", "full", "half",
                          "t24", "t24_ac", "upgrade", "luggage", "excess", "penalty"})
        self.assertTrue(all({"id", "label", "short"} <= set(t) for t in body["ticket_types"]))
        self.assertEqual({s["id"] for s in body["services"]} >= {
            "city_ordinary", "metro_express", "palle_velugu", "express", "deluxe", "e_deluxe",
            "super_luxury", "e_super_luxury", "rajadhani", "lahari_ac", "lahari_non_ac"}, True)
        self.assertIn("INDICATIVE", body["fare_note"])
        self.assertEqual(body["cancel_window_seconds"], 30)

    def test_home_page_is_the_app(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            self.assertIn("text/html", resp.headers["Content-Type"])
        self.assertIn("Prayaana Vaani", html)

    def test_static_path_traversal_blocked(self):
        for path in ["/../server.py", "/%2e%2e/server.py", "/../../etc/passwd"]:
            status, _ = self.call("GET", path)
            self.assertEqual(status, 404, path)

    def test_unknown_api_and_wrong_method(self):
        self.assertEqual(self.call("GET", "/api/nope")[0], 404)
        self.assertEqual(self.call("GET", "/api/parse")[0], 405)

    # -- parse -------------------------------------------------------------
    def test_parse_telugu_utf8(self):
        status, body = self.call("POST", "/api/parse", {
            "text": "రెండు మహాలక్ష్మి ఒక సీనియర్ కోఠి", "route_id": "R39", "current_index": 0})
        self.assertEqual((status, body["status"]), (200, "ok"))
        self.assertEqual(body["order"]["to"], "Koti")

    def test_parse_alternatives_uses_the_one_with_stop(self):
        _, body = self.call("POST", "/api/parse", {
            "route_id": "R39", "current_index": MEHDIPATNAM, "alternatives": [
                {"text": "two mahalakshmi see it", "confidence": 0.91},
                {"text": "two mahalakshmi sea it", "confidence": 0},
                {"text": "two mahalakshmi CBIT", "confidence": 0}]})
        self.assertEqual((body["status"], body["used_alternative"]), ("ok", 2))

    def test_parse_invalid_route_and_follow_up(self):
        _, body = self.call("POST", "/api/parse", {"text": "two ladies CBIT", "route_id": "X1"})
        self.assertEqual((body["status"], body["reason"]), ("invalid", "unknown_route"))
        _, body = self.call("POST", "/api/parse", {"text": "CBIT", "route_id": "R39",
                                                   "current_index": MEHDIPATNAM,
                                                   "pending_tickets": {"senior": 2}})
        self.assertEqual(body["order"]["lines"][0]["count"], 2)

    def test_parse_bad_field_types(self):
        self.assertEqual(self.call("POST", "/api/parse", {"text": 5})[0], 400)
        self.assertEqual(self.call("POST", "/api/parse", {"alternatives": "x"})[0], 400)

    # -- full flow -----------------------------------------------------------
    def test_parse_issue_summary_flow(self):
        _, parsed = self.call("POST", "/api/parse", {
            "text": "Three full ticket Koti to Sun City", "route_id": "R39", "current_index": 0})
        order = parsed["order"]
        status, issued = self.issue(from_index=order["from_index"], to_index=order["to_index"],
                                    tickets={l["type"]: l["count"] for l in order["lines"]},
                                    transcript="Three full ticket Koti to Sun City")
        self.assertEqual(status, 201)
        self.assertRegex(issued["batch_id"], r"^PV-\d{4}-0001$")
        self.assertEqual(issued["total"], 90)        # 12 km = 6 stages: ₹20 + ₹10 infra

        status, _ = self.issue(tickets={"mahalakshmi": 2}, method="card")
        self.assertEqual(status, 201)
        # Senior pass eligibility is unverified: never issued as free, nothing saved.
        status, body = self.issue(tickets={"mahalakshmi": 1, "senior": 1}, method="card")
        self.assertEqual(status, 400)
        self.assertIn("needs verification", body["error"])
        _, summary = self.call("GET", "/api/summary")
        self.assertEqual(summary["by_type"], {"mahalakshmi": 2, "senior": 0, "student": 0,
                                              "full": 3, "half": 0, "t24": 0, "t24_ac": 0,
                                              "upgrade": 0, "luggage": 0, "excess": 0,
                                              "penalty": 0})
        self.assertEqual((summary["total_tickets"], summary["cash"]), (5, 90))
        self.assertEqual(summary["by_method"], {"voice": 3, "manual": 0, "card": 2})
        self.assertEqual(summary["cancelled_batches"], 0)

    def test_server_recomputes_price(self):
        status, body = self.issue(tickets={"full": 1}, total=1, fare_each=0,
                                  lines=[{"type": "full", "count": 1, "total": 1}])
        self.assertEqual(status, 201)
        self.assertEqual(body["total"], 30)          # 15.5 km = 8 stages: ₹20 + ₹10 infra
        _, metro = self.issue(tickets={"full": 1}, service="metro_express")
        self.assertEqual(metro["total"], 35)         # Metro Express 8 stages: ₹25 + ₹10

    def test_free_ticket_on_premium_bus_rejected(self):
        status, body = self.issue(route_id="NLG-MGBS", from_index=0, to_index=8,
                                  service="deluxe", tickets={"mahalakshmi": 1})
        self.assertEqual(status, 400)
        self.assertIn("not valid on Deluxe", body["error"])
        status, body = self.issue(route_id="NLG-MGBS", from_index=0, to_index=8,
                                  service="express", tickets={"mahalakshmi": 1, "full": 1})
        self.assertEqual((status, body["total"]), (201, 105))   # 96 km x ₹1.07 -> ₹105

    def test_service_must_run_on_route(self):
        status, body = self.issue(service="rajadhani")      # no Rajadhani on a city route
        self.assertEqual(status, 400)
        self.assertIn("does not run on this route", body["error"])

    def test_batch_ids_increase_and_recent_list(self):
        ids = [self.issue()[1]["batch_id"] for _ in range(3)]
        self.assertEqual([i[-4:] for i in ids], ["0001", "0002", "0003"])
        _, body = self.call("GET", "/api/tickets")
        recent = body["recent"]
        self.assertEqual([r["batch_id"] for r in recent], ids[::-1])
        first = recent[0]
        self.assertEqual((first["from_stop"], first["to_stop"], first["status"]),
                         ("Mehdipatnam", "CBIT", "issued"))
        self.assertEqual(first["items"][0]["count"], 2)

    # -- rejected orders ------------------------------------------------------
    def test_invalid_orders_rejected(self):
        bad = [dict(to_index=5),                       # destination behind
               dict(to_index=MEHDIPATNAM),             # same stop
               dict(to_index=99),                      # out of range
               dict(tickets={"vip": 1}),               # unknown type
               dict(tickets={"full": -1}),
               dict(tickets={"full": 1000}),
               dict(tickets={}),
               dict(tickets={"full": "2"}),
               dict(from_index="10"),
               dict(route_id="R999"),
               dict(service="rocket"),
               dict(method="telepathy"),
               dict(transcript=123)]
        for overrides in bad:
            status, body = self.issue(**overrides)
            self.assertEqual(status, 400, overrides)
            self.assertIn("error", body)
        _, summary = self.call("GET", "/api/summary")
        self.assertEqual(summary["total_tickets"], 0)

    def test_bad_json(self):
        for raw in [b"{not json", b"[1, 2]", b"\xff\xfe", b'"text"']:
            status, body = self.call("POST", "/api/tickets", raw=raw)
            self.assertEqual(status, 400, raw)
            self.assertIn("error", body)
        self.assertEqual(self.call("POST", "/api/parse", raw=b"{oops")[0], 400)

    def test_body_too_large(self):
        status, _ = self.call("POST", "/api/parse", raw=b'{"text": "' + b"a" * 70000 + b'"}')
        self.assertEqual(status, 413)

    # -- cancel last --------------------------------------------------------
    def test_cancel_last_within_window(self):
        self.issue(tickets={"full": 2})
        _, second = self.issue(tickets={"full": 1})
        status, body = self.call("POST", "/api/tickets/cancel-last", {})
        self.assertEqual((status, body), (200, {"batch_id": second["batch_id"], "cancelled": True}))
        _, summary = self.call("GET", "/api/summary")
        self.assertEqual((summary["total_tickets"], summary["cash"]), (2, 60))
        self.assertEqual(summary["cancelled_batches"], 1)
        _, recent = self.call("GET", "/api/tickets")
        self.assertEqual(recent["recent"][0]["status"], "cancelled")

    def test_cancel_last_after_window(self):
        self.issue()
        real_clock = self.store.clock
        self.store.clock = lambda: real_clock() + 31  # pretend 31 seconds passed
        _, body = self.call("POST", "/api/tickets/cancel-last", {})
        self.assertEqual((body["cancelled"], body["reason"]), (False, "window_expired"))

    def test_cancel_with_nothing_issued(self):
        _, body = self.call("POST", "/api/tickets/cancel-last", {})
        self.assertEqual(body, {"cancelled": False, "reason": "nothing_to_cancel"})

    def test_reset(self):
        self.issue()
        self.assertEqual(self.call("POST", "/api/reset", {}), (200, {"ok": True}))
        _, summary = self.call("GET", "/api/summary")
        self.assertEqual((summary["total_tickets"], summary["cash"]), (0, 0))
        self.assertEqual(self.call("GET", "/api/tickets")[1], {"recent": []})


if __name__ == "__main__":
    unittest.main()
