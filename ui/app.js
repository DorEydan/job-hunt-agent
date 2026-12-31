const TABS = [
  ["home", "Home"], ["find", "Find jobs"], ["apps", "Applications"], ["manual", "Apply by hand"], ["prepare", "Prepare"], ["runs", "Run reports"],
  ["profile", "Profile"], ["search", "Job search"], ["feeds", "Companies and feeds"], ["sources", "Sites"], ["resumes", "Resumes"], ["builder", "Resume builder"],
  ["answers", "Applying"], ["ai", "AI"], ["automate", "Schedule"],
];
const NAV_GROUPS = { find: "Your search", profile: "Settings" };  // a label above the tab that starts each group
const CONFIG_TABS = new Set(["profile", "search", "feeds", "sources", "resumes", "answers", "automate"]);
const DAYS = [["sun", "Sun"], ["mon", "Mon"], ["tue", "Tue"], ["wed", "Wed"], ["thu", "Thu"], ["fri", "Fri"], ["sat", "Sat"]];
const JOB_TYPES = [["full_time", "Full-time"], ["part_time", "Part-time"], ["student", "Student positions"],
  ["internship", "Internships"], ["contract", "Contract"], ["freelance", "Freelance"]];
const APPLY_METHODS = [["easy_apply", "Quick apply on job sites (LinkedIn Easy Apply, Indeed, Glassdoor)"],
  ["job_board_send_cv", "Send-CV buttons on job boards"], ["ats_forms", "Company application forms (Comeet, Greenhouse, Lever…)"],
  ["email", "Email the resume from your mailbox"], ["social_dm", "Message the poster on Facebook / LinkedIn"]];
// Ready-made sites for "Add site". {query} {location} {days} {seconds} are filled in by the agent.
const PRESETS = [
  { id: "linkedin", name: "LinkedIn Jobs", needs_signin: true, search: "https://www.linkedin.com/jobs/search/?keywords={query}&location={location}&f_TPR=r{seconds}&f_E=1%2C2", apply: "Easy Apply, or the external link to the company site.", notes: "f_E=1,2 = internship + entry level. Work at a human pace." },
  { id: "indeed", name: "Indeed", needs_signin: false, search: "https://www.indeed.com/jobs?q={query}&l={location}&fromage={days}", apply: "Indeed Apply, or the company site.", notes: "Use your country's Indeed domain (e.g. il.indeed.com, uk.indeed.com)." },
  { id: "glassdoor", name: "Glassdoor", needs_signin: true, search: "https://www.glassdoor.com/Job/jobs.htm?sc.keyword={query}&fromAge={days}", apply: "Easy Apply on Glassdoor when the job has it; otherwise apply on the company site.", notes: "Set your location once in Glassdoor's filter. Skip the run if a bot check appears." },
  { id: "wellfound", name: "Wellfound (startups)", needs_signin: true, search: "https://wellfound.com/jobs", apply: "Company ATS form, or skip if it needs an account.", notes: "" },
  { id: "builtin", name: "Built In", needs_signin: false, search: "https://builtin.com/jobs (filter: entry level)", apply: "Company ATS form.", notes: "" },
  { id: "welcome-to-the-jungle", name: "Welcome to the Jungle", needs_signin: false, search: "https://www.welcometothejungle.com/en/jobs?query={query}", apply: "Company form.", notes: "" },
  { id: "remoteok", name: "Remote OK", needs_signin: false, search: "https://remoteok.com/remote-{query}-jobs", apply: "The link in the post.", notes: "Remote jobs only." },
  { id: "weworkremotely", name: "We Work Remotely", needs_signin: false, search: "https://weworkremotely.com/remote-jobs/search?term={query}", apply: "The link in the post.", notes: "Remote jobs only." },
  { id: "hn-whos-hiring", name: "Hacker News: Who is hiring", needs_signin: false, search: "The latest 'Ask HN: Who is hiring?' thread on news.ycombinator.com; look for junior / entry-level posts in {location} or remote.", apply: "Email or link in the comment.", notes: "Monthly thread." },
  { id: "company-ats", name: "Company career pages (ATS)", needs_signin: false, search: "Web search: site:job-boards.greenhouse.io {query} {location} / site:jobs.lever.co {query} / site:jobs.ashbyhq.com {query} / site:comeet.com {query}", apply: "The company's form (never create an account).", notes: "" },
  { id: "gemini", name: "Gemini (Google search)", needs_signin: false, search: "Ask the Gemini tool to Google junior postings for {query} in {location} from the last {days} days; return company, title, location, URL, date only. Search terms only, never personal details.", apply: "Discovery only: open every link and apply at the original source.", notes: "Needs the Gemini CLI MCP server." },
  { id: "alljobs", name: "AllJobs (Israel)", needs_signin: true, search: "alljobs.co.il search box, newest first.", apply: "The site's send-CV button.", notes: "" },
  { id: "drushim", name: "Drushim (Israel)", needs_signin: true, search: "drushim.co.il search, newest first.", apply: "The site's send-CV button.", notes: "" },
  { id: "jobmaster", name: "JobMaster (Israel)", needs_signin: true, search: "jobmaster.co.il search.", apply: "The site's send-CV button.", notes: "" },
  { id: "misrotech", name: "MisroTech (Israel)", needs_signin: false, search: "https://misrotech.com/en/r/fullstack/junior", apply: "Follow the link to the company page.", notes: "Collects company career pages." },
  { id: "facebook-groups", name: "Facebook groups", needs_signin: true, search: "Recent posts in job groups you are already a member of.", apply: "Usually by email from the post.", notes: "Never joins, comments or posts." },
  { id: "telegram", name: "Telegram channel", needs_signin: false, search: "https://t.me/s/<channel-name>", apply: "The link or email in the post.", notes: "Replace <channel-name>." },
];
const LAYOUT_OPTIONS = [
  ["company_role", "Company › role", "applications/Acme/Junior DevOps Engineer/2026-03-01/", "Recommended: everything you sent one company in one place."],
  ["field_company_role", "Field › company › role", "applications/devops/Acme/Junior DevOps Engineer/2026-03-01/", "If you apply in more than one field."],
  ["role_company", "Role › company", "applications/Junior DevOps Engineer/Acme/2026-03-01/", "Compare how you applied to the same kind of role."],
  ["date_company_role", "One folder per job, by date", "applications/2026-03-01_Acme_Junior DevOps Engineer/", "Simple chronological list."],
];
const TAILOR_OPTIONS = [
  ["off", "Off", "Your resume is sent exactly as it is."],
  ["light", "Light", "The skill line that fits the job best moves to the top. Nothing else changes."],
  ["full", "Full", "The skill lines are reordered, and in each line the skills the posting asks for come first."],
];
function tailoringCard() {
  const rt = get("resume_tailoring") || { enabled: true, folder_layout: "company_role" };
  const level = rt.enabled === false ? "off" : rt.level === "light" ? "light" : "full";
  return `<div class="card"><h3>Tailoring per job</h3>
    <label>How much the agent may change your resume for each job</label>
    <div class="opts" style="grid-template-columns:1fr">${TAILOR_OPTIONS.map(([k, l, why]) => `<label class="opt ${level === k ? "on" : ""}">
      <input type="radio" name="tailorLevel" value="${k}" ${level === k ? "checked" : ""}> <span><b>${l}</b> <span class="sub">${why}</span></span></label>`).join("")}</div>
    <div class="hint" style="margin:6px 0 12px">At every level the agent only changes the order of your skills. It never adds or removes a skill and never rewrites text.</div>
    <label>Where each job's files are saved</label>
    <div class="opts" style="grid-template-columns:1fr">${LAYOUT_OPTIONS.map(([k, l, ex, why]) => `<label class="opt ${rt.folder_layout === k ? "on" : ""}">
      <input type="radio" name="layout" value="${k}" ${rt.folder_layout === k ? "checked" : ""}> <span><b>${l}</b> <span class="sub">${why}</span><br><code class="sub">${esc(ex)}</code></span></label>`).join("")}</div></div>`;
}
function autoSendOn() { const a = get("auto_send") || {}; return a.enabled === true && a.agreed === true; }
function autoSendCard() {
  const a = get("auto_send") || {};
  return `<div class="card"><h3>Sending without asking</h3>
    <p class="sub" style="margin-top:-6px">Normally the agent prepares each application and waits for your reply in the chat (for example <i>send 1,3</i>). Here you can let it send the best matches by itself.</p>
    <label class="check"><input type="checkbox" id="autoAgree" ${a.agreed ? "checked" : ""}> <span>I understand and agree: the agent sends applications in my name, with my resume and my saved answers, without asking me first. Some sites do not allow automated applications, and what is sent from my accounts is my responsibility.</span></label>
    ${a.agreed && a.agreed_on ? `<div class="hint">You agreed on ${esc(a.agreed_on)}. Untick to take it back.</div>` : ""}
    <label class="check" style="margin-top:10px"><input type="checkbox" id="autoOn" ${autoSendOn() ? "checked" : ""} ${a.agreed ? "" : "disabled"}> <span><b>Send automatically</b>${a.agreed ? "" : ` <span class="sub">(tick the agreement first)</span>`}</span></label>
    <div class="grid" style="margin-top:10px${a.agreed ? "" : ";opacity:.5"}">
      ${scoreField("auto_send.min_score", "Only jobs that score at least (10–100)", "", 8)}
      ${field("auto_send.max_per_run", "At most this many per run", { type: "int" })}
    </div>
    <div class="hint">Jobs under that score, and anything unclear, still wait for you: a form question with no saved answer, a job that looks suspicious or keeps being reposted, a CAPTCHA, a site that wants a new account. Every sent job is listed in the run report.</div>
    <div class="check sub" style="margin-top:10px"><span class="dot ${autoSendOn() ? "warn" : "na"}" style="width:16px;height:16px;font-size:10px">${autoSendOn() ? "!" : "–"}</span> ${autoSendOn() ? `On: jobs that score ${esc((a.min_score ?? 8) * 10)} or more are sent without asking, up to ${esc(a.max_per_run ?? 5)} per run.` : "Off: nothing is sent until you approve it in the chat."}</div>
  </div>`;
}
document.addEventListener("change", e => {
  if (e.target.id !== "autoAgree" && e.target.id !== "autoOn") return;
  const a = { enabled: false, agreed: false, agreed_on: "", min_score: 8, max_per_run: 5, ...(get("auto_send") || {}) };
  if (e.target.id === "autoAgree") {
    a.agreed = e.target.checked; a.agreed_on = a.agreed ? new Date().toLocaleDateString("sv") : "";
    if (!a.agreed) a.enabled = false;
  } else a.enabled = e.target.checked && a.agreed;
  set("auto_send", a); render();
});
function reapplyCard() {
  const g = get("ghost_jobs") || {};
  return `<div class="card"><h3>Re-applying and ghost jobs</h3><div class="grid">
    ${field("dedup_days", "Don't apply to the same job again for (days)", { type: "int", hint: "After this, a job that is still posted may be offered again. 60–90 is common." })}
    ${field("pending_days", "Offer jobs you didn't answer again after (days)", { type: "int" })}
    </div>
    <div style="margin-top:10px">${field("ghost_jobs.ask_when_reposted", "Ask me whether a job that keeps being reposted is a ghost job (posted for show, not really hiring)", { type: "bool" })}</div>
    <div class="grid" style="margin-top:6px">
      ${field("ghost_jobs.repost_times", "Ask after it was posted this many times", { type: "int" })}
      <div><label for="ghostBlock">When I mark a job as fake, skip</label><select id="ghostBlock" data-path="ghost_jobs.block" data-kind="str">
        <option value="role" ${g.block !== "company" ? "selected" : ""}>That job only</option><option value="company" ${g.block === "company" ? "selected" : ""}>Everything from that company</option></select></div>
    </div>
    <div class="hint">Marked jobs get the status <i>ghost</i> in Applications and are never offered again. You can also set it there yourself.</div></div>`;
}
document.addEventListener("change", e => {
  if (e.target.name === "tailorLevel") {
    const rt = { ...(get("resume_tailoring") || { folder_layout: "company_role" }) }, v = e.target.value;
    rt.enabled = v !== "off"; if (v !== "off") rt.level = v;
    set("resume_tailoring", rt); render();
  }
  if (e.target.name === "layout") { set("resume_tailoring", { ...(get("resume_tailoring") || { enabled: true }), folder_layout: e.target.value }); render(); }
});

let state = { tab: "home", cfg: null, saved: null, exists: false, folder: "", apps: [], statuses: [], filter: "all", q: "" };

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const lines = a => (a || []).join("\n");
const unlines = s => s.split("\n").map(x => x.trim()).filter(Boolean);
const dirty = () => JSON.stringify(state.cfg) !== state.saved;

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  let data;
  try { data = await r.json(); }   // an answer that was cut off must not pass for an empty one
  catch (e) { throw new Error(r.ok ? "The control panel's answer was cut off. Try again." : r.statusText || "The control panel did not answer."); }
  if (!r.ok && !data.problems) throw new Error(data.error || r.statusText);
  return data;
}
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("show"); setTimeout(() => el.classList.remove("show"), 2200); }
function updateSavebar() { $("#savebar").classList.toggle("show", !state.wizard && !state.builderReturn && (dirty() || !state.exists)); $("#savestate").textContent = state.exists ? "Unsaved changes" : "Settings not saved yet"; }

function renderNav() {
  const counts = { apps: state.apps.length };
  $("#nav").innerHTML = TABS.map(([id, name]) => (NAV_GROUPS[id] ? `<div class="grp">${NAV_GROUPS[id]}</div>` : "") +
    `<button data-tab="${id}" class="${state.tab === id ? "active" : ""}">${name}${counts[id] ? `<span class="n">${counts[id]}</span>` : ""}</button>`).join("");
}
$("#nav").addEventListener("click", e => { const b = e.target.closest("button"); if (b) go(b.dataset.tab); });
function go(tab) { if (state.wizard) return; state.tab = tab; try { localStorage.setItem("tab", tab); } catch (e) {} history.replaceState(null, "", "#" + tab); render(); }

// ---------- generic form binding ----------
function get(path) { return path.split(".").reduce((o, k) => (o ?? {})[k], state.cfg); }
function set(path, val) {
  const ks = path.split("."); let o = state.cfg;
  ks.slice(0, -1).forEach(k => { if (typeof o[k] !== "object" || o[k] === null) o[k] = {}; o = o[k]; });
  o[ks.at(-1)] = val; updateSavebar();
}
// A score the agent keeps as 1–10, shown and typed out of 100 like every other score in the panel.
function scoreField(path, label, hint, fallback) {
  const id = "f_" + path.replace(/\W/g, "_"); const v = Number(get(path)) || fallback;
  return `<div><label for="${id}">${label}</label><input id="${id}" type="number" min="10" max="100" step="10" data-score10="${path}" value="${v * 10}">${hint ? `<div class="hint">${hint}</div>` : ""}</div>`;
}
document.addEventListener("change", e => {
  const el = e.target; if (!el.dataset || !el.dataset.score10) return;
  const ten = Math.min(10, Math.max(1, Math.round((parseInt(el.value, 10) || 0) / 10)));
  set(el.dataset.score10, ten); el.value = ten * 10; updateSavebar();
  if (el.dataset.score10.startsWith("auto_send.")) render();
});
const QUESTION_WORDS = { ils: "(ILS)", usd: "(USD)", eur: "(EUR)", gbp: "(GBP)", dev: "development", israel: "Israel", us: "US", usa: "USA", uk: "UK", eu: "EU", linkedin: "LinkedIn", github: "GitHub", gpa: "GPA", id: "ID" };
function questionLabel(key) {  // "salary_expectation_ils_monthly" → "Salary expectation (ILS) monthly"
  const words = String(key).trim().split(/[_\s]+/).filter(Boolean).map(w => QUESTION_WORDS[w.toLowerCase()] || w);
  const text = words.join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
function field(path, label, opts = {}) {
  const v = get(path); const id = "f_" + path.replace(/\W/g, "_");
  if (opts.type === "lines") return `<div><label for="${id}">${label}</label><textarea id="${id}" data-path="${path}" data-kind="lines" dir="auto">${esc(lines(v))}</textarea>${opts.hint ? `<div class="hint">${opts.hint}</div>` : ""}</div>`;
  if (opts.type === "bool") return `<label class="check"><input type="checkbox" data-path="${path}" data-kind="bool" ${v ? "checked" : ""}> ${label}</label>`;
  if (opts.type === "text") return `<div><label for="${id}">${label}</label><textarea id="${id}" data-path="${path}" data-kind="str" dir="auto">${esc(v)}</textarea>${opts.hint ? `<div class="hint">${opts.hint}</div>` : ""}</div>`;
  const t = opts.type === "int" ? "number" : "text";
  return `<div><label for="${id}">${label}</label><input id="${id}" type="${t}" ${opts.type === "int" ? 'min="0" step="1"' : ""} data-path="${path}" data-kind="${opts.type || "str"}" value="${esc(v)}" placeholder="${esc(opts.ph || "")}">${opts.hint ? `<div class="hint">${opts.hint}</div>` : ""}</div>`;
}
document.addEventListener("input", e => {
  const el = e.target; if (!el.dataset || !el.dataset.path) return;
  const k = el.dataset.kind;
  set(el.dataset.path, k === "lines" ? unlines(el.value) : k === "bool" ? el.checked : k === "int" ? (el.value === "" ? 0 : parseInt(el.value, 10)) : el.value);
});
document.addEventListener("change", e => {
  if (!(e.target.dataset && e.target.dataset.kind === "bool")) return;
  set(e.target.dataset.path, e.target.checked);
  if (e.target.dataset.path === "job_types.student") set("seniority.include_student_positions", e.target.checked);   // one switch for the two settings
});

// ---------- key/value editors (resumes, screening answers, cover notes) ----------
function kvEditor(objPath, keyLabel, valLabel, opts = {}) {
  const obj = get(objPath) || {};
  const rows = Object.entries(obj).filter(([k]) => !k.startsWith("_"));
  return `<div data-kv="${objPath}">
    <div class="kv sub"><span>${keyLabel}</span><span>${valLabel}</span><span></span></div>
    ${rows.map(([k, v], i) => `<div class="kv">
      ${opts.readable && k ? `<span class="kvq" title="Saved as: ${esc(k)}">${esc(questionLabel(k))}<input type="hidden" data-kvkey="${i}" value="${esc(k)}"></span>`
        : `<input type="text" data-kvkey="${i}" value="${esc(k)}" aria-label="${keyLabel}" dir="auto" placeholder="${esc(opts.keyPh || "")}">`}
      ${opts.multiline ? `<textarea data-kvval="${i}" aria-label="${valLabel}" dir="auto">${esc(v)}</textarea>` : `<input type="text" data-kvval="${i}" value="${esc(v)}" aria-label="${opts.readable && k ? esc(questionLabel(k)) : valLabel}" dir="auto" placeholder="${esc(typeof opts.ph === "function" ? opts.ph(k) : opts.ph || "")}">`}
      <button class="icon-btn" data-kvdel="${i}" title="Remove">×</button></div>`).join("")}
    <button class="btn" data-kvadd>+ Add</button></div>`;
}
function answerExample(key) {  // an example that fits the question, shown in the empty answer box
  const k = String(key).toLowerCase();
  const first = [
    [/notice|start_date|availab/, "e.g. 30 days, immediately"],
    [/salary|compensation|pay|wage/, "e.g. 15,000 per month, or: open to discuss"],
    [/authori[sz]ed|work_permit|visa|sponsor|citizen/, "e.g. yes / no / needs a visa"],
    [/relocat/, "e.g. yes / no / only within the country"],
    [/years|experience/, "e.g. 1"],
    [/degree|education|study|student|gpa/, "e.g. BSc Computer Science, completed"],
    [/english|hebrew|language/, "e.g. fluent"],
    [/remote|hybrid|office|commute|travel/, "e.g. yes, up to 3 days a week"],
    [/licen[sc]e|car|clearance/, "e.g. yes / no"],
    [/linkedin|github|portfolio|website|url/, "e.g. https://…"],
  ].find(([re]) => re.test(k));
  return first ? first[1] : "Your answer, in the words a form should get";
}
function readKv(box) {
  const path = box.dataset.kv; const old = get(path) || {};
  const out = {}; Object.entries(old).filter(([k]) => k.startsWith("_")).forEach(([k, v]) => out[k] = v);
  box.querySelectorAll("[data-kvkey]").forEach(inp => {
    const i = inp.dataset.kvkey; const key = inp.value.trim(); const val = box.querySelector(`[data-kvval="${i}"]`).value;
    if (key) out[key] = val;
  });
  set(path, out);
}
document.addEventListener("input", e => { const box = e.target.closest && e.target.closest("[data-kv]"); if (!box || (e.target.dataset.kvkey === undefined && e.target.dataset.kvval === undefined)) return;
  if (box.dataset.kv === "screening_answers" && e.target.dataset.kvkey !== undefined) {
    const val = box.querySelector(`[data-kvval="${e.target.dataset.kvkey}"]`); if (val) val.placeholder = answerExample(e.target.value);
  }
  readKv(box); });
document.addEventListener("click", e => {
  const box = e.target.closest && e.target.closest("[data-kv]"); if (!box) return;
  if (e.target.dataset.kvdel !== undefined) { e.target.closest(".kv").remove(); readKv(box); render(); }
  if (e.target.dataset.kvadd !== undefined) { const path = box.dataset.kv; const o = { ...(get(path) || {}) }; let n = "new"; let i = 1; while (n in o) n = "new" + ++i; o[n] = ""; set(path, o); render(); }
});

// ---------- pages ----------
const pages = {};

pages.home = async () => {
  $("#main").innerHTML = `<h2>Welcome</h2><p class="lead">Find jobs here, or let an agent search on a schedule. Either way your resume is tailored to each job, and nothing is sent without you. Set it up once, top to bottom.</p>
    <div class="card"><h3>Look for jobs now</h3><p class="sub" style="margin:0 0 10px">Find jobs reads public company boards and job feeds, scores each posting against your resume and explains the score.</p><a class="btn primary" href="#" data-go="find">Open Find jobs</a></div>
    <div class="stats" id="stats"></div><div style="height:16px"></div>
    <div class="card health"><h3>Setup checklist</h3><ul id="health"><li><span></span><span class="sub">Checking… (the Word check can take a few seconds)</span></li></ul></div>`;
  const s = { prepared: 0, sent: 0, manual: 0, failed: 0 }; state.apps.forEach(r => { if (r.status in s) s[r.status]++; });
  $("#stats").innerHTML = [["sent", "Sent"], ["prepared", "Waiting for approval"], ["manual", "Need you"], ["failed", "Failed"]]
    .map(([k, l]) => `<div class="stat"><b>${s[k]}</b><span>${l}</span></div>`).join("");
  const { items } = await api("/api/health");
  const goTo = { config: "profile", profile: "profile", resumes: "resumes", sites: "sources" };
  $("#health").innerHTML = items.map(it => {
    const cls = it.ok === true ? (it.warn ? "warn" : "ok") : it.ok === null ? "na" : "bad";
    const mark = it.ok === true ? (it.warn ? "!" : "✓") : it.ok === null ? "–" : "✕";
    const fix = it.ok === true ? (it.warn || "") : it.fix;
    return `<li><span class="dot ${cls}">${mark}</span><div><b>${esc(it.label)}</b>${it.detail ? ` <span class="sub">· ${esc(it.detail)}</span>` : ""}
      ${fix ? `<div class="sub">${esc(fix)}${goTo[it.key] && it.ok !== true ? ` <a href="#" data-go="${goTo[it.key]}">Open</a>` : ""}${it.warn ? ` <a href="#" data-go="resumes">Open</a>` : ""}</div>` : ""}</div></li>`;
  }).join("") + `<li><span class="dot na">→</span><div><b>Schedule it</b><div class="sub">When everything above is green, set up the automatic runs. <a href="#" data-go="automate">Open</a></div></div></li>`;
  $("#main").insertAdjacentHTML("beforeend", `<p class="sub">Want to start over? <a href="#" id="rerunSetup">Run the setup wizard again</a> (your current settings are the starting point).</p>`);
  $("#rerunSetup").addEventListener("click", e => { e.preventDefault(); startSetup(); });
};
document.addEventListener("click", e => { const a = e.target.closest && e.target.closest("[data-go]"); if (a) { e.preventDefault(); go(a.dataset.go); } });


// ---------- the field switch (Profile page) ----------
// Choosing a field here does what the setup wizard does: roles, search terms and seniority rules follow it, and so
// does the skill list the scores use. The change is shown first and applied only on the button.
const pick = { field: null, level: null };
const VARIANT_EXAMPLES = { design: ["ux", "ui"], product: ["product", "project"], marketing: ["content", "performance"],
  sales: ["sales", "customer-success"], hr: ["recruiting", "hr"], finance: ["accounting", "analyst"], support: ["support", "operations"] };
function variantExamples() {
  const f = get("field");
  return FIELD_SUPPORT[f] === "full" || !f ? ["devops", "fullstack"] : VARIANT_EXAMPLES[f] || ["office", "remote"];
}
function fieldSupportNote(k) {
  const own = (get("extra_skills") || []).length;
  if (FIELD_SUPPORT[k] === "full") return ["ok", "Fully covered: scores use the app's skill list for technical roles, and the public job sources in Find jobs are mostly technology companies."];
  if (FIELD_SUPPORT[k] === "partial") return ["warn", "Partly covered: scores use the app's skill list for this field. Find jobs reads public boards that are mostly technology companies, so it finds these roles there; for other employers, rely on the sites the agent searches (Sites page)."];
  return ["warn", `The app has no skill list for this profession. Scores use your own list on the Job search page (${own ? own + " skills now" : "empty now: fill it in, or let the AI build it"}). Find jobs will find little; the agent's search of general job sites works as usual.`];
}
function fieldCard() {
  const cur = { field: FIELDS[get("field")] ? get("field") : "other", level: LEVELS[get("experience_level")] ? get("experience_level") : "junior" };
  const p = { field: pick.field || cur.field, level: pick.level || cur.level };
  const same = p.field === cur.field && p.level === cur.level;
  const d = fieldDefaults(p.field, p.level); const [cls, note] = fieldSupportNote(p.field);
  const local = (get("search_terms_local") || []).length;
  return `<div class="card"><h3>Your field</h3>
    <p class="sub" style="margin-top:-6px">The whole app follows this: the roles it looks for, the search terms, which titles are too senior, and the skills it compares with your resume.</p>
    <div class="grid">
      <div><label for="pickField">Field or profession</label><select id="pickField">${Object.entries(FIELDS).map(([k, v]) => `<option value="${k}" ${p.field === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></div>
      <div><label for="pickLevel">Experience</label><select id="pickLevel">${Object.entries(LEVELS).map(([k, v]) => `<option value="${k}" ${p.level === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}</select></div>
    </div>
    <div class="check sub" style="margin-top:10px;align-items:flex-start"><span class="dot ${cls}" style="width:16px;height:16px;font-size:10px;flex:none">${cls === "ok" ? "✓" : "!"}</span><span>${esc(note)}</span></div>
    ${same ? "" : `<div class="sugbox"><div class="sub"><b>Switching will change</b></div>
      <div class="sugrow"><span class="sub">Target roles</span><span>${d.target_roles.length ? esc(d.target_roles.join(", ")) : "<i>none ready-made: write your own on the Job search page</i>"}</span></div>
      <div class="sugrow"><span class="sub">Search terms (English)</span><span>${d.search_terms_en.length ? esc(d.search_terms_en.join(", ")) : "<i>empty</i>"}</span></div>
      <div class="sugrow"><span class="sub">Skip titles containing</span><span>${esc(d["seniority.exclude_title_words"].join(", "))}</span></div>
      <div class="sugrow"><span class="sub">Experience a job may ask for</span><span>up to ${LEVELS[p.level].years} years</span></div>
      ${local && p.field !== cur.field ? `<div class="sugrow"><span class="sub">Search terms (local language)</span><span>cleared: the ${local} you have were written for your current roles</span></div>` : ""}
      <div class="hint">These replace what is there now. Your resume, contact details, sites, answers and applications stay as they are.</div>
      <div class="row" style="margin-top:10px"><button class="btn primary" id="applyField">Switch to ${esc(FIELDS[p.field].label)}, ${esc(LEVELS[p.level].label)}</button><button class="btn" id="cancelField">Keep what I have</button></div></div>`}
  </div>`;
}
document.addEventListener("change", e => {
  if (e.target.id === "pickField") { pick.field = e.target.value; render(); }
  if (e.target.id === "pickLevel") { pick.level = e.target.value; render(); }
});
document.addEventListener("click", e => {
  if (e.target.id === "cancelField") { pick.field = pick.level = null; render(); }
  if (e.target.id !== "applyField") return;
  const changed = pick.field && pick.field !== get("field");
  if (pick.field) set("field", pick.field);
  if (pick.level) set("experience_level", pick.level);
  generateSearch(); tidyDefaults();
  if (changed) set("search_terms_local", []);
  pick.field = pick.level = null; sug.lists = null;
  toast("Field changed. Look over the Job search page, then press Save."); render();
});

pages.profile = () => {
  $("#main").innerHTML = `<h2>Profile</h2><p class="lead">Used to fill in application forms and emails. Stays on this computer in <code>config.json</code>.</p>
  <div class="card"><h3>Contact details</h3><div class="grid">
    ${field("candidate.full_name", "Full name")}${field("candidate.email", "Email")}${field("candidate.phone", "Phone", { ph: "+972 50-000-0000" })}
    ${field("candidate.city", "City", { ph: "Tel Aviv, Israel" })}${field("candidate.linkedin", "LinkedIn URL")}${field("candidate.github", "GitHub URL")}
  </div></div>
  ${fieldCard()}
  <div class="card"><h3>Reports</h3><div class="grid">${field("report_language", "Language of the run reports", { ph: "English", hint: "Any language, e.g. English or Hebrew." })}</div></div>`;
};


// ---------- help with filling the settings ----------
// "Fill from my field" needs no AI; the other buttons ask the AI set up on the AI page. Everything shown is a
// suggestion: it reaches the settings only when the candidate clicks it, and is saved only with Save.
const SUG_LABELS = { target_roles: "Target roles", search_terms_en: "Search terms (English)", search_terms_local: "Search terms (local language)",
  "seniority.exclude_title_words": "Skip titles containing", "locations.preferred": "Preferred cities", extra_skills: "Skills to look for" };
const USUAL_QUESTIONS = ["notice_period", "salary_expectation", "authorized_to_work", "years_experience", "degree_status", "willing_to_relocate"];
const sug = { busy: "", error: "", lists: null, from: "", cover: null, sites: null };
const hasItem = (path, x) => (get(path) || []).some(y => String(y).trim().toLowerCase() === String(x).trim().toLowerCase());
const addItems = (path, items) => set(path, [...(get(path) || []), ...items.filter((x, i) => !hasItem(path, x) && items.indexOf(x) === i)]);
function fieldDefaults(fieldKey = get("field"), levelKey = get("experience_level")) {   // what the setup wizard fills in
  const f = FIELDS[fieldKey] || FIELDS.other; const lv = LEVELS[levelKey] || LEVELS.junior;
  const roles = f.titles.map(t => (lv.prefix ? lv.prefix + " " : "") + t);
  const junior = ["student", "entry", "junior"].includes(levelKey);
  return { target_roles: roles, search_terms_en: roles.map(r => r.toLowerCase()),
    "seniority.exclude_title_words": junior ? SENIOR_WORDS : levelKey === "mid" ? ["Principal", "Director", "Head", "VP"] : ["Intern", "Student", "Junior"] };
}
function aiHelp(kind, label) {   // the button when an AI is set up; otherwise where to set one up
  if (!(state.ai && state.ai.ready)) return `<span class="sub">For suggestions from your resume, <a href="#" data-go="ai">connect an AI</a>.</span>`;
  return `<button class="btn" data-help="${kind}" ${sug.busy ? "disabled" : ""}>${sug.busy === kind ? "Asking the AI…" : esc(label)}</button>`;
}
const sugError = () => sug.error ? `<div class="msg bad" style="margin-top:8px">${esc(sug.error)}</div>` : "";
function sugLists(forSkills = false) {   // the roles card and the skills card each show their own suggestions
  if (!sug.lists || ("extra_skills" in sug.lists) !== forSkills) return "";
  const rows = Object.entries(sug.lists).map(([path, items]) => {
    const fresh = items.filter(x => !hasItem(path, x));
    return fresh.length ? `<div class="sugrow"><span class="sub">${SUG_LABELS[path]}</span>${fresh.map(x => `<button class="chip-add" data-sugadd="${esc(path)}" data-item="${esc(x)}">+ ${esc(x)}</button>`).join("")}</div>` : "";
  }).join("");
  return `<div class="sugbox"><div class="sub"><b>${esc(sug.from)}</b></div>${rows
    ? `${rows}<div class="row" style="margin-top:10px"><button class="btn" data-sugall>Add all</button><button class="btn" data-sugclose>Done</button></div>
       <div class="hint">Suggestions to check. Click one to add it to its list. Nothing is saved until you press Save.</div>`
    : `<div class="sub" style="margin-top:6px">Nothing new: your lists already have all of these.</div><div class="row" style="margin-top:8px"><button class="btn" data-sugclose>Close</button></div>`}</div>`;
}
function sugSites() {
  if (!sug.sites) return "";
  const have = new Set((get("sources") || []).map(s => s.id));
  const fresh = sug.sites.filter(s => !have.has(s.id));
  return `<div class="sugbox">${fresh.length ? fresh.map(s => `<div class="sugrow"><button class="chip-add" data-siteadd="${esc(s.id)}">+ ${esc(s.name)}</button><span class="sub">${esc(s.domain)}${s.needs_signin ? " · needs sign-in" : ""} · ${esc(s.notes)}</span></div>`).join("")
      + `<div class="hint">The AI can be wrong about a site. Each one is added switched off: open it, check it, then switch it on.</div>`
    : `<span class="sub">Nothing new to add.</span>`}<div class="row" style="margin-top:8px"><button class="btn" data-sugclose>Done</button></div></div>`;
}
function sugCover() {
  if (!sug.cover) return "";
  return `<div class="sugbox"><div class="sub"><b>Draft for “${esc(sug.cover.lang)}”</b></div><pre class="prompt" style="white-space:pre-wrap">${esc(sug.cover.text)}</pre>
    ${sug.cover.warning ? `<div class="msg warn">${esc(sug.cover.warning)}</div>` : ""}
    <div class="row" style="margin-top:8px"><button class="btn primary" data-coveruse>Use it as the “${esc(sug.cover.lang)}” note</button><button class="btn" data-sugclose>Discard</button></div>
    <div class="hint">Read it first: it is sent in your name. It replaces the current “${esc(sug.cover.lang)}” text when you press Save.</div></div>`;
}
function missingUsualQuestions() {   // a usual question counts as there when any key is about the same thing
  const keys = Object.keys(get("screening_answers") || {}).filter(k => !k.startsWith("_"));
  return USUAL_QUESTIONS.filter(q => !keys.some(k => answerExample(k) === answerExample(q)));
}
document.addEventListener("click", async e => {
  const t = e.target.closest && e.target.closest("[data-help],[data-sugadd],[data-sugall],[data-sugclose],[data-siteadd],[data-coveruse]");
  if (!t || state.wizard) return;
  e.preventDefault();
  if (t.dataset.sugadd) addItems(t.dataset.sugadd, [t.dataset.item]);
  else if (t.dataset.sugall !== undefined) Object.entries(sug.lists || {}).forEach(([p, items]) => addItems(p, items));
  else if (t.dataset.sugclose !== undefined) { sug.lists = sug.cover = sug.sites = null; sug.error = ""; }
  else if (t.dataset.coveruse !== undefined) { set("cover_note", { ...(get("cover_note") || {}), [sug.cover.lang]: sug.cover.text }); sug.cover = null; }
  else if (t.dataset.siteadd) {
    const s = sug.sites.find(x => x.id === t.dataset.siteadd);
    if (s) set("sources", [...(get("sources") || []), { id: s.id, name: s.name, enabled: false, needs_signin: s.needs_signin,
      search: `${s.domain} search: {query}, {location}, newest first.`, apply: "The site's apply button or the company site.",
      notes: `Suggested by AI: ${s.notes} Check the site before switching it on.` }]);
  } else if (t.dataset.help === "field") { sug.lists = fieldDefaults(); sug.from = "The usual choices for your field and level"; sug.error = ""; }
  else if (t.dataset.help === "questions") { const a = { ...(get("screening_answers") || {}) }; missingUsualQuestions().forEach(q => a[q] = ""); set("screening_answers", a); }
  else {
    const kind = t.dataset.help; sug.busy = kind; sug.error = ""; render();
    try {
      const r = await api("/api/ai/suggest", { kind, country: get("country") || "", city: get("candidate.city") || "",
        field: (FIELDS[get("field")] || FIELDS.other).label, level: (LEVELS[get("experience_level")] || {}).label || "",
        roles: get("target_roles") || [], lang: ($("#coverLang") || {}).value || "en" });
      if (!r.ok) sug.error = r.error;
      else if (kind === "search" || kind === "skills") { sug.lists = r.lists; sug.from = r.used_resume ? "Suggested by the AI from your resume" : "Suggested by the AI (no resume could be read, so from your field only)"; }
      else if (kind === "cover") sug.cover = r;
      else if (kind === "sites") sug.sites = r.sites.map(s => ({ ...s, id: s.domain.replace(/[^a-z0-9]+/g, "-").slice(0, 40).replace(/^-|-$/g, "") })).filter(s => s.id);
    } catch (err) { sug.error = err.message; } finally { sug.busy = ""; }
  }
  render();
});

pages.search = () => {
  $("#main").innerHTML = `<h2>Job search</h2><p class="lead">What to look for and what to skip. One item per line. Why these settings: <a href="https://github.com/DorEydan/job-hunt-agent/blob/main/docs/JOB_SEARCH_GUIDE.md" target="_blank" rel="noopener noreferrer">job search guide</a>.</p>
  <div class="card"><h3>Roles and search terms</h3><div class="grid">
    ${field("target_roles", "Target roles", { type: "lines" })}
    ${field("search_terms_en", "Search terms (English)", { type: "lines" })}
    ${field("search_terms_local", "Search terms (local language)", { type: "lines", hint: "Optional. Same idea in the local language, e.g. Hebrew." })}
  </div>
  <div class="row" style="margin-top:12px"><span class="sub">Need help filling these?</span>
    <button class="btn" data-help="field">Fill from my field</button>${aiHelp("search", "Suggest from my resume (AI)")}</div>
  ${sugError()}${sugLists()}</div>
  <div class="card"><h3>Skills to look for</h3>
    <p class="sub" style="margin-top:-6px">${FIELD_SUPPORT[get("field")] ? `Scores already use the app's skill list for ${esc((FIELDS[get("field")] || FIELDS.other).label)}. Add tools, methods or certifications it may not know.` : "The app has no ready-made skill list for your profession, so this list is what scores compare postings with."} A skill here that is not on your resume shows up as “missing” when a posting asks for it.</p>
    ${field("extra_skills", "One skill per line", { type: "lines" })}
    <div class="row" style="margin-top:10px">${aiHelp("skills", "Build the list from my resume (AI)")}</div>
    ${sugLists(true)}</div>
  <div class="card"><h3>Seniority</h3><div class="grid">
    ${field("seniority.max_years_required", "Max years of experience a job may ask for", { type: "int" })}
    ${field("seniority.exclude_title_words", "Skip titles containing", { type: "lines" })}
    <div class="hint" style="align-self:center">Student positions are switched on or off under Job types.</div>
  </div></div>
  <div class="card"><h3>Job types</h3><div class="grid">
    <div>${JOB_TYPES.slice(0, 3).map(([k, l]) => field("job_types." + k, l, { type: "bool" })).join("")}</div>
    <div>${JOB_TYPES.slice(3).map(([k, l]) => field("job_types." + k, l, { type: "bool" })).join("")}</div>
  </div></div>
  <div class="card"><h3>Keywords and companies</h3><div class="grid">
    ${field("must_have_keywords", "Must mention at least one of", { type: "lines", hint: "Optional. Empty = no requirement. One per line, e.g. React." })}
    ${field("exclude_keywords", "Skip jobs that mention", { type: "lines", hint: "One per line, e.g. security clearance." })}
    ${field("exclude_companies", "Never apply to these companies", { type: "lines", hint: "E.g. your current employer." })}
  </div></div>
  <div class="card"><h3>Location</h3><div class="grid">
    ${field("search_location", "Search location", { ph: "Israel", hint: "Used in site searches ({location})." })}
    ${field("locations.preferred", "Preferred cities", { type: "lines" })}
    <div>${field("locations.accept_remote", "Remote jobs are OK", { type: "bool" })}${field("locations.accept_hybrid", "Hybrid jobs are OK", { type: "bool" })}${field("locations.accept_onsite", "Office-only (on-site) jobs are OK", { type: "bool" })}</div>
  </div></div>
  <div class="card"><h3>Limits</h3><div class="grid">
    ${field("search_window_days", "Look at postings from the last (days)", { type: "int", hint: "Match it to the longest gap between runs (see Schedule)." })}
    ${field("max_new_jobs_per_run", "Max new jobs per run", { type: "int" })}
    ${scoreField("min_match_score", "Minimum match score for the agent (10–100)", "Out of 100, like the scores in Find jobs. In steps of 10.", 6)}
  </div></div>`;
};

pages.resumes = () => {
  const variants = Object.keys(get("base_resumes") || {}).filter(k => !k.startsWith("_"));
  $("#main").innerHTML = `<h2>Resumes</h2><p class="lead">Your resume as a Word <code>.docx</code>. The agent only reorders the skills under the skills heading for each job, then exports a small PDF.</p>
  <div class="card"><h3>Need a new resume or a new design?</h3><p class="sub" style="margin:0">The <a href="#" data-go="builder">Resume builder</a> makes a clean one-page resume in a template that fits your field, from scratch or from your current one.</p></div>
  <div class="card"><h3>Resume versions</h3>
    <p class="sub" style="margin-top:-6px">One version is enough. Add more if you target different job types (e.g. <i>${variantExamples()[0]}</i> and <i>${variantExamples()[1]}</i>).</p>
    ${kvEditor("base_resumes", "Version name", "Path to the .docx file", { ph: "C:\\Users\\you\\Documents\\resume.docx" })}
    <div style="margin-top:12px">${field("_base_resumes_note", "Which jobs each version is for", { type: "text", hint: "The agent reads this to pick a version, e.g. “DevOps / Cloud jobs → devops. Developer jobs → fullstack.”" })}</div>
  </div>
  ${tailoringCard()}
  <div class="card"><h3>Format</h3><div class="grid">
    ${field("skills_heading", "Skills heading in your resume", { ph: "Technical Skills", hint: "Under it, one line per group: <code>Label: skill, skill, skill</code>" })}
    ${field("resume_output_name", "Name of the PDF that gets sent", { ph: "Jane Doe resume" })}
  </div></div>
  <div class="card"><h3>Check a version</h3>
    ${variants.length ? `<div class="row"><select id="variant" style="max-width:220px">${variants.map(v => `<option>${esc(v)}</option>`).join("")}</select>
      <button class="btn" id="readSkills">Read skills</button><button class="btn primary" id="testPdf">Test PDF export</button></div>
      <div id="resumeOut" class="msg"></div>` : `<p class="sub">Add a resume version above and save.</p>`}
  </div>`;
  const out = () => $("#resumeOut");
  $("#readSkills")?.addEventListener("click", async () => {
    if (dirty()) return (out().className = "msg warn", out().textContent = "Save your settings first.");
    out().className = "msg"; out().textContent = "Reading…";
    const r = await api("/api/resume/skills?variant=" + encodeURIComponent($("#variant").value));
    if (!r.ok) { out().className = "msg bad"; out().textContent = r.error; return; }
    out().innerHTML = `<ul class="skills">${Object.entries(r.skills).map(([k, v]) => `<li><b>${esc(k)}:</b> ${esc(v.join(", "))}</li>`).join("")}</ul><div class="sub">These are the lines the agent may reorder. Nothing else in the resume changes.</div>`;
  });
  $("#testPdf")?.addEventListener("click", async e => {
    if (dirty()) return (out().className = "msg warn", out().textContent = "Save your settings first.");
    const b = e.target; b.disabled = true; out().className = "msg"; out().textContent = "Exporting with Word… (10–30 seconds)";
    try {
      const v = $("#variant").value; const r = await api("/api/resume/test", { variant: v });
      if (!r.ok) { out().className = "msg bad"; out().textContent = r.error; return; }
      out().className = "msg " + (r.warning ? "warn" : "ok");
      out().innerHTML = `PDF ready: ${r.pdf_mb} MB. ${r.warning ? esc(r.warning) : "Small enough for any upload form."} <a href="/api/resume/preview.pdf?variant=${encodeURIComponent(v)}" target="_blank" rel="noopener">Open the PDF</a>`;
    } catch (err) { out().className = "msg bad"; out().textContent = err.message; } finally { b.disabled = false; }
  });
};

pages.answers = () => {
  $("#main").innerHTML = `<h2>Applying</h2><p class="lead">How the agent may apply, and what it answers on forms. It answers only from here; if an answer is missing, it asks you instead of guessing.</p>
  <div class="card"><h3>Allowed ways to apply</h3>
    ${APPLY_METHODS.map(([k, l]) => field("apply_methods." + k, l, { type: "bool" })).join("")}
    <div class="hint">Jobs that can only be applied to in a way you switched off are listed for you to apply yourself.</div>
  </div>
  ${reapplyCard()}
  ${autoSendCard()}
  <div class="card"><h3>Options</h3>
    ${field("cover_note_in_forms", "Paste the cover note into optional cover-letter fields", { type: "bool" })}
    ${field("notifications", "Notify me when a run finds jobs", { type: "bool" })}
  </div>
  <div class="card"><h3>Screening answers</h3>
    ${kvEditor("screening_answers", "Question", "Your answer", { ph: answerExample, readable: true, keyPh: "A new question, e.g. driving licence" })}
    ${missingUsualQuestions().length ? `<div class="row" style="margin-top:10px"><button class="btn" data-help="questions">Add the usual questions</button><span class="sub">${esc(missingUsualQuestions().map(questionLabel).join(", "))}</span></div>` : ""}
    <div class="hint">Forms ask these most often. The answers are facts about you, so only you fill them in. Empty = the agent will ask you.</div>
  </div>
  <div class="card"><h3>Cover notes</h3><p class="sub" style="margin-top:-6px">How to write them: <a href="https://github.com/DorEydan/job-hunt-agent/blob/main/docs/COVER_LETTER_GUIDE.md" target="_blank" rel="noopener noreferrer">cover letter guide</a>.</p>
    ${kvEditor("cover_note", "Language", "Text", { multiline: true })}
    <div class="row" style="margin-top:10px">${state.ai && state.ai.ready ? `<label for="coverLang" style="margin:0">Draft a note in</label><input type="text" id="coverLang" value="${esc(Object.keys(get("cover_note") || {}).find(k => !k.startsWith("_") && !String(get("cover_note")[k]).trim()) || "en")}" style="max-width:90px" aria-label="Language of the draft">` : ""}
      ${aiHelp("cover", "Draft from my resume (AI)")}</div>
    ${sugError()}${sugCover()}
    <div class="hint">Used as the email body. Placeholders: <code>{role}</code>, <code>{top_skills}</code>, <code>{phone}</code>, <code>{full_name}</code>. Language keys like <i>en</i>, <i>he</i>.</div>
  </div>`;
};

// pages.apps lives in pipeline.js

function md(text) {  // tiny, safe Markdown renderer for run reports (escapes first)
  const inline = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  const out = []; const ls = text.split("\n"); let i = 0;
  while (i < ls.length) {
    const l = ls[i];
    if (/^\|/.test(l)) { const t = []; while (i < ls.length && /^\|/.test(ls[i])) t.push(ls[i++]);
      const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = t.filter(r => !/^\|[\s:|-]+\|$/.test(r));
      out.push(`<div class="tablewrap"><table><thead><tr>${cells(body[0]).map(c => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${body.slice(1).map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`); continue; }
    if (/^\s*[-*] /.test(l)) { const it = []; while (i < ls.length && /^\s*[-*] /.test(ls[i])) it.push(ls[i++].replace(/^\s*[-*] /, ""));
      out.push(`<ul>${it.map(x => `<li>${inline(x)}</li>`).join("")}</ul>`); continue; }
    const h = l.match(/^(#{1,4}) (.*)/); if (h) { out.push(`<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`); i++; continue; }
    if (l.trim()) out.push(`<p>${inline(l)}</p>`); i++;
  }
  return out.join("");
}
pages.runs = async () => {
  const { runs } = await api("/api/runs");
  $("#main").innerHTML = `<h2>Run reports</h2><p class="lead">One report per run: what was found, what needs you, which sources failed.</p>
    ${runs.length ? `<div class="row" style="margin-bottom:12px"><select id="run" style="max-width:240px">${runs.map(r => `<option>${esc(r)}</option>`).join("")}</select></div><div class="card report" id="report"></div>`
      : `<div class="card empty">No runs yet. After the first run, its report shows up here.</div>`}`;
  const show = async n => { const r = await api("/api/runs/" + encodeURIComponent(n)); $("#report").innerHTML = md(r.text); };
  if (runs.length) { $("#run").addEventListener("change", e => show(e.target.value)); show(runs[0]); }
};

function scheduleInfo() {  // mirrors schedule_info() in server.py
  const sch = get("schedule") || {};
  const days = DAYS.map(d => d[0]).filter(d => (sch.days || []).includes(d));
  const ok = t => typeof t === "string" && /^([01]\d|2[0-3]):[0-5]\d$/.test(t);
  const one = ok(sch.time) ? sch.time : "09:00";
  let times = [...new Set((Array.isArray(sch.times) ? sch.times : []).filter(ok))].sort().slice(0, MAX_TIMES);
  if (!times.length) times = [one];
  const idx = days.map(d => DAYS.findIndex(x => x[0] === d));
  const gaps = idx.map((v, i) => ((idx[(i + 1) % idx.length] - v + 7) % 7) || 7);
  const byMinute = new Map();           // one cron line per minute value: "0 9,17 * * 0,2,4"
  times.forEach(t => { const [h, m] = t.split(":").map(Number); byMinute.set(m, [...(byMinute.get(m) || []), h]); });
  const crons = [...byMinute].map(([m, hours]) => `${m} ${hours.join(",")} * * ${idx.join(",")}`);
  return { days, time: times[0], times, cron: crons[0], crons, maxGap: gaps.length ? Math.max(...gaps) : 0 };
}
const MAX_TIMES = 6;
function setRunTimes(list) {
  const t = [...new Set(list.filter(x => /^([01]\d|2[0-3]):[0-5]\d$/.test(x)))].sort().slice(0, MAX_TIMES);
  if (t.length) set("schedule", { ...(get("schedule") || {}), times: t, time: t[0] });
}

function cronWords(info) {
  return info.crons.length === 1 ? `cron "${info.crons[0]}"`
    : "each of these cron lines (one task per line if your tool takes only one): " + info.crons.map(c => `"${c}"`).join(", ");
}
pages.automate = async () => {
  const s = await api("/api/schedule");
  const draw = () => {
    const info = scheduleInfo(); const sch = get("schedule") || {};
    const names = info.days.map(d => DAYS.find(x => x[0] === d)[1]).join(", ");
    const win = get("search_window_days");
    $("#schedOut").innerHTML = info.days.length ? `
      <p class="sub">Runs <b>${esc(names)}</b> at <b>${esc(info.times.join(", "))}</b>${info.days.length * info.times.length > 1 ? ` (${info.days.length * info.times.length} runs a week)` : " (once a week)"} · cron ${info.crons.map(c => `<code>${esc(c)}</code>`).join(" and ")}
      ${win < info.maxGap ? `<br><span class="msg warn">The longest gap between runs is ${info.maxGap} days, but searches look back only ${win}. <a href="#" id="fixWin">Set it to ${info.maxGap}</a></span>` : ""}</p>
      <p class="sub" style="margin-top:14px">New schedule: paste in your agent tool (Claude Code, Codex, Gemini CLI…)</p>
      <pre class="prompt" id="sched">Create a scheduled task named "job-hunt-agent" that runs at ${esc(cronWords(info))} with this prompt: ${esc(s.prompt)}</pre>
      <button class="btn" data-copy="sched">Copy</button>
      <p class="sub" style="margin-top:14px">Already scheduled? Paste this to change it</p>
      <pre class="prompt" id="resched">Update the scheduled task "job-hunt-agent" to run at ${esc(cronWords(info))}.</pre>
      <button class="btn" data-copy="resched">Copy</button>`
      : `<p class="msg warn">Pick at least one day.</p>`;
    $("#fixWin")?.addEventListener("click", e => { e.preventDefault(); set("search_window_days", info.maxGap); draw(); });
  };
  const sch = get("schedule") || {};
  $("#main").innerHTML = `<h2>Schedule</h2><p class="lead">The automatic agent runs in an agent tool that follows <code>AGENTS.md</code> (Claude Code, OpenAI Codex, Gemini CLI, Cursor…). ${autoSendOn() ? `Automatic sending is on (see <a href="#" data-go="answers">Applying</a>); everything else waits for your approval.` : "Sending always waits for your approval."} No agent tool? Use <a href="#" data-go="manual">Apply by hand</a>.</p>
  <div class="card"><h3>When to search</h3>
    <div class="row" id="dayPick">${DAYS.map(([k, l]) => `<label class="daychip"><input type="checkbox" value="${k}" ${(sch.days || []).includes(k) ? "checked" : ""}> ${l}</label>`).join("")}</div>
    <div class="row" style="margin-top:12px"><label style="margin:0">Times</label><span class="row" id="timeList" style="gap:8px"></span>
      <span class="sub">Several a day:</span>
      <button class="btn" data-tpreset="09:00">Once</button><button class="btn" data-tpreset="09:00,17:00">Morning and evening</button><button class="btn" data-tpreset="08:00,12:00,16:00,20:00">Every 4 hours</button></div>
    <div class="row" style="margin-top:12px"><span class="sub">Days:</span>
      <button class="btn" data-preset="mon">Once a week</button>
      <button class="btn" data-preset="sun,tue,thu">3× a week</button><button class="btn" data-preset="mon,thu">2× a week</button>
      <button class="btn" data-preset="sun,mon,tue,wed,thu">Workdays (Sun–Thu)</button><button class="btn" data-preset="mon,tue,wed,thu,fri">Workdays (Mon–Fri)</button>
      <button class="btn" data-preset="sun,mon,tue,wed,thu,fri,sat">Daily</button></div>
    <div id="schedOut" style="margin-top:12px"></div>
  </div>
  <div class="card"><h3>Try one run now</h3><p class="sub">Open your agent tool in this folder and paste:</p>
    <pre class="prompt" id="prompt">${esc(s.prompt)}</pre><button class="btn" data-copy="prompt">Copy</button></div>
  <div class="card"><h3>Before each run</h3><ol class="steps">
    <li><b>Computer on</b> and the Claude app open at the scheduled time.</li>
    <li><b>Chrome open</b> with the Claude in Chrome extension connected, for sites marked "sign-in" (LinkedIn, Glassdoor, job boards, Gmail).</li>
    <li><b>Signed in</b> to those sites in that Chrome. The agent never types passwords.</li>
    <li>When a run finishes you get the list of jobs. Reply e.g. <i>send 1,3,5</i> or <i>send all</i>.</li></ol></div>`;
  const setDays = days => { set("schedule", { ...(get("schedule") || {}), days }); };
  $("#dayPick").addEventListener("change", () => { setDays([...$("#dayPick").querySelectorAll("input:checked")].map(i => i.value)); draw(); });
  const drawTimes = () => {
    const t = scheduleInfo().times;
    $("#timeList").innerHTML = t.map((x, i) => `<span class="row" style="gap:2px"><input type="time" data-ti="${i}" value="${esc(x)}" aria-label="Run time ${i + 1}" style="max-width:130px">${t.length > 1 ? `<button class="icon-btn" data-tdel="${i}" title="Remove this time">×</button>` : ""}</span>`).join("")
      + (t.length < MAX_TIMES ? `<button class="btn" id="addTime">+ Add a time</button>` : "");
  };
  drawTimes();
  $("#timeList").addEventListener("change", e => {
    if (e.target.dataset.ti === undefined) return;
    const t = [...scheduleInfo().times]; t[+e.target.dataset.ti] = e.target.value; setRunTimes(t); drawTimes(); draw();
  });
  $("#timeList").addEventListener("click", e => {
    const t = [...scheduleInfo().times];
    if (e.target.closest("#addTime")) {          // the next free hour after the last run time
      let h = (+t[t.length - 1].slice(0, 2) + 4) % 24; const mm = t[t.length - 1].slice(2);
      while (t.includes(String(h).padStart(2, "0") + mm)) h = (h + 1) % 24;
      t.push(String(h).padStart(2, "0") + mm);
    } else if (e.target.closest("[data-tdel]")) t.splice(+e.target.closest("[data-tdel]").dataset.tdel, 1);
    else return;
    setRunTimes(t); drawTimes(); draw();
  });
  $("#main").querySelectorAll("[data-tpreset]").forEach(b => b.addEventListener("click", () => {
    setRunTimes(b.dataset.tpreset.split(",")); drawTimes(); draw();
  }));
  $("#main").querySelectorAll("[data-preset]").forEach(b => b.addEventListener("click", () => {
    const days = b.dataset.preset.split(","); setDays(days);
    $("#dayPick").querySelectorAll("input").forEach(i => i.checked = days.includes(i.value)); draw();
  }));
  draw();
};

pages.sources = () => {
  const list = get("sources") || [];
  const have = new Set(list.map(s => s.id));
  const on = list.filter(s => s.enabled).length;
  $("#main").innerHTML = `<h2>Sites</h2><p class="lead">Where the agent searches, in this order. Switch sites on or off, edit how each is searched, or add new ones. ${on} of ${list.length} on.</p>
  <div class="card"><div class="row">
    <select id="preset" style="max-width:300px"><option value="">Add a ready-made site…</option>
      ${PRESETS.filter(p => !have.has(p.id)).map(p => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select>
    <button class="btn" id="addPreset">Add</button><button class="btn" id="addCustom">+ Custom site</button>
    ${aiHelp("sites", `Suggest sites for ${get("country") || "my country"} (AI)`)}
  </div>${sugError()}${sugSites()}
  <div class="hint" style="margin-top:8px">In search links, <code>{query}</code> is a search term, <code>{location}</code> your search location, <code>{days}</code> the look-back window (<code>{seconds}</code> in seconds).</div></div>
  <div class="card"><h3>Find more sites</h3>
    ${field("find_sites.enabled", "Let the agent look for more job sites by itself", { type: "bool" })}
    <div class="hint" style="margin:-2px 0 10px">It searches the web for job boards that fit your field, roles and country and are not in this list, opens each one to check it is a real site with current postings, and adds up to 3 at a time here, marked <i>found by the agent</i>. It never signs up anywhere and never pays.</div>
    <div class="grid">
      ${field("find_sites.every_days", "Look again every (days)", { type: "int" })}
      <div style="align-self:end">${field("find_sites.switch_on", "Switch new sites on right away", { type: "bool" })}</div>
    </div>
    <div class="hint">Off: new sites wait here switched off until you switch them on. On: public sites are searched from the next run; sites that need your sign-in still wait for you.${(get("find_sites") || {}).last_checked ? ` Last looked: ${esc(get("find_sites").last_checked)}.` : ""}</div>
  </div>
  <div id="srcList">${list.map((s, i) => `
    <div class="card src ${s.enabled ? "" : "off"}" data-i="${i}">
      <div class="row">
        <label class="switch" title="On / off"><input type="checkbox" data-sf="enabled" ${s.enabled ? "checked" : ""}><span></span></label>
        <b style="flex:1;min-width:140px">${esc(s.name)}</b>
        ${s.found ? `<span class="pill" title="Added by the agent on ${esc(s.found)}">found by the agent</span>` : ""}
        ${s.needs_signin ? `<span class="pill">sign-in</span>` : `<span class="pill">public</span>`}
        <button class="icon-btn mv" data-mv="-1" title="Move up" ${i === 0 ? "disabled" : ""}>↑</button>
        <button class="icon-btn mv" data-mv="1" title="Move down" ${i === list.length - 1 ? "disabled" : ""}>↓</button>
        <button class="btn" data-edit>${state.openSrc === s.id ? "Close" : "Edit"}</button>
        <button class="icon-btn" data-del title="Remove">×</button>
      </div>
      ${state.openSrc === s.id ? `<div class="grid" style="margin-top:12px">
        <div><label>Name</label><input type="text" data-sf="name" value="${esc(s.name)}"></div>
        <div><label>Id</label><input type="text" data-sf="id" value="${esc(s.id)}"><div class="hint">Lowercase letters, digits, -.</div></div>
        <div style="grid-column:1/-1"><label>How to search (link or instructions)</label><textarea data-sf="search" style="min-height:70px">${esc(s.search)}</textarea></div>
        <div><label>How to apply</label><textarea data-sf="apply" style="min-height:70px">${esc(s.apply)}</textarea></div>
        <div><label>Notes for the agent</label><textarea data-sf="notes" style="min-height:70px">${esc(s.notes)}</textarea></div>
        <div><label class="check"><input type="checkbox" data-sf="needs_signin" ${s.needs_signin ? "checked" : ""}> Needs my sign-in (opened in my Chrome)</label></div>
      </div>` : `<div class="sub" style="margin-top:6px;overflow-wrap:anywhere">${esc(s.search)}</div>`}
    </div>`).join("") || `<div class="card empty">No sites yet. Add one above.</div>`}</div>`;

  const save = arr => set("sources", arr);
  const copy = () => (get("sources") || []).map(x => ({ ...x }));
  $("#addPreset").addEventListener("click", () => {
    const p = PRESETS.find(x => x.id === $("#preset").value); if (!p) return;
    save([...copy(), { ...p, enabled: true }]); state.openSrc = p.id; render();
  });
  $("#addCustom").addEventListener("click", () => {
    let id = "custom", n = 1; const ids = new Set(copy().map(x => x.id)); while (ids.has(id)) id = "custom-" + ++n;
    save([...copy(), { id, name: "New site", enabled: true, needs_signin: false, search: "https://", apply: "", notes: "" }]);
    state.openSrc = id; render();
  });
  $("#srcList").addEventListener("click", e => {
    const card = e.target.closest("[data-i]"); if (!card) return; const i = +card.dataset.i; const arr = copy();
    if (e.target.closest("[data-del]")) { if (confirm(`Remove ${arr[i].name}?`)) { arr.splice(i, 1); save(arr); render(); } }
    else if (e.target.closest("[data-mv]")) { const j = i + +e.target.closest("[data-mv]").dataset.mv; [arr[i], arr[j]] = [arr[j], arr[i]]; save(arr); render(); }
    else if (e.target.closest("[data-edit]")) { state.openSrc = state.openSrc === arr[i].id ? null : arr[i].id; render(); }
  });
  const onField = e => {
    const el = e.target.closest("[data-sf]"); if (!el) return;
    const card = el.closest("[data-i]"); const i = +card.dataset.i; const arr = copy(); const k = el.dataset.sf;
    arr[i][k] = el.type === "checkbox" ? el.checked : el.value;
    if (k === "id") state.openSrc = el.value;
    save(arr);
    if (k === "enabled") card.classList.toggle("off", !el.checked);
  };
  $("#srcList").addEventListener("input", onField);
  $("#srcList").addEventListener("change", e => { onField(e); if (e.target.dataset.sf === "enabled" || e.target.dataset.sf === "needs_signin") render(); });
};

document.addEventListener("click", async e => {
  const b = e.target.closest && e.target.closest("[data-copy]"); if (!b) return;
  try { await navigator.clipboard.writeText($("#" + b.dataset.copy).textContent); toast("Copied"); } catch (err) { toast("Select the text and copy it"); }
});

// ---------- save / load ----------
// The server names a setting by its key in config.json; the page shows the name the person sees on screen.
const SETTING_NAMES = { search_window_days: "Look at postings from the last (days), on Job search", min_match_score: "Minimum match score, on Job search",
  max_new_jobs_per_run: "Max new jobs per run, on Job search", "seniority.max_years_required": "Max years of experience, on Job search",
  dedup_days: "Don't apply to the same job again for (days), on Applying", pending_days: "Offer jobs again after (days), on Applying",
  "locations.max_commute_km": "Commute distance, on Job search", schedule: "Schedule", find_sites: "Find more sites, on Sites",
  auto_send: "Sending without asking, on Applying", extra_skills: "Skills to look for, on Job search", resume_tailoring: "Tailoring per job, on Resumes",
  ghost_jobs: "Re-applying and ghost jobs, on Applying", target_roles: "Target roles, on Job search", cover_note: "Cover notes, on Applying",
  screening_answers: "Screening answers, on Applying", feeds: "Job feeds", inbox: "What the inbox keeps, on Companies and feeds" };
function showSaveProblems(list) {
  const nice = p => { const m = /^([a-z_.]+): (.*)$/s.exec(p); return m && SETTING_NAMES[m[1]] ? `<b>${esc(SETTING_NAMES[m[1]])}</b>: ${esc(m[2])}` : esc(p); };
  $("#saveErr").innerHTML = `<b>Not saved yet.</b> Fix ${list.length === 1 ? "this" : "these"} and press Save again:<ul>${list.map(p => `<li>${nice(p)}</li>`).join("")}</ul><button class="btn" id="saveErrClose">Close</button>`;
  $("#saveErr").hidden = false;
}
document.addEventListener("click", e => { if (e.target.id === "saveErrClose") $("#saveErr").hidden = true; });
$("#save").addEventListener("click", async () => {
  try {
    const r = await api("/api/config", { config: state.cfg });
    if (r.problems) return showSaveProblems(r.problems);
    $("#saveErr").hidden = true;
    state.saved = JSON.stringify(state.cfg); state.exists = true; updateSavebar(); toast("Settings saved");
    if (state.tab === "home") render();
  } catch (err) { alert(err.message); }
});
$("#discard").addEventListener("click", () => { $("#saveErr").hidden = true; state.cfg = JSON.parse(state.saved); updateSavebar(); render(); });
window.addEventListener("hashchange", () => {
  const t = location.hash.slice(1); if (t !== state.tab && TABS.some(x => x[0] === t)) go(t);
});
window.addEventListener("beforeunload", e => { if (dirty()) { e.preventDefault(); e.returnValue = ""; } });

async function render() {
  renderNav(); updateSavebar();
  try { await pages[state.wizard ? "setup" : state.tab](); } catch (err) {
    $("#main").innerHTML = `<div class="card"><p class="msg bad" style="margin:0 0 10px">${esc(err.message)}</p><button class="btn" id="retryPage">Try again</button></div>`;
    $("#retryPage").addEventListener("click", render);
  }
}
(async () => {
  const d = await api("/api/config");
  state.cfg = d.config; state.saved = JSON.stringify(d.config); state.exists = d.exists; state.folder = d.folder;
  $("#folder").textContent = d.folder.split(/[\\/]/).pop();
  $("#folder").title = d.folder;
  try { const a = await api("/api/applications"); state.apps = a.rows; state.statuses = a.statuses; } catch (e) {}
  try { const t = localStorage.getItem("tab"); if (t && TABS.some(x => x[0] === t)) state.tab = t; } catch (e) {}
  const hashTab = location.hash.slice(1);
  if (TABS.some(x => x[0] === hashTab)) state.tab = hashTab;
  else if (!d.exists) state.tab = "home";
  if (!d.exists || d.config.setup_complete === false) { startSetup(); return; }
  updateSavebar(); render();
})();
