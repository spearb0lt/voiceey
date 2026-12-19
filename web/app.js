"use strict";

/* ---------- tiny helpers ---------- */
const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem("vy." + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { localStorage.setItem("vy." + k, JSON.stringify(v)); },
};
const mb = (b) => (b / 1048576).toFixed(b > 1e8 ? 0 : 1) + " MB";
let toastTimer;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast"), err ? 4500 : 2200);
}

/* ---------- state ---------- */
const S = {
  langs: new Map(),
  pinned: [],
  lang: store.get("lang", "hin"),
  prefs: store.get("prefs", {}),   // per language: {engine, voice, variant, roman}
  rate: store.get("rate", 1),
  online: null,
  tokens: null,                    // transliteration result for the current text
  previewFor: null,                // text the tokens belong to
  voices: {},
  progress: {},
  history: [],
  filter: "mine",
};
const L = () => S.langs.get(S.lang);
const pref = () => (S.prefs[S.lang] ||= {});
const savePrefs = () => store.set("prefs", S.prefs);

/* ---------- API ---------- */
async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  const key = store.get("key", "");
  if (key) headers["X-API-Key"] = key;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.json);
  }
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) { $("#dlg-key").showModal(); throw new Error("API key required"); }
  if (!res.ok) {
    let msg = res.statusText;
    try { const d = await res.json(); msg = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail); } catch {}
    throw new Error(msg);
  }
  return res;
}

/* ---------- languages ---------- */
async function loadLanguages() {
  const d = await (await api("/api/languages")).json();
  S.langs = new Map(d.languages.map((l) => [l.code, l]));
  S.pinned = d.pinned.filter((c) => S.langs.has(c));
  if (!S.langs.has(S.lang)) S.lang = S.pinned[0] || "eng";
  renderChips();
  await renderControls();
  if ($("#dlg-langs").open) renderLangList();
}

function renderChips() {
  const el = $("#chips");
  const codes = [...S.pinned];
  if (!codes.includes(S.lang)) codes.push(S.lang);
  el.innerHTML = codes.map((c) => {
    const l = S.langs.get(c);
    return `<button class="chip${c === S.lang ? " on" : ""}" data-code="${esc(c)}">${esc(l ? l.name : c)}</button>`;
  }).join("") + `<button class="chip add" data-add>+ Add</button>`;
}

async function selectLang(code) {
  S.lang = code;
  store.set("lang", code);
  S.tokens = null; S.previewFor = null;
  renderChips();
  await renderControls();
  updatePreview();
}

/* ---------- controls ---------- */
function engineFor(l) {
  const p = pref();
  const canOffline = l.mms.some((m) => m.installed);
  const canOnline = l.edge_voices > 0;
  if (p.engine === "offline" && l.mms.length) return "offline";
  if (p.engine === "online" && canOnline) return "online";
  return canOffline ? "offline" : canOnline ? "online" : "offline";
}

async function renderControls() {
  const l = L();
  if (!l) return;
  const p = pref();
  const engine = engineFor(l);

  // engine toggle
  for (const b of $("#engine").children) {
    const e = b.dataset.engine;
    b.classList.toggle("on", e === engine);
    b.disabled = e === "offline" ? !l.mms.length : !l.edge_voices;
  }

  // romanised typing
  $("#roman-row").hidden = !l.translit;
  const roman = l.translit && !!p.roman;
  $("#roman").checked = roman;
  $("#roman-label").textContent = l.code === "hin" ? "Type in English letters (Hinglish)" : "Type in English letters";
  const examples = { hin: "aap kaise ho?", ben: "tumi kemon acho?", mar: "tumhi kase aahat?", urd: "aap kaise hain?" };
  $("#text").placeholder = roman
    ? `Type ${l.name} in English letters, e.g. ${examples[l.code] || "namaste"}`
    : `Type or paste ${l.name} text…`;
  $("#preview-wrap").hidden = !roman;

  // online voice picker
  $("#voice-field").hidden = engine !== "online";
  if (engine === "online") {
    if (!S.voices[l.code]) {
      S.voices[l.code] = (await (await api(`/api/languages/${l.code}/voices`)).json()).voices;
    }
    const vs = S.voices[l.code];
    $("#voice").innerHTML = vs.map((v) =>
      `<option value="${esc(v.id)}">${esc(v.name)} · ${esc(v.gender)} · ${esc(v.locale)}</option>`).join("");
    if (p.voice && vs.some((v) => v.id === p.voice)) $("#voice").value = p.voice;
  }

  // offline script variant picker
  const installed = l.mms.filter((m) => m.installed);
  $("#variant-field").hidden = engine !== "offline" || installed.length < 2;
  $("#variant").innerHTML = installed.map((m) =>
    `<option value="${esc(m.id)}">${esc(m.script || m.id)}</option>`).join("");
  if (p.variant && installed.some((m) => m.id === p.variant)) $("#variant").value = p.variant;

  renderHint(l, engine);
}

function renderHint(l, engine) {
  const h = $("#hint");
  let html = "";
  if (engine === "offline" && !l.mms.some((m) => m.installed)) {
    const dl = l.mms.find((m) => S.progress[m.id]?.state === "downloading");
    if (dl) {
      const pr = S.progress[dl.id];
      const pct = pr.total ? Math.round((pr.done / pr.total) * 100) : 0;
      html = `<span>Downloading ${esc(l.name)} offline pack… ${pct}%</span>`;
    } else if (l.mms.length === 1) {
      html = `<span>The ${esc(l.name)} offline pack isn’t downloaded yet (~145 MB).</span>
              <button class="mini primary" data-dl="${esc(l.mms[0].id)}">Download</button>`;
    } else {
      html = `<span>${esc(l.name)} has ${l.mms.length} offline packs (one per script).</span>
              <button class="mini primary" data-open-langs>Choose</button>`;
    }
  } else if (engine === "online" && S.online === false) {
    html = `<span>The host computer is offline, so online voices won’t work right now.</span>`;
  } else if (l.translit && !pref().roman && looksRoman($("#text").value)) {
    html = `<span>This looks like ${esc(l.name)} typed in English letters.</span>
            <button class="mini primary" data-roman>Convert it</button>`;
  }
  h.innerHTML = html;
  h.hidden = !html;
}

function looksRoman(text) {
  const letters = text.match(/\p{L}/gu) || [];
  if (letters.length < 4) return false;
  const latin = letters.filter((c) => /[A-Za-z]/.test(c)).length;
  return latin / letters.length > 0.6;
}

/* ---------- romanised preview ---------- */
let previewTimer, previewSeq = 0;
function updatePreview() {
  clearTimeout(previewTimer);
  const l = L();
  if (!l || !l.translit || !pref().roman) return;
  previewTimer = setTimeout(runPreview, 350);
}

async function runPreview() {
  const text = $("#text").value;
  const seq = ++previewSeq;
  if (!text.trim()) { S.tokens = null; S.previewFor = text; renderPreview(); return; }
  $("#preview").classList.add("loading");
  try {
    const d = await (await api("/api/transliterate", { method: "POST", json: { text, lang: S.lang } })).json();
    if (seq !== previewSeq) return;
    // keep the user's earlier picks for words that are unchanged
    const picks = new Map((S.tokens || []).filter((t) => t.changed).map((t) => [t.src, t.out]));
    for (const t of d.tokens) if (picks.has(t.src)) { t.out = picks.get(t.src); t.changed = true; }
    S.tokens = d.tokens;
    S.previewFor = text;
    renderPreview();
  } catch (e) {
    if (seq === previewSeq) { $("#preview").textContent = ""; toast(e.message, true); }
  } finally {
    if (seq === previewSeq) $("#preview").classList.remove("loading");
  }
}

function renderPreview() {
  const el = $("#preview");
  if (!S.tokens) { el.innerHTML = `<span class="muted">…</span>`; return; }
  el.innerHTML = S.tokens.map((t, i) => t.alts.length
    ? `<span class="w${t.changed ? " changed" : ""}" data-i="${i}">${esc(t.out)}</span>`
    : esc(t.out)).join("");
}

function closeAlts() {
  document.querySelectorAll(".alts").forEach((a) => a.remove());
  document.querySelectorAll(".w.open").forEach((w) => w.classList.remove("open"));
}

$("#preview").addEventListener("click", (e) => {
  const pick = e.target.closest("[data-alt]");
  if (pick) {
    const t = S.tokens[+pick.dataset.i];
    t.out = pick.dataset.alt;
    t.changed = t.out !== t.alts[0];
    closeAlts(); renderPreview();
    return;
  }
  const w = e.target.closest(".w");
  const wasOpen = w && w.classList.contains("open");
  closeAlts();
  if (!w || wasOpen) return;
  const i = +w.dataset.i, t = S.tokens[i];
  w.classList.add("open");
  const box = document.createElement("span");
  box.className = "alts";
  box.innerHTML = `<span class="src">${esc(t.src)}</span>` + [...new Set([...t.alts, t.src])].map((a) =>
    `<button data-i="${i}" data-alt="${esc(a)}">${esc(a)}</button>`).join("");
  w.appendChild(box);
});
document.addEventListener("click", (e) => { if (!e.target.closest("#preview")) closeAlts(); });

/* ---------- speak ---------- */
async function speak() {
  const l = L();
  const btn = $("#speak");
  let text = $("#text").value.trim();
  if (!text) { $("#text").focus(); return toast("Type something first"); }
  const engine = engineFor(l);
  btn.disabled = true; btn.classList.add("busy"); $("#speak span").textContent = "Generating…";
  try {
    if (l.translit && pref().roman) {
      if (S.previewFor !== $("#text").value) { clearTimeout(previewTimer); await runPreview(); }
      if (S.tokens) text = S.tokens.map((t) => t.out).join("").trim();
    }
    const body = { text, lang: l.code, engine, rate: S.rate };
    if (engine === "online") body.voice = $("#voice").value || undefined;
    if (engine === "offline" && !$("#variant-field").hidden) body.variant = $("#variant").value;
    const res = await api("/api/tts", { method: "POST", json: body });
    const blob = await res.blob();
    const spoken = decodeURIComponent(res.headers.get("X-Text") || "") || text;
    const clip = {
      url: URL.createObjectURL(blob), text: spoken, lang: l.name,
      engine: res.headers.get("X-Engine"), voice: res.headers.get("X-Voice"),
      ext: blob.type.includes("mpeg") ? "mp3" : "wav", size: blob.size,
    };
    S.history.unshift(clip);
    for (const old of S.history.splice(12)) URL.revokeObjectURL(old.url);
    playClip(clip);
    renderHistory();
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false; btn.classList.remove("busy"); $("#speak span").textContent = "Speak";
  }
}

function playClip(c) {
  const a = $("#audio");
  $("#player").hidden = false;
  a.src = c.url;
  a.playbackRate = 1;
  a.play().catch(() => {}); // some phones need a second tap on play
  $("#player-meta").textContent = `${c.lang} · ${c.engine === "offline" ? "Offline" : "Online"} · ${c.voice}`;
  const dl = $("#download");
  dl.href = c.url;
  dl.download = `voiceey-${Date.now()}.${c.ext}`;
}

function renderHistory() {
  $("#history-wrap").hidden = S.history.length < 2;
  $("#history").innerHTML = S.history.slice(1).map((c, i) => `
    <li><button class="play" data-h="${i + 1}" aria-label="Play"><svg viewBox="0 0 24 24"><path d="M8 5.5v13l11-6.5z"/></svg></button>
    <span class="txt" dir="auto">${esc(c.text)}</span><span class="meta">${esc(c.lang)}</span></li>`).join("");
}

/* ---------- language manager ---------- */
function openLangs() {
  $("#dlg-langs").showModal();
  renderLangList();
  if (matchMedia("(min-width: 600px)").matches) $("#lang-search").focus();
}

function renderLangList() {
  const q = $("#lang-search").value.trim().toLowerCase();
  let list = [...S.langs.values()];
  const f = q && S.filter === "mine" ? "all" : S.filter; // searching always covers everything
  if (f === "mine") list = list.filter((l) => S.pinned.includes(l.code));
  if (f === "offline") list = list.filter((l) => l.mms.length);
  if (f === "online") list = list.filter((l) => l.edge_voices);
  if (q) list = list.filter((l) => l.name.toLowerCase().includes(q) || l.code === q ||
    l.locales.some((x) => x.toLowerCase().startsWith(q)) || l.mms.some((m) => m.id.startsWith(q)));
  if (q) list.sort((a, b) => (b.name.toLowerCase().startsWith(q)) - (a.name.toLowerCase().startsWith(q)));
  const total = list.length;
  list = list.slice(0, 150);

  $("#lang-list").innerHTML = list.map(langRow).join("") +
    (total > list.length ? `<li class="empty">Showing ${list.length} of ${total} — search to narrow down</li>` : "") +
    (!total ? `<li class="empty">${f === "mine" && !q ? "No languages yet. Switch to All." : "No match"}</li>` : "");
}

function langRow(l) {
  const pinned = S.pinned.includes(l.code);
  const badges = [];
  if (l.mms.some((m) => m.installed)) badges.push(`<span class="badge ok">Offline ready</span>`);
  if (l.edge_voices) badges.push(`<span class="badge">Online · ${l.edge_voices} voice${l.edge_voices > 1 ? "s" : ""}</span>`);
  if (l.translit) badges.push(`<span class="badge">English-letter typing</span>`);
  const packs = l.mms.map((m) => {
    const label = m.script ? `${m.script} script` : "Offline pack";
    const pr = S.progress[m.id];
    let right;
    if (m.installed) right = `<span class="muted">Installed</span><button class="mini danger" data-del="${esc(m.id)}">Delete</button>`;
    else if (pr?.state === "downloading") {
      const pct = pr.total ? (pr.done / pr.total) * 100 : 0;
      right = `<span class="bar"><i style="width:${pct}%"></i></span><span>${pr.total ? mb(pr.done) + " / " + mb(pr.total) : "starting…"}</span>`;
    } else if (pr?.state === "error") right = `<span class="muted" title="${esc(pr.error)}">Failed</span><button class="mini" data-dl="${esc(m.id)}">Retry</button>`;
    else right = `<button class="mini" data-dl="${esc(m.id)}">Download</button>`;
    return `<div class="pack"><span>${esc(label)}</span>${pr?.state === "downloading" ? "" : '<span style="flex:1"></span>'}${right}</div>`;
  }).join("");
  return `<li class="lang">
    <div class="info">
      <div class="name" data-use="${esc(l.code)}" role="button" style="cursor:pointer">${esc(l.name)}<small>${esc(l.code)}</small></div>
      <div class="badges">${badges.join("")}</div>
      ${packs ? `<div class="packs">${packs}</div>` : ""}
    </div>
    <button class="star${pinned ? " on" : ""}" data-pin="${esc(l.code)}" aria-label="${pinned ? "Remove from" : "Add to"} my languages" title="${pinned ? "Remove from" : "Add to"} my languages">
      <svg viewBox="0 0 24 24"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z"/></svg>
    </button>
  </li>`;
}

async function togglePin(code) {
  const on = !S.pinned.includes(code);
  const d = await (await api(`/api/languages/${code}/pin`, { method: "POST", json: { pinned: on } })).json();
  S.pinned = d.pinned.filter((c) => S.langs.has(c));
  renderChips(); renderLangList();
}

/* ---------- pack downloads ---------- */
let pollTimer = null;
async function startDownload(id) {
  try {
    await api(`/api/packs/${id}`, { method: "POST" });
    S.progress[id] = { state: "downloading", done: 0, total: 0 };
    const base = id.split("-script_")[0];
    if (!S.pinned.includes(base)) S.pinned.push(base);
    refreshDownloadViews();
    pollPacks();
  } catch (e) { toast(e.message, true); }
}

async function pollPacks() {
  clearTimeout(pollTimer);
  try {
    const d = await (await api("/api/packs")).json();
    const before = S.progress;
    S.progress = d.progress;
    const finished = Object.keys(d.progress).filter((k) => d.progress[k].state !== "downloading" && before[k]?.state === "downloading");
    for (const k of finished) {
      const pr = d.progress[k];
      if (pr.state === "done") toast(`Offline pack ready: ${k}`);
      else toast(`Download failed (${k}): ${pr.error}`, true);
    }
    if (finished.length) await loadLanguages(); else refreshDownloadViews();
    if (Object.values(d.progress).some((p) => p.state === "downloading")) pollTimer = setTimeout(pollPacks, 800);
  } catch { pollTimer = setTimeout(pollPacks, 2000); }
}

function refreshDownloadViews() {
  renderChips();
  if ($("#dlg-langs").open) renderLangList();
  const l = L(); if (l) renderHint(l, engineFor(l));
}

async function deletePack(btn, id) {
  if (btn.dataset.sure !== "1") { btn.dataset.sure = "1"; btn.textContent = "Sure?"; setTimeout(() => { btn.dataset.sure = ""; btn.textContent = "Delete"; }, 3000); return; }
  await api(`/api/packs/${id}`, { method: "DELETE" });
  delete S.progress[id];
  toast("Deleted");
  await loadLanguages();
}

/* ---------- status / phone ---------- */
async function checkHealth() {
  try {
    const d = await (await fetch("/api/health")).json();
    S.online = d.online;
  } catch { S.online = null; }
  const n = $("#net");
  n.className = "net " + (S.online ? "on" : S.online === false ? "off" : "");
  n.querySelector("span").textContent = S.online ? "Online" : S.online === false ? "Offline" : "No server";
}

async function openPhone() {
  $("#dlg-phone").showModal();
  try {
    const d = await (await api("/api/info")).json();
    $("#qr").innerHTML = d.qr_svg || "";
    $("#qr").hidden = !d.qr_svg;
    $("#urls").innerHTML = d.urls.length ? d.urls.map((u) => `<code>${esc(u)}</code>`).join("")
      : `<span class="muted small">No network address found. Is Wi-Fi connected?</span>`;
  } catch (e) { toast(e.message, true); }
}

/* ---------- events ---------- */
$("#chips").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.add !== undefined) openLangs(); else selectLang(b.dataset.code);
});
$("#engine").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b || b.disabled) return;
  pref().engine = b.dataset.engine; savePrefs(); renderControls();
});
$("#voice").addEventListener("change", (e) => { pref().voice = e.target.value; savePrefs(); });
$("#variant").addEventListener("change", (e) => { pref().variant = e.target.value; savePrefs(); });
$("#roman").addEventListener("change", (e) => {
  pref().roman = e.target.checked; savePrefs(); renderControls(); S.previewFor = null; updatePreview();
});
$("#rate").value = S.rate; $("#rate-val").textContent = (+S.rate).toFixed(1) + "×";
$("#rate").addEventListener("input", (e) => {
  S.rate = +e.target.value; store.set("rate", S.rate);
  $("#rate-val").textContent = S.rate.toFixed(1) + "×";
});
$("#text").value = store.get("draft", "");
$("#text").addEventListener("input", () => {
  store.set("draft", $("#text").value);
  $("#count").textContent = $("#text").value.length;
  updatePreview();
  const l = L(); if (l) renderHint(l, engineFor(l));
});
$("#text").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) speak(); });
$("#count").textContent = $("#text").value.length;
$("#speak").addEventListener("click", speak);
$("#hint").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.dl) startDownload(b.dataset.dl);
  else if (b.dataset.roman !== undefined) {
    pref().roman = true; savePrefs(); renderControls(); S.previewFor = null; updatePreview();
  } else openLangs();
});
$("#history").addEventListener("click", (e) => {
  const b = e.target.closest("[data-h]"); if (b) playClip(S.history[+b.dataset.h]);
});
$("#btn-langs").addEventListener("click", openLangs);
$("#btn-phone").addEventListener("click", openPhone);
document.querySelectorAll("dialog").forEach((d) => {
  d.addEventListener("click", (e) => { if (e.target === d || e.target.closest("[data-close]")) d.close(); });
});
$("#lang-search").addEventListener("input", renderLangList);
$("#lang-filter").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  S.filter = b.dataset.f;
  for (const x of $("#lang-filter").children) x.classList.toggle("on", x === b);
  renderLangList();
});
$("#lang-list").addEventListener("click", async (e) => {
  const t = e.target.closest("[data-dl],[data-del],[data-pin],[data-use]"); if (!t) return;
  try {
    if (t.dataset.dl) await startDownload(t.dataset.dl);
    else if (t.dataset.del) await deletePack(t, t.dataset.del);
    else if (t.dataset.pin) await togglePin(t.dataset.pin);
    else if (t.dataset.use) {
      const code = t.dataset.use;
      if (!S.pinned.includes(code)) await togglePin(code);
      await selectLang(code);
      $("#dlg-langs").close();
    }
  } catch (err) { toast(err.message, true); }
});
$("#btn-refresh").addEventListener("click", async () => {
  toast("Refreshing language lists…");
  try {
    const d = await (await api("/api/catalog/refresh", { method: "POST" })).json();
    await loadLanguages();
    toast(d.online_error || d.offline_error ? "Partly refreshed (are you online?)" : "Lists refreshed");
  } catch (e) { toast(e.message, true); }
});
$("#key-form").addEventListener("submit", () => {
  store.set("key", $("#key-input").value.trim());
  init();
});

/* ---------- light / dark ---------- */
function currentTheme() {
  return document.documentElement.dataset.theme ||
    (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
}
function applyThemeColor() {
  $("#theme-color").content = currentTheme() === "light" ? "#f6efe3" : "#0f1a2b";
}
$("#btn-theme").addEventListener("click", () => {
  const t = currentTheme() === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = t;
  store.set("theme", t);
  applyThemeColor();
});
applyThemeColor();

/* ---------- start ---------- */
async function init() {
  await checkHealth();
  try {
    await loadLanguages();
    updatePreview();
    // online voices are fetched in the background on first start
    if ([...S.langs.values()].every((l) => !l.edge_voices) && S.online) setTimeout(loadLanguages, 4000);
    pollPacks();
  } catch (e) { if (e.message !== "API key required") toast(e.message, true); }
}
setInterval(checkHealth, 30000);
init();
