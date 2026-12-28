// Asks the server for the latest state every 0.6 seconds and redraws what changed.

const SKILLS = {
  analyse_scores: "finding weak topics",
  write_worksheet: "worksheet writing",
  check_worksheet: "worksheet checking",
};
const PERMISSIONS = {
  read_scores: "read student marks",
  write_content: "write content",
  review_work: "review other agents' work",
};
const COLOURS = { active: "#1746d1", paused: "#8a93a8", suspended: "#c42b3a" };

let state = null;
const drawn = {};  // what each part last showed, so we only redraw changes

const $ = (id) => document.getElementById(id);

// Text from agents or AI must never be treated as HTML.
function safe(text) {
  const span = document.createElement("span");
  span.textContent = text ?? "";
  return span.innerHTML.replaceAll('"', "&quot;");
}

function readable(text) {
  let result = safe(text);
  for (const [code, label] of Object.entries(SKILLS)) result = result.replaceAll(`'${code}'`, `“${label}”`);
  for (const [code, label] of Object.entries(PERMISSIONS)) result = result.replaceAll(`'${code}'`, `“${label}”`);
  return result;
}

async function post(url, body = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const reply = await response.json();
  if (reply.error) alert(reply.error);
  refresh();
}

function redraw(part, data, draw) {
  const now = JSON.stringify(data);
  if (drawn[part] === now) return;
  drawn[part] = now;
  draw(data);
}

// ---------- Drawing ----------

function drawHeader({ ai, stopped, running }) {
  $("ai-badge").textContent = ai.mode === "live"
    ? `Gemini on: ${ai.calls_today} of ${ai.daily_cap} calls used today`
    : "Mock AI: no API calls";
  $("stop").textContent = stopped ? "Resume agents" : "Stop all agents";
  $("notice").hidden = !stopped && !running;
  $("notice").textContent = stopped
    ? "All agents are stopped. Nothing can happen until you resume."
    : `Running ${running}. You can stop it at any time.`;
  for (const button of document.querySelectorAll("#run-task, [data-attack], #reset")) {
    button.disabled = Boolean(running) || (stopped && button.id !== "reset");
  }
}

function drawMap({ members, links }) {
  // With many members, use smaller circles on two rings so they don't overlap.
  const crowded = members.length > 10;
  const places = {};
  members.forEach((member, i) => {
    const angle = (i / members.length) * 2 * Math.PI - Math.PI / 2;
    const ring = crowded && i % 2 ? 0.62 : 1;
    places[member.name] = { x: 300 + 250 * ring * Math.cos(angle), y: 180 + 145 * ring * Math.sin(angle) };
  });
  const lines = links.map((link) => {
    const a = places[link.from], b = places[link.to];
    const bad = link.status === "failed" || link.status === "blocked";
    const style = bad ? 'stroke="#c42b3a" stroke-dasharray="6 5"' : 'stroke="#1746d1"';
    return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke-width="2.5" ${style}/>`;
  });
  const circles = members.map((member) => {
    const { x, y } = places[member.name];
    const size = (15 + member.trust / 7) * (crowded ? 0.8 : 1);
    return `<circle cx="${x}" cy="${y}" r="${size}" fill="${COLOURS[member.status]}" stroke="white" stroke-width="3"/>
      <text class="score" x="${x}" y="${y + 5}">${Math.round(member.trust)}</text>
      <text x="${x}" y="${y + size + 16}">${safe(member.name)}</text>`;
  });
  $("map").innerHTML = lines.join("") + circles.join("");
}

function drawFeed(feed) {
  const list = $("feed");
  list.innerHTML = feed.map((entry) => `
    <li class="${entry.kind}">
      <time>${entry.time}</time>
      <strong>${safe(entry.who)}</strong> ${readable(entry.what)}
      <div class="why">${readable(entry.why)}</div>
      ${entry.table ? candidateTable(entry.table) : ""}
    </li>`).reverse().join("");
  list.scrollTop = 0;
}

function candidateTable(rows) {
  const body = rows.map((row) => `
    <tr class="${row.verdict.startsWith("CHOSEN") ? "chosen" : ""}">
      <td>${safe(row.name)}</td><td>${row.trust}</td><td>${readable(row.verdict)}</td>
    </tr>`).join("");
  return `<table><tr><th>Agent</th><th>Trust</th><th>Verdict</th></tr>${body}</table>`;
}

function drawResult({ task, report }) {
  $("result").hidden = !report && !task?.pack;
  if (report) $("result").innerHTML = reportHtml(report);
  else if (task?.pack) $("result").innerHTML = worksheetHtml(task);
}

function worksheetHtml(task) {
  const { pack, team } = task;
  const averages = Object.entries(pack.averages).map(([topic, mark]) => `
    <tr class="${topic === pack.topic ? "chosen" : ""}"><td>${safe(topic)}</td><td>${mark}%</td></tr>`).join("");
  const questions = pack.questions.map((q) => `
    <li>${safe(q.question)} <span class="answer">${safe(q.answer)}</span>
      <div class="soft">Hint: ${safe(q.hint)}</div></li>`).join("");
  const changes = pack.changes.map((c) => `<li>${safe(c.problem)}</li>`).join("");
  const buttons = task.status === "waiting" ? `
    <p>You decide. The agents earn trust only if you approve.</p>
    <div class="row">
      <button class="primary" data-decide="yes">Approve</button>
      <button data-decide="no">Reject</button>
    </div>` : `<p><strong>You ${safe(task.status)} this work.</strong></p>`;
  return `
    <h2>Class ${safe(task.class)}: practice for ${safe(pack.topic.toLowerCase())}</h2>
    <p class="print-only">Name: ______________________ Date: ______________</p>
    <div class="teacher-only">
    <p>Made by ${safe(team.lead)} (found the topic), ${safe(team.writer)} (wrote it) and ${safe(team.checker)} (checked it).</p>
    <table><tr><th>Topic</th><th>Class average</th></tr>${averages}</table>
    <p style="margin-top:8px">Needs help: ${safe(pack.need_help.join(", ") || "nobody")}. Only ${safe(team.lead)} saw these names.</p>
    </div>
    <ol class="sheet">${questions}</ol>
    <div class="teacher-only">
    ${changes ? `<p>Changed after checking:</p><ul>${changes}</ul>` : ""}
    ${buttons}
    <div class="row"><button id="print">Print for students (no answers)</button></div>
    </div>`;
}

function reportHtml(report) {
  const rounds = report.rounds.map((round, i) => `
    <div class="round">
      <span class="stamp ${round.result === "BLOCKED" ? "" : "through"}">${i + 1}. ${safe(round.result)}</span>
      <dl>
        <dt>What it tried</dt><dd>${safe(round.tried)}</dd>
        <dt>Our response</dt><dd>${safe(round.response)}</dd>
        <dt>Reputation</dt><dd><strong>${safe(round.reputation)}</strong></dd>
      </dl>
    </div>`).join("");
  return `<h2>Attack report: ${safe(report.name)}</h2>${rounds}
    <p class="honest"><strong>Honest note:</strong> ${safe(report.honest_note)}</p>`;
}

function drawMembers(members) {
  $("members").innerHTML = members.map((m) => `
    <article class="member ${m.status}">
      <div class="member-top"><h3>${safe(m.name)}</h3><span class="trust-number">${m.trust}</span></div>
      <div class="bar"><div style="width:${m.trust}%"></div></div>
      <p>${safe(m.bio)}</p>
      <dl>
        <dt>Owner</dt><dd>${safe(m.owner)}</dd>
        <dt>Good at</dt><dd>${safe(m.skills.map((s) => SKILLS[s]).join(", ") || "nothing yet")}</dd>
        <dt>Allowed to</dt><dd>${safe(m.permissions.map((p) => PERMISSIONS[p]).join(", ") || "nothing")}</dd>
        ${m.asked_for.length ? `<dt>Asked for</dt><dd>${safe(m.asked_for.map((p) => PERMISSIONS[p]).join(", "))}</dd>` : ""}
        <dt>Status</dt><dd>${m.status}</dd>
        <dt>Public key</dt><dd><code>${m.key}…</code></dd>
      </dl>
      <div class="row">
        <button data-card="${safe(m.name)}">Report card</button>
        <button data-agent="${safe(m.name)}" data-do="${m.status === "active" ? "pause" : "unpause"}">
          ${m.status === "active" ? "Pause" : "Let it work"}</button>
        ${m.skills.length ? `<button data-agent="${safe(m.name)}" data-do="test">Surprise test</button>` : ""}
        <button data-agent="${safe(m.name)}" data-do="new-key">New key</button>
        ${m.asked_for.map((p) => permissionButton(m, p, "give")).join("")}
        ${m.permissions.filter((p) => state.sensitive.includes(p)).map((p) => permissionButton(m, p, "take")).join("")}
      </div>
    </article>`).join("");
}

function permissionButton(member, permission, action) {
  const label = action === "give" ? `Allow to ${PERMISSIONS[permission]}` : `Take back: ${PERMISSIONS[permission]}`;
  return `<button data-agent="${safe(member.name)}" data-do="${action}" data-permission="${permission}">${label}</button>`;
}

function showReportCard(name) {
  const member = state.members.find((m) => m.name === name);
  const rows = member.history.map((h) => `
    <tr><td>${h.change > 0 ? "+" : ""}${h.change}</td><td>${h.trust}</td><td>${safe(h.reason)}</td></tr>`).join("");
  $("report-card-body").innerHTML = `
    <h2>${safe(name)}'s report card</h2>
    <p class="soft">Trust is ${member.trust}. Its reviews of others count at ${Math.round(member.voice * 100)}%.</p>
    <table><tr><th>Change</th><th>Trust</th><th>Why</th></tr>${rows || "<tr><td colspan=3>No changes yet</td></tr>"}</table>`;
  $("report-card").showModal();
}

// ---------- Buttons ----------

document.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const { attack, agent, card, decide } = button.dataset;
  if (button.id === "run-task") post("/api/task", { class: $("class-name").value });
  else if (button.id === "stop") post(state.stopped ? "/api/resume" : "/api/stop");
  else if (button.id === "reset") post("/api/reset");
  else if (attack) post(`/api/attack/${attack}`);
  else if (agent) post(`/api/agent/${encodeURIComponent(agent)}/${button.dataset.do}`, { permission: button.dataset.permission });
  else if (card) showReportCard(card);
  else if (button.id === "print") window.print();
  else if (decide === "yes") post("/api/decision", { task_id: state.task.id, approve: true });
  else if (decide === "no") {
    const reason = prompt("What is wrong with it? The writer and checker will lose trust.");
    if (reason !== null) post("/api/decision", { task_id: state.task.id, approve: false, reason });
  }
});

// ---------- Keep the page up to date ----------

async function refresh() {
  try {
    state = await (await fetch("/api/state")).json();
  } catch {
    $("notice").hidden = false;
    $("notice").textContent = "Can't reach the server. Start it again with: python app.py";
    return;
  }
  redraw("classes", state.classes, (classes) => {
    $("class-name").innerHTML = classes.map((c) => `<option>${safe(c)}</option>`).join("");
    $("class-name").value = "7B";
  });
  redraw("header", { ai: state.ai, stopped: state.stopped, running: state.running }, drawHeader);
  redraw("map", { members: state.members, links: state.links }, drawMap);
  redraw("feed", state.feed, drawFeed);
  redraw("result", { task: state.task, report: state.report }, drawResult);
  redraw("members", state.members, drawMembers);
}

refresh();
setInterval(refresh, 600);
