"use strict";
const $ = id => document.getElementById(id);
const NODES = ["Disaster Authority", "Met Department", "Water Commission", "Central Bank"];
const params = new URLSearchParams(location.search);
const SPEED = Number(params.get("speed")) || 1;
let info, runId = 0, level = [], history = [], paper = false, liar = null;
let paused = false;
async function wait(ms) {
  for (let left = ms / SPEED; left > 0;) {
    const t = performance.now();
    await new Promise(r => setTimeout(r, Math.min(left, 100)));
    if (!paused) left -= performance.now() - t;
  }
}
/* Long enough to read the text aloud, at about 150 words a minute. */
const aloud = (...text) => 1500 + 400 * text.join(" ").split(/\s+/).filter(Boolean).length;
function pause(on) {
  paused = on; $("pause").textContent = on ? "Resume" : "Pause"; $("pause").setAttribute("aria-pressed", on);
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

/* ---------- basin map ---------- */
const RIVER = "M-20 150 C120 120 180 240 310 235 S470 130 590 210 S700 400 830 395 S960 470 1030 455";
const SPILL = "M590 210 C680 150 790 150 1030 95";
function drawMap() {
  let hills = "";
  for (const [x, y, r] of [[170, 440, 150], [470, 470, 110], [440, 30, 120], [860, 250, 85], [60, 20, 70]])
    for (let i = 5; i > 0; i--)
      hills += `<ellipse cx="${x + i * 3}" cy="${y - i * 2}" rx="${r * i / 5 * 1.35}" ry="${r * i / 5 * .8}" transform="rotate(${x % 40 - 20} ${x} ${y})"/>`;
  let homes = "";
  [[742, 452], [768, 470], [796, 455], [715, 480], [748, 502], [782, 507], [822, 490], [850, 515], [812, 530]].forEach(([x, y]) =>
    homes += `<path d="M${x} ${y}v-13l10-8 10 8v13z"/>`);
  let phones = "";
  [[730, 430], [800, 430], [865, 480], [770, 545]].forEach(([x, y]) =>
    phones += `<g transform="translate(${x} ${y})"><circle class="ping" r="8"/><rect x="-6" y="-10" width="12" height="20" rx="2"/></g>`);
  $("map").innerHTML = `<style>
    .h ellipse{fill:none;stroke:#2a4038;stroke-width:1.2}.t{font:15px var(--sans);fill:#b9c8bf}
    #flood{stroke:#3c86a3;opacity:.5;transition:stroke-width .9s,stroke .5s}#bank{stroke:#2a4138}#water{stroke:#4fa8c9;transition:stroke-width .9s}
    #flow{stroke:#c9ecf7;stroke-width:2;stroke-dasharray:3 34;opacity:.6;animation:f 2.4s linear infinite}@keyframes f{to{stroke-dashoffset:-37}}
    #spill{stroke:#4fa8c9;stroke-width:0;transition:stroke-width 1.4s}#gate{fill:#b9c8bf;transition:transform .9s}.open #gate{transform:translate(0,-20px);fill:#8fce9b}
    #homes path{fill:#c9b98f}#phones{opacity:0;transition:opacity .3s}.alerting #phones{opacity:1}#phones rect{fill:#ff6b4a}
    .ping{fill:none;stroke:#ff6b4a;stroke-width:2}.alerting .ping{animation:p 1.3s ease-out infinite}@keyframes p{to{r:42px;opacity:0}}
    #coin{opacity:0}.paid #coin{animation:c 2.2s ease-in-out forwards}@keyframes c{0%{opacity:1;transform:translate(0,0)}85%{opacity:1}100%{transform:translate(-135px,-22px);opacity:0}}
    #sweep{opacity:0}.scan #sweep{animation:s 1.8s ease-in-out}@keyframes s{0%{opacity:0;transform:translateX(-250px)}15%,85%{opacity:1}100%{opacity:0;transform:translateX(900px)}}
    #gaugeDot{fill:#8fce9b;transition:fill .3s}.gbad #gaugeDot{fill:#ff6b4a}
    @media(prefers-reduced-motion:reduce){*{animation-duration:.01s!important}}</style>
  <g class="h">${hills}</g><g fill="none" stroke-linecap="round">
  <path id="flood" d="${RIVER}" stroke-width="0"/><path id="spill" d="${SPILL}"/><path id="bank" d="${RIVER}" stroke-width="42"/>
  <path id="water" d="${RIVER}" stroke-width="12"/><path id="flow" d="${RIVER}"/></g>
  <g id="homes">${homes}</g><text class="t" x="572" y="500">Riverside town</text>
  <g transform="translate(918 524)"><path fill="#b9c8bf" d="M0 0h44v-5H0zM4-7h6v-20H4zM19-7h6v-20h-6zM34-7h6v-20h-6zM-2-29h48L22-45z"/><text class="t" x="4" y="17">Bank</text><circle id="coin" cx="10" cy="-15" r="8" fill="#f2b84b"/></g>
  <g transform="translate(604 186) rotate(-28)"><rect x="-5" y="-16" width="9" height="34" id="gate"/></g><text class="t" x="560" y="150">Spillway</text>
  <g transform="translate(310 235)"><path d="M-3 0V-52h6V0z" fill="#e9f0ea"/><circle id="gaugeDot" cy="-58" r="9"/><text class="t" x="16" y="-52">River gauge 111</text></g>
  <g id="phones">${phones}</g>
  <g id="sweep"><path d="M40 60L-20 600H200z" fill="#e9f0ea" opacity=".07"/><g transform="translate(40 45)" fill="#e9f0ea"><rect x="-9" y="-8" width="18" height="16"/><rect x="-42" y="-6" width="28" height="12"/><rect x="14" y="-6" width="28" height="12"/></g></g>`;
}
function setRiver(v) {
  $("water").setAttribute("stroke-width", Math.min(42, 8 + 34 * v));
  $("flood").setAttribute("stroke-width", v > 1 ? 42 + (v - 1) * 330 : 0);
}

/* ---------- river chart ---------- */
function chart() {
  const c = $("chart"), d = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  if (!w || !h) return;
  c.width = w * d; c.height = h * d;
  const g = c.getContext("2d"); g.scale(d, d);
  const y = v => h - 6 - Math.min(v, 1.65) / 1.65 * (h - 14), x = i => i / 71 * (w - 4) + 2;
  g.strokeStyle = "#93a89d"; g.setLineDash([5, 5]); g.beginPath(); g.moveTo(0, y(1)); g.lineTo(w, y(1)); g.stroke(); g.setLineDash([]);
  if (level.length < 2) return;
  const o = 72 - level.length;
  g.beginPath(); level.forEach((v, i) => g[i ? "lineTo" : "moveTo"](x(i + o), y(v)));
  g.strokeStyle = "#4fa8c9"; g.lineWidth = 2.5; g.lineJoin = "round"; g.stroke();
  g.lineTo(x(71), h); g.lineTo(x(o), h); g.closePath(); g.fillStyle = "rgba(79,168,201,.16)"; g.fill();
}
addEventListener("resize", chart);

/* ---------- Figure 1 view ---------- */
const FIG = {
  110: [20, "Data acquisition and verification", [["111", "River and soil sensors"], ["113", "Satellite imagery"], ["118", "Preprocessing"], ["115", "Cryptographic edge device"], ["117", "Secure enclave (simulated)"]]],
  120: [370, "AI processing and risk prediction", [["121", "Secure ingestion gateway"], ["122", "Trusted execution (simulated)"], ["126", "CNN and LSTM model"], ["128", "Result fusion layer"], ["127", "Signed risk score"]]],
  130: [720, "Distributed ledger", [["131", "Consortium nodes"], ["134", "Transaction validation"], ["133", "Consensus (pBFT)"], ["135", "Block formation"], ["136", "Cryptographic hash chain"]]],
  140: [1070, "Automated response and mitigation", [["141", "Smart contract engine"], ["139", "Off-chain gateway"], ["142", "Alert generation (mock)"], ["143", "Fund disbursement (mock)"], ["160", "System output"]]]};
function drawFig() {
  let s = `<defs><marker id="ar" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="9" markerHeight="9" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
   <text x="20" y="36" font-size="22" font-weight="600">Fig. 1, live</text><text x="150" y="36" font-size="16">System (100). Blocks light up as this scene's data passes through them.</text>`;
  for (const [n, [x, title, parts]] of Object.entries(FIG)) {
    s += `<rect x="${x}" y="60" width="310" height="520" rx="8" fill="none" stroke="#1c211e" stroke-width="2"/>
      <text x="${x + 14}" y="90" font-size="16" font-weight="600">${n}</text><text x="${x + 50}" y="90" font-size="15" font-weight="600">${title}</text>`;
    parts.forEach(([k, t], i) => {
      const y = 112 + i * 91;
      s += `<g id="f${k}"><rect class="box" x="${x + 16}" y="${y}" width="278" height="64" rx="4"/><text x="${x + 30}" y="${y + 38}" font-size="15" font-weight="600">${k}</text><text x="${x + 68}" y="${y + 38}" font-size="16">${t}</text></g>`;
      if (i < 4) s += `<path class="flow" marker-end="url(#ar)" d="M${x + 155} ${y + 65}v24"/>`;
    });
    if (n < 140) s += `<path class="flow" marker-end="url(#ar)" d="M${x + 311} 320h37"/>`;
  }
  s += `<g id="f150"><rect class="box" x="20" y="606" width="1360" height="52" rx="4"/><text x="700" y="638" text-anchor="middle" font-size="16"><tspan font-weight="600">150</tspan>  Verified data flow channel: one persistent TLS 1.3 connection</text></g>`;
  $("fig").innerHTML = s;
}
function light(ids, alarm) {
  document.querySelectorAll("#fig g[id]").forEach(g => g.classList.remove("lit", "alarm"));
  ids.forEach(i => $("f" + i) && $("f" + i).classList.add(alarm ? "alarm" : "lit"));
}

/* ---------- small helpers ---------- */
function stage(n, text, hash, bad) {
  document.querySelectorAll(".stage").forEach(s => s.classList.remove("on", "bad"));
  $("s" + n).classList.add(bad ? "bad" : "on");
  if (text) $("o" + n).textContent = text;
  if (hash) $("h" + n).textContent = hash;
}
function stamp(title, sub, good) {
  $("stamp").innerHTML = `${esc(title)}<small>${esc(sub)}</small>`;
  $("stamp").className = "on" + (good ? " good" : "");
  $("papercap").textContent = `${title}: ${sub}`;
}
function caption(t, s) {
  $("caption").innerHTML = `<b>${esc(t)}</b><span>${esc(s)}</span>`;
  $("caption").className = t ? "on" : ""; $("papercap").textContent = t;
}
function nodes(votes = {}) {
  const word = {agree: "agrees", dissent: "forged vote", silent: "no answer"};
  $("nodes").innerHTML = NODES.map(n => {
    const v = votes[n], cls = v || (n === liar ? "liar" : "");
    return `<div class="node ${cls}">${n}<span>${v ? word[v] : n === liar ? "compromised" : "ready"}</span></div>`;
  }).join("");
}
function chain(brokenAt = null) {
  $("chain").innerHTML = history.slice(-5).map(b => {
    const cls = brokenAt === null ? "" : b.height === brokenAt ? "broken" : b.height > brokenAt ? "after" : "";
    return `<div class="block ${cls}">#${b.height}<b>${b.kind === "set_rules" ? "Rules" : b.score.toFixed(1)}</b>${b.hash.slice(0, 9)}</div>`;
  }).join("");
}
function rules(a, b) {
  $("t70").style.left = a + "%"; $("t85").style.left = b + "%";
  $("t70").firstChild.textContent = `${a} funds`; $("t85").firstChild.textContent = `${b} evacuate`;
  rules.a = a; rules.b = b;
}
function clock(h) { $("clock").textContent = `${Math.floor(h)}:${String(Math.round(h % 1 * 60)).padStart(2, "0")}`; }
function reset() {
  level = []; history = []; liar = null; rules(70, 85); setRiver(.3); chart(); nodes(); chain(); clock(0); caption("", ""); light([]);
  $("map").setAttribute("class", ""); $("spill").style.strokeWidth = 0; $("stamp").className = "";
  $("score").textContent = "–"; $("fill").style.width = 0; $("risk").dataset.l = 0; $("verdict").textContent = "waiting for data";
  $("alone").innerHTML = "Sensor alone would say <b>–</b>"; $("alone").className = "";
  $("tile").hidden = true; $("wet").textContent = $("age").textContent = "–";
  $("acts").innerHTML = '<li class="none">No action taken</li>';
  for (const n of ["110", "120"]) { $("o" + n).textContent = "Idle"; $("h" + n).textContent = ""; }
  document.querySelectorAll(".stage").forEach(s => s.classList.remove("on", "bad"));
}

/* ---------- playing events ---------- */
const SHOW = {
  async say(e) { caption(e.text, e.sub); await wait(Math.max(e.hold || 0, aloud(e.text, e.sub))); },
  async image(e) {
    $("map").classList.remove("scan"); void $("map").getBoundingClientRect(); $("map").classList.add("scan");
    $("tile").src = e.png; $("tile").hidden = false; $("wet").textContent = e.flooded_pct + "%"; $("age").textContent = "new";
    stage(110, "Satellite image hashed and signed", "sha256 " + e.hash.slice(0, 32)); light(["113", "115", "117", "150"]);
    await wait(1500);
  },
  async reading(e, warm) {
    if (e.ok) { level.push(...e.level); level = level.slice(-72); setRiver(shownRiver(level)); }
    clock(e.time); chart();
    if (warm) return wait(70);
    if (!e.ok) {
      $("map").classList.add("gbad"); stage(110, "Rejected at the gateway", e.reason, true); light(["121"], true);
      stamp("Reading rejected", e.reason); return wait(aloud("Reading rejected", e.reason));
    }
    stage(110, `Reading signed: ${e.level.at(-1).toFixed(2)} of bankfull`, "sig " + e.signature.slice(0, 40));
    light(["111", "118", "115", "117", "150"]); await wait(420);
  },
  async tamper(e) {
    const sub = `Signed value ${e.before.toFixed(2)} changed to ${e.after.toFixed(2)}`;
    stamp("Attack in transit", sub); await wait(aloud("Attack in transit", sub));
  },
  async score(e) {
    const l = e.score > rules.b ? 2 : e.score > rules.a ? 1 : 0;
    $("risk").dataset.l = l; $("score").textContent = e.score.toFixed(1); $("fill").style.width = e.score + "%";
    $("verdict").textContent = ["below thresholds", "release funds", "evacuate"][l];
    $("alone").innerHTML = `Sensor alone would say <b>${e.sensor_only.toFixed(1)}</b>`;
    $("alone").className = e.sensor_only > rules.a && e.score <= rules.a ? "hot" : "";
    $("age").textContent = e.image_age_h.toFixed(1) + " h";
    stage(120, `Score ${e.score.toFixed(1)} signed inside the enclave`, "model " + e.model.slice(0, 32));
    light(["121", "122", "126", "128", "127"]); await wait(480);
  },
  async block(e) {
    history.push(e); nodes(e.votes); chain(); stage(130); light(["131", "134", "133", "135", "136"]);
    await wait(Object.values(e.votes).includes("dissent") ? 1500 : 520);
  },
  async action(e) {
    const label = {release_funds: "Funds released", send_alert: "Evacuation alert sent", open_spillway: "Spillway opened"}[e.action];
    $("acts").querySelector(".none")?.remove();
    $("acts").insertAdjacentHTML("beforeend", `<li class="${e.action === "release_funds" ? "w" : ""}">${label} (mock)<small>${esc(e.detail)}</small></li>`);
    stage(140); light(["141", "139", {release_funds: "143", send_alert: "142"}[e.action] || "160"]);
    if (e.action === "release_funds") $("map").classList.add("paid");
    if (e.action === "send_alert") $("map").classList.add("alerting");
    if (e.action === "open_spillway") { $("map").classList.add("open"); $("spill").style.strokeWidth = 20; }
    const sub = `Score ${e.score} passed ${e.threshold}. ${e.signed_by.length} nodes signed the order.`;
    caption(label, sub); await wait(aloud(label, sub));
  },
  async refused(e) { stage(130, null, null, true); light(["134", "133"], true); stamp("Refused by every node", e.reason); await wait(aloud("Refused by every node", e.reason)); },
  async fault(e) { liar = e.node; nodes(); await wait(1500); },
  async rules(e) { rules(e.fund_release, e.evacuate); if (e.version > 1) stamp("Rule changed", `Version ${e.version}: funds at ${e.fund_release}`, true); await wait(1500); },
  async proposal(e) { $("stamp").className = ""; 
    const text = `Proposal: release funds at ${e.rules.fund_release}`, sub = `Signed by ${e.signers.join(", ")}`;
    caption(text, sub); stage(130); light(["131", "134"]); await wait(aloud(text, sub));
  },
  async history(e) {
    chain(); await wait(900); const b = history.find(x => x.height === e.height); b.score = e.after; chain(e.detected_at);
    stage(130, null, null, true); light(["136"], true);
    const text = `Block ${e.height} no longer matches its hash`;
    const sub = `Score edited from ${e.before} to ${e.after} on the ${e.node} node. ${e.clean_copies} other copies still agree.`;
    stamp(text, sub); await wait(aloud(text, sub));
  },
  async warm() { await wait(200); },
};
/* The map shows the real river. In the broken-sensor scene the gauge is wrong, so the map must not flood. */
let trueRiver = null;
const shownRiver = l => trueRiver ?? l.at(-1);

async function run(id) {
  const me = ++runId; pause(false);
  show("room"); reset(); trueRiver = id === "broken" ? .35 : null;
  document.querySelectorAll("#scenes button").forEach(b => b.classList.toggle("on", b.dataset.id === id));
  const events = await (await fetch("/api/run/" + id)).json();
  let warm = events.some(e => e.t === "warm");
  for (const e of events) {
    if (me !== runId) return false;
    if (e.t === "warm") warm = false;
    await SHOW[e.t](e, warm);
  }
  await wait(1200);
  return me === runId;
}
async function playAll() {
  for (const s of info.scenes) if (!await run(s.id)) return;
  show("results");
}
function show(which) {
  $("room").hidden = which !== "room" || paper; $("paper").hidden = which !== "room" || !paper; $("results").hidden = which !== "results";
  if (which === "results") document.querySelectorAll("#scenes button").forEach(b => b.classList.toggle("on", b.dataset.id === "results"));
  if (which === "room") chart();
}
function results() {
  const {fusion, network, cnn} = info.metrics;
  if (!fusion) { $("results").innerHTML = "<h1>What we measured</h1><p>Run scripts/train_fusion.py --final to produce the results.</p>"; return; }
  const f = fusion.test_india, n = network.results[1], c = cnn.test_india_never_seen;
  const show = v => v > 1 ? +v.toFixed(v < 10 ? 1 : 0) : v.toFixed(2);
  const bar = (label, v, max, x) => `<div class="bar ${x ? "x" : ""}"><span>${label}</span><i style="width:${100 * v / max}%"></i><b>${show(v)}</b></div>`;
  const pair = (part, key, max) => { const a = f.sensor_only[part][key], b = f.fusion[part][key], m = max || Math.max(a, b); return bar("Sensor alone", a, m, 1) + bar("With satellite", b, m); };
  const ages = [["0_3h", "Under 3 h old"], ["3_6h", "3 to 6 h old"], ["6_12h", "6 to 12 h old"], ["12_72h", "Over 12 h old"]];
  $("results").innerHTML = `<h1>What we measured</h1><p>Rivers, sensor faults and the pairing of rivers with images are simulated. The radar images are real, and these test images are from India, which the model never saw in training. The numbers show how the method behaves. They are not field accuracy.</p>
  <div class="cards"><section class="wide"><h3>Whole events: a real flood, or a gauge failing slowly in the same way?</h3><div class="ages">
    <div><h4>Telling them apart (1.0 is perfect)</h4>${pair("whole_event", "auc", 1)}</div>
    <div><h4>Real floods caught, %</h4>${pair("whole_event", "floods_caught_pct", 100)}</div>
    <div><h4>False alarms, %</h4>${pair("whole_event", "false_alarm_pct", 100)}</div>
    <div><h4>False alarms if both catch 75% of floods</h4>${pair("whole_event", "false_alarm_pct_at_75_caught", 100)}</div>
  </div><p>${f.fusion.whole_event.floods.toLocaleString()} of each, followed for 8 hours with a new satellite image every 3 hours. "Caught" and "false alarm" mean the score crossed 70 at any point.</p></section>
  <section class="wide"><h3>The older the image, the less it helps</h3><div class="ages">${ages.map(([k, t]) => `<div><h4>Image ${t.toLowerCase()}</h4>${pair("critical_" + k, "auc", 1)}</div>`).join("")}</div><p>Single moments when the gauge already reads above bankfull. 0.5 is guessing, 1.0 is perfect. An old image was often taken before the river spilled.</p></section>
  <section><h3>Reading radar images from a new country</h3>${bar("Flooded or dry", c.flooded_vs_dry_auc, 1)}${bar("Outline (IoU)", c.flood_iou, 1)}<p>${c.tiles} tiles, 1.0 is perfect. It misread ${c.dry_tiles_misread_pct}% of dry tiles and missed ${c.flooded_tiles_missed_pct}% of flooded ones.</p></section>
  <section><h3>Time per message, ms</h3>${bar("Reconnecting", n.reconnecting_ms_per_message, n.reconnecting_ms_per_message, 1)}${bar("One connection", n.persistent_ms_per_message, n.reconnecting_ms_per_message)}<p>${n.time_saved_pct}% less time over an emulated ${n.round_trip_ms} ms round trip.</p></section></div>`;
}
(async () => {
  drawMap(); drawFig(); reset();
  info = await (await fetch("/api/scenes")).json();
  $("scenes").innerHTML = info.scenes.map(s => `<button data-id="${s.id}">${s.title}<small>claims ${s.claims}</small></button>`).join("") + '<button data-id="results">Results<small>measured</small></button>';
  results();
  $("scenes").onclick = e => { const b = e.target.closest("button"); if (!b) return; if (b.dataset.id === "results") { runId++; show("results"); } else run(b.dataset.id); };
  $("all").onclick = playAll;
  $("pause").onclick = () => pause(!paused);
  /* Let go of a clicked button, so Space pauses instead of pressing it again. */
  addEventListener("click", e => { if (e.detail) e.target.closest("button")?.blur(); });
  addEventListener("keydown", e => {
    if (e.code !== "Space" || e.repeat || e.target.closest?.("button")) return;
    e.preventDefault(); pause(!paused);
  });
  $("view").onclick = () => { paper = !paper; $("view").textContent = paper ? "Control room" : "Figure 1 view"; $("view").setAttribute("aria-pressed", paper); if ($("results").hidden) show("room"); };
  if (params.get("scene")) run(params.get("scene"));
})();
