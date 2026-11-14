import { WavRecorder } from "./recorder.js";
"use strict";
// Svaara patient voice check. Steps: code → consent → vowel → speech → questions → working → result.
// Follows the Quiet Gesture UX rules: plain language, consent first, visible progress text,
// focus moves to each step heading, errors appear next to the field, larger-text option.

const T = {
  en: {
    skip: "Skip to content", textSize: "Text size", language: "Language",
    tagline: "voice check", welcome: "Welcome", continue: "Continue", start: "Start", next: "Next", back: "Back", redo: "Record again",
    intro: "This two-minute voice check helps your clinic notice early signs of health changes, such as anaemia, breathing problems and low mood. You will record two short sounds.",
    chipTime: "About 2 minutes", chipQuiet: "A quiet place", chipCode: "Your clinic code",
    codeLabel: "Your patient code", codeHelp: "Your clinic gives you this code. It looks like SV-7K3P9Q.",
    codeEmpty: "Please enter your patient code.", codeFormat: "That doesn't look like a Svaara code. It should look like SV-7K3P9Q.",
    consentTitle: "Before we start",
    p1t: "What we measure", p2t: "Who sees it", p3t: "What it is not", p4t: "For the best recording",
    c1: "Your voice is analysed to measure features like pitch steadiness, breathiness and speaking pace.",
    c2: "Results go to your clinician. Recordings are not kept unless your clinic has turned storage on.",
    c3: "This is a screening aid, not a diagnosis. Your clinician decides what, if anything, is needed.",
    c4: "Find a quiet place and hold the phone about 20 to 30 cm from your mouth.",
    consentBox: "I agree to take part in this voice screening.", consentHint: "You can stop at any time by closing this page.",
    t1Title: 'Task 1 of 2: Say "aaa"',
    t1Help: 'Take a normal breath, then say "aaaa" in a steady, comfortable voice. Recording stops by itself after 6 seconds.',
    t2Title: "Task 2 of 2: Read aloud",
    t2Help: "Read this passage in your normal voice and pace. Tap stop when you finish (10 to 40 seconds).",
    micStart: "Start recording", micStop: "Stop recording",
    tapToStart: "Tap the microphone to start", recording: "Recording. Tap to stop.", recorded: "Recorded. Listen back, record again, or continue.",
    tooShort: "That was too short. Please record again.",
    passage: "Every morning, my grandmother walks to the market near the old banyan tree. She buys fresh vegetables, a little rice, and sweet mangoes when they are in season. On the way home she stops to talk with her neighbours about the weather, the children and the price of tea. In the evening the whole family sits together, shares a simple meal, and listens to the radio before going to sleep.",
    qTitle: "A few quick questions", qHelp: "These are optional, but they make the check more useful. Over the last 2 weeks, how often have you been bothered by:",
    symTitle: "Do you have any of these right now?", skipQ: "Skip questions", submit: "Send to my clinic",
    analysing: "Analysing your voice…", analysingHelp: "This takes a few seconds. Please keep this page open.", done: "Done",
    resLow: "Nothing stood out today", resModerate: "Worth a closer look", resHigh: "Please talk to your clinician soon", resRetry: "Let's record that again",
    nextTitle: "What happens next",
    next_low: ["Your clinician will see this result.", "Keep up your regular check-ins.", "If you feel unwell, contact your clinic anyway."],
    next_moderate: ["Your clinician will look at this result.", "They may contact you or ask you to repeat the check.", "If you feel unwell before then, contact your clinic."],
    next_high: ["This result has been sent to your clinician to review.", "Please contact your clinic soon, or book a visit.", "If you feel very unwell, call 112."],
    next_insufficient_data: ["Find a quieter place and hold the phone 20 to 30 cm away.", "Then record both tasks again."],
    qualityTitle: "About your recording:", footer: "Svaara is a screening aid and does not diagnose disease. In an emergency, call 112.",
    micDenied: "Microphone access is needed. Allow it in your browser settings and try again.",
    needsHttps: "Recording needs a secure (https) connection.", badCode: "That code was not recognised. Please check it with your clinic.",
    netError: "We could not reach the server. Check your connection and try again. Your recordings are kept on this page.",
    getReady: "Get ready…", tooQuiet: "A little quiet: speak up or move closer", tooLoud: "A little loud: move the phone further away",
    goodLevel: "Good level", keepGoing: "Keep going…", canStop: "You can stop now, or keep reading",
    whyTitle: "Why these two tasks?", whyText: "The steady 'aaa' shows how stable your voice is (linked to tiredness, anaemia and breathing). Reading shows your natural rhythm and pitch (linked to mood and stress).",
    rememberCode: "Remember my code on this phone",
    stepOf: "Step {n} of 5", complete: "Complete",
    stepNames: ["Your code", "Consent", "Say “aaa”", "Read aloud", "Questions"],
    disclaimer: "Svaara is a screening aid that flags voice patterns associated with health conditions. It does not diagnose any disease. Results are reviewed by a qualified clinician.",
  },
  hi: {
    skip: "मुख्य भाग पर जाएँ", textSize: "अक्षर का आकार", language: "भाषा",
    tagline: "आवाज़ जांच", welcome: "स्वागत है", continue: "आगे बढ़ें", start: "शुरू करें", next: "आगे", back: "पीछे", redo: "फिर से रिकॉर्ड करें",
    intro: "यह 2 मिनट की आवाज़ जांच आपके क्लिनिक को एनीमिया, सांस की समस्या और उदासी जैसे स्वास्थ्य बदलावों के शुरुआती संकेत पहचानने में मदद करती है। आप दो छोटी आवाज़ें रिकॉर्ड करेंगे।",
    chipTime: "लगभग 2 मिनट", chipQuiet: "शांत जगह", chipCode: "क्लिनिक का कोड",
    codeLabel: "आपका मरीज़ कोड", codeHelp: "यह कोड आपका क्लिनिक देता है, जैसे SV-7K3P9Q.",
    codeEmpty: "कृपया अपना मरीज़ कोड लिखें।", codeFormat: "यह Svaara कोड जैसा नहीं दिखता। यह SV-7K3P9Q जैसा होना चाहिए।",
    consentTitle: "शुरू करने से पहले",
    p1t: "हम क्या मापते हैं", p2t: "इसे कौन देखता है", p3t: "यह क्या नहीं है", p4t: "अच्छी रिकॉर्डिंग के लिए",
    c1: "आपकी आवाज़ का विश्लेषण सुर की स्थिरता, सांस और बोलने की गति जैसी चीज़ें मापने के लिए किया जाता है।",
    c2: "परिणाम आपके डॉक्टर के पास जाते हैं। रिकॉर्डिंग तभी रखी जाती है जब क्लिनिक ने यह चालू किया हो।",
    c3: "यह जांच में मदद करने वाला साधन है, निदान नहीं। आगे क्या करना है, यह आपके डॉक्टर तय करेंगे।",
    c4: "शांत जगह चुनें और फ़ोन को मुंह से 20–30 सेमी दूर रखें।",
    consentBox: "मैं इस आवाज़ जांच में भाग लेने के लिए सहमत हूँ।", consentHint: "आप यह पेज बंद करके कभी भी रुक सकते हैं।",
    t1Title: 'काम 1/2: "आ" बोलें', t1Help: 'सामान्य सांस लें, फिर आराम से एक जैसी आवाज़ में "आआआ" बोलें। 6 सेकंड बाद रिकॉर्डिंग अपने आप रुक जाएगी।',
    t2Title: "काम 2/2: ज़ोर से पढ़ें", t2Help: "यह अंश अपनी सामान्य आवाज़ और गति से पढ़ें। पढ़ लेने पर रोकें दबाएँ (10–40 सेकंड)।",
    micStart: "रिकॉर्डिंग शुरू करें", micStop: "रिकॉर्डिंग रोकें",
    tapToStart: "शुरू करने के लिए माइक दबाएँ", recording: "रिकॉर्ड हो रहा है। रोकने के लिए दबाएँ।", recorded: "रिकॉर्ड हो गया। सुनें, फिर से रिकॉर्ड करें या आगे बढ़ें।",
    tooShort: "रिकॉर्डिंग बहुत छोटी थी। फिर से रिकॉर्ड करें।",
    passage: "हर सुबह मेरी दादी पुराने बरगद के पेड़ के पास वाले बाज़ार जाती हैं। वे ताज़ी सब्ज़ियाँ, थोड़ा चावल और मौसम में मीठे आम खरीदती हैं। घर लौटते समय वे पड़ोसियों से मौसम, बच्चों और चाय के दाम के बारे में बातें करती हैं। शाम को पूरा परिवार साथ बैठकर सादा खाना खाता है और सोने से पहले रेडियो सुनता है।",
    qTitle: "कुछ छोटे सवाल", qHelp: "ज़रूरी नहीं, पर इनसे जांच ज़्यादा उपयोगी होती है। पिछले 2 हफ़्तों में आपको कितनी बार परेशानी हुई:",
    symTitle: "क्या अभी आपको इनमें से कुछ है?", skipQ: "सवाल छोड़ें", submit: "क्लिनिक को भेजें",
    analysing: "आपकी आवाज़ का विश्लेषण हो रहा है…", analysingHelp: "इसमें कुछ सेकंड लगेंगे। कृपया यह पेज खुला रखें।", done: "पूरा हुआ",
    resLow: "आज कुछ खास नहीं दिखा", resModerate: "थोड़ा ध्यान देने लायक", resHigh: "कृपया जल्द अपने डॉक्टर से बात करें", resRetry: "चलिए फिर से रिकॉर्ड करें",
    nextTitle: "आगे क्या होगा",
    next_low: ["आपके डॉक्टर यह परिणाम देखेंगे।", "अपनी नियमित जांच जारी रखें।", "अगर तबीयत ठीक न लगे, तो फिर भी क्लिनिक से संपर्क करें।"],
    next_moderate: ["आपके डॉक्टर इस परिणाम को देखेंगे।", "वे आपसे संपर्क कर सकते हैं या जांच दोबारा करने को कह सकते हैं।", "अगर इससे पहले तबीयत ठीक न लगे, तो क्लिनिक से संपर्क करें।"],
    next_high: ["यह परिणाम आपके डॉक्टर को देखने के लिए भेज दिया गया है।", "कृपया जल्द अपने क्लिनिक से संपर्क करें या मिलने का समय लें।", "अगर बहुत ज़्यादा तबीयत खराब लगे, तो 112 पर कॉल करें।"],
    next_insufficient_data: ["कोई शांत जगह चुनें और फ़ोन को 20–30 सेमी दूर रखें।", "फिर दोनों काम दोबारा रिकॉर्ड करें।"],
    qualityTitle: "आपकी रिकॉर्डिंग के बारे में:", footer: "Svaara जांच में मदद करता है, बीमारी का निदान नहीं करता। आपात स्थिति में 112 पर कॉल करें।",
    micDenied: "माइक की अनुमति चाहिए। ब्राउज़र सेटिंग में अनुमति दें और फिर कोशिश करें।",
    needsHttps: "रिकॉर्डिंग के लिए सुरक्षित (https) कनेक्शन चाहिए।", badCode: "यह कोड नहीं मिला। कृपया क्लिनिक से जांच लें।",
    netError: "सर्वर से संपर्क नहीं हो पाया। इंटरनेट जांचें और फिर कोशिश करें। आपकी रिकॉर्डिंग इसी पेज पर सुरक्षित है।",
    getReady: "तैयार हो जाइए…", tooQuiet: "थोड़ा धीमा: ज़ोर से बोलें या पास आएँ", tooLoud: "थोड़ा तेज़: फ़ोन थोड़ा दूर रखें",
    goodLevel: "आवाज़ सही है", keepGoing: "जारी रखें…", canStop: "अब रोक सकते हैं, या पढ़ते रहें",
    whyTitle: "ये दो काम क्यों?", whyText: "एक जैसी 'आ' से आवाज़ की स्थिरता पता चलती है (थकान, एनीमिया और सांस से जुड़ी)। पढ़ने से बोलने की लय और सुर पता चलते हैं (मनोदशा और तनाव से जुड़े)।",
    rememberCode: "इस फ़ोन पर मेरा कोड याद रखें",
    stepOf: "चरण {n}/5", complete: "पूरा",
    stepNames: ["आपका कोड", "सहमति", "“आ” बोलें", "ज़ोर से पढ़ें", "सवाल"],
    disclaimer: "Svaara आवाज़ के उन पैटर्न को पहचानता है जो स्वास्थ्य समस्याओं से जुड़े होते हैं। यह किसी बीमारी का निदान नहीं करता। परिणाम योग्य डॉक्टर देखते हैं।",
  },
};

const $ = (s) => document.querySelector(s);
const STEPS = ["code", "consent", "vowel", "speech", "questions", "working", "result"];
let lang = "en", schema = null, current = "code", firstShow = true;
const state = { code: "", vowel: null, speech: null, result: null };
const saved = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch {} } };

function t(k) { const v = T[lang] && T[lang][k]; return v != null ? v : (T.en[k] != null ? T.en[k] : k); }
function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  document.querySelectorAll(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  const passage = $("#passage"); passage.textContent = t("passage"); passage.lang = lang;
  ["vowel", "speech"].forEach((n) => setMicLabel(n, recording[n]));
  updateProgress();
  if (schema) renderQuestions();
  if (state.result) renderResult();
}
function toast(msg, kind = "") {
  const el = document.createElement("div");
  el.className = "toast " + kind; el.setAttribute("role", kind === "error" ? "alert" : "status"); el.textContent = msg;
  $("#toasts").appendChild(el); setTimeout(() => el.remove(), 6000);
}
function updateProgress() {
  const idx = STEPS.indexOf(current);
  const done = idx >= 5;
  $("#progress-label").textContent = done ? t("complete") : t("stepOf").replace("{n}", idx + 1);
  $("#progress-name").textContent = done ? "" : t("stepNames")[idx];
  document.querySelectorAll(".steps span").forEach((sp, i) => sp.classList.toggle("done", i <= Math.min(idx, 4)));
}
function show(step) {
  current = step;
  STEPS.forEach((s) => $("#step-" + s).classList.toggle("hidden", s !== step));
  updateProgress();
  window.scrollTo({ top: 0, behavior: "smooth" });
  // move focus to the new step's heading so screen-reader and keyboard users know where they are
  if (!firstShow) { const hd = $("#step-" + step + " [tabindex='-1']"); if (hd) hd.focus({ preventScroll: true }); }
  firstShow = false;
}

const MIC_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
const STOP_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>';
const recording = { vowel: false, speech: false };
function setMicLabel(name, isRec) {
  const mic = $("#mic-" + name), lab = $("#label-" + name);
  const text = isRec ? t("micStop") : t("micStart");
  mic.setAttribute("aria-label", text); lab.textContent = text;
}

function setupTask(name, { maxSec, minSec, nextBtn }) {
  const mic = $("#mic-" + name), timer = $("#timer-" + name), meter = $("#meter-" + name), hint = $("#hint-" + name);
  const play = $("#play-" + name), redo = $("#redo-" + name);
  mic.innerHTML = MIC_SVG; setMicLabel(name, false);
  let rec = null, t0 = 0, tick = null;
  let peaks = [], starting = false;
  async function startRec() {
    if (!window.isSecureContext) { toast(t("needsHttps"), "error"); return; }
    if (starting) return;
    starting = true;
    rec = new WavRecorder({ onLevel: (p) => { meter.style.width = Math.min(100, p * 140) + "%"; peaks.push(p); if (peaks.length > 20) peaks.shift(); } });
    try { await rec.start(); } catch (e) { rec = null; starting = false; toast(t("micDenied"), "error"); return; }
    // 3-2-1 countdown so the first syllable is not clipped; audio before t0 is discarded
    mic.disabled = true; play.classList.add("hidden"); redo.classList.add("hidden"); $(nextBtn).disabled = true;
    for (let c = 3; c >= 1; c--) { timer.textContent = String(c); hint.textContent = t("getReady") + " " + c; await new Promise((r) => setTimeout(r, 650)); }
    rec.markStart();
    mic.disabled = false; starting = false; peaks = [];
    t0 = performance.now(); mic.classList.add("recording"); mic.innerHTML = STOP_SVG;
    recording[name] = true; setMicLabel(name, true); hint.textContent = t("recording");
    let lastHint = "";
    tick = setInterval(() => {
      const s = (performance.now() - t0) / 1000;
      timer.textContent = s.toFixed(1) + "s";
      if (peaks.length >= 10) {
        const p = Math.max(...peaks);
        const msg = p < 0.03 ? t("tooQuiet") : p > 0.95 ? t("tooLoud") : (s < minSec ? t("keepGoing") : (maxSec > 10 ? t("canStop") : t("goodLevel")));
        if (msg !== lastHint) { hint.textContent = msg; lastHint = msg; }   // only announce changes
      }
      if (s >= maxSec) stopRec();
    }, 100);
  }
  async function stopRec() {
    clearInterval(tick);
    if (!rec) return;
    const r = rec; rec = null;
    const { blob, seconds } = await r.stop();
    mic.classList.remove("recording"); mic.innerHTML = MIC_SVG; recording[name] = false; setMicLabel(name, false);
    meter.style.width = "0%";
    if (seconds < minSec) { hint.textContent = t("tooShort"); state[name] = null; return; }
    state[name] = blob;
    play.src = URL.createObjectURL(blob); play.classList.remove("hidden"); redo.classList.remove("hidden");
    hint.textContent = t("recorded"); $(nextBtn).disabled = false;
  }
  mic.addEventListener("click", () => (rec ? stopRec() : startRec()));
  redo.addEventListener("click", startRec);
}

function renderQuestions() {
  const box = $("#questions");
  const prev = collectAnswers();
  box.innerHTML = "";
  for (const item of [...schema.phq2, ...schema.gad2]) {
    const wrap = document.createElement("fieldset"); wrap.className = "q";
    const lg = document.createElement("legend"); lg.textContent = item[lang] || item.en;
    wrap.appendChild(lg);
    const opts = document.createElement("div"); opts.className = "opts";
    for (const a of schema.answer_scale) {
      const l = document.createElement("label");
      const inp = document.createElement("input");
      inp.type = "radio"; inp.name = item.id; inp.value = a.value;
      if (prev[item.id] === a.value) inp.checked = true;
      l.append(inp, document.createTextNode(a[lang] || a.en));
      opts.appendChild(l);
    }
    wrap.appendChild(opts); box.appendChild(wrap);
  }
  const sbox = $("#symptoms"); sbox.innerHTML = "";
  for (const s of schema.symptoms) {
    const l = document.createElement("label"); l.className = "check";
    const inp = document.createElement("input"); inp.type = "checkbox"; inp.value = s.id; inp.name = "sym";
    if ((prev.symptoms || []).includes(s.id)) inp.checked = true;
    const sp = document.createElement("span"); sp.textContent = s[lang] || s.en;
    l.append(inp, sp); sbox.appendChild(l);
  }
}
function collectAnswers() {
  const out = {};
  document.querySelectorAll('#questions input[type="radio"]:checked').forEach((i) => { out[i.name] = Number(i.value); });
  const syms = [...document.querySelectorAll('#symptoms input:checked')].map((i) => i.value);
  if (document.querySelector("#symptoms input")) out.symptoms = syms;
  return out;
}

async function submit(withAnswers) {
  show("working");
  const fd = new FormData();
  if (state.vowel) fd.append("vowel", state.vowel, "vowel.wav");
  if (state.speech) fd.append("speech", state.speech, "speech.wav");
  fd.append("consent", "true");
  fd.append("source", /iPhone|iPad/.test(navigator.userAgent) ? "ios" : "web");
  if (withAnswers) fd.append("questionnaire", JSON.stringify(collectAnswers()));   // partial instruments are ignored server-side
  try {
    const res = await fetch("/api/v1/screenings", { method: "POST", body: fd, headers: { "X-Patient-Code": state.code } });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) { show("code"); showCodeError(t("badCode")); return; }
    if (!res.ok) { show("questions"); toast(typeof data.detail === "string" ? data.detail : t("netError"), "error"); return; }
    state.result = data; renderResult(); show("result");
  } catch (e) { show("questions"); toast(t("netError"), "error"); }
}

function renderResult() {
  const r = state.result;
  const map = { low: ["resLow", "✓", "lvl-low"], moderate: ["resModerate", "!", "lvl-moderate"],
    high: ["resHigh", "!", "lvl-high"], insufficient_data: ["resRetry", "↻", "lvl-none"] };
  const level = map[r.overall_level] ? r.overall_level : "insufficient_data";
  const [titleKey, icon, cls] = map[level];
  const badge = $("#res-badge"); badge.className = "badge " + cls; badge.textContent = icon;
  $("#res-title").textContent = t(titleKey);
  $("#res-message").textContent = (r.message && (r.message[lang] || r.message.en)) || "";
  const sup = $("#res-support");
  if (r.support_line) { sup.textContent = r.support_line[lang] || r.support_line.en; sup.classList.remove("hidden"); }
  else sup.classList.add("hidden");
  const issues = Object.values(r.recording_quality || {}).flatMap((q) => q.issues || []);
  const qb = $("#res-quality");
  if (issues.length) {
    qb.innerHTML = ""; const h = document.createElement("strong"); h.textContent = t("qualityTitle"); qb.appendChild(h);
    const ul = document.createElement("ul"); issues.forEach((i) => { const li = document.createElement("li"); li.textContent = i; ul.appendChild(li); });
    qb.appendChild(ul); qb.classList.remove("hidden");
  } else qb.classList.add("hidden");
  const next = $("#res-next"); next.innerHTML = "";
  for (const line of t("next_" + level)) { const li = document.createElement("li"); li.textContent = line; next.appendChild(li); }
  $("#res-disclaimer").textContent = t("disclaimer");
  $("#again").textContent = r.retry_needed ? t("redo") : t("done");
}

// ── code step: errors shown next to the field, input preserved ──
function showCodeError(msg) {
  const err = $("#code-error"), inp = $("#code");
  err.textContent = msg; err.classList.remove("hidden"); inp.setAttribute("aria-invalid", "true"); inp.focus();
}
function clearCodeError() { $("#code-error").classList.add("hidden"); $("#code").removeAttribute("aria-invalid"); }

// ── preferences ──
function setTextSize(size) {
  document.documentElement.classList.toggle("text-large", size === "large");
  document.querySelectorAll("[data-size]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.size === size)));
  saved.set("svaara_text", size === "large" ? "large" : null);
}
document.querySelectorAll("[data-size]").forEach((b) => b.addEventListener("click", () => setTextSize(b.dataset.size)));
document.querySelectorAll(".lang button").forEach((b) => b.addEventListener("click", () => { lang = b.dataset.lang; saved.set("svaara_lang", lang); applyLang(); }));

// ── wiring ──
const params = new URLSearchParams(location.search);
if (params.get("code")) $("#code").value = params.get("code").toUpperCase();
else if (saved.get("svaara_code")) { $("#code").value = saved.get("svaara_code"); $("#remember").checked = true; }
if (params.get("lang") === "hi" || (!params.get("lang") && saved.get("svaara_lang") === "hi")) lang = "hi";
if (saved.get("svaara_text") === "large") setTextSize("large");

$("#code").addEventListener("input", clearCodeError);
$("#code-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const c = $("#code").value.trim().toUpperCase();
  if (!c) { showCodeError(t("codeEmpty")); return; }
  if (!/^SV-[A-Z0-9]{6}$/.test(c)) { showCodeError(t("codeFormat")); return; }
  clearCodeError(); $("#code").value = c;
  state.code = c; saved.set("svaara_code", $("#remember").checked ? c : null); show("consent");
});
$("#back-code").addEventListener("click", () => show("code"));
$("#consent").addEventListener("change", (e) => { $("#to-vowel").disabled = !e.target.checked; });
$("#to-vowel").addEventListener("click", () => show("vowel"));
$("#to-speech").addEventListener("click", () => show("speech"));
$("#to-questions").addEventListener("click", () => show("questions"));
$("#skip-q").addEventListener("click", () => submit(false));
$("#submit").addEventListener("click", () => submit(true));
$("#again").addEventListener("click", () => {
  if (state.result && state.result.retry_needed) { state.vowel = state.speech = null; state.result = null; show("vowel"); }
  else { state.result = null; show("code"); }
});
setupTask("vowel", { maxSec: 6, minSec: 2.5, nextBtn: "#to-speech" });
setupTask("speech", { maxSec: 40, minSec: 8, nextBtn: "#to-questions" });
fetch("/static/questionnaire.json").then((r) => r.json()).then((s) => { schema = s; renderQuestions(); }).catch(() => {});
applyLang();
show("code");
