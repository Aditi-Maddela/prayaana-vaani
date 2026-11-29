"""
data.py - everything the app KNOWS (no speech logic lives here).

  1. STOPS          every bus stop, with English / Telugu / Hindi names + nicknames
  2. ROUTES         the 5 CBIT college bus routes (stop order)
  3. TICKET_TYPES   Mahalakshmi, Senior, Student, Full fare
  4. WORD LISTS     numbers, ticket words, command words in 3 languages/scripts
  5. FARE RULES     fare() and build_order() - used by BOTH the parser and the
                    server, so the price shown on screen is always the price
                    that gets saved.

Fares are APPROXIMATE demo values, NOT official TGSRTC fares.
"""

import math

# ---------------------------------------------------------------------------
# 1. STOPS
# Each entry: id -> (English name, Telugu name, Hindi name, [extra aliases])
# The three names are automatically aliases too. Extra aliases cover other
# spellings and nicknames people actually say ("Secbad", "see bit", ...).
# ---------------------------------------------------------------------------
STOPS = {
    # --- Route 39 -----------------------------------------------------------
    "ashtalakshmi": ("Ashtalakshmi Temple", "అష్టలక్ష్మి ఆలయం", "अष्टलक्ष्मी मंदिर",
                     ["ashtalakshmi", "ashta lakshmi temple", "ashtalaxmi temple",
                      "అష్టలక్ష్మి", "అష్టలక్ష్మి గుడి", "अष्टलक्ष्मी"]),
    "kothapet": ("Kothapet", "కొత్తపేట", "कोठापेट", ["kotha pet", "kothapeta", "kottapet"]),
    "chaitanyapuri": ("Chaitanyapuri", "చైతన్యపురి", "चैतन्यपुरी", ["chaitanya puri"]),
    "dilsukhnagar": ("Dilsukhnagar", "దిల్‌సుఖ్‌నగర్", "दिलसुखनगर",
                     ["dilsukh nagar", "dsnr", "dilshuknagar", "దిల్సుఖ్ నగర్"]),
    "moosarambagh": ("Moosarambagh", "మూసారాంబాగ్", "मूसारामबाग",
                     ["musarambagh", "moosaram bagh"]),
    "malakpet": ("Malakpet", "మలక్‌పేట", "मलकपेट", ["malak pet", "malakpeta"]),
    "nalgonda_x": ("Nalgonda X Road", "నల్గొండ క్రాస్ రోడ్", "नलगोंडा क्रॉस रोड",
                   ["nalgonda", "nalgonda x roads", "nalgonda cross road",
                    "nalgonda cross roads", "nalgonda chowrasta", "నల్గొండ",
                    "నల్గొండ చౌరస్తా", "నల్గొండ ఎక్స్ రోడ్", "नलगोंडा"]),
    "koti": ("Koti", "కోఠి", "कोठी", ["kothi", "kothee", "కోటి", "कोटी"]),
    "abids": ("Abids", "ఆబిడ్స్", "आबिड्स", ["abid", "abids circle", "అబిడ్స్"]),
    "lakdikapul": ("Lakdikapul", "లక్డీకాపూల్", "लकड़ी का पुल",
                   ["lakdi ka pul", "lakadikapul", "lakdikapool", "लकडीकापुल",
                    "లక్డికాపుల్"]),
    "mehdipatnam": ("Mehdipatnam", "మెహదీపట్నం", "मेहदीपटनम",
                    ["mehdipatnam", "mehedipatnam", "mehdipatanam", "మెహిదీపట్నం",
                     "मेहदीपट्टनम"]),
    "langar_houz": ("Langar Houz", "లంగర్ హౌస్", "लंगर हौज़",
                    ["langar house", "langar hauz", "langer house", "langarhouse",
                     "लंगर हाउस", "లంగర్హౌస్"]),
    "sun_city": ("Sun City", "సన్ సిటీ", "सन सिटी", ["suncity", "సన్‌సిటీ"]),
    "bandlaguda": ("Bandlaguda", "బండ్లగూడ", "बंडलागुडा",
                   ["bandla guda", "bandlaguda jagir", "बंडलगुडा"]),
    "kali_mandir": ("Kali Mandir", "కాళీ మందిర్", "काली मंदिर",
                    ["kali temple", "kalimandir", "కాళీ గుడి", "కాళి మందిర్"]),
    "appa_junction": ("Appa Junction", "అప్పా జంక్షన్", "अप्पा जंक्शन",
                      ["appa", "appa jn", "appa x road", "అప్ప జంక్షన్"]),
    "cbit": ("CBIT", "సీబీఐటీ", "सीबीआईटी",
             ["c b i t", "see bit", "sea bit", "c bit", "cbit college",
              "chaitanya bharathi", "chaitanya bharati",
              "chaitanya bharathi institute of technology", "gandipet",
              "సిబిఐటి", "సీబీఐటి", "చైతన్య భారతి", "सी बी आई टी", "चैतन्य भारती"]),

    # --- Route 28 -----------------------------------------------------------
    "secunderabad": ("Secunderabad", "సికింద్రాబాద్", "सिकंदराबाद",
                     ["secbad", "sec bad", "secunderabad station", "sikindrabad",
                      "secundrabad", "సికిందరాబాద్", "सिकन्दराबाद"]),
    "paradise": ("Paradise", "ప్యారడైజ్", "पैराडाइज़", ["paradise circle", "పారడైజ్"]),
    "begumpet": ("Begumpet", "బేగంపేట", "बेगमपेट", ["begum pet", "begumpeta"]),
    "lifestyle": ("Lifestyle", "లైఫ్‌స్టైల్", "लाइफस्टाइल", ["life style"]),
    "punjagutta": ("Punjagutta", "పంజాగుట్ట", "पंजागुट्टा", ["panjagutta", "punja gutta"]),
    "gvk": ("GVK", "జీవీకే", "जीवीके", ["g v k", "gvk one", "gvk mall"]),
    "care_hospital": ("Care Hospital", "కేర్ హాస్పిటల్", "केयर हॉस्पिटल",
                      ["care hospitals", "care"]),
    "pension_office": ("Pension Office", "పెన్షన్ ఆఫీస్", "पेंशन ऑफिस",
                       ["pension", "pension office road"]),
    "nmdc": ("NMDC", "ఎన్ఎండీసీ", "एनएमडीसी", ["n m d c", "nmdc office"]),
    "tolichowki": ("Tolichowki", "టోలిచౌకి", "टोलीचौकी",
                   ["toli chowki", "tolichowky", "tolichouki"]),
    "narayanamma": ("Narayanamma", "నారాయణమ్మ", "नारायणम्मा",
                    ["narayanamma college", "narayanamma engineering college"]),
    "dargah": ("Dargah", "దర్గా", "दरगाह", ["dargah hussain shah wali", "durgah"]),
    "dps": ("DPS", "డీపీఎస్", "डीपीएस", ["d p s", "delhi public school"]),
    "orr": ("ORR", "ఓఆర్ఆర్", "ओआरआर", ["o r r", "outer ring road", "ఔటర్ రింగ్ రోడ్"]),

    # --- Route 16 -----------------------------------------------------------
    "mettuguda": ("Mettuguda", "మెట్టుగూడ", "मेट्टूगुडा", ["mettu guda", "metuguda"]),
    "chilakalaguda": ("Chilakalaguda", "చిలకలగూడ", "चिलकलगुडा",
                      ["chilakala guda", "chilkalguda"]),
    "padmarao_nagar": ("Padmarao Nagar", "పద్మారావు నగర్", "पद्माराव नगर",
                       ["padma rao nagar", "padmaraonagar"]),
    "musheerabad": ("Musheerabad", "ముషీరాబాద్", "मुशीराबाद", ["mushirabad"]),
    "rtc_x_road": ("RTC X Road", "ఆర్టీసీ క్రాస్ రోడ్", "आरटीसी क्रॉस रोड",
                   ["rtc x roads", "rtc cross road", "rtc cross roads", "r t c x road",
                    "ఆర్టీసీ ఎక్స్ రోడ్", "ఆర్టీసీ చౌరస్తా"]),
    "indira_park": ("Indira Park", "ఇందిరా పార్క్", "इंदिरा पार्क", ["indra park"]),

    # --- Route 63 -----------------------------------------------------------
    "miyapur": ("Miyapur", "మియాపూర్", "मियापुर", ["miyapoor", "miyapur x road"]),
    "talkie_town": ("Talkie Town", "టాకీ టౌన్", "टॉकी टाउन", ["talkies town", "talky town"]),
    "hafeezpet": ("Hafeezpet", "హఫీజ్‌పేట", "हफ़ीज़पेट", ["hafizpet", "hafeez pet"]),
    "kondapur": ("Kondapur", "కొండాపూర్", "कोंडापुर", ["konda pur"]),
    "kothaguda": ("Kothaguda X Road", "కొత్తగూడ క్రాస్ రోడ్", "कोठागुडा क्रॉस रोड",
                  ["kothaguda", "kothaguda cross road", "kothaguda x roads",
                   "కొత్తగూడ", "कोठागुडा"]),
    "botanical_garden": ("Botanical Garden", "బొటానికల్ గార్డెన్", "बॉटनिकल गार्डन",
                         ["botanical", "botanical gardens"]),
    "govt_school": ("Govt School", "ప్రభుత్వ పాఠశాల", "सरकारी स्कूल",
                    ["government school", "govt school", "గవర్నమెంట్ స్కూల్"]),
    "gachibowli": ("Gachibowli", "గచ్చిబౌలి", "गाचीबौली", ["gachi bowli", "gachibowly"]),

    # --- Route 15 -----------------------------------------------------------
    # "uppal" alone is a deliberate alias of all three Uppal stops, so the app
    # asks "Which one?" instead of guessing.
    "uppal_depot": ("Uppal Depot", "ఉప్పల్ డిపో", "उप्पल डिपो", ["uppal", "uppal bus depot"]),
    "uppal_bus_stop": ("Uppal Bus Stop", "ఉప్పల్ బస్ స్టాప్", "उप्पल बस स्टॉप",
                       ["uppal", "uppal stop", "uppal busstop"]),
    "uppal_x_road": ("Uppal X Road", "ఉప్పల్ క్రాస్ రోడ్", "उप्पल क्रॉस रोड",
                     ["uppal", "uppal x roads", "uppal cross road", "uppal ring road",
                      "ఉప్పల్ రింగ్ రోడ్"]),
    "survey_of_india": ("Survey of India", "సర్వే ఆఫ్ ఇండియా", "सर्वे ऑफ इंडिया",
                        ["survey", "survey of india office"]),
    "habsiguda": ("Habsiguda", "హబ్సిగూడ", "हब्सीगुडा", ["habsi guda"]),
    "tarnaka": ("Tarnaka", "తార్నాక", "तरनाका", ["tar naka", "taranaka"]),
    "adikmet": ("Adikmet", "అడిక్‌మెట్", "अडिकमेट", ["adik met", "adikmett"]),
    "vidyanagar": ("Vidyanagar", "విద్యానగర్", "विद्यानगर", ["vidya nagar"]),

    # --- Known stops that are on NO route (so we can say "not on this route")
    "ameerpet": ("Ameerpet", "అమీర్‌పేట", "अमीरपेट", ["ameer pet", "amirpet"]),
    "nampally": ("Nampally", "నాంపల్లి", "नामपल्ली", ["nampalli", "nampally station"]),
    "charminar": ("Charminar", "చార్మినార్", "चारमीनार", ["char minar", "चार मीनार"]),
}

# ---------------------------------------------------------------------------
# 2. ROUTES  (stop order from CBIT's published 2025 college bus routes)
# ---------------------------------------------------------------------------
ROUTES = [
    {"id": "R39", "name": "R39 · Ashtalakshmi Temple → CBIT", "stops": [
        "ashtalakshmi", "kothapet", "chaitanyapuri", "dilsukhnagar", "moosarambagh",
        "malakpet", "nalgonda_x", "koti", "abids", "lakdikapul", "mehdipatnam",
        "langar_houz", "sun_city", "bandlaguda", "kali_mandir", "appa_junction", "cbit"]},
    {"id": "R28", "name": "R28 · Secunderabad → CBIT", "stops": [
        "secunderabad", "paradise", "begumpet", "lifestyle", "punjagutta", "gvk",
        "care_hospital", "pension_office", "nmdc", "tolichowki", "narayanamma",
        "dargah", "dps", "orr", "cbit"]},
    {"id": "R16", "name": "R16 · Mettuguda → CBIT", "stops": [
        "mettuguda", "chilakalaguda", "padmarao_nagar", "musheerabad", "rtc_x_road",
        "indira_park", "lakdikapul", "langar_houz", "sun_city", "bandlaguda",
        "kali_mandir", "appa_junction", "cbit"]},
    {"id": "R63", "name": "R63 · Miyapur → CBIT", "stops": [
        "miyapur", "talkie_town", "hafeezpet", "kondapur", "kothaguda",
        "botanical_garden", "govt_school", "gachibowli", "orr", "cbit"]},
    {"id": "R15", "name": "R15 · Uppal Depot → CBIT", "stops": [
        "uppal_depot", "uppal_bus_stop", "uppal_x_road", "survey_of_india",
        "habsiguda", "tarnaka", "adikmet", "vidyanagar", "cbit"]},
]
ROUTES_BY_ID = {r["id"]: r for r in ROUTES}
DEFAULT_ROUTE = "R39"

# ---------------------------------------------------------------------------
# 3. TICKET TYPES AND SERVICES
# ---------------------------------------------------------------------------
TICKET_TYPES = [
    {"id": "mahalakshmi", "label": "Mahalakshmi", "short": "MLX", "free": True,
     "te": "మహాలక్ష్మి", "hi": "महालक्ष्मी"},
    {"id": "senior", "label": "Senior Pass", "short": "SNR", "free": True,
     "te": "సీనియర్", "hi": "सीनियर"},
    {"id": "student", "label": "Student Pass", "short": "STU", "free": True,
     "te": "విద్యార్థి", "hi": "स्टूडेंट"},
    {"id": "full", "label": "Full Fare", "short": "FUL", "free": False,
     "te": "ఫుల్ టికెట్", "hi": "फुल टिकट"},
]
TYPES_BY_ID = {t["id"]: t for t in TICKET_TYPES}
TYPE_ORDER = [t["id"] for t in TICKET_TYPES]

SERVICES = [
    {"id": "ordinary", "label": "City Ordinary", "surcharge": 0},
    {"id": "metro", "label": "Metro Express", "surcharge": 5},
]
SERVICES_BY_ID = {s["id"]: s for s in SERVICES}

FARE_NOTE = ("Approximate demo fares, NOT official TGSRTC fares: ₹15 covers the first "
             "3 stops, then +₹5 every 2 stops, capped at ₹70. Metro Express adds ₹5 "
             "to charged tickets. Mahalakshmi, Senior and Student passes are ₹0.")

MAX_PER_TYPE = 60  # a bus can't hold more than this of one ticket type

# ---------------------------------------------------------------------------
# 4. WORD LISTS  (written naturally here; nlu.py normalises them on load)
# ---------------------------------------------------------------------------
NUMBER_WORDS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    # Romanised Telugu (counting + people-counting words)
    "oka": 1, "okati": 1, "okka": 1, "okaru": 1, "okkaru": 1,
    "rendu": 2, "randu": 2, "iddaru": 2,
    "moodu": 3, "mudu": 3, "mugguru": 3,
    "naalugu": 4, "nalugu": 4, "naluguru": 4, "naaluguru": 4,
    "aidu": 5, "ayidu": 5, "aiduguru": 5, "aidhu": 5,
    "aaru": 6, "aruguru": 6, "edu": 7, "eedu": 7, "enimidi": 8,
    "tommidi": 9, "padi": 10,
    # Telugu script
    "ఒక": 1, "ఒకటి": 1, "ఒక్క": 1, "ఒకరు": 1, "ఒక్కరు": 1,
    "రెండు": 2, "ఇద్దరు": 2, "మూడు": 3, "ముగ్గురు": 3,
    "నాలుగు": 4, "నలుగురు": 4, "ఐదు": 5, "అయిదు": 5, "ఐదుగురు": 5,
    "ఆరు": 6, "ఆరుగురు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10,
    # English numbers written in Telugu script (Chrome does this in te-IN)
    "వన్": 1, "టూ": 2, "త్రీ": 3, "ఫోర్": 4, "ఫైవ్": 5, "సిక్స్": 6,
    "సెవెన్": 7, "ఎయిట్": 8, "నైన్": 9, "టెన్": 10,
    # Romanised Hindi
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    # Devanagari Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    # English numbers written in Devanagari (Chrome does this in hi-IN)
    "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फाइव": 5, "सिक्स": 6, "सेवन": 7,
    "एट": 8, "नाइन": 9, "टेन": 10,
}

# Sound-alikes Chrome writes instead of a number. They only count as a number
# when the very next word is a ticket word ("to Mahalakshmi" = 2 Mahalakshmi,
# but "Koti to Sun City" keeps "to" as a connector).
NUMBER_HOMOPHONES = {"to": 2, "too": 2, "tu": 2, "for": 4, "fore": 4, "won": 1}

TICKET_WORDS = {
    "mahalakshmi": [
        "mahalakshmi", "maha lakshmi", "mahalaxmi", "mahalakshmis", "ladies", "lady",
        "woman", "women", "free", "mahila", "mahilalu", "aadavallu", "adavallu",
        "aadavaallu", "మహాలక్ష్మి", "మహాలక్ష్మీ", "మహా లక్ష్మి", "లేడీస్", "లేడీ",
        "ఆడవాళ్ళు", "ఆడవాళ్లు", "మహిళలు", "మహిళ", "ఫ్రీ",
        "महालक्ष्मी", "महा लक्ष्मी", "महिला", "महिलाएं", "लेडीज", "लेडी", "फ्री",
        "मुफ्त", "औरत"],
    "senior": [
        "senior", "seniors", "senior citizen", "senior citizens", "senior pass",
        "old age", "సీనియర్", "సీనియర్లు", "సీనియర్ సిటిజన్", "వృద్ధులు", "వృద్ధుడు",
        "सीनियर", "सीनियर सिटीजन", "बुजुर्ग"],
    "student": [
        "student", "students", "student pass", "విద్యార్థి", "విద్యార్థులు",
        "స్టూడెంట్", "స్టూడెంట్స్", "छात्र", "छात्रा", "स्टूडेंट", "विद्यार्थी"],
    "full": [
        "full", "fullu", "full fare", "general", "normal", "paid", "adult", "gents",
        "ఫుల్", "జనరల్", "జెంట్స్", "फुल", "जनरल", "पूरा", "जेंट्स"],
}

COMMAND_WORDS = {
    "confirm": ["ok", "okay", "okey", "yes", "print", "print it", "confirm", "done",
                "sare", "sari", "avunu", "haan", "han", "haa", "theek hai", "thik hai",
                "theek", "సరే", "సరి", "అవును", "ఓకే", "ప్రింట్", "ठीक है", "ठीक",
                "हां", "हाँ", "ओके", "प्रिंट"],
    "reject": ["no", "nope", "discard", "wrong", "vaddu", "nahi", "nahin", "galat",
               "వద్దు", "తప్పు", "नहीं", "नही", "गलत"],
    "cancel": ["cancel", "cancel last", "cancel ticket", "raddu", "radd", "రద్దు",
               "క్యాన్సిల్", "कैंसल", "रद्द"],
    "summary": ["summary", "total", "lekka", "hisaab", "hisab", "report",
                "లెక్క", "సమ్మరీ", "हिसाब", "समरी"],
}
COMMAND_PRIORITY = ["cancel", "summary", "reject", "confirm"]

# Small words that carry no meaning on their own (split stop names apart).
FILLER_WORDS = [
    "ticket", "tickets", "tikat", "pass", "fare", "from", "to", "ki", "ku", "ko",
    "se", "tak", "nunchi", "nundi", "varaku", "and", "aur", "mariyu", "please",
    "ivvandi", "kavali", "dijiye", "chahiye", "the", "a", "an",
    "టికెట్", "టికెట్లు", "టికెట్స్", "టిక్కెట్", "నుంచి", "నుండి", "వరకు", "కి",
    "కు", "మరియు", "ఇవ్వండి", "కావాలి",
    "टिकट", "टिकटें", "से", "तक", "को", "और", "दीजिए", "चाहिए",
]
# Words that mark the BOARDING stop: "from Koti", "Koti nunchi", "कोठी से"
FROM_BEFORE = {"from"}
FROM_AFTER = {"nunchi", "nundi", "se", "నుంచి", "నుండి", "से"}

# Telugu case endings stuck onto names: కోఠికి, మెహదీపట్నంకు, సీనియర్లు
SUFFIXES = ["నుంచి", "నుండి", "వరకు", "నికి", "కి", "కు", "కీ", "లో", "లు", "ki", "ku"]


# ---------------------------------------------------------------------------
# 5. FARE RULES
# ---------------------------------------------------------------------------
def fare(stops_travelled, service="ordinary"):
    """Full-fare price for one passenger.
    ₹15 for the first 3 stops, +₹5 for every 2 extra stops, max ₹70.
    Metro Express adds ₹5 on top."""
    extra_blocks = math.ceil(max(0, stops_travelled - 3) / 2)
    base = min(70, 15 + 5 * extra_blocks)
    return base + SERVICES_BY_ID[service]["surcharge"]


def stop_name(stop_id):
    return STOPS[stop_id][0]


def build_order(route_id, service, from_index, to_index, tickets):
    """Validate a ticket request and price it. Raises ValueError on bad input.
    tickets = {"mahalakshmi": 2, "senior": 1}"""
    route = ROUTES_BY_ID.get(route_id)
    if route is None:
        raise ValueError("unknown route")
    if service not in SERVICES_BY_ID:
        raise ValueError("unknown service")
    stops = route["stops"]
    if not (isinstance(from_index, int) and isinstance(to_index, int)):
        raise ValueError("stop indexes must be integers")
    if not (0 <= from_index < len(stops) and 0 <= to_index < len(stops)):
        raise ValueError("stop index out of range")
    if to_index <= from_index:
        raise ValueError("destination must be ahead of boarding stop")
    if not isinstance(tickets, dict) or not tickets:
        raise ValueError("no tickets")

    stops_travelled = to_index - from_index
    lines, total = [], 0
    for type_id in TYPE_ORDER:                      # always the same line order
        count = tickets.get(type_id, 0)
        if count == 0:
            continue
        if not isinstance(count, int) or isinstance(count, bool) or not 0 < count <= MAX_PER_TYPE:
            raise ValueError("bad count for " + type_id)
        each = 0 if TYPES_BY_ID[type_id]["free"] else fare(stops_travelled, service)
        lines.append({"type": type_id, "label": TYPES_BY_ID[type_id]["label"],
                      "count": count, "fare_each": each, "total": each * count})
        total += each * count
    unknown = set(tickets) - set(TYPE_ORDER)
    if unknown or not lines:
        raise ValueError("unknown ticket type")

    return {"route_id": route_id, "service": service,
            "from_index": from_index, "to_index": to_index,
            "from": stop_name(stops[from_index]), "to": stop_name(stops[to_index]),
            "stops_travelled": stops_travelled, "lines": lines, "total": total}


def public_routes():
    """Shape used by GET /api/routes."""
    return [{"id": r["id"], "name": r["name"],
             "stops": [{"id": s, "name": STOPS[s][0], "te": STOPS[s][1], "hi": STOPS[s][2]}
                       for s in r["stops"]]}
            for r in ROUTES]
