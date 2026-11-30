/* Prayana Vaani - frontend (vanilla JS, no libraries).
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
  en: { code: "en-IN", name: "English", flag: "flag-gb.svg" },
};
const TAP_THRESHOLD_MS = 300;   // shorter press = "tap once" mode
const SILENCE_MS = 1600;        // tap mode stops after this much silence
const FIRST_WORD_MS = 5000;     // ...but gives you 5 s to start speaking
const MAX_LISTEN_MS = 12000;    // never listen longer than 12 s

const state = {
  routes: [], types: [], services: [], fareNote: "", cancelWindow: 30,
  states: [], stateId: "TG",   // per-state config from /api/routes (TG, KA, AP, ...)
  routeId: "R39", stopIndex: 0, service: null, lang: "te",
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
    if (typeof saved.routeId === "string") state.routeId = saved.routeId;
    if (Number.isInteger(saved.stopIndex)) state.stopIndex = saved.stopIndex;
    if (typeof saved.service === "string") state.service = saved.service;   // checked in renderRoute
  } catch (e) { /* private mode or blocked storage: just use defaults */ }
}
function saveSettings() {
  try {
    localStorage.setItem("pv-settings", JSON.stringify({
      lang: state.lang, routeId: state.routeId, stopIndex: state.stopIndex, service: state.service }));
  } catch (e) { /* ignore */ }
}

/* ====================== 2. TRANSLATIONS ====================== */
const T = {
  en: {
    ready: "{to}, {amount}. Say OK to print.", free: "free", rupees: "{n} rupees",
    which_stop: "Which stop?", which_type: "Which ticket type?", which_one: "Which one?",
    did_you_mean: "Did you mean one of these?", printed: "Ticket saved.", discarded: "Discarded.",
    cancelled: "Last ticket cancelled.", cancel_late: "Too late to cancel.",
    nothing_cancel: "Nothing to cancel.", nothing_print: "Nothing to print.",
    not_on_route: "{stop} is not on this route.", not_ahead: "{stop} is not ahead of the bus.",
    same_stop: "The bus is at {stop} now - the destination must be a later stop.",
    boarding_passed: "The bus has already left {stop}.", not_understood: "Sorry, please say again.",
    no_speech: "I didn't hear anything.", summary: "{n} tickets today, {cash} rupees cash.",
    card: "Card OK. Say the stop.", hold: "Hold or tap to speak", sub: "Space bar works too",
    listening: "Listening… Speak stop & passengers", thinking: "Understanding…",
    free_invalid: "{type} is not valid on {service}. Charge full fare?", say_stop: "Say the stop again.",
    needs_check: "Needs verification. Ticket not issued.",
    collect: "Collect {amount} rupees. Cash or UPI.", pay_first: "Finish the previous payment first.",
    half_or_off: "Did you mean Half Ticket?",
  },
  te: {
    ready: "{to}, {amount}. ప్రింట్ కోసం సరే అనండి.", free: "ఉచితం", rupees: "{n} రూపాయలు",
    which_stop: "ఏ స్టాప్?", which_type: "ఏ టికెట్?", which_one: "ఏది?",
    did_you_mean: "వీటిలో ఏది?", printed: "టికెట్ సేవ్ అయింది.", discarded: "తీసేశాం.",
    cancelled: "చివరి టికెట్ రద్దు అయింది.", cancel_late: "రద్దు సమయం అయిపోయింది.",
    nothing_cancel: "రద్దు చేయడానికి ఏమీ లేదు.", nothing_print: "ప్రింట్ చేయడానికి ఏమీ లేదు.",
    not_on_route: "{stop} ఈ రూట్‌లో లేదు.", not_ahead: "{stop} ముందు లేదు.",
    same_stop: "బస్ ఇప్పుడు {stop} లోనే ఉంది. తర్వాతి స్టాప్ చెప్పండి.",
    boarding_passed: "బస్సు {stop} దాటిపోయింది.", not_understood: "క్షమించండి, మళ్ళీ చెప్పండి.",
    no_speech: "ఏమీ వినిపించలేదు.", summary: "ఈరోజు {n} టికెట్లు, {cash} రూపాయలు.",
    card: "కార్డ్ సరే. స్టాప్ చెప్పండి.", hold: "నొక్కి మాట్లాడండి", sub: "Hold or tap to speak · Space",
    listening: "Listening… Speak stop & passengers", thinking: "అర్థం చేసుకుంటోంది…",
    free_invalid: "{service} బస్సులో {type} చెల్లదు. ఫుల్ టికెట్ ఇవ్వాలా?", say_stop: "స్టాప్ మళ్ళీ చెప్పండి.",
    needs_check: "ధృవీకరణ అవసరం. టికెట్ ఇవ్వలేదు.",
    collect: "{amount} రూపాయలు తీసుకోండి. నగదు లేదా యూపీఐ.", pay_first: "ముందు గత టికెట్ డబ్బు తీసుకోండి.",
    half_or_off: "హాఫ్ టికెట్ అనా?",
  },
  hi: {
    ready: "{to}, {amount}. प्रिंट के लिए ओके बोलिए.", free: "मुफ्त", rupees: "{n} रुपये",
    which_stop: "कौन सा स्टॉप?", which_type: "कौन सा टिकट?", which_one: "कौन सा?",
    did_you_mean: "इनमें से कौन सा?", printed: "टिकट सेव हो गया.", discarded: "हटा दिया.",
    cancelled: "आखिरी टिकट रद्द हो गया.", cancel_late: "रद्द करने का समय खत्म.",
    nothing_cancel: "रद्द करने को कुछ नहीं.", nothing_print: "प्रिंट करने को कुछ नहीं.",
    not_on_route: "{stop} इस रूट पर नहीं है.", not_ahead: "{stop} आगे नहीं है.",
    same_stop: "बस अभी {stop} पर ही है. आगे का स्टॉप बोलिए.",
    boarding_passed: "बस {stop} से निकल चुकी है.", not_understood: "माफ़ कीजिए, फिर से बोलिए.",
    no_speech: "कुछ सुनाई नहीं दिया.", summary: "आज {n} टिकट, {cash} रुपये.",
    card: "कार्ड ठीक है. स्टॉप बोलिए.", hold: "दबाकर बोलिए", sub: "Hold or tap to speak · Space",
    listening: "Listening… Speak stop & passengers", thinking: "समझ रहा है…",
    free_invalid: "{service} में {type} मान्य नहीं. फुल टिकट दें?", say_stop: "स्टॉप फिर से बोलिए.",
    needs_check: "सत्यापन ज़रूरी. टिकट जारी नहीं हुआ.",
    collect: "{amount} रुपये लीजिए. नकद या यूपीआई.", pay_first: "पहले पिछला भुगतान पूरा कीजिए.",
    half_or_off: "क्या हाफ टिकट?",
  },
};
function t(key, vars = {}, lang = state.lang) {
  let s = (T[lang] && T[lang][key]) || T.en[key] || key;
  for (const [k, v] of Object.entries(vars)) s = s.replace("{" + k + "}", v);
  return s;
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
  catch (e) { throw new Error("Can't reach the Prayana Vaani server. Is it running?"); }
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
  return lang === "te" ? stop.te : lang === "hi" ? stop.hi : stop.name;
}
function typeInfo(id) {
  const info = state.types.find((x) => x.id === id) || { label: id };
  if (id !== "mahalakshmi") return info;
  const sch = stateCfg().scheme;     // same ticket type, the state's own scheme name
  return { ...info, label: sch.name, short: sch.short, te: sch.te || info.te, hi: sch.hi || info.hi };
}

/** Speak a short reply. Falls back to English when there is no voice for the language. */
function speak(key, vars = {}) {
  if (!("speechSynthesis" in window)) return;
  try {
    const voices = speechSynthesis.getVoices();
    let lang = state.lang;
    const code = LANGS[lang].code;
    let voice = voices.find((v) => v.lang === code) ||
                voices.find((v) => v.lang.toLowerCase().startsWith(lang));
    if (!voice && voices.length && lang !== "en") {            // no Telugu/Hindi voice
      lang = "en";
      voice = voices.find((v) => v.lang === "en-IN") || voices.find((v) => v.lang.startsWith("en"));
      if (vars.toStop) vars.to = vars.toStop.name;                // English stop name
    }
    const u = new SpeechSynthesisUtterance(t(key, vars, lang));
    u.lang = voice ? voice.lang : LANGS[lang].code;
    if (voice) u.voice = voice;
    u.rate = 1.05;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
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
  sleeper: "Sleeper bus", premium: "Premium bus" };
/** Bus-category icon from the sprite in index.html. */
function svcIcon(name, cls = "svc-icon") {
  const n = document.createElementNS(SVGNS, "svg");
  n.setAttribute("class", cls); n.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(SVGNS, "use");
  u.setAttribute("href", "#i-" + (CATEGORY_NAME[name] || name === "scheme" ? name : "intercity"));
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
  if (!r.services.includes(state.service))      // only buses that run here; prefer one with a sourced fare
    state.service = r.services.find((id) => service(id).fare_verified) || r.services[0];
  const stop = stopAt(state.stopIndex);
  if (r.state && r.state !== state.stateId) { state.stateId = r.state; renderRouteOptions(); }
  const sc = stateCfg();
  $("stateSelect").value = sc.id;
  $("schemeText").textContent = `${sc.scheme.name} · free for women`;
  $("stateBadge").replaceChildren(stateBadge(sc));
  $("hdrState").replaceChildren(stateBadge(sc), sc.rtc);
  $("cardScheme").textContent = sc.scheme.name;
  $("routeSelect").value = r.id;
  $("stopName").textContent = stop.name;
  $("stopLocal").textContent = state.lang === "en" ? stop.te : localName(stop);
  $("stopCode").textContent = state.stopIndex === lastI
    ? `STOP ${lastI + 1}/${lastI + 1} · TERMINUS`
    : `STOP ${state.stopIndex + 1}/${r.stops.length} · ${stop.km} km`;
  $("prevStop").disabled = state.stopIndex === 0;
  $("nextStop").disabled = state.stopIndex >= lastI;
  $("serviceChips").replaceChildren(...r.services.map((id) => {
    const svc = service(id);
    return el("button", { type: "button", role: "radio", "aria-checked": String(id === state.service),
      class: svc.fare_verified ? "" : "no-fare",
      title: (CATEGORY_NAME[svc.icon] || "") + (svc.fare_verified ? "" : " · no published fare found, so tickets cannot be issued on this category"),
      onclick: () => changeService(id) },
      svcIcon(svc.icon), svc.label,
      el("span", { class: "free-tag" }, !svc.fare_verified ? "No fare source"
        : svc.fare_partial ? (svc.mahalakshmi === "free" ? `${sc.scheme.name} free · 1 trip priced` : "1 trip priced")
        : svc.mahalakshmi === "free" ? `${sc.scheme.name} free` : svc.mahalakshmi === "pays" ? "All pay" : `${sc.scheme.name}: check`));
  }));
  renderKeypadDest();
  renderRadar();
  saveSettings();
}
function moveStop(step) {
  state.stopIndex += step;
  renderRoute();
  if (state.stopIndex === route().stops.length - 1)       // nothing ahead to ticket
    setPrompt(`${stopAt(state.stopIndex).name} is the last stop. Tap ⇄ for the return trip.`, "ask");
  const rc = state.receipt;
  if (rc && !rc.printed && rc.order.from_index < state.stopIndex) clearReceipt();
}
/** Route dropdown shows only the selected state's corridors (data-driven). */
function renderRouteOptions() {
  const mine = state.routes.filter((r) => (r.state || "TG") === state.stateId);
  const city = state.stateId === "TG" ? "Hyderabad city" : state.stateId === "KA" ? "Bengaluru city (BMTC)" : "City";
  const group = (kind, label) => {
    const rs = mine.filter((r) => r.kind === kind);
    return rs.length ? [el("optgroup", { label }, ...rs.map((r) => el("option", { value: r.id }, r.name)))] : [];
  };
  $("routeSelect").replaceChildren(...group("city", city), ...group("district", "District / long distance"));
}
function changeState(id) {
  const sc = stateCfg(id);
  state.stateId = sc.id;
  renderRouteOptions();
  renderKeypad();                              // scheme name on the keypad row
  const first = state.routes.find((r) => r.id === sc.default_route) || state.routes.find((r) => r.state === sc.id);
  if (first) changeRoute(first.id);
  setPrompt(`${sc.name} · ${sc.rtc}. Free scheme for women: ${sc.scheme.name}.`);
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
    setPrompt(`${svc.label}: no published fare was found, so tickets cannot be issued on it yet. Pick another bus category.`, "ask");
  const rc = state.receipt;
  if (rc && !rc.printed) priceOrder(rc.order.from_index, rc.order.to_index, ticketsOf(rc.order), rc.method, rc.transcript);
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
  rec.lang = LANGS[state.lang].code;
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
  document.body.classList.add("recording");
  $("mic").classList.add("recording");
  $("mic").setAttribute("aria-pressed", "true");
  $("micLabel").textContent = t("listening");
  $("micSub").textContent = mode === "tap" ? "Tap again to stop" : "Release to send";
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
    if (s.error && errors[s.error]) setPrompt(errors[s.error], "error");
    else if (s.error !== "aborted") { setPrompt(t("no_speech"), "error"); }
    state.radarHint = null;
    renderRadar();
    return;
  }
  renderRadar();
  sendParse(alts, "voice");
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
    $("micSub").textContent = "Tap again to stop";
    armSilenceTimer(session.heardAt ? SILENCE_MS : FIRST_WORD_MS);
  } else {
    stopListening();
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
      const toStop = stopAt(res.order.to_index);
      if (!res.order.printable) {                    // e.g. Mahalakshmi on a Deluxe bus
        const [key, vars] = blockedReason(res.order);
        setPrompt(heard + " ⚠ " + res.order.warnings.map((w) => w.message).join(". "), "ask");
        speak(key, vars);
        break;
      }
      setPrompt(heard + " ✓", "good");
      speak("ready", { to: localName(toStop), toStop, amount: res.order.total ? t("rupees", { n: res.order.total }) : t("free") });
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
      runCommand(res.command);
      break;
    default:
      setPrompt(heard + " → " + t("not_understood"), "error");
      speak("not_understood");
  }
}

function runCommand(cmd) {
  const rc = state.receipt;
  if (cmd === "confirm") {
    if (rc && !rc.printed && !rc.order.printable) { speak(...blockedReason(rc.order)); return; }
    if (rc && !rc.printed) printReceipt();
    else { setPrompt(t("nothing_print")); speak("nothing_print"); }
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

function clearPending() { state.pending = { tickets: null, stop: null, count: null }; setChoices([]); }

/** Price a known trip (keypad, service change) through the same /api/parse. */
async function priceOrder(fromIndex, toIndex, tickets, method, transcript) {
  const from = stopAt(fromIndex), to = stopAt(toIndex);
  const text = fromIndex === state.stopIndex ? to.name : `from ${from.name} to ${to.name}`;
  try {
    const res = await api("/api/parse", {
      text, route_id: state.routeId, current_index: state.stopIndex,
      service: state.service, pending_tickets: tickets });
    debug({ sent: { text, pending_tickets: tickets }, received: res });
    if (res.status === "ok") showReceipt(res.order, method, transcript);
    else setPrompt(t("not_understood"), "error");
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
  $("radarRoute").textContent = `${r.state || "TG"} · ${r.id} · ${stops.length} stops · ${total} km`;

  // What to highlight: a short-lived hint wins over the receipt.
  let target = null, kind = "", badge = null;
  if (hint && hint.kind === "hearing") {
    target = hint.index; kind = "hearing";
    badge = { title: stops[target].name, fare: "…", tag: "hearing" };
  } else if (hint && hint.kind === "pending") {
    target = hint.index; kind = "hearing";
    badge = { title: stops[target].name, fare: "?", tag: "which ticket type?" };
  } else if (hint && hint.kind === "invalid") {
    target = hint.index; kind = "warn";
    const why = { not_on_route: "not on this route", not_ahead: "behind the bus", boarding_passed: "already passed",
      same_stop: "bus is here" }[hint.reason] || "check";
    badge = { title: hint.name, fare: "", tag: why, warn: true, center: target === null };
  } else if (rc) {
    const o = rc.order;
    target = o.to_index;
    kind = rc.printed ? "done" : o.printable === false ? "warn" : "";
    const free = o.total === 0 && o.printable !== false;
    badge = {
      title: o.to, fare: o.printable === false ? "" : free ? "₹0 FREE" : "₹" + o.total, free,
      tag: rc.cancelled ? "cancelled" : rc.printed ? "✓ ticketed · " + rc.printed.batch_id
        : o.printable === false ? ({ free_not_valid: "free ticket not valid", fare_unverified: "fare needs verification",
            eligibility_unverified: "eligibility needs verification" }[o.warnings[0].code] || "check")
        : "say OK to print",
      warn: o.printable === false || rc.cancelled,
    };
  }

  const g = [svg("path", { class: "r-track", d: arcPath(0, 1) })];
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
  const label = listening ? (kind === "hearing" ? "● hearing" : "● listening")
    : hint && hint.kind === "options" ? "which one?"
    : badge && badge.warn ? "check" : rc && rc.printed ? "✓ ticketed" : rc ? "confirm" : "ready";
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
  const where = i === state.stopIndex ? " · bus is here" : i < state.stopIndex ? " · passed" : "";
  tip.replaceChildren(
    Object.assign(document.createElement("b"), { textContent: s.name }),
    Object.assign(document.createElement("small"), { textContent: localName(s, state.lang === "en" ? "te" : state.lang) }),
    Object.assign(document.createElement("small"), { textContent: `Stop ${i + 1}/${r.stops.length} · ${s.km} km${where}` }));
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

function showReceipt(order, method, transcript) {
  // Any change (new sentence, correction, category switch, charge full fare)
  // is a NEW draft with a NEW transaction id. Nothing is saved yet, so no QR.
  state.receipt = { order, method, transcript, printed: null, cancelled: false, txn: newTxnId() };
  state.radarHint = null;
  renderReceipt();
}
function clearReceipt() { state.receipt = null; renderReceipt(); renderRadar(); }

function renderReceipt() {
  const rc = state.receipt;
  $("receiptEmpty").hidden = !!rc;
  $("receiptBody").hidden = !rc;
  if (!rc) return;
  const o = rc.order, toStop = stopAt(o.to_index);
  $("rService").textContent = (o.service_label || service(o.service).label).toUpperCase() + " · " + o.route_id;
  const sc = stateCfg(o.state || state.stateId);
  $("rOrg").textContent = `${sc.name} · ${sc.rtc} route · prototype ticket`;
  $("rStamp").hidden = !rc.printed || rc.cancelled;
  const rsvc = service(o.service);
  $("rBadges").replaceChildren(stateBadge(sc), Object.assign(svcIcon(rsvc.icon), {}));
  $("rBadges").title = `${sc.name} · ${CATEGORY_NAME[rsvc.icon] || ""}`;
  $("rFrom").textContent = o.from;
  $("rTo").textContent = o.to;
  $("rToLocal").textContent = toStop ? (state.lang === "en" ? toStop.te : localName(toStop)) : "";
  $("rStops").textContent = `${o.stops_travelled} stop${o.stops_travelled === 1 ? "" : "s"} · ${o.km} km` +
    (o.stages ? ` · ${o.stages} stage${o.stages === 1 ? "" : "s"}` : "");
  $("rLines").replaceChildren(...o.lines.map((l) => {
    const info = typeInfo(l.type);
    const blocked = l.status !== "free" && l.status !== "paid";
    const note = { free: "free", not_valid: "not valid", eligibility_unverified: "verify eligibility",
                   fare_unverified: "fare unverified" }[l.status] || `${rupees(l.fare_each)} each`;
    return el("li", { class: blocked ? "ineligible" : "" },
      el("span", { class: "badge" }, String(l.count)),
      el("span", { class: "line-name" }, info.label, ...(l.type === "mahalakshmi" ? [svcIcon("scheme", "scheme-mark")] : []),
        el("small", {}, state.lang === "en" ? "" : (info[state.lang] || ""))),
      el("span", { class: "line-fare" }, blocked ? "✗" : rupees(l.total), el("small", {}, note)));
  }));
  $("rTotal").textContent = rupees(o.total);
  const blocked = o.printable === false && !rc.printed;
  $("rWarn").hidden = !blocked;
  if (blocked) $("rWarnText").textContent = o.warnings.map((w) => w.message).join(". ") + ".";
  $("chargeFullBtn").hidden = !o.can_charge_full;      // only when the full fare is known
  $("rFareFlag").textContent = [o.fare_basis, o.half_basis].filter(Boolean).join(" ");
  $("rFree").hidden = !(o.printable !== false && o.total === 0 && !rc.cancelled);
  $("rPrinted").hidden = !rc.printed;
  $("rPrinted").classList.toggle("cancelled", rc.cancelled);
  if (rc.printed) {
    $("rBatch").textContent = rc.printed.batch_id;
    $("rState").textContent = rc.cancelled ? "Cancelled" : "Saved ✓";   // no physical printer
  }
  $("rActions").hidden = !!rc.printed;
  $("rAfter").hidden = !rc.printed || rc.cancelled;
  $("printBtn").disabled = o.printable === false;
  renderRadar();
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
    const type = blockedLine && l.type !== "full" ? "full" : l.type;
    tickets[type] = (tickets[type] || 0) + l.count;
  }
  priceOrder(rc.order.from_index, rc.order.to_index, tickets, rc.method, rc.transcript);
}

async function printReceipt() {
  const rc = state.receipt;
  if (!rc || rc.printed || state.issuing) return;      // double tap: ignored here too
  // One paid ticket at a time: the previous passenger may still be scanning.
  if (rc.order.total > 0 && paymentOpen()) {
    setPrompt(`${t("pay_first")} (${state.pay.batch_id})`, "error"); speak("pay_first"); return;
  }
  state.issuing = true;
  $("printBtn").disabled = true;
  const o = rc.order;
  try {
    // Same txn id on a retry -> the server returns the ticket it already saved.
    const res = await api("/api/tickets", {
      route_id: o.route_id, from_index: o.from_index, to_index: o.to_index, txn_id: rc.txn,
      tickets: ticketsOf(o), method: rc.method, service: o.service, transcript: rc.transcript });
    // The ticket IS saved: its payment is tracked even if the draft view changed meanwhile.
    const needsPayment = res.payment && ["PENDING", "UPI_UNAVAILABLE"].includes(res.payment.state);
    if (needsPayment) {
      state.pay = { batch_id: res.batch_id, payment: res.payment, busy: false, msg: "" };
      renderPay();
    }
    loadSummary(); loadRecent();
    if (state.receipt !== rc) return;      // conductor already started the next draft
    rc.printed = { batch_id: res.batch_id, at: Date.now() };
    rc.order = res.order;                  // the server's price is the real one
    rc.payment = res.payment;
    if (state.cardMode) setCardMode(false);
    renderReceipt();
    if (needsPayment) {
      setPrompt(`${t("printed")} ${res.batch_id} · ₹${res.payment.amount}`, "good");
      speak("collect", { amount: res.total });
    } else {
      setPrompt(`${t("printed")} ${res.batch_id}`, "good");
      speak("printed");
    }
    startCountdown();
  } catch (e) {
    // NOT saved (or unknown): keep the draft and its txn id so a retry is safe.
    if (state.receipt === rc) $("printBtn").disabled = false;
    setPrompt(e.message + " - nothing was lost, tap Issue ticket again.", "error");
  } finally {
    state.issuing = false;
  }
}

/* ---------- payment panel ---------- */
const PAY_LABEL = {
  PENDING: "Awaiting payment", UPI_UNAVAILABLE: "UPI unavailable · cash only",
  PAID_CASH: "Paid · cash", PAID_UPI: "Paid · UPI (verified manually)", NOT_REQUIRED: "No payment needed",
  LEGACY_UNTRACKED: "Older ticket · payment not tracked",
};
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
  $("payState").textContent = PAY_LABEL[pm.state] || pm.state;
  $("payAmount").textContent = "₹" + pm.amount;
  $("payQr").toggleAttribute("hidden", !upi);   // SVG elements have no .hidden property
  if (upi) drawQr($("payQr"), upi.qr); else $("payQr").replaceChildren();   // never keep an old QR
  $("payPayee").textContent = upi ? `${upi.payee_name} · ${upi.vpa}` : "";
  $("payNote").textContent = upi ? upi.label + ". Scanning is not payment - check your UPI app before tapping Payment Verified."
    : pm.state === "UPI_UNAVAILABLE" ? `UPI unavailable (${pm.unavailable_reason}). Collect cash.`
    : pm.state === "PAID_UPI" ? "Verified manually by the conductor - not a payment-gateway confirmation." : "";
  $("payActions").hidden = !open;
  $("cashBtn").disabled = p.busy;
  $("upiBtn").hidden = !upi;
  $("upiBtn").disabled = p.busy;
  $("payDoneBtn").hidden = open;
  const msg = $("payMsg");
  msg.textContent = p.busy ? "Saving…" : p.msg || "";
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
    p.msg = action === "cash" ? "Cash received ✓" : "UPI payment verified by conductor ✓";
    p.msgKind = "good";
    loadSummary(); loadRecent();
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
    loadSummary(); loadRecent();
  } catch (e) { setPrompt(e.message, "error"); }
}

async function loadSummary() {
  try {
    const s = await api("/api/summary");
    $("sTickets").textContent = s.total_tickets;
    $("sCash").textContent = rupees(s.cash);
    const counted = s.by_method.voice + s.by_method.manual + s.by_method.card;
    $("sVoice").textContent = counted ? Math.round(100 * (s.by_method.voice + s.by_method.card) / counted) + "%" : "–";
    $("sTypes").replaceChildren(...state.types.map((ty) =>
      el("span", {}, ty.short + " ", el("b", {}, String(s.by_type[ty.id] || 0)))),
      el("span", {}, "keypad ", el("b", {}, String(s.by_method.manual))),
      el("span", {}, "cash received ", el("b", {}, rupees(s.payments.cash_received))),
      el("span", {}, "UPI verified (manual) ", el("b", {}, rupees(s.payments.upi_verified_manually))),
      el("span", {}, "payment pending ", el("b", {}, rupees(s.payments.pending_amount))),
      el("span", {}, "cancelled ", el("b", {}, String(s.cancelled_batches))));
    return s;
  } catch (e) { return null; }
}

async function loadRecent() {
  try {
    const { recent } = await api("/api/tickets");
    const list = $("recent");
    if (!recent.length) { list.replaceChildren(el("li", { class: "muted" }, "No tickets yet")); return; }
    list.replaceChildren(...recent.map((r) => el("li", { class: r.status === "cancelled" ? "cancelled" : "" },
      el("div", { class: "r-top" }, el("b", { class: "mono" }, r.batch_id), el("span", { class: "mono" }, rupees(r.total))),
      el("span", {}, `${r.from_stop} → ${r.to_stop}`),
      el("span", { class: "muted" }, r.items.map((i) => `${i.count}× ${i.label}`).join(", ") +
        ` · ${{ voice: "by voice", manual: "keypad/typed", card: "card tap" }[r.method] || r.method} · ${r.created_at.slice(11, 16)}${r.status === "cancelled" ? " · cancelled"
          : " · " + (PAY_LABEL[r.payment_state] || r.payment_state)}`))));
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
function buildOrb() {
  const orb = $("orb");
  const groups = [svg("g", {}), svg("g", { class: "rev" })];
  for (let i = 0; i < 18; i++) {
    const R = 62 + (i % 9) * 3.2, a = 9 + (i % 5) * 3, k = 3 + (i % 3), phase = i * 0.37;
    let d = "";
    for (let s = 0; s <= 120; s++) {
      const th = (s / 120) * Math.PI * 2;
      const r = R + a * Math.sin(k * th + phase) + 4 * Math.cos((k + 2) * th - phase);
      d += (s ? "L" : "M") + (r * Math.cos(th)).toFixed(1) + " " + (r * Math.sin(th)).toFixed(1);
    }
    groups[i % 2].append(svg("path", { class: "ring", d: d + "Z" }));
  }
  orb.replaceChildren(...groups);
}

/* ====================== 8. DRAWER, LANGUAGE, START-UP ====================== */
// Sample commands. "at" sets the route + current stop first, so each one works.
const SAMPLES = [
  { text: "Two Mahalakshmi, one senior, CBIT", at: ["R39", 10] },
  { text: "రెండు మహాలక్ష్మి ఒక సీనియర్ కోఠి", at: ["R39", 0] },
  { text: "ఇద్దరు లేడీస్ లంగర్ హౌస్", at: ["R39", 10] },
  { text: "दो महालक्ष्मी एक सीनियर सीबीआईटी", at: ["R39", 10] },
  { text: "Three full ticket Koti to Sun City", at: ["R39", 0] },
  { text: "टू महालक्ष्मी वन सीनियर सीबीआईटी", at: ["R39", 10] },
  { text: "rendu ladies oka full Hanamkonda", at: ["MGBS-WGL", 0] },
  { text: "ముగ్గురు ఫుల్ భువనగిరి", at: ["MGBS-WGL", 0] },
  { text: "do ladies करीमनगर", at: ["JBS-KNR", 0] },
  { text: "two ladies Uppal", at: ["SEC-UPL", 0] },
  { text: "two ladies Warangal", at: ["R39", 10] },
  { text: "two shakti one full Mysuru", at: ["BLR-MYS", 0] },
  { text: "one shakti Mandya", at: ["BLR-MYS", 0] },
  { text: "రెండు స్త్రీ శక్తి గుంటూరు", at: ["VJA-GNT", 0] },
  { text: "OK" }, { text: "cancel last" }, { text: "lekka" },
];

function setCardMode(on) {
  state.cardMode = on;
  $("cardMode").hidden = !on;
  if (on) { setPrompt(t("card"), "ask"); speak("card"); }
}

function renderKeypad() {
  $("keypad").replaceChildren(...state.types.map((ty) => {
    const out = el("output", { id: "kp-" + ty.id, "aria-live": "polite" }, String(state.keypad[ty.id] || 0));
    const change = (d) => () => {
      state.keypad[ty.id] = Math.max(0, Math.min(60, (state.keypad[ty.id] || 0) + d));
      out.textContent = state.keypad[ty.id];
    };
    const label = typeInfo(ty.id).label;
    return el("div", { class: "kp-row" }, el("span", {}, label),
      el("button", { type: "button", "aria-label": "One less " + label, onclick: change(-1) }, "−"), out,
      el("button", { type: "button", "aria-label": "One more " + label, onclick: change(1) }, "+"));
  }));
}
function renderKeypadDest() {
  const sel = $("keypadDest"), prev = sel.value;
  sel.replaceChildren(...route().stops.map((s, i) => i).filter((i) => i > state.stopIndex)
    .map((i) => el("option", { value: String(i) }, route().stops[i].name)));
  if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
}

function setLang(lang) {
  state.lang = lang;
  document.documentElement.lang = lang;
  $("langFlag").src = LANGS[lang].flag;
  $("langName").textContent = LANGS[lang].name;
  $("langName").className = lang === "en" ? "" : lang;
  document.querySelectorAll("#langMenu li").forEach((li) =>
    li.setAttribute("aria-selected", String(li.dataset.lang === lang)));
  if (!session) { $("micLabel").textContent = t("hold"); $("micSub").textContent = t("sub"); }
  renderRoute(); renderReceipt();
}

function setupLangMenu() {
  const btn = $("langBtn"), menu = $("langMenu");
  const open = (yes) => {
    menu.hidden = !yes; btn.setAttribute("aria-expanded", String(yes));
    if (yes) (menu.querySelector('[aria-selected="true"]') || menu.firstElementChild).focus();
  };
  btn.addEventListener("click", () => open(menu.hidden));
  menu.addEventListener("click", (e) => {
    const li = e.target.closest("li"); if (!li) return;
    setLang(li.dataset.lang); open(false); btn.focus();
  });
  menu.addEventListener("keydown", (e) => {
    const items = [...menu.children], i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); document.activeElement.click(); }
    if (e.key === "Escape") { open(false); btn.focus(); }
  });
  document.addEventListener("click", (e) => { if (!e.target.closest("#lang")) open(false); });
}

function setupControls() {
  $("routeSelect").addEventListener("change", (e) => changeRoute(e.target.value));
  $("stateSelect").addEventListener("change", (e) => changeState(e.target.value));
  setupRadarTips();
  $("prevStop").addEventListener("click", () => moveStop(-1));
  $("nextStop").addEventListener("click", () => moveStop(1));
  $("reverseBtn").addEventListener("click", reverseRoute);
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
  $("printBtn").addEventListener("click", printReceipt);
  $("discardBtn").addEventListener("click", () => runCommand("reject"));
  $("cancelLastBtn").addEventListener("click", cancelLast);
  document.querySelectorAll(".nav-btn").forEach((b) =>
    b.addEventListener("click", () => showTab(b.dataset.go)));
  $("cardTap").addEventListener("click", () => { showTab("home"); setCardMode(true); });
  $("cardCancel").addEventListener("click", () => setCardMode(false));
  $("keypadGo").addEventListener("click", () => {
    const tickets = Object.fromEntries(Object.entries(state.keypad).filter(([, n]) => n > 0));
    const to = parseInt($("keypadDest").value, 10);
    if (!Object.keys(tickets).length || Number.isNaN(to)) { setPrompt("Keypad: add at least one passenger and a destination.", "error"); return; }
    showTab("home");
    priceOrder(state.stopIndex, to, tickets, "manual", "[keypad]");
    state.keypad = {}; renderKeypad();          // fresh counters for the next passenger
  });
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
    if (!confirm("Delete all demo tickets?")) return;
    await api("/api/reset", {}); clearReceipt(); clearPending(); loadSummary(); loadRecent();
    setPrompt("All demo tickets deleted.");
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
  setupMic(); setupLangMenu(); setupControls();
  try {
    const cfg = await api("/api/routes");
    state.routes = cfg.routes; state.types = cfg.ticket_types; state.services = cfg.services;
    state.fareNote = cfg.fare_note; state.cancelWindow = cfg.cancel_window_seconds;
    state.states = cfg.states || [];
    if (!state.routes.some((r) => r.id === state.routeId)) { state.routeId = cfg.default_route || state.routes[0].id; state.stopIndex = 0; }
    state.stateId = route().state || cfg.default_state || "TG";
  } catch (e) {
    showBanner(e.message);
    return;
  }
  $("stateSelect").replaceChildren(...state.states.map((s) =>
    el("option", { value: s.id }, `${s.name} · ${s.rtc}`)));
  renderRouteOptions();
  $("fareNote").textContent = state.fareNote;
  renderKeypad();
  buildOrb();
  setLang(state.lang);
  startupChecks();
  loadSummary(); loadRecent();
}

document.addEventListener("DOMContentLoaded", init);
