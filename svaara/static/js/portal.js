"use strict";
// Svaara clinician portal. Hash routes: #/  #/patients/:id  #/screenings/:id  #/analytics
// All user-supplied text is inserted with textContent (no innerHTML) to prevent XSS.
// Follows the Quiet Gesture UX rules: actionable first ("needs attention"), status in text not colour alone,
// observed data vs model estimate vs clinician-confirmed information labelled, designed loading/empty/error states.

const $ = (s) => document.querySelector(s);
const DOMAINS = {
  anaemia: { label: "Anaemia", color: "#b5476b" },
  respiratory: { label: "Respiratory", color: "#2b6cb0" },
  voice: { label: "Voice / neuro", color: "#7a5bc4" },
  depression: { label: "Low mood", color: "#b8662a" },
  anxiety: { label: "Anxiety", color: "#1f8a7a" },
};
const LEVEL_TEXT = { low: "Low", moderate: "Moderate", high: "High", insufficient_data: "Retry needed" };
const STATUS_TEXT = { new: "Awaiting review", reviewed: "Reviewed", follow_up: "Follow-up", referred: "Referred" };
const FEATURES = {
  "vowel.jitter_local_pct": ["Jitter (local)", "%", 2], "vowel.jitter_rap_pct": ["Jitter (RAP)", "%", 2],
  "vowel.shimmer_local_pct": ["Shimmer (local)", "%", 2], "vowel.shimmer_db": ["Shimmer", "dB", 2],
  "vowel.hnr_db": ["HNR", "dB", 1], "vowel.cpps_db": ["CPPS", "dB", 1], "vowel.f0_mean_hz": ["F0 (vowel)", "Hz", 0],
  "vowel.phonation_time_s": ["Phonation time", "s", 1], "vowel.voice_break_ratio": ["Voice breaks", "", 3],
  "vowel.alpha_ratio_db": ["Alpha ratio", "dB", 1], "vowel.hf_energy_ratio_db": ["HF energy ratio", "dB", 1],
  "speech.speech_rate_syl_s": ["Speech rate", "syl/s", 2], "speech.articulation_rate_syl_s": ["Articulation rate", "syl/s", 2],
  "speech.pause_ratio": ["Pause ratio", "", 2], "speech.mean_pause_s": ["Mean pause", "s", 2],
  "speech.pauses_per_min": ["Pauses / min", "", 1], "speech.f0_mean_hz": ["F0 (speech)", "Hz", 0],
  "speech.f0_sd_st": ["Pitch variability", "st", 2], "speech.f0_range_st": ["Pitch range", "st", 1],
  "speech.intensity_sd_db": ["Loudness variability", "dB", 1], "speech.speaking_time_s": ["Speaking time", "s", 1],
};
const SOURCES = {
  measured: ["source-measured", "Measured", "Computed directly from the recording"],
  estimate: ["source-estimate", "Svaara estimate", "Model inference from voice measures. Not a diagnosis."],
  reported: ["source-reported", "Patient reported", "Answers the patient gave in the app"],
  clinician: ["source-clinician", "Clinician entered", "Entered or confirmed by a clinician"],
};
const ICONS = {
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z"/>',
  alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  cloud: '<path d="M18 10h-1.3A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/><path d="M12 13v4M12 9h.01"/>',
};

// ── tiny DOM helpers ──
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : String(kid));
  return el;
}
function icon(name, size = 22) {
  const span = h("span", { "aria-hidden": "true" });
  span.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
  return span;
}
const pill = (lvl) => h("span", { class: "pill lvl-" + (lvl || "none") }, LEVEL_TEXT[lvl] || "No checks yet");
const statusTag = (st) => h("span", { class: "status-tag status-" + st }, STATUS_TEXT[st] || st);
const source = (k) => { const [cls, text, title] = SOURCES[k]; return h("span", { class: "source " + cls, title }, text); };
const fmtDate = (d, time = false) => d ? new Date(d).toLocaleString(undefined, time
  ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }
  : { day: "numeric", month: "short", year: "numeric" }) : "—";
const age = (by) => by ? new Date().getFullYear() - by : null;
const fmtNum = (v, d = 2) => (v == null || Number.isNaN(v)) ? "—" : Number(v).toFixed(d);
function toast(msg, kind = "") {
  const el = h("div", { class: "toast " + kind, role: kind === "error" ? "alert" : "status" }, msg);
  $("#toasts").append(el); setTimeout(() => el.remove(), 4500);
}
const td = (label, ...kids) => h("td", { "data-label": label }, ...kids);
function emptyState(iconName, title, text, action) {
  return h("div", { class: "state" }, h("div", { class: "icon" }, icon(iconName, 26)), h("h2", {}, title), h("p", {}, text), action || null);
}

// ── session & API ──
const store = { get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch {} }, del(k) { try { sessionStorage.removeItem(k); } catch {} } };
let token = store.get("svaara_token");
let me = JSON.parse(store.get("svaara_doctor") || "null");

async function api(path, opts = {}) {
  const res = await fetch("/api/v1" + path, { ...opts, headers: { "Content-Type": "application/json",
    ...(token ? { Authorization: "Bearer " + token } : {}), ...(opts.headers || {}) } });
  if (res.status === 401) { logout(); throw new Error("Your session has ended. Please sign in again."); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request could not be completed.");
  return data;
}
function logout() { token = null; me = null; store.del("svaara_token"); store.del("svaara_doctor"); route(); }

// ── router ──
const VIEWS = ["login", "dashboard", "patient", "screening", "analytics"];
function showView(v) {
  VIEWS.forEach((x) => $("#view-" + x).classList.toggle("hidden", x !== v));
  ["#who", "#btn-new", "#btn-logout", "#nav"].forEach((s) => $(s).classList.toggle("hidden", v === "login"));
  const navKey = v === "analytics" ? "analytics" : "dashboard";
  document.querySelectorAll("#nav a").forEach((a) => { if (a.dataset.nav === navKey && v !== "login") a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  if (me) {
    $("#who-name").textContent = me.full_name;
    $("#who-initials").textContent = (me.full_name || "?").replace(/^(Dr\.?\s+)/i, "").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  }
}
function loadingState(v) {
  const view = $("#view-" + v);
  view.setAttribute("aria-busy", "true");
  view.replaceChildren(h("div", { class: "state", role: "status" }, h("div", { class: "spinner", "aria-hidden": "true" }), h("p", {}, "Loading…")));
  showView(v);
}
async function route() {
  if (!token) { showView("login"); document.title = "Sign in · Svaara clinician portal"; return; }
  const hash = location.hash || "#/";
  let m, v = "dashboard", fn;
  if ((m = hash.match(/^#\/patients\/(\d+)/))) { v = "patient"; fn = () => renderPatient(m[1]); }
  else if ((m = hash.match(/^#\/screenings\/([\w-]+)/))) { v = "screening"; fn = () => renderScreening(m[1]); }
  else if (hash.startsWith("#/analytics")) { v = "analytics"; fn = renderAnalytics; }
  else fn = renderDashboard;
  loadingState(v);
  try { await fn(); }
  catch (e) {
    if (!token) return;
    $("#view-" + v).replaceChildren(h("div", { class: "card" }, emptyState("cloud", "This page could not be loaded", e.message,
      h("button", { type: "button", onclick: route }, "Try again"))));
    showView(v);
  } finally { $("#view-" + v).removeAttribute("aria-busy"); }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

// ── login ──
$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#login-error"), btn = $("#login-submit");
  err.classList.add("hidden");
  const email = $("#email"), pw = $("#password");
  [email, pw].forEach((i) => i.removeAttribute("aria-invalid"));
  if (!email.value.trim() || !pw.value) {
    err.textContent = "Enter your work email and password."; err.classList.remove("hidden");
    (email.value.trim() ? pw : email).setAttribute("aria-invalid", "true"); (email.value.trim() ? pw : email).focus(); return;
  }
  btn.disabled = true; btn.textContent = "Signing in…";
  try {
    const res = await fetch("/api/v1/auth/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: email.value, password: pw.value }) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(res.status === 401 ? "That email and password don't match. Please try again." : (data.detail || "Sign-in failed. Please try again."));
    token = data.access_token; me = data.doctor;
    store.set("svaara_token", token); store.set("svaara_doctor", JSON.stringify(me));
    pw.value = ""; location.hash = "#/"; route();
  } catch (ex) { err.textContent = ex.message; err.classList.remove("hidden"); pw.setAttribute("aria-invalid", "true"); pw.focus(); }
  finally { btn.disabled = false; btn.textContent = "Sign in"; }
});
$("#btn-logout").addEventListener("click", logout);

// ── dashboard ──
const filters = { q: "", level: "", needs_review: false };
async function renderDashboard() {
  const qs = new URLSearchParams();
  if (filters.q) qs.set("q", filters.q);
  if (filters.level) qs.set("level", filters.level);
  if (filters.needs_review) qs.set("needs_review", "true");
  const data = await api("/patients?" + qs);
  const s = data.summary;
  const filtered = !!(filters.q || filters.level || filters.needs_review);
  const view = $("#view-dashboard");
  document.title = "Patients · Svaara clinician portal";

  const search = h("input", { type: "search", id: "pt-search", placeholder: "Name, code or MRN", value: filters.q, autocomplete: "off" });
  let tmr; search.addEventListener("input", () => { clearTimeout(tmr); tmr = setTimeout(() => { filters.q = search.value.trim(); renderDashboard().then(() => { const i = $("#pt-search"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }); }, 300); });
  const lvl = h("select", { id: "pt-level" },
    ...[["", "All risk levels"], ["high", "High"], ["moderate", "Moderate"], ["low", "Low"]].map(([v, t]) => h("option", { value: v, selected: filters.level === v }, t)));
  lvl.addEventListener("change", () => { filters.level = lvl.value; renderDashboard(); });
  const rev = h("input", { type: "checkbox", checked: filters.needs_review, id: "pt-review" });
  rev.addEventListener("change", () => { filters.needs_review = rev.checked; renderDashboard(); });

  const tile = (n, lab, cls, ic) => h("div", { class: "card stat " + (cls || "") }, h("div", { class: "num" }, n), h("div", { class: "lab" }, icon(ic, 16), lab));

  // what needs attention first: high latest risk or checks awaiting review
  const attention = data.patients.filter((p) => p.last_level === "high" || p.pending_review > 0).slice(0, 6);
  const attentionCard = filtered ? null : attention.length
    ? h("section", { class: "card stack attention", "aria-labelledby": "h-attn" },
        h("div", { class: "card-head" }, h("h2", { id: "h-attn" }, "Needs attention"), h("span", { class: "small muted" }, "High latest risk or checks awaiting your review")),
        h("ul", { class: "attention-list" }, ...attention.map((p) => h("li", {},
          h("div", {}, h("strong", {}, p.full_name), h("div", { class: "meta" },
            [p.pending_review ? `${p.pending_review} check${p.pending_review > 1 ? "s" : ""} awaiting review` : "Reviewed",
             "last check " + fmtDate(p.last_screening_at)].join(" · "))),
          pill(p.last_level),
          h("a", { class: "btn small secondary", href: "#/patients/" + p.id, "aria-label": `Review ${p.full_name}` }, "Review")))))
    : h("div", { class: "callout ok" }, h("strong", {}, "No one needs attention right now. "), "All high-risk results have been reviewed.");

  const rows = data.patients.map((p) => h("tr", { class: "clickable", onclick: (e) => { if (e.target.closest("a")) return; location.hash = "#/patients/" + p.id; } },
    h("td", { class: "primary", "data-label": "Patient" }, h("a", { class: "row-link", href: "#/patients/" + p.id }, p.full_name), h("div", { class: "small muted mono" }, p.code)),
    td("Sex · age", [p.sex ? p.sex[0].toUpperCase() + p.sex.slice(1) : "", age(p.birth_year) ? (p.sex ? " · " : "") + age(p.birth_year) + " y" : ""].join("") || "—"),
    td("Latest risk", pill(p.last_level)),
    td("Review", p.pending_review ? h("span", { class: "status-tag status-new" }, p.pending_review + " awaiting") : h("span", { class: "muted small" }, "Up to date")),
    h("td", { class: "num", "data-label": "Checks" }, p.screenings),
    td("Last check", fmtDate(p.last_screening_at))));

  view.replaceChildren(
    h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Patients"), h("p", { class: "muted" }, "Sorted by latest risk, then by checks awaiting review."))),
    h("div", { class: "grid grid-4" }, tile(s.patients, "Patients", "", "users"), tile(s.high, "High latest risk", "high", "alert"),
      tile(s.moderate, "Moderate latest risk", "mod", "alert"), tile(s.pending_review, "Checks awaiting review", "info", "inbox")),
    attentionCard,
    h("section", { class: "card stack", "aria-labelledby": "h-all" },
      h("div", { class: "card-head" }, h("h2", { id: "h-all" }, filtered ? `Matching patients (${data.patients.length})` : `All patients (${data.patients.length})`)),
      h("div", { class: "filters" },
        h("div", { class: "search" }, h("label", { for: "pt-search", class: "sr-only" }, "Search patients"), search),
        h("div", {}, h("label", { for: "pt-level", class: "sr-only" }, "Filter by latest risk"), lvl),
        h("label", { class: "check", for: "pt-review" }, rev, h("span", {}, "Awaiting review only"))),
      data.patients.length ? h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
        h("caption", { class: "sr-only" }, "Patients, sorted by latest risk"),
        h("thead", {}, h("tr", {}, ...["Patient", "Sex · age", "Latest risk", "Review", "Checks", "Last check"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, rows)))
        : filtered ? emptyState("users", "No patients match these filters", "Try a different name or code, or clear the filters.",
            h("button", { type: "button", class: "secondary", onclick: () => { filters.q = ""; filters.level = ""; filters.needs_review = false; renderDashboard(); } }, "Clear filters"))
          : emptyState("users", "No patients yet", "Register a patient to get their code, then share the voice-check link with them.",
            h("button", { type: "button", onclick: openNewPatient }, "Register a patient"))));
  showView("dashboard");
}

// ── charts ──
function lineChart(points, series, { height = 220, yMax = 100, bands = true, label = "Chart" } = {}) {
  const W = 760, H = height, L = 40, R = 30, T = 12, B = 28;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("class", "chart"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label);
  const el = (n, a) => { const e = document.createElementNS(ns, n); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
  const n = points.length;
  const x = (i) => n === 1 ? (L + W - R) / 2 : L + (i * (W - L - R)) / (n - 1);
  let lo = 0, hi = yMax;
  if (yMax == null) {
    const vals = points.flatMap((p) => series.map((s) => p[s.key])).filter((v) => v != null);
    lo = Math.min(...vals); hi = Math.max(...vals); const pad = (hi - lo) * 0.15 || Math.abs(hi) * 0.1 || 1; lo -= pad; hi += pad;
  }
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  if (bands && yMax === 100) {
    el("rect", { x: L, y: y(100), width: W - L - R, height: y(60) - y(100), fill: "var(--high-bg)", opacity: 0.7 });
    el("rect", { x: L, y: y(60), width: W - L - R, height: y(35) - y(60), fill: "var(--mod-bg)", opacity: 0.7 });
    el("text", { x: W - R - 4, y: y(100) + 14, "text-anchor": "end" }).textContent = "High";
    el("text", { x: W - R - 4, y: y(60) + 14, "text-anchor": "end" }).textContent = "Moderate";
  }
  for (let k = 0; k <= 4; k++) {
    const v = lo + ((hi - lo) * k) / 4;
    el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid-line" });
    el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }).textContent = yMax == null ? (+v.toFixed(2)).toString() : Math.round(v);
  }
  points.forEach((p, i) => {
    if (n <= 8 || i % Math.ceil(n / 8) === 0 || i === n - 1)
      el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }).textContent = new Date(p.date).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  });
  for (const s of series) {
    const pts = points.map((p, i) => [x(i), p[s.key]]).filter(([, v]) => v != null);
    if (!pts.length) continue;
    el("polyline", { points: pts.map(([a, v]) => `${a},${y(v)}`).join(" "), fill: "none", stroke: s.color, "stroke-width": 2.5, "stroke-linejoin": "round" });
    for (const [a, v] of pts) { const c = el("circle", { cx: a, cy: y(v), r: 3.5, fill: s.color }); const tt = document.createElementNS(ns, "title"); tt.textContent = `${s.label}: ${fmtNum(v, 1)}`; c.appendChild(tt); }
  }
  return svg;
}
const legend = (series) => h("div", { class: "legend" }, ...series.map((s) => { const i = h("i"); i.style.background = s.color; return h("span", {}, i, s.label); }));

// ── patient ──
async function renderPatient(id) {
  const d = await api("/patients/" + id);
  const p = d.patient;
  document.title = `${p.full_name} · Svaara clinician portal`;
  const link = `${location.origin}/screen?code=${encodeURIComponent(p.code)}`;
  const copyBtn = () => h("button", { type: "button", class: "secondary", onclick: async () => {
    try { await navigator.clipboard.writeText(link); toast("Voice-check link copied", "success"); } catch { toast(link); } } }, "Copy voice-check link");
  const copy = copyBtn();
  const series = Object.entries(DOMAINS).map(([k, v]) => ({ key: k, label: v.label, color: v.color }));
  const featSel = h("select", { id: "feat-sel" }, ...Object.keys(d.feature_trend[0] || {}).filter((k) => k !== "date")
    .map((k) => h("option", { value: k }, (FEATURES[k] || [k])[0] + (FEATURES[k] && FEATURES[k][1] ? ` (${FEATURES[k][1]})` : ""))));
  const featBox = h("div");
  const drawFeat = () => { const k = featSel.value; featBox.replaceChildren(d.feature_trend.some((r) => r[k] != null)
    ? lineChart(d.feature_trend, [{ key: k, label: (FEATURES[k] || [k])[0], color: "#0e6b62" }], { height: 180, yMax: null, bands: false, label: `${(FEATURES[k] || [k])[0]} over time` })
    : h("p", { class: "muted" }, "No data for this measure yet.")); };
  featSel.addEventListener("change", drawFeat);

  const kinds = d.result_kinds || {};
  const addRes = h("button", { type: "button", class: "secondary small", onclick: () => openResultDialog(p.id, kinds) }, "+ Add result");
  const resRows = d.results.map((r) => h("tr", {},
    h("td", { class: "primary", "data-label": "Measurement" }, (kinds[r.kind] || {}).label || r.kind),
    h("td", { class: "num", "data-label": "Value" }, `${r.value} ${(kinds[r.kind] || {}).unit || ""}`),
    td("Date", fmtDate(r.measured_at)), td("Note", h("span", { class: "small muted" }, r.note || "—")),
    td("", h("button", { type: "button", class: "ghost small", "aria-label": `Delete ${(kinds[r.kind] || {}).label || r.kind} result from ${fmtDate(r.measured_at)}`,
      onclick: async () => { if (!confirm("Delete this clinical result? This cannot be undone.")) return;
        try { await api(`/patients/${p.id}/results/${r.id}`, { method: "DELETE" }); toast("Result deleted", "success"); renderPatient(p.id); } catch (e) { toast(e.message, "error"); } } }, "Delete"))));
  const ot = d.over_time || {};
  const otBox = ot.available ? h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "How this person's measures are moving"), source("measured")),
      h("p", { class: "small muted" }, `Across ${ot.n_checks} checks. Trend = Spearman correlation with time; pairs = measures that move together (|rho| ≥ 0.6).`),
      h("div", { class: "grid grid-2" },
        h("div", {}, h("h3", {}, "Trends over time"), h("div", { class: "table-wrap" }, h("table", { class: "plain" },
          h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Measure"), h("th", { scope: "col" }, "Direction"), h("th", { scope: "col" }, "rho"), h("th", { scope: "col" }, "Change / 30 d"))),
          h("tbody", {}, ...ot.trends.slice(0, 8).map((t) => h("tr", {}, h("td", {}, t.label),
            h("td", {}, h("span", { class: "tag " + (t.direction === "flat" ? "" : "warn") }, t.direction)),
            h("td", { class: "rho" }, fmtNum(t.rho_time, 2)), h("td", { class: "num" }, fmtNum(t.slope_per_30d, 2)))))))),
        h("div", {}, h("h3", {}, "Measures moving together"), ot.pairs.length ? h("ul", { class: "evidence" },
          ...ot.pairs.map((pr) => h("li", {}, `${pr.a} and ${pr.b}: `, h("span", { class: "rho" }, fmtNum(pr.rho, 2)), ` (n ${pr.n})`)))
          : h("p", { class: "muted small" }, "No strongly coupled measures yet."))))
    : h("section", { class: "card" }, h("h2", {}, "How this person's measures are moving"),
        h("p", { class: "muted small" }, `Available after 4 usable checks (${ot.n_checks || 0} so far).`));

  const rows = d.screenings.map((s) => h("tr", { class: "clickable", onclick: (e) => { if (e.target.closest("a")) return; location.hash = "#/screenings/" + s.id; } },
    h("td", { class: "primary", "data-label": "Date" }, h("a", { class: "row-link", href: "#/screenings/" + s.id }, fmtDate(s.created_at, true))),
    td("Overall", pill(s.overall_level)),
    td("Flags", h("span", { class: "row" }, ...Object.entries(s.domains).filter(([, v]) => v.level === "high" || v.level === "moderate")
      .map(([k, v]) => h("span", { class: "pill lvl-" + v.level }, DOMAINS[k].label + " " + v.score)),
      Object.values(s.domains).every((v) => v.level !== "high" && v.level !== "moderate") ? h("span", { class: "muted small" }, "None") : null)),
    td("Status", statusTag(s.status)),
    td("Source", h("span", { class: "small muted" }, s.source))));

  $("#view-patient").replaceChildren(
    h("a", { href: "#/", class: "back" }, h("span", { "aria-hidden": "true" }, "←"), " All patients"),
    h("div", { class: "page-head" },
      h("div", { class: "grow" }, h("h1", {}, p.full_name), h("div", { class: "patient-meta" },
        h("span", { class: "mono" }, p.code), p.external_id ? h("span", {}, "ID " + p.external_id) : null,
        p.sex ? h("span", {}, p.sex) : null, age(p.birth_year) ? h("span", {}, age(p.birth_year) + " years") : null,
        d.assigned_doctor ? h("span", {}, "Clinician: " + d.assigned_doctor) : null)),
      h("div", { class: "row" }, h("span", { class: "small muted" }, "Latest:"), pill(p.last_level), copy)),
    p.notes ? h("div", { class: "callout small" }, p.notes) : null,
    d.trend.length ? h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Risk estimates over time"), source("estimate")),
      h("p", { class: "small muted" }, "Shaded bands: moderate (35 to 59) and high (60+). Each point is one voice check. Estimates support, and do not replace, clinical judgement."),
      lineChart(d.trend, series, { label: "Risk estimates by area over time" }), legend(series))
      : h("section", { class: "card" }, emptyState("inbox", "No voice checks yet", `Share the code ${p.code} or the voice-check link with ${p.full_name}.`, copyBtn()))
    ,
    d.feature_trend.length ? h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Voice measure trend"), source("measured")),
      h("div", {}, h("label", { for: "feat-sel" }, "Measure"), featSel), featBox) : null,
    h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, `Voice checks (${d.screenings.length})`)),
      d.screenings.length ? h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
        h("thead", {}, h("tr", {}, ...["Date", "Overall", "Flags", "Status", "Source"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows)))
        : h("p", { class: "muted" }, "None yet.")),
    h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, `Clinical results (${d.results.length})`), source("clinician"), addRes),
      h("p", { class: "small muted" }, "Lab and clinical reference values (Hb, PHQ-9, GAD-7, SpO2, FEV1, ENT diagnosis). Each is paired with the nearest voice check on the Analytics page."),
      d.results.length ? h("div", { class: "table-wrap" }, h("table", { class: "plain responsive" },
        h("thead", {}, h("tr", {}, ...["Measurement", "Value", "Date", "Note", ""].map((t) => h("th", { scope: "col" }, t ? t : h("span", { class: "sr-only" }, "Actions"))))), h("tbody", {}, resRows)))
        : h("p", { class: "muted small" }, "None recorded yet.")),
    otBox);
  if (d.feature_trend.length) drawFeat();
  showView("patient");
}

// ── screening detail ──
function evidenceDetail(e) {
  if (e.value == null || e.indicator.startsWith("sym.")) return "";
  if (e.indicator.startsWith("q.")) return h("span", { class: "muted" }, ` (score ${e.value}/6; 3+ is a positive screen)`);
  if (e.indicator === "derived.f0_z") return h("span", { class: "muted" }, ` (${fmtNum(e.value, 1)} SD above the age/sex norm)`);
  const meta = FEATURES[e.indicator];
  const unit = meta && meta[1] ? " " + meta[1] : "";
  return h("span", { class: "muted" }, ` (${fmtNum(e.value, meta ? meta[2] : 2)}${unit}; typical ${e.reference}${unit})`);
}
async function renderScreening(id) {
  const s = await api("/screenings/" + id);
  const sc = s.scores;
  document.title = `Voice check · ${s.patient.full_name} · Svaara clinician portal`;
  const domainRows = Object.entries(sc.domains).map(([k, d]) => {
    const bar = h("div", { class: "bar", role: "img", "aria-label": `${d.title}: ${d.score == null ? "no score" : d.score + " out of 100"}${d.baseline_score != null ? `, personal baseline ${d.baseline_score}` : ""}` }, h("span", { class: "fill-" + d.level }));
    if (d.score != null) bar.firstChild.style.width = d.score + "%";
    if (d.baseline_score != null) { const t = h("i", { class: "tick", title: "Personal baseline" }); t.style.left = d.baseline_score + "%"; bar.append(t); }
    return h("div", { class: "domain-block" },
      h("div", { class: "domain" },
        h("div", {}, h("strong", {}, d.title), h("div", { class: "small muted" }, "Confidence: " + d.confidence,
          d.trend ? ` · ${d.trend} vs baseline (${d.change_from_baseline > 0 ? "+" : ""}${d.change_from_baseline})` : "")),
        bar, h("div", { class: "num" }, d.score == null ? "—" : d.score)),
      h("div", { class: "row" }, pill(d.level), h("span", { class: "small" }, d.action)),
      d.evidence.length ? h("ul", { class: "evidence" }, ...d.evidence.map((e) => h("li", {}, e.finding, evidenceDetail(e)))) : null);
  });

  const featRows = [];
  for (const task of ["vowel", "speech"]) {
    const t = s.analysis[task]; if (!t) continue;
    for (const [k, v] of Object.entries(t.features || {})) {
      const meta = FEATURES[`${task}.${k}`]; if (!meta || typeof v !== "number") continue;
      featRows.push(h("tr", {}, h("td", { class: "primary", "data-label": "Measure" }, meta[0]), h("td", { class: "num", "data-label": "Value" }, fmtNum(v, meta[2]) + (meta[1] ? " " + meta[1] : "")),
        td("Task", h("span", { class: "small muted" }, task === "vowel" ? "Sustained vowel" : "Reading"))));
    }
  }
  const qual = ["vowel", "speech"].filter((t) => s.analysis[t]).map((t) => {
    const q = s.analysis[t].quality;
    const label = { good: "Good", warn: "Usable with issues", poor: "Poor" }[q.status] || q.status;
    return h("div", {}, h("div", { class: "row" }, h("strong", { class: "grow" }, t === "vowel" ? "Sustained vowel" : "Reading"),
      h("span", { class: "pill " + (q.status === "good" ? "lvl-low" : q.status === "warn" ? "lvl-moderate" : "lvl-high") }, label)),
      h("div", { class: "small muted" }, `${q.duration_s}s · level ${q.level_dbfs} dBFS · SNR ${q.snr_db != null ? q.snr_db + " dB" : "n/a"} · voiced ${Math.round(q.voiced_fraction * 100)}%`),
      q.issues.length ? h("ul", { class: "evidence" }, ...q.issues.map((i) => h("li", {}, i))) : null);
  });
  const qs = s.questionnaire && s.questionnaire.scored || {};
  const qItems = [];
  const screenPill = (pos) => pos ? h("span", { class: "pill lvl-high" }, "Positive screen") : h("span", { class: "pill lvl-low" }, "Negative screen");
  if (qs.phq2) qItems.push(h("div", { class: "row" }, h("span", { class: "grow" }, `PHQ-2: ${qs.phq2.score}/6`), screenPill(qs.phq2.positive)));
  if (qs.gad2) qItems.push(h("div", { class: "row" }, h("span", { class: "grow" }, `GAD-2: ${qs.gad2.score}/6`), screenPill(qs.gad2.positive)));
  if (qs.symptoms) qItems.push(h("div", {}, "Symptoms: " + (qs.symptoms.length ? qs.symptoms.join(", ") : "none reported")));

  const status = h("select", { id: "rv-status" }, ...Object.entries(STATUS_TEXT).map(([v, t]) => h("option", { value: v, selected: s.status === v }, t)));
  const note = h("textarea", { id: "rv-note", placeholder: "What you decided and why (visible to clinicians only)" }); note.value = s.review_note || "";
  const save = h("button", { type: "button", class: "block", onclick: async () => {
    save.disabled = true; save.textContent = "Saving…";
    try { await api("/screenings/" + id, { method: "PATCH", body: JSON.stringify({ status: status.value, review_note: note.value }) }); toast("Review saved", "success"); renderScreening(id); }
    catch (e) { toast(e.message, "error"); save.disabled = false; save.textContent = "Save review"; } } }, "Save review");

  $("#view-screening").replaceChildren(
    h("a", { href: "#/patients/" + s.patient.id, class: "back" }, h("span", { "aria-hidden": "true" }, "←"), " " + s.patient.full_name),
    h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Voice check, " + fmtDate(s.created_at, true)),
      h("div", { class: "patient-meta" }, h("span", {}, s.patient.full_name), h("span", { class: "mono" }, s.patient.code), h("span", {}, "source " + s.source), h("span", { class: "small" }, `${s.engine} · ${s.ruleset}`))),
      h("div", { class: "row" }, pill(s.overall_level), statusTag(s.status), h("button", { type: "button", class: "secondary small", onclick: () => window.print() }, "Print"))),
    h("div", { class: "callout small" }, sc.disclaimer),
    h("div", { class: "two-col" },
      h("div", { class: "stack" },
        h("section", { class: "card", "aria-labelledby": "h-risk" }, h("div", { class: "card-head" }, h("h2", { id: "h-risk" }, "Risk estimates"), source("estimate")),
          h("p", { class: "small muted" }, "Each estimate lists the voice measurements behind it. Use them alongside your own assessment."),
          ...domainRows,
          sc.baseline && sc.baseline.available ? h("p", { class: "small muted" }, `Compared with this person's own baseline from ${sc.baseline.screenings_used} earlier checks (dark tick on each bar).`)
            : h("p", { class: "small muted" }, "A personal baseline is built after 3 usable checks.")),
        h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Voice measures"), source("measured")),
          h("div", { class: "table-wrap" }, h("table", { class: "plain responsive" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Measure"), h("th", { scope: "col" }, "Value"), h("th", { scope: "col" }, "Task"))), h("tbody", {}, featRows))))),
      h("div", { class: "stack sticky-col" },
        h("section", { class: "card stack", "aria-labelledby": "h-review" }, h("div", { class: "card-head" }, h("h2", { id: "h-review" }, "Your review"), source("clinician")),
          s.reviewed_by ? h("p", { class: "small muted" }, `Last reviewed by ${s.reviewed_by}, ${fmtDate(s.reviewed_at, true)}`) : h("p", { class: "small muted" }, "Not reviewed yet."),
          h("div", { class: "field" }, h("label", { for: "rv-status" }, "Decision"), status),
          h("div", { class: "field" }, h("label", { for: "rv-note" }, "Clinical note"), note), save),
        sc.drift && sc.drift.length ? h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Changes from personal baseline"), source("measured")),
          h("ul", { class: "evidence" }, ...sc.drift.map((d) => h("li", {}, `${(FEATURES[d.feature] || [d.feature])[0]}: ${fmtNum(d.value)} vs baseline ${fmtNum(d.baseline)} (z ${d.z})`)))) : null,
        qItems.length ? h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Self-report"), source("reported")), ...qItems) : null,
        h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Recording quality"), source("measured")), ...qual))));
  showView("screening");
}

// ── clinical result dialog ──
const rdlg = $("#dlg-result");
let resultPatientId = null;
function openResultDialog(pid, kinds) {
  resultPatientId = pid;
  const sel = $("#rs-kind"); sel.replaceChildren(...Object.entries(kinds).map(([k, v]) => h("option", { value: k }, `${v.label} (${v.unit})`)));
  $("#result-form").reset(); $("#rs-error").classList.add("hidden"); $("#rs-date").valueAsDate = new Date(); rdlg.showModal(); $("#rs-value").focus();
}
["#rs-cancel", "#rs-close"].forEach((s) => $(s).addEventListener("click", () => rdlg.close()));
$("#result-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#rs-error"), val = $("#rs-value");
  if (val.value === "" || Number.isNaN(Number(val.value))) { err.textContent = "Enter a numeric value."; err.classList.remove("hidden"); val.setAttribute("aria-invalid", "true"); val.focus(); return; }
  val.removeAttribute("aria-invalid"); err.classList.add("hidden");
  const body = { kind: $("#rs-kind").value, value: Number(val.value), note: $("#rs-note").value.trim() || null,
    measured_at: $("#rs-date").value ? new Date($("#rs-date").value + "T12:00:00").toISOString() : null };
  const btn = $("#rs-save"); btn.disabled = true;
  try { await api(`/patients/${resultPatientId}/results`, { method: "POST", body: JSON.stringify(body) }); rdlg.close(); toast("Result saved", "success"); renderPatient(resultPatientId); }
  catch (ex) { err.textContent = ex.message; err.classList.remove("hidden"); }
  finally { btn.disabled = false; }
});

// ── analytics ──
const rhoColor = (r) => {
  if (r == null) return null;
  const a = Math.min(1, Math.abs(r));
  return r >= 0 ? `rgba(168,35,28,${0.12 + 0.85 * a})` : `rgba(43,108,176,${0.12 + 0.85 * a})`;
};
const pTag = (p) => p == null ? null : h("span", { class: "tag " + (p < 0.05 ? "ok" : "") }, p < 0.001 ? "p<0.001" : "p=" + p.toFixed(3));
const strengthTag = (sname) => h("span", { class: "tag" }, sname);

function scatter(points, { xlab, ylab, slope, intercept }) {
  const W = 360, H = 250, L = 44, R = 12, T = 26, B = 34, ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("class", "chart"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Scatter plot of ${ylab} against ${xlab}, ${points.length} points`);
  const el = (n, a) => { const e = document.createElementNS(ns, n); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const pad = (a) => { const lo = Math.min(...a), hi = Math.max(...a); const d = (hi - lo) * 0.08 || 1; return [lo >= 0 && lo - d < 0 ? 0 : lo - d, hi + d]; };
  const [x0, x1] = pad(xs), [y0, y1] = pad(ys);
  const X = (v) => L + (W - L - R) * (v - x0) / (x1 - x0), Y = (v) => T + (H - T - B) * (1 - (v - y0) / (y1 - y0));
  for (let k = 0; k <= 4; k++) {
    const yv = y0 + (y1 - y0) * k / 4, xv = x0 + (x1 - x0) * k / 4;
    el("line", { x1: L, x2: W - R, y1: Y(yv), y2: Y(yv), class: "grid-line" });
    el("text", { x: L - 5, y: Y(yv) + 4, "text-anchor": "end" }).textContent = (+yv.toFixed(1)).toString();
    el("text", { x: X(xv), y: H - 18, "text-anchor": "middle" }).textContent = (+xv.toFixed(2)).toString();
  }
  el("text", { x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle" }).textContent = xlab;
  el("text", { x: L, y: 12, "text-anchor": "start", "font-weight": "600" }).textContent = ylab;
  if (slope != null) el("line", { x1: X(x0), y1: Y(slope * x0 + intercept), x2: X(x1), y2: Y(slope * x1 + intercept), stroke: "var(--accent)", "stroke-width": 2, "stroke-dasharray": "5 4" });
  for (const [a, b] of points) el("circle", { cx: X(a), cy: Y(b), r: 4, fill: "var(--brand)", "fill-opacity": 0.65 });
  return svg;
}

function heatmap(m) {
  const n = m.keys.length;
  const grid = h("div", { class: "heat", role: "img", "aria-label": `Correlation matrix of ${n} measures. The strongest pairs are listed below.` });
  grid.style.gridTemplateColumns = `130px repeat(${n}, minmax(0, 1fr))`;
  grid.append(h("div"));
  for (const lab of m.labels) grid.append(h("div", { class: "collab" }, lab));
  m.spearman.forEach((row, i) => {
    grid.append(h("div", { class: "rowlab" }, m.labels[i]));
    row.forEach((v, j) => {
      const c = h("div", { class: "cell" + (v == null ? " na" : ""), title: `${m.labels[i]} vs ${m.labels[j]}: ${v == null ? "n/a" : v}` }, v == null ? "" : (i === j ? "" : v.toFixed(2)));
      if (v != null) { c.style.background = rhoColor(v); if (Math.abs(v) < 0.45) c.style.color = "var(--ink)"; }
      grid.append(c);
    });
  });
  return h("div", { class: "heat-wrap" }, grid);
}

function measureTable(measures, { adjusted = true } = {}) {
  if (!measures.length) return h("p", { class: "muted small" }, "Not enough paired data yet.");
  return h("div", { class: "table-wrap" }, h("table", { class: "plain" },
    h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Voice measure"), h("th", { scope: "col" }, "Spearman rho"), adjusted ? h("th", { scope: "col" }, "Adjusted for sex & age") : null, h("th", { scope: "col" }, "n"), h("th", { scope: "col" }, "Pearson r (95% CI)"))),
    h("tbody", {}, ...measures.map((e) => h("tr", {},
      h("td", {}, e.label, e.confounded ? h("span", { class: "tag warn", title: "Association largely explained by sex/age" }, "confounded") : null),
      h("td", {}, h("span", { class: "rho" }, fmtNum(e.spearman_rho, 2)), " ", pTag(e.spearman_p), strengthTag(e.strength)),
      adjusted ? h("td", {}, e.adjusted ? [h("span", { class: "rho" }, fmtNum(e.adjusted.spearman_rho, 2)), " ", pTag(e.adjusted.p)] : h("span", { class: "muted" }, "—")) : null,
      h("td", { class: "num" }, e.n),
      h("td", { class: "num small" }, e.pearson_r == null ? "—" : `${fmtNum(e.pearson_r, 2)} (${fmtNum(e.ci95[0], 2)} to ${fmtNum(e.ci95[1], 2)})`))))));
}

async function renderAnalytics() {
  const a = await api("/analytics");
  const view = $("#view-analytics");
  document.title = "Analytics · Svaara clinician portal";
  const tabs = ["Voice vs clinical results", "Voice vs self-report", "Measure matrix"];
  const panels = tabs.map((_, i) => h("div", { class: "stack", role: "tabpanel", id: "panel-" + i, "aria-labelledby": "tab-" + i, tabindex: "0" }));
  const select = (i, focus) => {
    tabRow.querySelectorAll("[role=tab]").forEach((b, j) => { b.setAttribute("aria-selected", String(j === i)); b.tabIndex = j === i ? 0 : -1; if (j === i && focus) b.focus(); });
    panels.forEach((p, j) => p.classList.toggle("hidden", j !== i));
  };
  const tabRow = h("div", { class: "tab-row", role: "tablist", "aria-label": "Analytics views" }, ...tabs.map((t, i) => h("button", { type: "button", role: "tab", id: "tab-" + i, "aria-controls": "panel-" + i, onclick: () => select(i),
    onkeydown: (e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); select((i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length, true); } } }, t)));

  // panel 1: clinical
  const withData = a.clinical.filter((c) => c.n_paired > 0);
  if (!withData.length) panels[0].append(h("div", { class: "card" }, emptyState("inbox", "No clinical results yet",
    `Open a patient and add Hb, PHQ-9, GAD-7, SpO2 or FEV1 values. Each is paired with the nearest voice check within ${a.pair_window_days} days.`)));
  for (const c of withData) {
    const ds = c.domain_score || {}, auc = c.auc || {};
    const head = h("div", { class: "card-head" }, h("h2", {}, `${c.label} (${c.unit})`),
      h("span", { class: "small muted" }, `${c.n_paired} of ${c.n_results} results paired with a voice check`));
    const summary = h("div", { class: "grid grid-2" },
      h("div", { class: "stack" },
        h("h3", {}, `${ds.label} vs ${c.label}`),
        ds.available ? h("p", {}, "Spearman ", h("span", { class: "rho" }, fmtNum(ds.spearman_rho, 2)), " ", pTag(ds.spearman_p), strengthTag(ds.strength),
          ds.adjusted ? h("span", { class: "small muted" }, ` · adjusted for sex & age: ${fmtNum(ds.adjusted.spearman_rho, 2)} `) : null,
          ds.confounded ? h("span", { class: "tag warn" }, "confounded") : null) : h("p", { class: "muted small" }, `Need at least ${a.min_n} pairs.`),
        auc.available ? h("div", { class: "callout info" }, h("strong", {}, `ROC-AUC ${fmtNum(auc.auc, 2)}`), ` (95% CI ${fmtNum(auc.ci95[0], 2)} to ${fmtNum(auc.ci95[1], 2)}) for detecting ${c.label} ${c.positive_rule}: ${auc.positives} positive, ${auc.negatives} negative.`,
          h("ul", { class: "evidence" }, ...auc.operating_points.map((o) => h("li", {}, `Score ≥ ${o.threshold}: sensitivity ${Math.round(o.sensitivity * 100)}%, specificity ${Math.round(o.specificity * 100)}%`)),
            auc.best ? h("li", {}, h("strong", {}, `Best cut-off in this data: score ≥ ${auc.best.threshold}`), ` (sensitivity ${Math.round(auc.best.sensitivity * 100)}%, specificity ${Math.round(auc.best.specificity * 100)}%, Youden J ${fmtNum(auc.best.youden_j, 2)})`) : null))
          : h("p", { class: "small muted" }, `ROC-AUC needs at least 3 positive and 3 negative results (${auc.positives || 0} / ${auc.negatives || 0}).`)),
      ds.points && ds.points.length >= 3 ? scatter(ds.points, { xlab: ds.label, ylab: `${c.label} (${c.unit})`, slope: ds.slope, intercept: ds.intercept }) : h("div"));
    const top = c.measures.filter((m) => m.available).slice(0, 2);
    const scat = top.length ? h("div", { class: "scatter-wrap" }, ...top.map((m) => h("div", {}, h("h3", {}, `${m.label} vs ${c.label}`),
      scatter(m.points, { xlab: m.label, ylab: c.label, slope: m.slope, intercept: m.intercept })))) : null;
    panels[0].append(h("section", { class: "card stack" }, head, summary, h("h3", {}, "Individual voice measures"), measureTable(c.measures.filter((m) => m.available)), scat));
  }
  const missing = a.clinical.filter((c) => c.n_paired === 0).map((c) => c.label);
  if (withData.length && missing.length) panels[0].append(h("p", { class: "small muted" }, "No paired data yet for: " + missing.join(", ") + "."));

  // panel 2: self-report
  for (const q of a.self_report.questionnaires) {
    panels[1].append(h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, q.label + " total"), h("span", { class: "small muted" }, `${q.n} checks with answers`)),
      measureTable(q.measures.slice(0, 10))));
  }
  const symWithData = a.self_report.symptoms.filter((s) => s.measures.length);
  panels[1].append(h("section", { class: "card stack" }, h("h2", {}, "Reported symptoms"),
    h("p", { class: "small muted" }, "Point-biserial correlation between each voice measure and whether the symptom was reported (Mann-Whitney p)."),
    symWithData.length ? h("div", { class: "table-wrap" }, h("table", { class: "plain" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Symptom"), h("th", { scope: "col" }, "Present / absent"), h("th", { scope: "col" }, "Strongest voice associations"))),
      h("tbody", {}, ...symWithData.map((s) => h("tr", {}, h("td", {}, s.label), h("td", { class: "num" }, `${s.n_present} / ${s.n_absent}`),
        h("td", {}, ...s.measures.slice(0, 3).map((m) => h("div", { class: "small" }, `${m.label}: `, h("span", { class: "rho" }, fmtNum(m.r_pb, 2)), " ", pTag(m.p),
          h("span", { class: "muted" }, ` (${fmtNum(m.mean_present, 2)} vs ${fmtNum(m.mean_absent, 2)})`)))))))))
      : h("p", { class: "muted small" }, "Needs at least 4 checks with and 4 without each symptom.")));

  // panel 3: matrix
  const m = a.matrix;
  panels[2].append(h("section", { class: "card stack" }, h("div", { class: "card-head" }, h("h2", {}, "Spearman correlation between measures"),
    h("div", { class: "scale" }, "−1", h("i", { "aria-hidden": "true" }), "+1")),
    h("p", { class: "small muted" }, `One row per voice check (n = ${m.n}). Red = positive, blue = negative; each cell also shows its value. Domain scores are built from the measures, so some correlation with them is expected.`),
    heatmap(m),
    m.strongest.length ? h("div", {}, h("h3", {}, "Strongest pairs"), h("ul", { class: "evidence" }, ...m.strongest.map((s) => h("li", {}, `${s.a} and ${s.b}: `, h("span", { class: "rho" }, fmtNum(s.rho, 2)), ` (n ${s.n})`)))) : null));

  view.replaceChildren(
    h("div", { class: "page-head" }, h("div", { class: "grow" }, h("h1", {}, "Analytics"), h("p", { class: "muted" }, `${a.n_screenings} usable voice checks from ${a.n_patients} patients · correlations need at least ${a.min_n} pairs`)),
      h("a", { class: "btn secondary small", href: "/api/v1/analytics", target: "_blank", rel: "noopener" }, "Export JSON")),
    h("div", { class: "callout small" }, a.note), tabRow, ...panels);
  select(0);
  showView("analytics");
}

// ── new patient ──
const dlg = $("#dlg-new");
function openNewPatient() { $("#new-form").reset(); $("#np-error").classList.add("hidden"); $("#np-name").removeAttribute("aria-invalid"); dlg.showModal(); $("#np-name").focus(); }
$("#btn-new").addEventListener("click", openNewPatient);
["#np-cancel", "#np-close"].forEach((s) => $(s).addEventListener("click", () => dlg.close()));
$("#new-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#np-error"), name = $("#np-name");
  if (!name.value.trim()) { err.textContent = "Enter the patient's full name."; err.classList.remove("hidden"); name.setAttribute("aria-invalid", "true"); name.focus(); return; }
  name.removeAttribute("aria-invalid"); err.classList.add("hidden");
  const body = { full_name: name.value.trim(), sex: $("#np-sex").value || null,
    birth_year: $("#np-year").value ? Number($("#np-year").value) : null, external_id: $("#np-ext").value.trim() || null,
    phone: $("#np-phone").value.trim() || null, notes: $("#np-notes").value.trim() || null };
  const btn = $("#np-save"); btn.disabled = true;
  try { const p = await api("/patients", { method: "POST", body: JSON.stringify(body) }); dlg.close();
    toast(`Registered ${p.full_name}. Their code is ${p.code}.`, "success"); location.hash = "#/patients/" + p.id; }
  catch (ex) { err.textContent = ex.message; err.classList.remove("hidden"); }
  finally { btn.disabled = false; }
});

route();
