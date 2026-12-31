// Applications: the log as a board or a table, with a side panel per application for the candidate's own
// follow-up date, contact and notes. Statuses still change only through the tracker (one explicit control).
const AP = { view: "board", open: null, files: {} };
try { AP.view = localStorage.getItem("appsView") === "table" ? "table" : "board"; } catch (e) {}
const COLUMNS = [["To send", ["prepared", "manual", "waiting", "failed"]], ["Sent", ["sent"]], ["Interview", ["interview"]],
  ["Offer", ["offer"]], ["Closed", ["rejected", "skipped", "ghost"]]];
const SENT_LIKE = ["sent", "interview", "rejected", "offer"];
const today = () => new Date().toISOString().slice(0, 10);
const daysSince = d => d ? Math.floor((Date.now() - Date.parse(d + "T00:00:00Z")) / 864e5) : null;

function followUp(r) {  // "" | text shown on the card
  const m = r.meta || {};
  if (m.follow_up) return m.follow_up <= today() ? "follow up today" : "";
  if (r.status === "sent" && daysSince(r.date_sent) >= 7) return `sent ${daysSince(r.date_sent)} days ago, no reply noted`;
  return "";
}
function appsFiltered() {
  const q = state.q.toLowerCase();
  return state.apps.filter(r => (state.filter === "all" || r.status === state.filter) && (!q || (r.company + " " + r.role + " " + r.source).toLowerCase().includes(q)))
    .sort((a, b) => (+b.id) - (+a.id));
}
function boardHtml(rows) {
  return `<div class="board">${COLUMNS.map(([name, sts]) => {
    const col = rows.filter(r => sts.includes(r.status));
    return `<section class="col"><h3>${name}<span>${col.length}</span></h3>${col.slice(0, 60).map(r => `<button class="acard ${AP.open === r.id ? "on" : ""}" data-open="${esc(r.id)}">
      <b>${esc(r.role)}</b><span class="sub">${esc(r.company)}</span>
      <span class="arow"><span class="pill ${esc(r.status)}">${esc(r.status)}</span>${r.score100 != null ? `<span class="sub" title="Match score out of 100">match ${esc(r.score100)}</span>` : ""}<span class="sub">${esc(r.date_sent || r.date_found)}</span></span>
      ${followUp(r) ? `<span class="due">${esc(followUp(r))}</span>` : ""}</button>`).join("") || `<p class="sub colempty">None</p>`}
      ${col.length > 60 ? `<p class="sub colempty">and ${col.length - 60} more: use the table</p>` : ""}</section>`;
  }).join("")}</div>`;
}
function tableHtml(rows) {
  return `<div class="tablewrap"><table><thead><tr><th>#</th><th>Company</th><th>Role</th><th>Status</th><th>Found</th><th>Sent</th><th>Score</th><th>Source</th></tr></thead><tbody>
    ${rows.map(r => `<tr><td class="num">${esc(r.id)}</td><td>${esc(r.company)}</td>
      <td><a href="#" data-open="${esc(r.id)}">${esc(r.role)}</a>${r.notes ? `<div class="sub">${esc(r.notes)}</div>` : ""}${followUp(r) ? `<div class="due">${esc(followUp(r))}</div>` : ""}</td>
      <td><span class="pill ${esc(r.status)}">${esc(r.status)}</span></td>
      <td class="num">${esc(r.date_found)}</td><td class="num">${esc(r.date_sent || "–")}</td><td class="num" title="Match score out of 100">${esc(r.score100 ?? "")}</td><td>${esc(r.source)}</td></tr>`).join("")}
    </tbody></table></div>`;
}
function applyLine(m) {  // "ats:https://…" and friends, in words
  if (!m) return "";
  const i = m.indexOf(":"); const kind = i > 0 ? m.slice(0, i) : m; const rest = i > 0 ? m.slice(i + 1) : "";
  if (kind === "ats" && http(rest)) return `Apply on the <a href="${esc(rest)}" target="_blank" rel="noopener noreferrer">company's form</a>.`;
  if (kind === "email") return `Apply by email to ${esc(rest)}.`;
  return kind === "manual" ? "You apply yourself, from the posting." : `How to apply: ${esc(m)}.`;
}
function drawerHtml(r) {
  const m = r.meta || {}; const f = AP.files[r.id];
  return `<aside class="drawer" role="dialog" aria-label="Application ${esc(r.id)}"><div class="dhead"><div><h3>${esc(r.role)}</h3><p class="sub">${esc(r.company)}, #${esc(r.id)}, found ${esc(r.date_found)}${r.date_sent ? ", sent " + esc(r.date_sent) : ""}</p></div>
      <button class="icon-btn" data-close title="Close" style="width:34px">×</button></div>
    ${followUp(r) ? `<p class="due" style="margin:0 0 12px">${esc(followUp(r))}</p>` : ""}
    <div class="grid"><div><label for="dStatus">Status (saved when you change it)</label><select id="dStatus">${state.statuses.map(s => `<option ${s === r.status ? "selected" : ""}>${s}</option>`).join("")}</select></div>
      <div><label for="dFollow">Follow up on</label><input type="date" id="dFollow" value="${esc(m.follow_up || "")}"></div></div>
    <label for="dContact" style="margin-top:10px">Contact (recruiter, email, who referred you)</label><input type="text" id="dContact" value="${esc(m.contact || "")}">
    <label for="dNotes" style="margin-top:10px">Your notes</label><textarea id="dNotes" style="min-height:90px">${esc(m.notes || "")}</textarea>
    <div class="row" style="margin-top:10px"><button class="btn primary" id="dSave">Save notes</button>
      ${http(r.job_url) ? `<a class="btn" href="${esc(r.job_url)}" target="_blank" rel="noopener noreferrer">Open the posting</a>` : ""}
      ${f && f.pdf ? `<a class="btn" href="/api/applications/pdf?id=${encodeURIComponent(r.id)}">Download the resume PDF</a>` : ""}</div>
    <div id="dMsg" class="msg"></div>
    ${r.notes ? `<p class="sub" style="margin-top:14px">Log notes: ${esc(r.notes)}</p>` : ""}
    <p class="sub">Found on ${esc(r.source || "–")}${r.score100 != null ? `, match ${esc(r.score100)} out of 100` : ""}. ${applyLine(r.apply_method)}</p>
    ${f ? (f.job_md ? `<details><summary>The posting as saved when it was prepared</summary><div class="report">${md(f.job_md)}</div></details>` : "") : `<p class="sub">Loading files…</p>`}
  </aside>`;
}
function drawApps() {
  const rows = appsFiltered(); const counts = {}; state.apps.forEach(r => counts[r.status] = (counts[r.status] || 0) + 1);
  const sent = state.apps.filter(r => SENT_LIKE.includes(r.status)).length;
  const talks = (counts.interview || 0) + (counts.offer || 0);
  const due = state.apps.filter(followUp);
  const open = AP.open && state.apps.find(r => r.id === AP.open);
  $("#main").innerHTML = `<h2>Applications</h2><p class="lead">Everything that was prepared or sent. Click one to change its status or keep your own notes.</p>
    <div class="stats" style="margin-bottom:16px">
      <div class="stat"><b>${(counts.prepared || 0) + (counts.manual || 0)}</b><span>Ready, waiting for you</span></div>
      <div class="stat"><b>${sent}</b><span>Sent</span></div><div class="stat"><b>${talks}</b><span>Interviews and offers</span></div>
      <div class="stat"><b>${sent >= 20 ? Math.round(100 * talks / sent) + "%" : "–"}</b><span>${sent >= 20 ? "Got to an interview" : "Interview rate (after 20 sent)"}</span></div></div>
    ${due.length ? `<div class="card duecard"><h3>Follow up</h3>${due.slice(0, 6).map(r => `<a href="#" data-open="${esc(r.id)}">${esc(r.role)} at ${esc(r.company)}</a> <span class="sub">${esc(followUp(r))}</span><br>`).join("")}
      <div class="hint">One short, polite message a week or so after applying is normal. Set a date in an application to plan the next one.</div></div>` : ""}
    <div class="row" style="margin-bottom:12px">
      <div class="seg"><button data-appsview="board" aria-selected="${AP.view === "board"}">Board</button><button data-appsview="table" aria-selected="${AP.view === "table"}">Table</button></div>
      <select id="filter" style="max-width:200px"><option value="all">All (${state.apps.length})</option>${state.statuses.map(s => `<option value="${s}" ${state.filter === s ? "selected" : ""}>${s} (${counts[s] || 0})</option>`).join("")}</select>
      <input type="text" id="q" placeholder="Search company or role" style="max-width:280px" value="${esc(state.q)}"></div>
    <div id="appsBody">${rows.length ? (AP.view === "board" ? boardHtml(rows) : `<div class="card">${tableHtml(rows)}</div>`)
      : `<div class="card empty">${state.apps.length ? "Nothing matches the filter." : "No applications yet. Prepare one from Find jobs, or let the agent run."}</div>`}</div>
    ${open ? `<div class="scrim" data-close></div>${drawerHtml(open)}` : ""}`;
}
async function openApp(id) {
  AP.open = id; drawApps();
  if (!AP.files[id]) { try { AP.files[id] = await api("/api/applications/files?id=" + encodeURIComponent(id)); } catch (e) { AP.files[id] = { job_md: "", pdf: "" }; }
    if (AP.open === id && state.tab === "apps") drawApps(); }
}
async function changeStatus(row, to, sel) {
  const before = row.status; let force = false;
  if (SENT_LIKE.includes(before) && !SENT_LIKE.includes(to)) {
    if (!confirm(`This job was sent${row.date_sent ? " on " + row.date_sent : ""}. Change it to "${to}" and clear the send date? Do this only if it was never really sent.`)) { sel.value = before; return; }
    force = true;
  } else if (!SENT_LIKE.includes(before) && SENT_LIKE.includes(to) && !confirm(`Mark this as "${to}"? Today is written as the date it was sent.`)) { sel.value = before; return; }
  try { const r = await api("/api/applications/status", { id: row.id, status: to, expect: before, force, note: "changed in the control panel" });
    toast(to === "interview" ? "Good luck! The Prepare tab can make an interview prep." : (r.message || "Saved"));
  } catch (err) { toast(err.message); }
  pages.apps();
}
pages.apps = async () => {
  const d = await api("/api/applications"); state.apps = d.rows; state.statuses = d.statuses; renderNav(); drawApps();
};
document.addEventListener("click", async e => {
  if (state.tab !== "apps" || state.wizard) return;
  const t = e.target;
  const o = t.closest("[data-open]"); if (o) { e.preventDefault(); return openApp(o.dataset.open); }
  if (t.closest("[data-close]")) { AP.open = null; return drawApps(); }
  const v = t.closest("[data-appsview]"); if (v) { AP.view = v.dataset.appsview; try { localStorage.setItem("appsView", AP.view); } catch (err) {} return drawApps(); }
  if (t.id === "dSave") {
    const msg = $("#dMsg");
    try { const r = await api("/api/applications/meta", { id: AP.open, follow_up: $("#dFollow").value, contact: $("#dContact").value, notes: $("#dNotes").value });
      const row = state.apps.find(x => x.id === AP.open); if (row) row.meta = r.meta; toast("Notes saved"); drawApps();
    } catch (err) { msg.className = "msg bad"; msg.textContent = err.message; }
  }
});
document.addEventListener("change", e => {
  if (state.tab !== "apps") return;
  if (e.target.id === "filter") { state.filter = e.target.value; drawApps(); }
  if (e.target.id === "dStatus") { const row = state.apps.find(x => x.id === AP.open); if (row) changeStatus(row, e.target.value, e.target); }
});
document.addEventListener("input", e => {
  if (state.tab !== "apps" || e.target.id !== "q") return;
  state.q = e.target.value; const rows = appsFiltered();
  $("#appsBody").innerHTML = rows.length ? (AP.view === "board" ? boardHtml(rows) : `<div class="card">${tableHtml(rows)}</div>`) : `<div class="card empty">Nothing matches the filter.</div>`;
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && state.tab === "apps" && AP.open) { AP.open = null; drawApps(); } });
