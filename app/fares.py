"""
fares.py - TGSRTC bus categories, fare rules and passenger eligibility.

Two separate questions, answered by two separate tables:
  1. FARE         What does a full ticket cost on this bus?      -> SERVICES / fare()
  2. ELIGIBILITY  Does this passenger type ride free on this bus? -> eligibility()

A rule is used ONLY if it has an identifiable source below. If not, the app
does not guess: fare() returns None / eligibility() returns "unverified", and
build_order() marks the order NOT PRINTABLE with a "needs verification" warning.

SOURCES
  C2019  TSRTC fare-revision circular, effective 03.12.2019: per-km rates,
         minimum fares, rounding, Annexure A (Palle Velugu 5-km stage table),
         Annexure B (city 2-km stage table, up to 20 stages). Read as a copy
         reproduced at teachersbadi.in - not on a TGSRTC website.
  I2025  Hyderabad city "infrastructure fare", effective 06.10.2025: +₹5 for
         stages 1-3, +₹10 from stage 4 on City Ordinary / Metro Express.
         Secondary source: news reports (Siasat, NewsMeter, Telangana Today).
  M2023  Mahalakshmi free travel (from 09.12.2023) on Palle Velugu, Express,
         City Ordinary and Metro Express. Secondary source: news reports
         (Hans India, Siasat, Telangana Today) - NOT an official circular.

  S2023  Karnataka "Shakti" free travel (from 11.06.2023): city, ordinary and
         express buses of KSRTC/BMTC/NWKRTC/KKRTC; NOT Vajra, Vayu Vajra,
         Rajahamsa, Airavat, Ambaari, Flybus, sleepers or interstate trips.
         Secondary source: news reports (ThePrint, Deccan Herald, Siasat).
  A2025  Andhra Pradesh "Stree Shakti" free travel (from 15.08.2025): Palle
         Velugu, Ultra Palle Velugu, City Ordinary, Metro Express and Express;
         NOT Ultra Deluxe, Super Luxury, AC or interstate. News reports.
  P2026  Pushpak AC airport fares (day, 6 am - 10 pm) after the 07.10.2026 cut,
         as reported by airportbus.in: JBS -> airport ₹200, airport -> JBS ₹450,
         airport -> Shamshabad ₹200. Night fares are ₹50-100 lower (not modelled).
  K2026  One reported KSRTC fare after the 05.11.2026 revision: Bengaluru ->
         Mysuru express ₹197 (news report). Only that stop pair is priced.

Karnataka and Andhra Pradesh publish no per-km fare table we could find, so
every other fare there is None -> "fare needs verification" (never borrowed
from Telangana's rates).

All fares are INDICATIVE prototype fares, not guaranteed current official
fares: toll, passenger cess, GST on AC buses and the 2022 diesel cess are not
included, and distances between stops are approximate.
"""

import math
import os

from app import data
from app.states import STATES

SOURCES = {
    "C2019": "TSRTC fare circular w.e.f. 03.12.2019 (copy at teachersbadi.in)",
    "I2025": "Hyderabad city infrastructure fare w.e.f. 06.10.2025 (news reports)",
    "M2023": "Mahalakshmi scheme coverage (news reports, not an official circular)",
    "E2024": "Mahalakshmi on non-AC electric (e-Express / Green Metro) buses, per TGSRTC "
             "officials quoted by IndToday - news report, not an official circular",
    "S2023": "Karnataka Shakti scheme coverage (news reports, not an official order)",
    "A2025": "Andhra Pradesh Stree Shakti coverage (news reports, not an official order)",
    "K2026": "KSRTC Bengaluru-Mysuru fare after the 05.11.2026 revision (news report)",
    "P2026": "Pushpak airport day fares after the 07.10.2026 cut (airportbus.in report)",
    "L2026": "Lahari AC Hyderabad-Bhadrachalam listed from-fare Rs 627 (AbhiBus listing)",
    "D2026": "Metro Deluxe km fares after the March 2026 cut (NewsMeter / Hyderabad Mail reports)",
    "T2026": "T-24 adult day ticket Rs 150 on City Ordinary, Metro Express and Metro Deluxe "
             "(Telangana Today / Siasat reports)",
    "TAC": "T-24 for AC city buses Rs 160 (TGSRTC 'Marketing Schemes' web page - may be outdated)",
    "U2026": "Monthly-pass combi ticket: Rs 20 per journey to ride one category higher, "
             "from 14.11.2026 (Telangana Today / Siasat reports)",
}

# City stage table, Annexure B of [C2019]: fare by number of 2-km stages (1..20).
CITY_TABLE = {
    "city_ordinary": [10, 10, 15, 15, 15, 20, 20, 20, 20, 25,
                      25, 25, 25, 25, 30, 30, 30, 30, 30, 35],
    "metro_express": [10, 15, 15, 20, 20, 20, 20, 25, 25, 25,
                      25, 25, 30, 30, 30, 30, 30, 35, 35, 35],
}

# Every bus category the conductor can choose.
#   fare_source  which source the fare rule comes from; None = no source found,
#                so NO fare is calculated (no borrowing another category's rate)
#   scheme       "city" = 2-km stage table, "palle" = 5-km stage table,
#                "km" = paise per km with a minimum and rounding,
#                "pairs" = only the reported stop-to-stop fares listed (any direction)
#   state        which entry of states.STATES the category belongs to
SERVICES = [
    {"id": "city_ordinary", "label": "City Ordinary", "kind": "city",
     "fare_source": "C2019+I2025", "scheme": "city", "table": "city_ordinary", "infra": True},
    {"id": "metro_express", "label": "Metro Express", "kind": "city",
     "fare_source": "C2019+I2025", "scheme": "city", "table": "metro_express", "infra": True},
    {"id": "e_express", "label": "E-Express (electric)", "kind": "city", "fare_source": None},
    {"id": "e_metro_ac", "label": "E-Metro AC (electric)", "kind": "city", "fare_source": None},
    # Metro Deluxe: reported km fares after the March 2026 cut [D2026]. Up to 20 km only.
    {"id": "metro_deluxe", "label": "Metro Deluxe", "kind": "city", "fare_source": "D2026",
     "scheme": "km_table", "km_table": [(2, 15), (4, 25), (6, 30), (14, 40), (20, 45)]},
    {"id": "metro_luxury_ac", "label": "Metro Luxury AC", "kind": "city", "fare_source": None},
    {"id": "e_garuda", "label": "e-Garuda (AC)", "kind": "district", "fare_source": None},
    # Airport: Pushpak AC. Only the reported stop pairs are priced; direction matters.
    {"id": "pushpak_ac", "label": "Pushpak AC (airport)", "kind": "airport",
     "fare_source": "P2026", "scheme": "pairs",
     "basis": "Reported Pushpak day zone fare (6 am-10 pm, airportbus.in, 07.10.2026) for this "
              "boarding point and direction only; night fares are lower - check before charging",
     # Zone fares by boarding point towards the airport, and from the airport.
     "pairs": {("gachibowli", "rgia"): 150, ("kothaguda", "rgia"): 150, ("shilparamam", "rgia"): 150,
               ("jbs", "rgia"): 200, ("jntu", "rgia"): 200, ("lingampally", "rgia"): 200,
               ("allwyn_x_road", "rgia"): 200, ("miyapur", "rgia"): 250,
               ("rgia", "shamshabad"): 200, ("rgia", "jbs"): 450, ("rgia", "jntu"): 450,
               ("rgia", "miyapur"): 450, ("rgia", "lingampally"): 450}},
    {"id": "palle_velugu", "label": "Palle Velugu", "kind": "district",
     "fare_source": "C2019", "scheme": "palle", "paise_per_km": 83, "minimum": 10},
    {"id": "express", "label": "Express", "kind": "district",
     "fare_source": "C2019", "scheme": "km", "paise_per_km": 107, "minimum": 15, "round_to": 5},
    {"id": "deluxe", "label": "Deluxe", "kind": "district",
     "fare_source": "C2019", "scheme": "km", "paise_per_km": 118, "minimum": 20, "round_to": 5},
    {"id": "e_deluxe", "label": "E-Deluxe (electric)", "kind": "district", "fare_source": None},
    {"id": "super_luxury", "label": "Super Luxury", "kind": "district",
     "fare_source": "C2019", "scheme": "km", "paise_per_km": 136, "minimum": 25, "round_to": 5},
    {"id": "e_super_luxury", "label": "E-Super Luxury (electric)", "kind": "district",
     "fare_source": None},
    {"id": "rajadhani", "label": "Rajadhani (AC)", "kind": "district",
     "fare_source": "C2019", "scheme": "km", "paise_per_km": 166, "minimum": 35, "round_to": 10},
    # Lahari AC: only the listed Hyderabad <-> Bhadrachalam from-fare is known [L2026].
    {"id": "lahari_ac", "label": "Lahari AC Sleeper", "kind": "district",
     "fare_source": "L2026", "scheme": "pairs",
     "basis": "Listed Lahari AC fare Hyderabad-Bhadrachalam (AbhiBus, 'from' price - a berth can "
              "cost more) for this stop pair only; not an official fare chart",
     "pairs": {frozenset(("mgbs", "bhadrachalam")): 627}},
    {"id": "lahari_non_ac", "label": "Lahari Non-AC Sleeper", "kind": "district", "fare_source": None},

    # --- Karnataka (BMTC city buses, KSRTC intercity) ---------------------
    {"id": "bmtc_ordinary", "label": "BMTC Ordinary", "kind": "city", "state": "KA",
     "fare_source": None},
    {"id": "bmtc_vajra", "label": "BMTC Vajra (AC)", "kind": "city", "state": "KA",
     "fare_source": None},
    {"id": "ksrtc_express", "label": "KSRTC Express", "kind": "district", "state": "KA",
     "fare_source": "K2026", "scheme": "pairs",
     "basis": "Reported fare (news report on the 05.11.2026 KSRTC revision) for this "
              "stop pair only; not an official fare chart",
     "pairs": {frozenset(("kempegowda_bs", "mysuru")): 197}},
    {"id": "ksrtc_rajahamsa", "label": "KSRTC Rajahamsa", "kind": "district", "state": "KA",
     "fare_source": None},
    {"id": "ksrtc_airavat", "label": "KSRTC Airavat (AC)", "kind": "district", "state": "KA",
     "fare_source": None},

    # --- Andhra Pradesh (APSRTC) ------------------------------------------
    {"id": "ap_city_ordinary", "label": "APSRTC City Ordinary", "kind": "city", "state": "AP",
     "fare_source": None},
    {"id": "ap_metro_express", "label": "APSRTC Metro Express", "kind": "city", "state": "AP",
     "fare_source": None},
    {"id": "ap_palle_velugu", "label": "APSRTC Palle Velugu", "kind": "district", "state": "AP",
     "fare_source": None},
    {"id": "ap_express", "label": "APSRTC Express", "kind": "district", "state": "AP",
     "fare_source": None},
    {"id": "ap_ultra_deluxe", "label": "APSRTC Ultra Deluxe", "kind": "district", "state": "AP",
     "fare_source": None},
    {"id": "ap_super_luxury", "label": "APSRTC Super Luxury", "kind": "district", "state": "AP",
     "fare_source": None},
]
for _s in SERVICES:
    _s.setdefault("state", "TG")

# Duty mode (the 3 segments a conductor picks at the start of a trip).
INTERCITY = {"pushpak_ac", "super_luxury", "e_super_luxury", "e_garuda", "rajadhani",
             "lahari_ac", "lahari_non_ac", "ksrtc_rajahamsa", "ksrtc_airavat",
             "ap_ultra_deluxe", "ap_super_luxury"}


def duty_mode(service_id):
    """city | district | intercity"""
    s = SERVICES_BY_ID[service_id]
    if service_id in INTERCITY or s["kind"] == "airport":
        return "intercity"
    return "city" if s["kind"] == "city" else "district"

# Seat / berth maps for reserved coaches (rows; None = aisle). Layouts are a
# typical arrangement for the demo, not the exact coach of any depot.
def _seater(rows=10):
    return {"type": "seater", "decks": [{"name": "Seats", "rows": [
        [str(4 * r + 1), str(4 * r + 2), None, str(4 * r + 3), str(4 * r + 4)] for r in range(rows)]}]}


def _sleeper(rows=5):
    deck = lambda p: [[p + str(3 * r + 1), None, p + str(3 * r + 2), p + str(3 * r + 3)] for r in range(rows)]
    return {"type": "sleeper", "decks": [{"name": "Lower", "rows": deck("L")},
                                         {"name": "Upper", "rows": deck("U")}]}


SEAT_LAYOUTS = {
    "super_luxury": _seater(), "e_super_luxury": _seater(), "rajadhani": _seater(),
    "ksrtc_airavat": _seater(), "ap_super_luxury": _seater(),
    "lahari_ac": _sleeper(), "lahari_non_ac": _sleeper(),
}


def seat_labels(service_id):
    layout = SEAT_LAYOUTS.get(service_id)
    if not layout:
        return []
    return [x for d in layout["decks"] for row in d["rows"] for x in row if x]


# Bus categories whose seats are booked in advance (reservation services).
# Only these show seat occupancy: on local / ordinary buses people just board,
# so a vacancy count means nothing. Adding a category here is all it takes.
RESERVATION_SERVICES = {   # (every category with a seat map is reserved too)
    "deluxe", "e_deluxe", "super_luxury", "e_super_luxury", "rajadhani",
    "lahari_ac", "lahari_non_ac",                       # Telangana (TGSRTC)
    "ksrtc_rajahamsa", "ksrtc_airavat",                 # Karnataka (KSRTC)
    "ap_ultra_deluxe", "ap_super_luxury",               # Andhra Pradesh (APSRTC)
}
SERVICES_BY_ID = {s["id"]: s for s in SERVICES}

# Free-scheme coverage per state lives in states.STATES. Telangana's
# Mahalakshmi lists [M2023], kept under their old names:
MAHALAKSHMI_FREE = STATES["TG"]["scheme"]["free"]
MAHALAKSHMI_NOT_COVERED = STATES["TG"]["scheme"]["not_covered"]

# Half Ticket (child) fares. [C2019] section V: "half the adult fare duly rounded
# off to the next higher multiple of one rupee for Pallevelugu" (Annexure A child
# column, never below ₹10); "Express, Deluxe & Super Luxury ... rounded to next
# higher multiple of Rs.5"; AC services (Rajadhani): "Child fare is 75% of normal
# fare rounded off to next higher multiple of Rs.10". The adult fare used is the
# already-rounded full fare. No separate child minimum is stated except Palle
# Velugu's ₹10. Age/height eligibility is NOT in our sources - the conductor decides.
CHILD_FARE = {
    "palle_velugu": {"percent": 50, "round_to": 1, "minimum": 10, "source": "C2019"},
    "express": {"percent": 50, "round_to": 5, "source": "C2019"},
    "deluxe": {"percent": 50, "round_to": 5, "source": "C2019"},
    "super_luxury": {"percent": 50, "round_to": 5, "source": "C2019"},
    "rajadhani": {"percent": 75, "round_to": 10, "source": "C2019"},
}
# City buses have NO child-fare rule in our sources. A demo can opt in to a
# clearly labelled PROTOTYPE assumption (50%, rounded up to ₹5) with
# HALF_FARE_CITY_ASSUMPTION=1. Off by default: city Half Tickets are blocked.
# Half Ticket on every bus with a known full fare: where no child-fare rule is
# published, a clearly labelled 50% (rounded up to ₹5) is used. ON by default;
# HALF_FARE_CITY_ASSUMPTION=0 turns it off (those Half Tickets are then blocked).
CITY_HALF_ASSUMPTION = os.environ.get("HALF_FARE_CITY_ASSUMPTION", "1") != "0"
CITY_HALF_RULE = {"percent": 50, "round_to": 5, "source": "PROTOTYPE"}
CITY_HALF_SERVICES = {"city_ordinary", "metro_express"}

FARE_NOTE = ("INDICATIVE prototype fares - not guaranteed current official TGSRTC fares. "
             "Base fares follow TSRTC's fare circular (w.e.f. 03.12.2019) plus Hyderabad's "
             "city infrastructure fare (w.e.f. 06.10.2025, news reports). Toll, passenger "
             "cess, GST and the 2022 diesel cess are NOT included and distances are "
             "approximate. E-Express, E-Deluxe, E-Super Luxury and Lahari have no sourced "
             "fare, so they cannot issue tickets. Mahalakshmi is free on City Ordinary, "
             "Metro Express, Palle Velugu and Express according to news reports (not an "
             "official circular). Senior and Student pass rules are not verified, so those "
             "passengers are never issued free tickets; the conductor may charge full fare. "
             "Karnataka (Shakti) and Andhra Pradesh (Stree Shakti) are SAMPLE corridors: "
             "scheme coverage is from news reports, and no fare chart was found, so only "
             "the reported KSRTC Bengaluru-Mysuru express fare (₹197) is priced; every "
             "other fare there needs verification and cannot be issued - not even a ₹0 "
             "ticket, because a zero ticket records the fare the state reimburses.")


def _round_up(amount, step):
    return int(math.ceil(amount / step - 1e-9) * step)


def city_stages(km):
    """City buses count 2-km stages; any part of a stage counts as a stage."""
    return max(1, math.ceil(km / 2 - 1e-9))


def fare(service_id, km, pair=None):
    """Full-ticket price in rupees for one passenger travelling `km` km,
    or None when no sourced rule covers it (the caller must then block issue).
    pair = (from_stop_id, to_stop_id), needed by "pairs" categories."""
    svc = SERVICES_BY_ID[service_id]
    if svc["fare_source"] is None:
        return None
    if svc["scheme"] == "pairs":        # only the reported stop pairs, nothing else
        if not pair:
            return None
        # (from, to) = one direction only; frozenset = the same fare both ways
        return svc["pairs"].get(tuple(pair), svc["pairs"].get(frozenset(pair)))
    if svc["scheme"] == "city":
        stages = city_stages(km)
        if stages > 20:                 # [C2019] tables stop at 20 stages ("fixed by GHZ")
            return None
        base = CITY_TABLE[svc["table"]][stages - 1]
        if svc.get("infra"):                                   # [I2025]
            base += 5 if stages <= 3 else 10
        return base
    if svc["scheme"] == "km_table":      # reported km bands, nothing beyond the last one
        for upto, price in svc["km_table"]:
            if km <= upto + 1e-9:
                return price
        return None
    if svc["scheme"] == "palle":
        # Annexure A: 5-km stages, 83 paise/km rounded UP to the rupee, minimum ₹10.
        stage_km = 5 * max(1, math.ceil(km / 5 - 1e-9))
        return max(svc["minimum"], _round_up(stage_km * svc["paise_per_km"] / 100, 1))
    # Express and above: paise/km, rounded up to the next ₹5 (or ₹10 for AC).
    raw = km * svc["paise_per_km"] / 100
    return max(svc["minimum"], _round_up(raw, svc["round_to"]))


# ---------------------------------------------------------------------------
# Special tickets (second row on the conductor's screen)
#   flat    one fixed price, valid only on the listed bus categories
#   manual  no published rate found: the CONDUCTOR types the amount from the
#           official chart (luggage) or the penalty notice; the app never guesses
#   excess  over-travel: the normal full fare for the extra stretch
# ---------------------------------------------------------------------------
FLAT_TICKETS = {
    "t24": {"price": 150, "source": "T2026",
            "valid": {"city_ordinary", "metro_express", "metro_deluxe"}},
    "t24_ac": {"price": 160, "source": "TAC",
               "valid": {"city_ordinary", "metro_express", "metro_deluxe", "metro_luxury_ac",
                         "e_metro_ac", "e_express"}},          # all city buses, not Pushpak
    "upgrade": {"price": 20, "source": "U2026",               # Palle Velugu MST -> Express,
                "valid": {"express", "e_express", "deluxe", "e_deluxe"}},   # Express MST -> Deluxe
}
MANUAL_TICKETS = {"luggage", "penalty"}
# Telangana student bus pass: reported valid on City Ordinary, Metro Express (Siasat,
# 2025 fare revision "extends validity to Metro Express") and Palle Velugu (Telangana
# Today / Hans India, 2022). The conductor checks the pass; the ticket is ₹0.
STUDENT_PASS_VALID = {"city_ordinary", "metro_express", "palle_velugu"}
MAX_MANUAL_AMOUNT = 5000
JOURNEY_TYPES = {"full", "half", "mahalakshmi", "senior", "student", "excess"}


def eligibility(type_id, service_id):
    """Does this passenger type travel free on this bus?
    Returns "pays", "free" or "unverified" - never guesses "free"."""
    if type_id in ("full", "half", "excess") or type_id in FLAT_TICKETS or type_id in MANUAL_TICKETS:
        return "pays"                   # a child pays the Half Ticket fare
    if type_id == "mahalakshmi":     # the state's free scheme for women
        scheme = STATES[SERVICES_BY_ID[service_id]["state"]]["scheme"]
        if service_id in scheme["free"]:
            return "free"
        if service_id in scheme["not_covered"]:
            return "pays"          # not covered by the scheme -> needs a full ticket
        return "unverified"
    if type_id == "student" and service_id in STUDENT_PASS_VALID:
        return "free"              # pass holder pays ₹0; the state's subsidy is recorded
    return "unverified"            # Senior pass; Student pass elsewhere: no source found


def child_rule(service_id):
    """Published child-fare rule (TSRTC circular) or, when none is published, the
    labelled 50% prototype rule - for every bus category, every state."""
    rule = CHILD_FARE.get(service_id)
    if rule is None and CITY_HALF_ASSUMPTION:
        rule = CITY_HALF_RULE
    return rule


def half_fare(service_id, full):
    """Half Ticket price for one child, given the rounded full fare, or None when
    there is no rule for this bus category (the order is then blocked)."""
    rule = child_rule(service_id)
    if full is None or rule is None:
        return None
    amount = _round_up(full * rule["percent"] / 100, rule["round_to"])
    return max(rule.get("minimum", 0), amount)


def half_basis(service_id):
    rule = child_rule(service_id)
    if rule is None:
        return None
    rounding = "the rupee" if rule["round_to"] == 1 else "₹%d" % rule["round_to"]
    text = "Half Ticket = %d%% of full fare rounded up to %s" % (rule["percent"], rounding)
    if rule.get("minimum"):
        text += " (min ₹%d)" % rule["minimum"]
    if rule["source"] == "PROTOTYPE":
        return text + " - PROTOTYPE ASSUMPTION (no published child-fare rule for this bus)."
    return text + " per TSRTC circular 03.12.2019."


def special_basis(tickets):
    """Where each special ticket's price comes from (shown on the receipt)."""
    parts = []
    for t in ("t24", "t24_ac", "upgrade"):
        if t in tickets:
            f = FLAT_TICKETS[t]
            parts.append("%s ₹%d: %s." % (data.TYPES_BY_ID[t]["label"], f["price"], SOURCES[f["source"]]))
    if any(t in tickets for t in MANUAL_TICKETS):
        parts.append("Luggage / penalty: no published rate found - amount entered by the conductor.")
    if "excess" in tickets:
        parts.append("Excess fare = full fare for the extra stretch travelled.")
    return " ".join(parts)


def fare_basis(svc, km):
    if svc["fare_source"] is None:
        return "No sourced fare for %s - ticket cannot be issued." % svc["label"]
    if svc["scheme"] == "km_table":
        return ("Reported Metro Deluxe fare after the March 2026 cut (news reports), up to 20 km; "
                "distance %s km is approximate." % km)
    if svc["scheme"] == "pairs":
        return "%s; distance %s km is approximate." % (svc["basis"], km)
    parts = ["Indicative base fare per TSRTC circular 03.12.2019"]
    if "I2025" in svc["fare_source"]:
        parts.append("+ 2025 city infrastructure fare (news reports)")
    return " ".join(parts) + "; excludes cess/GST; distance %s km is approximate." % km


def build_order(route_id, service, from_index, to_index, tickets, amounts=None):
    """Validate a ticket request and price it. Raises ValueError on bad input.
    tickets = {"mahalakshmi": 2, "full": 1}

    Nothing is ever silently assumed. A line that cannot be priced or whose free
    eligibility is not established makes the order NOT PRINTABLE with a warning:
      free_not_valid          Mahalakshmi on a bus the scheme doesn't cover
      eligibility_unverified  Senior / Student pass, or Mahalakshmi on E-Express
      fare_unverified         the bus category (or trip length) has no sourced fare
    The conductor can then "Charge full fare" when the full fare is known
    (order["can_charge_full"]); otherwise the ticket cannot be issued."""
    route = data.ROUTES_BY_ID.get(route_id)
    if route is None:
        raise ValueError("unknown route")
    if not isinstance(service, str) or service not in SERVICES_BY_ID:
        raise ValueError("unknown service")
    if service not in route["services"]:
        raise ValueError("%s does not run on this route" % SERVICES_BY_ID[service]["label"])
    stops = route["stops"]
    if not (isinstance(from_index, int) and isinstance(to_index, int)) \
            or isinstance(from_index, bool) or isinstance(to_index, bool):
        raise ValueError("stop indexes must be integers")
    if not (0 <= from_index < len(stops) and 0 <= to_index < len(stops)):
        raise ValueError("stop index out of range")
    if not isinstance(tickets, dict) or not tickets:
        raise ValueError("no tickets")
    if set(tickets) - set(data.TYPE_ORDER):
        raise ValueError("unknown ticket type")
    journey = any(t in JOURNEY_TYPES for t in tickets)
    # Passes, upgrades, luggage and penalties need no destination (same stop is fine).
    if to_index < from_index or (journey and to_index == from_index):
        raise ValueError("destination must be ahead of boarding stop")
    amounts = amounts if isinstance(amounts, dict) else {}

    svc = SERVICES_BY_ID[service]
    scheme = STATES[svc["state"]]["scheme"]
    km = round(stops[to_index][1] - stops[from_index][1], 1)
    full = fare(service, km, (stops[from_index][0], stops[to_index][0]))
    lines, total, warnings = [], 0, []

    def warn(type_id, code, message):
        warnings.append({"type": type_id, "code": code, "message": message})

    for type_id in data.TYPE_ORDER:                     # always the same line order
        count = tickets.get(type_id, 0)
        if count == 0:
            continue
        if not isinstance(count, int) or isinstance(count, bool) or not 0 < count <= data.MAX_PER_TYPE:
            raise ValueError("bad count for " + type_id)
        label = scheme["name"] if type_id == "mahalakshmi" else data.TYPES_BY_ID[type_id]["label"]
        rule = eligibility(type_id, service)
        each, status = full, None
        if type_id in FLAT_TICKETS:
            flat = FLAT_TICKETS[type_id]
            if service in flat["valid"]:
                each, status = flat["price"], "paid"
            else:
                each, status = None, "not_valid"
                warn(type_id, "ticket_not_valid", "%s is not valid on %s" % (label, svc["label"]))
        elif type_id in MANUAL_TICKETS:
            amount = amounts.get(type_id)
            if isinstance(amount, int) and not isinstance(amount, bool) \
                    and 0 < amount <= MAX_MANUAL_AMOUNT:
                each, status = amount, "paid"
            else:
                each, status = None, "amount_needed"
                warn(type_id, "amount_needed", "%s: enter the amount from the official chart"
                     % label)
        elif type_id == "excess":                       # over-travel: full fare for the stretch
            status = "paid" if full is not None else "fare_unverified"
            if full is None:
                warn(type_id, "fare_unverified", "Fare for %s needs verification - excess fare "
                     "cannot be charged" % svc["label"])
        elif rule == "free":
            each, status = 0, "free"
        elif rule == "unverified":
            status = "eligibility_unverified"
            warn(type_id, status, "%s eligibility on %s needs verification - not issued as free"
                 % (label, svc["label"]))
        elif type_id == "half":
            each = half_fare(service, full)
            if each is None:
                status = "fare_unverified"
                warn(type_id, "half_fare_unverified",
                     "Half Ticket fare on %s needs verification - not issued" % svc["label"])
            else:
                status = "paid"
        elif type_id != "full":                         # free type, bus not covered
            status = "not_valid"
            warn(type_id, "free_not_valid", "%s is not valid on %s" % (label, svc["label"]))
        elif full is None:
            status = "fare_unverified"
            warn(type_id, status, "Fare for %s needs verification - ticket cannot be issued"
                 % svc["label"])
        else:
            status = "paid"
        ok = status in ("free", "paid")
        lines.append({"type": type_id, "label": label, "count": count,
                      "fare_each": each, "total": each * count if ok else 0,
                      "status": status, "eligible": ok})
        total += lines[-1]["total"]
    if not lines:
        raise ValueError("no tickets")
    # A ₹0 scheme ticket is issued when the SCHEME coverage is sourced, even if
    # this bus has no sourced fare; its reimbursement value is then shown as
    # "not verified". Any PAID journey line still needs a sourced fare.
    paid_journey = [l for l in lines if l["type"] in JOURNEY_TYPES and l["status"] != "free"]
    if paid_journey and full is None and not any(w["code"] == "fare_unverified" for w in warnings):
        if any(l["status"] == "free" for l in lines):
            msg = ("Fare for %s on this trip needs verification - even a ₹0 %s ticket "
                   "records that fare, so it cannot be issued" % (svc["label"], scheme["name"]))
        else:
            msg = "Fare for %s needs verification - full fare cannot be charged" % svc["label"]
        warn(None, "fare_unverified", msg)

    out = {"route_id": route_id, "service": service, "service_label": svc["label"],
           "state": svc["state"], "scheme_label": scheme["name"],
           "from_index": from_index, "to_index": to_index,
           "from": data.stop_name(stops[from_index][0]), "to": data.stop_name(stops[to_index][0]),
           "km": km, "stops_travelled": to_index - from_index,
           "lines": lines, "total": total, "printable": not warnings, "warnings": warnings,
           "can_charge_full": bool(warnings) and full is not None and journey
           and not any(w["code"] == "amount_needed" for w in warnings),
           "fare_verified": full is not None, "fare_source": svc["fare_source"],
           "half_basis": half_basis(service) if "half" in tickets else None,
           "special_basis": special_basis(tickets) or None,
           # Govt subsidy: what the state reimburses for the ₹0 scheme tickets
           # (the full fare of each), when that fare is sourced.
           "subsidy": (full or 0) * sum(l["count"] for l in lines if l["status"] == "free"),
           "zero_value_note": ("Reimbursement value of the ₹0 ticket not verified - no "
                               "sourced fare for %s." % svc["label"])
           if full is None and any(l["status"] == "free" for l in lines) else None,
           "fare_basis": "" if not journey else
           fare_basis(svc, km) if full is not None or svc["fare_source"] is None
           else "No reported fare for this stop pair - ticket cannot be issued."
           if svc["scheme"] == "pairs"
           else "No sourced fare beyond the 20-stage city table - ticket cannot be issued."}
    if out["zero_value_note"] and out["printable"]:
        out["fare_basis"] = out["zero_value_note"]     # issued ₹0 ticket: say what is unknown
    if svc.get("scheme") == "city":
        out["stages"] = city_stages(km)
    return out


def service_icon(s):
    """Which of our own category badges the screen shows (data, not branding)."""
    sid = s["id"]
    if s["kind"] == "airport":
        return "airport"
    if sid.startswith("e_"):
        return "electric"
    if "lahari" in sid:
        return "sleeper"
    if any(k in sid for k in ("rajadhani", "airavat", "vajra")):
        return "ac"
    if any(k in sid for k in ("super_luxury", "deluxe", "rajahamsa")):
        return "premium"
    return "city" if s["kind"] == "city" else "intercity"


def _priced_pairs(s):
    if s.get("scheme") != "pairs":
        return None
    out = []
    for key in s["pairs"]:
        a, b = tuple(key) if isinstance(key, frozenset) else key
        out.append([a, b])
        if isinstance(key, frozenset):
            out.append([b, a])
    return out


def public_services():
    """Shape used by GET /api/routes."""
    return [{"id": s["id"], "label": s["label"], "kind": s["kind"], "state": s["state"],
             "fare_verified": s["fare_source"] is not None, "fare_source": s["fare_source"],
             "fare_partial": s.get("scheme") == "pairs", "icon": service_icon(s),
             "reservation": s["id"] in RESERVATION_SERVICES, "duty": duty_mode(s["id"]),
             "seat_layout": SEAT_LAYOUTS.get(s["id"]),
             "mahalakshmi": eligibility("mahalakshmi", s["id"]),
             "student": eligibility("student", s["id"]),
             # Pair-only fares: the (from, to) stop pairs that have a fare, so the
             # screen offers only destinations that can be ticketed.
             "pairs": _priced_pairs(s),
             # Longest trip with a published fare (Metro Deluxe: 20 km); None = no limit.
             "max_km": s["km_table"][-1][0] if s.get("scheme") == "km_table" else None,
             "half": (None if s["fare_source"] is None or child_rule(s["id"]) is None
                      else child_rule(s["id"])["source"])}
            for s in SERVICES]
