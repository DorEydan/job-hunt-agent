// Find jobs: the inbox of postings fetched from public company boards and feeds, and the page that sets those up.
// The panel only reads public job APIs and prepares files. It never applies anywhere.
const F = { jobs: [], sel: null, view: "new", sort: "score", low: false, run: null, search: null, detail: {}, kit: {},
  catalog: null, missing: [], settings: null, adding: false, poll: null };
const VIEWS = [["new", "New"], ["saved", "Saved"], ["prepared", "Prepared"], ["out", "Filtered out"], ["hidden", "Hidden"]];
const http = u => typeof u === "string" && /^https?:\/\//.test(u);
const escRx = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function bucket(j) {
  if (j.state === "prepared" || j.state === "saved" || j.state === "hidden") return j.state;
  return j.filtered || j.in_log || j.closed ? "out" : "new";
}
function whyOut(j) {
  if (j.filtered) return j.filtered;
  if (j.in_log) return `already in your applications (#${j.in_log.id}, ${j.in_log.status})`;
  return j.closed ? "no longer on the company's board" : "";
}
function age(posted) {
  if (!posted) return "";
  const d = Math.floor((Date.now() - Date.parse(posted + "T00:00:00Z")) / 864e5);
  return isNaN(d) ? "" : d <= 0 ? "today" : d < 14 ? d + "d" : d < 70 ? Math.round(d / 7) + "w" : Math.round(d / 30) + "mo";
}
const stale = posted => posted && (Date.now() - Date.parse(posted + "T00:00:00Z")) / 864e5 > 30;
const tier = s => s >= 75 ? "hi" : s >= 55 ? "mid" : "lo";
function sourceName(id) {
  const c = F.catalog; if (!c) return id;
  const f = c.feeds.find(x => x.id === id); if (f) return f.label;
  const b = c.boards.find(x => x.id === id); return b ? b.label : id === "manual" ? "added by you" : id;
}
function visible() {
  const floor = F.settings ? F.settings.inbox.min_score : 50;
  const rows = F.jobs.filter(j => bucket(j) === F.view && (F.view !== "new" || F.low || (j.score || 0) >= floor));
  const byDate = (a, b) => (b.posted || "").localeCompare(a.posted || "");
  return rows.sort(F.sort === "date" ? byDate : (a, b) => (b.score || 0) - (a.score || 0) || byDate(a, b));
}

function cardHtml(j) {
  const flags = (j.flags || []).filter(f => !f.startsWith("posted")).slice(0, 1).concat((j.missing || []).slice(0, 2).map(m => "missing " + m));
  return `<button class="jcard ${j.uid === F.sel ? "on" : ""}" data-uid="${esc(j.uid)}">
    <span class="jtop"><b>${esc(j.title)}</b><span class="score ${tier(j.score || 0)}" title="Match score out of 100">${j.score ?? "–"}</span></span>
    <span class="jmeta"><span>${esc(j.company || "Company not named")}</span><span>${esc(j.location || (j.remote ? "Remote" : ""))}</span><span class="jage ${stale(j.posted) ? "stale" : ""}">${esc(age(j.posted))}</span></span>
    ${F.view === "out" ? `<span class="jwhy">${esc(whyOut(j))}</span>` : `<span class="chips">${(j.matched || []).slice(0, 3).map(s => `<i class="chip hit">${esc(s)}</i>`).join("")}${flags.map(s => `<i class="chip miss" title="The posting asks for it; your resume does not show it">${esc(s)}</i>`).join("")}</span>`}
  </button>`;
}

function fitStrip(parts) {
  // One row per part: its name, its points, a bar as wide as the part's share of the 100, and the reason.
  return `<dl class="fitrows">${parts.map(p => `<div><dt>${esc(p.label)}</dt><dd class="num">${p.points}<span class="sub"> / ${p.of}</span></dd>
    <dd class="bar"><span style="width:${p.of * 2.5}%"><span style="width:${Math.round(100 * p.points / p.of)}%"></span></span></dd><dd class="sub">${esc(p.note)}</dd></div>`).join("")}</dl>`;
}
function markTerms(text, hit, miss) {
  const all = hit.map(t => [t, "hit"]).concat(miss.map(t => [t, "miss"])).filter(a => a[0]).sort((a, b) => b[0].length - a[0].length);
  if (!all.length) return esc(text);
  const cls = Object.fromEntries(all.map(a => [a[0].toLowerCase(), a[1]]));
  const rx = new RegExp("(?<![\\w.#+])(" + all.map(a => escRx(a[0])).join("|") + ")(?![\\w#+])", "gi");
  let out = "", last = 0;
  for (const m of text.matchAll(rx)) {
    out += esc(text.slice(last, m.index)) + `<mark class="${cls[m[0].toLowerCase()] || "hit"}">${esc(m[0])}</mark>`; last = m.index + m[0].length;
  }
  return out + esc(text.slice(last));
}
function coverNote(j) {
  const notes = get("cover_note") || {}; const c = get("candidate") || {};
  const tpl = notes.en || Object.entries(notes).filter(([k]) => !k.startsWith("_")).map(x => x[1])[0] || "";
  return tpl.replaceAll("{role}", j.title || "").replaceAll("{top_skills}", (j.matched || []).slice(0, 3).join(", "))
    .replaceAll("{phone}", c.phone || "").replaceAll("{full_name}", c.full_name || "");
}
function kitHtml(j) {
  const k = F.kit[j.uid] || {}; const id = j.tracker_id || k.id; if (!id) return "";
  const c = get("candidate") || {};
  const copies = [["Email", c.email], ["Phone", c.phone], ["LinkedIn", c.linkedin], ["GitHub", c.github], ["Portfolio", c.portfolio]].filter(x => x[1]);
  const moved = k.first ? Object.values(k.first).flat().slice(0, 6) : [];
  return `<section class="kit"><h3>Ready to apply</h3>
    <p class="sub">Application #${esc(id)}${k.variant ? `, resume version “${esc(k.variant)}”` : ""}${k.pdf_mb ? `, PDF ${Math.max(1, Math.round(k.pdf_mb * 1024))} KB` : ""}.
      ${moved.length ? `Skills moved to the front: ${esc(moved.join(", "))}. Nothing was added or reworded.` : ""}</p>
    ${k.warning ? `<p class="msg warn">${esc(k.warning)}</p>` : ""}
    <div class="row"><a class="btn" href="/api/applications/pdf?id=${encodeURIComponent(id)}">Download the resume PDF</a>
      ${http(j.apply_url) && j.apply_url !== j.url ? `<a class="btn" href="${esc(j.apply_url)}" target="_blank" rel="noopener noreferrer">Open the application form</a>` : ""}
      <button class="linkbtn" data-act="pdfcheck" data-id="${esc(id)}">Check that software can read the PDF</button></div>
    <div id="pdfcheck" class="msg"></div>
    <p class="sub" style="margin:12px 0 0">Click to copy into the form:</p>
    <div class="copies">${copies.map(([l, v]) => `<button class="copy" data-copytext="${esc(v)}"><span>${l}</span><b>${esc(v)}</b><i>Copy</i></button>`).join("")}
      ${coverNote(j) ? `<button class="copy wide" data-copytext="${esc(coverNote(j))}"><span>Cover note</span><b>${esc(coverNote(j))}</b><i>Copy</i></button>` : ""}</div>
    <div class="row kitend"><button class="btn primary" data-act="sent" data-id="${esc(id)}">I applied: mark it sent</button>
      <span class="sub">You apply yourself. The panel never submits anything.</span></div></section>`;
}
function inspectorHtml(j) {
  if (!j) return `<div class="empty">Pick a posting on the left.</div>`;
  const d = F.detail[j.uid]; const b = bucket(j);
  const facts = [j.company || "Company not named", j.location || (j.remote ? "Remote" : ""), j.job_type, j.salary,
    j.posted ? "posted " + j.posted : "date not given"].filter(Boolean);
  return `<article class="insp">
    <h3 class="jtitle">${esc(j.title)}</h3>
    <ul class="facts">${facts.map(f => `<li>${esc(f)}</li>`).join("")}<li>from ${esc(sourceName(j.source))}</li></ul>
    ${b === "out" ? `<p class="msg warn">Left out: ${esc(whyOut(j))}.</p>` : ""}
    <div class="row acts">
      ${b === "prepared" ? "" : `<button class="btn primary" data-act="prepare">Prepare my resume <kbd>P</kbd></button>`}
      ${http(j.url) ? `<a class="btn" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open the posting <kbd>O</kbd></a>` : ""}
      ${b === "prepared" ? "" : `<button class="btn" data-act="${j.state === "saved" ? "unsave" : "save"}">${j.state === "saved" ? "Saved ✓" : "Save"} <kbd>S</kbd></button>
      <button class="btn" data-act="${j.state === "hidden" ? "unsave" : "hide"}">${j.state === "hidden" ? "Put back" : "Hide"} <kbd>X</kbd></button>`}
    </div>
    <div id="prepMsg" class="msg"></div>
    ${kitHtml(j)}
    <div class="verdict"><span class="score big ${tier(j.score || 0)}">${j.score ?? "–"}</span><p>${esc(j.verdict || "")}${j.capped ? ((j.flags || []).some(f => /^asks \d/.test(f)) ? " The score is capped because it asks for more experience than your limit." : " The score is capped because the posting says too little to judge by.") : ""}</p></div>
    ${j.parts ? fitStrip(j.parts) : ""}
    <div class="skillrows">
      ${(j.matched || []).length ? `<div><span class="sub">On your resume</span><span class="chips">${j.matched.map(s => `<i class="chip hit">${esc(s)}</i>`).join("")}</span></div>` : ""}
      ${(j.missing || []).length ? `<div><span class="sub">Asked for, not on your resume</span><span class="chips">${j.missing.map(s => `<i class="chip miss">${esc(s)}</i>`).join("")}</span></div>` : ""}
      ${(j.missing_nice || []).length ? `<div><span class="sub">Nice to have</span><span class="chips">${j.missing_nice.map(s => `<i class="chip">${esc(s)}</i>`).join("")}</span></div>` : ""}
      ${(j.flags || []).length ? `<div><span class="sub">Check before applying</span><span class="chips">${j.flags.map(s => `<i class="chip miss">${esc(s)}</i>`).join("")}</span></div>` : ""}
    </div>
    <h4>The posting</h4>
    <div class="posting">${d ? (d.description ? markTerms(d.description, j.matched || [], (j.missing || []).concat(j.missing_nice || [])) : `<span class="sub">The text was not kept for this one. Open the posting to read it.</span>`) : `<span class="sub">Loading…</span>`}</div>
  </article>`;
}

function runHtml() {
  const s = F.search || {}; const r = F.run;
  if (s.running) return `<div class="runline"><span class="spin"></span><span>${esc(s.step || "Searching")}${s.total ? ` (${s.done} of ${s.total} sources)` : ""}</span><button class="btn" id="cancelSearch">Stop</button></div>`;
  if (s.error) return `<div class="runline msg bad">${esc(s.error)}</div>`;
  if (!r) return `<div class="runline sub">No search yet. Search now reads the companies you watch and the job feeds that are switched on.</div>`;
  const bad = r.sources.filter(x => !x.ok); const when = new Date(r.at);
  return `<details class="runline"><summary><span>Last search ${isNaN(when) ? "" : esc(when.toLocaleString())}: ${r.new} new${bad.length ? `, ${bad.length} source${bad.length > 1 ? "s" : ""} failed` : ""}</span></summary>
    ${r.note ? `<p class="msg warn">${esc(r.note)}</p>` : ""}
    <ul class="srcres">${r.sources.map(x => `<li><span class="dot ${x.ok ? (x.skipped ? "na" : "ok") : "bad"}">${x.ok ? (x.skipped ? "–" : "✓") : "✕"}</span><b>${esc(x.label)}</b>
      <span class="sub">${esc(x.error || `${x.count} postings, ${x.kept} like your target roles`)}</span></li>`).join("")}</ul></details>`;
}
function addHtml() {
  return `<div class="card addjob"><h3>Add a job you found somewhere else</h3>
    <p class="sub" style="margin-top:-6px">A link to a public company board (Greenhouse, Lever, Ashby, Workable…) is read for you. For LinkedIn and other sign-in sites, paste the title and the text.</p>
    <div class="row"><input type="text" id="addUrl" placeholder="https://… link to the posting" style="flex:1;min-width:220px"><button class="btn primary" id="addGo">Add</button><button class="btn" id="addClose">Close</button></div>
    <div id="addMore" hidden><div class="grid" style="margin-top:10px"><div><label for="addTitle">Job title</label><input type="text" id="addTitle"></div><div><label for="addCompany">Company</label><input type="text" id="addCompany"></div>
      <div><label for="addLoc">Where it is (optional)</label><input type="text" id="addLoc" placeholder="e.g. Tel Aviv, or Remote" maxlength="100"></div></div>
      <label for="addText" style="margin-top:10px">Posting text</label><textarea id="addText" style="min-height:140px"></textarea></div>
    <div id="addMsg" class="msg"></div></div>`;
}

function drawFind() {
  const counts = {}; F.jobs.forEach(j => { const b = bucket(j); counts[b] = (counts[b] || 0) + 1; });
  const rows = visible(); const floor = F.settings ? F.settings.inbox.min_score : 50;
  const below = F.jobs.filter(j => bucket(j) === "new" && (j.score || 0) < floor).length;
  if (!rows.some(j => j.uid === F.sel)) F.sel = rows[0] ? rows[0].uid : null;
  const sel = F.jobs.find(j => j.uid === F.sel);
  const sources = F.settings ? F.settings.watchlist.length + Object.values(F.settings.feeds).filter(Boolean).length : 0;
  const empty = !F.jobs.length
    ? (sources ? `<div class="empty"><b>Nothing here yet.</b><br>Search now reads ${F.settings.watchlist.length ? F.settings.watchlist.length + " company board" + (F.settings.watchlist.length > 1 ? "s and " : " and ") : ""}the job feeds that are on.<br>For jobs near you, <a href="#" data-go="feeds">add the companies you would like to work for</a>.</div>`
      : `<div class="empty"><b>No sources yet.</b><br><a href="#" data-go="feeds">Add a company to watch or switch a feed on</a>, then search.</div>`)
    : `<div class="empty">${F.view === "new" ? (below ? `Nothing scores ${floor} or more. <a href="#" id="showLow">Show the ${below} weaker ones</a>` : "No new postings. Search again later, or add more companies.") : "Nothing in this list."}</div>`;
  $("#main").innerHTML = `<div class="findhead"><div><h2>Find jobs</h2>
      <p class="lead">Public job listings, scored against your resume. Nothing is sent from here.</p></div>
    <div class="row"><button class="btn" id="addJob">Add a job</button><button class="btn ${F.jobs.length ? "" : "primary"}" id="searchNow" ${F.search && F.search.running ? "disabled" : ""}>Search now</button></div></div>
    <div id="runBox">${runHtml()}</div>
    ${F.adding ? addHtml() : ""}
    <div class="row viewbar"><div class="seg" role="tablist">${VIEWS.map(([k, l]) => `<button role="tab" aria-selected="${F.view === k}" data-view="${k}">${l}<span>${counts[k] || 0}</span></button>`).join("")}</div>
      <select id="sortBy" aria-label="Sort" style="width:auto"><option value="score">Best match first</option><option value="date" ${F.sort === "date" ? "selected" : ""}>Newest first</option></select></div>
    ${rows.length ? `<div class="split"><div class="jlist" id="jlist">${rows.map(cardHtml).join("")}
        ${F.view === "new" && below ? `<button class="btn" id="showLow" style="margin-top:8px">${F.low ? "Hide" : "Show"} ${below} below ${floor}</button>` : ""}</div>
      <div class="inspwrap" id="insp">${inspectorHtml(sel)}</div></div>` : empty}
    ${F.missing.length ? `<div class="card" style="margin-top:16px"><h3>Skills the good matches ask for that your resume does not show</h3>
      <div class="chips">${F.missing.map(([s, n]) => `<a class="chip miss" href="#" data-learn="${esc(s)}">${esc(s)} <b>${n}</b></a>`).join("")}</div>
      <div class="hint">The number is how many postings ask for it. Add a skill to your resume only when it is true; click one to find courses.</div></div>` : ""}`;
  if (sel && !F.detail[sel.uid]) loadDetail(sel.uid);
}
async function loadDetail(uid) {
  try { const r = await api("/api/jobs/item?uid=" + encodeURIComponent(uid)); F.detail[uid] = r.job; } catch (e) { F.detail[uid] = { description: "" }; }
  if (F.sel === uid && state.tab === "find" && $("#insp")) $("#insp").innerHTML = inspectorHtml(F.jobs.find(j => j.uid === uid));
}
async function loadFind() {
  const d = await api("/api/jobs");
  Object.assign(F, { jobs: d.jobs, run: d.last_run, search: d.search, catalog: d.catalog, missing: d.missing_skills, settings: d.settings });
  F.search = d.search || {};
  if (F.search.running) pollSearch();
}
function pollSearch() {
  clearTimeout(F.poll);
  F.poll = setTimeout(async () => {
    try { F.search = await api("/api/jobs/status"); } catch (e) { return; }
    if (F.search.running) { if (state.tab === "find" && $("#runBox")) $("#runBox").innerHTML = runHtml(); return pollSearch(); }
    await loadFind(); if (state.tab === "find") drawFind();
    if (F.search.result) toast(F.search.result.new ? `${F.search.result.new} new postings` : "No new postings this time");
  }, 900);
}
function select(uid) {
  F.sel = uid;
  document.querySelectorAll(".jcard").forEach(c => c.classList.toggle("on", c.dataset.uid === uid));
  $("#insp").innerHTML = inspectorHtml(F.jobs.find(j => j.uid === uid));
  if (!F.detail[uid]) loadDetail(uid);
}
async function act(name, el) {
  const j = F.jobs.find(x => x.uid === F.sel);
  if (name === "pdfcheck") {
    const box = $("#pdfcheck"); box.className = "msg"; box.textContent = "Reading the PDF…";
    try { const r = await api("/api/applications/pdf-check?id=" + encodeURIComponent(el.dataset.id));
      box.className = "msg " + (r.readable && r.checks.every(c => c.ok) ? "ok" : "warn");
      box.textContent = r.note || (r.checks.map(c => `${c.label}: ${c.ok ? "found" : "not found"}`).join(", ") + `. ${r.chars} characters of text can be read. This checks the file, not how one company's system scores it.`);
    } catch (err) { box.className = "msg bad"; box.textContent = err.message; }
    return;
  }
  if (name === "sent") {
    if (!confirm("Mark this application as sent? Do it after you really applied.")) return;
    try { await api("/api/applications/status", { id: el.dataset.id, status: "sent", expect: "prepared", note: "applied by hand" }); toast("Marked as sent"); el.disabled = true; }
    catch (err) { toast(err.message); }
    return;
  }
  if (!j) return;
  if (name === "prepare") {
    const msg = $("#prepMsg"); el.disabled = true; msg.className = "msg"; msg.textContent = "Making the PDF… (10–30 seconds)";
    try { const r = await api("/api/jobs/prepare", { uid: j.uid });
      if (r.duplicate) { msg.className = "msg warn"; msg.textContent = "Already in your applications: " + r.duplicate; el.disabled = false; return; }
      if (r.ok === false) throw new Error(r.error);
      F.kit[j.uid] = r; j.state = "prepared"; j.tracker_id = r.id; F.view = "prepared"; F.sel = j.uid; toast("Resume ready"); drawFind();
      try { const a = await api("/api/applications"); state.apps = a.rows; renderNav(); } catch (e2) {}
    } catch (err) { msg.className = "msg bad"; msg.textContent = err.message; el.disabled = false; }
    return;
  }
  const to = name === "save" ? "saved" : name === "hide" ? "hidden" : "new";
  try { await api("/api/jobs/state", { uid: j.uid, state: to }); j.state = to; toast(to === "hidden" ? "Hidden" : to === "saved" ? "Saved" : "Back in New"); drawFind(); }
  catch (err) { toast(err.message); }
}

pages.find = async () => { await loadFind(); drawFind(); };
document.addEventListener("click", async e => {
  if (state.tab !== "find" || state.wizard) return;
  const t = e.target;
  const card = t.closest(".jcard"); if (card) return select(card.dataset.uid);
  const v = t.closest("[data-view]"); if (v) { F.view = v.dataset.view; F.sel = null; return drawFind(); }
  const a = t.closest("[data-act]"); if (a) return act(a.dataset.act, a);
  const cp = t.closest("[data-copytext]"); if (cp) { try { await navigator.clipboard.writeText(cp.dataset.copytext); toast("Copied"); } catch (err) { toast("Could not copy"); } return; }
  const learn = t.closest("[data-learn]"); if (learn) { e.preventDefault(); state.learnSkill = learn.dataset.learn; return go("prepare"); }
  if (t.id === "showLow") { e.preventDefault(); F.low = !F.low; return drawFind(); }
  if (t.id === "addJob" || t.id === "addClose") { F.adding = t.id === "addJob"; return drawFind(); }
  if (t.id === "cancelSearch") { await api("/api/jobs/cancel", {}); return; }
  if (t.id === "searchNow") {
    if (dirty()) return toast("Save your settings first");
    t.disabled = true; const r = await api("/api/jobs/search", {}); F.search = r.search; $("#runBox").innerHTML = runHtml(); return pollSearch();
  }
  if (t.id === "addGo") {
    const msg = $("#addMsg"); const more = !$("#addMore").hidden; msg.className = "msg"; msg.textContent = "Reading…";
    try { const r = await api("/api/jobs/add", { url: $("#addUrl").value.trim(), title: more ? $("#addTitle").value : "", company: more ? $("#addCompany").value : "", location: more ? $("#addLoc").value : "", text: more ? $("#addText").value : "" });
      if (r.need_text) { $("#addMore").hidden = false; msg.className = "msg warn"; msg.textContent = r.message; return; }
      F.adding = false; await loadFind(); F.view = bucket(r.job) === "out" ? "out" : "saved"; F.sel = r.job.uid; drawFind(); toast("Added to Saved");
    } catch (err) { msg.className = "msg bad"; msg.textContent = err.message; }
  }
});
document.addEventListener("change", e => { if (e.target.id === "sortBy") { F.sort = e.target.value; drawFind(); } });
document.addEventListener("keydown", e => {
  if (state.tab !== "find" || state.wizard || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  const rows = visible(); const i = rows.findIndex(j => j.uid === F.sel); const k = e.key.toLowerCase();
  if ((k === "j" || k === "arrowdown") && rows[i + 1]) { e.preventDefault(); select(rows[i + 1].uid); document.querySelector(".jcard.on")?.scrollIntoView({ block: "nearest" }); }
  else if ((k === "k" || k === "arrowup") && rows[i - 1]) { e.preventDefault(); select(rows[i - 1].uid); document.querySelector(".jcard.on")?.scrollIntoView({ block: "nearest" }); }
  else if (k === "s") document.querySelector('[data-act="save"],[data-act="unsave"]')?.click();
  else if (k === "x") document.querySelector('[data-act="hide"]')?.click();
  else if (k === "p") document.querySelector('[data-act="prepare"]')?.click();
  else if (k === "o") document.querySelector(".insp .acts a")?.click();
});

// ---------- where the postings come from ----------
pages.feeds = async () => {
  if (!F.catalog) F.catalog = (await api("/api/jobs/catalog")).catalog;   // small: not the whole inbox
  const wl = get("watchlist") || []; const feeds = get("feeds") || {};
  const label = id => (F.catalog.boards.find(b => b.id === id) || {}).label || id;
  $("#main").innerHTML = `<h2>Companies and feeds</h2><p class="lead">Where Find jobs looks. These are public job listings that need no sign-in. Sites like LinkedIn stay with the agent (see Sites).</p>
  <div class="card"><h3>Companies to watch</h3>
    <p class="sub" style="margin-top:-6px">Open a company's careers page, click any job, and paste that page's address. Works when the company uses ${F.catalog.boards.map(b => esc(b.label)).filter((v, i, a) => a.indexOf(v) === i).join(", ")}.</p>
    <div class="row"><input type="text" id="watchUrl" placeholder="e.g. https://job-boards.greenhouse.io/acme/jobs/123" style="flex:1;min-width:240px"><button class="btn primary" id="watchCheck">Check the address</button></div>
    <div id="watchMsg" class="msg"></div>
    ${(() => { const have = new Set(wl.map(w => w.ats + ":" + w.token)); const sug = ((F.catalog.starters || {})[get("country")] || []).filter(s => !have.has(s.ats + ":" + s.token));
      return sug.length ? `<div class="sugbox" style="margin:10px 0"><div class="sub"><b>Companies hiring in ${esc(get("country"))}</b> with a public job board. Click to add; most are technology companies.</div>
        <div class="sugrow">${sug.map(s => `<button class="chip-add" data-wadd="${esc(s.ats)}:${esc(s.token)}">+ ${esc(s.name)}</button>`).join("")}</div>
        <div class="row" style="margin-top:8px"><button class="btn" id="watchAddAll">Add all ${sug.length}</button></div></div>` : ""; })()}
    <div id="watchList">${wl.length ? wl.map((w, i) => `<div class="wrow" data-i="${i}"><label class="switch" title="On / off"><input type="checkbox" data-won ${w.enabled === false ? "" : "checked"}><span></span></label>
      <input type="text" data-wname value="${esc(w.name || w.token)}" aria-label="Company name" maxlength="80" style="max-width:240px;font-weight:650"><span class="sub">${esc(label(w.ats))}</span><button class="icon-btn" data-wdel title="Remove" style="width:34px;margin-left:auto">×</button></div>`).join("")
      : `<p class="empty" style="padding:14px 0 4px">No companies yet. Five or ten you would like to work for is a good start.</p>`}</div></div>
  <div class="card"><h3>Job feeds</h3><p class="sub" style="margin-top:-6px">Free listings from these sites. Each posting links back to the site it came from.</p>
    ${F.catalog.feeds.map(f => `<div class="wrow"><label class="switch"><input type="checkbox" data-feed="${esc(f.id)}" ${feeds[f.id] ? "checked" : ""}><span></span></label>
      <b>${esc(f.label)}</b><span class="sub">${esc(f.about)}</span><a class="sub" href="${esc(f.site)}" target="_blank" rel="noopener noreferrer" style="margin-left:auto">${esc(f.site.replace(/^https:\/\/(www\.)?/, ""))}</a></div>`).join("")}</div>
  <div class="card"><h3>What the inbox keeps</h3><div class="grid">
    ${field("inbox.min_score", "Show postings that score at least (0–100)", { type: "int", hint: "Weaker ones stay one click away." })}
    ${field("inbox.keep_days", "Forget postings you did not save after (days)", { type: "int" })}
    ${field("inbox.remote_regions", "Remote jobs may be limited to", { type: "lines", hint: "A remote job open only to other regions is left out. Your country and cities always count." })}
  </div></div>`;
  const msg = $("#watchMsg");
  $("#watchCheck").addEventListener("click", async e => {
    e.target.disabled = true; msg.className = "msg"; msg.textContent = "Checking…";
    try { const r = await api("/api/watch/check", { url: $("#watchUrl").value.trim() });
      const list = (get("watchlist") || []).slice();
      if (list.some(w => w.ats === r.ats && w.token === r.token)) { msg.className = "msg warn"; msg.textContent = `${r.name} is already on the list.`; return; }
      list.push({ ats: r.ats, token: r.token, name: r.name }); set("watchlist", list); render();
      toast(`${r.name}: ${r.count} open jobs. Save to keep it`);
    } catch (err) { msg.className = "msg bad"; msg.textContent = err.message; } finally { e.target.disabled = false; }
  });
  $("#main").addEventListener("change", e => {
    if (e.target.dataset.feed) set("feeds", { ...(get("feeds") || {}), [e.target.dataset.feed]: e.target.checked });
    const row = e.target.closest("[data-i]");
    if (row && e.target.dataset.wname !== undefined) { const list = (get("watchlist") || []).map(x => ({ ...x })); list[+row.dataset.i].name = e.target.value.trim() || list[+row.dataset.i].token; set("watchlist", list); }
    if (row && e.target.dataset.won !== undefined) { const list = (get("watchlist") || []).map(x => ({ ...x })); list[+row.dataset.i].enabled = e.target.checked; set("watchlist", list); }
  });
  const starters = () => (F.catalog.starters || {})[get("country")] || [];
  const addStarters = picked => { const list = (get("watchlist") || []).slice();
    picked.forEach(s => { if (!list.some(w => w.ats === s.ats && w.token === s.token)) list.push({ ...s }); });
    set("watchlist", list); render(); toast("Added. Save, then press Search now in Find jobs"); };
  $("#main").addEventListener("click", e => {
    const b = e.target.closest("[data-wadd]");
    if (b) addStarters(starters().filter(s => s.ats + ":" + s.token === b.dataset.wadd));
    if (e.target.id === "watchAddAll") addStarters(starters());
  });
  $("#watchList").addEventListener("click", e => {
    const row = e.target.closest("[data-i]"); if (!row || !e.target.closest("[data-wdel]")) return;
    const list = (get("watchlist") || []).slice(); list.splice(+row.dataset.i, 1); set("watchlist", list); render();
  });
};

// ---------- the panel in its own window: tell the server the page is still open, and let the user stop it ----------
let appMode = false, missed = 0;
function panelStopped() {
  state.saved = JSON.stringify(state.cfg);  // nothing to save to any more: do not block closing
  document.body.innerHTML = `<div class="empty" style="padding:80px 20px">The control panel is stopped. You can close this window.<br>Start it again with start.bat.</div>`;
  window.close();
}
(async function alive() {
  try { const r = await api("/api/ping"); missed = 0; appMode = !!r.app_mode; if (appMode && $("#stopPanel")) $("#stopPanel").hidden = false; }
  catch (e) { if (appMode && ++missed >= 3) return panelStopped(); }
  setTimeout(alive, 20000);
})();
document.addEventListener("click", async e => {
  if (e.target.id !== "stopPanel") return;
  if (dirty() && !confirm("You have unsaved settings. Close anyway?")) return;
  try { await api("/api/shutdown", {}); } catch (err) { return toast(err.message); }
  panelStopped();
});
