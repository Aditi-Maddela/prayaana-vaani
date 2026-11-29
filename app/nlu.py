"""
nlu.py - turns what the conductor SAID into a ticket order.

Pipeline for one sentence (see parse_text):

  "రెండు మహాలక్ష్మి ఒక సీనియర్ కోఠికి"
     │ 1. normalize()   one spelling for every word (case, zero-width joiners,
     │                  nukta, punctuation)
     │ 2. classify()    each word -> number / ticket type / filler / other
     │ 3. bind_counts() pair numbers with ticket words  -> {mahalakshmi:2, senior:1}
     │ 4. find_stops()  fuzzy-match the "other" words   -> koti
     │ 5. route checks  on this route? ahead of the bus? -> ok / invalid
     ▼
  {"status": "ok", "order": {...}}

understand() runs that pipeline on up to 5 speech-recognition guesses and
picks the first guess that makes a complete, valid ticket.
"""

import unicodedata
from difflib import SequenceMatcher

from app import data

FUZZY_THRESHOLD = 0.82     # how similar a word must be to a stop name (0..1)
FUZZY_MIN_ALIAS = 7        # names shorter than this must match EXACTLY
TIE_MARGIN = 0.05          # two stops this close in score -> ask "Which one?"
LOW_CONFIDENCE = 0.75      # below this, Chrome is unsure of what it heard
MAX_NGRAM = 4              # stop names are at most 4 words long
MAX_ALTERNATIVES = 5


# ---------------------------------------------------------------------------
# 1. Normalisation
# ---------------------------------------------------------------------------
REMOVE_CHARS = {"​", "‌", "‍", "﻿",  # zero-width chars
                "़"}                                 # Hindi nukta  ़
REPLACE_CHARS = {"ँ": "ं"}                      # chandrabindu ँ -> anusvara ं


def normalize(text):
    """Lower-case, remove invisible joiners and the nukta, turn punctuation
    into spaces, collapse spaces.  'CBIT-కి!' -> 'cbit కి'"""
    text = unicodedata.normalize("NFKC", text or "")
    out = []
    for ch in text:
        if ch in REMOVE_CHARS:
            continue
        ch = REPLACE_CHARS.get(ch, ch)
        # P = punctuation, S = symbols, Z = spaces, C = control characters.
        # Letters (L), vowel signs (M) and digits (N) are kept.
        out.append(" " if unicodedata.category(ch)[0] in "PSZC" else ch)
    return " ".join("".join(out).lower().split())


def word_variants(word):
    """The word itself, then the word with a Telugu ending removed.
    'కోఠికి' -> ['కోఠికి', 'కోఠి']"""
    variants = [word]
    for suffix in data.SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            variants.append(word[: -len(suffix)])
    return variants


# ---------------------------------------------------------------------------
# Lexicons, built once when the module loads (all keys normalised).
# ---------------------------------------------------------------------------
def _phrase_table(mapping):
    """{"senior": ["senior citizen", ...]} -> {("senior", "citizen"): "senior"}"""
    table = {}
    for value, phrases in mapping.items():
        for phrase in phrases:
            table[tuple(normalize(phrase).split())] = value
    return table


NUMBERS = {normalize(w): n for w, n in data.NUMBER_WORDS.items()}
HOMOPHONES = {normalize(w): n for w, n in data.NUMBER_HOMOPHONES.items()}
TYPE_PHRASES = _phrase_table(data.TICKET_WORDS)
COMMAND_PHRASES = _phrase_table(data.COMMAND_WORDS)
FILLERS = {normalize(w) for w in data.FILLER_WORDS}
FROM_BEFORE = {normalize(w) for w in data.FROM_BEFORE}
FROM_AFTER = {normalize(w) for w in data.FROM_AFTER}
LONGEST_TYPE_PHRASE = max(len(p) for p in TYPE_PHRASES)


def _build_stop_index():
    """exact:  'langarhouse' -> {'langar_houz'}   (spaces removed, so 'c b i t'
               and 'cbit' are the same key)
       fuzzy:  [('langarhouse', 'langar_houz'), ...] only for names of 7+ letters"""
    exact, fuzzy = {}, []
    for stop_id, (name, te, hi, extra) in data.STOPS.items():
        for alias in [name, te, hi] + extra:
            key = normalize(alias).replace(" ", "")
            exact.setdefault(key, set()).add(stop_id)
            if len(key) >= FUZZY_MIN_ALIAS and (key, stop_id) not in fuzzy:
                fuzzy.append((key, stop_id))
    return exact, fuzzy


EXACT_STOPS, FUZZY_STOPS = _build_stop_index()


# ---------------------------------------------------------------------------
# 2. Classify every word
# ---------------------------------------------------------------------------
def classify(words):
    """Returns a list of items: {"kind": num|type|filler|other, "value", "text",
    "start", "end"} (start/end are word positions)."""
    items, i = [], 0
    while i < len(words):
        # Multi-word ticket phrases first ("senior citizen", "maha lakshmi").
        matched = False
        for size in range(min(LONGEST_TYPE_PHRASE, len(words) - i), 0, -1):
            chunk = words[i:i + size]
            for variant in word_variants(chunk[-1]):        # "సీనియర్లు" -> "సీనియర్"
                key = tuple(chunk[:-1] + [variant])
                if key in TYPE_PHRASES:
                    items.append(_item("type", TYPE_PHRASES[key], chunk, i, i + size))
                    i += size
                    matched = True
                    break
            if matched:
                break
        if matched:
            continue

        word = words[i]
        kind, value = "other", None
        if word.isdecimal():                              # 2, ౨ (Telugu), २ (Hindi)
            kind, value = "num", int(word)
        elif word in HOMOPHONES:
            kind, value = "maybe_num", HOMOPHONES[word]
        else:
            for variant in word_variants(word):
                if variant in NUMBERS:
                    kind, value = "num", NUMBERS[variant]
                    break
            if kind == "other" and word in FILLERS:
                kind = "filler"
        items.append(_item(kind, value, [word], i, i + 1))
        i += 1

    # "to"/"for" count as 2/4 only right before a ticket word.
    for k, item in enumerate(items):
        if item["kind"] == "maybe_num":
            nxt = next((x for x in items[k + 1:] if x["kind"] != "filler"), None)
            item["kind"] = "num" if nxt and nxt["kind"] == "type" else "filler"
    return items


def _item(kind, value, words, start, end):
    return {"kind": kind, "value": value, "text": " ".join(words),
            "start": start, "end": end}


# ---------------------------------------------------------------------------
# 3. Pair numbers with ticket words
# ---------------------------------------------------------------------------
def bind_counts(items):
    """Returns (tickets, loose_count, implicit).
      tickets      {"mahalakshmi": 2, "senior": 1}
      loose_count  a number said with NO ticket word ("three CBIT" -> 3)
      implicit     True when the only ticket word had no number ("ladies CBIT")

    The sentence's first number/ticket word decides the style:
      number first  "two Mahalakshmi one senior"   -> number BEFORE its word
      word first    "Mahalakshmi two senior one"   -> number AFTER its word"""
    seq = [x for x in items if x["kind"] in ("num", "type")]
    if not any(x["kind"] == "type" for x in seq):
        nums = [x["value"] for x in seq if x["kind"] == "num"]
        return {}, (nums[0] if nums else None), False

    number_first = seq[0]["kind"] == "num"
    used, tickets, implicit_types = set(), {}, []

    def free_num(k):
        return 0 <= k < len(seq) and seq[k]["kind"] == "num" and k not in used

    for k, item in enumerate(seq):
        if item["kind"] != "type":
            continue
        preferred, other = (k - 1, k + 1) if number_first else (k + 1, k - 1)
        if free_num(preferred):
            pick = preferred
        elif free_num(other) and not (number_first and k + 2 < len(seq)
                                      and seq[k + 2]["kind"] == "type"):
            # Use the other side only if that number doesn't belong to the next
            # ticket word ("two Mahalakshmi, senior one" -> senior gets 1).
            pick = other
        else:
            pick = None
        if pick is None:
            count = 1
            implicit_types.append(item["value"])
        else:
            used.add(pick)
            count = seq[pick]["value"]
        tickets[item["value"]] = tickets.get(item["value"], 0) + count

    implicit = len(tickets) == 1 and len(implicit_types) == 1
    return tickets, None, implicit


# ---------------------------------------------------------------------------
# 4. Find stop names (fuzzy, over word n-grams)
# ---------------------------------------------------------------------------
def _similarity(a, b):
    """0..1 similarity; cheap length check first so we skip hopeless pairs."""
    if 2 * min(len(a), len(b)) / (len(a) + len(b)) < FUZZY_THRESHOLD:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _score_phrase(words):
    """Best (score, stop_id) list for a group of 1-4 words."""
    forms = {"".join(words)}
    for variant in word_variants(words[-1]):              # "సన్ సిటీకి" -> "సన్ సిటీ"
        forms.add("".join(words[:-1] + [variant]))
    scores = {}
    for form in forms:
        for stop_id in EXACT_STOPS.get(form, ()):
            scores[stop_id] = 1.0
        if len(form) >= 5:
            for alias, stop_id in FUZZY_STOPS:
                if scores.get(stop_id, 0) < 1.0:
                    s = _similarity(form, alias)
                    if s >= FUZZY_THRESHOLD and s > scores.get(stop_id, 0):
                        scores[stop_id] = s
    return scores


def find_stops(items):
    """Returns a list (in spoken order) of matches:
       {"stop": id, "score", "start", "end", "rivals": [ids that scored about the same]}
    Only "other" words are searched; numbers, ticket words and fillers split
    the sentence into runs, so "Koti to Sun City" gives runs [koti] [sun city]."""
    runs, current = [], []
    for item in items:
        if item["kind"] == "other":
            current.append(item)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)

    candidates = []
    for run in runs:
        for a in range(len(run)):
            for b in range(a + 1, min(a + MAX_NGRAM, len(run)) + 1):
                words = [x["text"] for x in run[a:b]]
                for stop_id, score in _score_phrase(words).items():
                    candidates.append({"stop": stop_id, "score": score,
                                       "start": run[a]["start"], "end": run[b - 1]["end"]})

    # Best score first; for equal scores the longer phrase wins.
    candidates.sort(key=lambda c: (-c["score"], -(c["end"] - c["start"]), c["start"]))
    chosen = []
    for c in candidates:
        if any(_overlap(c, x) for x in chosen) or any(c["stop"] == x["stop"] for x in chosen):
            continue
        c["rivals"] = sorted({d["stop"] for d in candidates
                              if d["stop"] != c["stop"] and _overlap(c, d)
                              and d["score"] >= c["score"] - TIE_MARGIN
                              and d["end"] - d["start"] >= c["end"] - c["start"]})
        chosen.append(c)

    best_two = sorted(chosen, key=lambda c: -c["score"])[:2]
    return sorted(best_two, key=lambda c: c["start"])


def _overlap(a, b):
    return a["start"] < b["end"] and b["start"] < a["end"]


def find_command(words):
    """'cancel last' -> 'cancel'. Highest priority wins if several are heard."""
    found = set()
    for size in (2, 1):
        for i in range(len(words) - size + 1):
            key = tuple(words[i:i + size])
            if key in COMMAND_PHRASES:
                found.add(COMMAND_PHRASES[key])
    for command in data.COMMAND_PRIORITY:
        if command in found:
            return command
    return None


# ---------------------------------------------------------------------------
# 5. One sentence -> one result
# ---------------------------------------------------------------------------
def _stop_ref(route, stop_id):
    stops = route["stops"]
    return {"id": stop_id, "name": data.stop_name(stop_id),
            "index": stops.index(stop_id) if stop_id in stops else None}


def _resolve_rivals(match, route, from_index):
    """If two stops sound alike, keep only those on this route and ahead of the
    bus. Returns (stop_id, None) when one is left, or (None, options) to ask."""
    if not match["rivals"]:
        return match["stop"], None
    group = [match["stop"]] + match["rivals"]
    stops = route["stops"]
    on_route = [s for s in group if s in stops]
    ahead = [s for s in on_route if stops.index(s) > from_index]
    pool = ahead or on_route
    if not pool:
        return match["stop"], None               # none on route -> invalid later
    if len(pool) == 1:
        return pool[0], None
    pool.sort(key=stops.index)
    return None, [{"id": s, "name": data.stop_name(s)} for s in pool]


def _clean_tickets(raw):
    if not isinstance(raw, dict):
        return {}
    return {t: n for t, n in raw.items()
            if t in data.TYPES_BY_ID and isinstance(n, int) and not isinstance(n, bool) and n > 0}


def parse_text(text, route_id=data.DEFAULT_ROUTE, current_index=0, pending_tickets=None,
               pending_stop=None, pending_count=None, default_type=None, service="ordinary"):
    heard = normalize(text)
    base = {"heard": heard}
    route = data.ROUTES_BY_ID.get(route_id)
    if route is None:
        return dict(base, status="invalid", reason="unknown_route", stop=None)
    stops = route["stops"]
    if not isinstance(current_index, int) or not 0 <= current_index < len(stops):
        current_index = 0
    if service not in data.SERVICES_BY_ID:
        service = "ordinary"

    words = heard.split()
    items = classify(words)
    tickets, loose_count, implicit = bind_counts(items)
    matches = find_stops(items)
    base["understood"] = [{"word": x["text"], "kind": x["kind"], "value": x["value"]}
                          for x in items]

    # Nothing about tickets or stops -> maybe it's a command ("OK", "cancel").
    if not tickets and loose_count is None and not matches:
        command = find_command(words)
        if command:
            return dict(base, status="command", command=command)
        return dict(base, status="not_understood")

    # Which match is the boarding stop and which the destination?
    from_match, to_match = None, None
    if len(matches) == 2:
        first, second = matches
        if _has_from_marker(items, second):
            from_match, to_match = second, first   # "CBIT ... Koti nunchi"
        else:
            from_match, to_match = first, second   # "Koti to Sun City"
    elif len(matches) == 1:
        to_match = matches[0]

    # Resolve sound-alike stops ("Uppal" -> Depot / Bus Stop / X Road?).
    from_index = current_index
    if from_match:
        from_id, options = _resolve_rivals(from_match, route, -1)
        if options:
            return dict(base, status="ambiguous", options=options, tickets=tickets)
        if from_id not in stops:
            return dict(base, status="invalid", reason="not_on_route",
                        stop=data.stop_name(from_id))
        from_index = stops.index(from_id)
        if from_index < current_index:
            return dict(base, status="invalid", reason="boarding_passed",
                        stop=data.stop_name(from_id))

    to_index = None
    if to_match:
        to_id, options = _resolve_rivals(to_match, route, from_index)
        if options:
            return dict(base, status="ambiguous", options=options, tickets=tickets)
        if to_id not in stops:
            return dict(base, status="invalid", reason="not_on_route",
                        stop=data.stop_name(to_id))
        to_index = stops.index(to_id)
    elif isinstance(pending_stop, int) and 0 <= pending_stop < len(stops):
        to_index = pending_stop                      # answer to "Which ticket type?"

    if to_index is not None and to_index <= from_index:
        return dict(base, status="invalid", reason="not_ahead",
                    stop=data.stop_name(stops[to_index]))

    # Fill in missing tickets from the follow-up state or the default type.
    if not tickets:
        pending = _clean_tickets(pending_tickets)
        if pending and loose_count is None:
            tickets = pending                         # answer to "Which stop?"
        elif default_type in data.TYPES_BY_ID:
            tickets = {default_type: loose_count or 1}  # e.g. smart-card tap
    elif implicit and isinstance(pending_count, int) and pending_count > 0:
        tickets = {t: pending_count for t in tickets}  # "three CBIT" ... "ladies"

    if tickets and to_index is not None:
        try:
            order = data.build_order(route_id, service, from_index, to_index, tickets)
        except ValueError as err:
            return dict(base, status="invalid", reason="bad_order", stop=None, detail=str(err))
        return dict(base, status="ok", order=order)
    if tickets:
        return dict(base, status="need_stop", tickets=tickets)
    return dict(base, status="need_type", count=loose_count,
                stop=_stop_ref(route, stops[to_index]) if to_index is not None else None)


def _has_from_marker(items, match):
    before = [x for x in items if x["end"] <= match["start"]]
    after = [x for x in items if x["start"] >= match["end"]]
    return bool((before and before[-1]["text"] in FROM_BEFORE)
                or (after and after[0]["text"] in FROM_AFTER))


# ---------------------------------------------------------------------------
# 6. Several speech guesses -> the best result
# ---------------------------------------------------------------------------
STATUS_RANK = {"ok": 6, "ambiguous": 5, "invalid": 4, "need_type": 3, "need_stop": 3,
               "command": 2, "low_confidence": 1, "not_understood": 0}


def _alternatives_from(payload):
    alts = payload.get("alternatives")
    if not isinstance(alts, list) or not alts:
        alts = [{"text": payload.get("text", ""), "confidence": None}]
    clean = []
    for alt in alts[:MAX_ALTERNATIVES]:
        if isinstance(alt, str):
            alt = {"text": alt}
        if not isinstance(alt, dict):
            continue
        text = alt.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        conf = alt.get("confidence")
        conf = float(conf) if isinstance(conf, (int, float)) and not isinstance(conf, bool) else None
        clean.append({"text": text.strip(), "confidence": conf})
    return clean


def _order_key(order):
    return (order["from_index"], order["to_index"],
            tuple((l["type"], l["count"]) for l in order["lines"]))


def understand(payload):
    """Entry point for POST /api/parse."""
    alts = _alternatives_from(payload)
    if not alts:
        return {"status": "not_understood", "heard": "", "used_alternative": None}

    def get_int(name):
        v = payload.get(name)
        return v if isinstance(v, int) and not isinstance(v, bool) else None

    kwargs = {
        "route_id": payload.get("route_id") or data.DEFAULT_ROUTE,
        "current_index": get_int("current_index") or 0,
        "pending_tickets": payload.get("pending_tickets"),
        "pending_stop": get_int("pending_stop"),
        "pending_count": get_int("pending_count"),
        "default_type": payload.get("default_type"),
        "service": payload.get("service") or "ordinary",
    }
    results = [parse_text(a["text"], **kwargs) for a in alts]

    def answer(i):
        out = dict(results[i], used_alternative=i)
        out["alternatives_tried"] = len(alts)
        return out

    # A short command as the top guess ("OK", "cancel") is trusted as-is.
    if results[0]["status"] == "command":
        return answer(0)

    top_conf = alts[0]["confidence"]
    oks = [i for i, r in enumerate(results) if r["status"] == "ok"]
    unsure = top_conf is not None and top_conf < LOW_CONFIDENCE and len(alts) >= 2

    if unsure:
        distinct = []
        for i in oks:
            if all(_order_key(results[i]["order"]) != _order_key(results[j]["order"])
                   for j in distinct):
                distinct.append(i)
        if len(distinct) >= 2:              # two different valid tickets: ask
            picks = distinct[:2]
        elif not oks:                       # nothing valid at all: ask
            picks = [0, 1]
        else:
            picks = None
        if picks and alts[picks[0]]["text"].lower() != alts[picks[1]]["text"].lower():
            return {"status": "low_confidence", "heard": results[0]["heard"],
                    "confidence": top_conf, "used_alternative": None,
                    "alternatives_tried": len(alts),
                    "options": [alts[picks[0]]["text"], alts[picks[1]]["text"]]}

    if oks:
        return answer(oks[0])               # first guess that makes a valid ticket
    best = max(range(len(results)), key=lambda i: (STATUS_RANK[results[i]["status"]], -i))
    return answer(best)
