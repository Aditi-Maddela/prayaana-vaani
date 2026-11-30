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

import re
import unicodedata
from difflib import SequenceMatcher, get_close_matches

from app import data, fares, phonetic

FUZZY_THRESHOLD = 0.82     # how similar a word must sound to a stop name (0..1)
FUZZY_MIN_KEY = 6          # sound keys shorter than this must match EXACTLY
ON_ROUTE_BONUS = 0.08      # prefer stops on the bus's own route over look-alikes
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


def fix_mishearings(heard):
    """'wonderful narsingi' -> 'one full narsingi'; 'twofull' -> 'two full'; 'fool' -> 'full'.
    Only whole words/phrases from data.SPEECH_FIXES - never touches stop names."""
    words = []
    for w in heard.split():
        w = data.TICKET_SOUNDALIKES.get(w, w)
        for t in data.GLUED_TICKET_WORDS:            # "twofull" -> "two full"
            if w.endswith(t) and w[: -len(t)] in NUMBERS:
                w = w[: -len(t)] + " " + data.TICKET_SOUNDALIKES.get(t, t)
                break
        words.append(w)
    text = " " + " ".join(words) + " "
    for wrong, right in sorted(SPEECH_FIXES.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(" " + wrong + " ", " " + right + " ")
    return " ".join(text.split())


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
SPEECH_FIXES = {normalize(k): normalize(v) for k, v in data.SPEECH_FIXES.items()}
HOMOPHONES = {normalize(w): n for w, n in data.NUMBER_HOMOPHONES.items()}
TYPE_PHRASES = _phrase_table(data.TICKET_WORDS)
COMMAND_PHRASES = _phrase_table(data.COMMAND_WORDS)
FILLERS = {normalize(w) for w in data.FILLER_WORDS}
FROM_BEFORE = {normalize(w) for w in data.FROM_BEFORE}
FROM_AFTER = {normalize(w) for w in data.FROM_AFTER}
CORRECTIONS = {normalize(w) for w in data.CORRECTION_WORDS}
HALF_SOUNDALIKES = {normalize(w) for w in data.HALF_SOUNDALIKES}
LONGEST_TYPE_PHRASE = max(len(p) for p in TYPE_PHRASES)
SWITCH_LEAD = {normalize(w) for w in data.SWITCH_LEAD_WORDS}
ROUTE_TRIGGERS = {normalize(w) for w in data.ROUTE_WORDS}
SERVICE_TRIGGERS = {normalize(w) for w in data.SERVICE_TRIGGER_WORDS}
SWITCH_FILLERS = {normalize(w) for w in data.SWITCH_FILLERS}
SERVICE_PHRASES = _phrase_table(data.SERVICE_WORDS)
LOG_TRIGGERS = {normalize(w) for w in data.LOG_TRIGGER_WORDS}
LOG_KINDS = _phrase_table(data.LOG_KIND_WORDS)
MINUTE_WORDS = {normalize(w) for w in data.MINUTE_WORDS}
SEAT_TRIGGERS = {normalize(w) for w in data.SEAT_WORDS if " " not in w}
SEAT_JOINERS = {normalize(w) for w in data.SEAT_JOINERS}
SEAT_RE = re.compile(r"^([lu]?)(\d{1,2})$")


def extract_seats(heard):
    """'two full mysuru seats l3 and l4' -> ('two full mysuru', ['L3', 'L4']).
    Seat words are taken out BEFORE counting, so '3' in 'L3' is never a count."""
    words = heard.split()
    for i, w in enumerate(words):
        if w not in SEAT_TRIGGERS:
            continue
        seats, j = [], i + 1
        while j < len(words):
            w2 = words[j]
            m = SEAT_RE.match(w2)
            nxt = words[j + 1] if j + 1 < len(words) else ""
            if w2 in SEAT_JOINERS:
                j += 1
            elif m:
                seats.append(m.group(1).upper() + str(int(m.group(2))))
                j += 1
            elif w2 in ("l", "u", "lower", "upper") and (nxt.isdigit() or nxt in NUMBERS):
                n = int(nxt) if nxt.isdigit() else NUMBERS[nxt]
                seats.append(w2[0].upper() + str(n))
                j += 2
            elif w2 in NUMBERS:
                seats.append(str(NUMBERS[w2]))
                j += 1
            else:
                break
        if seats:
            return " ".join(words[:i] + words[j:]), seats
    return heard, []


def sound_key(words):
    """Sound key of a group of words in ANY script (see phonetic.py).
    'లంగర్ హౌస్', 'Langar House' and 'langer house' come out (nearly) equal."""
    return phonetic.key("".join(words))


def _build_stop_index():
    """exact:  'kot' -> {'koti'}            (sound key of every alias)
       fuzzy:  [("langarus", "langar_houz"), ...] only for keys of 6+ letters"""
    exact, fuzzy = {}, []
    for stop_id, (name, te, hi, extra) in data.STOPS.items():
        for alias in [name, te, hi] + extra:
            key = sound_key(normalize(alias).split())
            exact.setdefault(key, set()).add(stop_id)
            if len(key) >= FUZZY_MIN_KEY and (key, stop_id) not in fuzzy:
                fuzzy.append((key, stop_id))
    return exact, fuzzy


EXACT_STOPS, FUZZY_STOPS = _build_stop_index()
# Single ticket words by sound too, so "mahalaxmi"/"మహాలక్ష్మీ" spellings still count.
TYPE_KEYS = {sound_key(list(p)): t for p, t in TYPE_PHRASES.items()
             if len(p) == 1 and len(sound_key(list(p))) >= 5}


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
            if kind == "other":                           # ticket word, other spelling?
                for variant in word_variants(word):
                    if sound_key([variant]) in TYPE_KEYS:
                        kind, value = "type", TYPE_KEYS[sound_key([variant])]
                        break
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
    """{stop_id: score} for a group of 1-4 words, compared by SOUND KEY."""
    forms = {sound_key(words)}
    for variant in word_variants(words[-1]):              # "సన్ సిటీకి" -> "సన్ సిటీ"
        forms.add(sound_key(words[:-1] + [variant]))
    scores = {}
    for form in forms:
        for stop_id in EXACT_STOPS.get(form, ()):
            scores[stop_id] = 1.0
        if len(form) >= FUZZY_MIN_KEY:
            for alias, stop_id in FUZZY_STOPS:
                if scores.get(stop_id, 0) < 1.0:
                    s = _similarity(form, alias)
                    if s >= FUZZY_THRESHOLD and s > scores.get(stop_id, 0):
                        scores[stop_id] = s
    return scores


def find_stops(items, on_route=frozenset()):
    """Returns a list (in spoken order) of matches:
       {"stop": id, "score", "start", "end", "rivals": [ids that scored about the same]}
    Only "other" words are searched; numbers, ticket words and fillers split
    the sentence into runs, so "Koti to Sun City" gives runs [koti] [sun city].
    Stops on the bus's own route get a small bonus, so a near-match on the
    route beats a look-alike elsewhere; an EXACT off-route name still wins
    (and is then reported as "not on this route")."""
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
                    rank = score + (ON_ROUTE_BONUS if stop_id in on_route else 0)
                    candidates.append({"stop": stop_id, "score": score, "rank": rank,
                                       "start": run[a]["start"], "end": run[b - 1]["end"]})

    # Best rank first; for equal ranks the longer phrase wins.
    candidates.sort(key=lambda c: (-c["rank"], -(c["end"] - c["start"]), c["start"]))
    chosen = []
    for c in candidates:
        if any(_overlap(c, x) for x in chosen):
            continue
        same = [x for x in chosen if c["stop"] == x["stop"]]
        if same:                     # the same stop said twice: "from Koti to Koti"
            same[0]["repeated_at"] = c["start"]
            continue
        c["rivals"] = sorted({d["stop"] for d in candidates
                              if d["stop"] != c["stop"] and _overlap(c, d)
                              and d["rank"] >= c["rank"] - TIE_MARGIN
                              and d["end"] - d["start"] >= c["end"] - c["start"]})
        chosen.append(c)

    if not chosen and on_route:
        chosen = _route_fuzzy(runs, on_route)        # last resort: close match on THIS route
    best_two = sorted(chosen, key=lambda c: -c["rank"])[:2]
    return sorted(best_two, key=lambda c: c["start"])


ROUTE_FUZZY_CUTOFF = 0.72


def _route_fuzzy(runs, on_route):
    """No stop matched at all: compare each run of unknown words (1-3 words) with the
    sound keys of the stops on the bus's own route only (difflib, cutoff 0.72).
    'narsingy' -> Narsingi, 'shankerpaly' -> Shankarpally. Short keys
    (< FUZZY_MIN_KEY letters) are never fuzzy-matched, so 'sea it' cannot become CBIT."""
    keys = {}
    for key, ids in EXACT_STOPS.items():
        for sid in ids:
            if sid in on_route and len(key) >= FUZZY_MIN_KEY:
                keys.setdefault(key, sid)
    best = None
    for run in runs:
        for a in range(len(run)):
            for b in range(a + 1, min(a + 3, len(run)) + 1):
                k = sound_key([x["text"] for x in run[a:b]])
                if len(k) < FUZZY_MIN_KEY:
                    continue
                for m in get_close_matches(k, keys, n=1, cutoff=ROUTE_FUZZY_CUTOFF):
                    score = SequenceMatcher(None, k, m).ratio()
                    if best is None or score > best["score"]:
                        best = {"stop": keys[m], "score": score, "rank": score, "rivals": [],
                                "start": run[a]["start"], "end": run[b - 1]["end"]}
    return [best] if best else []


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
    stops = data.stop_ids(route)
    return {"id": stop_id, "name": data.stop_name(stop_id),
            "index": stops.index(stop_id) if stop_id in stops else None}


def _resolve_rivals(match, route, from_index):
    """If two stops sound alike, keep only those on this route and ahead of the
    bus. Returns (stop_id, None) when one is left, or (None, options) to ask."""
    if not match["rivals"]:
        return match["stop"], None
    group = [match["stop"]] + match["rivals"]
    stops = data.stop_ids(route)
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


# ---------------------------------------------------------------------------
# 4b. Control sentences: switch route / bus category, depot log
# ---------------------------------------------------------------------------
def _number_in(words):
    """'219' / 'r39' / 'two one nine' -> '219' / '39' / '219' (digits only)."""
    out = ""
    for w in words:
        digits = re.sub(r"\D", "", w)
        if digits:
            out += digits
        elif w in NUMBERS and NUMBERS[w] < 10:
            out += str(NUMBERS[w])
    return out


def _match_route(rest, route):
    """Route asked for by number ('219'), terminus ('Miryalaguda') or 'Pushpak'."""
    state = route["state"]
    mine = [r for r in data.ROUTES if r["state"] == state]
    number = _number_in(rest)
    found = []
    if number:
        found = [r for r in mine if re.sub(r"\D", "", r["id"].replace("-R", "")) == number
                 and re.match(r"^[R\d]", r["id"])]
    elif any(w in ("pushpak", "airport", "పుష్పక్", "पुष्पक") for w in rest):
        found = [r for r in mine if r["kind"] == "airport"]
    elif rest:
        ends = set()
        for m in find_stops([{"kind": "other", "text": w, "start": i, "end": i + 1}
                             for i, w in enumerate(rest)], on_route=frozenset()):
            ends.update([m["stop"]] + m["rivals"])
        found = [r for r in mine if r["stops"][-1][0] in ends]
    if route in found:                     # already on it (or its other direction)
        found = [route]
    forward = [r for r in found if not r["id"].endswith("-R")]
    found = forward or found                # "route 219" = the forward trip by default
    out = {"status": "command", "command": "route", "asked": " ".join(rest)}
    if len(found) == 1:
        out["route_id"] = found[0]["id"]
    elif found:
        out["options"] = [{"id": r["id"], "name": r["name"]} for r in found]
    else:
        out["not_found"] = True
    return out


def _match_service(rest, route):
    """'Metro Express' -> metro_express (longest phrase wins)."""
    joined = tuple(rest)
    best = None
    for phrase, sid in SERVICE_PHRASES.items():
        n = len(phrase)
        for i in range(len(joined) - n + 1):
            if joined[i:i + n] == phrase:
                on = sid in route["services"]
                rank = (on, n)
                if best is None or rank > best[0]:
                    best = (rank, sid)
    out = {"status": "command", "command": "service", "asked": " ".join(rest)}
    if best is None:
        out["not_found"] = True
    else:
        sid = best[1]
        out["service"] = sid
        out["service_label"] = fares.SERVICES_BY_ID[sid]["label"]
        out["on_route"] = sid in route["services"]
    return out


def _depot_log(words, heard):
    """'log delay 10 minutes' -> {kind: delay, minutes: 10, note: ...}."""
    kind = "other"
    for size in (2, 1):
        for i in range(len(words) - size + 1):
            k = LOG_KINDS.get(tuple(words[i:i + size]))
            if k and kind == "other":
                kind = k
    minutes = None
    for i, w in enumerate(words):
        n = int(w) if w.isdigit() else NUMBERS.get(w)
        if n is not None and (kind == "delay" or (i + 1 < len(words) and words[i + 1] in MINUTE_WORDS)):
            minutes = min(int(n), 600)
            break
    return {"status": "command", "command": "log",
            "log": {"kind": kind, "minutes": minutes, "note": heard[:200]}}


def control_command(heard, route):
    """Sentences that control the app instead of issuing a ticket. None if not one."""
    words = heard.split()
    if not words:
        return None
    i = 1 if words[0] in SWITCH_LEAD and len(words) > 1 else 0
    if words[i] in ROUTE_TRIGGERS:
        rest = [w for w in words[i + 1:] if w not in SWITCH_FILLERS]
        return _match_route(rest, route)
    if words[i] in SERVICE_TRIGGERS or words[i:i + 2] == ["bus", "type"]:
        rest = [w for w in words[i + (2 if words[i] == "bus" else 1):] if w not in SWITCH_FILLERS]
        return _match_service(rest, route)
    first_kind = LOG_KINDS.get(tuple(words[:2])) or LOG_KINDS.get((words[0],))
    if (words[0] in LOG_TRIGGERS and len(words) > 1) or first_kind in ("delay", "breakdown"):
        return _depot_log(words, heard)
    return None


def parse_text(text, route_id=data.DEFAULT_ROUTE, current_index=0, pending_tickets=None,
               pending_stop=None, pending_count=None, default_type=None, service=None):
    heard = normalize(text)
    base = {"heard": heard}
    route = data.ROUTES_BY_ID.get(route_id)
    if route is None:
        return dict(base, status="invalid", reason="unknown_route", stop=None)
    stops = data.stop_ids(route)
    if not isinstance(current_index, int) or not 0 <= current_index < len(stops):
        current_index = 0
    control = control_command(heard, route)          # "switch route to 219", "log delay"
    if control is not None:
        return dict(base, **control)
    heard, seats = extract_seats(heard)               # "... seats L3 and L4"
    if seats:
        base["seats"] = seats
    if service is None:
        service = route["services"][0]              # nothing chosen yet: route's first category
    elif service not in route["services"]:          # never swap in another category's fare
        name = fares.SERVICES_BY_ID[service]["label"] if service in fares.SERVICES_BY_ID else str(service)
        return dict(base, status="invalid", reason="bad_order", stop=None,
                    detail="%s does not run on this route" % name)

    heard = fix_mishearings(heard)                    # "wonderful narsingi" -> "one full narsingi"
    words = heard.split()
    items = classify(words)
    for x in items:                          # "no" / "వద్దు" / "नहीं" inside an order
        if x["kind"] in ("other", "filler") and x["text"] in CORRECTIONS:
            x["kind"] = "correction"
    base["understood"] = [{"word": x["text"], "kind": x["kind"], "value": x["value"]}
                          for x in items]

    # Corrections: "one half, no, one full" -> only what follows the LAST
    # correction word counts (for tickets, and separately for the stop).
    ticket_items, stop_items = _apply_correction(items, frozenset(stops))

    # "two off CBIT": speech-to-text often writes "half" as "off". Never guess -
    # offer the two readings as buttons and let the conductor choose.
    unsure = _half_soundalike(ticket_items)
    if unsure is not None:
        num, word = unsure
        with_half = [("half" if i == word["start"] else w) for i, w in enumerate(words)]
        without = [w for i, w in enumerate(words) if i not in (num["start"], word["start"])]
        options = [" ".join(with_half)]
        rest = [x for x in ticket_items if x is not num and x is not word]
        if any(x["kind"] in ("num", "type") for x in rest):   # e.g. "one full one of CBIT"
            options.append(" ".join(without))
        return dict(base, status="low_confidence", reason="half_or_off", options=options)

    tickets, loose_count, implicit = bind_counts(ticket_items)
    matches = find_stops(stop_items, on_route=frozenset(stops))

    # Nothing about tickets or stops -> maybe it's a command ("OK", "cancel").
    if not tickets and loose_count is None and not matches:
        command = find_command(words)
        if command:
            return dict(base, status="command", command=command)
        return dict(base, status="not_understood")

    # Tickets we already know about (said now, or remembered from the last
    # question). Sent back with every "invalid" so the conductor only has to
    # repeat the STOP, never the whole order.
    known = tickets or _clean_tickets(pending_tickets)

    def invalid(reason, stop_id):
        return dict(base, status="invalid", reason=reason,
                    stop=data.stop_name(stop_id), tickets=known)

    # Which match is the boarding stop and which the destination?
    from_match, to_match = None, None
    if len(matches) == 2:
        first, second = matches
        if _has_from_marker(stop_items, second):
            from_match, to_match = second, first   # "CBIT ... Koti nunchi"
        else:
            from_match, to_match = first, second   # "Koti to Sun City"
    elif len(matches) == 1:
        to_match = matches[0]
        if "repeated_at" in to_match and (
                _has_from_marker(stop_items, to_match)
                or _has_from_marker(stop_items, dict(to_match, start=to_match["repeated_at"],
                                                     end=to_match["repeated_at"] + 1))):
            # Boarding stop = destination ("from Koti to Koti"): never a ticket.
            out = invalid("not_ahead", to_match["stop"])
            out["same_stop"] = True
            return out

    # Resolve sound-alike stops ("Uppal" -> Depot or X Road?).
    from_index = current_index
    if from_match:
        from_id, options = _resolve_rivals(from_match, route, -1)
        if options:
            return dict(base, status="ambiguous", options=options, tickets=known)
        if from_id not in stops:
            return invalid("not_on_route", from_id)
        from_index = stops.index(from_id)
        if from_index < current_index:
            return invalid("boarding_passed", from_id)

    to_index = None
    if to_match:
        to_id, options = _resolve_rivals(to_match, route, from_index)
        if options:
            return dict(base, status="ambiguous", options=options, tickets=known)
        if to_id not in stops:
            return invalid("not_on_route", to_id)
        to_index = stops.index(to_id)
    elif isinstance(pending_stop, int) and 0 <= pending_stop < len(stops) \
            and not (tickets and not set(tickets) & fares.JOURNEY_TYPES):
        to_index = pending_stop                      # answer to "Which ticket type?"

    if to_index is not None and to_index <= from_index:
        out = invalid("not_ahead", stops[to_index])
        out["same_stop"] = to_index == from_index    # destination = boarding stop
        return out

    # Fill in missing tickets from the follow-up state or the default type.
    if not tickets:
        pending = _clean_tickets(pending_tickets)
        if pending and loose_count is None:
            tickets = pending                         # answer to "Which stop?"
        elif default_type in data.TYPES_BY_ID:
            tickets = {default_type: loose_count or 1}  # e.g. smart-card tap
    elif implicit and isinstance(pending_count, int) and pending_count > 0:
        tickets = {t: pending_count for t in tickets}  # "three CBIT" ... "ladies"

    if tickets and to_index is None and not set(tickets) & fares.JOURNEY_TYPES:
        to_index = from_index           # T-24, upgrade, luggage, penalty: no destination needed
    if tickets and to_index is not None:
        try:
            order = fares.build_order(route_id, service, from_index, to_index, tickets)
        except ValueError as err:
            return dict(base, status="invalid", reason="bad_order", stop=None,
                        detail=str(err), tickets=known)
        return dict(base, status="ok", order=order)
    if tickets:
        return dict(base, status="need_stop", tickets=tickets)
    return dict(base, status="need_type", count=loose_count,
                stop=_stop_ref(route, stops[to_index]) if to_index is not None else None)


def _apply_correction(items, on_route):
    """Split the sentence at the last correction word. Tickets come from after it
    if any number/ticket word follows, otherwise from before; same for stops."""
    marks = [i for i, x in enumerate(items) if x["kind"] == "correction"]
    if not marks:
        return items, items
    before, after = items[:marks[-1]], items[marks[-1] + 1:]
    has_tickets = any(x["kind"] in ("num", "type") for x in after)
    ticket_items = after if has_tickets else before
    stop_items = after if find_stops(after, on_route) else before
    return ticket_items, stop_items


def _half_soundalike(items):
    """(number item, word item) when a number is followed by "off"/"of"/"aaf"."""
    for a, b in zip(items, items[1:]):
        if a["kind"] == "num" and b["kind"] in ("other", "filler") and b["text"] in HALF_SOUNDALIKES:
            return a, b
    return None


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
        "service": payload.get("service"),
    }
    results = [parse_text(a["text"], **kwargs) for a in alts]

    def answer(i):
        out = dict(results[i], used_alternative=i)
        out["alternatives_tried"] = len(alts)
        return out

    # A short command as the top guess ("OK", "cancel") is trusted as-is, and so
    # is a "half or off?" question: never let a lower guess silently decide it.
    if results[0]["status"] == "command" or results[0].get("reason") == "half_or_off":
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
