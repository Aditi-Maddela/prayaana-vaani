"""Tests for app/nlu.py and the fare rules in app/data.py.
Run from the project folder:  python -m unittest discover -s tests -t ."""

import unittest

from app import data, fares, nlu, phonetic
from tests import fixtures


def setUpModule():          # extra corridors for parser tests only (see fixtures.py)
    fixtures.install()


def tearDownModule():
    fixtures.remove()

# Handy stop positions on the default route R39 (0-based).
ASHTALAKSHMI, KOTI, MEHDIPATNAM, LANGAR, SUN_CITY, APPA, NARSINGI, CBIT = 0, 7, 10, 11, 12, 15, 16, 17


def parse(text, current=MEHDIPATNAM, **kw):
    kw.setdefault("route_id", "R39")          # test-only fixture route (tests/fixtures.py)
    return nlu.parse_text(text, current_index=current, **kw)


def tickets_of(result):
    """{'mahalakshmi': 2, ...} from an 'ok' result."""
    return {line["type"]: line["count"] for line in result["order"]["lines"]}


class RequiredSentences(unittest.TestCase):
    """The six sentences from the project brief, on route R39."""

    def assertTicket(self, result, to, tickets, total=0):
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["order"]["to"], to)
        self.assertEqual(tickets_of(result), tickets)
        self.assertEqual(result["order"]["total"], total)

    def test_english(self):
        self.assertTicket(parse("Two Mahalakshmi, one senior, CBIT"),
                          "CBIT", {"mahalakshmi": 2, "senior": 1})

    def test_telugu_script(self):
        self.assertTicket(parse("రెండు మహాలక్ష్మి ఒక సీనియర్ కోఠి", current=ASHTALAKSHMI),
                          "Koti", {"mahalakshmi": 2, "senior": 1})

    def test_telugu_people_count(self):
        self.assertTicket(parse("ఇద్దరు లేడీస్ లంగర్ హౌస్"), "Langar Houz", {"mahalakshmi": 2})

    def test_hindi_devanagari(self):
        self.assertTicket(parse("दो महालक्ष्मी एक सीनियर सीबीआईटी"),
                          "CBIT", {"mahalakshmi": 2, "senior": 1})

    def test_full_fare_from_to(self):
        r = parse("Three full ticket Koti to Sun City", current=ASHTALAKSHMI)
        # 12 km = 6 city stages: ₹20 (2019 table) + ₹10 infra fare (2025) = ₹30 each
        self.assertTicket(r, "Sun City", {"full": 3}, total=90)
        self.assertEqual(r["order"]["from"], "Koti")

    def test_english_numbers_in_devanagari(self):
        self.assertTicket(parse("टू महालक्ष्मी वन सीनियर सीबीआईटी"),
                          "CBIT", {"mahalakshmi": 2, "senior": 1})


class Numbers(unittest.TestCase):
    def count(self, text):
        r = parse(text + " ladies CBIT")
        self.assertEqual(r["status"], "ok", r)
        return r["order"]["lines"][0]["count"]

    def test_english_words_and_digits(self):
        self.assertEqual(self.count("five"), 5)
        self.assertEqual(self.count("3"), 3)

    def test_romanised_telugu(self):
        for word, n in [("oka", 1), ("rendu", 2), ("moodu", 3), ("naalugu", 4), ("aidu", 5)]:
            self.assertEqual(self.count(word), n, word)

    def test_telugu_script(self):
        for word, n in [("ఒక", 1), ("రెండు", 2), ("మూడు", 3), ("నాలుగు", 4), ("ఐదు", 5)]:
            self.assertEqual(self.count(word), n, word)

    def test_telugu_people_counting(self):
        for word, n in [("ఒకరు", 1), ("ఇద్దరు", 2), ("ముగ్గురు", 3), ("నలుగురు", 4),
                        ("ఐదుగురు", 5), ("okaru", 1), ("iddaru", 2), ("mugguru", 3)]:
            self.assertEqual(self.count(word), n, word)

    def test_english_numbers_in_telugu_script(self):
        for word, n in [("వన్", 1), ("టూ", 2), ("త్రీ", 3)]:
            self.assertEqual(self.count(word), n, word)

    def test_hindi(self):
        for word, n in [("ek", 1), ("do", 2), ("teen", 3), ("एक", 1), ("दो", 2),
                        ("तीन", 3), ("वन", 1), ("टू", 2)]:
            self.assertEqual(self.count(word), n, word)

    def test_telugu_and_devanagari_digits(self):
        self.assertEqual(self.count("౩"), 3)
        self.assertEqual(self.count("४"), 4)

    def test_number_after_ticket_word(self):
        r = parse("Mahalakshmi two senior one CBIT")
        self.assertEqual(tickets_of(r), {"mahalakshmi": 2, "senior": 1})

    def test_mixed_order_in_one_sentence(self):
        r = parse("two Mahalakshmi, senior one, CBIT")
        self.assertEqual(tickets_of(r), {"mahalakshmi": 2, "senior": 1})

    def test_no_number_means_one(self):
        self.assertEqual(tickets_of(parse("senior CBIT")), {"senior": 1})

    def test_to_as_two_only_before_ticket_word(self):
        self.assertEqual(tickets_of(parse("to Mahalakshmi CBIT")), {"mahalakshmi": 2})
        r = parse("one full Koti to Sun City", current=ASHTALAKSHMI)
        self.assertEqual(tickets_of(r), {"full": 1})


class TicketWords(unittest.TestCase):
    def assertType(self, text, type_id):
        r = parse("2 " + text + " CBIT")
        self.assertEqual(r["status"], "ok", (text, r))
        self.assertEqual(tickets_of(r), {type_id: 2}, text)

    def test_mahalakshmi_words(self):
        for w in ["Mahalakshmi", "ladies", "free", "లేడీస్", "ఆడవాళ్ళు", "మహిళలు",
                  "महिला", "लेडीज"]:
            self.assertType(w, "mahalakshmi")

    def test_senior_words(self):
        for w in ["senior", "senior citizen", "సీనియర్", "सीनियर", "సీనియర్లు"]:
            self.assertType(w, "senior")

    def test_student_words(self):
        for w in ["student", "స్టూడెంట్", "విద్యార్థి", "स्टूडेंट"]:
            self.assertType(w, "student")

    def test_full_words(self):
        for w in ["full", "general", "ఫుల్", "जनरल"]:
            self.assertType(w, "full")

    def test_hindi_nukta_is_ignored(self):
        self.assertType("लेडीज़", "mahalakshmi")      # with nukta  ़

    def test_mixed_tenglish_hinglish(self):
        self.assertEqual(tickets_of(parse("rendu ladies oka student CBIT ki")),
                         {"mahalakshmi": 2, "student": 1})
        self.assertEqual(tickets_of(parse("do ladies ek senior CBIT tak")),
                         {"mahalakshmi": 2, "senior": 1})


class Stops(unittest.TestCase):
    def dest(self, text, current=MEHDIPATNAM, route="R39"):
        r = nlu.parse_text("one ladies " + text, route_id=route, current_index=current)
        self.assertEqual(r["status"], "ok", (text, r))
        return r["order"]["to"]

    def test_cbit_nicknames(self):
        for name in ["C B I T", "see bit", "C.B.I.T.", "Chaitanya Bharathi", "సీబీఐటీ"]:
            self.assertEqual(self.dest(name), "CBIT", name)

    def test_langar_house_spellings(self):
        self.assertEqual(self.dest("Langar House"), "Langar Houz")
        self.assertEqual(self.dest("langer house"), "Langar Houz")

    def test_secbad_nickname(self):
        self.assertEqual(self.dest("Secbad to Tarnaka", route="SEC-UPL", current=0), "Tarnaka")
        r = nlu.parse_text("one full Secbad to Habsiguda", route_id="SEC-UPL")
        self.assertEqual(r["order"]["from"], "Secunderabad")

    def test_telugu_endings(self):
        self.assertEqual(self.dest("కోఠికి", current=0), "Koti")
        self.assertEqual(self.dest("మెహదీపట్నంకు", current=0), "Mehdipatnam")
        self.assertEqual(self.dest("సన్ సిటీకి"), "Sun City")

    def test_zero_width_joiners_ignored(self):
        self.assertEqual(self.dest("కో‍ఠి", current=0), "Koti")
        self.assertEqual(self.dest("దిల్‌సుఖ్‌నగర్", current=0), "Dilsukhnagar")

    def test_fuzzy_misspelling(self):
        self.assertEqual(self.dest("Mehdipatnum", current=0), "Mehdipatnam")
        self.assertEqual(self.dest("bandla gooda"), "Bandlaguda")

    def test_short_words_need_exact_match(self):
        # "see it" sounds like "see bit" but must NOT become CBIT.
        self.assertEqual(parse("two ladies see it")["status"], "need_stop")

    def test_from_marker_telugu_reverse_order(self):
        r = parse("సన్ సిటీకి కోఠి నుంచి ముగ్గురు ఫుల్", current=ASHTALAKSHMI)
        self.assertEqual((r["order"]["from"], r["order"]["to"]), ("Koti", "Sun City"))

    def test_hindi_lakdi_ka_pul(self):
        self.assertEqual(self.dest("लकड़ी का पुल", current=0), "Lakdikapul")


class RouteChecks(unittest.TestCase):
    def test_not_on_route(self):
        r = parse("two ladies Ameerpet")
        self.assertEqual((r["status"], r["reason"], r["stop"]),
                         ("invalid", "not_on_route", "Ameerpet"))
        self.assertEqual(parse("one senior Charminar")["reason"], "not_on_route")
        self.assertEqual(parse("one senior Secunderabad")["reason"], "not_on_route")

    def test_not_ahead(self):
        r = parse("two ladies Koti")                 # Koti is behind Mehdipatnam
        self.assertEqual((r["status"], r["reason"]), ("invalid", "not_ahead"))
        self.assertEqual(parse("one ladies Mehdipatnam")["reason"], "not_ahead")

    def test_boarding_passed(self):
        r = parse("one full Koti to CBIT")           # bus already left Koti
        self.assertEqual((r["status"], r["reason"]), ("invalid", "boarding_passed"))

    def test_unknown_route(self):
        r = nlu.parse_text("one ladies CBIT", route_id="R999")
        self.assertEqual(r["reason"], "unknown_route")


class Fares(unittest.TestCase):
    """Fares follow TSRTC's fare circular (w.e.f. 03.12.2019) + the 2025 city infra fare."""

    def test_palle_velugu_matches_official_annexure_a(self):
        official = [10, 10, 13, 17, 21, 25, 30, 34, 38, 42, 46, 50, 54, 59, 63, 67, 71,
                    75, 79, 83, 88, 92, 96, 100]          # 5 km ... 120 km
        self.assertEqual([fares.fare("palle_velugu", 5 * i) for i in range(1, 25)], official)
        self.assertEqual(fares.fare("palle_velugu", 12), 13)   # part of a stage = full stage

    def test_city_tables_plus_infra_fare(self):
        # Annexure B revised City Ordinary 10,10,15,15 ... + ₹5 (stages 1-3) / ₹10 (4+)
        self.assertEqual([fares.fare("city_ordinary", 2 * i) for i in (1, 2, 3, 4, 10, 20)],
                         [15, 15, 20, 25, 35, 45])
        self.assertEqual([fares.fare("metro_express", 2 * i) for i in (1, 2, 4, 8)],
                         [15, 20, 30, 35])
        self.assertEqual(fares.city_stages(15.5), 8)

    def test_per_km_services_round_up(self):
        # 100 km: Express 107 -> ₹110, Deluxe 118 -> ₹120, Super Luxury 136 -> ₹140,
        # Rajadhani 166 -> ₹170 (AC rounds up to the next ₹10)
        self.assertEqual([fares.fare(s, 100) for s in
                          ("express", "deluxe", "super_luxury", "rajadhani")], [110, 120, 140, 170])

    def test_minimum_fares(self):
        self.assertEqual([fares.fare(s, 1) for s in ("palle_velugu", "express", "deluxe",
                                                     "super_luxury", "rajadhani")],
                         [10, 15, 20, 25, 35])
        # Lahari has no sourced rate: no fare is invented or borrowed.
        self.assertIsNone(fares.fare("lahari_ac", 1))

    def test_free_passes_cost_nothing_on_metro_express(self):
        r = parse("one ladies one full CBIT", service="metro_express")
        # Mehdipatnam -> CBIT = 15.5 km = 8 stages: Metro Express ₹25 + ₹10 infra
        self.assertEqual([l["fare_each"] for l in r["order"]["lines"]], [0, 35])
        self.assertEqual(r["order"]["total"], 35)

    def test_mahalakshmi_free_on_express_not_on_deluxe(self):
        express = nlu.parse_text("two ladies Warangal", route_id="MGBS-WGL", service="express")
        self.assertEqual((express["order"]["total"], express["order"]["printable"]), (0, True))
        deluxe = nlu.parse_text("two ladies Warangal", route_id="MGBS-WGL", service="deluxe")
        self.assertFalse(deluxe["order"]["printable"])
        self.assertEqual(deluxe["order"]["warnings"][0]["code"], "free_not_valid")
        self.assertEqual(deluxe["order"]["lines"][0]["fare_each"], 170)   # what full fare would be

    def test_build_order_rejects_bad_input(self):
        for args in [("R39", "city_ordinary", 5, 3, {"full": 1}),
                     ("R39", "city_ordinary", 0, 3, {"vip": 1}),
                     ("R39", "city_ordinary", 0, 3, {"full": 0}),
                     ("R39", "city_ordinary", 0, 99, {"full": 1}),
                     ("R39", "deluxe", 0, 3, {"full": 1}),          # not on a city route
                     ("R39", "rocket", 0, 3, {"full": 1})]:
            with self.assertRaises(ValueError, msg=args):
                fares.build_order(*args)


class RoutesAndScripts(unittest.TestCase):
    """New routes, return trips, cross-script sound matching, route preference."""

    def test_every_route_has_a_return_trip(self):
        back = data.ROUTES_BY_ID["MGBS-WGL-R"]
        self.assertEqual(data.stop_ids(back)[0], "warangal")
        self.assertEqual(back["stops"][-1], ("mgbs", 142))
        self.assertEqual(data.ROUTES_BY_ID["R39"]["reverse_id"], "R39-R")

    def test_default_service_is_first_on_route(self):
        r = nlu.parse_text("one full Ghatkesar", route_id="MGBS-WGL")
        self.assertEqual(r["order"]["service"], "palle_velugu")

    def test_spellings_not_in_alias_list(self):
        # None of these exact spellings are in data.py; the sound key matches them.
        for text, route, to in [("కుకట్‌పల్లి", "KOTI-PTC", "Kukatpally"),
                                ("హన్మకొండ", "MGBS-WGL", "Hanamkonda"),
                                ("वारंगल", "MGBS-WGL", "Warangal"),
                                ("మేడ్చెల్", "JBS-NZB", "Medchal"),
                                ("Kamareddy ki", "JBS-NZB", "Kamareddy"),
                                ("కరీంనగర్‌కు", "JBS-KNR", "Karimnagar")]:
            r = nlu.parse_text("one full " + text, route_id=route)
            self.assertEqual(r["status"], "ok", (text, r))
            self.assertEqual(r["order"]["to"], to, text)

    def test_ticket_word_other_spelling(self):
        self.assertEqual(tickets_of(parse("two mahalaxmi CBIT")), {"mahalakshmi": 2})

    def test_route_stop_preferred_without_asking(self):
        # Both Uppal stops exist, but only Uppal X Road is on the Warangal route.
        r = nlu.parse_text("two ladies Uppal", route_id="MGBS-WGL")
        self.assertEqual((r["status"], r["order"]["to"]), ("ok", "Uppal X Road"))

    def test_invalid_stop_keeps_tickets(self):
        r = parse("two ladies one senior Warangal")          # Warangal is not on R39
        self.assertEqual((r["reason"], r["tickets"]), ("not_on_route", {"mahalakshmi": 2, "senior": 1}))
        r2 = parse("CBIT", pending_tickets=r["tickets"])   # conductor repeats ONLY the stop
        self.assertEqual(tickets_of(r2), {"mahalakshmi": 2, "senior": 1})

    def test_a_means_one(self):
        self.assertEqual(tickets_of(parse("a senior CBIT")), {"senior": 1})

    def test_sound_keys(self):
        self.assertEqual(phonetic.key("కోఠి"), phonetic.key("koti"))
        self.assertEqual(phonetic.key("అమీర్‌పేట"), phonetic.key("ameerpet"))
        self.assertEqual(phonetic.key("ఘట్‌కేసర్"), phonetic.key("ghatkesar"))


class FollowUps(unittest.TestCase):
    def test_need_stop_keeps_tickets(self):
        r = parse("two ladies one senior")
        self.assertEqual(r["status"], "need_stop")
        self.assertEqual(r["tickets"], {"mahalakshmi": 2, "senior": 1})
        r2 = parse("CBIT", pending_tickets=r["tickets"])
        self.assertEqual(tickets_of(r2), {"mahalakshmi": 2, "senior": 1})

    def test_need_type_keeps_stop(self):
        r = parse("three CBIT")
        self.assertEqual((r["status"], r["count"], r["stop"]["index"]), ("need_type", 3, CBIT))
        r2 = parse("ladies", pending_stop=r["stop"]["index"], pending_count=r["count"])
        self.assertEqual(tickets_of(r2), {"mahalakshmi": 3})

    def test_default_type_for_card_tap(self):
        r = parse("CBIT", default_type="mahalakshmi")
        self.assertEqual(tickets_of(r), {"mahalakshmi": 1})

    def test_ambiguous_similar_stops(self):
        r = nlu.parse_text("two ladies Uppal", route_id="SEC-UPL", current_index=0)
        self.assertEqual(r["status"], "ambiguous")
        self.assertEqual([o["id"] for o in r["options"]], ["uppal_x_road", "uppal_depot"])
        self.assertEqual(r["tickets"], {"mahalakshmi": 2})
        r2 = nlu.parse_text("Uppal Depot", route_id="SEC-UPL", current_index=0,
                            pending_tickets=r["tickets"])
        self.assertEqual(r2["order"]["to"], "Uppal Depot")

    def test_ambiguity_resolved_by_position(self):
        # The bus is AT Uppal X Road, so only Uppal Depot is still ahead -> no question.
        r = nlu.parse_text("one ladies Uppal", route_id="SEC-UPL", current_index=7)
        self.assertEqual(r["order"]["to"], "Uppal Depot")


class CbitTerminus(unittest.TestCase):
    """R39 must run all the way to CBIT, and CBIT must be reachable by voice."""

    def test_r39_ends_appa_narsingi_cbit(self):
        names = [data.stop_name(s) for s in data.stop_ids(data.ROUTES_BY_ID["R39"])]
        self.assertEqual(names[APPA:], ["Appa Junction", "Narsingi", "CBIT"])
        self.assertEqual(names.index("CBIT"), len(names) - 1)       # CBIT is the final stop

    def test_cbit_reachable_from_appa_junction_and_narsingi(self):
        for current in (APPA, NARSINGI):
            r = parse("two ladies one full CBIT", current=current)
            self.assertEqual((r["status"], r["order"]["to_index"]), ("ok", CBIT), current)
        r = parse("one full CBIT", current=APPA)                      # 4 km = 2 stages
        self.assertEqual(r["order"]["total"], 15)

    def test_cbit_by_voice_in_every_script(self):
        # Gandipet is now its own stop (Gandipet X Road on route 505), not CBIT.
        for text in ["CBIT", "C B I T", "సిబిఐటి", "సీబీఐటీ", "सीबीआईटी", "chaitanya bharathi"]:
            r = parse("two ladies " + text, current=APPA)
            self.assertEqual((r["status"], r["order"]["to"]), ("ok", "CBIT"), text)

    def test_narsingi_is_its_own_stop(self):
        r = parse("one full Narsingi", current=APPA)
        self.assertEqual(r["order"]["to"], "Narsingi")
        self.assertEqual(parse("one full నార్సింగి", current=APPA)["order"]["to"], "Narsingi")

    def test_nothing_ahead_at_the_terminus(self):
        r = parse("one full CBIT", current=CBIT)
        self.assertEqual((r["status"], r["reason"]), ("invalid", "not_ahead"))

    def test_return_trip_starts_at_cbit(self):
        back = data.stop_ids(data.ROUTES_BY_ID["R39-R"])
        self.assertEqual(back[:3], ["cbit", "narsingi", "appa_junction"])


class Commands(unittest.TestCase):
    def cmd(self, text):
        r = parse(text)
        self.assertEqual(r["status"], "command", (text, r))
        return r["command"]

    def test_confirm(self):
        for w in ["ok", "Print", "sare", "సరే", "avunu", "theek hai", "ठीक है", "haan"]:
            self.assertEqual(self.cmd(w), "confirm", w)

    def test_reject(self):
        for w in ["no", "vaddu", "వద్దు", "nahi", "नहीं"]:
            self.assertEqual(self.cmd(w), "reject", w)

    def test_cancel(self):
        for w in ["cancel last", "రద్దు", "रद्द"]:
            self.assertEqual(self.cmd(w), "cancel", w)

    def test_summary(self):
        for w in ["summary", "lekka", "లెక్క", "hisaab", "हिसाब"]:
            self.assertEqual(self.cmd(w), "summary", w)

    def test_command_word_ignored_when_ticket_spoken(self):
        self.assertEqual(parse("ok two ladies CBIT")["status"], "ok")

    def test_gibberish(self):
        self.assertEqual(parse("hello how are you")["status"], "not_understood")


class Alternatives(unittest.TestCase):
    def ask(self, alts, **kw):
        payload = {"route_id": "R39", "current_index": MEHDIPATNAM, "alternatives": alts}
        payload.update(kw)
        return nlu.understand(payload)

    def test_picks_alternative_that_has_the_stop(self):
        r = self.ask([{"text": "two Mahalakshmi see it", "confidence": 0.9},
                      {"text": "two Mahalakshmi sea it", "confidence": 0},
                      {"text": "two Mahalakshmi CBIT", "confidence": 0}])
        self.assertEqual((r["status"], r["used_alternative"]), ("ok", 2))
        self.assertEqual(r["order"]["to"], "CBIT")

    def test_low_confidence_nothing_valid(self):
        r = self.ask([{"text": "tu lady sun", "confidence": 0.4},
                      {"text": "two lady son", "confidence": 0.1}])
        self.assertEqual(r["status"], "low_confidence")
        self.assertEqual(r["options"], ["tu lady sun", "two lady son"])

    def test_low_confidence_two_different_tickets(self):
        r = self.ask([{"text": "two ladies Sun City", "confidence": 0.5},
                      {"text": "two ladies CBIT", "confidence": 0.2}])
        self.assertEqual(r["status"], "low_confidence")
        self.assertEqual(r["options"], ["two ladies Sun City", "two ladies CBIT"])

    def test_low_confidence_but_one_valid_ticket(self):
        r = self.ask([{"text": "two ladies see it", "confidence": 0.5},
                      {"text": "two ladies CBIT", "confidence": 0.2}])
        self.assertEqual((r["status"], r["used_alternative"]), ("ok", 1))

    def test_only_five_alternatives_used(self):
        alts = [{"text": "blah"}] * 5 + [{"text": "two ladies CBIT"}]
        r = self.ask(alts)
        self.assertEqual(r["alternatives_tried"], 5)
        self.assertNotEqual(r["status"], "ok")

    def test_plain_text_payload(self):
        r = nlu.understand({"text": "one senior CBIT", "route_id": "R39", "current_index": MEHDIPATNAM})
        self.assertEqual(r["status"], "ok")

    def test_empty_payload(self):
        self.assertEqual(nlu.understand({})["status"], "not_understood")


class Normalize(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(nlu.normalize("  CBIT-కి!! "), "cbit కి")
        self.assertEqual(nlu.normalize("लेडीज़"), nlu.normalize("लेडीज"))
        self.assertEqual(nlu.normalize("पाँच"), nlu.normalize("पांच"))


if __name__ == "__main__":
    unittest.main()
