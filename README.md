# Prayaana Vaani · ప్రయాణ వాణి

Prayaana Vaani is a voice-first ticketing prototype for state bus conductors: the conductor
speaks one sentence in Telugu, Hindi, English or a mix — *"rendu Mahalakshmi oka full CBIT ki"* —
and gets a priced ticket with ₹0 free passes, a UPI QR or cash/card print, trip waybills and an
end-of-shift summary. It runs on Python's standard library and the browser's speech engine, so
it needs **no API keys, no paid services and no `.env` file**.

Built for the Scaler × Wispr Flow **"India Runs on Voice"** hackathon.

## Quick start (judges)

```bash
# Option 1 - Docker (recommended)
docker compose up --build
# then open http://localhost:3000 in Google Chrome

# Option 2 - Python 3.10+ (standard library only, nothing to install)
python -m app.server
# then open http://localhost:3000
```

**No API keys are required.** Allow microphone access in Chrome, hold the yellow mic (or the
Space bar) and speak. Three sample voice commands:

| State | Pick on screen | Say | Result |
|---|---|---|---|
| Telangana | City · 505 · at Mehdipatnam | *"Two Mahalakshmi, one full, CBIT"* | 2 × ₹0 Mahalakshmi + 1 full ticket, ₹30 |
| Karnataka | District · Mysuru → Majestic | *"two shakti one full Majestic"* | 2 × ₹0 Shakti + 1 full ticket, ₹197 |
| Andhra Pradesh | District · Guntur → Vijayawada | *"రెండు స్త్రీ శక్తి విజయవాడ"* | 2 × ₹0 Stree Shakti tickets |

No microphone? Settings → *Type instead of speaking* (the same sentences work), or open the
collapsed **Demo & Debug** drawer for one-tap samples.

> ⚠️ **Prototype.** Not connected to any TGSRTC, KSRTC or APSRTC system, MeeTicket or a card
> terminal. Fares are indicative, the card tap and pass check are simulated and no physical
> printer is used. See [Limitations](#limitations).

---

## Problem & impact

Full analysis with sources: **[PROJECT_SPEC.md](PROJECT_SPEC.md)**. The same summary is in the app
under the **Impact** button in the header. Labels: **[Reported]** = published figure,
**[Estimate]** = our estimate, **[Target]** = pilot goal, not yet measured.

**The problem.** Conductors issue every ticket on keypad machines in crowded, noisy, moving buses.
Under Telangana's **Mahalakshmi** scheme, women, girls and transgender persons travel free on
Palle Velugu, Express, City Ordinary and Metro Express buses — but every one of them still needs
a **₹0 zero ticket**, which the state uses to reimburse TGSRTC.

**Scale.**
- **55–62 lakh** daily passengers on **9,000+** TGSRTC buses [Reported].
- **~30–35 lakh** women travel free every day; **290+ crore** zero tickets issued so far [Reported].
- **800–1,500+** tickets per conductor shift on busy routes, 2,000+ in festival rushes [Estimate,
  not verified; the fleet-wide average works out to roughly 300–350 per shift].
- Replicable: Andhra Pradesh **Stree Shakti** and Karnataka **Shakti** run similar schemes [Reported].

**Cost of slow ticketing** (expected effects, not measured): uncollected short-hop fares in
crowded buses; unissued ₹0 tickets that are never reimbursed; longer dwell times that burn fuel
and delay trips.

**Why existing solutions fall short.** Keypad ETIMs need slow two-handed menu scrolling;
passenger QR/mobile apps leave out elderly, rural and non-smartphone riders; NCMC tap cards still
need the conductor to pick the destination stage. Prayaana Vaani: one spoken sentence, **card tap +
speak the stop**, and an automatic **UPI QR** for paid tickets.

**Success metrics — targets for a pilot, not yet measured:**

| Metric | Target |
|---|---|
| Ticket issuance time | **>30% faster** (~12–15 s keypad → ~3–4 s voice, both estimates) |
| First-try voice confirmation | **≥90%** across Telugu, Hindi, English and Tenglish |
| Conductor voice adoption | **≥70%** of tickets by voice (already shown as "By voice" in Today's Shift) |

Prayaana Vaani lets the conductor say the whole order in **Telugu, Hindi, English or a mix**
and turns it into a ticket preview that must be confirmed before anything is issued.

## Main features

- **One-sentence voice orders** in Telugu (te-IN), Hindi (hi-IN) and English (en-IN), including
  mixed Tenglish/Hinglish, in Latin, Telugu and Devanagari script.
  - Numbers in all three languages, digits, people-counting words (ఇద్దరు, ముగ్గురు) and
    English numbers written in Telugu/Hindi script (టూ, वन).
  - Ticket words: Mahalakshmi / ladies / లేడీస్ / महिला, senior, student, full ticket, and
    **Half Ticket (child)**: half / child / children / pillalu / పిల్లలు / హాఫ్ / baccha / बच्चे / हाफ.
  - Mixed orders keep each quantity: *"two full, one half, one Mahalakshmi, CBIT"*.
  - Corrections: *"one half, no, one full"* (also వద్దు / కాదు / नहीं) replaces, never adds.
  - "half" heard as "off" after a number is **never guessed**: the app asks "Did you mean Half Ticket?".
  - Number before or after the ticket word ("two Mahalakshmi" / "Mahalakshmi two").
- **Stop matching across scripts:** Telugu and Hindi speech is transliterated to Latin and
  compared by a "sound key", so కోఠి = कोठी = Koti = Kothi. Stops on the selected route are
  preferred; "not on this route" is reported only when no stop on the route matches.
- **Route checks:** the destination must be on the route and ahead of the bus; "from X to Y"
  sets a different boarding stop.
- **Confirmation before every ticket:** a receipt preview (from, destination, passenger lines,
  total) is issued only after tapping **Issue ticket** or saying **OK / సరే / ठीक है**.
- **UPI QR for paid tickets** (optional): after a paid ticket is issued, the receipt shows a QR
  built on the server from the server-calculated total and the configured UPI ID, plus
  **Cash Received** and **Payment Verified** buttons. ₹0 tickets show **₹0 FREE PASS** and no QR.
- **Transaction safety:** every ticket has a transaction id, so a double tap or a retried
  request never creates a second ticket; a ticket awaiting payment stays on screen, unchanged,
  while the conductor prepares the next one.
- **Follow-up questions** instead of starting over: "Which stop?", "Which ticket type?",
  "Which one?" (for similar stops such as Uppal X Road / Uppal Depot), and "Did you mean…?"
  when speech confidence is low.
- **Fare and eligibility safety:** free tickets only where a source supports it; unverified fares
  or eligibility block the ticket with a "needs verification" message; on Deluxe and above (or for
  unverified passes) the conductor can explicitly **Charge full fare**.
- **Sample routes in 3 states** (Telangana 5, Karnataka 3, Andhra Pradesh 3), each with its return trip,
  chosen with four equal dropdowns: State · Category · Service type · Route.
- **Trips and waybill:** `TRIP #n` counters, *End Trip · Start New* (return or same route),
  and an end-of-shift waybill with the cash / UPI / NCMC card / ₹0 split.
- **Deterministic fare rules per bus category** (see [Fares](#fares-and-eligibility)).
- **Cancel last ticket** within 30 seconds, **today's shift summary** (tickets by type, cash,
  method) — all computed from the saved tickets, not demo numbers.
- **Backups:** manual keypad, typed input, and a simulated smart-card tap.
- **Short spoken replies only in the chosen language** - never English, never another
  language's voice. Chrome on Windows has no Telugu or Kannada voice: there the reply is shown on
  screen only, with a one-time tip. Microsoft Edge (and Chrome on Android) have Telugu and Kannada
  voices and speak the replies.
- **UPI QR on every paid ticket.** Without a UPI ID it is a grey **DEMO QR** (plain text, not a
  payment link - nobody can be paid with it). Put your own UPI ID in `.env`
  (`UPI_VPA=yourname@okaxis`, `UPI_PAYEE_NAME=Your Name`) for a real, scannable UPI QR.
- **Pay by voice.** After a paid ticket is read back, the app asks "Cash, UPI or card?"
  ("నగదా, యూపీఐనా, కార్డా?"). Saying **cash / UPI / card** (నగదు / యూపీఐ / కార్డ్, नकद /
  यूपीआई / कार्ड, ನಗದು / ಯುಪಿಐ / ಕಾರ್ಡ್), or "OK UPI", prints the ticket and goes straight to
  that payment. "OK" alone on a paid ticket asks again and highlights the three pay buttons;
  on a ₹0 ticket "OK" prints it.
- **Waybill per trip:** the top of the waybill shows the current trip ("Trip #2: 14 tickets ·
  ₹420"); each trip of the shift is listed below with its own counts.
- **UPI payment detection is SIMULATED.** About 6 seconds after the UPI QR appears, the screen
  shows "✓ UPI payment received (SIMULATED)" and the ticket is saved as `PAID_UPI_SIMULATED` -
  kept apart from real payments in the waybill (`upi_simulated`). Real automatic detection needs a
  payment gateway (API keys and a webhook), which this prototype deliberately does not use; with a
  real UPI ID the conductor can still check the UPI app and tap *Payment Verified*. Tapping Cash
  or Card during the wait cancels the simulation.

## Technology stack

| Layer | Technology |
|---|---|
| Backend | Python 3 **standard library only** — `http.server`, `sqlite3`, `difflib`, `unicodedata` (no pip packages) |
| Database | SQLite (one file) |
| Frontend | Vanilla HTML, CSS and JavaScript (no frameworks) |
| Speech-to-text | Browser Web Speech API (`SpeechRecognition`) |
| Text-to-speech | Browser `speechSynthesis` |
| Fonts | Google Fonts: Plus Jakarta Sans, JetBrains Mono, Noto Sans Telugu, Noto Sans Devanagari |
| Packaging | Docker (`python:3.12-slim`) and Docker Compose |

No API keys, paid services or AI models are used by the app. All parsing, fares and eligibility
decisions are fixed, rule-based Python code.

## Project structure

```
prayana-vaani/
├── app/
│   ├── server.py      HTTP server: static files + JSON API, input validation, env config
│   ├── nlu.py         sentence -> order: normalise, classify words, pair counts, match stops,
│   │                  route checks, choose among up to 5 speech alternatives
│   ├── states.py      per-state config: name, transport corporation, free scheme coverage
│   ├── phonetic.py    Telugu/Kannada/Devanagari -> Latin transliteration and "sound keys"
│   ├── data.py        stops (English/Telugu/Hindi names), routes with km, ticket types, word lists
│   ├── fares.py       bus categories, fare rules, Mahalakshmi eligibility, build_order()
│   ├── store.py       SQLite storage: issue (idempotent), payments, recent, cancel last, summary
│   ├── payments.py    UPI settings check, upi:// link, payment states
│   ├── qr.py          QR Code generator (standard library only)
│   └── static/
│       ├── index.html  conductor screen: Home / Tickets / Summary / Settings tabs
│       ├── styles.css  mobile-first cream + yellow theme
│       ├── app.js      push-to-talk, follow-ups, receipt, print/cancel, keypad, card tap
│       └── flag-in.svg, flag-gb.svg   language flags (SVG; Windows can't show flag emoji)
├── tests/
│   ├── test_nlu.py    parser, stops, fares, follow-ups, alternatives, commands
│   ├── test_api.py    real HTTP server: parse -> issue -> summary, validation, cancel window
│   ├── test_fares.py  fare + eligibility matrix, blocked transactions never saved
│   ├── test_half_upi.py  Half Ticket, UPI link/QR, payment states, duplicate protection
│   ├── test_states.py Karnataka / Andhra Pradesh config, Shakti, Stree Shakti, no borrowed fares
│   ├── test_edge.py   Half Tickets in every input, the 9 routes, demo edge cases
│   ├── test_operations.py  voice route/service switch, depot log, seat occupancy
│   ├── test_conductor_ops.py categories, tier fares, T-24, upgrades, luggage/penalty, pay modes
│   ├── test_trips.py  End Trip / Start New, trip vs day-shift waybill, pass checks
│   ├── test_seats.py  seat / berth maps, seats by voice, seat conflicts, subsidy value
│   ├── test_voice_accuracy.py  Half on every bus, Student pass, 505/113M, fuzzy stops, Kannada
│   └── fixtures.py    test-only extra corridors for parser / fare-rule tests (never served)
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── README.md
└── PROJECT_SPEC.md   problem, impact, success metrics and sources
```

## Prerequisites

- **Python 3.10 or newer** (developed with 3.12/3.13) — for running locally and for tests.
- **Google Chrome** (desktop or Android) — for voice input. See [Browser support](#speech-languages-and-browser-support).
- **Internet connection** while speaking — Chrome's speech recognition runs on Google's servers.
- **Docker Desktop** (optional) — only for the Docker Compose method.

No `pip install` is needed.

## Run locally (Python)

```bash
git clone https://github.com/Aditi-Maddela/prayana-vaani.git
cd prayana-vaani
python -m app.server
```

Open **http://localhost:3000** in Chrome and allow the microphone.
Stop the server with `Ctrl+C`. The database is created at `data/prayana_vaani.db`.

Optional settings are read from environment variables (the app does **not** read `.env` files
by itself). Example in PowerShell:

```powershell
$env:PORT=3001; python -m app.server
```

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `3000` | Port to listen on |
| `HOST` | `0.0.0.0` | Address to listen on |
| `DB_PATH` | `data/prayana_vaani.db` | SQLite database file (folder is created automatically) |
| `CANCEL_WINDOW_SECONDS` | `30` | How long the last ticket can be cancelled |
| `QUIET` | `0` | `1` hides per-request log lines |
| `UPI_VPA` | *(empty)* | UPI ID that receives payments. Empty or invalid = "UPI unavailable", cash only |
| `UPI_PAYEE_NAME` | *(empty)* | Name shown in the passenger's UPI app (required with `UPI_VPA`) |
| `BUS_CAPACITY` | `50` | Seats (or berths) on a reservation bus, for the seat-occupancy pill |
| `HALF_FARE_CITY_ASSUMPTION` | `1` | `1` allows a **prototype** 50% half fare on city buses (no source); `0` blocks city Half Tickets |

### Setting up the UPI QR (optional)

There is **no default UPI ID** and the app never uses a TGSRTC merchant account. For a demo, use
a UPI ID **you own**, so any test payment reaches you:

```powershell
$env:UPI_VPA="yourname@okaxis"; $env:UPI_PAYEE_NAME="Prayaana Vaani Demo"; python -m app.server
```

With Docker Compose put the same two lines in a `.env` file next to `docker-compose.yml`.
The server prints `UPI QR: enabled for …` or `UPI QR: unavailable - … (cash only)` at start-up.

## Run with Docker Compose

```bash
docker compose up --build
```

Open **http://localhost:3000**. No `.env` file and no keys are needed.

- The container runs as a non-root user and has a health check on `/api/health`.
- Tickets are stored in the named volume `pv-data`, so they survive restarts.
- Stop with `Ctrl+C` or `docker compose down`. Delete the stored tickets with `docker compose down -v`.
- Optionally copy `.env.example` to `.env`; Compose reads `CANCEL_WINDOW_SECONDS`, `QUIET`,
  `UPI_VPA`, `UPI_PAYEE_NAME`, `HALF_FARE_CITY_ASSUMPTION` and `BUS_CAPACITY` from it.
  `PORT`, `HOST` and `DB_PATH` are fixed inside the image.
- The **UPI QR** appears only when `UPI_VPA` and `UPI_PAYEE_NAME` are set (there is no default
  merchant). Without them paid tickets offer Cash and NCMC Card, and the preview says
  "UPI not set up".

*Tested with Docker Engine 29.9 and Docker Compose v5.7 on Linux: the image builds, the app
answers on port 3000, the health check reports healthy and data persists across a restart.
Not yet tested on Docker Desktop for Windows/macOS.*

## Run the automated tests

```bash
python -m unittest discover -s tests -t .
```

310 tests (standard-library `unittest`): the parser in all three languages and scripts, stop
matching, fares and eligibility, Half Ticket words/fares/corrections, the UPI link and QR
encoder, payment states, duplicate protection (double tap, simultaneous requests, failed save),
route checks, follow-ups, speech alternatives, commands, the HTTP API, and the multi-state
configuration (Karnataka Shakti, Andhra Pradesh Stree Shakti), and demo edge cases (same
boarding and destination stop, unknown stop then a retry, free vs paid tickets, the cancel
window, shift totals without cancelled tickets, a key-free Docker start).

## How to use

1. Choose **State · Category · Service type · Route** at the top, and move to the
   **current stop** with the arrows.
2. **Hold** the mic button (or hold **Space**) and speak; or **tap once**, speak, and stop
   talking — it sends after ~1.6 s of silence (12 s maximum).
   Example: *"two Mahalakshmi one full CBIT"*, *"రెండు మహాలక్ష్మి ఒక ఫుల్ కోఠి"*,
   *"दो महालक्ष्मी एक फुल सीबीआईटी"*, *"Three full ticket Koti to Sun City"*.
3. Check the receipt, then say **"OK"** or tap **Cash · Print**, **UPI QR · Print**, **NCMC Card · Print** or **Print ₹0 Ticket**. Say **"no"** or tap **Discard** to drop it.
4. Say **"cancel last"** (రద్దు / रद्द) within 30 s to undo; say **"lekka"** / **"summary"** / **"हिसाब"**
   for today's totals.
5. The **⚙ Demo & Debug** drawer has the keypad, simulated card tap, typed input, sample
   sentences, recent tickets and the raw "what the app heard and understood" JSON.

## Speech languages and browser support

| Language | Recognition code |
|---|---|
| Telugu | `te-IN` |
| Hindi | `hi-IN` |
| English (India) | `en-IN` |

- **Google Chrome** is the supported browser. Microsoft Edge shows a banner recommending Chrome
  (its recognition is unreliable for Telugu/Hindi). Firefox has no `SpeechRecognition`; use the
  keypad or typed input there.
- The microphone only works on **`http://localhost`** or **HTTPS**. Opening the app from another
  device via `http://192.168.x.x` will not allow the mic.
- Chrome sends audio to **Google's speech service**, so voice input needs internet. No API key is
  involved, but audio does leave the device.
- The app asks for 5 alternatives; desktop Chrome usually returns only 1, so the "Did you
  mean…?" choice appears mostly on devices that return several.
- Spoken replies use whatever voices the device has; Windows often has no Telugu voice, so replies
  fall back to English.
- Error messages are shown for: microphone blocked, no microphone, no internet, page not on
  localhost/HTTPS, and unsupported browser.

## Fares and eligibility

All prices are computed on the server by fixed rules in `app/fares.py`; prices sent by the
browser are ignored. **Fares and eligibility are two separate checks**, and a rule is used only
when it has an identifiable source. Anything unverified is **blocked**, never guessed.

Sources:

- **[C2019] TSRTC fare-revision circular, effective 03.12.2019** — per-km rates, minimum fares,
  rounding, Palle Velugu 5-km stage table (Annexure A), city 2-km stage table up to 20 stages
  (Annexure B). Read as a copy reproduced at teachersbadi.in, not on a TGSRTC website.
- **[I2025] Hyderabad city "infrastructure fare", effective 06.10.2025** — news reports: +₹5 for
  stages 1–3 and +₹10 from stage 4 on City Ordinary and Metro Express.
- **[M2023] Mahalakshmi scheme coverage** — news reports (secondary sources), **not** an official
  circular: free on City Ordinary, Metro Express, Palle Velugu and Express.

### Fare rules (full ticket)

| Category | Rule used | Source | Tickets issued? |
|---|---|---|---|
| City Ordinary / Metro Express | City stage table + infrastructure fare (up to 20 stages) | C2019 + I2025 | Yes (beyond 20 stages: blocked) |
| Palle Velugu | 83 paise/km, 5-km stages, min ₹10 | C2019 | Yes |
| Express | 107 paise/km, round up to ₹5, min ₹15 | C2019 | Yes |
| Deluxe | 118 paise/km, round up to ₹5, min ₹20 | C2019 | Yes |
| Super Luxury | 136 paise/km, round up to ₹5, min ₹25 | C2019 | Yes |
| Rajadhani (AC) | 166 paise/km, round up to ₹10, min ₹35 | C2019 | Yes |
| E-Express, E-Deluxe, E-Super Luxury, Lahari AC, Lahari Non-AC | **No sourced fare** | — | **No — "fare needs verification"** |

All issued fares are **indicative prototype fares**, not guaranteed current official TGSRTC fares:
toll, passenger cess, GST on AC buses and the 2022 diesel cess are not included, and distances
between stops are approximate. Each receipt shows its fare basis.

### Passenger eligibility

| Passenger | Rule | Source |
|---|---|---|
| Full ticket | Pays the category fare | C2019 |
| Mahalakshmi on City Ordinary, Metro Express, Palle Velugu, Express | ₹0 | M2023 (news reports) |
| Mahalakshmi on Deluxe, Super Luxury, Rajadhani, E-Deluxe, E-Super Luxury, Lahari | Not covered → blocked; conductor may **Charge full fare** where that fare is sourced | M2023 (scheme scope) |
| Mahalakshmi on E-Express | **Unverified** → blocked | — |
| Senior Pass, Student Pass | **Unverified on every category** → never issued free; conductor may **Charge full fare** | — |
| Half Ticket (child) | Always pays a child fare (never free); age/height rules are **not** in our sources, so the conductor decides who is a child | C2019 (fare only) |

### Half Ticket (child) fare

| Category | Rule used | Source |
|---|---|---|
| Palle Velugu | 50% of full fare, rounded up to ₹1, min ₹10 (matches the Annexure A child column) | C2019 |
| Express, Deluxe, Super Luxury | 50% of full fare, rounded up to ₹5 (e.g. ₹55 → ₹27.50 → **₹30**) | C2019 |
| Rajadhani (AC) | 75% of full fare, rounded up to ₹10 (the circular's AC child fare) | C2019 |
| Every other bus with a known full fare (City Ordinary, Metro Express, Metro Deluxe, Pushpak, Lahari AC, KSRTC Express, …) | **No published child rule found** → 50% of the full fare, rounded up to ₹5, shown on the ticket as **PROTOTYPE ASSUMPTION**. On by default; `HALF_FARE_CITY_ASSUMPTION=0` blocks these instead. Example: Pushpak JBS → Airport, 2 Full + 1 Half = ₹400 + ₹100 = **₹500** | — |
| Buses with no known full fare (e-Express, Lahari non-AC, most Karnataka / AP buses) | Nothing to take 50% of → blocked | — |

**Student pass** (Telangana): ₹0 on City Ordinary, Metro Express and Palle Velugu, where the
student bus pass is reported valid (Siasat; Telangana Today / Hans India). The ticket records the
full fare as govt subsidy. Elsewhere a student pass needs verification and the conductor may
charge full fare. Telangana's screen offers no Senior pass.

### Payments

| State | Meaning |
|---|---|
| `NOT_REQUIRED` | Total is ₹0 (shows **₹0 FREE PASS**, no QR, cannot be "paid") |
| `PENDING` | Paid ticket issued, QR shown, money not yet confirmed |
| `UPI_UNAVAILABLE` | Paid ticket issued, no valid UPI settings: collect cash |
| `PAID_CASH` | Conductor tapped **Cash Received** |
| `PAID_UPI` | Conductor checked their UPI app and tapped **Payment Verified** — a **manual** check, not a payment-gateway confirmation |

Showing or scanning the QR never marks a ticket as paid. The link is
`upi://pay?pa=<UPI_VPA>&pn=<UPI_PAYEE_NAME>&am=<total>.00&cu=INR&tn=Prayaana Vaani <ticket no.>`,
built on the server only; merchant details sent by the browser are ignored.

The server refuses to save any order that has a blocked line, and requires `service` on every
`POST /api/tickets` (no default category is ever chosen for you).

### Routes

| State | City | Rural | District | Intercity | Airport |
|---|---|---|---|---|---|
| Telangana (TGSRTC) | **505** Mehdipatnam ↔ Shankarpally (via Nanal Nagar, Langar Houz, Bapu Ghat, Taramati Baradari, Narsingi, Kokapet X Road, Gandipet X Road, Ocean Park, CBIT, Khanapur, Janwada X Road, Mokila); **113M** Uppal X Road ↔ Mehdipatnam (via Habsiguda, Tarnaka, RTC X Roads, Chikkadpally, Narayanguda, Lakdikapul, Masab Tank) | Nalgonda ↔ Miryalaguda; Ibrahimpatnam ↔ Hayathnagar (Palle Velugu) | Nalgonda ↔ MGBS (Palle Velugu, Express, e-Express, Deluxe, Super Luxury, Rajadhani) | MGBS ↔ Bhadrachalam (Lahari AC / non-AC sleeper, Rajadhani, Super Luxury) | Pushpak JBS ↔ RGIA Airport; Pushpak Miyapur ↔ RGIA Airport (via Allwyn X Road, JNTU, Kothaguda, Gachibowli) |
| Karnataka (KSRTC / BMTC) | 500D Silk Board ↔ Hebbal | — | Mysuru ↔ Majestic | Majestic ↔ Hubballi (Airavat) | — |
| Andhra Pradesh (APSRTC) | Benz Circle ↔ Gannavaram | — | Guntur ↔ Vijayawada | Vijayawada ↔ Visakhapatnam (Super Luxury) | — |

Pushpak sells zone tickets to and from the airport, so its routes list only boarding points that
have a reported zone fare, and the keypad offers only destinations with a fare.

**Only what this bus can issue is offered.** The keypad hides ticket types the selected bus
cannot take (no Mahalakshmi on Pushpak, Deluxe or Rajadhani; no Student pass where it is not
valid; no Full/Half where no fare is published, e.g. BMTC, where only ₹0 Shakti tickets are
offered). If a voice order contains such a ticket, the line shows **✕ Remove**: one tap drops it
and the rest of the ticket is re-priced and ready to print.

Every route runs both ways (*End Trip · Start New → Start Return Trip* flips it). Distances are
approximate. The 505 and 113M stop lists come from the team's field knowledge; no published
TGSRTC stop list was found for either, so check them against the depot's route card. The keypad's
**Non-Stop** mode offers only the terminus as a destination.

The top of Home has four equal dropdowns: **State · Category (City / Rural / District /
Intercity / Airport) · Service type · Route**, with a colour logo per category. The screen language
switch is **EN · తె · ಕ** (English, Telugu, Kannada); the voice follows it, and Hindi is in Settings.
Choosing Karnataka switches a Telugu screen to Kannada (and Telangana / AP back to Telugu). Telangana's Mahalakshmi ₹0
tiers on these routes are City Ordinary, Metro Express, Express and Palle Velugu; Metro Deluxe,
Metro Luxury AC, Pushpak, Deluxe, Super Luxury, Rajadhani and Lahari are paid. A ₹0 scheme
ticket is issued whenever the scheme's coverage is sourced, even on a bus with no sourced fare
(e.g. Karnataka's BMTC); its reimbursement value is then marked "not verified". Paid
tickets still need a sourced fare. Telangana's screen offers no Senior pass option.

### Voice accuracy

- The browser sends up to **5 speech alternatives** per sentence; the server picks the first that
  makes a valid ticket. Voice language follows the screen: `te-IN`, `kn-IN`, `hi-IN` or `en-IN`; if a
  regional voice is not installed the mic falls back to `en-IN` and says so.
- **Whole-phrase mishearings are fixed before parsing:** "wonderful Narsingi" → one full
  Narsingi, "one fool" → one full, "twofull" → two full, "free full" → three full,
  "hulf" → half (`data.SPEECH_FIXES`). "free" on its own is still the free scheme, and "boy" /
  "girl" still ask which ticket.
- A **350 ms grace** after releasing the mic keeps the last word (the stop). A breath or bang under 2
  letters gets *"Didn't catch that — hold & speak clearly"*. A soft beep (880 Hz on, 580 Hz off)
  tells the conductor when the mic is live.
- Stops: sound-alike keys in every script, then — only if nothing matched — a **fuzzy match against
  the stops of the active route** (`difflib`, cutoff 0.72, keys of 6+ letters, so "sea it" never
  becomes CBIT): *narsingy → Narsingi, shankerpaly → Shankarpally, chikadpaly → Chikkadpally*.
  "Shamshabad" alone is the town stop; "airport", "RGIA" or "Shamshabad airport" is the airport.
- Words: "to" before a ticket word is 2 (*"to full tickets"*), before a stop it is a preposition
  (*"two Mahalakshmi to CBIT"*); *mahalaxmi / mahalaksmi*, *off ticket* (= half ticket), *single /
  adult* (= full), *pass* (= student pass), and Kannada numbers, ticket words and endings
  (*ಎರಡು ಫುಲ್ ಮೈಸೂರಿಗೆ*).

### Noisy-bus keypad, seat map, subsidy and category icons

- **Noisy bus? Quick manual keypad** sits right under the mic: `−`/`+` steppers for Adult (Full),
  Child (Half), Mahalakshmi ₹0 and Student, a **Regular / Non-Stop** switch (Non-Stop offers only
  the terminus), a destination list and **Generate Ticket** — the same preview, UPI QR and
  payment buttons as a voice order. T-24, upgrade, luggage, excess and penalty are under *More*.
- **Seat map** appears only on reserved coaches (Super Luxury, Rajadhani, Airavat, APSRTC Super
  Luxury: 2+2 seats 1–40; Lahari sleepers: lower L1–L15 / upper U1–U15). Tap seats, or say
  *"two full Bhadrachalam seats 12 and 13"* / *"… seats L3 and L4"*. Seats print on the ticket, are
  saved, and show as occupied for the rest of that stretch of the trip; a taken seat is refused.
  The layouts are typical arrangements for the demo, not a depot's exact coach. To see the
  berths: District → MGBS → Bhadrachalam (sleeper) → Lahari AC Sleeper, then say *"two full
  Bhadrachalam berths L1 and U1"*.
- **Govt subsidy tracker:** each ₹0 scheme ticket records the full fare the state reimburses
  (when that fare is sourced). It shows on the ticket, in the trip waybill and in the shift total.
- **Category icons:** city skyline + bus, village tree + bus, highway coach, airplane + coach —
  next to the Category dropdown and in the header.

### Trips and the end-of-shift waybill

A shift is a series of one-way trips. **TRIP #n** and its counters (tickets, ₹ collected,
Mahalakshmi ₹0 tickets) sit under the current stop. **End Trip · Start New** (also offered when the
bus reaches the last stop) shows that trip's waybill — route, times, tickets, Mahalakshmi ₹0
count, cash / UPI / NCMC card, awaiting payment, cancelled, pass checks — with **Start Return Trip
(Reverse Route)** or **Start Same Route (Reset to 0)**. The new trip starts at Stop 1 with zero
tickets and zero on-board load; the day-shift waybill (Summary tab) keeps every trip.

**NCMC Card Tap** pre-selects the free-scheme ticket and opens the mic (no card is read).
**Scan MeeTicket QR** is a **simulation**: the app is not connected to MeeTicket; the conductor
checks the pass on the passenger's phone and logs *valid* or *invalid*.

### Bus tiers, ticket types and payment

Telangana's City services are City Ordinary, Metro Express, Metro Deluxe, Metro Luxury AC and
Pushpak (airport). e-Express does not run on the city routes, so it is not offered; e-Garuda runs
on none of the demo routes. Their rules stay in the engine and tests. Lahari AC uses the listed
Hyderabad ↔ Bhadrachalam fare (₹627, AbhiBus "from" price — a berth can cost more); Lahari non-AC
has no published fare, so its beds show but tickets are blocked.

| Tier | Fare used | Mahalakshmi |
|---|---|---|
| City Ordinary, Metro Express | 2019 circular city table + 2025 infra fare | ₹0 |
| Metro Deluxe | Reported km bands after the March 2026 cut: ≤2 km ₹15, ≤4 ₹25, ≤6 ₹30, ≤14 ₹40, ≤20 ₹45 (none beyond 20 km) | pays |
| Metro Luxury AC, e-Garuda | **No published fare found → blocked** | pays |
| Palle Velugu, Express / Deluxe | 2019 circular | ₹0 / pays |
| Pushpak | Reported day zone fares to the airport: Gachibowli, Kothaguda, Shilparamam ₹150; JBS, JNTU, Lingampally, Allwyn X Road ₹200; Miyapur X Road ₹250. From the airport: Shamshabad ₹200, JBS/JNTU/Miyapur/Lingampally ₹450 | pays |

**Ticket types** — two rows on Home (tap to add, or say them):

| Row | Ticket | Price |
|---|---|---|
| Journey | Adult (Full), Child (Half), Mahalakshmi ₹0, Senior, Student | stage / zone fare; Half = circular rule (city: prototype 50%); Senior/Student passes are not verified, so the conductor may charge full fare |
| Passes & add-ons | T-24 Non-AC | ₹150 on City Ordinary, Metro Express, Metro Deluxe (reported) |
| | T-24 AC | ₹160 on all city buses, not Pushpak (TGSRTC web page, may be outdated) |
| | Pass Upgrade (Combi) | ₹20 per journey: Palle Velugu pass on Express/e-Express, Express pass on Deluxe/e-Deluxe (reported, from 14 Nov 2026). The ₹10 figure some remember is an older student scheme |
| | Luggage / Parcel, Penalty | **No published rate found** — the conductor types the amount from the official chart / notice (₹1–5000) |
| | Excess Fare | Over-travel: the normal full fare for the extra stretch |

Passes, upgrades, luggage and penalties need no destination.

**Payment**: a paid preview shows **SCAN TO PAY ₹…** with a UPI QR built by the server from
`UPI_VPA` / `UPI_PAYEE_NAME` (there is no default merchant ID, and nothing is a TGSRTC account).
One-tap actions: **Cash · Print** (conductor has the cash), **UPI QR · Print** (ticket saved as
*awaiting payment* until the conductor taps *Payment Verified* in their UPI app), **Card Tap ·
Print** (paid on the bank's card machine; no card terminal is connected), or **Print ₹0 Ticket**.
The method (`cash` / `upi` / `card` / `free`) is stored per ticket, and Today's shift shows the
payment split.

### On-bus operations

| Feature | How it works |
|---|---|
| **EN \| తెలుగు switch** (globe, top bar) | Switches every screen label, button, ticket field and the shift summary between English and Telugu, and sets the voice language to match. Hindi voice is in Settings. Fare explanations from the server stay in English. |
| **Seat occupancy** (next to the stop number, **reservation buses only**) | Shown only on categories whose seats are booked in advance: Deluxe, Super Luxury, Rajadhani, Lahari sleepers (and the electric versions), KSRTC Rajahamsa/Airavat, APSRTC Ultra Deluxe/Super Luxury (`fares.RESERVATION_SERVICES`). Local and ordinary buses (City, Metro Express, Palle Velugu, Express, Pushpak) have no booked seats, so they show nothing. Seats taken = seats booked in advance (the conductor taps *booked* and types the count from the reservation chart) + tickets issued on the bus this trip for passengers still on board, out of `BUS_CAPACITY` → *Seats available* or *Full*. `GET /api/occupancy` exposes the same numbers; it is **not** connected to TGSRTC Gamyam or any booking system. |
| **Voice route / bus switch** | “switch route to 505”, “route MGBS”, “route 500D”, “service Metro Express”, “రూట్ 505”. Only the selected state's routes are searched. |
| **NCMC Card Tap** (under the mic) | One tap: pre-selects the free-scheme ticket and opens the mic, so the conductor only says the stop. On Chrome for Android with NFC it waits for a real tag (Web NFC); elsewhere it simulates the tap. The tag is **not** verified as a pass. |
| **Depot voice log** | Start a sentence with *log / report / depot / delay / breakdown* (or ఆలస్యం, देरी…): “log delay 10 minutes”, “report breakdown tyre puncture”. Saved with route and stop, listed under **Depot log** in Today's shift. |

### Badges and icons

All logos on screen are our own inline SVGs: a coloured shield per state (TG, KA, AP), a
scheme mark for the free-travel line, and bus-category icons (city, intercity, AC, electric,
sleeper, premium). They are not the transport corporations' official logos, and no image is
loaded from outside the app.

### Other states (sample corridors)

A **State** selector switches the screen between Telangana (default), Karnataka and Andhra
Pradesh. Everything that differs by state lives in one table, `app/states.py` (state name,
transport corporation, free-travel scheme and the bus categories it covers). Adding a state
means adding data there, its bus categories in `fares.SERVICES` and its routes in
`data.BASE_ROUTES`; no screen code changes. The ticket type id stays `mahalakshmi` in the API;
only its label changes per state.

| State | Corridors (sample) | Free scheme for women | Covered | Not covered |
|---|---|---|---|---|
| Telangana | 505 · 113M · Nalgonda → Miryalaguda · Ibrahimpatnam → Hayathnagar · Nalgonda → MGBS · MGBS → Bhadrachalam · Pushpak (JBS, Miyapur) | Mahalakshmi | City Ordinary, Metro Express, Express, Palle Velugu (and e-Express, not on these routes) | Metro Deluxe, Metro Luxury AC, Deluxe, Super Luxury |
| Karnataka | 500D · Mysuru → Majestic · Majestic → Hubballi | Shakti (from 11 Jun 2023) | BMTC Ordinary, KSRTC Express | BMTC Vajra, Rajahamsa, Airavat |
| Andhra Pradesh | Benz Circle → Gannavaram · Guntur → Vijayawada · Vijayawada → Visakhapatnam | Stree Shakti (from 15 Aug 2025) | City Ordinary, Metro Express, Palle Velugu, Express | Ultra Deluxe, Super Luxury |

Scheme coverage for Karnataka and Andhra Pradesh comes from **news reports**, not official
orders. **No per-km fare chart was found for either state**, so their fares are *not* computed
and never borrowed from Telangana's rates. The one exception is the reported KSRTC
Bengaluru → Mysuru fare of ₹197 after the 5 Nov 2026 revision (news report), which prices only
that stop pair. Every other PAID ticket there shows "fare needs verification" and cannot be
issued. ₹0 scheme tickets are issued (their coverage is sourced), with the reimbursement value
marked "not verified".
Stop distances are approximate.

## Limitations

- **No official TGSRTC integration.** The app is not connected to TGSRTC's ticketing machines,
  servers, pass database or reservation system. It stores tickets only in its own SQLite file.
- **Indicative fares only.** Base fares follow the 2019 circular (plus the 2025 city fare), but toll,
  passenger cess, GST on AC buses and the 2022 diesel-cess slabs are not included and current
  fares may differ. Mahalakshmi coverage is based on news reports. Do not use for real fare
  collection.
- **Approximate routes.** Stop lists and distances (km) come from public maps or the team's field
  knowledge, not official stage tables. Route numbers 505, 113M and 500D are used as the team knows
  them; the 505 and 113M stop lists were not found in a published TGSRTC list.
- **Simulated smart card.** "Tap smart card" only pre-selects a Mahalakshmi ticket; no card is
  read or verified.
- **No physical printer.** "Issue ticket" saves the ticket to the database and shows a ticket
  number; nothing is printed.
- **No real payment integration.** The UPI QR is a standard `upi://pay` link; the app cannot
  see whether money arrived. "Payment Verified" means the conductor checked their own UPI app.
  Only one paid ticket can await payment at a time (free tickets can still be issued meanwhile).
- **Eligibility is not verified.** The app applies category rules per bus type, but checking a
  passenger's ID, residency, age or pass is still the conductor's job.
- **Senior and Student pass rules are not verified**, so these passengers are never issued free
  tickets; the conductor can only charge full fare. E-bus and Lahari categories cannot issue
  tickets until a fare source is added.
- **Voice needs internet** and Chrome; recognition accuracy in a noisy bus has not been
  field-tested. Android Chrome has not been tested yet.
- **Single device, single conductor.** No login, no sync between devices.

## API (summary)

| Method & path | Purpose |
|---|---|
| `GET /api/health` | `{"ok": true}` |
| `GET /api/routes` | Routes, stops, ticket types, bus categories, fare note, cancel window |
| `POST /api/parse` | Understand `{text}` or `{alternatives:[{text,confidence}]}` for a route/stop |
| `POST /api/tickets` | Issue tickets (server re-prices and validates). Optional `txn_id` makes it idempotent, `amounts` prices luggage / penalty, `pay_mode` (`cash` / `upi` / `card`) records a one-tap payment; the response includes `payment` (state, amount, UPI link + QR) |
| `POST /api/tickets/payment` | `{batch_id, action: "cash" \| "upi_verified"}` — conductor confirms payment for one ticket |
| `GET /api/tickets` | Recent tickets |
| `POST /api/tickets/cancel-last` | Cancel the last ticket within the window |
| `GET /api/summary` | Today's totals by type and method; `cash` = fares issued, `payments` = cash received / UPI verified / pending |
| `POST /api/reset` | Delete all demo tickets (and the depot log) |
| `GET /api/occupancy?route_id=&service=&stop_index=&since=&reserved=` | Reservation buses: seats taken (booked + on-bus tickets), free, capacity, `seats_available` / `full`. Other buses: `{"tracked": false}` |
| `POST /api/alerts` | Depot log entry `{route_id, stop_index, kind: delay\|breakdown\|condition\|other, minutes?, note}` |
| `GET /api/alerts` | Today's depot log |
| `POST /api/price` | Price an order without saving it (`amounts` for luggage / penalty) |
| `GET /api/upi-preview?amount=&ref=` | "Scan to pay" QR for a draft (a non-payable demo QR when no UPI ID is set) |
| `GET /api/trips/current?route_id=` | The open trip (Trip #n) with its counters, and today's trips |
| `POST /api/trips/new` | `{route_id, reverse_route?}` — end the trip (snapshot saved) and start the next at Stop 1 |
| `GET /api/seats?route_id=&service=&stop_index=` | Seat / berth map and seats already taken on this trip (reserved coaches only) |
| `POST /api/passes/check` | `{route_id, stop_index, result: valid\|invalid}` — simulated MeeTicket pass check |

## AI assistance disclosure

I built Prayaana Vaani with the help of an AI coding assistant, **Claude Code**.

- **What I did:** I chose the problem and the idea of voice-first ticketing for conductors,
  and decided what the app must do: the routes I know (505, 113M, Nalgonda – Miryalaguda), the
  bus categories, the Mahalakshmi and Half Ticket rules, payments and the waybill. I tested
  every version on my own laptop, found the problems (misheard words, missing buttons, wrong
  categories, screens in the wrong language) and asked for them to be fixed.
- **What the AI assistant did:** it wrote most of the code, the automated tests and this
  documentation from my instructions, and searched for published fare and scheme sources.
  Every fare in the app comes from a source named in `app/fares.py`, not from the AI.
- **The app itself uses no AI model.** Speech is turned into text by the browser's speech
  recognition; understanding the sentence, pricing and eligibility are fixed rules written in
  Python, so the same sentence always gives the same ticket.
