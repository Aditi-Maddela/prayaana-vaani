"""Final pass: Half Ticket on every bus, Student pass, routes 505 / 113M both ways,
fuzzy stop matching on the active route, "to" vs "two", common speech-to-text
mishearings and Kannada words. Run:  python -m unittest"""

import unittest

from app import data, fares, nlu


def parse(text, route="505", current=0, **kw):
    return nlu.parse_text(text, route_id=route, current_index=current, **kw)


def lines(r):
    return {l["type"]: l["count"] for l in r["order"]["lines"]}


class HalfTicketEverywhere(unittest.TestCase):
    def test_pushpak_two_full_one_half(self):
        last = len(data.ROUTES_BY_ID["PUSHPAK"]["stops"]) - 1
        o = fares.build_order("PUSHPAK", "pushpak_ac", 0, last, {"full": 2, "half": 1})
        self.assertTrue(o["printable"])
        self.assertEqual(o["total"], 200 * 2 + 100)                 # ₹400 + ₹100 = ₹500
        r = parse("two full one half airport", route="PUSHPAK")
        self.assertEqual(r["order"]["total"], 500)

    def test_half_on_every_bus_with_a_known_full_fare(self):
        for route in data.ROUTES:
            last = len(route["stops"]) - 1
            for sid in route["services"]:
                full = fares.build_order(route["id"], sid, 0, last, {"full": 1})
                if not full["printable"]:
                    continue                                       # no sourced full fare: nothing to halve
                half = fares.build_order(route["id"], sid, 0, last, {"half": 1})
                self.assertTrue(half["printable"], (route["id"], sid))
                rule = fares.child_rule(sid)
                self.assertEqual(rule["percent"], 75 if sid == "rajadhani" else 50, sid)

    def test_half_is_never_free(self):
        for sid in fares.SERVICES_BY_ID:
            self.assertEqual(fares.eligibility("half", sid), "pays")


class StudentPass(unittest.TestCase):
    def test_zero_with_subsidy_where_valid(self):
        o = fares.build_order("505", "city_ordinary", 0, 9, {"student": 2})
        self.assertEqual((o["printable"], o["total"]), (True, 0))
        self.assertEqual(o["subsidy"], 2 * fares.fare("city_ordinary", o["km"]))
        o = fares.build_order("NLG-MGBS", "palle_velugu", 0, 8, {"student": 1})
        self.assertEqual(o["total"], 0)
        o = fares.build_order("NLG-MGBS", "deluxe", 0, 8, {"student": 1})   # pass not valid on Deluxe
        self.assertFalse(o["printable"])
        self.assertTrue(o["can_charge_full"])

    def test_no_senior_on_telangana_screen(self):
        from app import states
        self.assertIn("senior", states.STATES["TG"]["hidden_types"])


class TwoWayCityRoutes(unittest.TestCase):
    def test_505(self):
        names = [data.stop_name(s) for s, _ in data.ROUTES_BY_ID["505"]["stops"]]
        self.assertEqual(names, ["Mehdipatnam", "Nanal Nagar", "Langar Houz", "Bapu Ghat",
                                 "Taramati Baradari", "Narsingi", "Kokapet X Road", "Gandipet X Road",
                                 "Ocean Park", "CBIT", "Khanapur", "Janwada X Road", "Mokila",
                                 "Shankarpally"])
        back = data.ROUTES_BY_ID["505-R"]
        self.assertEqual(back["name"], "505 · Shankarpally → Mehdipatnam")
        self.assertEqual(parse("two full Mehdipatnam", route="505-R", current=4)["order"]["to"], "Mehdipatnam")

    def test_113m(self):
        names = [data.stop_name(s) for s, _ in data.ROUTES_BY_ID["113M"]["stops"]]
        self.assertEqual((names[0], names[-1]), ("Uppal X Road", "Mehdipatnam"))
        for stop in ("Habsiguda", "Tarnaka", "RTC X Roads", "Chikkadpally", "Narayanguda",
                     "Lakdikapul", "Masab Tank"):
            self.assertIn(stop, names)
        self.assertEqual(data.ROUTES_BY_ID["113M-R"]["name"], "113M · Mehdipatnam → Uppal X Road")
        r = parse("one ladies Uppal", route="113M-R", current=0)
        self.assertEqual(r["order"]["to"], "Uppal X Road")


class FuzzyStops(unittest.TestCase):
    CASES = [("505", "see bit", "CBIT"), ("505", "seebit", "CBIT"), ("505", "c b i t", "CBIT"),
             ("505", "narsing", "Narsingi"), ("505", "narsingy", "Narsingi"),
             ("505", "shankarpalli", "Shankarpally"), ("505", "shankerpaly", "Shankarpally"),
             ("113M", "chikadpaly", "Chikkadpally"), ("PUSHPAK", "rgia", "RGIA Airport"),
             ("PUSHPAK", "airport", "RGIA Airport"), ("PUSHPAK", "shamshabad airport", "RGIA Airport"),
             ("MYS-BLR-R", "mysore", "Mysuru")]

    def test_close_spellings(self):
        for route, said, stop in self.CASES:
            r = parse("one full " + said, route=route)
            self.assertEqual((r["status"], r["order"]["to"]), ("ok", stop), said)

    def test_shamshabad_alone_is_the_town_stop(self):
        self.assertEqual(parse("one full shamshabad", route="PUSHPAK")["order"]["to"], "Shamshabad")

    def test_short_noise_never_fuzzy_matches(self):
        for said in ("sea it", "see it", "xyzabad"):
            self.assertEqual(parse("two full " + said)["status"], "need_stop", said)


class ToVersusTwo(unittest.TestCase):
    def test_to_before_a_stop_is_a_preposition(self):
        r = parse("two Mahalakshmi to CBIT")
        self.assertEqual((lines(r), r["order"]["to"]), ({"mahalakshmi": 2}, "CBIT"))

    def test_to_before_a_ticket_word_is_two(self):
        for text in ("to full tickets CBIT", "too full CBIT", "టూ ఫుల్ CBIT"):
            self.assertEqual(lines(parse(text)), {"full": 2}, text)


class Mishearings(unittest.TestCase):
    def test_words(self):
        cases = {"two mahalaksmi CBIT": {"mahalakshmi": 2}, "two mahalaxmi CBIT": {"mahalakshmi": 2},
                 "one off ticket CBIT": {"half": 1}, "one single CBIT": {"full": 1},
                 "two adult CBIT": {"full": 2}, "two pass CBIT": {"student": 2}}
        for text, want in cases.items():
            self.assertEqual(lines(parse(text)), want, text)

    def test_whole_phrase_mishearings(self):
        """Real caption: "one full Narsingi" came out as "wonderful narsingi"."""
        cases = {"wonderful narsingi": {"full": 1}, "one fool narsingi": {"full": 1},
                 "twofull narsingi": {"full": 2}, "tooful narsingi": {"full": 2},
                 "free full narsingi": {"full": 3}, "one hulf narsingi": {"half": 1},
                 "onehalf narsingi": {"half": 1}, "one female narsingi": {"mahalakshmi": 1},
                 "one man narsingi": {"full": 1}}
        for text, want in cases.items():
            r = parse(text)
            self.assertEqual((r["status"], lines(r), r["order"]["to"]), ("ok", want, "Narsingi"), text)
        self.assertEqual(lines(parse("two free narsingi")), {"mahalakshmi": 2})   # "free" alone is still the scheme
        self.assertEqual(parse("one boy narsingi")["status"], "need_type")          # boy: child or adult? ask

    def test_bare_off_still_asks(self):
        self.assertEqual(parse("two off CBIT")["reason"], "half_or_off")


class PayByVoice(unittest.TestCase):
    def test_pay_words(self):
        cases = {"cash": "pay_cash", "OK cash": "pay_cash", "నగదు": "pay_cash", "नकद": "pay_cash",
                 "ಸರಿ ಕ್ಯಾಶ್": "pay_cash", "UPI": "pay_upi", "ok upi": "pay_upi", "సరే యూపీఐ": "pay_upi",
                 "यूपीआई": "pay_upi", "ಯುಪಿಐ": "pay_upi", "phone pe": "pay_upi", "scan": "pay_upi",
                 "card": "pay_card", "కార్డ్": "pay_card", "ok": "confirm"}
        for text, command in cases.items():
            r = parse(text, route="113M")           # 113M starts at Uppal: "UPI" must not be a stop
            self.assertEqual((r["status"], r.get("command")), ("command", command), text)

    def test_ticket_sentences_unchanged(self):
        self.assertEqual(parse("two full CBIT")["status"], "ok")


class Kannada(unittest.TestCase):
    def test_numbers_and_words(self):
        r = parse("ಎರಡು ಫುಲ್ ಹೆಬ್ಬಾಳ", route="500D")
        self.assertEqual((lines(r), r["order"]["to"]), ({"full": 2}, "Hebbal"))
        r = parse("ಒಂದು ಮಹಿಳೆ ಮೆಜೆಸ್ಟಿಕ್", route="MYS-BLR")
        self.assertEqual((lines(r), r["order"]["to"], r["order"]["total"]), ({"mahalakshmi": 1}, "Majestic", 0))

    def test_kannada_suffix(self):
        r = parse("ಎರಡು ಫುಲ್ ಮೈಸೂರಿಗೆ", route="MYS-BLR-R")
        self.assertEqual(r["order"]["to"], "Mysuru")

    def test_kannada_stop_names_published(self):
        stops = {s["id"]: s for r in data.public_routes() for s in r["stops"]}
        self.assertEqual(stops["hebbal"]["kn"], "ಹೆಬ್ಬಾಳ")


if __name__ == "__main__":
    unittest.main()
