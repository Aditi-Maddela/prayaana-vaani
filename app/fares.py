"""
fares.py - TGSRTC bus categories and how each one is priced.

SOURCES (also listed in the README):
  [C2019] TSRTC fare-revision circular, effective 03.12.2019 (per-km rates,
          minimum fares, rounding rules, Annexure A = Palle Velugu stage table,
          Annexure B = city stage table). Reproduced at teachersbadi.in.
  [I2025] Hyderabad city "infrastructure fare", effective 06.10.2025:
          City Ordinary / Metro Express / e-Ordinary / e-Express: +₹5 for the
          first 3 stages, +₹10 from the 4th stage (Siasat, NewsMeter, Telangana Today).
  [M2023] Mahalakshmi free travel (from 09.12.2023) for women, girls and
          transgender persons of Telangana in Palle Velugu, Express, City
          Ordinary and Metro Express buses (Hans India, Siasat, Telangana Today).

NOT INCLUDED (no machine-readable source found): toll plaza tariff, passenger
cess, GST on AC services, the 2022 distance-slab diesel cess. Distances between
stops are approximate. So every fare is labelled INDICATIVE - check against the
depot's fare table before using this for real money.
"""

import math

from app import data

# City stage table, Annexure B of [C2019]: fare by number of 2-km stages (1..20).
CITY_TABLE = {
    "city_ordinary": [10, 10, 15, 15, 15, 20, 20, 20, 20, 25,
                      25, 25, 25, 25, 30, 30, 30, 30, 30, 35],
    "metro_express": [10, 15, 15, 20, 20, 20, 20, 25, 25, 25,
                      25, 25, 30, 30, 30, 30, 30, 35, 35, 35],
}

# Every bus category the conductor can choose.
#   scheme      "city" = 2-km stage table, "palle" = 5-km stage table,
#               "km" = paise per km with a minimum and rounding
#   free_ok     Mahalakshmi / free passes accepted on this bus?  [M2023]
#   verified    False = rate or free rule is our best assumption, shown in the UI
SERVICES = [
    {"id": "city_ordinary", "label": "City Ordinary", "kind": "city", "scheme": "city",
     "table": "city_ordinary", "infra": True, "free_ok": True, "verified": True},
    {"id": "metro_express", "label": "Metro Express", "kind": "city", "scheme": "city",
     "table": "metro_express", "infra": True, "free_ok": True, "verified": True},
    {"id": "e_express", "label": "E-Express (electric)", "kind": "city", "scheme": "city",
     "table": "metro_express", "infra": True, "free_ok": True, "verified": False,
     "assumption": "Priced like Metro Express; free travel assumed as on Metro Express."},
    {"id": "palle_velugu", "label": "Palle Velugu", "kind": "district", "scheme": "palle",
     "paise_per_km": 83, "minimum": 10, "free_ok": True, "verified": True},
    {"id": "express", "label": "Express", "kind": "district", "scheme": "km",
     "paise_per_km": 107, "minimum": 15, "round_to": 5, "free_ok": True, "verified": True},
    {"id": "deluxe", "label": "Deluxe", "kind": "district", "scheme": "km",
     "paise_per_km": 118, "minimum": 20, "round_to": 5, "free_ok": False, "verified": True},
    {"id": "e_deluxe", "label": "E-Deluxe (electric)", "kind": "district", "scheme": "km",
     "paise_per_km": 118, "minimum": 20, "round_to": 5, "free_ok": False, "verified": False,
     "assumption": "Priced like Deluxe."},
    {"id": "super_luxury", "label": "Super Luxury", "kind": "district", "scheme": "km",
     "paise_per_km": 136, "minimum": 25, "round_to": 5, "free_ok": False, "verified": True},
    {"id": "e_super_luxury", "label": "E-Super Luxury (electric)", "kind": "district",
     "scheme": "km", "paise_per_km": 136, "minimum": 25, "round_to": 5, "free_ok": False,
     "verified": False, "assumption": "Priced like Super Luxury."},
    {"id": "rajadhani", "label": "Rajadhani (AC)", "kind": "district", "scheme": "km",
     "paise_per_km": 166, "minimum": 35, "round_to": 10, "free_ok": False, "verified": True},
    {"id": "lahari_ac", "label": "Lahari AC Sleeper", "kind": "district", "scheme": "km",
     "paise_per_km": 273, "minimum": 70, "round_to": 10, "free_ok": False, "verified": False,
     "assumption": "No published Lahari rate found; uses the AC-sleeper (Vennela) rate."},
    {"id": "lahari_non_ac", "label": "Lahari Non-AC Sleeper", "kind": "district", "scheme": "km",
     "paise_per_km": 136, "minimum": 25, "round_to": 5, "free_ok": False, "verified": False,
     "assumption": "No published Lahari rate found; uses the Super Luxury rate."},
]
SERVICES_BY_ID = {s["id"]: s for s in SERVICES}

FARE_NOTE = ("INDICATIVE fares built from TSRTC's fare circular (w.e.f. 03.12.2019: per-km "
             "rates, minimum fares, stage tables) plus Hyderabad's city infrastructure fare "
             "(w.e.f. 06.10.2025). Toll, passenger cess, GST and the 2022 diesel-cess slabs "
             "are not included and distances are approximate - check the depot fare table. "
             "Mahalakshmi, Senior and Student passes are ₹0 only on City Ordinary, Metro "
             "Express, Palle Velugu and Express.")


def _round_up(amount, step):
    return int(math.ceil(amount / step - 1e-9) * step)


def city_stages(km):
    """City buses count 2-km stages; any part of a stage counts as a stage."""
    return max(1, math.ceil(km / 2 - 1e-9))


def fare(service_id, km):
    """Full-ticket price in rupees for one passenger travelling `km` km."""
    svc = SERVICES_BY_ID[service_id]
    if svc["scheme"] == "city":
        stages = city_stages(km)
        table = CITY_TABLE[svc["table"]]
        if stages <= 20:
            base = table[stages - 1]
        else:   # [C2019]: beyond 20 stages "fixed by GHZ"; we add ₹5 per 4 stages
            base = table[-1] + 5 * math.ceil((stages - 20) / 4)
        if svc.get("infra"):                                   # [I2025]
            base += 5 if stages <= 3 else 10
        return base
    if svc["scheme"] == "palle":
        # Annexure A: 5-km stages, 83 paise/km rounded UP to the rupee, minimum ₹10.
        stage_km = 5 * max(1, math.ceil(km / 5 - 1e-9))
        return max(svc["minimum"], _round_up(stage_km * svc["paise_per_km"] / 100, 1))
    # Express and above: paise/km, rounded up to the next ₹5 (or ₹10 for AC).
    raw = km * svc["paise_per_km"] / 100
    return max(svc["minimum"], _round_up(raw, svc["round_to"]))


def build_order(route_id, service, from_index, to_index, tickets):
    """Validate a ticket request and price it. Raises ValueError on bad input.
    tickets = {"mahalakshmi": 2, "full": 1}
    Free tickets on a bus that doesn't accept them are NOT silently charged:
    the line gets "eligible": False, the order "printable": False and a warning,
    so the conductor can choose "Charge full fare"."""
    route = data.ROUTES_BY_ID.get(route_id)
    if route is None:
        raise ValueError("unknown route")
    if service not in SERVICES_BY_ID:
        raise ValueError("unknown service")
    if service not in route["services"]:
        raise ValueError("%s does not run on this route" % SERVICES_BY_ID[service]["label"])
    stops = route["stops"]
    if not (isinstance(from_index, int) and isinstance(to_index, int)) \
            or isinstance(from_index, bool) or isinstance(to_index, bool):
        raise ValueError("stop indexes must be integers")
    if not (0 <= from_index < len(stops) and 0 <= to_index < len(stops)):
        raise ValueError("stop index out of range")
    if to_index <= from_index:
        raise ValueError("destination must be ahead of boarding stop")
    if not isinstance(tickets, dict) or not tickets:
        raise ValueError("no tickets")
    if set(tickets) - set(data.TYPE_ORDER):
        raise ValueError("unknown ticket type")

    svc = SERVICES_BY_ID[service]
    km = round(stops[to_index][1] - stops[from_index][1], 1)
    full = fare(service, km)
    lines, total, warnings = [], 0, []
    for type_id in data.TYPE_ORDER:                     # always the same line order
        count = tickets.get(type_id, 0)
        if count == 0:
            continue
        if not isinstance(count, int) or isinstance(count, bool) or not 0 < count <= data.MAX_PER_TYPE:
            raise ValueError("bad count for " + type_id)
        info = data.TYPES_BY_ID[type_id]
        eligible = not info["free"] or svc["free_ok"]
        each = 0 if info["free"] and eligible else full
        line = {"type": type_id, "label": info["label"], "count": count,
                "fare_each": each, "total": each * count if eligible else 0,
                "eligible": eligible}
        if not eligible:
            warnings.append({"type": type_id, "code": "free_not_valid",
                             "message": "%s is not valid on %s" % (info["label"], svc["label"])})
        lines.append(line)
        total += line["total"]
    if not lines:
        raise ValueError("no tickets")

    out = {"route_id": route_id, "service": service, "service_label": svc["label"],
           "from_index": from_index, "to_index": to_index,
           "from": data.stop_name(stops[from_index][0]), "to": data.stop_name(stops[to_index][0]),
           "km": km, "stops_travelled": to_index - from_index,
           "lines": lines, "total": total, "printable": not warnings, "warnings": warnings,
           "verified_fare": svc["verified"]}
    if svc["scheme"] == "city":
        out["stages"] = city_stages(km)
    return out


def public_services():
    """Shape used by GET /api/routes."""
    return [{"id": s["id"], "label": s["label"], "kind": s["kind"], "free_ok": s["free_ok"],
             "verified": s["verified"], "assumption": s.get("assumption", "")}
            for s in SERVICES]
