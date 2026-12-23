const $ = id => document.getElementById(id);
if (!TF.token()) location.replace("/auth");

let ws = null, me = null, room = null, text = "", typed = "";
let spans = [], sentPos = -1, lastSend = 0, pending = null, leaving = false;

function el(tag, cls, txt) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt !== undefined) e.textContent = txt;
  return e;
}
function send(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); }
function view(name) {
  ["menu", "lobby", "race", "done"].forEach(v => $("v-" + v).classList.toggle("hidden", v !== name));
}
const mePlayer = () => (room && me ? room.players.find(p => p.id === me.id) : null);
const isHost = () => !!(room && me && room.host_id === me.id);

/* ---------- connection ---------- */
function connect() {
  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  ws = new WebSocket(proto + location.host + "/ws/race");
  ws.onopen = () => send({ type: "auth", token: TF.token() });
  ws.onmessage = e => {
    let m; try { m = JSON.parse(e.data); } catch (_) { return; }
    onMessage(m);
  };
  ws.onclose = () => {
    if (leaving) return;
    $("conn-text").textContent = me
      ? "Connection lost. Reconnect to start a new race."
      : "Could not connect. The server may be waking up, or please log in again.";
    $("conn").classList.remove("hidden");
    $("b-create").disabled = true; $("b-join").disabled = true;
  };
}

function onMessage(m) {
  if (m.type === "hello") {
    me = m;
    $("status").textContent = "Connected as " + m.name;
    $("b-create").disabled = false; $("b-join").disabled = false;
    const c = location.hash.replace("#", "").toUpperCase();
    if (/^[A-Z]{4}$/.test(c)) send({ type: "join", code: c });   // opened from an invite link
  } else if (m.type === "error") {
    TF.toast(m.message);
  } else if (m.type === "room") {
    onRoom(m);
  }
}

/* ---------- room state ---------- */
function onRoom(r) {
  const was = room ? room.state : null;
  room = r;
  if (r.text) text = r.text;
  if (location.hash !== "#" + r.code) history.replaceState(null, "", "#" + r.code);

  if (r.state === "lobby") { view("lobby"); renderLobby(); }
  else if (r.state === "countdown") {
    view("race"); renderLanes();
    $("race-text").replaceChildren(); $("my-status").classList.add("hidden");
    $("count").textContent = r.count; $("count").classList.remove("hidden");
  } else if (r.state === "racing") {
    view("race");
    if (was !== "racing") startRace();
    renderLanes(); checkFinished();
  } else if (r.state === "done") { view("done"); renderDone(); }
}

function renderLobby() {
  $("l-code").textContent = room.code;
  $("l-count").textContent = room.players.length + "/4";
  const box = $("l-players"); box.replaceChildren();
  room.players.forEach(p => {
    const row = el("div", "prow");
    row.append(el("span", "avatar", p.name[0].toUpperCase()), el("span", "nm", p.name + (p.id === me.id ? " (you)" : "")));
    if (p.id === room.host_id) row.appendChild(el("span", "tag", "👑 host"));
    box.appendChild(row);
  });
  const host = isHost();
  $("b-start").classList.toggle("hidden", !host);
  $("b-start").disabled = room.players.length < 2;
  $("l-hint").textContent = host
    ? (room.players.length < 2 ? "Waiting for at least one more player..." : "Everyone ready? Press Start.")
    : "Waiting for the host to start the race...";
}

function renderLanes() {
  const box = $("lanes"); box.replaceChildren();
  room.players.forEach(p => {
    const lane = el("div", "lane" + (p.id === me.id ? " me" : "") + (p.finished ? " done" : ""));
    const top = el("div", "lane-top");
    const pct = room.total ? Math.round(p.pos / room.total * 100) : 0;
    top.append(el("b", "", p.name + (p.id === me.id ? " (you)" : "")),
      el("span", "", p.finished ? "#" + p.place + " · " + p.wpm + " wpm" : pct + "%"));
    const track = el("div", "track"), fill = el("div", "fill");
    fill.style.width = (room.total ? p.pos / room.total * 100 : 0) + "%";
    track.appendChild(fill); lane.append(top, track); box.appendChild(lane);
  });
}

function renderDone() {
  const list = $("d-list"); list.replaceChildren();
  const sorted = [...room.players].sort((a, b) =>
    (b.finished - a.finished) || (a.finished ? a.place - b.place : b.pos - a.pos));
  sorted.forEach((p, i) => {
    const row = el("div", "rank" + (p.finished && p.place === 1 ? " first" : "") + (p.id === me.id ? " me" : ""));
    const medal = p.finished ? (p.place === 1 ? "🥇" : p.place === 2 ? "🥈" : p.place === 3 ? "🥉" : "#" + p.place) : "-";
    row.append(el("span", "pos", medal), el("span", "nm", p.name + (p.id === me.id ? " (you)" : "")),
      el("span", "w", p.finished ? p.wpm + " wpm" : "DNF " + Math.round(p.pos / room.total * 100) + "%"));
    list.appendChild(row);
  });
  $("b-again").classList.toggle("hidden", !isHost());
  $("d-hint").textContent = isHost() ? "" : "Waiting for the host to start another race...";
}

/* ---------- typing ---------- */
function startRace() {
  typed = ""; sentPos = -1; lastSend = 0;
  $("input").value = ""; $("input").disabled = false;
  $("count").classList.add("hidden"); $("my-status").classList.add("hidden");
  const box = $("race-text"); box.replaceChildren(); spans = [];
  for (const ch of text) { const s = el("span", "ch", ch); box.appendChild(s); spans.push(s); }
  paint(); $("input").focus();
}

function correctPrefix() {
  let i = 0;
  while (i < typed.length && i < text.length && typed[i] === text[i]) i++;
  return i;
}

function paint() {
  const pre = correctPrefix();
  spans.forEach((s, i) => {
    s.className = "ch" + (i < pre ? " ok" : i < typed.length ? " bad" : i === typed.length ? " cur" : "");
  });
}

function sendProgress(force) {
  const now = performance.now();
  if (!force && now - lastSend < 120) {            // throttle, but never lose the last keystroke
    clearTimeout(pending); pending = setTimeout(() => sendProgress(true), 130); return;
  }
  const pos = correctPrefix();
  lastSend = now;
  if (pos !== sentPos) { sentPos = pos; send({ type: "progress", pos }); }
}

function checkFinished() {
  const p = mePlayer();
  if (p && p.finished) {
    $("input").disabled = true;
    const s = $("my-status");
    s.textContent = "You finished #" + p.place + " with " + p.wpm + " wpm. Waiting for the others...";
    s.classList.remove("hidden");
  }
}

$("input").addEventListener("input", () => {
  const inp = $("input"), p = mePlayer();
  if (!room || room.state !== "racing" || !p || p.finished) { inp.value = typed; return; }
  typed = inp.value.slice(0, text.length);
  inp.value = typed;
  paint();
  sendProgress(typed === text);
});
$("input").addEventListener("paste", e => e.preventDefault());
$("input").addEventListener("drop", e => e.preventDefault());
$("r-card").addEventListener("click", () => { if (!$("input").disabled) $("input").focus(); });

/* ---------- buttons ---------- */
function leave() {
  leaving = true;
  if (ws) ws.close();
  history.replaceState(null, "", "/race");
  location.reload();
}

$("b-create").addEventListener("click", () => send({ type: "create" }));
$("b-join").addEventListener("click", () => {
  const c = $("code").value.trim().toUpperCase();
  if (!/^[A-Z]{4}$/.test(c)) return TF.toast("Enter the 4-letter room code.");
  send({ type: "join", code: c });
});
$("code").addEventListener("keydown", e => { if (e.key === "Enter") $("b-join").click(); });
$("code").addEventListener("paste", e => {
  e.preventDefault();
  const raw = (e.clipboardData || window.clipboardData).getData("text").trim();
  const m = raw.match(/#([A-Za-z]{4})\s*$/) || raw.match(/^([A-Za-z]{4})$/);
  if (m) $("code").value = m[1].toUpperCase();
  else TF.toast("That does not look like a room code or invite link.");
});
$("b-start").addEventListener("click", () => send({ type: "start" }));
$("b-again").addEventListener("click", () => send({ type: "again" }));
$("b-leave1").addEventListener("click", leave);
$("b-leave2").addEventListener("click", leave);
$("reload").addEventListener("click", () => location.reload());
$("b-copy").addEventListener("click", async () => {
  const link = location.origin + "/race#" + room.code;
  try { await navigator.clipboard.writeText(link); TF.toast("Invite link copied!"); }
  catch (_) { TF.toast("Copy this link: " + link); }
});

const pre = location.hash.replace("#", "");
if (/^[A-Za-z]{4}$/.test(pre)) $("code").value = pre.toUpperCase();
connect();