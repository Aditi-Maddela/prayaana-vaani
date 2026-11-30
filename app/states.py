"""
states.py - one configuration object per Indian state / transport corporation.

Adding a state is DATA, not code: add an entry here, its bus categories to
fares.SERVICES (with "state": "<id>") and its routes to data.BASE_ROUTES
(with "state": "<id>"). Screens, the API and the fare engine read this table;
nothing else is written per state.

  scheme    the state's free-travel scheme for women. The ticket type id stays
            "mahalakshmi" everywhere (API stability); only its LABEL changes.
     free          bus categories the scheme covers (₹0 zero ticket)
     not_covered   categories it does not cover (the woman needs a paid ticket)
     anything else is "unverified" - the app never guesses free travel.
  source    where the coverage lists come from (see fares.SOURCES)

The coverage lists come from news reports, NOT official orders, and can change.
Who qualifies (state residence, ID card) is checked by the conductor, as today.
"""

STATES = {
    "TG": {
        "id": "TG", "name": "Telangana", "rtc": "TGSRTC", "default_route": "R39",
        "color": "#F5C518",       # badge colour on screen (our own badges, not RTC logos)
        # Ticket options the conductor's screen does not offer in this state.
        "hidden_types": ["senior"],
        "scheme": {
            "name": "Mahalakshmi", "short": "MLX", "te": "మహాలక్ష్మి", "hi": "महालक्ष्मी",
            "since": "2023-12-09", "source": "M2023",
            # e-Express: TGSRTC officials said the scheme applies to the non-AC electric
            # Metro buses (IndToday report) - source "E2024".
            "free": {"city_ordinary", "metro_express", "palle_velugu", "express", "e_express"},
            # Not in the reported free list. AC buses (E-Metro AC, Pushpak) included.
            "not_covered": {"deluxe", "e_deluxe", "super_luxury", "e_super_luxury",
                            "rajadhani", "lahari_ac", "lahari_non_ac", "e_metro_ac",
                            "pushpak_ac", "metro_deluxe", "metro_luxury_ac", "e_garuda"},
        },
    },
    "KA": {
        "id": "KA", "name": "Karnataka", "rtc": "KSRTC · BMTC", "default_route": "500D",
        "color": "#E0473B",
        "scheme": {
            "name": "Shakti", "short": "SKT", "te": "శక్తి", "hi": "शक्ति",
            "since": "2023-06-11", "source": "S2023",
            # City, ordinary and express buses are covered ...
            "free": {"bmtc_ordinary", "ksrtc_express"},
            # ... premium buses (Vajra, Rajahamsa, Airavat, Ambaari, ...) are not.
            "not_covered": {"bmtc_vajra", "ksrtc_rajahamsa", "ksrtc_airavat"},
        },
    },
    "AP": {
        "id": "AP", "name": "Andhra Pradesh", "rtc": "APSRTC", "default_route": "VJA-CITY",
        "color": "#2F7DD1",
        "scheme": {
            "name": "Stree Shakti", "short": "SSK", "te": "స్త్రీ శక్తి", "hi": "स्त्री शक्ति",
            "since": "2025-08-15", "source": "A2025",
            "free": {"ap_palle_velugu", "ap_express", "ap_city_ordinary", "ap_metro_express"},
            "not_covered": {"ap_ultra_deluxe", "ap_super_luxury"},
        },
    },
}
DEFAULT_STATE = "TG"


def scheme_label(state_id):
    return STATES[state_id]["scheme"]["name"]


def public_states():
    """Shape used by GET /api/routes (sets become sorted lists)."""
    out = []
    for s in STATES.values():
        sch = s["scheme"]
        out.append({"id": s["id"], "name": s["name"], "rtc": s["rtc"], "color": s["color"],
                    "hidden_types": s.get("hidden_types", []),
                    "default_route": s["default_route"],
                    "scheme": {"name": sch["name"], "short": sch["short"], "te": sch["te"],
                               "hi": sch["hi"], "since": sch["since"], "source": sch["source"],
                               "free": sorted(sch["free"]),
                               "not_covered": sorted(sch["not_covered"])}})
    return out
