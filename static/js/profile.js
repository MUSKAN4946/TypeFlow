const $ = id => document.getElementById(id);
const NAMES = { sprint: "Sprint", goal: "Goal", paragraph: "Paragraph", code: "Python", daily: "Daily" };
let chart = null, data = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
const pad = n => String(n).padStart(2, "0");
const dayKey = d => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
const dayNum = d => Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5);
const LANG_NAMES = { js: "JavaScript", sql: "SQL", html: "HTML" };
const modeLabel = (m, o) => {
  if (m === "code") {
    const [l, len] = o.includes("-") ? o.split("-") : ["python", o];
    return (LANG_NAMES[l] || "Python") + " " + len;
  }
  return NAMES[m] + " " + o + (m === "sprint" ? "s" : "");
};

function fmtTime(s) {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? h + "h " + m + "m" : m ? m + "m" : s + "s";
}

async function load() {
  if (!TF.token()) { location.replace("/auth"); return; }
  try {
    const res = await fetch("/api/profile", { headers: { Authorization: "Bearer " + TF.token() } });
    if (res.status === 401) { TF.clearAuth(); location.replace("/auth"); return; }
    if (!res.ok) throw new Error();
    data = await res.json();
  } catch (e) {
    $("loading").textContent = "Could not load profile. Is the server running?";
    return;
  }
  $("loading").classList.add("hidden");
  $("content").classList.remove("hidden");
  render();
}

function render() {
  const u = data.user, t = data.totals;
  $("p-av").textContent = (u.name || "?")[0].toUpperCase();
  $("p-name").textContent = u.name;
  $("p-email").textContent = u.email;
  $("p-joined").textContent = "Joined " + new Date(u.joined).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });

  $("t-tests").textContent = t.tests;
  $("t-best").textContent = t.best_wpm;
  $("t-avg").textContent = t.avg_wpm;
  $("t-acc").textContent = t.avg_accuracy + "%";
  $("t-time").textContent = fmtTime(t.seconds);

  const days = new Map();
  data.activity.forEach(iso => { const k = dayKey(new Date(iso)); days.set(k, (days.get(k) || 0) + 1); });
  renderStreaks(days);
  renderHeat(days);

  if (!t.tests) { $("empty").classList.remove("hidden"); }
  renderBests();
  renderRecent();
  renderBadges();
  drawChart();
}

function renderStreaks(days) {
  const nums = [...days.keys()].map(k => { const [y, m, d] = k.split("-").map(Number); return dayNum(new Date(y, m - 1, d)); }).sort((a, b) => a - b);
  const set = new Set(nums);
  let longest = 0, run = 0, prev = null;
  nums.forEach(n => { run = prev !== null && n === prev + 1 ? run + 1 : 1; longest = Math.max(longest, run); prev = n; });
  const today = dayNum(new Date());
  let cur = 0, d = set.has(today) ? today : today - 1;   // aaj type nahi kiya to kal se ginte hain
  while (set.has(d)) { cur++; d--; }
  $("st-cur").textContent = cur;
  $("st-best").textContent = longest;
}

function level(n) { return n >= 7 ? 4 : n >= 4 ? 3 : n >= 2 ? 2 : n >= 1 ? 1 : 0; }

function renderHeat(days) {
  const heat = $("heat"), months = $("months");
  heat.replaceChildren(); months.replaceChildren();
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate() - (52 * 7 + today.getDay()));
  let total = 0, lastMonth = -1;
  for (let w = 0; w < 53; w++) {
    const sun = new Date(start.getFullYear(), start.getMonth(), start.getDate() + w * 7);
    if (sun.getMonth() !== lastMonth) {
      const s = el("span", "", sun.toLocaleString(undefined, { month: "short" }));
      s.style.gridColumn = String(w + 1);
      months.appendChild(s); lastMonth = sun.getMonth();
    }
    for (let i = 0; i < 7; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + w * 7 + i);
      const c = el("i", "cell");
      if (d > today) c.classList.add("future");
      else {
        const n = days.get(dayKey(d)) || 0;
        total += n;
        c.classList.add("l" + level(n));
        c.title = n + (n === 1 ? " test" : " tests") + " on " + d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
      }
      heat.appendChild(c);
    }
  }
  $("act-sub").textContent = total + " tests in the last year";
  const sc = $("heat-scroll"); sc.scrollLeft = sc.scrollWidth;
}

function renderBests() {
  const box = $("bests"); box.replaceChildren();
  if (!data.bests.length) { box.appendChild(el("span", "muted", "Your personal bests will show up here.")); return; }
  data.bests.forEach(b => {
    const d = el("div", "best");
    const v = el("b", "", String(b.wpm));
    v.appendChild(el("small", "", "wpm"));
    d.append(el("span", "", modeLabel(b.mode, b.option)), v, el("small", "", b.accuracy + "% acc"));
    box.appendChild(d);
  });
}

function renderRecent() {
  const body = $("recent"); body.replaceChildren();
  if (!data.recent.length) {
    const tr = el("tr"); const td = el("td", "muted", "No tests yet."); td.colSpan = 5; tr.appendChild(td); body.appendChild(tr); return;
  }
  data.recent.forEach(r => {
    const tr = el("tr");
    tr.append(
      el("td", "", modeLabel(r.mode, r.option)),
      el("td", "num", String(r.wpm)),
      el("td", "num", r.accuracy + "%"),
      el("td", "num", r.consistency + "%"),
      el("td", "muted", new Date(r.at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }))
    );
    body.appendChild(tr);
  });
}



function renderBadges() {
  const box = $("badges"); box.replaceChildren();
  const list = data.badges || [];
  $("badge-sub").textContent = list.filter(b => b.earned).length + " / " + list.length + " unlocked";
  [...list].sort((a, b) => b.earned - a.earned).forEach(b => {
    const d = el("div", "badge " + (b.earned ? "earned" : "locked"));
    const ic = el("div", "bi"); ic.appendChild(el("i", b.icon));
    d.append(ic, el("b", "", b.name), el("span", "", b.desc));
    if (b.earned) {
      const t = el("i", "fa-solid fa-circle-check tick");
      d.appendChild(t);
    } else {
      const bar = el("div", "bar"), fill = el("i");
      fill.style.width = Math.round(b.value / b.target * 100) + "%";
      bar.appendChild(fill);
      d.append(bar, el("small", "", b.value + " / " + b.target));
    }
    box.appendChild(d);
  });
}






function drawChart() {
  if (!data || typeof Chart === "undefined" || !data.history.length) return;
  const css = getComputedStyle(document.documentElement);
  const a = css.getPropertyValue("--a").trim(), b = css.getPropertyValue("--b").trim();
  const muted = css.getPropertyValue("--muted").trim(), dim = css.getPropertyValue("--dim").trim();
  const ctx = $("chart").getContext("2d");
  const grad = ctx.createLinearGradient(0, 0, 0, 260);
  grad.addColorStop(0, a + "55"); grad.addColorStop(1, a + "00");
  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: "line",
    data: {
      labels: data.history.map((h, i) => i + 1),
      datasets: [
        { label: "wpm", data: data.history.map(h => h.wpm), borderColor: a, backgroundColor: grad, fill: true, tension: .35, borderWidth: 3, pointRadius: 3, pointBackgroundColor: b, yAxisID: "y" },
        { label: "accuracy %", data: data.history.map(h => h.accuracy), borderColor: dim, borderDash: [6, 5], tension: .35, borderWidth: 2, pointRadius: 0, yAxisID: "y1" }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { labels: { color: muted, usePointStyle: true, boxWidth: 8 } } },
      scales: {
        x: { ticks: { color: muted }, grid: { display: false }, title: { display: true, text: "test number", color: muted } },
        y: { beginAtZero: true, ticks: { color: muted }, grid: { color: dim + "44" } },
        y1: { position: "right", min: 0, max: 100, ticks: { color: muted }, grid: { display: false } }
      }
    }
  });
}
window.addEventListener("tf-theme", drawChart);

load();