const $ = id => document.getElementById(id);
const OPTIONS = { sprint: [15, 30, 60, 120], goal: [10, 25, 50, 100], paragraph: ["short", "medium", "long"], code: ["short", "medium", "long"], daily: [] };
const TITLES = { sprint: ["Sprint", "fa-bolt"], goal: ["Goal", "fa-bullseye"], paragraph: ["Paragraph", "fa-align-left"], code: ["Code", "fa-code"], daily: ["Daily", "fa-calendar-day"] };
const DEFAULT = { sprint: "30", goal: "25", paragraph: "short", code: "short", daily: "today" };
const LANGS = { python: "Python", js: "JavaScript", sql: "SQL", html: "HTML" };
const PERIODS = [["all", "All time"], ["month", "Last 30 days"], ["week", "Last 7 days"]];
const SUBS = { all: "Top typists by best WPM", month: "Best WPM in the last 30 days", week: "Best WPM in the last 7 days" };

let mode = "sprint", option = "30", lang = "python", period = "all";
let scope = "global";
if (location.hash === "#daily") { mode = "daily"; option = "today"; }

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

// Python keeps the plain option; other code languages are saved as "js-short", "sql-medium", ...
const optionValue = () => (mode === "code" && lang !== "python" ? lang + "-" + option : option);

function renderTabs() {
  const m = $("modes"); m.replaceChildren();
  Object.keys(TITLES).forEach(k => {
    const b = el("button", "mbtn" + (k === mode ? " active" : ""));
    const i = el("i", TITLES[k][1].includes("brands") ? TITLES[k][1] : "fa-solid " + TITLES[k][1]);
    b.append(i, document.createTextNode(TITLES[k][0]));
    b.onclick = () => { mode = k; option = DEFAULT[k]; history.replaceState(null, "", k === "daily" ? "#daily" : "/leaderboard"); renderTabs(); load(); };
    m.appendChild(b);
  });

  const o = $("opts"); o.replaceChildren();
  if (mode === "code") {
    Object.entries(LANGS).forEach(([k, v]) => {
      const b = el("button", "obtn" + (k === lang ? " active" : ""), v);
      b.onclick = () => { lang = k; renderTabs(); load(); };
      o.appendChild(b);
    });
    o.appendChild(el("span", "sep"));
  }
  OPTIONS[mode].forEach(v => {
    const b = el("button", "obtn" + (String(v) === option ? " active" : ""), v + (mode === "sprint" ? "s" : ""));
    b.onclick = () => { option = String(v); renderTabs(); load(); };
    o.appendChild(b);
  });

  const p = $("periods"); p.replaceChildren();
  p.classList.toggle("hidden", mode === "daily");
  PERIODS.forEach(([k, label]) => {
    const b = el("button", "pbtn" + (k === period ? " active" : ""), label);
    b.onclick = () => { period = k; renderTabs(); load(); };
    p.appendChild(b);
  });

  const sc = $("scopes"); sc.replaceChildren();
  sc.classList.toggle("hidden", !TF.token());
  [["global", "Everyone"], ["friends", "Friends"]].forEach(([k, label]) => {
    const b = el("button", "pbtn" + (k === scope ? " active" : ""), label);
    b.onclick = () => { scope = k; renderTabs(); load(); };
    sc.appendChild(b);
  });


  $("play").href = mode === "daily" ? "/practice#daily" : "/practice";
  $("play").lastChild.textContent = mode === "daily" ? " Play today's challenge" : " Play this mode";
  $("lb-sub").textContent = mode === "daily"
    ? "Today's challenge · same text for everyone · resets at 00:00 UTC"
    : SUBS[period];
}

async function load() {
  const box = $("board");
  box.replaceChildren(el("p", "muted center", "Loading..."));
  try {
    const headers = TF.token() ? { Authorization: "Bearer " + TF.token() } : {};
    const res = await fetch("/api/leaderboard?mode=" + mode + "&option=" + encodeURIComponent(optionValue()) + "&period=" + period + "&scope=" + scope, { headers });
    if (res.status === 401 && scope === "friends") {   // login expired: fall back to everyone
      TF.clearAuth(); scope = "global"; renderTabs(); return load();
    }
    if (!res.ok) throw new Error();
    render(await res.json());
  } catch (e) {
    box.replaceChildren(el("p", "muted center", "Could not load the leaderboard. Is the server running?"));
  }
}

function render(rows) {
  const box = $("board"); box.replaceChildren();
  if (!rows.length) {
    const d = el("div", "empty glass");
    d.append(el("i", "fa-solid fa-ranking-star"), el("h3", "", "No scores yet"), el("p", "muted", "Be the first one on the board!"));
    box.appendChild(d); return;
  }
  const me = TF.user();

  const pod = el("div", "podium");
  rows.slice(0, 3).forEach((r, i) => {
    const c = el("div", "pod glass r" + (i + 1));
    if (me && me.id === r.user_id) c.classList.add("me");
    c.style.animationDelay = i * 0.1 + "s";
    c.append(
      el("i", "fa-solid " + (i === 0 ? "fa-crown" : "fa-medal")),
      el("div", "pname", r.name),
      el("b", "pwpm grad", String(r.wpm)),
      el("span", "muted", "wpm · " + r.accuracy + "% acc · " + r.tests + (r.tests === 1 ? " test" : " tests"))
    );
    pod.appendChild(c);
  });
  box.appendChild(pod);

  if (rows.length > 3) {
    const card = el("div", "glass table-card");
    const t = el("table");
    const head = el("tr");
    ["#", "Typist", "WPM", "Accuracy", "Tests"].forEach(h => head.appendChild(el("th", "", h)));
    const thead = el("thead"); thead.appendChild(head); t.appendChild(thead);
    const tb = el("tbody");
    rows.slice(3).forEach(r => {
      const tr = el("tr", me && me.id === r.user_id ? "me" : "");
      tr.append(el("td", "rank", String(r.rank)), el("td", "", r.name),
        el("td", "num", String(r.wpm)), el("td", "num", r.accuracy + "%"), el("td", "num", String(r.tests)));
      tb.appendChild(tr);
    });
    t.appendChild(tb); card.appendChild(t); box.appendChild(card);
  }
}

renderTabs();
load();