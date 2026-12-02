import { esc, textLang, frFix, fold, isGazette, edLang } from "./fmt.js";
import { S, $, $$, F, N, I, D, AN, actHref, pageHref, sourceText, statusChip, mailtoHref, copyText, reduced, crumbs, list, errorText, pageHead } from "./core.js";
import { md, refNorm, sourceItem, paneHTML, showPane, wireCommon } from "./app.js";

const KEY = "sanad.chat";
const load = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { return []; } };
const save = (turns) => { try { sessionStorage.setItem(KEY, JSON.stringify(turns.slice(-20))); } catch {} };
let busy = false, statusCache = null, bankCheck = null;

export async function renderChat(main, q0) {
  const t = S.T, C = t.chat;
  let turns = load();
  if (!busy && turns.some((x) => x.pending)) { turns = turns.map((x) => (x.pending ? { q: x.q, error: "network" } : x)); save(turns); }
  const rules = `<details class="rules" id="rules" ${turns.length ? "" : "open"}><summary>${esc(C.rulesH)}</summary>
        <ul class="rules-l">${C.rules.map((r) => `<li>${esc(F(r))}</li>`).join("")}</ul></details>`;
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [C.h1, ""]])}
      <h1>${esc(C.h1)}</h1>`, `<p class="lede">${esc(F(C.lede))}</p><p class="ai-state" id="ai-state" role="status"><span class="dot"></span>${esc(C.status.checking)}</p>`, "chat-head")}
    <div class="wrap"><div class="split chat-split${turns.length ? "" : " fresh"}"><div class="chat-col">
      ${turns.length ? rules : ""}
      <h2 class="sr">${esc(C.convH)}</h2>
      <ol class="conv" id="conv">${turns.map((x, i) => turnHTML(x, i)).join("")}</ol>
      <form class="composer" id="composer" novalidate>
        <label for="chat-q">${esc(C.label)}</label>
        <textarea id="chat-q" rows="3" dir="auto" maxlength="800" placeholder="${esc(C.ph)}" aria-describedby="chat-err chat-kept"></textarea>
        <p class="field-err" id="chat-err" role="alert" hidden></p>
        <div class="row"><button class="btn" type="submit" id="chat-send">${esc(C.send)}</button>
          <button class="btn quiet" type="button" id="chat-new" ${turns.length ? "" : "hidden"}>${esc(C.newTopic)}</button></div>
        <p class="small muted" id="chat-kept">${esc(F(C.kept))}</p>
        ${turns.length ? "" : `<div class="chat-eg"><p>${esc(F(C.examplesH))}</p><ul>${C.examples.map((q) => { const l = textLang(q); return `<li lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"><button type="button" class="linkish" data-eg="${esc(q)}">${esc(l === "fr" ? frFix(q) : q)}</button></li>`; }).join("")}</ul></div>`}
        <p class="sr" role="status" id="chat-live"></p>
      </form>
    </div><div class="chat-side">${turns.length ? "" : rules}${paneHTML()}</div></div></div>`;
  wireCommon();
  const form = $("#composer"), ta = $("#chat-q");
  if (q0) ta.value = q0;
  form.onsubmit = (e) => { e.preventDefault(); send(ta.value); };
  ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(ta.value); } });
  ta.addEventListener("input", () => { $("#chat-err").hidden = true; ta.removeAttribute("aria-invalid"); });
  $("#chat-new").onclick = () => { save([]); renderChat(main); $("#chat-live").textContent = C.newTopicDone; $("#chat-q").focus(); };
  form.addEventListener("click", (e) => { const b = e.target.closest("[data-eg]"); if (b) { ta.value = b.dataset.eg; ta.focus(); } });
  $("#conv").addEventListener("click", onConvClick);
  checkStatus();
  const last = turns.length - 1;
  if (last >= 0 && turns[last].r) firstPane(turns[last].r);
  if (!bankCheck) fetch("/api/bank/check").then((r) => r.json()).then((x) => { bankCheck = x; }).catch(() => {});
}

async function checkStatus() {
  const C = S.T.chat, el = $("#ai-state");
  try { statusCache = await (await fetch("/api/chat/status")).json(); } catch { statusCache = { available: false, network: true }; }
  if (!el) return;
  const k = !statusCache.available ? "off" : statusCache.busy ? "busy" : "on";
  el.className = `ai-state ${k}`;
  el.innerHTML = `<span class="dot"></span>${esc(C.status[k])}`;
}

function turnHTML(x, i) {
  const C = S.T.chat, l = textLang(x.q);
  const you = `<div class="you"><p class="who">${esc(C.you)}</p><p class="q" lang="${l}" dir="auto">${esc(l === "fr" ? frFix(`« ${x.q} »`) : `«${x.q}»`)}</p></div>`;
  let body = "";
  if (x.pending) body = stepsHTML(i);
  else if (x.error) body = errorHTML(x, i);
  else if (x.r) body = answerHTML(x.r, i);
  return `<li class="turn" id="turn-${i}">${you}${body}</li>`;
}

function stepsHTML(i) {
  const C = S.T.chat;
  return `<div class="steps-box" id="steps-${i}" aria-labelledby="steps-h-${i}"><p class="who" id="steps-h-${i}">${esc(C.stepsH)}</p>
    <ol class="steps-t">${C.steps.map((s, k) => `<li data-k="${k}" class="${k === 0 ? "now" : ""}"><span class="knot" aria-hidden="true"></span>${esc(s)}</li>`).join("")}</ol>
    <p class="small muted elapsed" id="elapsed-${i}"></p></div>`;
}

function errorHTML(x, i) {
  const C = S.T.chat, st = x.error;
  const msg = st === 503 ? C.err503 : st === 429 ? C.err429 : st === 400 ? C.err400 : st === "network" ? S.T.error : S.T.serverError(st);
  const close = st === 503 && (x.close || []).length ? `<div class="notice near"><p>${esc(F(S.T.ans.near))}</p><ul>${x.close.map((q) => `<li lang="${textLang(q)}" dir="auto"><button type="button" class="linkish" data-ask="${esc(q)}">${esc(textLang(q) === "fr" ? frFix(q) : q)}</button></li>`).join("")}</ul></div>` : "";
  return `<div class="ans-err" role="alert">${x.masked ? `<p class="masked">${esc(F(C.masked(N(x.masked), x.masked)))}</p>` : ""}<p>${esc(F(msg))}</p>${close}<p class="row">
    ${st === 503 || st === "network" ? `<a class="btn quiet small" href="#/ask?q=${encodeURIComponent(x.q)}">${esc(C.tryNoAi)}</a>` : ""}
    ${st !== 503 && st !== 400 ? `<button type="button" class="btn quiet small" data-retry="${i}">${esc(C.retry)}</button>` : ""}
    ${st === 400 ? `<button type="button" class="btn quiet small" data-fixq="${i}">${esc(C.fix)}</button>` : ""}</p></div>`;
}

function order(r) {
  const o = [...new Set([...refNorm(r.answer).matchAll(/\[(\d{1,2})\]/g)].map((m) => +m[1]))].filter((n) => n >= 1 && n <= (r.sources || []).length);
  return o;
}

function answerHTML(r, i) {
  const t = S.T, C = t.chat, A = t.ans;
  const o = order(r), num = new Map(o.map((n, k) => [n, k + 1])), pre = `t${i}-`;
  const srcs = o.map((n) => ({ ...(r.sources[n - 1] || {}), n: num.get(n), chip: num.has(n) && refNorm(r.answer).includes(`[${n}]`) ? `${pre}${num.get(n)}` : "" }));
  const al = textLang(r.answer || "");
  const understood = r.understood && fold(r.understood) !== fold(r.asked || "");
  const ul = textLang(r.understood || "");
  const unchecked = [...(r.verify?.unsupported_numbers || []), ...(r.verify?.unsupported_act_numbers || [])];
  const bank = r.mode === "prepared" ? (r.bank && bankCheck && bankCheck[r.bank] ? t.bank.label(bankCheck[r.bank], N) : r.verify?.ok ? A.prepared : A.preparedUnchecked(list(unchecked, false))) : "";
  const note = (r.notes || []).map((n) => (typeof n === "string" ? n : n[S.lang] || n.fr || n.en || n.ar || "")).filter(Boolean);
  const status = statusBlock(r.status_lines || [], pre);
  return `<article class="ai" id="ans-${i}" tabindex="-1">
    ${understood ? `<p class="understood">${esc(C.understood)} <q lang="${ul}" dir="auto">${esc(ul === "fr" ? frFix(r.understood) : r.understood)}</q>
      <button type="button" class="linkish small" data-fixu="${i}">${esc(C.fix)}</button></p>` : ""}
    ${r.masked ? `<p class="masked">${esc(F(C.masked(N(r.masked), r.masked)))}</p>` : ""}
    <div class="notice ${r.mode === "prepared" || r.verify?.ok ? "" : "warn"}"><p>${r.mode === "prepared" ? esc(F(bank)) : esc(F(C.aiMode(I(modelName(r.model)))))}</p>
      ${r.mode === "ai" ? `<p class="small">${esc(F(r.verify?.ok ? C.verifyOk : C.verifyBad(list(unchecked, false))))}</p>` : ""}</div>
    ${r.refused ? `<p class="refused">${esc(F(C.refused))} <a class="go" href="#/ask?q=${encodeURIComponent(r.asked || "")}">${esc(C.tryNoAi)}</a></p>` : ""}
    <div class="answer" lang="${al}" dir="${al === "ar" ? "rtl" : "ltr"}">${md(r.answer || "", num, pre)}</div>
    ${note.map((n) => `<p class="note-cur">${esc(F(n))}</p>`).join("")}
    ${status}
    ${srcs.length ? `<h3 class="src-h">${esc(C.sources)}</h3><ol class="sources">${srcs.map((s) => sourceItem(s, s.n, "", pre)).join("")}</ol>` : ""}
    <div class="ans-tools" id="tools-${i}">
      <span class="vote" role="group" aria-label="${esc(C.useful)} / ${esc(C.notUseful)}">
        <button type="button" class="btn quiet small" data-vote="up" data-i="${i}">${THUMB_UP}<span>${esc(C.useful)}</span></button>
        <button type="button" class="btn quiet small" data-vote="down" data-i="${i}">${THUMB_DOWN}<span>${esc(C.notUseful)}</span></button></span>
      <a class="btn quiet small" href="${esc(mailtoHref(C.reportSubject(r.asked || ""), C.reportBody(r.asked || "", String(r.answer || "").slice(0, 1500), location.href)))}">${esc(C.report)}</a>
      <button type="button" class="btn quiet small" data-copy="${i}">${esc(C.copy)}</button>
      ${r.total_s ? `<span class="small muted">${esc(C.took(N(Math.round(r.total_s))))}</span>` : ""}
      <p class="small vote-msg" id="vote-${i}" role="status"></p>
    </div></article>`;
}
const modelName = (m) => { const s = String(m || ""); const k = /opus/i.test(s) ? "Opus" : /haiku/i.test(s) ? "Haiku" : /sonnet/i.test(s) ? "Sonnet" : ""; const v = (s.match(/(\d)[-.](\d)/) || []).slice(1).join("."); return k ? `Claude ${k}${v ? " " + v : ""}` : s || "IA"; };
const THUMB_UP = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 11v9H4v-9zM7 11l4-7c1.5 0 2.5 1 2.2 2.6L12.7 10H19a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.8 20H7"/></svg>`;
const THUMB_DOWN = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 13V4H4v9zM7 13l4 7c1.5 0 2.5-1 2.2-2.6L12.7 14H19a2 2 0 0 0 2-2.3l-1.2-6A2 2 0 0 0 17.8 4H7"/></svg>`;

const LABEL = [["ABROGÉ EN PARTIE", "partly_repealed_contrary_provisions"], ["ABROGÉ", "repealed"], ["MODIFIÉ", "amended"], ["PRÉSUMÉ EN VIGUEUR", "presumed_in_force"], ["PAS ENCORE PUBLIÉ", "not_yet_published"]];
const EVK = "(?:amends|completes|repeals_contrary|repeals|contrary provisions repealed|article \\S+ repealed)";
function actFrom(s) {
  let m = /^(fr|ar):([^:]+):(\d+)-(\d{4})(?:@(\d{4}-\d{2}-\d{2})(?:~\d+)?)?$/.exec(s.trim());
  if (m) return { id: s.trim(), ed: m[1], type: m[2], number: m[3], year: m[4], at: m[5] || null };
  m = /^(\S+) (\d+)-(\d{4})(@(\d{4}-\d{2}-\d{2})(?:~\d+)?)?(?: \((FR|AR)\))?$/.exec(s.trim());
  if (m) { const ed = (m[6] || "FR").toLowerCase(); return { id: `${ed}:${m[1]}:${m[2]}-${m[3]}${m[4] || ""}`, ed, type: m[1], number: m[2], year: m[3], at: m[5] || null }; }
  return null;
}
function evidence(e) {
  const m = new RegExp(`^(${EVK}) by (\\S+?)(?: \\[acting act uncertain \\(([^)]*)\\): clause found in (\\S+?)(?: p\\.(\\d+))?\\])? \\(([^,)]*)`).exec(e.trim());
  if (!m) return /^no repeal or amendment/.test(e.trim()) ? { none: true } : null;
  const k = m[1].startsWith("article") ? "repeals_articles" : m[1] === "contrary provisions repealed" ? "repeals_contrary" : m[1];
  const art = m[1].startsWith("article") ? m[1].split(" ")[1] : null;
  return { kind: k, by: actFrom(m[2]), article: art, uncertain: m[3] ? { file: m[4], page: m[5] ? +m[5] : null } : null, date: /^\d{4}-\d{2}-\d{2}$/.test(m[6]) ? m[6] : null };
}
export function parseStatus(lines) {
  const acts = new Map();
  for (const raw of lines || []) {
    const line = String(raw);
    let m = /^STATUT À LA DATE DU (.+?) : (.+?) → (.+?)\. Preuves : (.*)$/s.exec(line);
    if (m) {
      const a = actFrom(m[2]); if (!a) continue;
      const lab = LABEL.find(([k]) => m[3].startsWith(k));
      const ev = m[4].split(new RegExp(`\\s;\\s(?=${EVK} by |no repeal|NOTE:)`)).map(evidence).filter(Boolean);
      const x = acts.get(a.id) || { act: a, title: [] };
      Object.assign(x, { status: lab ? lab[1] : "unknown", on: /^\d{4}-\d{2}-\d{2}$/.test(m[1]) ? m[1] : null, ev: ev.filter((e) => !e.none), none: ev.some((e) => e.none),
        recalc: /\[recalculé avec l'index des statuts/.test(line) });
      acts.set(a.id, x); continue;
    }
    m = /^STATUT: (\S+) (\d+)-(\d{4})(@\d{4}-\d{2}-\d{2}(?:~\d+)?)? \(([^)]*)\) est (modifié|abrogé|complété) par ([^:\s]+):(\d+)-(\d{4})(@\d{4}-\d{2}-\d{2}(?:~\d+)?)? du (\S+) « .*? » \(JO (\S+) p\.(\d+)\)$/s.exec(line);
    if (m) {
      const ed = edLang(m[12]), at = m[4] || "", byAt = m[10] || "";
      const a = { id: `${ed}:${m[1]}:${m[2]}-${m[3]}${at}`, ed, type: m[1], number: m[2], year: m[3], at: at ? at.slice(1, 11) : null };
      const key = [...acts.keys()].find((k) => k.split(":").slice(1).join(":") === `${m[1]}:${m[2]}-${m[3]}${at}`) || a.id;
      const x = acts.get(key) || { act: a, title: [] };
      const by = { id: `${ed}:${m[7]}:${m[8]}-${m[9]}${byAt}`, type: m[7], number: m[8], year: m[9], at: byAt ? byAt.slice(1, 11) : null };
      if (!x.title.some((y) => y.by.id === by.id))
        x.title.push({ kind: { "modifié": "amends", "abrogé": "repeals", "complété": "completes" }[m[6]], by, file: m[12], page: +m[13] });
      acts.set(key, x);
    }
  }
  return [...acts.values()];
}
function statusBlock(lines, pre) {
  const items = parseStatus(lines);
  if (!items.length) return "";
  const C = S.T.chat;
  const nm = (a) => AN(a.type, a.number, a.year) + (a.at ? ` (${D(a.at)})` : "");
  const by = (b) => `<a href="${actHref(b.id)}">${esc(nm(b))}</a>`;
  const kind = (k) => C.kinds[k] || k;
  return `<section class="st-block" aria-labelledby="${pre}st"><h3 id="${pre}st">${esc(C.statusH)}</h3><ul>${items.map((x) => `<li>
      <p class="st-act"><a href="${actHref(x.act.id)}">${esc(nm(x.act))}</a> <span class="small muted">${esc(S.T.edIn[x.act.ed] || "")}</span> ${x.status ? statusChip(x.status, x.on) : ""}</p>
      ${x.ev && x.ev.length ? `<ul class="ev">${x.ev.slice(0, 4).map((e) => `<li>${esc(kind(e.kind))} ${e.by ? by(e.by) : ""}${e.article ? ` <span class="small">(${esc(S.T.article.toLowerCase())} ${esc(I(e.article))})</span>` : ""}${e.date ? `<span class="small muted">${esc(S.lang === "fr" ? ", " : S.lang === "ar" ? "، " : ", ")}${esc(D(e.date))}</span>` : ""}
          ${e.uncertain ? `<span class="unc">${esc(F(C.uncertain(N(e.uncertain.page || "?"))))}${e.uncertain.page ? ` <button type="button" class="linkish small" data-page="${esc(e.uncertain.file)}|${e.uncertain.page}">${esc(C.seeClause)}</button>` : ""}</span>` : ""}</li>`).join("")}</ul>` : ""}
      ${x.none && !(x.ev || []).length ? `<p class="small muted">${esc(F(C.noChange))}</p>` : ""}
      ${x.recalc ? `<p class="small muted">${esc(F(C.recalc))}</p>` : ""}
      ${x.title.length ? `<ul class="ev">${x.title.slice(0, 4).map((e) => `<li>${esc(kind(e.kind))} ${by(e.by)} <button type="button" class="linkish small" data-page="${esc(e.file)}|${e.page}">${esc(S.T.pageOfFile(N(e.page)))}</button></li>`).join("")}</ul>` : ""}
    </li>`).join("")}</ul></section>`;
}

async function send(text, retryIndex) {
  const C = S.T.chat, v = String(text || "").trim();
  const err = $("#chat-err"), ta = $("#chat-q");
  if (busy) return;
  if (v.length < 2) { if (err) { err.textContent = C.empty; err.hidden = false; } if (ta) { ta.setAttribute("aria-invalid", "true"); ta.focus(); } return; }
  let turns = load();
  if (retryIndex != null) turns = turns.slice(0, retryIndex);
  const history = turns.filter((x) => x.r && !x.error).flatMap((x) => [{ role: "user", content: x.q }, { role: "assistant", content: String(x.r.answer || "").slice(0, 2000) }]).slice(-6);
  const i = turns.length;
  turns.push({ q: v, pending: true }); save(turns);
  busy = true;
  if (ta) ta.value = "";
  $("#chat-new").hidden = false; $("#rules").open = false;
  const eg = $(".chat-eg"); if (eg) eg.remove();
  const conv = $("#conv");
  const old = $(`#turn-${i}`); if (old) old.outerHTML = turnHTML(turns[i], i); else conv.insertAdjacentHTML("beforeend", turnHTML(turns[i], i));
  for (const n of $$(`#conv .turn`)) if (+n.id.split("-")[1] > i) n.remove();
  $("#chat-send").disabled = true;
  $(`#turn-${i}`).scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" });
  const t0 = Date.now(), live = $("#chat-live");
  if (live) live.textContent = C.steps[0];
  const tick = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000), el = $(`#elapsed-${i}`);
    if (el) el.textContent = C.elapsed(N(s));
    const k = s >= 14 ? 2 : s >= 5 ? 1 : 0;
    const li = $$(`#steps-${i} li`);
    li.forEach((x, j) => { x.className = j < k ? "done" : j === k ? "now" : ""; });
    if (live && live.dataset.k !== String(k)) { live.dataset.k = String(k); live.textContent = C.steps[k]; }
  }, 1000);
  let res, r = null, status = null;
  try {
    res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ messages: [...history, { role: "user", content: v }], ui: S.lang }) });
    if (res.ok) r = await res.json(); else status = res.status;
  } catch { status = "network"; }
  let extra = {};
  if (status === 503) { try { const d = (await res.json()).detail; if (d && typeof d === "object") extra = { close: d.close || [], masked: d.masked || 0 }; } catch {  } }
  clearInterval(tick); busy = false;
  turns = load();
  turns[i] = r ? { q: v, r } : { q: v, error: status, ...extra };
  save(turns);
  if (!$("#conv")) return;
  $("#chat-send").disabled = false;
  $(`#turn-${i}`).outerHTML = turnHTML(turns[i], i);
  if (r) firstPane(r);
  if (live) live.textContent = r ? (r.answer || "").slice(0, 140) : $(`#turn-${i} .ans-err p`)?.textContent || "";
  const a = $(`#ans-${i}`) || $(`#turn-${i} .ans-err`);
  if (a) { if (!a.hasAttribute("tabindex")) a.setAttribute("tabindex", "-1"); a.focus({ preventScroll: true }); a.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" }); }
  if (status === 429 || status === "network") checkStatus();
}

function firstPane(r) {
  const cited = order(r).map((n) => r.sources[n - 1]).filter(Boolean);
  const s = cited.find((x) => x.file && x.page && (isGazette(x.file) || x.type === "doc"));
  if (s) showPane(s.file, s.page, { ...s, type: isGazette(s.file) ? "gazette" : s.type });
}

async function onConvClick(e) {
  const C = S.T.chat;
  const fx = e.target.closest("[data-fixu]");
  if (fx) { const x = load()[+fx.dataset.fixu]; const ta = $("#chat-q"); ta.value = x && x.r ? x.r.understood : ""; $("#chat-err").textContent = C.fixHint; $("#chat-err").hidden = false; ta.focus(); ta.scrollIntoView({ block: "center" }); return; }
  const fq = e.target.closest("[data-fixq]");
  if (fq) { const x = load()[+fq.dataset.fixq]; const ta = $("#chat-q"); ta.value = x ? x.q : ""; ta.focus(); return; }
  const ak = e.target.closest("[data-ask]");
  if (ak) { send(ak.dataset.ask); return; }
  const rt = e.target.closest("[data-retry]");
  if (rt) { const x = load()[+rt.dataset.retry]; if (x) send(x.q, +rt.dataset.retry); return; }
  const vb = e.target.closest("[data-vote]");
  if (vb) {
    const i = +vb.dataset.i, x = load()[i]; if (!x || !x.r) return;
    for (const b of $$(`#tools-${i} [data-vote]`)) { b.disabled = true; b.setAttribute("aria-pressed", String(b === vb)); }
    try { await fetch("/api/chat/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ vote: vb.dataset.vote, ui: S.lang, mode: x.r.mode, asked: x.r.asked, understood: x.r.understood }) }); $(`#vote-${i}`).textContent = C.voted; }
    catch (err) { $(`#vote-${i}`).textContent = errorText(err); for (const b of $$(`#tools-${i} [data-vote]`)) b.disabled = false; }
    if (vb.dataset.vote === "down") $(`#tools-${i} a[href^="mailto:"]`)?.classList.add("prime");
    return;
  }
  const cp = e.target.closest("[data-copy]");
  if (cp) {
    const x = load()[+cp.dataset.copy]; if (!x || !x.r) return;
    const o = order(x.r), num = new Map(o.map((n, k) => [n, k + 1]));
    const txt = `${x.q}\n\n${refNorm(x.r.answer).replace(/\[(\d{1,2})\]/g, (m, n) => (num.has(+n) ? `[${num.get(+n)}]` : m))}\n\n${C.sources}:\n${o.map((n) => `[${num.get(n)}] ${sourceText({ ...(x.r.sources[n - 1] || {}), type: isGazette((x.r.sources[n - 1] || {}).file) ? "gazette" : (x.r.sources[n - 1] || {}).type })}`).join("\n")}\n\n${location.href}`;
    copyText(txt, cp);
  }
}
