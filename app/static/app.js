/* Prayaana Vaani - frontend (vanilla JS, no libraries).
 *
 *  1. state + settings (localStorage)     5. speech-to-text (push-to-talk)
 *  2. translations for spoken replies     6. understanding results (/api/parse)
 *  3. small helpers (api, speak)          7. receipt, print, cancel, summary
 *  4. route & stop card                   8. demo drawer + start-up checks
 */
"use strict";

/* ====================== 1. STATE ====================== */
const LANGS = {
  te: { code: "te-IN", name: "తెలుగు", flag: "flag-in.svg" },
  hi: { code: "hi-IN", name: "हिन्दी", flag: "flag-in.svg" },
  kn: { code: "kn-IN", name: "ಕನ್ನಡ", flag: "flag-in.svg" },
  en: { code: "en-IN", name: "English", flag: "flag-gb.svg" },
};
const TAP_THRESHOLD_MS = 300;   // shorter press = "tap once" mode
const SILENCE_MS = 1600;        // tap mode stops after this much silence
const FIRST_WORD_MS = 5000;     // ...but gives you 5 s to start speaking
const MAX_LISTEN_MS = 12000;    // never listen longer than 12 s

const state = {
  routes: [], types: [], services: [], fareNote: "", cancelWindow: 30,
  states: [], stateId: "TG",   // per-state config from /api/routes (TG, KA, AP, ...)
  uiLang: "te",       // screen language: "en" | "te" (the EN | తెలుగు switch)
  duty: "city",       // duty mode: city | district | intercity (picked once per trip)
  routeMode: "regular",  // keypad destinations: regular (every stop) | nonstop (terminus only)
  seats: { layout: null, taken: [], sel: [] },   // reserved coaches: seat / berth map
  upi: { available: false, reason: "" },
  trip: null,         // { route, since } - load bar counts tickets issued since "since"
  capacity: 50,
  routeId: "505", stopIndex: 0, service: null, lang: "te",
  receipt: null,      // { order, method, transcript, printed: {batch_id}|null, cancelled }
  pending: { tickets: null, stop: null, count: null },   // follow-up memory
  cardMode: false,
  radarHint: null,
  tab: "home",        // bottom navigation: home | tickets | summary | settings
  pay: null,          // saved paid ticket awaiting payment: { batch_id, payment, busy, msg }
  issuing: false,     // an "Issue ticket" request is in flight    // short-lived radar overlay: hearing / options / invalid / pending
  keypad: {},
};

function loadSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem("pv-settings") || "{}");
    if (LANGS[saved.lang]) state.lang = saved.lang;
    if (["en", "te", "kn"].includes(saved.uiLang)) state.uiLang = saved.uiLang;
    if (["city", "district", "intercity"].includes(saved.duty)) state.duty = saved.duty;
    if (saved.trip && typeof saved.trip.route === "string" && typeof saved.trip.since === "number") state.trip = saved.trip;
    if (typeof saved.routeId === "string") state.routeId = saved.routeId;
    if (Number.isInteger(saved.stopIndex)) state.stopIndex = saved.stopIndex;
    if (typeof saved.service === "string") state.service = saved.service;   // checked in renderRoute
  } catch (e) { /* private mode or blocked storage: just use defaults */ }
}
function saveSettings() {
  try {
    localStorage.setItem("pv-settings", JSON.stringify({
      lang: state.lang, uiLang: state.uiLang, trip: state.trip, duty: state.duty,
      routeId: state.routeId, stopIndex: state.stopIndex, service: state.service }));
  } catch (e) { /* ignore */ }
}

/* ====================== 2. TRANSLATIONS ====================== */
const T = {
  en: {
    ready: "{to}, {amount}. Say OK to print.", ready_pay: "{to}, {amount}. Cash, UPI or card?", ask_pay: "Cash, UPI or card?", free: "free", rupees: "{n} rupees",
    which_stop: "Which stop?", which_type: "Which ticket type?", which_one: "Which one?",
    did_you_mean: "Did you mean one of these?", printed: "Ticket saved.", discarded: "Discarded.",
    cancelled: "Last ticket cancelled.", cancel_late: "Too late to cancel.",
    nothing_cancel: "Nothing to cancel.", nothing_print: "Nothing to print.",
    not_on_route: "{stop} is not on this route.", not_ahead: "{stop} is not ahead of the bus.",
    same_stop: "The bus is at {stop} now - the destination must be a later stop.",
    boarding_passed: "The bus has already left {stop}.", not_understood: "Sorry, please say again.",
    no_speech: "Didn't catch that — hold & speak clearly.", upi_received: "UPI payment received.", voice_fallback: "{lang} voice is not installed in this browser - listening in English (India). Please say it again.", summary: "{n} tickets today, {cash} rupees cash.",
    card: "Card OK. Say the stop.", hold: "Hold or tap to speak", sub: "Space bar works too",
    listening: "Listening… Speak stop & passengers", thinking: "Understanding…",
    free_invalid: "{type} is not valid on {service}. Charge full fare?", say_stop: "Say the stop again.",
    needs_check: "Needs verification. Ticket not issued.",
    collect: "Collect {amount} rupees. Cash or UPI.", pay_first: "Finish the previous payment first.",
    half_or_off: "Did you mean Half Ticket?",
    route_switched: "Route {name}.", route_unknown: "Route {asked} is not in this app.",
    route_which: "Which route?", service_switched: "{service} bus.",
    service_unknown: "Which bus category?", service_not_here: "{service} does not run on this route.",
    logged: "Logged for the depot.", nfc: "Pass tapped. Say the stop.",
    tap_stop: "Tap again to stop", release_send: "Release to send",
  },
  te: {
    ready: "{to}, {amount}. ప్రింట్ కోసం సరే అనండి.", ready_pay: "{to}, {amount}. నగదా, యూపీఐనా, కార్డా?", ask_pay: "నగదా, యూపీఐనా, కార్డా?", free: "ఉచితం", rupees: "{n} రూపాయలు",
    which_stop: "ఏ స్టాప్?", which_type: "ఏ టికెట్?", which_one: "ఏది?",
    did_you_mean: "వీటిలో ఏది?", printed: "టికెట్ సేవ్ అయింది.", discarded: "తీసేశాం.",
    cancelled: "చివరి టికెట్ రద్దు అయింది.", cancel_late: "రద్దు సమయం అయిపోయింది.",
    nothing_cancel: "రద్దు చేయడానికి ఏమీ లేదు.", nothing_print: "ప్రింట్ చేయడానికి ఏమీ లేదు.",
    not_on_route: "{stop} ఈ రూట్‌లో లేదు.", not_ahead: "{stop} ముందు లేదు.",
    same_stop: "బస్ ఇప్పుడు {stop} లోనే ఉంది. తర్వాతి స్టాప్ చెప్పండి.",
    boarding_passed: "బస్సు {stop} దాటిపోయింది.", not_understood: "క్షమించండి, మళ్ళీ చెప్పండి.",
    no_speech: "వినిపించలేదు — నొక్కి పట్టి స్పష్టంగా చెప్పండి.", summary: "ఈరోజు {n} టికెట్లు, {cash} రూపాయలు.",
    card: "కార్డ్ సరే. స్టాప్ చెప్పండి.", hold: "నొక్కి మాట్లాడండి", sub: "నొక్కి పట్టండి లేదా ఒకసారి తాకండి · Space",
    listening: "వింటోంది… స్టాప్, ప్రయాణికులు చెప్పండి", thinking: "అర్థం చేసుకుంటోంది…",
    free_invalid: "{service} బస్సులో {type} చెల్లదు. ఫుల్ టికెట్ ఇవ్వాలా?", say_stop: "స్టాప్ మళ్ళీ చెప్పండి.",
    needs_check: "ధృవీకరణ అవసరం. టికెట్ ఇవ్వలేదు.",
    collect: "{amount} రూపాయలు తీసుకోండి. నగదు లేదా యూపీఐ.", pay_first: "ముందు గత టికెట్ డబ్బు తీసుకోండి.",
    half_or_off: "హాఫ్ టికెట్ అనా?",
    route_switched: "రూట్ {name}.", route_unknown: "రూట్ {asked} ఈ యాప్‌లో లేదు.",
    route_which: "ఏ రూట్?", service_switched: "{service} బస్సు.",
    service_unknown: "ఏ బస్ రకం?", service_not_here: "{service} ఈ రూట్‌లో నడవదు.",
    logged: "డిపో లాగ్‌లో నమోదు చేశాం.", nfc: "పాస్ తాకారు. స్టాప్ చెప్పండి.",
    tap_stop: "ఆపడానికి మళ్ళీ తాకండి", release_send: "పంపడానికి వదలండి",
    voice_fallback: "ఈ బ్రౌజర్ తెలుగు వినలేకపోయింది. దయచేసి మళ్ళీ చెప్పండి.", upi_received: "యూపీఐ చెల్లింపు అందింది.",
  },
  hi: {
    ready: "{to}, {amount}. प्रिंट के लिए ओके बोलिए.", ready_pay: "{to}, {amount}. नकद, यूपीआई या कार्ड?", ask_pay: "नकद, यूपीआई या कार्ड?", free: "मुफ्त", rupees: "{n} रुपये",
    which_stop: "कौन सा स्टॉप?", which_type: "कौन सा टिकट?", which_one: "कौन सा?",
    did_you_mean: "इनमें से कौन सा?", printed: "टिकट सेव हो गया.", discarded: "हटा दिया.",
    voice_fallback: "यह ब्राउज़र हिंदी नहीं सुन पाया. कृपया दोबारा बोलिए.", upi_received: "यूपीआई भुगतान मिल गया.",
    cancelled: "आखिरी टिकट रद्द हो गया.", cancel_late: "रद्द करने का समय खत्म.",
    nothing_cancel: "रद्द करने को कुछ नहीं.", nothing_print: "प्रिंट करने को कुछ नहीं.",
    not_on_route: "{stop} इस रूट पर नहीं है.", not_ahead: "{stop} आगे नहीं है.",
    same_stop: "बस अभी {stop} पर ही है. आगे का स्टॉप बोलिए.",
    boarding_passed: "बस {stop} से निकल चुकी है.", not_understood: "माफ़ कीजिए, फिर से बोलिए.",
    no_speech: "सुनाई नहीं दिया — दबाकर साफ़ बोलिए.", summary: "आज {n} टिकट, {cash} रुपये.",
    card: "कार्ड ठीक है. स्टॉप बोलिए.", hold: "दबाकर बोलिए", sub: "Hold or tap to speak · Space",
    listening: "सुन रहा है… स्टॉप और यात्री बोलिए", thinking: "समझ रहा है…",
    free_invalid: "{service} में {type} मान्य नहीं. फुल टिकट दें?", say_stop: "स्टॉप फिर से बोलिए.",
    needs_check: "सत्यापन ज़रूरी. टिकट जारी नहीं हुआ.",
    collect: "{amount} रुपये लीजिए. नकद या यूपीआई.", pay_first: "पहले पिछला भुगतान पूरा कीजिए.",
    half_or_off: "क्या हाफ टिकट?",
    route_switched: "रूट {name}.", route_unknown: "रूट {asked} इस ऐप में नहीं है.",
    route_which: "कौन सा रूट?", service_switched: "{service} बस.",
    service_unknown: "कौन सी बस?", service_not_here: "{service} इस रूट पर नहीं चलती.",
    logged: "डिपो लॉग में दर्ज.", nfc: "पास टैप हुआ. स्टॉप बोलिए.",
    tap_stop: "रोकने के लिए फिर टैप करें", release_send: "भेजने के लिए छोड़ें",
  },
};
T.kn = {
  voice_fallback: "ಈ ಬ್ರೌಸರ್ ಕನ್ನಡ ಕೇಳಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಹೇಳಿ.", upi_received: "ಯುಪಿಐ ಪಾವತಿ ಬಂದಿದೆ.",
  ready: "{to}, {amount}. ಮುದ್ರಿಸಲು ಸರಿ ಎನ್ನಿ.", ready_pay: "{to}, {amount}. ನಗದು, ಯುಪಿಐ ಅಥವಾ ಕಾರ್ಡ್?", ask_pay: "ನಗದು, ಯುಪಿಐ ಅಥವಾ ಕಾರ್ಡ್?", free: "ಉಚಿತ", rupees: "{n} ರೂಪಾಯಿ",
  which_stop: "ಯಾವ ನಿಲ್ದಾಣ?", which_type: "ಯಾವ ಟಿಕೆಟ್?", which_one: "ಯಾವುದು?",
  printed: "ಟಿಕೆಟ್ ಉಳಿಸಲಾಗಿದೆ.", discarded: "ತೆಗೆದುಹಾಕಲಾಗಿದೆ.", cancelled: "ಕೊನೆಯ ಟಿಕೆಟ್ ರದ್ದಾಗಿದೆ.",
  not_understood: "ಕ್ಷಮಿಸಿ, ಮತ್ತೆ ಹೇಳಿ.", no_speech: "ಕೇಳಿಸಲಿಲ್ಲ — ಒತ್ತಿ ಹಿಡಿದು ಸ್ಪಷ್ಟವಾಗಿ ಹೇಳಿ.",
  not_on_route: "{stop} ಈ ಮಾರ್ಗದಲ್ಲಿ ಇಲ್ಲ.", not_ahead: "{stop} ಮುಂದೆ ಇಲ್ಲ.",
  hold: "ಒತ್ತಿ ಮಾತನಾಡಿ", sub: "ಒತ್ತಿ ಹಿಡಿಯಿರಿ ಅಥವಾ ಒಮ್ಮೆ ತಟ್ಟಿ · Space",
  listening: "ಕೇಳುತ್ತಿದೆ… ನಿಲ್ದಾಣ, ಪ್ರಯಾಣಿಕರನ್ನು ಹೇಳಿ", thinking: "ಅರ್ಥಮಾಡಿಕೊಳ್ಳುತ್ತಿದೆ…",
  tap_stop: "ನಿಲ್ಲಿಸಲು ಮತ್ತೆ ತಟ್ಟಿ", release_send: "ಕಳುಹಿಸಲು ಬಿಡಿ", say_stop: "ನಿಲ್ದಾಣವನ್ನು ಮತ್ತೆ ಹೇಳಿ.",
  collect: "{amount} ರೂಪಾಯಿ ಪಡೆಯಿರಿ. ನಗದು ಅಥವಾ ಯುಪಿಐ.", card: "ಕಾರ್ಡ್ ಸರಿ. ನಿಲ್ದಾಣ ಹೇಳಿ.",
};
function t(key, vars = {}, lang = state.lang) {
  let s = (T[lang] && T[lang][key]) || T.en[key] || key;
  for (const [k, v] of Object.entries(vars)) s = s.replace("{" + k + "}", v);
  return s;
}

/* ====================== 2b. SCREEN LANGUAGE (EN | తెలుగు) ======================
 * Every label on the screen comes from UI[state.uiLang]. Static labels carry
 * data-i18n="key" in index.html; labels built in JS call u("key").
 * Fare explanations and warnings come from the server and stay in English. */
const UI = {
  en: {
    current_stop: "Current stop", state: "State", card_mode: "💳 Pass tapped (simulated)", cancel: "Cancel",
    receipt_empty: "Your ticket preview appears here", from: "From", destination: "Destination",
    charge_full: "Charge full fare instead", total: "Total", free_pass: "₹0 FREE PASS", ticket_no: "Ticket no.",
    discard: "Discard", issue: "Issue ticket", cancel_last: "Cancel last", cash_received: "Cash Received",
    payment_verified: "Payment Verified", pay_done: "Done · next passenger", recent_title: "Recent tickets",
    shift_title: "End-of-Shift Waybill", tickets: "Tickets", fares_issued: "Fares issued", by_voice: "By voice",
    shift_note: "Computed from tickets saved on this device today. Cancelled tickets are not counted.",
    depot_title: "Depot log", depot_hint: "Say “log delay 10 minutes” or “report breakdown tyre puncture”.",
    depot_empty: "No alerts logged today", settings_title: "Settings & demo", voice_lang_title: "Voice language",
    voice_lang_hint: "The EN | తెలుగు switch at the top sets both the screen and the voice. Choose Hindi here to speak Hindi.",
    card_title: "Smart card (simulated)", card_hint: "Pre-selects a free-scheme ticket. No real card is read. Then just say the stop.",
    card_btn: "💳 Simulate card tap", keypad_title: "Keypad (backup)", show_receipt: "Show receipt",
    typed_title: "Type instead of speaking", send: "Send", howto_title: "How to use",
    debug_title: "What the app heard and understood", fares_title: "Fares & reset",
    reset: "Delete all of today's demo tickets", passengers: "passengers", full_word: "full",
    load_note: "Seat status feed for reservation buses (prototype · not linked to Gamyam or any booking system)", new_trip: "New trip",
    nfc_btn: "NCMC Card Tap", seats_available: "Seats available", full: "Full", seats_word: "seats",
    duty_city: "City", duty_district: "District", duty_intercity: "Intercity ✈",
    category: "Category", service_type: "Service type", route: "Route",
    cat_city: "City", cat_rural: "Rural", cat_district: "District", cat_intercity: "Intercity",
    cat_airport: "Airport", voice_tip: "This computer has no voice for this language, so replies are shown on screen only. For spoken replies open the app in Microsoft Edge (it has Telugu and Kannada voices).",
    w_not_valid: "{type}: not valid on this bus", w_verify: "{type}: pass not accepted here",
    w_no_fare: "No fare for this stop - choose another stop", w_no_fare_bus: "No published fare on this bus",
    w_amount: "{type}: enter the amount", demo_qr: "DEMO QR - add your UPI ID (UPI_VPA in .env) to receive money",
    summary_retry: "Loading the waybill… (app server not reachable - retrying)", this_trip: "Trip #{n}: {tickets} tickets · {money}",
    sim_wait: "Waiting for UPI payment… {n}s (SIMULATED)", sim_done: "✓ UPI payment received (SIMULATED)",
    sim_note: "Simulated detection for the demo - real detection needs a payment gateway.", remove: "Remove", only_free: "Only ₹0 {scheme} tickets on this bus",
    opt_free: "{scheme} ₹0", opt_paid: "Paid", opt_nofare: "no fare source",
    end_trip: "End Trip · Start New", trip_return: "Start Return Trip (Reverse Route)",
    trip_same: "Start Same Route (Reset to 0)", trips_title: "Trips this shift",
    trip_dialog: "Trip #{n} waybill", trip_open: "open", trip_started: "Trip #{n} started: {from} → {to}",
    end_reached: "End of route reached — start return Trip #{n}?", start_return: "Start return Trip #{n}",
    trip_stats: "{tickets} 🎫 · ₹{money} · {mlx} ₹0", w_route: "Route", w_time: "Time",
    w_tickets: "Tickets issued", w_mlx: "{scheme} ₹0 tickets", w_cash: "Cash", w_upi: "UPI",
    w_card: "NCMC card", w_pending: "Awaiting payment", w_cancelled: "Cancelled", w_checks: "Pass checks",
    pass_btn: "Scan MeeTicket QR", pass_title: "MeeTicket pass check",
    pass_sim: "Simulation - this app is not connected to MeeTicket. Check the pass on the passenger's phone: name and photo, validity date, and that it covers this bus type.",
    pass_valid: "✓ Pass valid · no ticket", pass_invalid: "✗ Invalid / expired · issue ticket",
    pass_ok_prompt: "Pass check logged ({id}): valid - no ticket needed.",
    pass_bad_prompt: "Pass check logged ({id}): not valid - issue a ticket.",
    split_mlx: "{scheme} ₹0", no_trips: "No trips yet",
    duty_city_full: "City Services (Greater Hyderabad)", duty_district_full: "District Services",
    duty_intercity_full: "Intercity & Airport (Pushpak / Garuda)",
    quick_title: "Keypad", clear: "Clear", show_ticket: "Show ticket",
    no_dest: "Here · no destination (pass / luggage)", p_full: "Adult (Full)", p_half: "Child (Half)",
    p_free: "{scheme} ₹0", p_senior: "Senior", p_student: "Student", not_on_this_bus: "not valid on {service}",
    print_free: "Print ₹0 Ticket", cash_print: "Cash · Print", upi_print: "UPI QR · Print",
    card_print: "Card Tap · Print", card_paid: "Card paid", scan_to_pay: "SCAN TO PAY {amount}",
    scan_note: "Prototype payee: {name}. Scanning is not payment - check your UPI app.",
    upi_off: "UPI not set up ({reason}) - cash or card", amount_label: "Amount ₹", set: "Set",
    l_amount: "enter amount", paid_cash: "Paid · cash ✓", paid_card: "Paid · card ✓",
    split_cash: "cash", split_upi: "UPI", split_card: "NCMC card", split_free: "free tickets",
    pay_split: "Payment split",
    drawer_title: "Demo & Debug", samples_title: "Sample commands", fares_only: "Fares",
    mode_regular: "Regular", mode_nonstop: "Non-Stop", more_tickets: "More: T-24 · upgrade · luggage · excess · penalty",
    generate: "Generate Ticket", seatmap_title: "Seat map", seat_free: "Available", seat_sel: "Selected",
    seat_taken: "Occupied", seat_lower: "Lower deck", seat_upper: "Upper deck", seat_count: "{n} selected for {p} passenger(s)",
    seat_hint: "Tap seats, or say “… seats 12 and 13”.", seats_on_ticket: "Seats: {list}",
    berth_hint: "Tap berths, or say “… berths L3 and U3”.",
    seat_lost: "Already taken: {list}", subsidy_line: "Govt reimburses ₹{n} for the ₹0 tickets",
    w_subsidy: "Govt subsidy (₹0 tickets)", s_subsidy: "govt subsidy",
    booked: "{n} booked", booked_ask: "Seats booked in advance for this trip (from the reservation chart, 0-{max}):",
    seat_title: "{taken}/{cap} seats taken ({booked} booked + {onbus} tickets on the bus) · {free} free",
    stop: "Stop", stops: "stops", terminus: "TERMINUS", stage: "stage", stages: "stages",
    grp_city: "City Services", grp_district: "District Services", grp_airport: "Airport (Pushpak)",
    free_tag: "{scheme} free", all_pay: "All pay", no_fare: "No fare source", one_trip: "1 trip priced",
    check_tag: "{scheme}: check", free_for_women: "{scheme} · free for women",
    l_free: "free", l_not_valid: "not valid", l_verify: "verify eligibility", l_fare_unverified: "fare unverified",
    l_each: "{amount} each", proto_ticket: "{state} · {rtc} route · prototype ticket", ticketed: "✓ Ticketed",
    saved: "Saved ✓", cancelled_word: "Cancelled", r_ready: "ready", r_listening: "● listening",
    r_hearing: "● hearing", r_which: "which one?", r_check: "check", r_ticketed: "✓ ticketed", r_confirm: "confirm",
    b_say_ok: "say OK to print", b_say_pay: "say cash · UPI · card", b_hearing: "hearing", b_which_type: "which ticket type?",
    b_not_on_route: "not on this route", b_behind: "behind the bus", b_passed: "already passed", b_here: "bus is here",
    b_free_invalid: "free ticket not valid", b_fare: "fare needs verification", b_elig: "eligibility needs verification",
    b_cancelled: "cancelled", bus_here: "bus is here", passed: "passed",
    s_keypad: "keypad", s_cash: "cash received", s_upi: "UPI verified (manual)", s_pending: "payment pending",
    s_cancelled: "cancelled", s_alerts: "depot alerts", no_tickets: "No tickets yet", by_voice_m: "by voice",
    by_keypad_m: "keypad/typed", by_card_m: "card tap",
    k_delay: "Delay", k_breakdown: "Breakdown", k_condition: "Bus condition", k_other: "Note", min: "min",
    no_fare_prompt: "{service}: no published fare was found, so tickets cannot be issued on it yet. Pick another bus category.",
    state_prompt: "{name} · {rtc}. Free scheme for women: {scheme}.",
    terminus_prompt: "{stop} is the last stop. Tap ⇄ for the return trip.",
    keypad_error: "Keypad: add at least one passenger and a destination.",
    reset_confirm: "Delete all demo tickets?", reset_done: "All demo tickets deleted.",
    logged_prompt: "Logged for the depot: {what} at {stop} ({id}).",
    route_prompt: "Route switched: {name}", nfc_wait: "Hold the pass near the phone…",
    nfc_sim: "NFC is not available on this device - simulated pass tap.",
    howto: [
      "Set the route, bus category and current stop on Home - or say “switch route to 505” / “service Metro Express”.",
      "Hold the yellow mic (or tap once, or hold Space) and say passengers + stop: “two Mahalakshmi one full CBIT”.",
      "Check the receipt, then say “OK” / “సరే” / “ठीक है” or tap Issue ticket.",
      "Paid ticket: show the UPI QR (if set up) or take cash, then tap Cash Received or, after checking your UPI app, Payment Verified.",
      "Pass holder: tap NFC pass tap, then just say the stop.",
      "Say “cancel last” within 30 s to undo, “lekka” for today's summary, or “log delay 10 minutes” for the depot log.",
    ],
  },
  te: {
    current_stop: "ప్రస్తుత స్టాప్", state: "రాష్ట్రం", card_mode: "💳 పాస్ తాకారు (సిమ్యులేటెడ్)", cancel: "రద్దు",
    receipt_empty: "మీ టికెట్ ప్రివ్యూ ఇక్కడ కనిపిస్తుంది", from: "ఎక్కిన స్టాప్", destination: "గమ్యం",
    charge_full: "బదులుగా పూర్తి ఛార్జీ తీసుకోండి", total: "మొత్తం", free_pass: "₹0 ఉచిత పాస్", ticket_no: "టికెట్ నం.",
    discard: "తీసివేయి", issue: "టికెట్ ఇవ్వండి", cancel_last: "చివరిది రద్దు", cash_received: "నగదు అందింది",
    payment_verified: "చెల్లింపు సరిచూశాను", pay_done: "పూర్తి · తర్వాతి ప్రయాణికుడు", recent_title: "ఇటీవలి టికెట్లు",
    shift_title: "షిఫ్ట్ ముగింపు వేబిల్", tickets: "టికెట్లు", fares_issued: "ఇచ్చిన ఛార్జీలు", by_voice: "వాయిస్ ద్వారా",
    shift_note: "ఈ పరికరంలో ఈరోజు సేవ్ అయిన టికెట్ల నుండి లెక్కించాం. రద్దయిన టికెట్లు లెక్కలో లేవు.",
    depot_title: "డిపో లాగ్", depot_hint: "“లాగ్ డిలే 10 నిమిషాలు” లేదా “రిపోర్ట్ బ్రేక్‌డౌన్ టైర్ పంక్చర్” అని చెప్పండి.",
    depot_empty: "ఈరోజు ఏ అలర్ట్ నమోదు కాలేదు", settings_title: "సెట్టింగ్‌లు & డెమో", voice_lang_title: "వాయిస్ భాష",
    voice_lang_hint: "పైన ఉన్న EN | తెలుగు స్విచ్ స్క్రీన్ మరియు వాయిస్ రెండింటినీ మారుస్తుంది. హిందీలో మాట్లాడాలంటే ఇక్కడ హిందీ ఎంచుకోండి.",
    card_title: "స్మార్ట్ కార్డ్ (సిమ్యులేటెడ్)", card_hint: "ఉచిత పథకం టికెట్ ముందే ఎంచుకుంటుంది. నిజమైన కార్డ్ చదవదు. తర్వాత స్టాప్ చెప్పండి.",
    card_btn: "💳 కార్డ్ తాకినట్లు చూపించు", keypad_title: "కీప్యాడ్ (బ్యాకప్)", show_receipt: "రసీదు చూపించు",
    typed_title: "మాట్లాడే బదులు టైప్ చేయండి", send: "పంపు", howto_title: "ఎలా వాడాలి",
    debug_title: "యాప్ ఏమి విన్నది, ఏమి అర్థం చేసుకుంది", fares_title: "ఛార్జీలు & రీసెట్",
    reset: "ఈరోజు డెమో టికెట్లన్నీ తొలగించు", passengers: "ప్రయాణికులు", full_word: "నిండింది",
    load_note: "రిజర్వేషన్ బస్సుల సీట్ల సమాచారం (ప్రోటోటైప్ · గమ్యం లేదా బుకింగ్ వ్యవస్థతో అనుసంధానం లేదు)", new_trip: "కొత్త ట్రిప్",
    nfc_btn: "NCMC కార్డ్ ట్యాప్", seats_available: "సీట్లు ఉన్నాయి", full: "నిండింది", seats_word: "సీట్లు",
    duty_city: "సిటీ", duty_district: "జిల్లా", duty_intercity: "ఇంటర్‌సిటీ",
    category: "కేటగిరీ", service_type: "సర్వీస్ రకం", route: "రూట్",
    cat_city: "సిటీ", cat_rural: "గ్రామీణ", cat_district: "జిల్లా", cat_intercity: "ఇంటర్‌సిటీ",
    cat_airport: "ఎయిర్‌పోర్ట్", voice_tip: "ఈ కంప్యూటర్‌లో తెలుగు వాయిస్ లేదు - సమాధానాలు తెరపై మాత్రమే కనిపిస్తాయి. తెలుగులో వినాలంటే యాప్‌ను Microsoft Edgeలో తెరవండి.",
    w_not_valid: "{type}: ఈ బస్సులో చెల్లదు", w_verify: "{type}: ఈ బస్సులో పాస్ చెల్లదు",
    w_no_fare: "ఈ స్టాప్‌కు ఛార్జీ లేదు - వేరే స్టాప్ ఎంచుకోండి", w_no_fare_bus: "ఈ బస్సుకు ప్రచురించిన ఛార్జీ లేదు",
    w_amount: "{type}: మొత్తం నమోదు చేయండి", demo_qr: "డెమో QR - డబ్బు రావాలంటే .envలో మీ UPI ID (UPI_VPA) పెట్టండి",
    summary_retry: "వేబిల్ లోడ్ అవుతోంది… (సర్వర్ అందుబాటులో లేదు - మళ్ళీ ప్రయత్నిస్తోంది)", this_trip: "ట్రిప్ #{n}: {tickets} టికెట్లు · {money}",
    sim_wait: "UPI చెల్లింపు కోసం వేచి ఉంది… {n}s (సిమ్యులేటెడ్)", sim_done: "✓ UPI చెల్లింపు అందింది (సిమ్యులేటెడ్)",
    sim_note: "డెమో కోసం సిమ్యులేటెడ్ - నిజమైన గుర్తింపుకు పేమెంట్ గేట్‌వే కావాలి.", remove: "తీసివేయి", only_free: "ఈ బస్సులో {scheme} ₹0 టికెట్లు మాత్రమే",
    opt_free: "{scheme} ₹0", opt_paid: "చెల్లింపు", opt_nofare: "ఛార్జీ సమాచారం లేదు",
    end_trip: "ట్రిప్ ముగించు · కొత్తది", trip_return: "తిరుగు ట్రిప్ ప్రారంభించు (రూట్ రివర్స్)",
    trip_same: "అదే రూట్ ప్రారంభించు (0 నుండి)", trips_title: "ఈ షిఫ్ట్ ట్రిప్పులు",
    trip_dialog: "ట్రిప్ #{n} వేబిల్", trip_open: "కొనసాగుతోంది", trip_started: "ట్రిప్ #{n} ప్రారంభం: {from} → {to}",
    end_reached: "రూట్ చివరికి వచ్చాం — తిరుగు ట్రిప్ #{n} ప్రారంభించాలా?", start_return: "తిరుగు ట్రిప్ #{n} ప్రారంభించు",
    trip_stats: "{tickets} 🎫 · ₹{money} · {mlx} ₹0", w_route: "రూట్", w_time: "సమయం",
    w_tickets: "ఇచ్చిన టికెట్లు", w_mlx: "{scheme} ₹0 టికెట్లు", w_cash: "నగదు", w_upi: "UPI",
    w_card: "NCMC కార్డ్", w_pending: "చెల్లింపు బాకీ", w_cancelled: "రద్దు", w_checks: "పాస్ తనిఖీలు",
    pass_btn: "MeeTicket QR స్కాన్", pass_title: "MeeTicket పాస్ తనిఖీ",
    pass_sim: "సిమ్యులేషన్ - ఈ యాప్ MeeTicketకి అనుసంధానం కాలేదు. ప్రయాణికుడి ఫోన్‌లో పాస్ చూడండి: పేరు, ఫోటో, గడువు తేదీ, ఈ బస్ రకానికి చెల్లుతుందా.",
    pass_valid: "✓ పాస్ చెల్లుతుంది · టికెట్ అవసరం లేదు", pass_invalid: "✗ చెల్లదు / గడువు ముగిసింది · టికెట్ ఇవ్వండి",
    pass_ok_prompt: "పాస్ తనిఖీ నమోదు ({id}): చెల్లుతుంది - టికెట్ అవసరం లేదు.",
    pass_bad_prompt: "పాస్ తనిఖీ నమోదు ({id}): చెల్లదు - టికెట్ ఇవ్వండి.",
    split_mlx: "{scheme} ₹0", no_trips: "ఇంకా ట్రిప్పులు లేవు",
    duty_city_full: "సిటీ సర్వీసులు (గ్రేటర్ హైదరాబాద్)", duty_district_full: "జిల్లా సర్వీసులు",
    duty_intercity_full: "ఇంటర్‌సిటీ & ఎయిర్‌పోర్ట్ (పుష్పక్ / గరుడ)",
    quick_title: "కీప్యాడ్", clear: "తొలగించు", show_ticket: "టికెట్ చూపించు",
    no_dest: "ఇక్కడే · గమ్యం లేదు (పాస్ / లగేజీ)", p_full: "పెద్దలు (ఫుల్)", p_half: "పిల్లలు (హాఫ్)",
    p_free: "{scheme} ₹0", p_senior: "సీనియర్", p_student: "విద్యార్థి", not_on_this_bus: "{service}లో చెల్లదు",
    print_free: "₹0 టికెట్ ప్రింట్", cash_print: "నగదు · ప్రింట్", upi_print: "UPI QR · ప్రింట్",
    card_print: "కార్డ్ ట్యాప్ · ప్రింట్", card_paid: "కార్డ్ చెల్లింపు", scan_to_pay: "స్కాన్ చేసి {amount} చెల్లించండి",
    scan_note: "ప్రోటోటైప్ చెల్లింపుదారు: {name}. స్కాన్ చేయడం చెల్లింపు కాదు - మీ UPI యాప్‌లో సరిచూడండి.",
    upi_off: "UPI సెటప్ కాలేదు ({reason}) - నగదు లేదా కార్డ్", amount_label: "మొత్తం ₹", set: "సెట్",
    l_amount: "మొత్తం నమోదు చేయండి", paid_cash: "చెల్లించారు · నగదు ✓", paid_card: "చెల్లించారు · కార్డ్ ✓",
    split_cash: "నగదు", split_upi: "UPI", split_card: "కార్డ్", split_free: "ఉచిత టికెట్లు",
    pay_split: "చెల్లింపుల విభజన",
    drawer_title: "డెమో & డీబగ్", samples_title: "నమూనా ఆదేశాలు", fares_only: "ఛార్జీలు",
    mode_regular: "రెగ్యులర్", mode_nonstop: "నాన్-స్టాప్", more_tickets: "మరిన్ని: టీ-24 · అప్‌గ్రేడ్ · లగేజీ · అదనపు · జరిమానా",
    generate: "టికెట్ తయారు చేయి", seatmap_title: "సీట్ల పటం", seat_free: "ఖాళీ", seat_sel: "ఎంచుకున్నవి",
    seat_taken: "నిండినవి", seat_lower: "కింది బెర్త్‌లు", seat_upper: "పై బెర్త్‌లు", seat_count: "{p} ప్రయాణికులకు {n} ఎంచుకున్నారు",
    seat_hint: "సీట్లు తాకండి, లేదా “… సీట్లు 12 13” అని చెప్పండి.", seats_on_ticket: "సీట్లు: {list}",
    berth_hint: "బెర్త్‌లు తాకండి, లేదా “… బెర్త్ L3 U3” అని చెప్పండి.",
    seat_lost: "ఇప్పటికే బుక్: {list}", subsidy_line: "₹0 టికెట్లకు ప్రభుత్వం ₹{n} చెల్లిస్తుంది",
    w_subsidy: "ప్రభుత్వ సబ్సిడీ (₹0 టికెట్లు)", s_subsidy: "ప్రభుత్వ సబ్సిడీ",
    booked: "{n} బుక్", booked_ask: "ఈ ట్రిప్‌కు ముందుగా బుక్ అయిన సీట్లు (రిజర్వేషన్ చార్ట్ నుండి, 0-{max}):",
    seat_title: "{taken}/{cap} సీట్లు నిండాయి ({booked} బుక్ + బస్సులో {onbus} టికెట్లు) · {free} ఖాళీ",
    stop: "స్టాప్", stops: "స్టాప్‌లు", terminus: "చివరి స్టాప్", stage: "స్టేజ్", stages: "స్టేజ్‌లు",
    grp_city: "సిటీ సర్వీసులు", grp_district: "జిల్లా సర్వీసులు", grp_airport: "ఎయిర్‌పోర్ట్ (పుష్పక్)",
    free_tag: "{scheme} ఉచితం", all_pay: "అందరూ చెల్లించాలి", no_fare: "ఛార్జీ సమాచారం లేదు", one_trip: "1 ప్రయాణానికే ఛార్జీ",
    check_tag: "{scheme}: తనిఖీ", free_for_women: "{scheme} · మహిళలకు ఉచితం",
    l_free: "ఉచితం", l_not_valid: "చెల్లదు", l_verify: "అర్హత తనిఖీ", l_fare_unverified: "ఛార్జీ ధృవీకరించలేదు",
    l_each: "ఒక్కొక్కరికి {amount}", proto_ticket: "{state} · {rtc} రూట్ · ప్రోటోటైప్ టికెట్", ticketed: "✓ టికెట్ జారీ",
    saved: "సేవ్ అయింది ✓", cancelled_word: "రద్దయింది", r_ready: "సిద్ధం", r_listening: "● వింటోంది",
    r_hearing: "● వినిపిస్తోంది", r_which: "ఏది?", r_check: "తనిఖీ", r_ticketed: "✓ టికెట్ జారీ", r_confirm: "నిర్ధారించండి",
    b_say_ok: "ప్రింట్‌కు సరే అనండి", b_say_pay: "నగదు · యూపీఐ · కార్డ్ చెప్పండి", b_hearing: "వినిపిస్తోంది", b_which_type: "ఏ టికెట్?",
    b_not_on_route: "ఈ రూట్‌లో లేదు", b_behind: "బస్సు వెనుక ఉంది", b_passed: "దాటిపోయింది", b_here: "బస్సు ఇక్కడే ఉంది",
    b_free_invalid: "ఉచిత టికెట్ చెల్లదు", b_fare: "ఛార్జీ ధృవీకరించాలి", b_elig: "అర్హత ధృవీకరించాలి",
    b_cancelled: "రద్దయింది", bus_here: "బస్సు ఇక్కడ ఉంది", passed: "దాటింది",
    s_keypad: "కీప్యాడ్", s_cash: "నగదు అందింది", s_upi: "UPI (చేతితో సరిచూసినది)", s_pending: "చెల్లింపు బాకీ",
    s_cancelled: "రద్దు", s_alerts: "డిపో అలర్ట్‌లు", no_tickets: "ఇంకా టికెట్లు లేవు", by_voice_m: "వాయిస్",
    by_keypad_m: "కీప్యాడ్/టైప్", by_card_m: "కార్డ్",
    k_delay: "ఆలస్యం", k_breakdown: "బ్రేక్‌డౌన్", k_condition: "బస్సు స్థితి", k_other: "గమనిక", min: "ని.",
    no_fare_prompt: "{service}: ప్రచురించిన ఛార్జీ దొరకలేదు, కాబట్టి ఈ బస్సులో ఇంకా టికెట్ ఇవ్వలేం. వేరే బస్ రకం ఎంచుకోండి.",
    state_prompt: "{name} · {rtc}. మహిళలకు ఉచిత పథకం: {scheme}.",
    terminus_prompt: "{stop} చివరి స్టాప్. తిరుగు ప్రయాణం కోసం ⇄ నొక్కండి.",
    keypad_error: "కీప్యాడ్: కనీసం ఒక ప్రయాణికుడు, ఒక గమ్యం ఎంచుకోండి.",
    reset_confirm: "డెమో టికెట్లన్నీ తొలగించాలా?", reset_done: "డెమో టికెట్లన్నీ తొలగించాం.",
    logged_prompt: "డిపో లాగ్: {what}, {stop} వద్ద ({id}).",
    route_prompt: "రూట్ మార్చాం: {name}", nfc_wait: "పాస్‌ను ఫోన్ దగ్గర పెట్టండి…",
    nfc_sim: "ఈ పరికరంలో NFC లేదు - పాస్ తాకినట్లు చూపిస్తున్నాం.",
    howto: [
      "హోమ్‌లో రూట్, బస్ రకం, ప్రస్తుత స్టాప్ ఎంచుకోండి - లేదా “switch route to 505” / “service Metro Express” అని చెప్పండి.",
      "పసుపు మైక్ నొక్కి పట్టి (లేదా ఒకసారి తాకి, లేదా Space) ప్రయాణికులు + స్టాప్ చెప్పండి: “రెండు మహాలక్ష్మి ఒక ఫుల్ సిబిఐటి”.",
      "రసీదు చూసి “సరే” / “OK” అనండి లేదా టికెట్ ఇవ్వండి నొక్కండి.",
      "డబ్బు టికెట్: UPI QR చూపించండి లేదా నగదు తీసుకుని, నగదు అందింది / చెల్లింపు సరిచూశాను నొక్కండి.",
      "పాస్ ఉన్నవారికి: NFC పాస్ తాకండి నొక్కి, స్టాప్ మాత్రమే చెప్పండి.",
      "30 సెకన్లలో “క్యాన్సిల్” అంటే చివరి టికెట్ రద్దు, “లెక్క” అంటే ఈరోజు సారాంశం, “లాగ్ డిలే 10 నిమిషాలు” అంటే డిపో లాగ్.",
    ],
  },
};
UI.kn = {
  cancel: "ರದ್ದು", issue: "ಟಿಕೆಟ್ ನೀಡಿ", card_mode: "💳 ಪಾಸ್ ತಟ್ಟಲಾಗಿದೆ (ಸಿಮ್ಯುಲೇಟೆಡ್)",
  depot_title: "ಡಿಪೋ ಲಾಗ್", depot_empty: "ಇಂದು ಯಾವುದೇ ಎಚ್ಚರಿಕೆ ಇಲ್ಲ", voice_lang_title: "ಧ್ವನಿ ಭಾಷೆ",
  send: "ಕಳುಹಿಸಿ", passengers: "ಪ್ರಯಾಣಿಕರು", full_word: "ಭರ್ತಿ", new_trip: "ಹೊಸ ಟ್ರಿಪ್",
  trips_title: "ಈ ಶಿಫ್ಟ್‌ನ ಟ್ರಿಪ್‌ಗಳು", trip_open: "ನಡೆಯುತ್ತಿದೆ",
  trip_started: "ಟ್ರಿಪ್ #{n} ಆರಂಭ: {from} → {to}", end_reached: "ಮಾರ್ಗದ ಕೊನೆ ತಲುಪಿದೆ — ಹಿಂದಿರುಗುವ ಟ್ರಿಪ್ #{n} ಆರಂಭಿಸಬೇಕೆ?",
  start_return: "ಹಿಂದಿರುಗುವ ಟ್ರಿಪ್ #{n} ಆರಂಭಿಸಿ", w_route: "ಮಾರ್ಗ", w_time: "ಸಮಯ", w_tickets: "ನೀಡಿದ ಟಿಕೆಟ್‌ಗಳು",
  w_mlx: "{scheme} ₹0 ಟಿಕೆಟ್‌ಗಳು", w_cash: "ನಗದು", w_upi: "UPI", w_card: "NCMC ಕಾರ್ಡ್", w_pending: "ಪಾವತಿ ಬಾಕಿ",
  w_cancelled: "ರದ್ದು", w_checks: "ಪಾಸ್ ಪರಿಶೀಲನೆ", pass_title: "MeeTicket ಪಾಸ್ ಪರಿಶೀಲನೆ",
  pass_valid: "✓ ಪಾಸ್ ಮಾನ್ಯ · ಟಿಕೆಟ್ ಬೇಡ", pass_invalid: "✗ ಮಾನ್ಯವಿಲ್ಲ / ಅವಧಿ ಮುಗಿದಿದೆ · ಟಿಕೆಟ್ ನೀಡಿ",
  pass_ok_prompt: "ಪಾಸ್ ಪರಿಶೀಲನೆ ದಾಖಲು ({id}): ಮಾನ್ಯ - ಟಿಕೆಟ್ ಬೇಡ.", pass_bad_prompt: "ಪಾಸ್ ಪರಿಶೀಲನೆ ದಾಖಲು ({id}): ಮಾನ್ಯವಿಲ್ಲ - ಟಿಕೆಟ್ ನೀಡಿ.",
  no_trips: "ಇನ್ನೂ ಟ್ರಿಪ್‌ಗಳಿಲ್ಲ", show_ticket: "ಟಿಕೆಟ್ ತೋರಿಸಿ", not_on_this_bus: "{service} ನಲ್ಲಿ ಮಾನ್ಯವಿಲ್ಲ",
  card_paid: "ಕಾರ್ಡ್ ಪಾವತಿ", scan_to_pay: "ಸ್ಕ್ಯಾನ್ ಮಾಡಿ {amount} ಪಾವತಿಸಿ", amount_label: "ಮೊತ್ತ ₹", set: "ಸರಿ",
  upi_off: "UPI ಸಿದ್ಧವಿಲ್ಲ - ನಗದು ಅಥವಾ ಕಾರ್ಡ್", paid_cash: "ಪಾವತಿ · ನಗದು ✓", paid_card: "ಪಾವತಿ · ಕಾರ್ಡ್ ✓",
  split_cash: "ನಗದು", split_upi: "UPI", split_card: "ಕಾರ್ಡ್", split_free: "ಉಚಿತ ಟಿಕೆಟ್‌ಗಳು", pay_split: "ಪಾವತಿ ವಿಭಜನೆ",
  split_mlx: "{scheme} ₹0", seats_on_ticket: "ಆಸನಗಳು: {list}", seat_lost: "ಈಗಾಗಲೇ ಭರ್ತಿ: {list}",
  seat_count: "{p} ಪ್ರಯಾಣಿಕರಿಗೆ {n} ಆಯ್ಕೆ", seat_hint: "ಆಸನ ತಟ್ಟಿ, ಅಥವಾ “… ಸೀಟ್ 12 13” ಎನ್ನಿ.",
  berth_hint: "ಬರ್ತ್ ತಟ್ಟಿ, ಅಥವಾ “… ಬರ್ತ್ L3 U3” ಎನ್ನಿ.", w_subsidy: "ಸರ್ಕಾರಿ ಸಬ್ಸಿಡಿ (₹0 ಟಿಕೆಟ್‌ಗಳು)",
  s_subsidy: "ಸರ್ಕಾರಿ ಸಬ್ಸಿಡಿ", booked: "{n} ಬುಕ್", stage: "ಹಂತ", stages: "ಹಂತಗಳು",
  free_tag: "{scheme} ಉಚಿತ", all_pay: "ಎಲ್ಲರೂ ಪಾವತಿಸಬೇಕು", no_fare: "ದರ ಮಾಹಿತಿ ಇಲ್ಲ", one_trip: "1 ಪ್ರಯಾಣಕ್ಕೆ ಮಾತ್ರ ದರ",
  check_tag: "{scheme}: ಪರಿಶೀಲಿಸಿ", proto_ticket: "{state} · {rtc} ಮಾರ್ಗ · ಪ್ರೋಟೋಟೈಪ್ ಟಿಕೆಟ್", cancelled_word: "ರದ್ದಾಗಿದೆ",
  r_hearing: "● ಕೇಳಿಸುತ್ತಿದೆ", r_which: "ಯಾವುದು?", r_check: "ಪರಿಶೀಲಿಸಿ", r_ticketed: "✓ ಟಿಕೆಟ್ ನೀಡಲಾಗಿದೆ", r_confirm: "ದೃಢೀಕರಿಸಿ",
  b_say_ok: "ಮುದ್ರಿಸಲು ಸರಿ ಎನ್ನಿ", b_say_pay: "ನಗದು · ಯುಪಿಐ · ಕಾರ್ಡ್ ಹೇಳಿ", b_hearing: "ಕೇಳಿಸುತ್ತಿದೆ", b_which_type: "ಯಾವ ಟಿಕೆಟ್?", b_not_on_route: "ಈ ಮಾರ್ಗದಲ್ಲಿಲ್ಲ",
  b_behind: "ಬಸ್ಸಿನ ಹಿಂದೆ ಇದೆ", b_passed: "ಈಗಾಗಲೇ ದಾಟಿದೆ", b_here: "ಬಸ್ ಇಲ್ಲೇ ಇದೆ", b_free_invalid: "ಉಚಿತ ಟಿಕೆಟ್ ಮಾನ್ಯವಿಲ್ಲ",
  b_fare: "ದರವಿಲ್ಲ", b_elig: "ಅರ್ಹತೆ ಪರಿಶೀಲಿಸಿ", b_cancelled: "ರದ್ದಾಗಿದೆ",
  s_keypad: "ಕೀಪ್ಯಾಡ್", s_cash: "ನಗದು ಸಿಕ್ಕಿದೆ", s_upi: "UPI ಪರಿಶೀಲಿಸಲಾಗಿದೆ", s_pending: "ಪಾವತಿ ಬಾಕಿ", s_cancelled: "ರದ್ದು",
  s_alerts: "ಡಿಪೋ ಎಚ್ಚರಿಕೆಗಳು", no_tickets: "ಇನ್ನೂ ಟಿಕೆಟ್‌ಗಳಿಲ್ಲ", by_voice_m: "ಧ್ವನಿ", by_keypad_m: "ಕೀಪ್ಯಾಡ್/ಟೈಪ್", by_card_m: "ಕಾರ್ಡ್",
  k_delay: "ವಿಳಂಬ", k_breakdown: "ಕೆಟ್ಟುಹೋಗಿದೆ", k_condition: "ಬಸ್ ಸ್ಥಿತಿ", k_other: "ಟಿಪ್ಪಣಿ", min: "ನಿ.",
  no_fare_prompt: "{service}: ಪ್ರಕಟಿತ ದರವಿಲ್ಲ - ₹0 ಯೋಜನೆಯ ಟಿಕೆಟ್ ಮಾತ್ರ.", state_prompt: "{name} · {rtc}. ಮಹಿಳೆಯರಿಗೆ ಉಚಿತ: {scheme}.",
  terminus_prompt: "{stop} ಕೊನೆಯ ನಿಲ್ದಾಣ. ಹಿಂದಿರುಗಲು ⇄ ಒತ್ತಿ.", keypad_error: "ಕೀಪ್ಯಾಡ್: ಕನಿಷ್ಠ ಒಬ್ಬ ಪ್ರಯಾಣಿಕ ಮತ್ತು ಗಮ್ಯ ಆಯ್ಕೆಮಾಡಿ.",
  logged_prompt: "ಡಿಪೋ ಲಾಗ್: {what}, {stop} ({id}).", route_prompt: "ಮಾರ್ಗ ಬದಲಾಗಿದೆ: {name}",
  nfc_wait: "ಪಾಸ್ ಅನ್ನು ಫೋನ್ ಹತ್ತಿರ ಹಿಡಿಯಿರಿ…", nfc_sim: "ಈ ಸಾಧನದಲ್ಲಿ NFC ಇಲ್ಲ - ಪಾಸ್ ತಟ್ಟಿದಂತೆ ತೋರಿಸಲಾಗಿದೆ.",
  current_stop: "ಪ್ರಸ್ತುತ ನಿಲ್ದಾಣ", state: "ರಾಜ್ಯ", category: "ವರ್ಗ", service_type: "ಸೇವೆ ಪ್ರಕಾರ", route: "ಮಾರ್ಗ",
  cat_city: "ನಗರ", cat_rural: "ಗ್ರಾಮೀಣ", cat_district: "ಜಿಲ್ಲೆ", cat_intercity: "ಅಂತರನಗರ",
  cat_airport: "ವಿಮಾನ ನಿಲ್ದಾಣ", voice_tip: "ಈ ಕಂಪ್ಯೂಟರ್‌ನಲ್ಲಿ ಕನ್ನಡ ಧ್ವನಿ ಇಲ್ಲ - ಉತ್ತರಗಳು ಪರದೆಯ ಮೇಲೆ ಮಾತ್ರ. ಕನ್ನಡದಲ್ಲಿ ಕೇಳಲು Microsoft Edge ನಲ್ಲಿ ತೆರೆಯಿರಿ.",
  w_not_valid: "{type}: ಈ ಬಸ್ಸಿನಲ್ಲಿ ಮಾನ್ಯವಿಲ್ಲ", w_verify: "{type}: ಈ ಬಸ್ಸಿನಲ್ಲಿ ಪಾಸ್ ಮಾನ್ಯವಿಲ್ಲ",
  w_no_fare: "ಈ ನಿಲ್ದಾಣಕ್ಕೆ ದರವಿಲ್ಲ - ಬೇರೆ ನಿಲ್ದಾಣ ಆಯ್ಕೆಮಾಡಿ", w_no_fare_bus: "ಈ ಬಸ್ಸಿಗೆ ಪ್ರಕಟಿತ ದರವಿಲ್ಲ",
  w_amount: "{type}: ಮೊತ್ತ ನಮೂದಿಸಿ", demo_qr: "ಡೆಮೊ QR - ಹಣ ಪಡೆಯಲು .env ನಲ್ಲಿ ನಿಮ್ಮ UPI ID (UPI_VPA) ಹಾಕಿ",
  summary_retry: "ವೇಬಿಲ್ ಲೋಡ್ ಆಗುತ್ತಿದೆ… (ಸರ್ವರ್ ಸಿಗುತ್ತಿಲ್ಲ - ಮತ್ತೆ ಪ್ರಯತ್ನಿಸುತ್ತಿದೆ)", this_trip: "ಟ್ರಿಪ್ #{n}: {tickets} ಟಿಕೆಟ್‌ಗಳು · {money}",
  sim_wait: "UPI ಪಾವತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ… {n}s (ಸಿಮ್ಯುಲೇಟೆಡ್)", sim_done: "✓ UPI ಪಾವತಿ ಬಂದಿದೆ (ಸಿಮ್ಯುಲೇಟೆಡ್)",
  sim_note: "ಡೆಮೊಗಾಗಿ ಸಿಮ್ಯುಲೇಟೆಡ್ - ನಿಜವಾದ ಪತ್ತೆಗೆ ಪೇಮೆಂಟ್ ಗೇಟ್‌ವೇ ಬೇಕು.", remove: "ತೆಗೆದುಹಾಕಿ", only_free: "ಈ ಬಸ್ಸಿನಲ್ಲಿ {scheme} ₹0 ಟಿಕೆಟ್ ಮಾತ್ರ",
  l_not_valid: "ಮಾನ್ಯವಿಲ್ಲ", l_verify: "ಪಾಸ್ ಮಾನ್ಯವಿಲ್ಲ", l_fare_unverified: "ದರವಿಲ್ಲ", l_amount: "ಮೊತ್ತ ಬೇಕು",
  stop: "ನಿಲ್ದಾಣ", stops: "ನಿಲ್ದಾಣಗಳು", terminus: "ಕೊನೆಯ ನಿಲ್ದಾಣ", end_trip: "ಟ್ರಿಪ್ ಮುಗಿಸಿ · ಹೊಸದು",
  quick_title: "ಕೀಪ್ಯಾಡ್", mode_regular: "ಸಾಮಾನ್ಯ", mode_nonstop: "ನಾನ್-ಸ್ಟಾಪ್",
  generate: "ಟಿಕೆಟ್ ರಚಿಸಿ", clear: "ತೆರವು", p_full: "ವಯಸ್ಕರು (ಫುಲ್)", p_half: "ಮಕ್ಕಳು (ಹಾಫ್)",
  p_student: "ವಿದ್ಯಾರ್ಥಿ", p_senior: "ಹಿರಿಯ ನಾಗರಿಕ", p_free: "{scheme} ₹0",
  no_dest: "ಇಲ್ಲೇ · ಗಮ್ಯವಿಲ್ಲ (ಪಾಸ್ / ಲಗೇಜ್)", more_tickets: "ಇನ್ನಷ್ಟು: ಟಿ-24 · ಅಪ್‌ಗ್ರೇಡ್ · ಲಗೇಜ್ · ಹೆಚ್ಚುವರಿ · ದಂಡ",
  receipt_empty: "ಟಿಕೆಟ್ ಮುನ್ನೋಟ ಇಲ್ಲಿ ಕಾಣುತ್ತದೆ", from: "ಹತ್ತಿದ ನಿಲ್ದಾಣ", destination: "ಗಮ್ಯ", total: "ಒಟ್ಟು",
  free_pass: "₹0 ಉಚಿತ ಪಾಸ್", ticket_no: "ಟಿಕೆಟ್ ಸಂ.", discard: "ತೆಗೆದುಹಾಕಿ", print_free: "₹0 ಟಿಕೆಟ್ ಮುದ್ರಿಸಿ",
  cash_print: "ನಗದು · ಮುದ್ರಿಸಿ", upi_print: "UPI QR · ಮುದ್ರಿಸಿ", card_print: "ಕಾರ್ಡ್ ಟ್ಯಾಪ್ · ಮುದ್ರಿಸಿ",
  charge_full: "ಬದಲಿಗೆ ಪೂರ್ಣ ದರ ವಿಧಿಸಿ", cancel_last: "ಕೊನೆಯದು ರದ್ದು", cash_received: "ನಗದು ಸಿಕ್ಕಿತು",
  payment_verified: "ಪಾವತಿ ಪರಿಶೀಲಿಸಲಾಗಿದೆ", pay_done: "ಮುಗಿಯಿತು · ಮುಂದಿನ ಪ್ರಯಾಣಿಕ", saved: "ಉಳಿಸಲಾಗಿದೆ ✓",
  ticketed: "✓ ಟಿಕೆಟ್ ನೀಡಲಾಗಿದೆ", nfc_btn: "NCMC ಕಾರ್ಡ್ ಟ್ಯಾಪ್", pass_btn: "MeeTicket QR ಸ್ಕ್ಯಾನ್",
  seatmap_title: "ಆಸನ ನಕ್ಷೆ", seat_free: "ಖಾಲಿ", seat_sel: "ಆಯ್ಕೆ", seat_taken: "ಭರ್ತಿ",
  seat_lower: "ಕೆಳಗಿನ ಡೆಕ್", seat_upper: "ಮೇಲಿನ ಡೆಕ್", recent_title: "ಇತ್ತೀಚಿನ ಟಿಕೆಟ್‌ಗಳು",
  shift_title: "ಶಿಫ್ಟ್ ಅಂತ್ಯದ ವೇಬಿಲ್", tickets: "ಟಿಕೆಟ್‌ಗಳು", fares_issued: "ನೀಡಿದ ದರಗಳು", by_voice: "ಧ್ವನಿಯಿಂದ",
  settings_title: "ಸೆಟ್ಟಿಂಗ್‌ಗಳು & ಡೆಮೊ", opt_paid: "ಪಾವತಿ", opt_nofare: "ದರ ಮಾಹಿತಿ ಇಲ್ಲ", opt_free: "{scheme} ₹0",
  l_free: "ಉಚಿತ", l_each: "ತಲಾ {amount}", trip_return: "ಹಿಂದಿರುಗುವ ಟ್ರಿಪ್ ಆರಂಭಿಸಿ (ಮಾರ್ಗ ತಿರುಗಿಸಿ)",
  trip_same: "ಅದೇ ಮಾರ್ಗ ಆರಂಭಿಸಿ (0 ರಿಂದ)", trip_dialog: "ಟ್ರಿಪ್ #{n} ವೇಬಿಲ್", seats_word: "ಆಸನಗಳು",
  seats_available: "ಆಸನಗಳು ಲಭ್ಯ", full: "ಭರ್ತಿ", r_ready: "ಸಿದ್ಧ", r_listening: "● ಕೇಳುತ್ತಿದೆ",
  subsidy_line: "₹0 ಟಿಕೆಟ್‌ಗಳಿಗೆ ಸರ್ಕಾರ ₹{n} ಪಾವತಿಸುತ್ತದೆ", free_for_women: "{scheme} · ಮಹಿಳೆಯರಿಗೆ ಉಚಿತ",
  bus_here: "ಬಸ್ ಇಲ್ಲಿದೆ", passed: "ದಾಟಿದೆ",
};
function u(key, vars = {}) {
  let s = (UI[state.uiLang] && UI[state.uiLang][key]) || UI.en[key] || key;
  for (const [k, v] of Object.entries(vars)) s = s.replace("{" + k + "}", v);
  return s;
}
/** Re-label every static element marked data-i18n. */
function applyUi() {
  document.documentElement.lang = state.uiLang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = u(n.dataset.i18n); });
  document.querySelectorAll(".ui-lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.ui === state.uiLang)));
  document.body.classList.toggle("ui-te", state.uiLang === "te");
  document.body.classList.toggle("ui-kn", state.uiLang === "kn");
  $("howto").replaceChildren(...u("howto").map((x) => el("li", {}, x)));
}

/* ====================== 3. HELPERS ====================== */
const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...kids) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const kid of kids) node.append(kid);
  return node;
};
const rupees = (n) => "₹" + n;

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let res;
  try { res = await fetch(path, opts); }
  catch (e) { throw new Error("Can't reach the Prayaana Vaani server. Is it running?"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Server error " + res.status);
  return data;
}

function route() { return state.routes.find((r) => r.id === state.routeId) || state.routes[0]; }
/** The selected state's config: name, transport corporation, free scheme. */
function stateCfg(id = state.stateId) {
  return state.states.find((s) => s.id === id) || { id, name: id, rtc: "", scheme: { name: "Mahalakshmi", short: "MLX" } };
}
function stopAt(i) { return route().stops[i]; }
/** Stop name in the conductor's script (Telugu / Hindi), for display and speech. */
function localName(stop, lang = state.lang) {
  if (!stop) return "";
  return lang === "te" ? stop.te : lang === "hi" ? stop.hi : lang === "kn" ? (stop.kn || stop.te) : stop.name;
}
function typeInfo(id) {
  const info = state.types.find((x) => x.id === id) || { label: id };
  if (id !== "mahalakshmi") return info;
  const sch = stateCfg().scheme;     // same ticket type, the state's own scheme name
  return { ...info, label: sch.name, short: sch.short, te: sch.te || info.te, hi: sch.hi || info.hi };
}

function findVoice(voices, lang) {
  const code = LANGS[lang].code.toLowerCase();
  return voices.find((v) => v.lang.toLowerCase().replace("_", "-") === code) ||
         voices.find((v) => v.lang.toLowerCase().startsWith(lang));
}
/** Speak a short reply ONLY with a real voice of the chosen language - never English,
 *  never another language's voice. No Telugu / Kannada voice on this computer: the
 *  reply stays on screen (in that language) and a one-time tip says how to get one. */
function speak(key, vars = {}) {
  if (!("speechSynthesis" in window)) return;
  try {
    const voices = speechSynthesis.getVoices(), lang = state.lang;
    const voice = findVoice(voices, lang);
    if (!voice) {
      if (voices.length && !state.voiceTip) {
        state.voiceTip = true; showBanner(u("voice_tip"));
        setTimeout(() => { $("banner").hidden = true; }, 10000);
      }
      return;
    }
    const utter = new SpeechSynthesisUtterance(t(key, vars, lang));
    utter.lang = voice.lang;
    utter.voice = voice;
    utter.rate = 1.05;
    speechSynthesis.cancel();
    speechSynthesis.speak(utter);
  } catch (e) { /* speech output is a nice-to-have */ }
}

function setPrompt(text, kind = "") {
  $("promptText").textContent = text;
  $("prompt").className = "prompt" + (kind ? " " + kind : "");
}
function setChoices(list) {             // list of {label, onPick}
  const box = $("choices");
  box.replaceChildren(...list.map((c) =>
    el("button", { type: "button", class: "choice", onclick: c.onPick }, c.label)));
}
function showBanner(html) { const b = $("banner"); b.innerHTML = html; b.hidden = false; }
function debug(obj) { $("debug").textContent = JSON.stringify(obj, null, 2); }

/* ====================== 3b. OUR OWN BADGES (inline SVG, no external images) ====================== */
const CATEGORY_NAME = { city: "City bus", intercity: "Intercity bus", ac: "AC bus", electric: "Electric bus",
  sleeper: "Sleeper bus", premium: "Premium bus", airport: "Airport bus" };
/** Bus-category icon from the sprite in index.html. */
function svcIcon(name, cls = "svc-icon") {
  const n = document.createElementNS(SVGNS, "svg");
  n.setAttribute("class", cls); n.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(SVGNS, "use");
  u.setAttribute("href", "#i-" + (CATEGORY_NAME[name] || ["scheme", "ticket"].includes(name) || name.startsWith("cat-") ? name : "intercity"));
  n.append(u);
  return n;
}
/** State shield: our own badge in the state's colour with its code (TG, KA, AP). */
function stateBadge(sc) {
  const n = document.createElementNS(SVGNS, "svg");
  n.setAttribute("class", "state-shield" + (sc.color === "#F5C518" ? " light" : ""));
  n.setAttribute("viewBox", "0 0 30 34");
  n.setAttribute("role", "img");
  n.setAttribute("aria-label", `${sc.name} (${sc.rtc})`);
  const path = document.createElementNS(SVGNS, "path");
  path.setAttribute("d", "M15 1.5 27.5 6v10.5c0 7.6-5.4 13.2-12.5 16-7.1-2.8-12.5-8.4-12.5-16V6z");
  path.setAttribute("fill", sc.color || "#888");
  const text = document.createElementNS(SVGNS, "text");
  text.setAttribute("x", "15"); text.setAttribute("y", "20.5"); text.setAttribute("text-anchor", "middle");
  text.textContent = sc.id;
  n.append(path, text);
  return n;
}

/* ====================== 4. ROUTE & STOP CARD ====================== */
function service(id = state.service) { return state.services.find((s) => s.id === id) || { id, label: id }; }

function renderRoute() {
  const r = route();
  const lastI = r.stops.length - 1;
  state.stopIndex = Math.max(0, Math.min(state.stopIndex, lastI));   // can reach the terminus
  if (!r.services.includes(state.service))      // only buses that run here; prefer a sourced fare
    state.service = r.services.find((id) => service(id).fare_verified) || r.services[0];
  const stop = stopAt(state.stopIndex);
  if (r.state && r.state !== state.stateId) { state.stateId = r.state; renderRouteOptions(); }
  const sc = stateCfg();
  renderControls();
  $("hdrState").replaceChildren(stateBadge(sc), sc.rtc, svcIcon("cat-" + r.kind, "hdr-cat"));
  $("cardScheme").textContent = sc.scheme.name;
  $("stopName").textContent = stop.name;
  $("stopLocal").textContent = state.lang === "en" ? stop.te : localName(stop);
  $("stopCode").textContent = state.stopIndex === lastI
    ? `${u("stop").toUpperCase()} ${lastI + 1}/${lastI + 1} · ${u("terminus")}`
    : `${u("stop").toUpperCase()} ${state.stopIndex + 1}/${r.stops.length} · ${stop.km} km`;
  $("prevStop").disabled = state.stopIndex === 0;
  $("nextStop").disabled = state.stopIndex >= lastI;
  renderKeypad();
  renderRadar();
  refreshLoad();
  renderTripBar();
  loadSeats();
  saveSettings();
}
/** Scheme name in the screen language (Mahalakshmi / మహాలక్ష్మి). */
function schemeName(sc = stateCfg()) { return state.uiLang === "te" && sc.scheme.te ? sc.scheme.te : sc.scheme.name; }
function moveStop(step) {
  state.stopIndex += step;
  renderRoute();
  if (state.stopIndex === route().stops.length - 1) {     // end of route: offer the return trip
    const n = ((state.tripInfo && state.tripInfo.trip_no) || 1) + 1;
    setPrompt(u("end_reached", { n }), "ask");
    setChoices([{ label: u("start_return", { n }), onPick: openTripDialog }]);
  }
  const rc = state.receipt;
  if (rc && !rc.printed && rc.order.from_index < state.stopIndex) clearReceipt();
}
/* ---------- duty setup: State · Category · Service type · Route (equal dropdowns) ---------- */
const KINDS = ["city", "rural", "district", "intercity", "airport"];
function svcOption(id) {
  const svc = service(id), sc = stateCfg();
  const tag = svc.mahalakshmi === "free" ? u("opt_free", { scheme: schemeName(sc) })
    + (svc.fare_verified ? "" : " · " + u("opt_nofare"))
    : svc.fare_verified ? u("opt_paid") : u("opt_nofare");
  return el("option", { value: id }, `${svc.label} · ${tag}`);
}
function renderControls() {
  const r = route(), mine = state.routes.filter((x) => (x.state || "TG") === state.stateId);
  $("stateSelect").value = state.stateId;
  const kinds = KINDS.filter((k) => mine.some((x) => x.kind === k));
  // Options cannot hold SVG; the trailing \uFE0F asks for the colour emoji.
  const EMOJI = { city: "🏙\uFE0F", rural: "🌳", district: "🛣\uFE0F", intercity: "🚌", airport: "✈\uFE0F" };
  $("categorySelect").replaceChildren(...kinds.map((k) => el("option", { value: k }, `${EMOJI[k]}  ${u("cat_" + k)}`)));
  $("categorySelect").value = r.kind;
  $("catIcon").querySelector("use").setAttribute("href", "#i-cat-" + r.kind);
  $("serviceSelect").replaceChildren(...r.services.map(svcOption));
  $("serviceSelect").value = state.service;
  $("routeSelect").replaceChildren(...mine.filter((x) => x.kind === r.kind)
    .map((x) => el("option", { value: x.id }, x.name)));
  $("routeSelect").value = r.id;
}
const renderRouteOptions = () => { if (state.routes.length) renderControls(); };
function changeCategory(kind) {
  const first = state.routes.find((x) => (x.state || "TG") === state.stateId && x.kind === kind
    && !x.id.endsWith("-R"));
  if (first) changeRoute(first.id);
}

const STATE_LANG = { TG: "te", AP: "te", KA: "kn" };
function changeState(id) {
  const sc = stateCfg(id);
  state.stateId = sc.id;
  if (state.uiLang !== "en" && STATE_LANG[sc.id] && STATE_LANG[sc.id] !== state.uiLang) setUiLang(STATE_LANG[sc.id]);
  renderRouteOptions();
  renderKeypad();                              // scheme name on the keypad row
  const first = state.routes.find((r) => r.id === sc.default_route) || state.routes.find((r) => r.state === sc.id);
  if (first) changeRoute(first.id);
  setPrompt(u("state_prompt", { name: sc.name, rtc: sc.rtc, scheme: schemeName(sc) }));
}
function changeRoute(id, stopIndex = 0) {
  state.routeId = id; state.stopIndex = stopIndex; state.radarHint = null;
  clearPending(); clearReceipt(); renderRoute();
}
/** Return trip: same corridor, opposite direction; stay at the same physical stop. */
function reverseRoute() {
  const r = route(), here = stopAt(state.stopIndex).id;
  const back = state.routes.find((x) => x.id === r.reverse_id);
  if (!back) return;
  changeRoute(back.id, Math.max(0, back.stops.findIndex((s) => s.id === here)));
}
function changeService(service) {
  state.service = service; renderRoute();
  const svc = state.services.find((s) => s.id === service);
  if (svc && !svc.fare_verified)
    setPrompt(u("no_fare_prompt", { service: svc.label }), "ask");
  const rc = state.receipt;
  if (rc && !rc.printed) priceOrder(rc.order.from_index, rc.order.to_index, ticketsOf(rc.order), rc.method, rc.transcript, rc.amounts);
}

/* ====================== 5. SPEECH-TO-TEXT ====================== */
let session = null;      // the current listening session, or null
let pressing = false, pressStart = 0;

function speechSupport() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return { ok: false, msg: "This browser has no speech recognition. Please use Google Chrome, or the keypad in Demo & Debug." };
  if (!window.isSecureContext) return { ok: false, msg: "The microphone only works on http://localhost or an HTTPS address. Open the app at http://localhost:3000." };
  return { ok: true, SR };
}

function startListening(mode) {
  if (session) return;
  const sup = speechSupport();
  if (!sup.ok) { setPrompt(sup.msg, "error"); return; }
  try { speechSynthesis.cancel(); } catch (e) { /* ignore */ }

  const rec = new sup.SR();
  // Regional voice not installed in this browser? Fall back to Indian English once it fails.
  rec.lang = state.voiceFallback ? "en-IN" : LANGS[state.lang].code;
  rec.continuous = true;          // keep listening while the button is held
  rec.interimResults = true;      // live words inside the button
  rec.maxAlternatives = 5;        // up to 5 guesses, all sent to the server
  session = { rec, mode, finals: [], interim: "", error: null, done: false, heardAt: 0, timers: {} };

  rec.onresult = (e) => {
    const s = session; if (!s || s.rec !== rec) return;
    s.finals = []; s.interim = "";
    for (let i = 0; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) s.finals.push(Array.from(r, (a) => ({ text: a.transcript, confidence: a.confidence })));
      else s.interim += r[0].transcript;
    }
    s.heardAt = Date.now();
    const live = (s.finals.map((f) => f[0].text).join(" ") + " " + s.interim).trim();
    $("interim").textContent = live;
    radarHearing(live);
    if (s.mode === "tap") armSilenceTimer(SILENCE_MS);
  };
  rec.onerror = (e) => { if (session && session.rec === rec) session.error = e.error; };
  rec.onend = () => finishListening(rec);

  try { rec.start(); }
  catch (e) { session = null; setPrompt("Could not start the microphone: " + e.message, "error"); return; }

  session.timers.max = setTimeout(stopListening, MAX_LISTEN_MS);
  beep(880);                              // mic is on
  document.body.classList.add("recording");
  $("mic").classList.add("recording");
  $("mic").setAttribute("aria-pressed", "true");
  $("micLabel").textContent = t("listening");
  $("micSub").textContent = mode === "tap" ? t("tap_stop") : t("release_send");
  $("interim").textContent = "";
  state.radarHint = null;
  renderRadar();
}

function armSilenceTimer(ms) {
  if (!session) return;
  clearTimeout(session.timers.silence);
  session.timers.silence = setTimeout(stopListening, ms);
}

function stopListening() {
  if (!session || session.stopping) return;
  session.stopping = true;
  const rec = session.rec;
  try { rec.stop(); } catch (e) { /* already stopped */ }
  session.timers.safety = setTimeout(() => finishListening(rec), 1500);  // if onend never comes
}

/** Combine the result pieces into up to 5 whole-sentence alternatives. */
function buildAlternatives(s) {
  const pieces = s.finals.slice();
  if (s.interim.trim()) pieces.push([{ text: s.interim, confidence: null }]);
  if (!pieces.length) return [];
  const most = Math.max(...pieces.map((p) => p.length));
  const alts = [];
  for (let k = 0; k < Math.min(5, most); k++) {
    const text = pieces.map((p) => (p[k] || p[0]).text).join(" ").replace(/\s+/g, " ").trim();
    const confs = pieces.map((p) => (p[k] || p[0]).confidence).filter((c) => typeof c === "number" && c > 0);
    if (text && !alts.some((a) => a.text === text))
      alts.push({ text, confidence: k === 0 && confs.length ? Math.min(...confs) : (k === 0 ? null : 0) });
  }
  return alts;
}

function finishListening(rec) {
  const s = session;
  if (!s || s.rec !== rec || s.done) return;
  s.done = true;
  Object.values(s.timers).forEach(clearTimeout);
  session = null;
  beep(580);                              // mic is off
  document.body.classList.remove("recording");
  const mic = $("mic");
  mic.classList.remove("recording");
  mic.setAttribute("aria-pressed", "false");
  $("micLabel").textContent = t("hold");
  $("micSub").textContent = t("sub");
  $("interim").textContent = "";           // cleared after release

  const alts = buildAlternatives(s);
  if (!alts.length) {
    const errors = {
      "not-allowed": "Microphone is blocked. Click the 🔒 icon in the address bar → allow Microphone, then reload.",
      "service-not-allowed": "Microphone is blocked. Click the 🔒 icon in the address bar → allow Microphone, then reload.",
      "audio-capture": "No microphone found. Plug in or enable a microphone.",
      "network": "No internet. Chrome's speech recognition needs internet - use the keypad meanwhile.",
      "language-not-supported": "This browser can't recognise " + LANGS[state.lang].name + ". Try Chrome, or English.",
    };
    if (s.error === "language-not-supported" && state.lang !== "en" && !state.voiceFallback) {
      state.voiceFallback = true;
      setPrompt(t("voice_fallback", { lang: LANGS[state.lang].name }), "ask");
    } else if (s.error && errors[s.error]) setPrompt(errors[s.error], "error");
    else if (s.error !== "aborted") { setPrompt(t("no_speech"), "error"); }
    state.radarHint = null;
    renderRadar();
    return;
  }
  // A breath or a bang (under 2 letters) is not an order: say so politely instead of guessing.
  if (alts[0].text.replace(/\s/g, "").length < 2) {
    setPrompt(t("no_speech"), "ask");
    state.radarHint = null; renderRadar();
    return;
  }
  renderRadar();
  sendParse(alts, "voice");
}
/** Short, quiet beep (Web Audio) so the conductor knows by sound when the mic is on/off. */
let audioCtx = null;
function beep(freq) {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const o = audioCtx.createOscillator(), g = audioCtx.createGain(), now = audioCtx.currentTime;
    o.type = "sine"; o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, now);
    g.gain.exponentialRampToValueAtTime(0.08, now + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
    o.connect(g).connect(audioCtx.destination);
    o.start(now); o.stop(now + 0.13);
  } catch (e) { /* no audio: fine */ }
}

function onPressStart() {
  if (session) {                           // tapping while in tap mode = stop
    if (session.mode === "tap") stopListening();
    return;
  }
  pressing = true; pressStart = Date.now();
  startListening("hold");
}
function onPressEnd() {
  if (!pressing) return;
  pressing = false;
  if (!session) return;
  if (Date.now() - pressStart < TAP_THRESHOLD_MS) {     // quick tap: hands-free mode
    session.mode = "tap";
    $("micSub").textContent = t("tap_stop");
    armSilenceTimer(session.heardAt ? SILENCE_MS : FIRST_WORD_MS);
  } else {
    // 350 ms grace: releasing a touch early must not clip the last word (the stop!).
    const s = session;
    s.timers.release = setTimeout(() => { if (session === s) stopListening(); }, 350);
  }
}

function setupMic() {
  const mic = $("mic");
  mic.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    try { mic.setPointerCapture(e.pointerId); } catch (err) { /* not supported */ }
    onPressStart();
  });
  mic.addEventListener("pointerup", onPressEnd);
  mic.addEventListener("pointercancel", onPressEnd);
  mic.addEventListener("contextmenu", (e) => e.preventDefault());   // long-press menu on phones
  mic.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.repeat) { e.preventDefault(); onPressStart(); }
  });
  mic.addEventListener("keyup", (e) => { if (e.key === "Enter") { e.preventDefault(); onPressEnd(); } });

  const typing = (e) => e.target.closest("input, textarea, select, [contenteditable]");
  const dialogOpen = () => !!document.querySelector("dialog[open]");
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || typing(e) || state.tab !== "home" || dialogOpen()) return;
    e.preventDefault();
    if (!e.repeat) onPressStart();
  });
  document.addEventListener("keyup", (e) => {
    if (e.code !== "Space" || typing(e) || state.tab !== "home" || dialogOpen()) return;
    e.preventDefault();
    onPressEnd();
  });
}

/* ====================== 6. UNDERSTANDING ====================== */
let parseSeq = 0;

async function sendParse(alternatives, source) {
  const body = {
    alternatives: alternatives.slice(0, 5), route_id: state.routeId,
    current_index: state.stopIndex, service: state.service,
  };
  if (state.pending.tickets) body.pending_tickets = state.pending.tickets;
  if (state.pending.stop !== null) body.pending_stop = state.pending.stop;
  // A draft (not yet issued) keeps its destination, so "no, one full" corrects
  // the passengers instead of starting over. A new stop in the sentence wins.
  else if (state.receipt && !state.receipt.printed) body.pending_stop = state.receipt.order.to_index;
  if (state.pending.count) body.pending_count = state.pending.count;
  if (state.cardMode) body.default_type = "mahalakshmi";

  const seq = ++parseSeq;
  $("mic").classList.add("busy");
  setPrompt(t("thinking"));
  try {
    const res = await api("/api/parse", body);
    if (seq !== parseSeq) return;           // a newer request already answered
    debug({ sent: body, received: res });
    const used = res.used_alternative ?? 0;
    const heardText = (alternatives[used] || alternatives[0]).text;
    handleParse(res, heardText, source);
  } catch (e) {
    setPrompt(e.message, "error");
  } finally {
    $("mic").classList.remove("busy");
  }
}

function handleParse(res, heardText, source) {
  setChoices([]);
  radarFromParse(res);
  const heard = `“${heardText}”`;
  switch (res.status) {
    case "ok": {
      clearPending();
      const method = state.cardMode ? "card" : source === "keypad" ? "manual" : "voice";
      const transcript = (source === "typed" ? "[typed] " : "") + heardText;
      showReceipt(res.order, method, transcript);
      applyVoiceSeats(res.seats);
      const toStop = stopAt(res.order.to_index);
      if (!res.order.printable) {                    // e.g. Mahalakshmi on a Deluxe bus
        const [key, vars] = blockedReason(res.order);
        setPrompt(heard + " ⚠ " + warnText(res.order), "ask");
        speak(key, vars);
        break;
      }
      if (res.order.total > 0) {
        setPrompt(heard + " ✓ · " + t("ask_pay"), "good");
        speak("ready_pay", { to: localName(toStop), toStop, amount: t("rupees", { n: res.order.total }) });
      } else {
        setPrompt(heard + " ✓", "good");
        speak("ready", { to: localName(toStop), toStop, amount: t("free") });
      }
      break;
    }
    case "need_stop":
      state.pending.tickets = res.tickets; state.pending.stop = null; state.pending.count = null;
      setPrompt(heard + " → " + t("which_stop"), "ask");
      speak("which_stop");
      break;
    case "need_type":
      state.pending.stop = res.stop ? res.stop.index : null;
      state.pending.count = res.count || null;
      state.pending.tickets = null;
      setPrompt(heard + " → " + t("which_type"), "ask");
      setChoices(state.types.map((ty) => ({ label: ty.label, onPick: () => sendParse([{ text: ty.label }], "choice") })));
      speak("which_type");
      break;
    case "ambiguous":
      if (res.tickets && Object.keys(res.tickets).length) state.pending.tickets = res.tickets;
      setPrompt(heard + " → " + t("which_one"), "ask");
      setChoices(res.options.map((o) => ({ label: o.name, onPick: () => sendParse([{ text: o.name }], "choice") })));
      speak("which_one");
      break;
    case "low_confidence":
      setPrompt(t(res.reason === "half_or_off" ? "half_or_off" : "did_you_mean"), "ask");
      setChoices(res.options.map((txt) => ({ label: txt, onPick: () => sendParse([{ text: txt, confidence: 1 }], "voice") })));
      speak(res.reason === "half_or_off" ? "half_or_off" : "did_you_mean");
      break;
    case "invalid": {
      clearPending();
      // Keep the passengers, so the conductor only repeats the STOP.
      if (res.tickets && Object.keys(res.tickets).length) state.pending.tickets = res.tickets;
      const key = res.same_stop ? "same_stop"       // destination = where the bus is now
        : { not_on_route: "not_on_route", not_ahead: "not_ahead", boarding_passed: "boarding_passed" }[res.reason];
      let msg = key ? t(key, { stop: res.stop }) : (res.reason === "unknown_route" ? "Unknown route." : (res.detail || t("not_understood")));
      if (key && key !== "same_stop" && state.pending.tickets) msg += " " + t("say_stop");
      setPrompt(heard + " ✗ " + msg, "error");
      if (key) speak(key, { stop: res.stop });
      break;
    }
    case "command":
      runCommand(res.command, res);
      break;
    default:
      setPrompt(heard + " → " + t("not_understood"), "error");
      speak("not_understood");
  }
}

function runCommand(cmd, res = {}) {
  const rc = state.receipt;
  if (cmd === "route") return switchRouteByVoice(res);
  if (cmd === "service") return switchServiceByVoice(res);
  if (cmd === "log") return logForDepot(res.log);
  const PAY = { pay_cash: "cash", pay_upi: "upi", pay_card: "card" };
  if (cmd === "confirm" || PAY[cmd]) {
    const mode = PAY[cmd];
    if (rc && !rc.printed && !rc.order.printable) { speak(...blockedReason(rc.order)); return; }
    if (rc && !rc.printed) {
      if (rc.order.total === 0) return printReceipt();          // ₹0 ticket: OK prints it
      if (mode) return printReceipt(mode);                     // "cash" / "UPI" / "card": print + pay
      highlightPay(); setPrompt(t("ask_pay"), "ask"); speak("ask_pay"); return;   // "OK" on a paid ticket
    }
    // Ticket already printed and waiting for money: "cash" / "card" settles it.
    if (mode && mode !== "upi" && paymentOpen()) return payAction(mode);
    setPrompt(t("nothing_print")); speak("nothing_print");
  } else if (cmd === "reject") {
    clearPending();
    if (rc && !rc.printed) { clearReceipt(); setPrompt(t("discarded")); speak("discarded"); }
    else setPrompt(t("discarded"));
  } else if (cmd === "cancel") {
    cancelLast();
  } else if (cmd === "summary") {
    loadSummary().then((s) => {
      if (!s) return;
      setPrompt(t("summary", { n: s.total_tickets, cash: s.cash }), "good");
      speak("summary", { n: s.total_tickets, cash: s.cash });
      $("shiftCard").classList.remove("flash"); void $("shiftCard").offsetWidth;
      $("shiftCard").classList.add("flash");
    });
  }
}

/** Draw the eye to the three pay buttons (voice "OK" on a paid ticket). */
function highlightPay() {
  ["payCashBtn", "payUpiBtn", "payCardBtn"].forEach((id) => {
    const b = $(id); b.classList.remove("pulse"); void b.offsetWidth; b.classList.add("pulse"); });
}

/** "switch route to 505" / "route MGBS" / "route 500D" */
function switchRouteByVoice(res) {
  clearPending();
  if (res.route_id) {
    if (res.route_id !== state.routeId) changeRoute(res.route_id);
    setPrompt(u("route_prompt", { name: route().name }), "good");
    speak("route_switched", { name: route().id });
  } else if (res.options) {
    setPrompt(t("route_which"), "ask");
    setChoices(res.options.map((o) => ({ label: o.name, onPick: () => { changeRoute(o.id); setChoices([]);
      setPrompt(u("route_prompt", { name: route().name }), "good"); } })));
    speak("route_which");
  } else {
    setPrompt(t("route_unknown", { asked: res.asked || "" }), "error");
    speak("route_unknown", { asked: res.asked || "" });
  }
}
/** "service Metro Express" */
function switchServiceByVoice(res) {
  if (!res.service) { setPrompt(t("service_unknown"), "ask"); speak("service_unknown"); return; }
  if (!res.on_route) {
    setPrompt(t("service_not_here", { service: res.service_label }), "error");
    speak("service_not_here", { service: res.service_label });
    return;
  }
  changeService(res.service);
  const svc = service(res.service);
  if (svc.fare_verified) { setPrompt(t("service_switched", { service: svc.label }), "good"); speak("service_switched", { service: svc.label }); }
}
/** "log delay 10 minutes" -> saved to the depot log in today's shift summary. */
async function logForDepot(log) {
  if (!log) return;
  try {
    const a = await api("/api/alerts", { route_id: state.routeId, stop_index: state.stopIndex,
      kind: log.kind, minutes: log.minutes, note: log.note });
    const what = u("k_" + a.kind) + (a.minutes ? ` ${a.minutes} ${u("min")}` : "");
    setPrompt(u("logged_prompt", { what, stop: a.stop, id: a.alert_id }), "good");
    speak("logged");
    loadSummary();
  } catch (e) { setPrompt(e.message, "error"); }
}

function clearPending() { state.pending = { tickets: null, stop: null, count: null }; setChoices([]); }

/** Price a known trip (keypad, service change) through the same /api/parse. */
async function priceOrder(fromIndex, toIndex, tickets, method, transcript, amounts = {}) {
  try {
    const res = await api("/api/price", { route_id: state.routeId, service: state.service,
      from_index: fromIndex, to_index: toIndex, tickets, amounts });
    debug({ sent: { tickets, amounts }, received: res });
    showReceipt(res.order, method, transcript, amounts);
  } catch (e) { setPrompt(e.message, "error"); }
}

/* ====================== 6b. LIVE VOICE ROUTE RADAR ======================
 * The selected route drawn as a dotted arc, one dot per stop, placed by km.
 * Purely visual: the CONFIRMED pin + fare come only from the server
 * (/api/parse result or the saved receipt). While speaking, a stop name found
 * in the live words lights a "hearing" pin without any fare.
 */
const RADAR = { cx: 180, cy: 112, rx: 160, ry: 92 };
const SVGNS = "http://www.w3.org/2000/svg";

/** Point on the arc for t = 0 (route start, left) .. 1 (route end, right). */
function radarPoint(t) {
  const a = Math.PI * (1 - t);
  return { x: RADAR.cx + RADAR.rx * Math.cos(a), y: RADAR.cy - RADAR.ry * Math.sin(a) };
}
function stopT(i) {
  const stops = route().stops, total = stops[stops.length - 1].km || 1;
  return stops[i].km / total;
}
function arcPath(t0, t1) {
  const pts = [];
  for (let k = 0; k <= 48; k++) pts.push(radarPoint(t0 + (t1 - t0) * k / 48));
  return "M" + pts.map((p) => p.x.toFixed(1) + " " + p.y.toFixed(1)).join(" L");
}
function svg(tag, attrs, ...kids) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  kids.forEach((k) => n.append(k));
  return n;
}
function pin(i, kind) {
  const p = radarPoint(stopT(i));
  return svg("g", { class: "r-pin " + kind },
    svg("circle", { class: "halo", cx: p.x, cy: p.y, r: 15 }),
    svg("circle", { class: "ring", cx: p.x, cy: p.y, r: 8 }),
    svg("circle", { class: "core", cx: p.x, cy: p.y, r: 4 }));
}

/** Loose, deterministic match of live words against stop names ahead (any script). */
const squash = (s) => (s || "").toLowerCase().normalize("NFKC").replace(/[\s.,!?'"\-​-‍़]/g, "");
function guessStopAhead(text) {
  const heard = squash(text);
  let best = null;
  route().stops.forEach((s, i) => {
    if (i <= state.stopIndex) return;
    for (const name of [s.name, s.te, s.hi]) {
      const k = squash(name);
      if (k.length >= 3 && heard.includes(k) && (!best || k.length > best.len)) best = { index: i, len: k.length };
    }
  });
  return best ? best.index : null;
}
function radarHearing(text) {
  const i = guessStopAhead(text);
  state.radarHint = i === null ? null : { kind: "hearing", index: i };
  renderRadar();
}

function radarFromParse(res) {
  const stops = route().stops;
  const find = (name) => stops.findIndex((s) => s.name === name);
  if (res.status === "ambiguous") {
    state.radarHint = { kind: "options", indexes: res.options.map((o) => stops.findIndex((s) => s.id === o.id)).filter((i) => i >= 0) };
  } else if (res.status === "invalid" && res.stop) {
    const i = find(res.stop);
    state.radarHint = { kind: "invalid", index: i >= 0 ? i : null, name: res.stop, reason: res.same_stop ? "same_stop" : res.reason };
  } else if (res.status === "need_type" && res.stop && res.stop.index !== null) {
    state.radarHint = { kind: "pending", index: res.stop.index };
  } else if (res.status !== "ok") {
    state.radarHint = null;           // "ok" is drawn from the receipt itself
  }
  renderRadar();
}

function renderRadar() {
  if (!state.routes.length) return;
  const r = route(), stops = r.stops, here = state.stopIndex;
  const rc = state.receipt, hint = state.radarHint;
  const total = stops[stops.length - 1].km;
  $("radarRoute").textContent = `${r.state || "TG"} · ${r.id} · ${stops.length} ${u("stops")} · ${total} km`;

  // What to highlight: a short-lived hint wins over the receipt.
  let target = null, kind = "", badge = null;
  if (hint && hint.kind === "hearing") {
    target = hint.index; kind = "hearing";
    badge = { title: stops[target].name, fare: "…", tag: u("b_hearing") };
  } else if (hint && hint.kind === "pending") {
    target = hint.index; kind = "hearing";
    badge = { title: stops[target].name, fare: "?", tag: u("b_which_type") };
  } else if (hint && hint.kind === "invalid") {
    target = hint.index; kind = "warn";
    const why = { not_on_route: u("b_not_on_route"), not_ahead: u("b_behind"), boarding_passed: u("b_passed"),
      same_stop: u("b_here") }[hint.reason] || u("r_check");
    badge = { title: hint.name, fare: "", tag: why, warn: true, center: target === null };
  } else if (rc) {
    const o = rc.order;
    target = o.to_index;
    kind = rc.printed ? "done" : o.printable === false ? "warn" : "";
    const free = o.total === 0 && o.printable !== false;
    badge = {
      title: o.to, fare: o.printable === false ? "" : free ? "₹0 FREE" : "₹" + o.total, free,
      tag: rc.cancelled ? u("b_cancelled") : rc.printed ? u("r_ticketed") + " · " + rc.printed.batch_id
        : o.printable === false ? ({ free_not_valid: u("b_free_invalid"), fare_unverified: u("b_fare"),
            eligibility_unverified: u("b_elig") }[o.warnings[0].code] || u("r_check"))
        : free ? u("b_say_ok") : u("b_say_pay"),
      warn: o.printable === false || rc.cancelled,
    };
  }

  const g = [svg("path", { class: "r-track", d: arcPath(0, 1) })];
  const ghost = svg("g", { class: "r-ghost" }, svg("rect", { x: -6, y: -4, width: 12, height: 7, rx: 2 }),
    svg("circle", { cx: -3, cy: 3.5, r: 1.3 }), svg("circle", { cx: 3, cy: 3.5, r: 1.3 }),
    svg("animateMotion", { dur: "9s", repeatCount: "indefinite", path: arcPath(0, 1), rotate: "auto" }));
  g.push(ghost);
  if (target !== null && target > here && kind !== "warn")
    g.push(svg("path", { class: "r-trip", d: arcPath(stopT(here), stopT(target)) }));
  stops.forEach((s, i) => {
    const p = radarPoint(stopT(i));
    g.push(svg("circle", { class: "r-stop " + (i < here ? "passed" : i > here ? "ahead" : ""), cx: p.x, cy: p.y, r: 3.2 }));
  });
  const hp = radarPoint(stopT(here));
  g.push(svg("g", { class: "r-here" },
    svg("circle", { class: "ring", cx: hp.x, cy: hp.y, r: 15 })));     // the yellow bus sits on top
  // Route ends + "you are here" label next to the green dot.
  const first = radarPoint(0), last = radarPoint(1), lastI = stops.length - 1;
  // End labels, unless the bus label would sit on top of them.
  if (hp.x - first.x > 95) g.push(svg("text", { class: "r-label", x: first.x, y: first.y + 15, "text-anchor": "start" }, stops[0].name));
  if (last.x - hp.x > 95) g.push(svg("text", { class: "r-label", x: last.x, y: last.y + 15, "text-anchor": "end" }, stops[lastI].name));
  const anchor = hp.x < 110 ? "start" : hp.x > 250 ? "end" : "middle";
  const below = hp.y > RADAR.cy - 30;     // near the arc ends, write below the dot
  g.push(svg("text", { class: "r-label here", x: hp.x + (anchor === "start" ? -6 : anchor === "end" ? 6 : 0),
    y: below ? hp.y + 26 : hp.y - 20, "text-anchor": anchor }, stops[here].name));
  if (hint && hint.kind === "options") hint.indexes.forEach((i) => g.push(pin(i, "option")));
  if (target !== null) g.push(pin(target, kind));
  // Invisible, finger-sized hit areas on every stop: hover or tap shows its name.
  stops.forEach((s, i) => {
    const p = radarPoint(stopT(i));
    g.push(svg("circle", { class: "r-hit", cx: p.x, cy: p.y, r: 11, "data-i": i }));
  });
  $("radarSvg").replaceChildren(...g);
  placeBus(here);

  // State label in the radar header.
  const st = $("radarState");
  const listening = document.body.classList.contains("recording");
  const label = listening ? (kind === "hearing" ? u("r_hearing") : u("r_listening"))
    : hint && hint.kind === "options" ? u("r_which")
    : badge && badge.warn ? u("r_check") : rc && rc.printed ? u("r_ticketed") : rc ? u("r_confirm") : u("r_ready");
  st.textContent = label;
  st.className = "radar-state" + (listening ? " is-live" : badge && badge.warn ? " is-warn" : rc ? " is-ok" : "");

  placeBadge(target, badge);
}

/** Pixel position (inside the radar stage) of a stop on the arc. */
function stagePoint(i) {
  const stage = $("radarStage"), svgEl = $("radarSvg");
  const sb = stage.getBoundingClientRect(), vb = svgEl.getBoundingClientRect();
  const scale = vb.width / 360, p = radarPoint(stopT(i));
  return { x: vb.left - sb.left + p.x * scale, y: vb.top - sb.top + p.y * scale, width: sb.width };
}
/** Yellow bus on the arc at the current stop; CSS moves it smoothly between stops. */
function placeBus(i) {
  const bus = $("radarBus"), p = stagePoint(i);
  if (!p.width) return;                          // tab hidden: placed again when shown
  bus.style.left = p.x + "px";
  bus.style.top = p.y + "px";
  bus.title = route().stops[i].name;
  bus.hidden = false;
}
/** Tooltip for a stop under the cursor (or finger): name, local name, stop number, km. */
function showStopTip(i) {
  const tip = $("radarTip"), r = route(), s = r.stops[i];
  if (!s) { hideStopTip(); return; }
  const where = i === state.stopIndex ? " · " + u("bus_here") : i < state.stopIndex ? " · " + u("passed") : "";
  tip.replaceChildren(
    Object.assign(document.createElement("b"), { textContent: s.name }),
    Object.assign(document.createElement("small"), { textContent: localName(s, state.lang === "en" ? "te" : state.lang) }),
    Object.assign(document.createElement("small"), { textContent: `${u("stop")} ${i + 1}/${r.stops.length} · ${s.km} km${where}` }));
  const p = stagePoint(i);
  tip.hidden = false;
  const half = tip.offsetWidth / 2;
  tip.style.left = Math.max(half + 2, Math.min(p.width - half - 2, p.x)) + "px";
  tip.style.top = p.y + "px";
  document.querySelectorAll("#radarSvg .r-stop").forEach((c, k) => c.classList.toggle("hover", k === i));
}
function hideStopTip() {
  $("radarTip").hidden = true;
  document.querySelectorAll("#radarSvg .r-stop.hover").forEach((c) => c.classList.remove("hover"));
}
function setupRadarTips() {
  const svgEl = $("radarSvg");
  const at = (e) => { const t = e.target.closest && e.target.closest(".r-hit"); return t ? +t.dataset.i : null; };
  svgEl.addEventListener("pointermove", (e) => { const i = at(e); if (i === null) hideStopTip(); else showStopTip(i); });
  svgEl.addEventListener("pointerdown", (e) => { const i = at(e); if (i !== null) showStopTip(i); });
  svgEl.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hideStopTip(); });
  document.addEventListener("pointerdown", (e) => { if (!svgEl.contains(e.target)) hideStopTip(); });
}

/** Dark-glass badge above the pin, kept inside the card. */
function placeBadge(target, badge) {
  const el = $("radarBadge");
  if (!badge) { el.hidden = true; $("radarLive").textContent = ""; return; }
  const sub = target !== null ? localName(route().stops[target], state.lang === "en" ? "te" : state.lang) : "";
  el.replaceChildren(
    Object.assign(document.createElement("span"), { className: "tag", textContent: badge.tag }),
    (() => {
      const b = document.createElement("b");
      b.append(badge.title.toUpperCase());
      if (badge.fare) b.append(" · ", Object.assign(document.createElement("span"), { className: "fare", textContent: badge.fare }));
      return b;
    })(),
    ...(sub ? [Object.assign(document.createElement("small"), { textContent: sub })] : []));
  el.className = "radar-badge" + (badge.warn ? " warn" : "") + (badge.free ? " free" : "");
  el.hidden = false;
  $("radarLive").textContent = `${badge.title} ${badge.fare || ""} ${badge.tag}`.trim();

  const stage = $("radarStage"), svgEl = $("radarSvg");
  const sb = stage.getBoundingClientRect(), vb = svgEl.getBoundingClientRect();
  const scale = vb.width / 360;   // viewBox is 360 wide
  const p = target !== null ? radarPoint(stopT(target)) : { x: 180, y: 70 };
  const half = el.offsetWidth / 2, x = vb.left - sb.left + p.x * scale;
  el.style.left = Math.max(half + 4, Math.min(sb.width - half - 4, x)) + "px";
  el.style.top = (vb.top - sb.top + p.y * scale) + "px";
}
window.addEventListener("resize", () => { if (state.routes.length) renderRadar(); });

/* ====================== 7. RECEIPT, PRINT, CANCEL, SUMMARY ====================== */
const ticketsOf = (order) => Object.fromEntries(order.lines.map((l) => [l.type, l.count]));
let countdownTimer = null;

/** Transaction id: lets the server recognise a repeated "Issue ticket" request. */
function newTxnId() {
  try { if (crypto.randomUUID) return crypto.randomUUID(); } catch (e) { /* older browser */ }
  return "t-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 12);
}

function showReceipt(order, method, transcript, amounts = {}) {
  // Any change (new sentence, correction, category switch, charge full fare)
  // is a NEW draft with a NEW transaction id. Nothing is saved yet, so no QR.
  state.receipt = { order, method, transcript, amounts, printed: null, cancelled: false, txn: newTxnId() };
  state.radarHint = null;
  renderReceipt();
}
function clearReceipt() { state.receipt = null; renderReceipt(); renderRadar(); }

function renderReceipt() {
  const rc = state.receipt;
  $("receiptEmpty").hidden = true;
  $("receiptBody").hidden = !rc;
  /* the keypad stays visible under the mic */
  if (!rc) return;
  const o = rc.order, toStop = stopAt(o.to_index);
  $("rService").textContent = (o.service_label || service(o.service).label).toUpperCase() + " · " + o.route_id;
  const sc = stateCfg(o.state || state.stateId);
  $("rOrg").textContent = u("proto_ticket", { state: sc.name, rtc: sc.rtc });
  $("rStamp").hidden = !rc.printed || rc.cancelled;
  const rsvc = service(o.service);
  $("rBadges").replaceChildren(stateBadge(sc), Object.assign(svcIcon(rsvc.icon), {}));
  $("rBadges").title = `${sc.name} · ${CATEGORY_NAME[rsvc.icon] || ""}`;
  $("rFrom").textContent = o.from;
  const noTrip = o.to_index === o.from_index;            // pass / luggage / penalty only
  $("rTo").textContent = noTrip ? "—" : o.to;
  $("rToLocal").textContent = toStop ? (state.lang === "en" ? toStop.te : localName(toStop)) : "";
  $("rStops").textContent = `${o.stops_travelled} ${u(o.stops_travelled === 1 ? "stop" : "stops")} · ${o.km} km` +
    (o.stages ? ` · ${o.stages} ${u(o.stages === 1 ? "stage" : "stages")}` : "");
  $("rLines").replaceChildren(...o.lines.map((l) => {
    const info = typeInfo(l.type);
    const blocked = l.status !== "free" && l.status !== "paid";
    const note = { free: u("l_free"), not_valid: u("l_not_valid"), eligibility_unverified: u("l_verify"),
                   fare_unverified: u("l_fare_unverified"), amount_needed: u("l_amount") }[l.status]
      || u("l_each", { amount: rupees(l.fare_each) });
    const local = info[state.uiLang === "te" ? "te" : state.lang];
    const [main, sub] = state.uiLang === "te" && info.te ? [info.te, info.label]      // Telugu first on a Telugu screen
      : [info.label, state.lang === "en" ? "" : (local || "")];
    const manual = ["luggage", "penalty"].includes(l.type) && !rc.printed;
    const amountBox = manual ? [el("form", { class: "amount-form", onsubmit: (e) => {
      e.preventDefault();
      const v = parseInt(e.target.amount.value, 10);
      if (!(v > 0)) return;
      const amounts = { ...rc.amounts, [l.type]: v };
      priceOrder(o.from_index, o.to_index, ticketsOf(o), rc.method, rc.transcript, amounts);
    } }, el("label", {}, u("amount_label"),
      el("input", { name: "amount", type: "number", inputmode: "numeric", min: "1", max: "5000",
        value: l.fare_each ? String(l.fare_each) : "" })),
      el("button", { type: "submit", class: "btn ghost small" }, u("set")))] : [];
    return el("li", { class: (blocked ? "ineligible" : "") + (manual ? " has-amount" : "") },
      el("span", { class: "badge" }, String(l.count)),
      el("span", { class: "line-name" }, main, ...(l.type === "mahalakshmi" ? [svcIcon("scheme", "scheme-mark")] : []),
        el("small", {}, sub)),
      blocked && !rc.printed && !manual
        ? el("button", { type: "button", class: "line-remove", onclick: () => removeLine(l.type) }, "✕ " + u("remove"))
        : el("span", { class: "line-fare" }, blocked ? "✗" : rupees(l.total), el("small", {}, note)), ...amountBox);
  }));
  $("rTotal").textContent = rupees(o.total);
  const blocked = o.printable === false && !rc.printed;
  $("rWarn").hidden = !blocked;
  if (blocked) $("rWarnText").textContent = warnText(o);
  $("chargeFullBtn").hidden = !o.can_charge_full;      // only when the full fare is known
  $("rFareFlag").textContent = "";                    // fare source: tooltip on the total, not a caption
  $("rTotal").title = [o.fare_basis, o.half_basis].filter(Boolean).join(" ");
  $("rFree").hidden = !(o.printable !== false && o.total === 0 && !rc.cancelled);
  const seatList = rc.printed ? (rc.seats || []) : state.seats.layout ? state.seats.sel : [];
  $("rSeats").hidden = !seatList.length;
  $("rSeats").textContent = u("seats_on_ticket", { list: seatList.join(", ") });
  $("rSubsidy").hidden = !(o.subsidy > 0 && o.printable !== false);
  $("rSubsidy").textContent = u("subsidy_line", { n: o.subsidy || 0 });
  $("rPrinted").hidden = !rc.printed;
  $("rPrinted").classList.toggle("cancelled", rc.cancelled);
  if (rc.printed) {
    $("rBatch").textContent = rc.printed.batch_id;
    $("rState").textContent = rc.cancelled ? u("cancelled_word") : u("saved");   // no physical printer
  }
  $("rActions").hidden = !!rc.printed;
  const free = o.total === 0 && o.printable !== false;
  $("printFreeBtn").hidden = !free;
  ["payCashBtn", "payUpiBtn", "payCardBtn"].forEach((id) => { $(id).hidden = free; $(id).disabled = o.printable === false; });
  $("printFreeBtn").disabled = o.printable === false;
  $("discardBtn").disabled = false;             // printing disables the buttons; a new draft enables them
  $("payUpiBtn").disabled = o.printable === false;
  $("payUpiBtn").title = state.upi.available ? "" : u("demo_qr");
  renderScan(rc);
  $("rAfter").hidden = !rc.printed || rc.cancelled;
  /* the keypad stays visible under the mic */
  renderRadar();
}

/* ---------- seat / berth map (reserved coaches only) ---------- */
let seatSeq = 0;
async function loadSeats() {
  const svc = service(), card = $("seatCard");
  if (!svc.seat_layout) { state.seats = { layout: null, taken: [], sel: [] }; card.hidden = true; return; }
  const seq = ++seatSeq;
  try {
    const r = await api(`/api/seats?route_id=${encodeURIComponent(state.routeId)}` +
      `&service=${encodeURIComponent(state.service)}&stop_index=${state.stopIndex}`);
    if (seq !== seatSeq) return;
    state.seats.layout = r.layout;
    state.seats.taken = r.taken;
    state.seats.sel = state.seats.sel.filter((x) => !r.taken.includes(x));
  } catch (e) { return; }
  renderSeats();
}
function riders(order) {
  return order ? order.lines.filter((l) => ["full", "half", "mahalakshmi", "senior", "student"].includes(l.type))
    .reduce((a, l) => a + l.count, 0) : 0;
}
function renderSeats() {
  const st = state.seats, card = $("seatCard");
  card.hidden = !st.layout;
  if (!st.layout) return;
  $("seatDecks").replaceChildren(...st.layout.decks.map((d) => el("div", { class: "deck" },
    el("p", { class: "deck-name" }, d.name === "Lower" ? u("seat_lower") : d.name === "Upper" ? u("seat_upper") : ""),
    el("div", { class: "deck-grid " + st.layout.type }, ...d.rows.flatMap((row) => row.map((x) => {
      if (!x) return el("span", { class: "aisle" });
      const taken = st.taken.includes(x), sel = st.sel.includes(x);
      return el("button", { type: "button", class: "seat" + (taken ? " taken" : sel ? " sel" : ""),
        "aria-pressed": String(sel), "aria-label": (taken ? "occupied " : "seat ") + x,
        ...(taken ? { disabled: "" } : {}), onclick: () => toggleSeat(x) }, x);
    }))))));
  const rc = state.receipt, p = rc && !rc.printed ? riders(rc.order) : (state.keypad.full || 0) + (state.keypad.half || 0)
    + (state.keypad.mahalakshmi || 0) + (state.keypad.student || 0);
  $("seatMsg").textContent = st.sel.length ? u("seat_count", { n: st.sel.length, p })
    : u(st.layout.type === "sleeper" ? "berth_hint" : "seat_hint");
}
function toggleSeat(x) {
  const st = state.seats;
  st.sel = st.sel.includes(x) ? st.sel.filter((y) => y !== x) : [...st.sel, x];
  // No draft yet: the number of seats picked becomes the number of Full tickets on the keypad.
  const rc = state.receipt;
  if (!rc || rc.printed) {
    const others = (state.keypad.half || 0) + (state.keypad.mahalakshmi || 0) + (state.keypad.student || 0);
    state.keypad.full = Math.max(0, st.sel.length - others);
    renderKeypad();
  }
  renderSeats();
  renderReceipt();
}
/** Seats said by voice ("… seats L3 and L4"): select the ones that exist and are free. */
function applyVoiceSeats(list) {
  const st = state.seats;
  if (!st.layout || !list || !list.length) return;
  const all = st.layout.decks.flatMap((d) => d.rows.flat()).filter(Boolean);
  const ok = list.filter((x) => all.includes(x) && !st.taken.includes(x));
  st.sel = ok;
  const lost = list.filter((x) => !ok.includes(x));
  renderSeats();
  renderReceipt();                      // seats appear on the ticket preview
  if (lost.length) setPrompt(u("seat_lost", { list: lost.join(", ") }), "error");
}

/** "Scan to pay" QR on the ticket PREVIEW (paid, printable drafts, UPI set up).
 * Built by the server from its own settings; scanning is not payment. */
let scanKey = null;
async function renderScan(rc) {
  const box = $("rScan"), o = rc.order;
  const show = !rc.printed && o.printable !== false && o.total > 0;
  if (!show) { box.hidden = true; scanKey = null; return; }
  box.hidden = false;
  $("rScanBadge").textContent = u("scan_to_pay", { amount: rupees(o.total) });
  const key = rc.txn + ":" + o.total;
  if (key === scanKey) return;
  scanKey = key;
  try {
    const q = await api(`/api/upi-preview?amount=${o.total}&ref=${encodeURIComponent(rc.txn)}`);
    if (scanKey !== key) return;
    $("rQr").toggleAttribute("hidden", false);
    drawQr($("rQr"), q.qr);
    box.classList.toggle("demo", !q.available);
    $("rScanNote").textContent = q.available ? u("scan_note", { name: `${q.payee_name} · ${q.vpa}` }) : u("demo_qr");
  } catch (e) { $("rScanNote").textContent = e.message; }
}

/** One short line per problem, in the screen language. */
function warnText(o) {
  const name = (type) => { const i = typeInfo(type); return state.uiLang === "te" && i.te ? i.te : i.label; };
  const msgs = o.warnings.map((w) => {
    if (w.code === "free_not_valid" || w.code === "ticket_not_valid") return u("w_not_valid", { type: name(w.type) });
    if (w.code === "eligibility_unverified") return u("w_verify", { type: name(w.type) });
    if (w.code === "amount_needed") return u("w_amount", { type: name(w.type) });
    return service(o.service).fare_verified === false ? u("w_no_fare_bus") : u("w_no_fare");
  });
  return [...new Set(msgs)].join(" · ");
}
/** Remove one blocked line and re-price the rest (nothing left: discard). */
function removeLine(type) {
  const rc = state.receipt;
  if (!rc || rc.printed) return;
  const tickets = ticketsOf(rc.order);
  delete tickets[type];
  if (!Object.keys(tickets).length) { clearReceipt(); return; }
  priceOrder(rc.order.from_index, rc.order.to_index, tickets, rc.method, rc.transcript, rc.amounts);
}

/** What to say when an order cannot be printed: [translation key, vars]. */
function blockedReason(order) {
  const notValid = order.lines.filter((l) => l.status === "not_valid").map((l) => typeInfo(l.type).label);
  if (notValid.length && order.can_charge_full && order.warnings.every((w) => w.code === "free_not_valid"))
    return ["free_invalid", { type: notValid.join(", "), service: order.service_label || service(order.service).label }];
  return ["needs_check", {}];
}

/** "Charge full fare": turn the not-valid free tickets into full tickets, re-price. */
function chargeFullFare() {
  const rc = state.receipt;
  if (!rc || rc.printed || !rc.order.can_charge_full) return;
  const tickets = {};
  for (const l of rc.order.lines) {
    // Conductor chose to charge full fare for tickets that are not valid / not verified as free.
    const blockedLine = l.status !== "free" && l.status !== "paid";
    // only passenger tickets become full tickets; passes / luggage stay what they are
    const type = blockedLine && ["mahalakshmi", "senior", "student", "half"].includes(l.type) ? "full" : l.type;
    tickets[type] = (tickets[type] || 0) + l.count;
  }
  priceOrder(rc.order.from_index, rc.order.to_index, tickets, rc.method, rc.transcript, rc.amounts);
}

async function printReceipt(payMode) {
  const rc = state.receipt;
  if (!rc || rc.printed || state.issuing) return;      // double tap: ignored here too
  if (typeof payMode !== "string") payMode = undefined;  // voice "OK" / event objects
  // One paid ticket at a time: the previous passenger may still be scanning.
  if (rc.order.total > 0 && paymentOpen()) {
    setPrompt(`${t("pay_first")} (${state.pay.batch_id})`, "error"); speak("pay_first"); return;
  }
  state.issuing = true;
  document.querySelectorAll("#rActions .btn").forEach((b) => { b.disabled = true; });
  const o = rc.order;
  try {
    // Same txn id on a retry -> the server returns the ticket it already saved.
    const res = await api("/api/tickets", {
      route_id: o.route_id, from_index: o.from_index, to_index: o.to_index, txn_id: rc.txn,
      tickets: ticketsOf(o), method: rc.method, service: o.service, transcript: rc.transcript,
      amounts: rc.amounts || {}, ...(payMode && o.total > 0 ? { pay_mode: payMode } : {}),
      ...(state.seats.layout && state.seats.sel.length ? { seats: state.seats.sel } : {}) });
    // The ticket IS saved: its payment is tracked even if the draft view changed meanwhile.
    const needsPayment = res.payment && ["PENDING", "UPI_UNAVAILABLE"].includes(res.payment.state);
    if (needsPayment) {
      state.pay = { batch_id: res.batch_id, payment: res.payment, busy: false, msg: "" };
      renderPay();
      startUpiSimulation();
    }
    loadSummary(); loadRecent(); refreshLoad(); loadTrip();
    if (res.order && res.order.seats) { rc.seats = res.order.seats; state.seats.sel = []; loadSeats(); }
    if (state.receipt !== rc) return;      // conductor already started the next draft
    rc.printed = { batch_id: res.batch_id, at: Date.now() };
    rc.order = res.order;                  // the server's price is the real one
    rc.payment = res.payment;
    if (state.cardMode) setCardMode(false);
    renderReceipt();
    if (needsPayment) {
      setPrompt(`${t("printed")} ${res.batch_id} · ₹${res.payment.amount}`, "good");
      speak("collect", { amount: res.total });
    } else if (res.payment && ["PAID_CASH", "PAID_CARD"].includes(res.payment.state)) {
      setPrompt(`${t("printed")} ${res.batch_id} · ${u(res.payment.state === "PAID_CASH" ? "paid_cash" : "paid_card")}`, "good");
      speak("printed");
    } else {
      setPrompt(`${t("printed")} ${res.batch_id}`, "good");
      speak("printed");
    }
    startCountdown();
  } catch (e) {
    // NOT saved (or unknown): keep the draft and its txn id so a retry is safe.
    if (state.receipt === rc) renderReceipt();
    setPrompt(e.message + " - nothing was lost, tap Issue ticket again.", "error");
  } finally {
    state.issuing = false;
  }
}

/* ---------- payment panel ---------- */
const PAY_LABEL = {
  PENDING: "Awaiting payment", UPI_UNAVAILABLE: "UPI unavailable · cash only",
  PAID_CASH: "Paid · cash", PAID_UPI: "Paid · UPI (verified manually)", NOT_REQUIRED: "No payment needed",
  LEGACY_UNTRACKED: "Older ticket · payment not tracked", PAID_CARD: "Paid · card (confirmed by conductor)",
  PAID_UPI_SIMULATED: "Paid · UPI ✓ (SIMULATED)",
};
const PAY_LABEL_TE = {
  PENDING: "చెల్లింపు కోసం వేచి ఉంది", UPI_UNAVAILABLE: "UPI లేదు · నగదు మాత్రమే",
  PAID_CASH: "చెల్లించారు · నగదు", PAID_UPI: "చెల్లించారు · UPI (చేతితో సరిచూసినది)",
  NOT_REQUIRED: "చెల్లింపు అవసరం లేదు", LEGACY_UNTRACKED: "పాత టికెట్ · చెల్లింపు నమోదు లేదు",
  PAID_CARD: "చెల్లించారు · కార్డ్", PAID_UPI_SIMULATED: "చెల్లించారు · UPI ✓ (సిమ్యులేటెడ్)",
};
const PAY_LABEL_KN = {
  PENDING: "ಪಾವತಿಗಾಗಿ ಕಾಯುತ್ತಿದೆ", UPI_UNAVAILABLE: "UPI ಇಲ್ಲ · ನಗದು ಮಾತ್ರ", PAID_CASH: "ಪಾವತಿ · ನಗದು",
  PAID_UPI: "ಪಾವತಿ · UPI (ಕೈಯಾರೆ ಪರಿಶೀಲನೆ)", NOT_REQUIRED: "ಪಾವತಿ ಬೇಡ", PAID_CARD: "ಪಾವತಿ · ಕಾರ್ಡ್",
  PAID_UPI_SIMULATED: "ಪಾವತಿ · UPI ✓ (ಸಿಮ್ಯುಲೇಟೆಡ್)",
};
const payLabel = (st) => ({ te: PAY_LABEL_TE, kn: PAY_LABEL_KN }[state.uiLang] || PAY_LABEL)[st] || PAY_LABEL[st] || st;

/* ---------- SIMULATED UPI auto-detect ----------
 * Real automatic detection needs a payment gateway (API keys + webhook) - not used here.
 * For the demo, "payment received" is SIMULATED a few seconds after the UPI QR appears.
 * It is stored as PAID_UPI_SIMULATED (never as a real UPI payment) and labelled on screen.
 * Tapping Cash or Card meanwhile cancels it. */
const SIM_UPI_SECONDS = 6;
let simTimer = null;
function startUpiSimulation() {
  clearInterval(simTimer);
  const p = state.pay;
  if (!p || p.payment.state !== "PENDING" || !p.payment.upi) return;
  p.simLeft = SIM_UPI_SECONDS;
  simTimer = setInterval(() => {
    if (state.pay !== p || !paymentOpen() || p.busy) { if (state.pay !== p || !paymentOpen()) clearInterval(simTimer); return; }
    p.simLeft -= 1;
    if (p.simLeft <= 0) { clearInterval(simTimer); payAction("upi_simulated"); return; }
    renderPay();
  }, 1000);
  renderPay();
}
function paymentOpen() {
  return !!(state.pay && ["PENDING", "UPI_UNAVAILABLE"].includes(state.pay.payment.state));
}

/** Draw the server's QR matrix (rows of "0"/"1") as one SVG path. */
function drawQr(svgEl, rows) {
  const n = rows.length, q = 4;
  let d = "";
  rows.forEach((row, y) => { for (let x = 0; x < n; x++) if (row[x] === "1") d += `M${x} ${y}h1v1h-1z`; });
  svgEl.setAttribute("viewBox", `${-q} ${-q} ${n + 2 * q} ${n + 2 * q}`);
  svgEl.replaceChildren(
    svg("rect", { x: -q, y: -q, width: n + 2 * q, height: n + 2 * q, fill: "#fff" }),
    svg("path", { class: "on", d }));
}

function renderPay() {
  const panel = $("payPanel"), p = state.pay;
  panel.hidden = !p;
  if (!p) { $("payQr").replaceChildren(); return; }
  const pm = p.payment, open = paymentOpen(), upi = pm.state === "PENDING" ? pm.upi : null;
  panel.className = "pay" + (open ? (pm.state === "UPI_UNAVAILABLE" ? " cash-only" : "") : " paid");
  $("payTitle").textContent = `${p.batch_id}`;
  $("payState").textContent = payLabel(pm.state);
  $("payAmount").textContent = "₹" + pm.amount;
  $("payQr").toggleAttribute("hidden", !upi);   // SVG elements have no .hidden property
  if (upi) drawQr($("payQr"), upi.qr); else $("payQr").replaceChildren();   // never keep an old QR
  $("payPayee").textContent = upi && !upi.demo ? `${upi.payee_name} · ${upi.vpa}` : "";
  $("payQr").classList.toggle("demo", !!(upi && upi.demo));
  $("payNote").textContent = upi && upi.demo ? u("demo_qr")
    : pm.state === "UPI_UNAVAILABLE" ? u("upi_off", { reason: pm.unavailable_reason || "" })
    : pm.state === "PAID_UPI_SIMULATED" ? u("sim_note") : "";
  $("payActions").hidden = !open;
  $("cashBtn").disabled = p.busy;
  $("cardPaidBtn").disabled = p.busy;
  $("upiBtn").hidden = !upi || !!upi.demo;          // manual check only for a real UPI QR
  $("upiBtn").disabled = p.busy;
  $("payDoneBtn").hidden = open;
  const msg = $("payMsg");
  msg.textContent = p.busy ? "Saving…" : p.msg
    || (open && upi && p.simLeft > 0 ? u("sim_wait", { n: p.simLeft }) : "");
  msg.className = "pay-msg" + (p.msgKind ? " " + p.msgKind : "");
}

async function payAction(action) {
  const p = state.pay;
  if (!p || p.busy || !paymentOpen()) return;
  p.busy = true; p.msg = ""; p.msgKind = ""; renderPay();
  try {
    // The ticket id travels with the request, so it can only ever update THIS ticket.
    const res = await api("/api/tickets/payment", { batch_id: p.batch_id, action });
    if (state.pay !== p) return;
    p.payment = res.payment;
    p.msg = action === "cash" ? u("paid_cash") : action === "card" ? u("paid_card")
      : action === "upi_simulated" ? u("sim_done") : "UPI payment verified by conductor ✓";
    if (action === "upi_simulated") { speak("upi_received"); setPrompt(u("sim_done"), "good"); }
    p.msgKind = "good";
    loadSummary(); loadRecent(); refreshLoad(); loadTrip();
  } catch (e) {
    p.msg = e.message + " - payment NOT recorded. Try again."; p.msgKind = "error";
  } finally {
    p.busy = false;
    renderPay();
  }
}

function startCountdown() {
  clearInterval(countdownTimer);
  const tick = () => {
    const rc = state.receipt;
    if (!rc || !rc.printed || rc.cancelled) { clearInterval(countdownTimer); return; }
    const left = Math.ceil(state.cancelWindow - (Date.now() - rc.printed.at) / 1000);
    if (left <= 0) { $("rAfter").hidden = true; clearInterval(countdownTimer); return; }
    $("cancelCountdown").textContent = `(${left}s)`;
  };
  tick();
  countdownTimer = setInterval(tick, 1000);
}

async function cancelLast() {
  try {
    const res = await api("/api/tickets/cancel-last", {});
    const rc = state.receipt;
    if (res.cancelled) {
      if (rc && rc.printed && rc.printed.batch_id === res.batch_id) { rc.cancelled = true; renderReceipt(); }
      if (state.pay && state.pay.batch_id === res.batch_id) { state.pay = null; renderPay(); }   // no payment for a cancelled ticket
      setPrompt(`${t("cancelled")} ${res.batch_id}`, "good");
      speak("cancelled");
    } else if (res.reason === "window_expired") {
      setPrompt(t("cancel_late") + ` (${state.cancelWindow}s)`, "error"); speak("cancel_late");
    } else {
      setPrompt(t("nothing_cancel")); speak("nothing_cancel");
    }
    loadSummary(); loadRecent(); refreshLoad(); loadTrip();
  } catch (e) { setPrompt(e.message, "error"); }
}

/** Run one part of a screen; a bug in one part never blanks the others. */
function part(name, fn) {
  try { fn(); } catch (e) { console.error(name, e); }
}
let summaryRetry = null;
async function loadSummary(attempt = 0) {
  clearTimeout(summaryRetry);
  let s;
  try {
    s = await api("/api/summary");
  } catch (e) {
    // Server busy or restarting (e.g. Docker rebuild): say so and try again - never show stale zeros.
    // A server-side error is shown as it is, so it can be reported.
    $("sTickets").textContent = "…";
    const reachable = !/reach/i.test(e.message);
    $("tripList").replaceChildren(el("li", { class: "muted" }, reachable ? e.message : u("summary_retry")));
    if (attempt < 5) summaryRetry = setTimeout(() => loadSummary(attempt + 1), 2000);
    return null;
  }
  part("this trip", () => {
    const ct = s.current_trip;
    $("sTrip").textContent = ct ? u("this_trip", { n: ct.trip_no, tickets: ct.tickets,
                                                   money: rupees(ct.cash + ct.upi + ct.card) }) : "";
  });
  part("trips", () => renderTripList(s.trips || []));
  part("depot log", () => renderDepotLog(s.alerts || []));
  part("summary", () => {
    $("sTickets").textContent = s.total_tickets;
    $("sCash").textContent = rupees(s.cash);
    const counted = s.by_method.voice + s.by_method.manual + s.by_method.card;
    $("sVoice").textContent = counted ? Math.round(100 * (s.by_method.voice + s.by_method.card) / counted) + "%" : "–";
    const hidden = stateCfg().hidden_types || [];
    $("sTypes").replaceChildren(...state.types.filter((ty) => !hidden.includes(ty.id) || s.by_type[ty.id]).map((ty) => {
      const info = typeInfo(ty.id);
      return el("span", {}, (state.uiLang === "te" && info.te ? info.te : info.label) + " ", el("b", {}, String(s.by_type[ty.id] || 0)));
    }),
      el("span", {}, u("s_keypad") + " ", el("b", {}, String(s.by_method.manual))),
      el("span", {}, u("s_cash") + " ", el("b", {}, rupees(s.payments.cash_received))),
      el("span", {}, u("s_upi") + " ", el("b", {}, rupees(s.payments.upi_verified_manually))),
      el("span", {}, u("s_pending") + " ", el("b", {}, rupees(s.payments.pending_amount))),
      el("span", {}, u("s_cancelled") + " ", el("b", {}, String(s.cancelled_batches))),
      el("span", {}, u("s_alerts") + " ", el("b", {}, String(s.alert_count || 0))),
      el("span", {}, u("s_subsidy") + " ", el("b", {}, rupees(s.subsidy_total || 0))));
    const sp = s.payments.split || {};
    $("sSplit").replaceChildren(el("span", { class: "split-title" }, u("pay_split")),
      ...["cash", "upi", "card"].map((m) => el("span", { class: "split " + m },
        u("split_" + m) + " ", el("b", {}, rupees((sp[m] || {}).amount || 0)),
        el("small", {}, ` · ${(sp[m] || {}).tickets || 0}`))),
      el("span", { class: "split free" }, u("split_mlx", { scheme: schemeName() }) + " ",
        el("b", {}, String(s.by_type.mahalakshmi || 0))));
  });
  return s;
}

function renderTripList(trips) {
  const list = $("tripList");
  if (!trips.length) { list.replaceChildren(el("li", { class: "muted" }, u("no_trips"))); return; }
  list.replaceChildren(...trips.map((t) => el("li", { class: t.ended_at ? "" : "open" },
    el("div", { class: "r-top" }, el("b", {}, `TRIP #${t.trip_no}`),
      el("span", { class: "mono" }, t.ended_at ? rupees(t.cash + t.upi + t.card) : u("trip_open"))),
    waybillRows(t))));
}

/** Depot voice log: delay / breakdown / bus-condition alerts said today. */
function renderDepotLog(alerts) {
  const list = $("depotList");
  if (!alerts.length) { list.replaceChildren(el("li", { class: "muted" }, u("depot_empty"))); return; }
  list.replaceChildren(...alerts.map((a) => el("li", { class: "alert-" + a.kind },
    el("div", { class: "r-top" },
      el("b", {}, u("k_" + a.kind) + (a.minutes ? ` · ${a.minutes} ${u("min")}` : "")),
      el("span", { class: "mono" }, a.created_at.slice(11, 16))),
    el("span", { class: "muted" }, `${a.stop} · ${a.route_id} · ${a.alert_id}`),
    el("span", {}, "“" + a.note + "”"))));
}

/* ---------- live load bar ---------- */
let loadTimer = null;
/** 1.2 s conductor splash (start-up and each new trip). */
function splash(text) {
  const sp = $("splash");
  if (!sp) return;
  if (text) $("splashSub").textContent = text;
  sp.classList.remove("hide");
  clearTimeout(splash.timer);
  splash.timer = setTimeout(() => sp.classList.add("hide"), 1200);
}

/* ---------- trips: Trip #n of the shift (server keeps the counters) ---------- */
async function loadTrip() {
  try {
    const r = await api(`/api/trips/current?route_id=${encodeURIComponent(state.routeId)}`);
    state.tripInfo = r.trip;
  } catch (e) { /* trip bar is informational */ }
  renderTripBar();
}
function renderTripBar() {
  const t = state.tripInfo;
  if (!t) return;
  $("tripBadge").textContent = `TRIP #${t.trip_no}`;
  $("tripStats").replaceChildren(String(t.tickets), svcIcon("ticket", "trip-ticket"));
}
function waybillRows(t) {
  const sc = stateCfg(), rows = [
    [u("w_route"), `${t.from} → ${t.to}`], [u("w_time"), `${t.started_at.slice(11, 16)} – ${t.ended_at ? t.ended_at.slice(11, 16) : u("trip_open")}`],
    [u("w_tickets"), String(t.tickets)], [u("w_mlx", { scheme: schemeName(sc) }), String(t.mahalakshmi_zero)],
    [u("w_cash"), rupees(t.cash)], [u("w_upi"), rupees(t.upi)], [u("w_card"), rupees(t.card)],
    [u("w_subsidy"), rupees(t.subsidy || 0)], [u("w_pending"), rupees(t.pending)], [u("w_cancelled"), String(t.cancelled)], [u("w_checks"), String(t.pass_checks)]];
  return el("dl", { class: "waybill" }, ...rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
}
async function openTripDialog() {
  setChoices([]);
  await loadTrip();
  const t = state.tripInfo;
  if (!t) return;
  $("tripDialogTitle").textContent = u("trip_dialog", { n: t.trip_no });
  $("tripReceipt").replaceChildren(waybillRows(t));
  if (!$("tripDialog").open) $("tripDialog").showModal();
}
/** End this trip (its waybill is saved) and start the next one from zero. */
async function startTrip(reverse) {
  if (paymentOpen()) { setPrompt(`${t("pay_first")} (${state.pay.batch_id})`, "error"); $("tripDialog").close(); return; }
  try {
    const r = await api("/api/trips/new", { route_id: state.routeId, reverse_route: reverse });
    $("tripDialog").close();
    state.trip = { route: r.route_id, reserved: 0 };            // booked seats belong to a trip
    state.tripInfo = r.trip;
    changeRoute(r.route_id, 0);                                   // Stop 1 of the new journey
    setPrompt(u("trip_started", { n: r.trip.trip_no, from: r.trip.from, to: r.trip.to }), "good");
    splash(`TRIP #${r.trip.trip_no} · ${r.trip.from} → ${r.trip.to}`);
    loadSummary();
  } catch (e) { setPrompt(e.message, "error"); }
}
/** SIMULATED MeeTicket pass check: the conductor looks at the pass and logs the result. */
async function passCheck(result) {
  try {
    const r = await api("/api/passes/check", { route_id: state.routeId, stop_index: state.stopIndex, result });
    $("passDialog").close();
    setPrompt(u(result === "valid" ? "pass_ok_prompt" : "pass_bad_prompt", { id: r.check_id }),
      result === "valid" ? "good" : "ask");
    loadTrip(); loadSummary();
  } catch (e) { setPrompt(e.message, "error"); }
}

/** Seat occupancy - only for reservation buses (Deluxe, Super Luxury, Rajadhani,
 * Lahari sleeper, Airavat, ...). Local buses have no booked seats, so no bar. */
function refreshLoad() {
  clearTimeout(loadTimer);
  const bar = $("loadBar");
  if (!state.trip || state.trip.route !== state.routeId) state.trip = { route: state.routeId, reserved: 0 };
  if (!state.routes.length || !service().reservation) { bar.hidden = true; return; }
  loadTimer = setTimeout(async () => {
    try {
      const r = await api(`/api/occupancy?route_id=${encodeURIComponent(state.routeId)}` +
        `&service=${encodeURIComponent(state.service)}&stop_index=${state.stopIndex}` +
        `&since=0&reserved=${state.trip.reserved || 0}`);
      if (!r.tracked) { bar.hidden = true; return; }
      bar.hidden = false;
      state.capacity = r.capacity;
      $("loadTaken").textContent = r.taken;
      $("loadCap").textContent = r.capacity;
      $("bookedBtn").textContent = u("booked", { n: r.reserved });
      $("loadFill").style.width = Math.min(100, r.percent) + "%";
      $("loadMeter").setAttribute("aria-valuenow", String(Math.min(100, r.percent)));
      $("loadStatus").textContent = u(r.status);
      $("loadStatus").className = "crowd";
      bar.title = u("seat_title", { taken: r.taken, cap: r.capacity, booked: r.reserved,
        onbus: r.on_bus_tickets, free: r.free }) + " — " + u("load_note");
      $("loadBar").className = "load " + r.status;
    } catch (e) { /* load bar is informational */ }
  }, 120);
}

async function loadRecent() {
  try {
    const { recent } = await api("/api/tickets");
    const list = $("recent");
    if (!recent.length) { list.replaceChildren(el("li", { class: "muted" }, u("no_tickets"))); return; }
    list.replaceChildren(...recent.map((r) => el("li", { class: r.status === "cancelled" ? "cancelled" : "" },
      el("div", { class: "r-top" }, el("b", { class: "mono" }, r.batch_id), el("span", { class: "mono" }, rupees(r.total))),
      el("span", {}, `${r.from_stop} → ${r.to_stop}`),
      el("span", { class: "muted" }, r.items.map((i) => `${i.count}× ${i.label}`).join(", ") +
        ` · ${{ voice: u("by_voice_m"), manual: u("by_keypad_m"), card: u("by_card_m") }[r.method] || r.method} · ${r.created_at.slice(11, 16)}${r.status === "cancelled" ? " · cancelled"
          : " · " + payLabel(r.payment_state)}`))));
  } catch (e) { /* drawer list is optional */ }
}

/* ====================== 7b. TABS + VOICE ORB ====================== */
/** Bottom navigation: show one tab, hide the others. */
function showTab(name) {
  if (!document.getElementById("tab-" + name)) return;
  state.tab = name;
  document.body.dataset.tab = name;
  document.querySelectorAll(".tab").forEach((t) => { t.hidden = t.dataset.tab !== name; });
  document.querySelectorAll(".nav-btn").forEach((b) => {
    if (b.dataset.go === name) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (name === "home") renderRadar();          // badge position needs a visible layout
  if (name === "tickets") loadRecent();
  if (name === "summary") loadSummary();
  window.scrollTo(0, 0);
}

/** Line-art orb behind the mic: thin wavy rings, r(θ) = R + a·sin(kθ + φ). Decorative only. */
/** Dotted globe behind the mic: small purple dots on a slowly turning sphere.
 *  While the mic is listening the globe spins faster and the dots ripple like a voice wave.
 *  Decorative only (canvas, aria-hidden); a still globe when the user prefers less motion. */
function buildOrb() {
  const canvas = $("orb"), ctx = canvas.getContext("2d");
  const still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const N = 300, dots = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < N; i++) {                      // even spread over a sphere (Fibonacci)
    const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = golden * i;
    dots.push({ x: Math.cos(th) * r, y, z: Math.sin(th) * r, seed: (i * 9301 + 49297) % 233280 / 233280 });
  }
  let angle = 0, last = 0, energy = 0;
  function size() {
    const css = canvas.clientWidth || 236, dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(css * dpr)) { canvas.width = canvas.height = Math.round(css * dpr); }
    return { css, dpr };
  }
  function frame(t) {
    const { css, dpr } = size();
    const dt = last ? Math.min(0.05, (t - last) / 1000) : 0; last = t;
    const listening = document.body.classList.contains("recording");
    energy += ((listening ? 1 : 0) - energy) * Math.min(1, dt * 4);       // smooth in / out
    angle += dt * (0.25 + 1.6 * energy);
    const c = css / 2, R = css * 0.43;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, css, css);
    // soft violet glow and rim, like a lit globe
    const g = ctx.createRadialGradient(c, c, R * 0.55, c, c, R * 1.12);
    g.addColorStop(0, "rgba(139,92,246,0)"); g.addColorStop(0.8, `rgba(139,92,246,${0.10 + 0.12 * energy})`);
    g.addColorStop(1, "rgba(139,92,246,0)");
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(c, c, R * 1.12, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = `rgba(167,139,250,${0.45 + 0.4 * energy})`; ctx.lineWidth = 1.4;
    ctx.beginPath(); ctx.arc(c, c, R * 1.02, 0, Math.PI * 2); ctx.stroke();
    const cos = Math.cos(angle), sin = Math.sin(angle), tilt = 0.35, ct = Math.cos(tilt), st = Math.sin(tilt);
    for (const d of dots) {
      let x = d.x * cos + d.z * sin, z = -d.x * sin + d.z * cos, y = d.y;
      const y2 = y * ct - z * st; z = y * st + z * ct; y = y2;               // tilt like a globe
      // voice ripple: each dot breathes out and in at its own phase
      const wave = 1 + energy * 0.09 * Math.sin(t / 140 + d.seed * 12 + d.y * 4);
      const px = c + x * R * wave, py = c + y * R * wave;
      const front = (z + 1) / 2;                                              // 0 back … 1 front
      // deep violet in front, pale lilac behind (depth)
      ctx.fillStyle = `rgba(${Math.round(196 - 72 * front)},${Math.round(181 - 123 * front)},${Math.round(253 - 16 * front)},${0.25 + 0.7 * front})`;
      ctx.beginPath(); ctx.arc(px, py, 0.8 + 1.4 * front + energy * 0.6 * front, 0, Math.PI * 2); ctx.fill();
    }
    if (!still) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

/* ====================== 8. DRAWER, LANGUAGE, START-UP ====================== */
// Sample commands. "at" sets the route + current stop first, so each one works.
const SAMPLES = [
  // Telangana
  { text: "Two Mahalakshmi, one full, CBIT", at: ["505", 0] },
  { text: "రెండు మహాలక్ష్మి ఒక ఫుల్ నార్సింగి", at: ["505", 0] },
  { text: "ఇద్దరు లేడీస్ లంగర్ హౌస్", at: ["505", 0] },
  { text: "दो महालक्ष्मी एक फुल सीबीआईटी", at: ["505", 0] },
  { text: "Three full ticket Tarnaka to Lakdikapul", at: ["113M", 0] },
  { text: "two half one full Shankarpally", at: ["505", 0] },
  { text: "rendu ladies oka full MGBS", at: ["NLG-MGBS", 0] },
  { text: "ఒక మహాలక్ష్మి ఒక ఫుల్ మిర్యాలగూడ", at: ["NLG-MLG", 0] },
  { text: "two t24", at: ["505", 0] },
  // Karnataka and Andhra Pradesh
  { text: "two shakti one full Majestic", at: ["MYS-BLR", 0] },
  { text: "one shakti Hebbal", at: ["500D", 0] },
  { text: "two full Bhadrachalam berths L1 and U1", at: ["MGBS-BDC", 0] },
  { text: "two full airport", at: ["PUSHPAK", 0] },
  { text: "రెండు స్త్రీ శక్తి విజయవాడ", at: ["GNT-VJA", 0] },
  // Commands
  { text: "switch route to 505", at: ["NLG-MGBS", 0] }, { text: "log delay 10 minutes" },
  { text: "OK" }, { text: "cancel last" }, { text: "lekka" },
];

/** One-tap pass: read a real NFC tag where the browser allows it (Chrome on
 * Android, Web NFC), otherwise simulate the tap. The tag is NOT verified as a
 * pass - it only pre-selects the free-scheme ticket. Then the mic opens so the
 * conductor just says the stop. */
async function nfcPassTap() {
  showTab("home");
  const done = () => {
    setCardMode(true);
    speak("nfc");
    const sup = speechSupport();
    if (sup.ok && !session) startListening("tap");          // tap pass + speak the stop
  };
  if (!("NDEFReader" in window)) { setPrompt(u("nfc_sim"), "ask"); done(); return; }
  try {
    const reader = new NDEFReader(), stop = new AbortController();
    setPrompt(u("nfc_wait"), "ask");
    const timer = setTimeout(() => stop.abort(), 8000);
    await reader.scan({ signal: stop.signal });
    reader.onreading = () => { clearTimeout(timer); stop.abort(); done(); };
    reader.onreadingerror = () => { clearTimeout(timer); stop.abort(); setPrompt(u("nfc_sim"), "ask"); done(); };
  } catch (e) { setPrompt(u("nfc_sim"), "ask"); done(); }
}

function setCardMode(on) {
  state.cardMode = on;
  $("cardMode").hidden = !on;
  if (on) { setPrompt(t("card"), "ask"); speak("card"); }
}

const KN_TYPES = { t24: "ಟಿ-24 ನಾನ್ ಎಸಿ", t24_ac: "ಟಿ-24 ಎಸಿ", upgrade: "ಪಾಸ್ ಅಪ್‌ಗ್ರೇಡ್",
  luggage: "ಲಗೇಜ್", excess: "ಹೆಚ್ಚುವರಿ ದರ", penalty: "ದಂಡ" };
/** Tap-to-add tickets: journey tickets first, passes & add-ons in a second row. */
function renderKeypad() {
  const svc = service(), sc = stateCfg();
  const pill = (ty) => {
    const n = state.keypad[ty.id] || 0;
    const name = { full: u("p_full"), half: u("p_half"), senior: u("p_senior"), student: u("p_student"),
      mahalakshmi: u("p_free", { scheme: schemeName(sc) }) }[ty.id]
      || (state.uiLang === "te" && ty.te) || (state.uiLang === "kn" && KN_TYPES[ty.id]) || typeInfo(ty.id).label;
    // Will the server accept this ticket on the selected bus? (it decides; this only warns)
    const bad = ty.id === "mahalakshmi" ? svc.mahalakshmi !== "free"
      : ty.valid_on ? !ty.valid_on.includes(state.service) : false;
    const price = ty.price ? ` ₹${ty.price}` : "";
    const btn = el("button", { type: "button", class: "pill" + (n ? " on" : "") + (bad ? " bad" : ""),
      title: bad ? u("not_on_this_bus", { service: svc.label }) : "",
      onclick: () => { state.keypad[ty.id] = Math.min(60, n + 1); renderKeypad(); } },
      name + price, ...(n ? [el("b", { class: "pill-n" }, String(n))] : []));
    const minus = n ? [el("button", { type: "button", class: "pill-minus", "aria-label": "−1 " + name,
      onclick: () => { state.keypad[ty.id] = n - 1; renderKeypad(); } }, "−")] : [];
    return el("span", { class: "pill-wrap" }, btn, ...minus);
  };
  // Step 1: + / − steppers for the everyday tickets (Senior is not offered in Telangana).
  const hidden = stateCfg().hidden_types || [];
  const stepper = (id) => {
    const ty = state.types.find((x) => x.id === id), n = state.keypad[id] || 0;
    const name = { full: u("p_full"), half: u("p_half"), student: u("p_student"), senior: u("p_senior"),
      mahalakshmi: u("p_free", { scheme: schemeName(sc) }) }[id];
    const bad = id === "mahalakshmi" && svc.mahalakshmi !== "free";
    const set = (v) => { state.keypad[id] = Math.max(0, Math.min(60, v)); renderKeypad(); };
    return el("div", { class: "stepper" + (n ? " on" : "") + (bad ? " bad" : ""),
      title: bad ? u("not_on_this_bus", { service: svc.label }) : "" },
      el("span", { class: "st-name" }, name),
      el("button", { type: "button", "aria-label": "−1 " + name, onclick: () => set(n - 1), ...(n ? {} : { disabled: "" }) }, "−"),
      el("output", { "aria-live": "polite" }, String(n)),
      el("button", { type: "button", "aria-label": "+1 " + name, onclick: () => set(n + 1) }, "+"));
  };
  const sellable = (id) => id === "mahalakshmi" ? svc.mahalakshmi === "free"
    : id === "student" ? svc.student === "free"
    : id === "senior" ? false                        // no verified senior concession anywhere
    : svc.fare_verified !== false;                   // full / half need a published fare
  const ids = ["full", "half", "mahalakshmi", "student", "senior"]
    .filter((id) => state.types.some((x) => x.id === id) && !hidden.includes(id) && sellable(id));
  for (const id of Object.keys(state.keypad)) if (["full", "half", "mahalakshmi", "student", "senior"].includes(id) && !ids.includes(id)) delete state.keypad[id];
  $("keypad").replaceChildren(...ids.map(stepper),
    ...(svc.fare_verified === false ? [el("p", { class: "keypad-note" }, ids.length ? u("only_free", { scheme: schemeName(sc) }) : u("w_no_fare_bus"))] : []));
  $("keypadSpecial").replaceChildren(...state.types.filter((t) => t.group === "special"
    && (!t.valid_on || t.valid_on.includes(state.service))).map(pill));
  renderKeypadDest();
}
/** Pair-fare buses (Pushpak, Lahari) only sell the reported stop pairs. */
function hasFare(from, to) {
  const svc = service(), pairs = svc.pairs;
  if (svc.max_km && route().stops[to].km - route().stops[from].km > svc.max_km) return false;   // Metro Deluxe: 20 km
  if (!pairs) return true;
  const a = route().stops[from].id, b = route().stops[to].id;
  return pairs.some(([x, y]) => x === a && y === b);
}
function renderKeypadDest() {
  const sel = $("keypadDest"), prev = sel.value, last = route().stops.length - 1;
  document.querySelectorAll(".route-mode button").forEach((b) =>
    b.setAttribute("aria-checked", String(b.dataset.mode === state.routeMode)));
  // Step 2: destinations - every stop ahead (Regular) or only the terminus (Non-Stop).
  sel.replaceChildren(el("option", { value: String(state.stopIndex) }, u("no_dest")),
    ...route().stops.map((s, i) => i).filter((i) => i > state.stopIndex)
    .filter((i) => state.routeMode !== "nonstop" || i === last)
    .filter((i) => hasFare(state.stopIndex, i))
    .map((i) => el("option", { value: String(i) }, route().stops[i].name)));
  if (!prev || prev === String(state.stopIndex)) sel.selectedIndex = sel.options.length > 1 ? 1 : 0;
  if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
}

/** Voice language: what the mic listens for and the replies it speaks. */
function setLang(lang) {
  state.lang = lang;
  $("voiceLang").value = lang;
  if (!session) { $("micLabel").textContent = t("hold"); $("micSub").textContent = t("sub"); }
  renderRoute(); renderReceipt(); saveSettings();
}
/** EN | తెలుగు switch: the screen language, and the voice follows it. */
function setUiLang(lang) {
  state.uiLang = lang;
  applyUi();
  renderRouteOptions();
  renderKeypad();
  setLang(lang);
  renderPay();
  loadSummary(); loadRecent();
}

function setupControls() {
  $("routeSelect").addEventListener("change", (e) => changeRoute(e.target.value));
  $("stateSelect").addEventListener("change", (e) => changeState(e.target.value));
  setupRadarTips();
  $("prevStop").addEventListener("click", () => moveStop(-1));
  $("nextStop").addEventListener("click", () => moveStop(1));
  $("categorySelect").addEventListener("change", (e) => changeCategory(e.target.value));
  $("serviceSelect").addEventListener("change", (e) => changeService(e.target.value));
  $("endTripBtn").addEventListener("click", openTripDialog);
  $("tripReturnBtn").addEventListener("click", () => startTrip(true));
  $("tripSameBtn").addEventListener("click", () => startTrip(false));
  $("tripClose").addEventListener("click", () => $("tripDialog").close());
  $("passCheckBtn").addEventListener("click", () => { showTab("home"); $("passDialog").showModal(); });
  $("passClose").addEventListener("click", () => $("passDialog").close());
  $("passValidBtn").addEventListener("click", () => passCheck("valid"));
  $("passInvalidBtn").addEventListener("click", () => passCheck("invalid"));
  // Impact & metrics: a native <dialog> (Esc closes it; focus returns to the button).
  const impact = $("impactDialog");
  $("impactBtn").addEventListener("click", () => { if (!impact.open) impact.showModal(); });
  $("impactClose").addEventListener("click", () => impact.close());
  impact.addEventListener("click", (e) => {                     // tap on the dimmed backdrop
    const r = impact.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) impact.close();
  });
  $("chargeFullBtn").addEventListener("click", chargeFullFare);
  $("cashBtn").addEventListener("click", () => payAction("cash"));
  $("upiBtn").addEventListener("click", () => payAction("upi_verified"));
  $("payDoneBtn").addEventListener("click", () => { state.pay = null; renderPay(); });
  $("discardBtn").addEventListener("click", () => runCommand("reject"));
  $("cancelLastBtn").addEventListener("click", cancelLast);
  document.querySelectorAll(".nav-btn").forEach((b) =>
    b.addEventListener("click", () => showTab(b.dataset.go)));
  $("cardTap").addEventListener("click", () => { showTab("home"); setCardMode(true); });
  $("nfcBtn").addEventListener("click", nfcPassTap);
  $("bookedBtn").addEventListener("click", () => {        // from the reservation chart
    const raw = prompt(u("booked_ask", { max: state.capacity }), String((state.trip && state.trip.reserved) || 0));
    const n = parseInt(raw, 10);
    if (raw === null || Number.isNaN(n)) return;
    state.trip.reserved = Math.max(0, Math.min(state.capacity, n));
    saveSettings(); refreshLoad();
  });
  document.querySelectorAll(".ui-lang button").forEach((b) => b.addEventListener("click", () => setUiLang(b.dataset.ui)));
  $("voiceLang").addEventListener("change", (e) => setLang(e.target.value));
  $("cardCancel").addEventListener("click", () => setCardMode(false));
  $("keypadGo").addEventListener("click", () => {
    const tickets = Object.fromEntries(Object.entries(state.keypad).filter(([, n]) => n > 0));
    const to = parseInt($("keypadDest").value, 10);
    if (!Object.keys(tickets).length || Number.isNaN(to)) { setPrompt(u("keypad_error"), "error"); return; }
    priceOrder(state.stopIndex, to, tickets, "manual", "[keypad]");
    state.keypad = {}; renderKeypad();          // fresh counters for the next passenger
  });
  $("keypadClear").addEventListener("click", () => { state.keypad = {}; state.seats.sel = []; renderKeypad(); renderSeats(); });
  document.querySelectorAll(".route-mode button").forEach((b) => b.addEventListener("click", () => {
    state.routeMode = b.dataset.mode; renderKeypadDest(); }));
  ["payCashBtn", "payUpiBtn", "payCardBtn"].forEach((id) =>
    $(id).addEventListener("click", () => printReceipt($(id).dataset.mode)));
  $("printFreeBtn").addEventListener("click", () => printReceipt());
  $("cardPaidBtn").addEventListener("click", () => payAction("card"));
  $("typedForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("typedInput").value.trim();
    if (text) { showTab("home"); sendParse([{ text, confidence: 1 }], "typed"); }
  });
  $("samples").replaceChildren(...SAMPLES.map((s) =>
    el("button", { type: "button", class: "chip", onclick: () => {
      if (s.at && (s.at[0] !== state.routeId || s.at[1] !== state.stopIndex)) changeRoute(s.at[0], s.at[1]);
      $("typedInput").value = s.text;
      showTab("home");
      sendParse([{ text: s.text, confidence: 1 }], "typed");
    } }, s.text + (s.at ? `  · ${s.at[0]}` : ""))));
  $("resetBtn").addEventListener("click", async () => {
    if (!confirm(u("reset_confirm"))) return;
    await api("/api/reset", {}); clearReceipt(); clearPending(); loadSummary(); loadRecent(); refreshLoad();
    setPrompt(u("reset_done"));
  });
}

function startupChecks() {
  const notes = [];
  const sup = speechSupport();
  if (/\bEdg\//.test(navigator.userAgent))
    notes.push("You're using Microsoft Edge. Edge's speech recognition often fails for Telugu and Hindi - <b>please use Google Chrome</b> for voice.");
  if (!sup.ok) notes.push(sup.msg);
  if (!navigator.onLine) notes.push("You're offline. Voice needs internet (Chrome sends audio to Google's speech service). The keypad still works.");
  if (notes.length) showBanner(notes.join("<br>"));
  window.addEventListener("offline", () => showBanner("You're offline. Voice needs internet - use the keypad meanwhile."));
  window.addEventListener("online", () => { $("banner").hidden = true; });
  if ("speechSynthesis" in window) speechSynthesis.getVoices();   // start loading voices early
}

async function init() {
  loadSettings();
  setupMic(); setupControls();
  try {
    const cfg = await api("/api/routes");
    state.routes = cfg.routes; state.types = cfg.ticket_types; state.services = cfg.services;
    state.fareNote = cfg.fare_note; state.cancelWindow = cfg.cancel_window_seconds;
    state.capacity = cfg.bus_capacity || 50;
    state.upi = cfg.upi || state.upi;
    state.states = cfg.states || [];
    if (!state.routes.some((r) => r.id === state.routeId)) { state.routeId = cfg.default_route || state.routes[0].id; state.stopIndex = 0; }
    state.stateId = route().state || cfg.default_state || "TG";
  } catch (e) {
    showBanner(e.message);
    return;
  }
  $("stateSelect").replaceChildren(...state.states.map((s) =>
    el("option", { value: s.id, title: s.rtc }, s.name)));
  renderRouteOptions();
  $("fareNote").textContent = state.fareNote;
  applyUi();
  renderKeypad();
  buildOrb();
  loadTrip();
  splash();
  setLang(state.lang);
  startupChecks();
  loadSummary(); loadRecent();
}

document.addEventListener("DOMContentLoaded", init);
