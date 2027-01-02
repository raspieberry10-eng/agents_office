// ---------- helpers ----------
const $ = id => document.getElementById(id);
const esc = t => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;");
const md = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");                 // **bold** only
const lines = t => String(t).split(/\n+/).map(s => s.trim()).filter(Boolean);
const bullets = t => `<ul>${lines(t).map((l, i) =>
  `<li style="animation-delay:${i * 100}ms">${md(l.replace(/^([-•]|\*(?!\*))\s*/, ""))}</li>`).join("")}</ul>`;
const thinking = '<span class="dots"><i></i><i></i><i></i></span>';

let DEPARTMENTS = {};          // filled from /api/config
let SPECIALISTS = [];          // [{id, name, head, job}], in working order
let HEADS = {};                // head -> full role
let PICKED = null;             // the specialists working in the run on screen (null = all of them)
const team = head => SPECIALISTS.filter(s => s.head === head && (!PICKED || PICKED.includes(s.id)));
const active = () => Object.keys(DEPARTMENTS).filter(k => team(k).length);   // departments with work
const lineState = {};          // node id -> "", "on", "back", "ok"

// ---------- runs are kept in this browser: the screen survives a refresh, and History can open a past run ----------
const KEPT = "office-runs", NOW = "office-now", MOST = 15;
let kept = null;                 // the run on screen: {at, goal, events, done: {tool: the result of an approved job}}
function keptRuns() {
  try { return JSON.parse(localStorage.getItem(KEPT)) || []; } catch { return []; }
}
function keep(run = kept) {
  if (!run) return;
  let all = keptRuns();
  const at = all.findIndex(r => r.at === run.at);
  if (at < 0) all.unshift(run); else all[at] = run;
  all = all.slice(0, MOST);
  while (all.length) {           // the browser's space is limited: the oldest run goes first
    try { localStorage.setItem(KEPT, JSON.stringify(all)); if (kept) localStorage.setItem(NOW, kept.at); return; }
    catch { all.pop(); }
  }
}
// the database keeps a copy too, so a run can be opened on another computer
function share(run) {
  if (!run || !run.events.length) return;
  let body = JSON.stringify(run);
  if (body.length > 900000) body = body.replace(/<pre>[\s\S]*?<\/pre>/g, "<pre></pre>");  // the code written is the big part
  fetch("/api/screen", { method: "POST", body }).catch(() => { /* this browser still has it */ });
}
async function openRun(at) {
  if (!keptRuns().some(r => r.at === at)) {
    const res = await fetch("/api/screen?at=" + at);
    if (!res.ok) return alert("This page could not be loaded. Please try again.");
    kept = await res.json();
    keep();
  }
  restore(at);
}
// the one screen the earlier version kept: it gets the time of its run from History, then it is an ordinary saved run
function adopt(runs) {
  try {
    const old = JSON.parse(localStorage.getItem("office-screen"));
    const run = old && old.events.length && runs.find(r => r.goal === old.goal);
    if (!run) return;
    keep({ ...old, at: Date.parse(run.created) });
    localStorage.removeItem("office-screen");
  } catch { /* nothing usable was kept */ }
}
function forget() {
  kept = null;
  try { [KEPT, NOW, "office-screen"].forEach(k => localStorage.removeItem(k)); } catch { /* nothing was kept */ }
}
// the kept copy of a run listed in History: the same goal, started at about the same time
const savedFor = (run, list) => list.find(k => k.goal.slice(0, 300) === run.goal.slice(0, 300)
  && Math.abs(k.at - Date.parse(run.created)) < 120000);

// ---------- org chart ----------
function setStatus(id, cls, html) {
  const n = $("n-" + id);
  n.classList.remove("think", "done");
  if (cls) n.classList.add(cls);
  if (cls) n.classList.remove("wait");         // it's this agent's turn: show it
  n.querySelector(".st").innerHTML = html;
}

function drawLines() {
  const svg = $("svg"), box = $("chart").getBoundingClientRect();
  svg.innerHTML = "";
  const point = (id, top) => {
    const r = $("n-" + id).getBoundingClientRect();
    return [r.left + r.width / 2 - box.left, (top ? r.top : r.bottom) - box.top];
  };
  const link = (from, to) => {
    if ($("n-" + to).classList.contains("wait")) return;
    const [x1, y1] = point(from, false), [x2, y2] = point(to, true), m = (y1 + y2) / 2;
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", `M${x1},${y1} C${x1},${m} ${x2},${m} ${x2},${y2}`);
    p.setAttribute("class", "ln " + (lineState[to] || ""));
    svg.append(p);
  };
  link("OWNER", "CEO");
  Object.keys(DEPARTMENTS).forEach(k => {
    link("CEO", k);
    team(k).reduce((above, s) => (link(above, s.id), s.id), k);   // head -> 1st -> 2nd ...
  });
}
const setLine = (id, cls) => { lineState[id] = cls; drawLines(); };

// only the Owner and CEO are on screen until work reaches the others
const hideTeam = () => [...Object.keys(DEPARTMENTS), ...SPECIALISTS.map(s => s.id)]
  .forEach(id => $("n-" + id).classList.add("wait"));

// ---------- results ----------
function showTab(k) {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("on", t.dataset.k === k));
  document.querySelectorAll(".panel").forEach(p => p.hidden = p.id !== "c-" + k);
}

function reportHtml(text) {
  return lines(text).map((l, i) => {
    const s = l.replace(/^([-•]|\*(?!\*))\s*/, "");
    const m = s.match(/^\*\*(.+?)\*\*:?\s*(.*)$/);
    const [label, body] = m ? [m[1].replace(/:$/, ""), m[2]] : ["", s];
    const wide = !(label in DEPARTMENTS);
    return `<div class="tile${wide ? " wide" : ""}${label === "Summary" ? " sum" : ""}" style="animation-delay:${i * 120}ms">
      ${label ? `<b>${esc(label)}</b>` : ""}<p>${md(body)}</p></div>`;
  }).join("");
}

// ---------- one run: the server's LangChain chain does the work, we show its events ----------
async function readEvents(goal, onEvent) {   // goal: {objective, agents, research}
  const res = await fetch("/api/run", { method: "POST", body: JSON.stringify(goal) });
  if (res.status === 401) return location.replace("/login");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const parts = (buffer + value).split("\n");
    buffer = parts.pop();                       // keep the unfinished line
    parts.forEach(p => onEvent(JSON.parse(p)));
  }
}

function showTasks(tasks) {
  active().forEach(k => {
    $("tabs").insertAdjacentHTML("beforeend",
      `<button class="tab" data-k="${k}"><b>${k}</b><small>${DEPARTMENTS[k]}</small><i></i></button>`);
    $("grid").insertAdjacentHTML("beforeend", `
      <section class="card panel" id="c-${k}">
        <p class="muted">Responsibility: ${esc(HEADS[k])}. Gives work to the specialists and reports to the CEO.</p>
        <div class="tag">Task from CEO</div><div class="task">${md(tasks[k])}</div>
        <div class="answer"><div class="tag g">${k} answer</div>
          <div class="ans"><div class="sk" style="width:80%"></div><div class="sk" style="width:55%"></div></div></div>
        <div class="chat" data-head="${k}"><div class="log"></div>
          <input maxlength="400" placeholder="Ask the ${k} a follow-up question"><button data-act="ask">Ask</button></div>
        <div class="hint">Specialist notes (click a name to open)</div>
        
        <div class="team">${team(k).map(s => `<details class="note" id="t-${s.id}"><summary>${s.name}<small>Responsibility: ${esc(s.job)}</small><small>Delivers: ${esc(s.work)}</small></summary>
          <div class="wait">Waiting for this agent&hellip;</div></details>`).join("")}</div>
      </section>`);
  });
  document.querySelectorAll(".tab").forEach(t => t.onclick = () => showTab(t.dataset.k));
  showTab(active()[0]);
}

let current = {};                // the run on screen: {run_id, goal, report}

function onExtra(e) {                // reviews, messages between departments, approvals
  if (e.type === "run") {
    current = { run_id: e.run_id, goal: $("obj").value.trim() };
    PICKED = e.agents || null;
  }
  if (e.type === "review") {
    $("t-" + e.target).insertAdjacentHTML("afterbegin", `<span class="flag">Sent back by ${e.head}: ${esc(e.note)}</span>`);
    setStatus(e.target, "think", "Revising");
  }
  if (e.type === "reviewed") {
    setStatus(e.target, "done", "Revised");
    const flag = $("t-" + e.target).querySelector(".flag");
    flag.textContent = flag.textContent.replace("Sent back", "Revised after review");
  }
  if (e.type === "edit") showEdit(e.id, e.text);
  if (e.type === "chat") document.querySelector(`.chat[data-head="${e.head}"] .log`).insertAdjacentHTML("beforeend",
    `<div class="msg"><b>You:</b> ${esc(e.question)}<div class="reply"><b>${e.head}:</b>${bullets(e.answer)}</div></div>`);
  if (e.type === "message") {
    if (!$("talk").innerHTML) $("talk").innerHTML = '<div class="card"><h3>Messages between departments</h3></div>';
    $("talk").firstChild.insertAdjacentHTML("beforeend",
      `<div class="msg"><b>${e.from} &rarr; ${e.to}:</b> ${md(e.question)}<div class="reply">${bullets(e.reply)}</div></div>`);
  }
  if (e.type === "marketing") showMarketing(e);
  if (e.type === "approvals") { current.team = e.team; showApprovals(e.items); }
}

function showMarketing(e) {
  const plan = e.plan;
  const list = rows => `<ul>${rows.map(r => `<li>${esc(r)}</li>`).join("")}</ul>`;
  const table = rows => `<div class="scroll"><table><tr><th>Who</th><th>Offer</th><th>Strength</th><th>Weakness</th></tr>
    ${rows.map(r => `<tr><td><b>${esc(r.name)}</b></td><td>${esc(r.offer)}</td><td>${esc(r.strength)}</td><td>${esc(r.weakness)}</td></tr>`).join("")}</table></div>`;
  const boxes = parts => `<div class="swot">${parts.map(p => `<div><b>${esc(p.title)}</b>${list(p.points)}</div>`).join("")}</div>`;
  const body = !plan ? '<p class="muted">The marketing plan could not be written: the AI models did not answer in time.</p>'
    : Object.entries(e.parts).filter(([key]) => plan[key] && plan[key].length).map(([key, title], i) =>
        `<h4>${i + 1}. ${esc(title)}</h4>` + (key === "comparison" ? table(plan[key]) : key === "swot" ? boxes(plan[key])
          : typeof plan[key] === "string" ? `<p>${esc(plan[key])}</p>` : list(plan[key]))).join("")
      + (e.sources && e.sources.length ? `<p class="muted">Sources: ${esc(e.sources.join(", "))}</p>` : "");
  const note = $("t-MPLAN");                  // the plan is the note of the marketing team's seventh agent
  if (!note) return;
  const title = note.querySelector("summary").outerHTML;
  note.classList.add("plan");
  note.innerHTML = title + body + '<button class="edit" data-act="md" data-id="MPLAN">Download .md</button>';
}

function showApprovals(items) {
  $("approvals").innerHTML = `<div class="card"><h3>Waiting for your approval</h3>
    <p class="muted">Nothing is created until you approve it.</p>
    <div class="change"><textarea id="details" maxlength="2000" placeholder="Optional: add your own details for this project, e.g. ${hint(current.goal)[1]}"></textarea></div>
    ${items.map(a => `<div class="act" data-tool="${a.tool}"><div><b>${a.title}</b><small>${a.agent} &middot; ${a.file}</small></div>
      <div class="btns"><button class="yes">Approve</button><button class="no">Reject</button></div><div class="out"></div></div>`).join("")}</div>`;
  document.querySelectorAll(".act").forEach(el => {
    el.querySelector(".yes").onclick = () => decide(el, "approve");
    el.querySelector(".no").onclick = () => decide(el, "reject");
  });
}

// the approved work arrives as one JSON line per step; show each at once, return the final result
async function approveWithLog(body, out, url = "/api/approve") {
  const res = await fetch(url, { method: "POST", body: JSON.stringify(body) });
  if (res.status === 401) return location.replace("/login");
  out.innerHTML = `<ol class="joblog"></ol><div class="busy">Working ${thinking} <span></span></div>`;
  const log = out.querySelector(".joblog"), started = Date.now();
  const timer = setInterval(() => out.querySelector(".busy span") && (out.querySelector(".busy span").textContent =
    Math.round((Date.now() - started) / 1000) + "s"), 1000);
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "", result;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const parts = (buffer + value).split("\n");
      buffer = parts.pop();
      for (const line of parts) {
        const event = JSON.parse(line);
        if (event.result) { result = event.result; continue; }
        log.insertAdjacentHTML("beforeend", `<li><time>${new Date().toLocaleTimeString()}</time> ${esc(event.log)}
          ${event.code ? `<details><summary>See what was written</summary><pre>${esc(event.code)}</pre></details>` : ""}</li>`);
      }
    }
  } catch (e) {
    result = undefined;  // the connection broke or the reply was not from the office
  } finally {
    clearInterval(timer);
    out.querySelector(".busy").remove();
  }
  return result || { error: "the server stopped the job before it finished (time limit). Run it on your laptop." };
}

// examples in the two text boxes that fit the project: [words in the goal, details to add, a change to ask for]
const HINTS = [
  [/dent/i, "services: check-up, cleaning, filling, braces", "add a line on the home page: we treat children too"],
  [/physio/i, "services: back pain, sports injury, home visits", "add a line on the home page: home visits are available"],
  [/\beye|optic/i, "services: eye test, glasses, contact lenses", "add contact lenses to the services"],
  [/pharma|medicine/i, "what you sell: medicines, baby care, first aid", "add a line on the home page: home delivery is available"],
  [/\blab|diagnos/i, "tests: blood test, X-ray, ultrasound", "add home sample collection to the services"],
  [/\bpet|\bvet/i, "services: vaccination, grooming, check-up", "add pet grooming to the services"],
  [/clinic|hospital|medical|doctor|health|nurs/i, "departments: general physician, skin, child care", "add a line on the home page: new patients are welcome"],
  [/salon|beauty|spa\b/i, "services: haircut, facial, bridal makeup", "add bridal packages to the services"],
  [/restaurant|cafe|food|bakery|cake/i, "menu: biryani, burgers, desserts; family seating", "add a line on the home page: family seating is available"],
  [/gym|fitness|yoga/i, "classes: weight training, yoga, cardio", "add a yoga class to the services"],
  [/\bcar\b|rental|workshop|auto/i, "cars or services: sedan, SUV, airport pickup", "add a line on the home page: airport pickup is available"],
  [/hotel|room|resort/i, "rooms: single, double, family; breakfast", "add a line on the home page: breakfast is included"],
  [/school|college|universit|academy|course/i, "courses: English, computer, mathematics", "add evening classes to the services"],
  [/estate|property/i, "property types: flats, houses, plots", "add a line on the home page: free property visit"],
  [/shop|store|grocery|mart/i, "what you sell: rice, flour, cooking oil, eggs", "add a line on the home page: free delivery nearby"],
];
const hint = goal => HINTS.find(([words]) => words.test(goal || "")) ||
  [null, "your services, one after another, and anything special about your business", "add a short welcome line on the home page"];

// "change this website": say what you want, the Developer agent edits the code and deploys it again
function changeBox(slug, parent, goal) {
  const box = parent.appendChild(document.createElement("div"));
  box.className = "change";
  box.innerHTML = `<textarea placeholder="Change this website, e.g. ${hint(goal)[2]}"></textarea>
    <button>Change and deploy</button> <button class="undo">Undo last change</button><div></div>`;
  const [button, undo] = box.querySelectorAll("button"), out = box.querySelector("div");
  const work = async (url, instruction) => {
    button.disabled = undo.disabled = true;
    out.innerHTML = "Working " + thinking;
    const res = await approveWithLog({ slug, instruction }, out, url);
    out.insertAdjacentHTML("beforeend", res.error ? `<p class="muted">Error: ${esc(res.error)}</p>`
      : `<p>Done (${esc(res.changed.join(", "))}): <a href="${esc(res.link)}" target="_blank" rel="noopener">${esc(res.link)}</a></p>`);
    button.disabled = undo.disabled = false;
  };
  button.onclick = () => {
    const instruction = box.querySelector("textarea").value.trim();
    if (instruction) work("/api/edit", instruction);
  };
  undo.onclick = () => { if (confirm("Undo the last change and deploy again?")) work("/api/undo"); };
}

function showResult(out, res, steps) {
  if (res.status === "REJECTED") { out.textContent = "Rejected. Nothing was created."; return; }
  const link = u => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`;
  const notes = res.notes && res.notes.length ? `<p class="muted">${res.notes.map(esc).join("<br>")}</p>` : "";
  if (res.folder) {   // a project: links only
    out.innerHTML = `${steps}
      ${res.link ? `<p>Website: ${link(res.link)}</p>` : ""}
      ${res.link && res.shop ? `<p>Shop: ${link(res.link + "/#/shop")}</p>` : ""}
      ${res.link && res.app ? `<p>App: ${link(res.link + "/#/book")}</p>` : ""}
      ${res.link && (res.shop || res.app) ? `<p>Admin page: ${link(res.link + "/#/admin")}</p>` : ""}
      ${res.admin_password ? `<p>Admin password: <b>${esc(res.admin_password)}</b> (shown only now, save it)</p>` : ""}
      ${res.repo ? `<p>GitHub code: ${link(res.repo)}</p>` : ""}
      ${res.tests ? `<p>Automatic tests on the live website: <b>${esc(res.tests)}</b></p>` : ""}${notes}`;
    if (res.link && res.repo) changeBox(res.repo.split("/").pop(), out, current.goal);
    return;
  }
  const url = URL.createObjectURL(new Blob([res.content], { type: "text/plain" }));
  out.innerHTML = `${steps}<a href="${url}" download="${res.file}">Download ${res.file}</a>${notes}
    <details><summary>Preview</summary><pre>${esc(res.content)}</pre></details>`;
}

async function decide(el, decision) {
  const buttons = el.querySelectorAll("button"), out = el.querySelector(".out");
  buttons.forEach(b => b.disabled = true);
  const mine = kept;             // the run this job belongs to
  if (mine && decision === "approve") { mine.done[el.dataset.tool] = { pending: true }; keep(mine); }
  out.innerHTML = decision === "approve" ? "Working " + thinking : "";
  try {
    const edits = Object.fromEntries((mine ? mine.events : []).filter(e => e.type === "edit").map(e => [e.id, e.text]));
    const res = await approveWithLog({ ...current, edits, tool: el.dataset.tool, decision, details: $("details").value.trim() }, out);
    if (res.error) throw res.error;
    const steps = res.status === "REJECTED" ? "" : out.querySelector(".joblog").outerHTML;
    const { admin_password, ...safe } = res;          // the admin password is never stored
    if (mine) { mine.done[el.dataset.tool] = { res: safe, steps, hadPassword: !!admin_password }; keep(mine); share(mine); }
    showResult(out, res, steps);
  } catch (e) {
    out.insertAdjacentHTML("beforeend", `<p class="muted">Error: ${esc(e)}</p>`);
    buttons.forEach(b => b.disabled = false);
    if (mine) { delete mine.done[el.dataset.tool]; keep(mine); }
  }
}

const nice = t => { const s = String(t).replace(/_/g, " ").toLowerCase(); return s.charAt(0).toUpperCase() + s.slice(1); };
const clock = t => new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

// each agent's standing job: saved once on the memory server, followed in every run
async function showJobs() {
  const { connected, jobs } = await (await fetch("/api/jobs")).json();
  if (!connected) return;
  const full = { CEO: "Chief Executive Officer", COO: "Chief Operating Officer", CFO: "Chief Financial Officer",
    CSO: "Chief Strategy Officer", CTO: "Chief Technology Officer", CMO: "Chief Marketing Officer" };
  const agents = [...["CEO", ...Object.keys(DEPARTMENTS)].map(k => [k, `${k} - ${full[k]}`]), ...SPECIALISTS.map(s => [s.id, s.name])];
  const names = Object.fromEntries(agents), pick = $("jobAgent"), chosen = pick.value;
  $("jobs").hidden = false;
  pick.innerHTML = agents.map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("");
  if (chosen) pick.value = chosen;
  const button = $("jobPick"), menu = $("jobMenu");
  const open = yes => { menu.hidden = !yes; button.setAttribute("aria-expanded", yes); };
  menu.innerHTML = agents.map(([id, name]) => `<button type="button" role="option" data-id="${id}">${esc(name)}</button>`).join("");
  pick.onchange = () => {
    $("jobText").value = jobs[pick.value] || "";
    button.textContent = names[pick.value];
  };
  button.onclick = () => open(menu.hidden);
  menu.querySelectorAll("button").forEach(o => o.onclick = () => { pick.value = o.dataset.id; pick.onchange(); open(false); });
  $("jobs").onkeydown = e => { if (e.key === "Escape") open(false); };
  document.onclick = e => { if (!e.target.closest("#jobPick, #jobMenu")) open(false); };
  pick.onchange();
  $("jobList").innerHTML = Object.entries(jobs).map(([id, job]) =>
    `<p><b>${esc(names[id] || id)}:</b> ${esc(job)} <button data-agent="${esc(id)}">Remove</button></p>`).join("");
  const save = async (agent, job) => {
    $("jobNote").textContent = "Saving...";
    const res = await (await fetch("/api/jobs", { method: "POST", body: JSON.stringify({ agent, job }) })).json();
    await showJobs();
    $("jobNote").textContent = res.error ? `Error: ${res.error}` : "Saved.";
  };
  $("jobSave").onclick = () => save(pick.value, $("jobText").value);
  $("jobList").querySelectorAll("button").forEach(b => b.onclick = () => save(b.dataset.agent, ""));
}

async function toggleHistory() {
  const box = $("history");
  if (!box.hidden) return box.hidden = true;
  const { runs, activity } = await (await fetch("/api/history")).json();
  const sites = await (await fetch("/api/sites")).json();
  const online = await (await fetch("/api/screens")).json().catch(() => []);
  adopt(runs);
  const local = keptRuns();
  local.filter(k => !online.some(o => o.at === k.at)).forEach(share);   // runs only this browser has so far
  const pages = [...local, ...online];
  box.innerHTML = `<div class="hhead"><h3>History</h3><button id="histClose" aria-label="Close">&times;</button></div>
    ${Array.isArray(sites) && sites.length ? `<h4>Websites</h4>${sites.map(s => `<div class="run site-row"><b>${esc(s.goal)}</b>
        <a href="${esc(s.link)}" target="_blank" rel="noopener">Open</a>
        <button data-site="${esc(s.slug)}">Orders</button><button data-change="${esc(s.slug)}">Change</button><button data-pass="${esc(s.slug)}" title="Make a new admin password">Password</button><button class="del" data-del="${esc(s.slug)}">Delete</button><ul></ul></div>`).join("")}` : ""}
    ${runs.length || activity.length ? '<button id="histClear" class="clear">Clear history</button>' : ""}
    <h4>Past runs</h4>${runs.map(r => `<details class="run"><summary><b>${esc(r.goal)}</b>
        <span class="pill ${r.status === "FAILED" ? "bad" : ""}">${nice(r.status)}</span>
        <small>Run ${r.id} &middot; ${r.done} of ${r.total} tasks &middot; ${new Date(r.created).toLocaleString()}</small></summary>
        ${r.report ? bullets(r.report) : '<p class="muted">No report.</p>'}
        ${savedFor(r, pages) ? `<button class="open" data-open="${savedFor(r, pages).at}">Open full page</button>` : ""}</details>`).join("") || '<p class="muted">No runs yet.</p>'}
    <h4>Recent activity</h4><ol class="feed">${activity.map(a => `<li><time>${clock(a.created)}</time>
        <div><b>${esc(a.actor)}</b> ${esc(nice(a.action))}${a.detail ? `<small>${esc(a.detail)}</small>` : ""}</div></li>`).join("")
      || '<li class="muted">Nothing yet.</li>'}</ol>`;
  box.hidden = false;
  $("histClose").onclick = toggleHistory;
  box.querySelectorAll("[data-open]").forEach(b => b.onclick = () => {
    if ($("go").disabled || document.querySelector(".busy")) return alert("Please wait: a job is still running.");
    box.hidden = true;
    openRun(Number(b.dataset.open));
    scrollTo({ top: 0, behavior: "smooth" });
  });
  if ($("histClear")) $("histClear").onclick = async () => {
    if (!confirm("Delete all past runs and activity? Websites and their orders are kept.")) return;
    const reply = await fetch("/api/history/clear", { method: "POST" });
    if (!reply.ok) return alert("History could not be cleared. Please try again.");
    forget();
    box.hidden = true;
    toggleHistory();   // open it again, now empty
  };
  box.querySelectorAll("[data-change]").forEach(b => b.onclick = () => {
    if (!b.parentElement.querySelector(".change")) changeBox(b.dataset.change, b.parentElement, b.parentElement.querySelector("b").textContent);
  });
  box.querySelectorAll("[data-pass]").forEach(b => b.onclick = async () => {
    const name = b.parentElement.querySelector("b").textContent;
    if (!confirm(`Make a new admin password for "${name}"? The old one will stop working.`)) return;
    const reply = await post("/api/sites/password", { slug: b.dataset.pass });
    b.parentElement.querySelector("ul").innerHTML = reply.password
      ? `<li>New admin password: <b>${esc(reply.password)}</b><br>Copy it now, it is shown only once.</li>`
      : `<li>${esc(reply.error || "It could not be changed.")}</li>`;
  });
  box.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
    const name = b.parentElement.querySelector("b").textContent;
    if (!confirm(`Delete "${name}" and its orders? This cannot be undone.`)) return;
    const reply = await fetch("/api/sites/delete", { method: "POST", body: JSON.stringify({ slug: b.dataset.del }) });
    if (!reply.ok) return alert("It could not be deleted. Please try again.");
    b.parentElement.remove();
  });
  box.querySelectorAll("[data-site]").forEach(b => b.onclick = async () => {
    const rows = await (await fetch("/api/orders?site=" + encodeURIComponent(b.dataset.site))).json();
    const list = b.parentElement.querySelector("ul");
    list.innerHTML = !Array.isArray(rows) ? `<li>${esc(rows.error)}</li>` : rows.map(r => `<li>${new Date(r.created).toLocaleString()}<br>
      ${Object.entries(r.data).map(([k, v]) => `${esc(k)}: <b>${esc(v)}</b>`).join(", ")}</li>`).join("") || "<li>No orders yet.</li>";
  });
}

function onEvent(e) {
  const { id, status, out, error } = e;
  if (error) throw error;
  if (e.type) return onExtra(e);
  const start = status === "start";
  const busy = (node, label) => setStatus(node, "think", thinking + " " + label);

  if (id === "PLAN") {
    if (start) return busy("CEO", "planning");
    setStatus("CEO", "done", "Tasks assigned"); setLine("CEO", "ok");
    showTasks(out);
    active().forEach(k => { $("n-" + k).classList.remove("wait"); lineState[k] = "on"; });
    drawLines();
  } else if (id === "REPORT") {
    if (start) return busy("CEO", "writing report");
    current.report = out;
    setStatus("CEO", "done", "Report sent"); setLine("OWNER", "back");
    setTimeout(() => setLine("OWNER", "ok"), 1500);
    $("final").innerHTML = `<div class="card final"><h3>CEO &rarr; Owner: final report</h3><div class="tiles">${reportHtml(out)}</div>
      <div class="tools"><button data-act="pdf">Download PDF</button><button data-act="mdall">Download all .md files</button>
        <input type="email" placeholder="Email to (empty = you)"><button data-act="mail">Email report</button><span></span></div></div>`;
    document.querySelector("main").classList.add("finished");   // report moves above the chart
    drawLines();
    $("final").scrollIntoView({ behavior: "smooth", block: "start" });
  } else if (id in DEPARTMENTS) {
    if (start) { busy(id, "working"); return setLine(id, "on"); }
    showEdit(id, out, true);
    document.querySelector(`.tab[data-k="${id}"]`).classList.add("ready");
    setStatus(id, "done", "Report ready"); setLine(id, "back");
    setTimeout(() => setLine(id, "ok"), 1200);
  } else {                                      // a specialist
    if (start) { busy(id, "working"); return setLine(id, "on"); }
    showEdit(id, out, true);
    setStatus(id, "done", "Done"); setLine(id, "ok");
  }
}

function clearScreen() {
  document.querySelector("main").classList.remove("finished");
  $("err").textContent = ""; $("grid").innerHTML = ""; $("final").innerHTML = ""; $("tabs").innerHTML = "";
  $("talk").innerHTML = ""; $("approvals").innerHTML = ""; $("pick").innerHTML = "";
  PICKED = null;
  ["OWNER", "CEO", ...Object.keys(DEPARTMENTS), ...SPECIALISTS.map(s => s.id)].forEach(k => { setStatus(k, "", "&nbsp;"); lineState[k] = ""; });
  hideTeam();
  setStatus("OWNER", "done", "Goal sent"); setLine("CEO", "on");
}

// before the work starts: the goal is researched and a team suggested, and the Owner decides
async function choose() {
  const objective = $("obj").value.trim();
  if (!objective) return $("obj").focus();      // nothing typed yet: put the cursor in the box
  if ($("go").disabled) return;
  $("go").disabled = true; $("go").textContent = "Researching..."; $("err").textContent = "";
  let res;
  try { res = await post("/api/suggest", { objective }); } catch { res = { error: "the server did not answer" }; }
  $("go").disabled = false; $("go").textContent = "Run";
  if (res.error) return $("err").textContent = "Error: " + res.error;
  // one yes-or-no question for each agent that could help; everyone else waits in a closed list
  const box = (id, on, text, small) => `<label><input type="checkbox" value="${id}" ${on ? "checked" : ""}>
    <span>${esc(text)}${small ? `<small>${esc(small)}</small>` : ""}</span></label>`;
  const who = Object.fromEntries(SPECIALISTS.map(s => [s.id, s]));
  const asked = res.questions.filter(q => who[q.id]);
  const yesNo = (q, i) => `<div class="q"><span>${i + 1}. ${esc(q.ask)}<small>${esc(who[q.id].name)} - ${who[q.id].head}</small></span>
    <label><input type="radio" name="q-${q.id}" value="${q.id}" class="yes" ${q.on ? "checked" : ""}>Yes</label>
    <label><input type="radio" name="q-${q.id}" class="no" ${q.on ? "" : "checked"}>No</label></div>`;
  const others = Object.entries(DEPARTMENTS).map(([k, v]) => [k, v, SPECIALISTS.filter(s => s.head === k && !asked.some(q => q.id === s.id))])
    .filter(([, , list]) => list.length)
    .map(([k, v, list]) => `<fieldset><legend>${k} &middot; ${v}</legend>${list.map(s => box(s.id, false, s.name)).join("")}</fieldset>`).join("");
  const points = (title, list) => list && list.length ? `<div><b>${title}</b><ul>${list.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "";
  const study = res.type || (res.needs || []).length ? `<div class="card"><h3>Research on your goal</h3>
    ${res.type ? `<p><b>Type of task:</b> ${esc(res.type)}</p>` : ""}<div class="groups">${points("What we found", res.findings)}${points("What it needs", res.needs)}</div>
    ${res.sources && res.sources.length ? `<p class="muted">Sources: ${esc(res.sources.join(", "))}</p>` : ""}</div>` : "";
  $("pick").innerHTML = study + `<div class="card"><h3>Answer Yes or No</h3>
    <p class="muted">Each Yes puts an agent to work on &ldquo;${esc(objective)}&rdquo;.</p>
    <div class="agents">${asked.map(yesNo).join("")}</div>
    <details class="others"><summary>Add other agents</summary><div class="groups agents">${others}</div></details>
    <h4>Which AI models should they use?</h4>
    <div class="groups models">${Object.entries(res.models).map(([k, name]) => box(k, true, name)).join("")}</div>
    <p class="muted">Ticked models answer first. If they reach a limit, the others take over.</p>
    <div class="tools"><button id="start"></button><button id="all" type="button">Yes to all</button><button id="none" type="button">No to all</button></div></div>`;
  const boxes = [...$("pick").querySelectorAll(".agents .yes, .others input")];   // ticked = this agent works
  const nos = [...$("pick").querySelectorAll(".agents .no")];
  const models = [...$("pick").querySelectorAll(".models input")];
  const count = () => {
    const n = boxes.filter(b => b.checked).length;
    $("start").textContent = n ? `Start with ${n} agent${n > 1 ? "s" : ""}` : "Tick at least one agent";
    $("start").disabled = !n || !models.some(m => m.checked);
  };
  [...boxes, ...nos, ...models].forEach(b => b.onchange = count);
  $("all").onclick = () => { boxes.forEach(b => b.checked = true); count(); };
  $("none").onclick = () => { boxes.forEach(b => b.checked = false); nos.forEach(b => b.checked = true); count(); };
  $("start").onclick = () => {
    const studied = [res.type, ...(res.needs || [])].filter(Boolean).join("; ");
    run(objective, boxes.filter(b => b.checked).map(b => b.value), studied, models.filter(m => m.checked).map(m => m.value));
  };
  count();
  $("pick").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function run(objective, agents, research, models) {
  $("go").disabled = true;
  clearScreen();
  kept = { at: Date.now(), goal: objective, events: [], done: {} };
  keep();

  try {
    await readEvents({ objective, agents, research, models }, e => {
      if (kept) { kept.events.push(e); keep(); }
      onEvent(e);
    });
    if (!$("final").innerHTML) throw "the run stopped before the final report";
  } catch (e) {
    $("err").textContent = "Error: " + e;
  }
  share(kept);
  $("go").disabled = false;
}

// the Owner box shows what is typed in the goal box
function showGoal() {
  const goal = $("obj").value.trim();
  $("goal").textContent = !goal ? "Your goal shows here" : goal.length > 60 ? goal.slice(0, 60) + "\u2026" : goal;
  drawLines();                                    // the box may have grown
}

function restore(at) {
  let wanted = at;
  try { wanted = wanted || Number(localStorage.getItem(NOW)); } catch { return; }
  const saved = keptRuns().find(r => r.at === wanted);
  if (!saved || !saved.events.length) return;
  kept = saved;
  current = {};
  try { localStorage.setItem(NOW, kept.at); } catch { /* the refresh copy only */ }
  $("obj").value = kept.goal; showGoal(); clearScreen();
  let error = "";
  for (const e of kept.events) {
    try { onEvent(e); } catch (problem) { error = "Error: " + problem; }
  }
  if (!$("final").innerHTML) {                  // the refresh ended the run: nothing is still working
    document.querySelectorAll(".node.think").forEach(n => setStatus(n.id.slice(2), "", "Stopped"));
    error = error || "This run stopped before the final report (a refresh stops a running job). Press Run to start again.";
  }
  $("err").textContent = error;
  document.querySelectorAll(".act").forEach(el => {
    const was = kept.done[el.dataset.tool], out = el.querySelector(".out");
    if (!was) return;
    el.querySelectorAll("button").forEach(b => b.disabled = true);
    if (was.pending) {
      out.textContent = "The page was refreshed while this was being built. Look in History, under Websites, for the link.";
      return;
    }
    showResult(out, was.res, was.steps);
    if (was.hadPassword) out.insertAdjacentHTML("beforeend",
      '<p class="muted">The admin password was shown only once and is not kept.</p>');
  });
}

// ---------- edit, ask, download, email: one click handler, so they also work on a restored page ----------
// an agent's answer with its Edit button (`fresh`: written by the agent, so the button is allowed)
function showEdit(id, text, fresh) {
  const head = id in DEPARTMENTS;
  const box = head ? $("c-" + id).querySelector(".ans") : $("t-" + id);
  box.querySelectorAll(":scope > ul, :scope > .wait, :scope > .sk, :scope > .editor, :scope > .edit").forEach(e => e.remove());
  box.insertAdjacentHTML("beforeend", bullets(text) + `<button class="edit" data-act="edit" data-id="${id}">${fresh ? "Edit" : "Edit (changed by you)"}</button>
    <button class="edit" data-act="md" data-id="${id}">Download .md</button>`);
  box.dataset.raw = text;
}
function record(event) {
  if (!kept) return onExtra(event);
  kept.events.push(event); keep(); onExtra(event); share(kept);
}
// the run on screen as plain text, for the email
function reportText() {
  const plain = el => [...el.querySelectorAll("li")].map(li => "- " + li.textContent.trim()).join("\n");
  const parts = [`Goal: ${current.goal}`, "CEO REPORT\n" + [...document.querySelectorAll("#final .tile")]
    .map(t => t.textContent.trim().replace(/\s+/g, " ")).join("\n")];
  active().forEach(k => parts.push(`${k}\n${plain($("c-" + k).querySelector(".ans"))}`));
  if (!$("t-MPLAN")) return parts.join("\n\n");
  const plan = $("t-MPLAN").cloneNode(true);
  plan.querySelectorAll("summary,button").forEach(e => e.remove());
  plan.querySelectorAll("li,h4,p,tr").forEach(e => e.append("\n"));
  plan.querySelectorAll("td,th").forEach(e => e.append("  |  "));
  parts.push("MARKETING PLAN\n" + plan.textContent.replace(/[ \t]*\n\s*/g, "\n").trim());
  return parts.join("\n\n");
}
// the whole run on a clean page; the browser's print window saves it as a PDF
function printReport() {
  const copy = el => { const c = el.cloneNode(true); c.querySelectorAll("button,input,summary,.flag,.sk").forEach(e => e.remove()); return c.innerHTML; };
  const departments = active().map(k => `<h2>${k} - ${esc(DEPARTMENTS[k])}</h2>${copy($("c-" + k).querySelector(".ans"))}
    ${team(k).map(s => `<h3>${esc(s.name)}</h3>${copy($("t-" + s.id))}`).join("")}${copy($("c-" + k).querySelector(".chat .log"))}`).join("");
  const page = window.open("", "_blank");
  if (!page) return alert("Please allow pop-ups for this site, then try again.");
  page.document.write(`<!doctype html><meta charset="utf-8"><title>Report - ${esc(current.goal)}</title>
    <style>body{font:14px/1.5 Arial,sans-serif;max-width:760px;margin:24px auto;color:#111}h2{border-bottom:2px solid #333;margin-top:28px}
    h3{margin-bottom:4px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:5px;text-align:left;vertical-align:top}
    .tile b{display:block;margin-top:10px}</style><h1>${esc(current.goal)}</h1><h2>CEO report</h2>
    ${copy(document.querySelector("#final .tiles"))}${departments}`);
  page.document.close();
  page.focus();
  page.print();
}
// ---------- each agent's work as a Markdown file ----------
// what is on the screen inside an element, written as Markdown
function toMd(el) {
  const copy = el.cloneNode(true);
  copy.querySelectorAll("button,input,textarea,summary,.flag,.sk,.wait").forEach(e => e.remove());
  const text = e => e.textContent.trim().replace(/\s+/g, " ");
  const walk = node => [...node.children].map(e => {
    if (e.tagName === "UL") return [...e.children].map(li => li.querySelector("b")?.textContent.trim() === li.textContent.trim() ? `**${text(li)}**`
      : /^\d+[.)]/.test(text(li)) ? text(li) : `- ${text(li)}`).join("\n");
    if (e.tagName === "H4") return `## ${text(e)}`;
    if (e.tagName === "TABLE") return [...e.rows].map((row, i) => `| ${[...row.cells].map(text).join(" | ")} |`
      + (i ? "" : `\n|${" --- |".repeat(row.cells.length)}`)).join("\n");
    if (e.tagName === "B") return `**${text(e)}**`;
    return e.children.length ? walk(e) : text(e);
  }).filter(Boolean).join("\n\n");
  return walk(copy);
}
function agentFile(id) {
  const agent = SPECIALISTS.find(s => s.id === id);
  const name = agent ? agent.name : `${id} ${DEPARTMENTS[id]} head`;
  const body = toMd(agent ? $("t-" + id) : $("c-" + id).querySelector(".ans"));
  return { name: `${name.replace(/[^A-Za-z0-9]+/g, "-")}.md`, text: `# ${name}\n\n**Goal:** ${current.goal}\n`
    + (agent ? `**Responsibility:** ${agent.job}\n**Delivers:** ${agent.work}\n` : "") + `\n${body}\n` };
}
const allFiles = () => [{ name: "CEO-report.md", text: `# CEO report\n\n**Goal:** ${current.goal}\n\n${toMd($("final"))}\n` },
  ...active().flatMap(k => [k, ...team(k).map(s => s.id)]).map(agentFile)];

// a ZIP without compression, so that one click gives all the files
function zip(files) {
  const crc = bytes => {
    let c = -1;
    for (const b of bytes) { c ^= b; for (let i = 0; i < 8; i++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
    return ~c >>> 0;
  };
  const le = (...fields) => new Uint8Array(fields.flatMap(([v, size]) => Array.from({ length: size }, (_, i) => (v >>> (8 * i)) & 255)));
  const parts = [], list = [];
  let at = 0;
  for (const file of files) {
    const name = new TextEncoder().encode(file.name), data = new TextEncoder().encode(file.text);
    const common = [[20, 2], [0x800, 2], [0, 2], [0, 2], [33, 2], [crc(data), 4], [data.length, 4], [data.length, 4], [name.length, 2], [0, 2]];
    parts.push(le([0x04034b50, 4], ...common), name, data);
    list.push(le([0x02014b50, 4], [20, 2], ...common, [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]), name);
    at += 30 + name.length + data.length;
  }
  const size = list.reduce((n, p) => n + p.length, 0);
  return new Blob([...parts, ...list, le([0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [size, 4], [at, 4], [0, 2])],
    { type: "application/zip" });
}
function save(name, blob) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
async function post(url, body) {
  const res = await fetch(url, { method: "POST", body: JSON.stringify(body) });
  return res.json().catch(() => ({ error: "the server did not answer" }));
}
document.addEventListener("click", async event => {
  const button = event.target.closest("button[data-act]");
  if (!button) return;
  const act = button.dataset.act;
  if (act === "edit") {
    const id = button.dataset.id, box = button.parentElement;
    box.querySelectorAll(":scope > ul").forEach(e => e.remove());
    button.insertAdjacentHTML("beforebegin", `<div class="editor"><textarea rows="6" maxlength="12000"></textarea>
      <button data-act="save" data-id="${id}">Save</button></div>`);
    box.querySelector(".editor textarea").value = box.dataset.raw;
    button.remove();
  } else if (act === "save") {
    const text = button.parentElement.querySelector("textarea").value.trim();
    record({ type: "edit", id: button.dataset.id, text: text || button.closest("[data-raw]").dataset.raw });
  } else if (act === "ask") {
    const chat = button.closest(".chat"), input = chat.querySelector("input"), head = chat.dataset.head;
    const question = input.value.trim();
    if (!question) return input.focus();
    button.disabled = true; button.textContent = "Thinking...";
    const panel = chat.closest(".panel").cloneNode(true);
    panel.querySelectorAll("button,input").forEach(e => e.remove());
    const res = await post("/api/ask", { head, question, goal: current.goal, notes: panel.textContent.replace(/\s+/g, " ") });
    button.disabled = false; button.textContent = "Ask";
    if (res.error) return alert("Error: " + res.error);
    input.value = "";
    record({ type: "chat", head, question: res.question, answer: res.answer });
  } else if (act === "md") {
    const file = agentFile(button.dataset.id);
    save(file.name, new Blob([file.text], { type: "text/markdown" }));
  } else if (act === "mdall") {
    save("agents-output.zip", zip(allFiles()));
  } else if (act === "pdf") {
    printReport();
  } else if (act === "mail") {
    const bar = button.parentElement, note = bar.querySelector("span");
    button.disabled = true; note.textContent = "Sending...";
    const res = await post("/api/email", { to: bar.querySelector("input").value.trim(), goal: current.goal, text: reportText() });
    button.disabled = false; note.textContent = res.error ? "Error: " + res.error : "Sent.";
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "Enter" && e.target.matches(".chat input")) e.target.parentElement.querySelector("button").click();
});

// ---------- start ----------
async function init() {
  const config = await (await fetch("/api/config")).json();
  DEPARTMENTS = config.departments; SPECIALISTS = config.specialists; HEADS = config.heads;
  showJobs().catch(() => {});
  $("upAgent").innerHTML = [["CEO", "CEO"], ...Object.keys(DEPARTMENTS).map(k => [k, `${k} - ${DEPARTMENTS[k]} head`]),
    ...SPECIALISTS.map(s => [s.id, s.name])].map(([id, name]) => `<option value="${id}">${esc(name)}</option>`).join("");
  $("upGo").onclick = async () => {
    const file = $("upFile").files[0], note = $("upNote");
    if (!file) return note.textContent = "Choose a .md file first.";
    note.textContent = "Uploading...";
    const res = await post("/api/roles", { agent: $("upAgent").value, text: await file.text() });
    note.textContent = res.error ? `Error: ${res.error}`
      : `Done. ${$("upAgent").selectedOptions[0].text} will follow ${file.name} from the next run.`;
    if (!res.error) $("upFile").value = "";
  };
  $("outBtn").hidden = !config.login;
  $("outBtn").onclick = async () => { await fetch("/api/logout", { method: "POST" }); forget(); location.replace("/login"); };
  for (const [k, v] of Object.entries(DEPARTMENTS))
    $("heads").insertAdjacentHTML("beforeend",
      `<div class="col"><div class="node" id="n-${k}"><div class="av">${k}</div><b>${k}</b><small>${v}</small><span class="st">&nbsp;</span></div>
      ${team(k).map(s => `<div class="node spec" id="n-${s.id}"><b>${s.name}</b><span class="st">&nbsp;</span></div>`).join("")}</div>`);
  ["Open an online bakery", "Make an e-commerce app", "Launch a fitness tracker"].forEach(s => {
    const c = document.createElement("span");
    c.textContent = s; c.onclick = () => { $("obj").value = s; showGoal(); };
    $("chips").append(c);
  });
  $("go").onclick = choose;
  $("histBtn").onclick = toggleHistory;
  addEventListener("keydown", e => { if (e.key === "Escape") $("history").hidden = true; });
  $("obj").oninput = showGoal;
  $("obj").onkeydown = e => { if (e.key === "Enter") choose(); };
  addEventListener("resize", drawLines);
  hideTeam();
  drawLines();
  restore();
}
init();

// click an agent in the chart: its department opens below with that agent's note unfolded
$("chart").addEventListener("click", event => {
  const node = event.target.closest("[id^='n-']");
  if (!node) return;
  const id = node.id.slice(2), agent = SPECIALISTS.find(s => s.id === id);
  if (id === "CEO") return $("final").innerHTML && $("final").scrollIntoView({ behavior: "smooth" });
  const head = agent ? agent.head : id;
  if (!$("c-" + head)) return;          // nothing to show before a run
  showTab(head);
  document.querySelectorAll("#grid details.note").forEach(d => d.open = d.id === "t-" + id);
  $(agent ? "t-" + id : "c-" + head).scrollIntoView({ behavior: "smooth", block: "center" });
});
