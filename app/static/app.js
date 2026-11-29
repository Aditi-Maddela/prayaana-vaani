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
  routeId: "R39", stopIndex: 0, service: null, lang: "te",
  receipt: null,      // { order, method, transcript, printed: {batch_id}|null, cancelled }
  pending: { tickets: null, stop: null, count: null },   // follow-up memory
  cardMode: false,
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
    did_you_mean: "Did you mean one of these?", printed: "Printed.", discarded: "Discarded.",
    cancelled: "Last ticket cancelled.", cancel_late: "Too late to cancel.",
    nothing_cancel: "Nothing to cancel.", nothing_print: "Nothing to print.",
    not_on_route: "{stop} is not on this route.", not_ahead: "{stop} is not ahead of the bus.",
    boarding_passed: "The bus has already left {stop}.", not_understood: "Sorry, please say again.",
    no_speech: "I didn't hear anything.", summary: "{n} tickets today, {cash} rupees cash.",
    card: "Card OK. Say the stop.", hold: "Hold or tap to speak", sub: "Space bar works too",
    listening: "Listening… Speak stop & passengers", thinking: "Understanding…",
    free_invalid: "{type} is not valid on {service}. Charge full fare?", say_stop: "Say the stop again.",
  },
  te: {
    ready: "{to}, {amount}. ప్రింట్ కోసం సరే అనండి.", free: "ఉచితం", rupees: "{n} రూపాయలు",
    which_stop: "ఏ స్టాప్?", which_type: "ఏ టికెట్?", which_one: "ఏది?",
    did_you_mean: "వీటిలో ఏది?", printed: "ప్రింట్ అయింది.", discarded: "తీసేశాం.",
    cancelled: "చివరి టికెట్ రద్దు అయింది.", cancel_late: "రద్దు సమయం అయిపోయింది.",
    nothing_cancel: "రద్దు చేయడానికి ఏమీ లేదు.", nothing_print: "ప్రింట్ చేయడానికి ఏమీ లేదు.",
    not_on_route: "{stop} ఈ రూట్‌లో లేదు.", not_ahead: "{stop} ముందు లేదు.",
    boarding_passed: "బస్సు {stop} దాటిపోయింది.", not_understood: "క్షమించండి, మళ్ళీ చెప్పండి.",
    no_speech: "ఏమీ వినిపించలేదు.", summary: "ఈరోజు {n} టికెట్లు, {cash} రూపాయలు.",
    card: "కార్డ్ సరే. స్టాప్ చెప్పండి.", hold: "నొక్కి మాట్లాడండి", sub: "Hold or tap to speak · Space",
    listening: "Listening… Speak stop & passengers", thinking: "అర్థం చేసుకుంటోంది…",
    free_invalid: "{service} బస్సులో {type} చెల్లదు. ఫుల్ టికెట్ ఇవ్వాలా?", say_stop: "స్టాప్ మళ్ళీ చెప్పండి.",
  },
  hi: {
    ready: "{to}, {amount}. प्रिंट के लिए ओके बोलिए.", free: "मुफ्त", rupees: "{n} रुपये",
    which_stop: "कौन सा स्टॉप?", which_type: "कौन सा टिकट?", which_one: "कौन सा?",
    did_you_mean: "इनमें से कौन सा?", printed: "प्रिंट हो गया.", discarded: "हटा दिया.",
    cancelled: "आखिरी टिकट रद्द हो गया.", cancel_late: "रद्द करने का समय खत्म.",
    nothing_cancel: "रद्द करने को कुछ नहीं.", nothing_print: "प्रिंट करने को कुछ नहीं.",
    not_on_route: "{stop} इस रूट पर नहीं है.", not_ahead: "{stop} आगे नहीं है.",
    boarding_passed: "बस {stop} से निकल चुकी है.", not_understood: "माफ़ कीजिए, फिर से बोलिए.",
    no_speech: "कुछ सुनाई नहीं दिया.", summary: "आज {n} टिकट, {cash} रुपये.",
    card: "कार्ड ठीक है. स्टॉप बोलिए.", hold: "दबाकर बोलिए", sub: "Hold or tap to speak · Space",
    listening: "Listening… Speak stop & passengers", thinking: "समझ रहा है…",
    free_invalid: "{service} में {type} मान्य नहीं. फुल टिकट दें?", say_stop: "स्टॉप फिर से बोलिए.",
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
function stopAt(i) { return route().stops[i]; }
/** Stop name in the conductor's script (Telugu / Hindi), for display and speech. */
function localName(stop, lang = state.lang) {
  if (!stop) return "";
  return lang === "te" ? stop.te : lang === "hi" ? stop.hi : stop.name;
}
function typeInfo(id) { return state.types.find((x) => x.id === id) || { label: id }; }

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

/* ====================== 4. ROUTE & STOP CARD ====================== */
function service(id = state.service) { return state.services.find((s) => s.id === id) || { id, label: id }; }

function renderRoute() {
  const r = route();
  state.stopIndex = Math.max(0, Math.min(state.stopIndex, r.stops.length - 2));
  if (!r.services.includes(state.service)) state.service = r.services[0];  // only buses that run here
  const stop = stopAt(state.stopIndex);
  $("routeSelect").value = r.id;
  $("stopName").textContent = stop.name;
  $("stopLocal").textContent = state.lang === "en" ? stop.te : localName(stop);
  $("stopCode").textContent = `STOP ${state.stopIndex + 1}/${r.stops.length} · ${stop.km} km`;
  $("prevStop").disabled = state.stopIndex === 0;
  $("nextStop").disabled = state.stopIndex >= r.stops.length - 2;   // last stop = terminus
  $("serviceChips").replaceChildren(...r.services.map((id) => {
    const svc = service(id);
    return el("button", { type: "button", role: "radio", "aria-checked": String(id === state.service),
      title: svc.assumption || "", onclick: () => changeService(id) },
      svc.label + (svc.verified ? "" : " *"),
      el("span", { class: "free-tag" }, svc.free_ok ? "Mahalakshmi free" : "All pay"));
  }));
  renderKeypadDest();
  saveSettings();
}
function moveStop(step) {
  state.stopIndex += step;
  renderRoute();
  const rc = state.receipt;
  if (rc && !rc.printed && rc.order.from_index < state.stopIndex) clearReceipt();
}
function changeRoute(id, stopIndex = 0) {
  state.routeId = id; state.stopIndex = stopIndex;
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
    $("interim").textContent = (s.finals.map((f) => f[0].text).join(" ") + " " + s.interim).trim();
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
    return;
  }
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
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || typing(e)) return;
    e.preventDefault();
    if (!e.repeat) onPressStart();
  });
  document.addEventListener("keyup", (e) => {
    if (e.code !== "Space" || typing(e)) return;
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
  const heard = `“${heardText}”`;
  switch (res.status) {
    case "ok": {
      clearPending();
      const method = state.cardMode ? "card" : source === "keypad" ? "manual" : "voice";
      const transcript = (source === "typed" ? "[typed] " : "") + heardText;
      showReceipt(res.order, method, transcript);
      const toStop = stopAt(res.order.to_index);
      if (!res.order.printable) {                    // e.g. Mahalakshmi on a Deluxe bus
        const vars = warnVars(res.order);
        setPrompt(heard + " ⚠ " + t("free_invalid", vars), "ask");
        speak("free_invalid", vars);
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
      setPrompt(t("did_you_mean"), "ask");
      setChoices(res.options.map((txt) => ({ label: txt, onPick: () => sendParse([{ text: txt, confidence: 1 }], "voice") })));
      speak("did_you_mean");
      break;
    case "invalid": {
      clearPending();
      // Keep the passengers, so the conductor only repeats the STOP.
      if (res.tickets && Object.keys(res.tickets).length) state.pending.tickets = res.tickets;
      const key = { not_on_route: "not_on_route", not_ahead: "not_ahead", boarding_passed: "boarding_passed" }[res.reason];
      let msg = key ? t(key, { stop: res.stop }) : (res.reason === "unknown_route" ? "Unknown route." : (res.detail || t("not_understood")));
      if (key && state.pending.tickets) msg += " " + t("say_stop");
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
    if (rc && !rc.printed && !rc.order.printable) { speak("free_invalid", warnVars(rc.order)); return; }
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

/* ====================== 7. RECEIPT, PRINT, CANCEL, SUMMARY ====================== */
const ticketsOf = (order) => Object.fromEntries(order.lines.map((l) => [l.type, l.count]));
let countdownTimer = null;

function showReceipt(order, method, transcript) {
  state.receipt = { order, method, transcript, printed: null, cancelled: false };
  renderReceipt();
}
function clearReceipt() { state.receipt = null; renderReceipt(); }

function renderReceipt() {
  const rc = state.receipt;
  $("receiptEmpty").hidden = !!rc;
  $("receiptBody").hidden = !rc;
  if (!rc) return;
  const o = rc.order, toStop = stopAt(o.to_index);
  $("rService").textContent = (o.service_label || service(o.service).label).toUpperCase() + " · " + o.route_id;
  $("rFrom").textContent = o.from;
  $("rTo").textContent = o.to;
  $("rToLocal").textContent = toStop ? (state.lang === "en" ? toStop.te : localName(toStop)) : "";
  $("rStops").textContent = `${o.stops_travelled} stop${o.stops_travelled === 1 ? "" : "s"} · ${o.km} km` +
    (o.stages ? ` · ${o.stages} stage${o.stages === 1 ? "" : "s"}` : "");
  $("rLines").replaceChildren(...o.lines.map((l) => {
    const info = typeInfo(l.type);
    return el("li", { class: l.eligible === false ? "ineligible" : "" },
      el("span", { class: "badge" }, String(l.count)),
      el("span", { class: "line-name" }, info.label, el("small", {}, state.lang === "en" ? "" : (info[state.lang] || ""))),
      el("span", { class: "line-fare" }, l.eligible === false ? "✗" : rupees(l.total),
        el("small", {}, l.eligible === false ? "not valid" : l.fare_each ? `${rupees(l.fare_each)} each` : "free")));
  }));
  $("rTotal").textContent = rupees(o.total);
  const blocked = o.printable === false && !rc.printed;
  $("rWarn").hidden = !blocked;
  if (blocked) $("rWarnText").textContent = o.warnings.map((w) => w.message).join(". ") + ".";
  $("rFareFlag").textContent = o.verified_fare === false
    ? `* ${service(o.service).assumption || "Assumed rate"} Indicative fare.`
    : "Indicative fare from TSRTC's fare circular · see Demo & Debug";
  $("rPrinted").hidden = !rc.printed;
  $("rPrinted").classList.toggle("cancelled", rc.cancelled);
  if (rc.printed) {
    $("rBatch").textContent = rc.printed.batch_id;
    $("rState").textContent = rc.cancelled ? "Cancelled" : "Printed ✓";
  }
  $("rActions").hidden = !!rc.printed;
  $("rAfter").hidden = !rc.printed || rc.cancelled;
  $("printBtn").disabled = o.printable === false;
}

function warnVars(order) {
  const bad = order.lines.filter((l) => l.eligible === false).map((l) => typeInfo(l.type).label);
  return { type: bad.join(", "), service: order.service_label || service(order.service).label };
}

/** "Charge full fare": turn the not-valid free tickets into full tickets, re-price. */
function chargeFullFare() {
  const rc = state.receipt;
  if (!rc || rc.printed) return;
  const tickets = {};
  for (const l of rc.order.lines) {
    const type = l.eligible === false ? "full" : l.type;
    tickets[type] = (tickets[type] || 0) + l.count;
  }
  priceOrder(rc.order.from_index, rc.order.to_index, tickets, rc.method, rc.transcript);
}

async function printReceipt() {
  const rc = state.receipt;
  if (!rc || rc.printed) return;
  $("printBtn").disabled = true;
  const o = rc.order;
  try {
    const res = await api("/api/tickets", {
      route_id: o.route_id, from_index: o.from_index, to_index: o.to_index,
      tickets: ticketsOf(o), method: rc.method, service: o.service, transcript: rc.transcript });
    rc.printed = { batch_id: res.batch_id, at: Date.now() };
    rc.order = res.order;                  // the server's price is the real one
    if (state.cardMode) setCardMode(false);
    renderReceipt();
    setPrompt(`${t("printed")} ${res.batch_id}`, "good");
    speak("printed");
    startCountdown();
    loadSummary(); loadRecent();
  } catch (e) {
    $("printBtn").disabled = false;
    setPrompt(e.message, "error");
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
        ` · ${r.method} · ${r.created_at.slice(11, 16)}${r.status === "cancelled" ? " · cancelled" : ""}`))));
  } catch (e) { /* drawer list is optional */ }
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
    return el("div", { class: "kp-row" }, el("span", {}, ty.label),
      el("button", { type: "button", "aria-label": "One less " + ty.label, onclick: change(-1) }, "−"), out,
      el("button", { type: "button", "aria-label": "One more " + ty.label, onclick: change(1) }, "+"));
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
  $("prevStop").addEventListener("click", () => moveStop(-1));
  $("nextStop").addEventListener("click", () => moveStop(1));
  $("reverseBtn").addEventListener("click", reverseRoute);
  $("chargeFullBtn").addEventListener("click", chargeFullFare);
  $("printBtn").addEventListener("click", printReceipt);
  $("discardBtn").addEventListener("click", () => runCommand("reject"));
  $("cancelLastBtn").addEventListener("click", cancelLast);
  $("gearBtn").addEventListener("click", () => {
    $("drawer").open = true;
    $("drawer").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  });
  $("cardTap").addEventListener("click", () => setCardMode(true));
  $("cardCancel").addEventListener("click", () => setCardMode(false));
  $("keypadGo").addEventListener("click", () => {
    const tickets = Object.fromEntries(Object.entries(state.keypad).filter(([, n]) => n > 0));
    const to = parseInt($("keypadDest").value, 10);
    if (!Object.keys(tickets).length || Number.isNaN(to)) { setPrompt("Keypad: add at least one passenger and a destination.", "error"); return; }
    priceOrder(state.stopIndex, to, tickets, "manual", "[keypad]");
    state.keypad = {}; renderKeypad();          // fresh counters for the next passenger
  });
  $("typedForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("typedInput").value.trim();
    if (text) sendParse([{ text, confidence: 1 }], "typed");
  });
  $("samples").replaceChildren(...SAMPLES.map((s) =>
    el("button", { type: "button", class: "chip", onclick: () => {
      if (s.at && (s.at[0] !== state.routeId || s.at[1] !== state.stopIndex)) changeRoute(s.at[0], s.at[1]);
      $("typedInput").value = s.text;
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
    if (!state.routes.some((r) => r.id === state.routeId)) { state.routeId = cfg.default_route || state.routes[0].id; state.stopIndex = 0; }
  } catch (e) {
    showBanner(e.message);
    return;
  }
  const group = (kind, label) => el("optgroup", { label },
    ...state.routes.filter((r) => r.kind === kind).map((r) => el("option", { value: r.id }, r.name)));
  $("routeSelect").replaceChildren(group("city", "Hyderabad city"), group("district", "District / long distance"));
  $("fareNote").textContent = state.fareNote;
  renderKeypad();
  setLang(state.lang);
  startupChecks();
  loadSummary(); loadRecent();
}

document.addEventListener("DOMContentLoaded", init);
