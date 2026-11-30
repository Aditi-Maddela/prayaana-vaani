"""Rural and Airport are their own categories; the screen is told exactly which
tickets and destinations each bus can issue (so it never offers a dead end).
Run:  python -m unittest"""

import unittest

from app import data, fares, nlu


def services():
    return {s["id"]: s for s in fares.public_services()}


class Categories(unittest.TestCase):
    def test_rural_routes_run_palle_velugu(self):
        rural = [r for r in data.ROUTES if r["kind"] == "rural" and not r["id"].endswith("-R")]
        self.assertEqual({r["id"] for r in rural}, {"NLG-MLG", "IBP-HYT"})
        for r in rural:
            self.assertEqual(r["services"], ["palle_velugu"])
            o = fares.build_order(r["id"], "palle_velugu", 0, len(r["stops"]) - 1,
                                  {"full": 1, "mahalakshmi": 2, "student": 1})
            self.assertTrue(o["printable"], r["id"])
            self.assertEqual([l["status"] for l in o["lines"]], ["free", "free", "paid"])

    def test_airport_is_not_intercity(self):
        air = {r["id"] for r in data.ROUTES if r["kind"] == "airport"}
        self.assertEqual(air, {"PUSHPAK", "PUSHPAK-R", "PUSHPAK-MYP", "PUSHPAK-MYP-R"})
        self.assertNotIn("pushpak_ac", data.ROUTES_BY_ID["MGBS-BDC"]["services"])

    def test_every_airport_boarding_point_has_a_fare(self):
        """Forward trips: every listed boarding point can buy a ticket to the airport."""
        for rid in ("PUSHPAK", "PUSHPAK-MYP"):
            stops = data.ROUTES_BY_ID[rid]["stops"]
            for i, (sid, _) in enumerate(stops[:-1]):
                if sid == "shamshabad":
                    continue                       # only the airport -> Shamshabad fare is reported
                o = fares.build_order(rid, "pushpak_ac", i, len(stops) - 1, {"full": 1})
                self.assertTrue(o["printable"], (rid, sid))
        o = fares.build_order("PUSHPAK-MYP", "pushpak_ac", 0, 5, {"full": 1, "half": 1})
        self.assertEqual(o["total"], 250 + 125)

    def test_voice_route_switch_to_rural(self):
        r = nlu.parse_text("route Miryalaguda", route_id="505", current_index=0)
        self.assertEqual(r["route_id"], "NLG-MLG")


class ScreenKnowsWhatIsSellable(unittest.TestCase):
    def test_free_ticket_types_per_bus(self):
        s = services()
        self.assertEqual((s["pushpak_ac"]["mahalakshmi"], s["pushpak_ac"]["student"]), ("pays", "unverified"))
        self.assertEqual((s["palle_velugu"]["mahalakshmi"], s["palle_velugu"]["student"]), ("free", "free"))
        self.assertEqual(s["bmtc_ordinary"]["mahalakshmi"], "free")       # Shakti
        self.assertFalse(s["bmtc_ordinary"]["fare_verified"])             # no published BMTC fare

    def test_pair_fares_listed_with_direction(self):
        pairs = services()["pushpak_ac"]["pairs"]
        self.assertIn(["jbs", "rgia"], pairs)
        self.assertIn(["rgia", "shamshabad"], pairs)
        self.assertNotIn(["jbs", "shamshabad"], pairs)
        lahari = services()["lahari_ac"]["pairs"]
        self.assertIn(["mgbs", "bhadrachalam"], lahari)
        self.assertIn(["bhadrachalam", "mgbs"], lahari)                   # listed both ways
        self.assertIsNone(services()["city_ordinary"]["pairs"])

    def test_metro_deluxe_range_is_published(self):
        """Metro Deluxe fares stop at 20 km, so the screen hides stops beyond that."""
        self.assertEqual(services()["metro_deluxe"]["max_km"], 20)
        self.assertIsNone(services()["city_ordinary"]["max_km"])
        stops = data.ROUTES_BY_ID["505"]["stops"]
        far = next(i for i, (_, km) in enumerate(stops) if km > 20)
        self.assertFalse(fares.build_order("505", "metro_deluxe", 0, far, {"full": 1})["printable"])
        near = max(i for i, (_, km) in enumerate(stops) if km <= 20)
        self.assertTrue(fares.build_order("505", "metro_deluxe", 0, near, {"full": 1})["printable"])


if __name__ == "__main__":
    unittest.main()
