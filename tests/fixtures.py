"""TEST-ONLY corridors.

The app ships exactly 3 routes per state. The parser and fare rules are more
general than that, so some tests still exercise them on extra corridors (two
similar "Uppal" stops on one route, Warangal spellings, Rajadhani on a highway,
...). These routes are added to data.ROUTES_BY_ID only while a test module
runs (install / remove) and are never served by the app.
"""

from app import data

CITY = ["city_ordinary", "metro_express", "metro_deluxe", "e_express"]

FIXTURE_ROUTES = [
    {"id": "MGBS-WGL", "kind": "district", "state": "TG", "name": "MGBS → Warangal (NH-163)",
     "services": ["palle_velugu", "express", "deluxe", "e_deluxe", "super_luxury", "rajadhani"],
     "stops": [
        ("mgbs", 0), ("amberpet", 6), ("uppal_x_road", 11), ("ghatkesar", 25),
        ("bibinagar", 38), ("bhongir", 48), ("aler", 72), ("jangaon", 85),
        ("raghunathpally", 98), ("station_ghanpur", 112), ("kazipet", 130),
        ("hanamkonda", 136), ("warangal", 142)]},
    {"id": "KOTI-PTC", "kind": "city", "state": "TG", "name": "Koti → Patancheru (NH-65)",
     "services": CITY, "stops": [
        ("koti", 0), ("nampally", 2.5), ("lakdikapul", 4), ("khairatabad", 5),
        ("punjagutta", 7), ("ameerpet", 9), ("sr_nagar", 10), ("erragadda", 11.5),
        ("bharat_nagar", 13), ("moosapet", 14), ("kukatpally", 16), ("kphb", 18),
        ("jntu", 19.5), ("miyapur", 23), ("chandanagar", 25), ("bhel", 28),
        ("patancheru", 32)]},
    {"id": "SEC-UPL", "kind": "city", "state": "TG", "name": "Secunderabad → Uppal Depot",
     "services": CITY, "stops": [
        ("secunderabad", 0), ("alugaddabavi", 1.5), ("mettuguda", 2.5), ("tarnaka", 5),
        ("habsiguda", 7), ("ngri", 8), ("survey_of_india", 9), ("uppal_x_road", 10.5),
        ("uppal_depot", 12)]},
    {"id": "JBS-NZB", "kind": "district", "state": "TG", "name": "JBS → Nizamabad (NH-44)",
     "services": ["express", "deluxe", "super_luxury", "rajadhani"],
     "stops": [
        ("jbs", 0), ("bowenpally", 4), ("kompally", 14), ("medchal", 30), ("toopran", 50),
        ("ramayampet", 80), ("bhiknoor", 100), ("kamareddy", 110), ("dichpally", 150),
        ("nizamabad", 172)]},
    {"id": "JBS-KNR", "kind": "district", "state": "TG", "name": "JBS → Karimnagar",
     "services": ["palle_velugu", "express", "deluxe", "super_luxury", "e_super_luxury", "rajadhani"],
     "stops": [
        ("jbs", 0), ("alwal", 7), ("thumkunta", 22), ("shamirpet", 30), ("gajwel", 58),
        ("pragnapur", 62), ("kukunoorpally", 80), ("siddipet", 100), ("bejjanki", 122),
        ("thimmapur", 145), ("alugunoor", 152), ("karimnagar", 162)]},
]


def _with_return(r):
    total = r["stops"][-1][1]
    fwd = dict(r, reverse_id=r["id"] + "-R")
    back = dict(r, id=r["id"] + "-R", reverse_id=r["id"],
                stops=[(s, round(total - km, 1)) for s, km in reversed(r["stops"])])
    return [fwd, back]


def install():
    for r in FIXTURE_ROUTES:
        for x in _with_return(r):
            data.ROUTES_BY_ID[x["id"]] = x


def remove():
    for r in FIXTURE_ROUTES:
        data.ROUTES_BY_ID.pop(r["id"], None)
        data.ROUTES_BY_ID.pop(r["id"] + "-R", None)
