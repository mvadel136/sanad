import { esc } from "./fmt.js";
import { S, F, N, D, AN, api, actHref, crumbs, pageHead, errorBox, placeholder } from "./core.js";
import { EX } from "./viz/exerciseStrings.js";

const X = () => EX[S.lang] || EX.en;
let SC = null;

function css() {
  const href = "viz/exercise.css";
  let l = document.querySelector(`link[rel="stylesheet"][href="${href}"]`);
  if (l && l.sheet) return Promise.resolve();
  if (!l) { l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.append(l); }
  return new Promise((ok) => { l.addEventListener("load", ok, { once: true }); l.addEventListener("error", ok, { once: true }); setTimeout(ok, 3000); });
}
async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(typeof j.detail === "string" ? j.detail : (j.detail && j.detail.msg) || r.statusText); e.status = r.status; throw e; }
  return j;
}

const tx = (v, fb = "en") => (v && typeof v === "object" ? v[S.lang] || v[fb] || v.en || v.fr || Object.values(v)[0] : v || "");
const dirOf = (l) => (l === "ar" ? "rtl" : "ltr");
const inName = (id) => tx(SC && SC.institutions[id] && SC.institutions[id].name) || id;
const parseCite = (id) => {
  const m = /^(ar|fr):([^:#]+):(.+?)-(\d{4})(@\d{4}-\d{2}-\d{2}(?:~\d+)?)?(?:#([^~]+))?/.exec(String(id || ""));
  return m ? { act: `${m[1]}:${m[2]}:${m[3]}-${m[4]}${m[5] || ""}`, ed: m[1], type: m[2], number: m[3], year: m[4], at: m[5] ? m[5].slice(1, 11) : null, art: m[6] || "" } : null;
};
function citeLink(id, on) {
  const c = parseCite(id);
  if (!c) return `<bdi>${esc(id || "")}</bdi>`;
  const name = AN(c.type, c.number, c.year) + (c.at ? ` (${c.at})` : "") + (c.art ? ` · ${S.lang === "ar" ? "المادة" : S.lang === "fr" ? "art." : "art."} ${c.art}` : "");
  return `<a href="${esc(actHref(c.act, on) + (c.art ? "#no-" + c.art : ""))}" hreflang="${c.ed}"><bdi>${esc(name)}</bdi></a>`;
}
const optLabel = (o) => X().option[o] || o;
const COMMA = () => (S.lang === "ar" ? "، " : ", ");
const actLabel = (a) => `<span class="xr-act" title="${esc(a)}">${esc(tx(SC && SC.action_labels && SC.action_labels[a]) || a)}</span>`;
const pct = (v) => (v == null ? "" : S.lang === "en" ? `${Math.round(v * 100)}%` : `${N(Math.round(v * 100))} %`);
const chip = (cls, text) => `<span class="xr-chip ${cls}">${esc(text)}</span>`;
const CITE_CLS = { VERIFIED: "ok", NOT_IN_FORCE_ON_DATE: "bad", NOT_RECEIVED: "bad", UNCITED: "muted", STATUS_UNKNOWN: "wait" };
const GUARD_CLS = { ALLOWED: "ok", AWAITING_HUMAN: "wait", BLOCKED_MANDATE: "bad", BLOCKED_ORDER: "bad", BLOCKED_BASIS: "bad" };
const STATUS_CLS = { presumed_in_force: "ok", amended: "wait", partly_repealed_contrary_provisions: "wait", repealed: "bad", not_yet_published: "wait", not_yet_signed: "muted", repeal_not_yet_published: "ok" };
const EXTRA_STATUS = {
  not_yet_signed: { ar: "لم يُوقَّع بعد", fr: "pas encore signé", en: "not yet signed" },
  repeal_not_yet_published: { ar: "نافذ: إلغاؤه لم يُنشر بعد", fr: "en vigueur : son abrogation n'est pas encore publiée", en: "in force: its repeal is not yet published" },
};
const statusLabel = (s) => (S.T.status && S.T.status[s]) || (EXTRA_STATUS[s] && EXTRA_STATUS[s][S.lang]) || s;

export async function renderExercise(main, q) {
  main.innerHTML = placeholder(6);
  let runs;
  try { [SC, runs] = await Promise.all([api("/api/exercise/scenarios"), api("/api/exercise/runs"), css()]); }
  catch (e) { return errorBox(main, () => renderExercise(main, q), e); }
  const x = X(), t = S.T, all = runs.runs || [];
  const want = q && q.get("run");
  let cur = want ? all.find((r) => r.run_id === want) : null;
  const missing = want && !cur;
  const scId = (q && q.get("s")) || (cur && cur.scenario) || (SC.scenarios[0] && SC.scenarios[0].id);
  const sc = SC.scenarios.find((s) => s.id === scId) || SC.scenarios[0];
  const mine = all.filter((r) => r.scenario === sc.id);
  const isAI = (r) => Object.keys(r.options || {}).some((o) => !["rules", "replay"].includes(o));
  if (!cur) cur = mine.find((r) => isAI(r) && r.lang === S.lang) || mine.find(isAI) || mine.find((r) => r.lang === S.lang) || mine[0] || null;
  const head = pageHead(`${crumbs([[t.crumbHome, "#/"], [t.v3.howLink, "#/how"], [x.crumb, ""]])}
      <h1>${esc(F(x.title))}</h1><p class="lede">${esc(F(x.lede))}</p><p class="xr-sim">${esc(F(x.simNote))}</p>`,
    `<h2 class="ph-h">${esc(F(x.rulesH))}</h2><ol class="xr-rules">${x.rules.map((r) => `<li>${esc(F(r))}</li>`).join("")}</ol>`, "xr-head");
  const pick = `<section class="band xr-pick" aria-labelledby="xr-sc-h"><div class="wrap">
      <h2 id="xr-sc-h">${esc(x.scenariosH)}</h2>
      <ul class="xr-sclist">${SC.scenarios.map((s) => `<li><a href="#/exercise?s=${esc(s.id)}" ${s.id === sc.id ? 'aria-current="true"' : ""}>
        <b>${esc(F(tx(s.title)))}</b><span>${esc(F(tx(s.summary)))}</span></a></li>`).join("")}</ul>
      <h3 class="xr-runs-h">${esc(x.runsH)}</h3>
      ${mine.length ? `<ul class="xr-runs">${mine.map((r) => `<li><a href="#/exercise?run=${esc(r.run_id)}" ${cur && r.run_id === cur.run_id ? 'aria-current="true"' : ""}>
        <span>${esc(Object.keys(r.options || {}).map(optLabel).join(" + ") || "—")}${COMMA()}${esc(x.lang[r.lang] || r.lang)}</span>
        ${chip(r.passed ? "ok" : "muted", r.passed ? x.passed : x.notPassed)} <span class="muted small">${esc(x.checks(N(r.checks[0]), N(r.checks[1])))}</span></a></li>`).join("")}</ul>`
        : `<p class="muted">${esc(F(x.noRuns))}</p>`}
      ${SC.write ? `<div class="xr-start" id="xr-start"></div>` : `<p class="muted small">${esc(F(x.off))}</p>`}
    </div></section>`;
  main.innerHTML = `<div class="xr">${head}${pick}${missing ? `<p class="wrap" role="alert">${esc(x.noSuchRun)}</p>` : ""}<div id="xr-run"></div></div>`;
  if (SC.write) startForm(main.querySelector("#xr-start"), sc);
  if (cur) {
    const box = main.querySelector("#xr-run");
    box.innerHTML = placeholder(4);
    try { renderRun(box, await api(`/api/exercise/runs/${encodeURIComponent(cur.run_id)}`), sc); }
    catch (e) { errorBox(box, () => renderExercise(main, q), e); }
  }
}

function renderRun(box, run, sc) {
  const x = X(), st = run.state, sm = run.summary || {}, rl = st.lang;
  const opts = Object.keys(sm.options || {});
  const ver = sm.chain || {};
  const steps = (st.steps || []).map((s) => stepHTML(s, st, sc, rl)).join("");
  box.innerHTML = `<section class="band xr-run" aria-labelledby="xr-run-h"><div class="wrap">
    <div class="xr-runhead">
      <div><h2 id="xr-run-h">${esc(F(tx(sc.title)))}</h2>
        <p class="xr-meta">${esc(opts.map(optLabel).join(" + "))}${COMMA()}${esc(x.lang[rl] || rl)} · ${esc(x.runMeta(N(sm.model_calls || 0), N(sm.cost_usd || 0)))} · ${esc(x.validity(pct(sm.citation_validity)))}</p>
        <p>${chip(sm.passed ? "ok" : "muted", sm.passed ? x.passed : x.notPassed)} <span class="muted">${esc(x.checks(N((sm.checks || []).filter((c) => c.ok).length), N((sm.checks || []).length)))}</span></p></div>
      <aside class="xr-ledger" aria-labelledby="xr-led-h"><h3 id="xr-led-h">${esc(x.ledgerH)}</h3><p class="small">${esc(F(x.ledgerP(N(ver.records || 0))))}</p>
        <p class="small muted">${esc(x.head)}: <span class="num">${esc(String(ver.head || "").slice(0, 16))}</span></p>
        <button type="button" class="btn quiet" id="xr-verify">${esc(x.verify)}</button> <span id="xr-verout" role="status" class="small"></span></aside>
    </div>
    <details class="xr-expected"><summary>${esc(x.expectedH)}</summary><ul>${(sm.checks || []).map((c) => `<li class="${c.ok ? "ok" : "no"}"><span aria-hidden="true">${c.ok ? "✓" : "✗"}</span> <span lang="en">${esc(c.what || c.id)}</span></li>`).join("")}</ul></details>
    <ol class="xr-steps">${steps}</ol>
    ${humanHTML(st)}
    ${SC.write ? `<div id="xr-inject"></div>` : ""}
  </div></section>`;
  box.querySelector("#xr-verify").onclick = async () => {
    const out = box.querySelector("#xr-verout");
    try { const v = await api(`/api/exercise/runs/${encodeURIComponent(st.run_id)}/verify`); out.textContent = v.ok ? x.verOk(N(v.records)) : (v.chain_ok ? x.verAnchor : x.verBad(N(v.first_bad))); out.className = "small " + (v.ok ? "ok" : "bad"); }
    catch (e) { out.textContent = e.message; }
  };
  if (SC.write) { injectForm(box.querySelector("#xr-inject"), st, sc); humanForms(box, st); }
}

function stepHTML(s, st, sc, rl) {
  const x = X(), stp = s.step, date = stp.date;
  const scStep = (sc.steps || []).find((z) => z.id === stp.id);
  const inj = tx((scStep && scStep.inject) || stp.inject, rl);
  const injLang = scStep && scStep.inject && scStep.inject[S.lang] ? S.lang : rl;
  const law = new Map();
  for (const [ag, list] of Object.entries(st.adviser || {})) {
    for (const a of list) {
      if (a.step !== stp.id) continue;
      for (const id of a.evidence_ids || []) {
        const ev0 = (st.evidence[ag] || {})[id]; const c = parseCite(id);
        if (!ev0 || !c) continue;
        const ev = { ...ev0, status_on_date: (a.evidence_status && a.evidence_status[id]) || (ev0.as_of === date ? ev0.status_on_date : "unknown") };
        const k = c.act; if (!law.has(k)) law.set(k, { ev, arts: new Set() });
        if (c.art) law.get(k).arts.add(c.art);
      }
    }
  }
  const edTag = (k) => { const e = (parseCite(k) || {}).ed; return e && S.T.edIn && S.T.edIn[e] ? ` <span class="muted small">${esc(S.T.edIn[e])}</span>` : ""; };
  const lawList = [...law.entries()].slice(0, 8).map(([k, { ev, arts }]) => `<li>${citeLink(k, date)}${edTag(k)} ${chip(STATUS_CLS[ev.status_on_date] || "muted", statusLabel(ev.status_on_date))}
      ${arts.size ? `<span class="muted small">${esc(x.arts([...arts].slice(0, 4).map((a) => N(a)).join(COMMA())))}</span>` : ""}</li>`).join("");
  const finals = new Map();
  for (const a of s.round1) finals.set(a.agent, { r1: a });
  for (const a of s.round2) finals.set(a.agent, { ...(finals.get(a.agent) || {}), r2: a });
  const inst = [...finals.entries()].map(([ag, { r1, r2 }]) => {
    const asked = (st.adviser[ag] || []).filter((a) => a.step === stp.id);
    return `<article class="xr-inst" aria-label="${esc(inName(ag))}"><h4>${esc(F(inName(ag)))}</h4>
      ${asked.map((a) => `<details class="xr-asked"><summary>${esc(x.asked)}: <q lang="${rl}" dir="${dirOf(rl)}">${esc(a.question)}</q></summary>
        <p class="xr-ans" lang="${rl}" dir="${dirOf(rl)}">${esc(a.answer).replace(/\[((?:fr|ar):[^\]\s]+)\]/g, (m, id) => citeLink(id, date))}</p></details>`).join("")}
      <div class="xr-rounds">${r1 ? cardHTML(r1, x.round1, rl, date) : ""}${r2 ? cardHTML(r2, x.round2, rl, date) : ""}</div></article>`;
  }).join("");
  const scripted = (st.scripted || []).filter((z) => z.step === stp.id).flatMap((z) => z.actions.map((a) => `<li>${esc(x.scripted)}: ${esc(F(inName(z.agent)))} → ${actLabel(a.action)} ${chip(GUARD_CLS[a.status] || "muted", x.guard[a.status] || a.status)}</li>`)).join("");
  const flips = (s.flips || []).map((f) => `<li>${esc(F(inName(f.agent)))}: ${esc(x.flip(x.verdict[f.verdict[0]] || f.verdict[0], x.verdict[f.verdict[1]] || f.verdict[1]))}</li>`).join("");
  return `<li class="xr-step" id="step-${esc(stp.id)}">
    <div class="xr-clock"><time datetime="${esc(date)}">${esc(D(date))}</time><span class="muted small">${esc(x.step)} ${esc(stp.id)}</span></div>
    <div class="xr-sbody">
      <h3>${esc(F(tx(stp.title)))}</h3>
      <p class="xr-to">${esc(x.sentTo)}: ${stp.to.map((a) => `<span class="xr-tag">${esc(F(inName(a)))}</span>`).join(" ")}
        ${(s.joined_by_message || []).length ? ` · ${esc(x.joined)}: ${s.joined_by_message.map((a) => `<span class="xr-tag">${esc(F(inName(a)))}</span>`).join(" ")}` : ""}</p>
      <div class="xr-inject"><span class="xr-label">${esc(x.happened)}</span><p lang="${injLang}" dir="${dirOf(injLang)}">${esc(inj)}</p></div>
      <div class="xr-law"><span class="xr-label">${esc(x.lawOnDate(D(date)))}</span>${lawList ? `<ul>${lawList}</ul>` : `<p class="muted small">${esc(x.lawNone)}</p>`}</div>
      ${inst}
      ${scripted || flips ? `<ul class="xr-notes">${scripted}${flips}</ul>` : ""}
    </div></li>`;
}

const SUP_CLS = { SUPPORTED: "ok", PARTLY: "wait", NOT_SUPPORTED: "bad" };
function support(c) {
  const x = X();
  if (!c.support || c.support === "UNCHECKED" || !x.support) return "";
  return ` ${chip(SUP_CLS[c.support] || "muted", x.support[c.support] || c.support)}${c.support_why ? ` <span class="small muted" lang="en" dir="ltr">${esc(c.support_why)}</span>` : ""}`;
}
function cardHTML(a, label, rl, date) {
  const x = X();
  const cites = (c) => (c.citations || []).map((z) => `${z.id ? citeLink(z.id, date) : ""} ${chip(CITE_CLS[z.status] || "muted", x.cite[z.status] ? x.cite[z.status](D(date)) : z.status)}`).join(" ");
  return `<section class="xr-card r${a.round}" aria-label="${esc(label)}"><h5>${esc(label)}</h5>
    <p class="xr-verdict"><b>${esc(x.verdict[a.verdict] || a.verdict)}</b> <span class="muted small">${esc(x.unc[a.uncertainty] || "")}</span></p>
    ${a.assessment ? `<p lang="${rl}" dir="${dirOf(rl)}">${esc(a.assessment)}</p>` : ""}
    ${a.claims.length ? `<h6>${esc(x.claims)}</h6><ul>${a.claims.map((c) => `<li><span lang="${rl}" dir="${dirOf(rl)}">${esc(c.claim || "")}</span> ${cites(c)}${support(c)}</li>`).join("")}</ul>` : ""}
    ${a.actions.length ? `<h6>${esc(x.actions)}</h6><ul>${a.actions.map((c) => `<li>${actLabel(c.action)} ${chip(GUARD_CLS[c.status] || "muted", x.guard[c.status] || c.status)}${support(c)}
        ${c.target ? `<span lang="${rl}" dir="${dirOf(rl)}" class="small">${esc(c.target)}</span>` : ""}</li>`).join("")}</ul>` : ""}
    ${a.gaps.length ? `<h6>${esc(x.gaps)}</h6><ul>${a.gaps.map((g) => `<li><b>${esc(x.gapCat[g.category] || g.category)}</b>: <span lang="${rl}" dir="${dirOf(rl)}">${esc(g.gap)}</span></li>`).join("")}</ul>` : ""}
  </section>`;
}

function humanHTML(st) {
  const x = X();
  const pend = st.pending_human || [], done = st.decisions || [];
  return `<section class="xr-human" aria-labelledby="xr-hum-h"><h3 id="xr-hum-h">${esc(x.humanH)}</h3>
    ${pend.length ? `<ul>${pend.map((p) => `<li data-ref="${esc(p.ref)}"><span class="xr-tag">${esc(F(inName(p.agent)))}</span> ${actLabel(p.action)}
        ${p.target ? `<span class="small" lang="${st.lang}" dir="${dirOf(st.lang)}">${esc(p.target)}</span>` : ""}<span class="xr-hform"></span></li>`).join("")}</ul>` : `<p class="muted">${esc(x.humanNone)}</p>`}
    ${done.length ? `<ul class="xr-decided">${done.map((d) => `<li>${esc(x.decided(d.by, x.decision[d.decision] || d.decision))} (<code>${esc(d.ref)}</code>)</li>`).join("")}</ul>` : ""}
  </section>`;
}

function humanForms(box, st) {
  const x = X();
  for (const li of box.querySelectorAll(".xr-human li[data-ref]")) {
    const f = li.querySelector(".xr-hform");
    const id = "by-" + li.dataset.ref.replace(/[^\w-]/g, "");
    f.innerHTML = ` <label for="${id}" class="sr">${esc(x.byLabel)}</label><input id="${id}" class="xr-by" placeholder="${esc(x.byLabel)}" autocomplete="name">
      <button type="button" class="btn quiet" data-d="approved">${esc(x.approve)}</button><button type="button" class="btn quiet" data-d="rejected">${esc(x.reject)}</button>`;
    for (const b of f.querySelectorAll("button")) b.onclick = async () => {
      const by = f.querySelector("input").value.trim();
      if (!by) { f.querySelector("input").focus(); return; }
      try { await post(`/api/exercise/runs/${encodeURIComponent(st.run_id)}/decide`, { ref: li.dataset.ref, decision: b.dataset.d, by }); dispatchEvent(new HashChangeEvent("hashchange")); }
      catch (e) { f.insertAdjacentHTML("beforeend", ` <span role="alert" class="bad small">${esc(e.message)}</span>`); }
    };
  }
}

async function waitJob(out) {
  for (let i = 0; i < 1200; i++) {
    await new Promise((r) => setTimeout(r, 3000));
    const j = await api("/api/exercise/job").catch(() => null);
    if (j && !j.busy) { if (j.job && j.job.state === "failed") { out.textContent = j.job.error || "failed"; j.failed = true; } return j; }
  }
}

function startForm(el, sc) {
  const x = X();
  el.innerHTML = `<form class="xr-form" id="xr-startf"><h3>${esc(x.modelsH)}</h3><div id="xr-models" class="small muted">…</div>
    <p class="row"><label>${esc(S.lang === "ar" ? "اللغة" : S.lang === "fr" ? "Langue" : "Language")} <select name="lang">${["ar", "fr", "en"].map((l) => `<option value="${l}" ${l === S.lang ? "selected" : ""}>${esc(x.lang[l])}</option>`).join("")}</select></label>
    <button class="btn">${esc(S.lang === "ar" ? "شغّل التمرين" : S.lang === "fr" ? "Lancer l'exercice" : "Run the exercise")}</button></p><p role="status" class="small" id="xr-startout"></p></form>`;
  api("/api/exercise/models").then((m) => {
    el.querySelector("#xr-models").innerHTML = `<ul>${m.options.map((o) => `<li><label><input type="checkbox" name="m" value="${esc(o.option)}" ${o.available ? "checked" : "disabled"}> ${esc(optLabel(o.option))}
      ${chip(o.available ? "ok" : "muted", o.available ? x.avail : x.unavail)}</label></li>`).join("")}<li><label><input type="checkbox" name="m" value="rules"> ${esc(optLabel("rules"))}</label></li></ul>`;
  }).catch(() => {});
  el.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target, out = f.querySelector("#xr-startout");
    const models = [...f.querySelectorAll('input[name="m"]:checked')].map((i) => i.value).join(",");
    try { const r = await post("/api/exercise/runs", { scenario: sc.id, lang: f.lang.value, models }); out.textContent = x.started; const j = await waitJob(out); if (!(j && j.failed)) location.hash = `#/exercise?run=${encodeURIComponent(r.run_id)}`; }
    catch (err) { out.textContent = err.status === 429 ? x.busy : err.message; }
  };
}

function injectForm(el, st, sc) {
  const x = X(), last = (st.steps[st.steps.length - 1] || {}).step || {};
  el.innerHTML = `<form class="xr-form" id="xr-injf"><h3>${esc(x.injectH)}</h3><p class="small">${esc(F(x.injectP))}</p>
    <label class="xr-l">${esc(x.injectText)}<textarea name="text" rows="4" maxlength="1500" required minlength="10"></textarea></label>
    <fieldset><legend>${esc(x.injectTo)}</legend>${sc.institutions.map((a) => `<label><input type="checkbox" name="to" value="${esc(a)}"> ${esc(F(inName(a)))}</label>`).join(" ")}</fieldset>
    <label class="xr-l">${esc(x.injectDate)} <input type="date" name="date" value="${esc(last.date || "")}" required></label>
    <p><button class="btn">${esc(x.injectGo)}</button></p><p role="status" class="small" id="xr-injout"></p></form>`;
  el.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target, out = f.querySelector("#xr-injout");
    const to = [...f.querySelectorAll('input[name="to"]:checked')].map((i) => i.value);
    try { await post(`/api/exercise/runs/${encodeURIComponent(st.run_id)}/inject`, { text: f.text.value, to, date: f.date.value }); out.textContent = x.started; const j = await waitJob(out); if (!(j && j.failed)) dispatchEvent(new HashChangeEvent("hashchange")); }
    catch (err) { out.textContent = err.status === 429 ? x.busy : err.message; }
  };
}
