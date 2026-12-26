/* TypeFlow: practice page (Time, Goal, Paragraph, Code, Daily) */

const WORDS = "the be to of and a in that have it for not on with he as you do at this but his by from they we say her she or an will my one all would there their what so up out if about who get which go me when make can like time no just him know take people into year your good some could them see other than then now look only come its over think also back after use two how our work first well way even new want because any these give day most us hold old around write long part turn real seem might place mean help line same follow large move live thing great little world house point right big high small night found still learn plant cover food sun four between state keep never last let thought city tree cross farm hard start story far sea draw left late run while press close life few north open example begin always those both paper together group often important until children side feet car mile walk white began grow took river carry once book hear stop without second later miss idea enough eat face watch".split(" ");

const PARAS = {
  short: [
    "Practice makes progress, and progress makes confidence in everything you build.",
    "Small steps every single day lead to big results over a long period of time.",
    "Focus on accuracy first and the speed will follow naturally as you improve."
  ],
  medium: [
    "A good developer is not someone who never makes mistakes, but someone who learns from every bug and writes better code the next day.",
    "Typing fast is a skill built through patience. Keep your eyes on the words, relax your hands, and let the rhythm come to you."
  ],
  long: [
    "The keyboard is a tool and typing is a craft. When you practice with care, your fingers learn the shape of every word, and soon you stop thinking about the keys at all. That is when real flow begins, and the words simply appear on the screen as fast as you can think them.",
    "Python is loved for its readable syntax and its huge community. From small scripts to large web applications, it lets developers turn ideas into working software quickly, and that is exactly why so many beginners choose it as their first language."
  ]
};

const CODE = {
  python: [
    "def add(a, b): return a + b",
    "for i in range(5): print(i * 2)",
    "nums = [x ** 2 for x in range(10)]",
    "print(f'Hello, {name}!')",
    "user = {'name': 'Muskan', 'role': 'dev'}",
    "total = sum(n for n in nums if n % 2 == 0)",
    "squares = list(map(lambda x: x * x, nums))",
    "import random; print(random.choice(nums))",
    "if score >= 90 and passed: print('great')",
    "class Dog: sound = 'woof'",
    "data = sorted(items, key=len, reverse=True)",
    "app = FastAPI(title='TypeFlow')"
  ],
  js: [
    "const add = (a, b) => a + b;",
    "let doubled = [1, 2, 3].map(n => n * 2);",
    "console.log(`Hello, ${name}!`);",
    "for (let i = 0; i < 5; i++) console.log(i);",
    "const user = { name: 'Muskan', role: 'dev' };",
    "document.getElementById('app').textContent = 'Hi';",
    "const total = nums.reduce((s, n) => s + n, 0);",
    "fetch('/api/health').then(r => r.json());",
    "if (score >= 90 && passed) alert('great');",
    "const evens = nums.filter(n => n % 2 === 0);",
    "btn.addEventListener('click', () => count++);",
    "export default function App() { return null; }"
  ],
  sql: [
    "SELECT name, age FROM users WHERE age > 18;",
    "INSERT INTO users (name, email) VALUES ('Muskan', 'm@mail.com');",
    "UPDATE users SET age = 22 WHERE id = 1;",
    "DELETE FROM results WHERE wpm < 10;",
    "SELECT COUNT(*) FROM results GROUP BY user_id;",
    "SELECT u.name, r.wpm FROM users u JOIN results r ON r.user_id = u.id;",
    "CREATE TABLE users (id INT PRIMARY KEY, name TEXT);",
    "SELECT * FROM results ORDER BY wpm DESC LIMIT 10;",
    "SELECT AVG(accuracy) FROM results WHERE mode = 'sprint';",
    "ALTER TABLE users ADD COLUMN city VARCHAR(50);"
  ],
  html: [
    '<div class="card"><h1>Hello</h1></div>',
    '<a href="/practice" class="btn">Start</a>',
    '<input type="text" placeholder="Your name">',
    '<img src="logo.png" alt="TypeFlow logo">',
    '<ul><li>One</li><li>Two</li></ul>',
    '<button id="go" onclick="start()">Go</button>',
    '<link rel="stylesheet" href="style.css">',
    '<meta name="viewport" content="width=device-width">',
    '<form method="post" action="/login"></form>',
    '<p class="muted">Type faster. Flow better.</p>'
  ]
};

const OPTIONS = { sprint: [15, 30, 60, 120], goal: [10, 25, 50, 100], paragraph: ["short", "medium", "long"], code: ["short", "medium", "long"], daily: ["today"] };
const NAMES = { sprint: "Time", goal: "Goal", paragraph: "Paragraph", code: "Code", daily: "Daily challenge" };
const LANGS = { python: "Python", js: "JavaScript", sql: "SQL", html: "HTML" };

// Daily challenge: one paragraph per day, the same for everybody (UTC date)
const DAILY = [
  "Every expert was once a beginner who refused to quit. Keep showing up, keep typing, and one day the words will flow without effort.",
  "Good code is simple code. Write it clearly, test it early, and leave small notes for the person who will read it tomorrow, because that person is often you.",
  "Speed is the by-product of accuracy. Slow down, hit every key with care, and your fingers will quietly build the rhythm that makes you fast.",
  "A journey of a thousand commits begins with a single line of code. Push every day, learn from every error, and watch your progress grow.",
  "The best way to predict the future is to build it. Open your editor, pick a small idea, and turn it into something real before the day ends.",
  "Debugging is like being a detective in a crime story where you are also the culprit. Stay calm, read the error, and follow the clues one by one.",
  "Consistency beats intensity. Twenty focused minutes every day will take you much further than a single long session once a month.",
  "Python reads almost like plain English, which makes it a friendly place to start and a powerful place to stay for years of learning and building.",
  "Great projects are not built in a day. They are built by people who return to the keyboard each morning and make things a little better.",
  "Type with a calm mind and relaxed shoulders. Tension slows the fingers, while a steady breath and a light touch keep the rhythm smooth."
];
const todayStr = () => new Date().toISOString().slice(0, 10);
const dailyText = () => DAILY[Math.floor(Date.now() / 864e5) % DAILY.length];

const $ = id => document.getElementById(id);
const on = (id, ev, fn) => { const e = $(id); if (e) e.addEventListener(ev, fn); };   // safe even if an element is missing
const snd = kind => { try { if (window.TF && TF.sound) TF.sound.play(kind); } catch (e) {} };
const wordsEl = $("words"), caret = $("caret"), input = $("input"), card = $("card");
const rand = a => a[Math.floor(Math.random() * a.length)];
const shuffle = a => [...a].sort(() => Math.random() - 0.5);

/* ---------- config ---------- */
const cfg = { mode: "sprint", sprint: 30, goal: 25, paragraph: "short", code: "short", daily: "today", lang: "python", punct: false, nums: false };
try { Object.assign(cfg, JSON.parse(TF.store.get("tf-cfg") || "{}")); } catch (e) {}
if (!OPTIONS[cfg.mode]) cfg.mode = "sprint";
if (location.hash === "#daily") cfg.mode = "daily";
if (!CODE[cfg.lang]) cfg.lang = "python";
const saveCfg = () => TF.store.set("tf-cfg", JSON.stringify(cfg));

/* ---------- state ---------- */
let words = [], typed = [], wordIdx = 0, miss = {};
let started = false, finished = false, timer = null, startTime = 0, timeLeft = 0;
let keystrokes = 0, correctKeys = 0, errors = 0;
let samples = [], sampleT = 0, prevAll = 0, prevErr = 0, chart = null;

const isFixed = () => cfg.mode !== "sprint";

/* ---------- words ---------- */
function genWords(n) {
  const out = [];
  for (let i = 0; i < n; i++) out.push(cfg.nums && Math.random() < 0.15 ? String(Math.floor(Math.random() * 1000)) : rand(WORDS));
  if (cfg.punct) {
    let cap = true;
    out.forEach((w, i) => {
      if (/^[a-z]/.test(w) && cap) { w = w[0].toUpperCase() + w.slice(1); cap = false; }
      const r = Math.random();
      if (r < 0.08) { w += "."; cap = true; } else if (r < 0.2) w += ","; else if (r < 0.23) { w += "?"; cap = true; }
      out[i] = w;
    });
  }
  return out;
}

function buildWords() {
  if (cfg.mode === "sprint") words = genWords(120);
  else if (cfg.mode === "goal") words = genWords(cfg.goal);
  else if (cfg.mode === "daily") words = dailyText().split(" ");
  else if (cfg.mode === "paragraph") words = rand(PARAS[cfg.paragraph]).split(" ");
  else words = shuffle(CODE[cfg.lang]).slice(0, { short: 1, medium: 2, long: 3 }[cfg.code]).join(" ").split(" ");
}

function makeWord(w) {
  const s = document.createElement("span");
  s.className = "word";
  for (const c of w) { const l = document.createElement("span"); l.className = "letter"; l.textContent = c; s.appendChild(l); }
  return s;
}

/* ---------- init ---------- */
function init(same) {
  clearInterval(timer);
  started = finished = false; wordIdx = 0; keystrokes = correctKeys = errors = 0;
  miss = {}; samples = []; sampleT = 0; prevAll = prevErr = 0;
  if (same !== true) buildWords();
  typed = words.map(() => "");
  wordsEl.replaceChildren(...words.map(makeWord));
  wordsEl.style.transform = "translateY(0)";
  document.body.classList.remove("typing");
  $("result").classList.add("hidden");
  $("test").classList.remove("hidden");
  $("s-wpm").textContent = "0"; $("s-acc").textContent = "100%"; $("bar").style.width = "0";
  syncInput();
  setMain(); updateCaret(); focusInput();
}
const focusInput = () => input.focus({ preventScroll: true });

function setMain() {
  if (cfg.mode === "sprint") { $("s-lbl").textContent = "Time"; $("s-main").textContent = started ? timeLeft : cfg.sprint; }
  else { $("s-lbl").textContent = "Words"; $("s-main").textContent = wordIdx + "/" + words.length; }
}
function setBar(el) {
  const p = cfg.mode === "sprint" ? (el || 0) / cfg.sprint : wordIdx / words.length;
  $("bar").style.width = Math.min(100, p * 100) + "%";
}
const accuracy = () => keystrokes ? Math.round(correctKeys / keystrokes * 100) : 100;

// What gets saved to the server and used for personal bests. Python keeps the plain option.
function optionKey() {
  if (cfg.mode === "daily") return todayStr();
  const v = String(cfg[cfg.mode]);
  return cfg.mode === "code" && cfg.lang !== "python" ? cfg.lang + "-" + v : v;
}

/* ---------- caret ---------- */
function updateCaret() {
  const wEl = wordsEl.children[wordIdx];
  if (!wEl) return;
  const LH = wEl.offsetHeight;
  const base = wordsEl.getBoundingClientRect();
  const letters = wEl.children, t = typed[wordIdx].length;
  const x = t < letters.length ? letters[t].getBoundingClientRect().left : letters[letters.length - 1].getBoundingClientRect().right;
  const top = wEl.getBoundingClientRect().top - base.top;
  const line = Math.round(top / LH);
  const shift = line >= 2 ? (line - 1) * LH : 0;
  wordsEl.style.transform = "translateY(" + (-shift) + "px)";
  caret.style.left = (x - base.left) + "px";
  caret.style.top = (top - shift + (LH - caret.offsetHeight) / 2) + "px";
}

function paintWord(i) {
  const wEl = wordsEl.children[i], target = words[i], got = typed[i];
  wEl.querySelectorAll(".extra").forEach(e => e.remove());
  wEl.querySelectorAll(".letter").forEach((el, k) => {
    el.className = "letter";
    if (k < got.length) el.classList.add(got[k] === target[k] ? "correct" : "incorrect");
  });
  for (let k = target.length; k < got.length; k++) {
    const s = document.createElement("span");
    s.className = "letter extra"; s.textContent = got[k]; wEl.appendChild(s);
  }
}

/* ---------- stats ---------- */
function calc(el) {
  let wpmChars = 0, correct = 0, incorrect = 0, extra = 0, missed = 0, spaces = 0;
  for (let i = 0; i <= wordIdx && i < words.length; i++) {
    const w = words[i], g = typed[i], done = i < wordIdx;
    if (!done && !g) continue;
    let ok = 0;
    for (let k = 0; k < Math.max(w.length, g.length); k++) {
      if (k < g.length && k < w.length) { if (g[k] === w[k]) { correct++; ok++; } else incorrect++; }
      else if (k >= w.length) extra++;
      else if (done) missed++;
    }
    if (done) { spaces++; if (g === w) wpmChars += w.length + 1; } else wpmChars += ok;
  }
  const mins = Math.max(el, 1) / 60;
  const all = correct + incorrect + extra + spaces;
  return { wpm: Math.round(wpmChars / 5 / mins), raw: Math.round(all / 5 / mins), all, correct, incorrect, extra, missed };
}

function addSample(t) {
  const c = calc(t), dt = Math.max(t - sampleT, 0.1);
  samples.push({ t: samples.length + 1, wpm: c.wpm, raw: Math.round((c.all - prevAll) * 12 / dt), err: errors - prevErr });
  prevAll = c.all; prevErr = errors; sampleT = t;
}

/* ---------- flow ---------- */
function startTest() {
  started = true; startTime = performance.now(); timeLeft = cfg.sprint;
  document.body.classList.add("typing");
  timer = setInterval(tick, 100);
}

function tick() {
  const el = (performance.now() - startTime) / 1000;
  if (cfg.mode === "sprint") timeLeft = Math.max(0, Math.ceil(cfg.sprint - el));
  if (el - sampleT >= 1) addSample(el);
  $("s-wpm").textContent = calc(el).wpm;
  $("s-acc").textContent = accuracy() + "%";
  setMain(); setBar(el);
  if (cfg.mode === "sprint" && el >= cfg.sprint) finish();
}

function countUp(el, to, suffix = "") {
  const t0 = performance.now();
  const step = now => {
    const p = Math.min((now - t0) / 900, 1);
    el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3))) + suffix;
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function finish() {
  if (finished) return;
  finished = true; clearInterval(timer);
  snd("done");
  let el = (performance.now() - startTime) / 1000;
  if (cfg.mode === "sprint") el = cfg.sprint;
  if (el - sampleT > 0.2) addSample(el);
  const c = calc(el), acc = accuracy();

  const raws = samples.map(s => s.raw);
  const mean = raws.reduce((a, b) => a + b, 0) / (raws.length || 1);
  const sd = Math.sqrt(raws.reduce((a, b) => a + (b - mean) ** 2, 0) / (raws.length || 1));
  const cons = mean > 0 ? Math.max(0, Math.round(100 * (1 - sd / mean))) : 0;

  document.body.classList.remove("typing");
  $("test").classList.add("hidden");
  $("result").classList.remove("hidden");
  input.blur();

  countUp($("r-wpm"), c.wpm); countUp($("r-acc"), acc, "%");
  $("r-raw").textContent = c.raw;
  $("r-cons").textContent = cons + "%";
  $("r-chars").textContent = c.correct + "/" + c.incorrect + "/" + c.extra + "/" + c.missed;
  $("r-time").textContent = Math.round(el) + "s";
  const label = cfg.mode === "code" ? LANGS[cfg.lang] + " code" : NAMES[cfg.mode];
  $("res-sub").textContent = label + " · " + cfg[cfg.mode] + (cfg.mode === "sprint" ? "s" : "") + (cfg.mode === "code" ? "" : " · english");
  $("res-title").textContent = c.wpm < 20 ? "Warming up 🌱" : c.wpm < 40 ? "Good start 👍" : c.wpm < 60 ? "Nice speed 🚀" : c.wpm < 80 ? "Fast fingers ⚡" : "Lightning! 🔥";

  // personal best (guest: kept in this browser, logged in: decided by the server)
  const loggedIn = !!(TF.user() && TF.token());
  $("res-badge").classList.add("hidden");
  if (!loggedIn) {
    const key = "tf-pb-" + cfg.mode + "-" + optionKey();
    const best = parseInt(TF.store.get(key) || "0");
    if (c.wpm > best && c.wpm > 0) {
      TF.store.set(key, String(c.wpm));
      $("res-badge").classList.remove("hidden");
      confetti();
    }
  }

  // weak keys
  const box = $("weak"); box.replaceChildren();
  const top = Object.entries(miss).sort((a, b) => b[1] - a[1]).slice(0, 6);
  if (!top.length) { const s = document.createElement("span"); s.className = "muted"; s.textContent = "No mistakes. Perfect run! 🎯"; box.appendChild(s); }
  top.forEach(([k, n]) => {
    const s = document.createElement("span"); s.className = "key";
    const kb = document.createElement("kbd"); kb.textContent = k;
    const i = document.createElement("i"); i.textContent = "×" + n;
    s.append(kb, i); box.appendChild(s);
  });

  // save card
  const sc = $("save-card"); sc.replaceChildren();
  if (loggedIn) {
    if (keystrokes > 0) saveResult(c, acc, cons, el);
  } else {
    const p = document.createElement("span");
    p.textContent = "Log in to save your results, build a streak and track progress.";
    const a = document.createElement("a"); a.href = "/auth"; a.className = "btn primary sm"; a.textContent = "Log in";
    sc.append(p, a);
  }
  drawChart();
}

async function saveResult(c, acc, cons, el) {
  const sc = $("save-card");
  const msg = document.createElement("span");
  msg.textContent = "Saving your result...";
  sc.replaceChildren(msg);
  try {
    const res = await fetch("/api/results", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + TF.token() },
      body: JSON.stringify({
        mode: cfg.mode, option: optionKey(),
        wpm: c.wpm, raw: c.raw, accuracy: acc, consistency: cons,
        duration: Math.max(0.1, Math.round(el * 10) / 10)
      })
    });
    if (res.status === 401) {
      TF.clearAuth();
      msg.textContent = "Session expired. Please log in again to save results.";
      const a = document.createElement("a"); a.href = "/auth"; a.className = "btn primary sm"; a.textContent = "Log in";
      sc.append(a); return;
    }
    const data = await res.json();
    if (!res.ok) throw new Error("save failed");
    msg.textContent = "Saved to your profile ✓";
    const a = document.createElement("a"); a.href = "/profile"; a.className = "btn ghost sm"; a.textContent = "View profile";
    sc.append(a);
    if (data.is_pb) { $("res-badge").classList.remove("hidden"); confetti(); }
  } catch (e) {
    msg.textContent = "Could not save this result. Check your connection.";
  }
}

function drawChart() {
  if (typeof Chart === "undefined") return;
  const css = getComputedStyle(document.documentElement);
  const a = css.getPropertyValue("--a").trim(), b = css.getPropertyValue("--b").trim();
  const muted = css.getPropertyValue("--muted").trim(), bad = css.getPropertyValue("--bad").trim(), dim = css.getPropertyValue("--dim").trim();
  const ctx = $("chart").getContext("2d");
  const grad = ctx.createLinearGradient(0, 0, 0, 250);
  grad.addColorStop(0, a + "55"); grad.addColorStop(1, a + "00");
  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: "line",
    data: {
      labels: samples.map(s => s.t),
      datasets: [
        { label: "wpm", data: samples.map(s => s.wpm), borderColor: a, backgroundColor: grad, fill: true, tension: .35, pointRadius: 3, borderWidth: 3, pointBackgroundColor: b },
        { label: "raw", data: samples.map(s => s.raw), borderColor: dim, tension: .35, pointRadius: 0, borderWidth: 2, borderDash: [6, 5] },
        { label: "errors", data: samples.map(s => s.err > 0 ? s.wpm : null), showLine: false, pointStyle: "crossRot", pointRadius: 6, pointBorderColor: bad, pointBorderWidth: 2 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { labels: { color: muted, usePointStyle: true, boxWidth: 8 } } },
      scales: {
        x: { ticks: { color: muted }, grid: { display: false }, title: { display: true, text: "seconds", color: muted } },
        y: { beginAtZero: true, ticks: { color: muted }, grid: { color: dim + "44" }, title: { display: true, text: "wpm", color: muted } }
      }
    }
  });
}
window.addEventListener("tf-theme", () => { if (!$("result").classList.contains("hidden")) drawChart(); });

function confetti() {
  const c = $("confetti"), ctx = c.getContext("2d");
  c.width = innerWidth; c.height = innerHeight;
  const cols = ["#7c5cff", "#22d3ee", "#fbbf24", "#fb4b6a", "#34d399"];
  const ps = Array.from({ length: 140 }, () => ({
    x: innerWidth / 2, y: innerHeight * 0.35, vx: (Math.random() - .5) * 16, vy: Math.random() * -14 - 4,
    s: Math.random() * 7 + 4, c: rand(cols), r: Math.random() * 6, vr: (Math.random() - .5) * .4
  }));
  let f = 0;
  (function loop() {
    ctx.clearRect(0, 0, c.width, c.height);
    ps.forEach(p => {
      p.vy += .35; p.x += p.vx; p.y += p.vy; p.r += p.vr;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c;
      ctx.fillRect(-p.s / 2, -p.s / 2, p.s, p.s * .6); ctx.restore();
    });
    if (++f < 150) requestAnimationFrame(loop); else ctx.clearRect(0, 0, c.width, c.height);
  })();
}

/* ---------- typing actions ---------- */
function typeChar(ch) {
  if (finished) return;
  if (!started) startTest();
  keystrokes++;
  const target = words[wordIdx], len = typed[wordIdx].length;
  if (len < target.length && ch === target[len]) { correctKeys++; snd("key"); }
  else {
    errors++;
    if (len < target.length) miss[target[len]] = (miss[target[len]] || 0) + 1;
    snd("error");
  }
  if (len < target.length + 10) typed[wordIdx] += ch;
  paintWord(wordIdx); bump();
  if (isFixed() && wordIdx === words.length - 1 && typed[wordIdx].length >= target.length) finish();
}

function typeSpace() {
  if (finished || !started || typed[wordIdx] === "") return;
  if (isFixed() && wordIdx === words.length - 1) { finish(); return; }
  keystrokes++; correctKeys++;
  snd("space");
  wordsEl.children[wordIdx].classList.toggle("error", typed[wordIdx] !== words[wordIdx]);
  wordIdx++;
  if (cfg.mode === "sprint" && words.length - wordIdx < 40)
    genWords(60).forEach(w => { words.push(w); typed.push(""); wordsEl.appendChild(makeWord(w)); });
  bump();
}

function typeBackspace() {
  if (finished || !started) return;
  snd("back");
  if (typed[wordIdx] === "") {
    if (wordIdx === 0 || typed[wordIdx - 1] === words[wordIdx - 1]) return;
    wordIdx--; wordsEl.children[wordIdx].classList.remove("error");
  } else { typed[wordIdx] = typed[wordIdx].slice(0, -1); paintWord(wordIdx); }
  bump();
}

function bump() {
  updateCaret(); setMain();
  if (started) setBar((performance.now() - startTime) / 1000);
  caret.classList.add("typing");
  clearTimeout(bump.t); bump.t = setTimeout(() => caret.classList.remove("typing"), 500);
}

/* ---------- ONE typing path for desktop and phones ----------
   The hidden box always holds: one invisible character + the letters typed in the current word.
   - the invisible character gives Backspace something to delete on phones when the word is empty
   - after every change the box is compared with our own state, so dead keys, autocorrect and IMEs all work */
const SENT = "\u200b";

function syncInput() {
  const want = SENT + (typed[wordIdx] || "");
  if (input.value !== want) input.value = want;
  try { input.setSelectionRange(want.length, want.length); } catch (e) {}
}

function applyWord(txt) {
  if (finished) return;
  const have = typed[wordIdx];
  let k = 0;
  while (k < have.length && k < txt.length && have[k] === txt[k]) k++;
  while (typed[wordIdx].length > k) {            // remove letters that are no longer in the box
    const before = typed[wordIdx].length;
    typeBackspace();
    if (typed[wordIdx].length === before) break;
  }
  for (const ch of txt.slice(k)) typeChar(ch);   // add the new letters
}

input.addEventListener("input", () => {
  if (finished) { syncInput(); return; }
  if (input.value.charAt(0) !== SENT) {          // the invisible character was deleted = Backspace on an empty word
    typeBackspace();
    syncInput();
    return;
  }
  let cur = input.value.slice(1).split(SENT).join("");
  for (let guard = 0; guard < 60; guard++) {
    const sp = cur.indexOf(" ");
    applyWord(sp === -1 ? cur : cur.slice(0, sp));
    if (sp === -1) break;
    typeSpace();
    cur = cur.slice(sp + 1);
  }
  syncInput();
});
input.addEventListener("focus", syncInput);
input.addEventListener("paste", e => e.preventDefault());
input.addEventListener("drop", e => e.preventDefault());

card.addEventListener("click", focusInput);
input.addEventListener("focus", () => card.classList.add("focused"));
input.addEventListener("blur", () => card.classList.remove("focused"));

document.addEventListener("keydown", e => {
  if (e.key === "Tab") { e.preventDefault(); init(); return; }
  if (e.key === "Enter" && finished) { e.preventDefault(); init(); return; }
  if (e.key === "Escape") { input.blur(); return; }
  if (!finished && e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && document.activeElement !== input) focusInput();
});
document.addEventListener("mousemove", () => document.body.classList.remove("typing"));
window.addEventListener("resize", () => { updateCaret(); moveInd(); });

/* ---------- controls ---------- */
function moveInd() {
  const b = document.querySelector("#seg-mode button.active"), ind = $("seg-ind");
  if (!b || !ind) return;
  ind.style.width = b.offsetWidth + "px";
  ind.style.transform = "translateX(" + b.offsetLeft + "px)";
}

function renderConfig() {
  document.querySelectorAll("#seg-mode button").forEach(b => b.classList.toggle("active", b.dataset.mode === cfg.mode));
  $("chips").innerHTML = OPTIONS[cfg.mode].map(v =>
    '<button class="chip' + (String(v) === String(cfg[cfg.mode]) ? " active" : "") + '" data-v="' + v + '">' + v + (cfg.mode === "sprint" ? "s" : "") + "</button>").join("");
  $("toggles").classList.toggle("hidden", ["paragraph", "code", "daily"].includes(cfg.mode));
  $("t-punct").classList.toggle("active", cfg.punct);
  $("t-num").classList.toggle("active", cfg.nums);
  const langs = $("langs");
  if (langs) {
    langs.classList.toggle("hidden", cfg.mode !== "code");
    langs.innerHTML = Object.entries(LANGS).map(([k, v]) =>
      '<button class="chip' + (k === cfg.lang ? " active" : "") + '" data-l="' + k + '">' + v + "</button>").join("");
  }
  moveInd();
}

document.querySelectorAll("#seg-mode button").forEach(b => b.addEventListener("click", () => {
  cfg.mode = b.dataset.mode; saveCfg(); renderConfig(); init();
}));
on("chips", "click", e => {
  const b = e.target.closest(".chip"); if (!b) return;
  cfg[cfg.mode] = isNaN(b.dataset.v) ? b.dataset.v : parseInt(b.dataset.v);
  saveCfg(); renderConfig(); init();
});
on("langs", "click", e => {
  const b = e.target.closest(".chip"); if (!b) return;
  cfg.lang = b.dataset.l; saveCfg(); renderConfig(); init();
});
on("t-punct", "click", () => { cfg.punct = !cfg.punct; saveCfg(); renderConfig(); init(); });
on("t-num", "click", () => { cfg.nums = !cfg.nums; saveCfg(); renderConfig(); init(); });
on("restart", "click", () => init());
on("next", "click", () => init());
on("repeat", "click", () => init(true));

/* on-screen Back button (touch devices only) */
on("bksp", "mousedown", e => e.preventDefault());
on("bksp", "click", () => { typeBackspace(); syncInput(); focusInput(); });

/* ---------- sound panel ---------- */
const sndPop = $("snd-pop");
if (sndPop && window.TF && TF.sound) {
  sndPop.appendChild(TF.sound.panel());
  on("snd-btn", "click", e => { e.stopPropagation(); sndPop.classList.toggle("hidden"); });
  document.addEventListener("click", e => { if (!e.target.closest(".snd-wrap")) sndPop.classList.add("hidden"); });
  const paintSnd = () => {
    const b = $("snd-btn");
    if (b) b.innerHTML = '<i class="fa-solid ' + (TF.sound.prefs.on ? "fa-volume-high" : "fa-volume-xmark") + '"></i>';
  };
  window.addEventListener("tf-sound", paintSnd);
  paintSnd();
}

/* ---------- start ---------- */
renderConfig();
init();
if (document.fonts) document.fonts.ready.then(() => { updateCaret(); moveInd(); });
