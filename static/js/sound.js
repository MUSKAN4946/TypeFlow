(function () {
  const KEY = "tf-sound";
  const TYPES = { click: "Click", soft: "Soft", typewriter: "Typewriter", bubble: "Bubble" };
  const prefs = { on: true, vol: 0.5, type: "click", err: true };
  try { Object.assign(prefs, JSON.parse(TF.store.get(KEY) || "{}")); } catch (e) {}
  if (!TYPES[prefs.type]) prefs.type = "click";
  prefs.vol = Math.min(1, Math.max(0, Number(prefs.vol) || 0));

  let ctx = null, master = null, noise = null;

  /* Browsers only allow audio after a user gesture, so the context is created on the first tap or key. */
  function ensure() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!ctx) {
      try { ctx = new AC(); } catch (e) { return null; }
      master = ctx.createGain();
      master.connect(ctx.destination);
      const len = Math.floor(ctx.sampleRate * 0.1);
      noise = ctx.createBuffer(1, len, ctx.sampleRate);
      const d = noise.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    }
    if (ctx.state !== "running") ctx.resume().catch(() => {});
    return ctx;
  }
    /* Unlock audio on the very first tap or key. A silent buffer is played because
     iPhone Safari only treats audio as unlocked after something has actually played. */
  function unlock() {
    if (!prefs.on) return;
    const c = ensure();
    if (!c) return;
    try {
      const s = c.createBufferSource();
      s.buffer = c.createBuffer(1, 1, 22050);
      s.connect(c.destination);
      s.start(0);
    } catch (e) {}
  }
  ["pointerdown", "touchstart", "touchend", "keydown", "click"].forEach(ev =>
    window.addEventListener(ev, unlock, { passive: true, capture: true }));

  /* ---------- sound building blocks ---------- */
  function burst(t, o) {      // short noise "tick"
    const src = ctx.createBufferSource();
    src.buffer = noise;
    const f = ctx.createBiquadFilter();
    f.type = "bandpass"; f.frequency.value = o.freq; f.Q.value = o.q || 1;
    const g = ctx.createGain();
    g.gain.setValueAtTime(o.gain, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
    src.connect(f); f.connect(g); g.connect(master);
    src.start(t); src.stop(t + o.dur + 0.02);
  }
  function tone(t, o) {       // short pitched blip
    const osc = ctx.createOscillator();
    osc.type = o.wave || "sine";
    osc.frequency.setValueAtTime(o.from, t);
    if (o.to && o.to !== o.from) osc.frequency.exponentialRampToValueAtTime(o.to, t + o.dur);
    const g = ctx.createGain();
    g.gain.setValueAtTime(o.gain, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
    osc.connect(g); g.connect(master);
    osc.start(t); osc.stop(t + o.dur + 0.02);
  }

  /* v = small random pitch change so repeated keys do not sound robotic */
  const VOICES = {
    click: {
      key:   (t, v) => { burst(t, { freq: 2600 * v, q: 0.8, dur: 0.03, gain: 0.9 }); tone(t, { from: 180 * v, to: 90, dur: 0.04, gain: 0.35 }); },
      space: (t, v) => { burst(t, { freq: 1800 * v, q: 0.8, dur: 0.045, gain: 0.9 }); tone(t, { from: 130 * v, to: 60, dur: 0.07, gain: 0.5 }); },
      back:  (t, v) => { burst(t, { freq: 3200 * v, q: 0.8, dur: 0.02, gain: 0.5 }); }
    },
    soft: {
      key:   (t, v) => tone(t, { from: 520 * v, to: 260, dur: 0.05, gain: 0.4 }),
      space: (t, v) => tone(t, { from: 380 * v, to: 190, dur: 0.07, gain: 0.45 }),
      back:  (t, v) => tone(t, { from: 640 * v, to: 400, dur: 0.04, gain: 0.3 })
    },
    typewriter: {
      key:   (t, v) => { burst(t, { freq: 1400 * v, q: 1.2, dur: 0.04, gain: 1 }); tone(t, { from: 1900 * v, to: 1500, dur: 0.015, gain: 0.12, wave: "square" }); },
      space: (t, v) => { burst(t, { freq: 900 * v, q: 1, dur: 0.08, gain: 1 }); tone(t, { from: 300 * v, to: 150, dur: 0.08, gain: 0.4 }); },
      back:  (t, v) => { burst(t, { freq: 2000 * v, q: 1, dur: 0.03, gain: 0.6 }); }
    },
    bubble: {
      key:   (t, v) => tone(t, { from: 420 * v, to: 900 * v, dur: 0.07, gain: 0.35 }),
      space: (t, v) => tone(t, { from: 300 * v, to: 700 * v, dur: 0.09, gain: 0.4 }),
      back:  (t, v) => tone(t, { from: 700 * v, to: 350 * v, dur: 0.05, gain: 0.3 })
    }
  };
  const errorSound = t => { tone(t, { from: 170, to: 110, dur: 0.14, gain: 0.5, wave: "triangle" }); };
  const doneSound = t => { [660, 880, 1320].forEach((f, i) => tone(t + i * 0.1, { from: f, dur: 0.2, gain: 0.3 })); };

  function play(kind) {
    if (!prefs.on || prefs.vol <= 0) return;
    const c = ensure();
    if (!c) return;
    const go = () => {
      const t = c.currentTime + 0.001;
      master.gain.value = prefs.vol * 0.8;
      try {
        if (kind === "done") return doneSound(t);
        if (kind === "error" && prefs.err) return errorSound(t);
        const k = kind === "error" ? "key" : kind;   // wrong-key sound off: play the normal key sound
        VOICES[prefs.type][k](t, 0.92 + Math.random() * 0.16);
      } catch (e) { console.warn("TypeFlow sound error:", e); }
    };
    if (c.state === "running") go();
    else c.resume().then(go).catch(() => {});   // wait until the browser allows audio
  }

  /* ---------- settings panel (used on Practice and Settings pages) ---------- */
  function save() {
    TF.store.set(KEY, JSON.stringify(prefs));
    window.dispatchEvent(new Event("tf-sound"));
  }
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function row(label, control) {
    const r = el("div", "snd-row");
    r.append(el("span", "", label), control);
    return r;
  }
  function toggle(value, onChange) {
    const b = el("button", "snd-switch" + (value ? " on" : ""));
    b.type = "button";
    b.setAttribute("role", "switch");
    b.setAttribute("aria-checked", String(!!value));
    b.appendChild(el("i"));
    b.onclick = () => {
      const v = !b.classList.contains("on");
      b.classList.toggle("on", v);
      b.setAttribute("aria-checked", String(v));
      onChange(v);
    };
    return b;
  }

  function panel() {
    const box = el("div", "snd-panel");
    box.appendChild(row("Typing sounds", toggle(prefs.on, v => { prefs.on = v; save(); if (v) play("key"); })));

    const types = el("div", "snd-types");
    Object.entries(TYPES).forEach(([k, label]) => {
      const c = el("button", "snd-chip" + (k === prefs.type ? " active" : ""), label);
      c.type = "button"; c.dataset.k = k;
      c.onclick = () => {
        prefs.type = k; save();
        types.querySelectorAll(".snd-chip").forEach(x => x.classList.toggle("active", x.dataset.k === k));
        play("key");
      };
      types.appendChild(c);
    });
    const styleBlock = el("div", "snd-block");
    styleBlock.append(el("span", "snd-label", "Sound style"), types);
    box.appendChild(styleBlock);

    const vol = el("input", "snd-range");
    vol.type = "range"; vol.min = 0; vol.max = 100; vol.value = Math.round(prefs.vol * 100);
    vol.setAttribute("aria-label", "Volume");
    vol.oninput = () => { prefs.vol = vol.value / 100; save(); };
    vol.onchange = () => play("key");
    box.appendChild(row("Volume", vol));

    box.appendChild(row("Wrong-key sound", toggle(prefs.err, v => { prefs.err = v; save(); if (v) play("error"); })));
    box.appendChild(el("p", "snd-note", "Tap the typing area once to enable audio on phones. On iPhone, turn off the silent switch."));
    return box;
  }

  TF.sound = { play, panel, prefs, state: () => (ctx ? ctx.state : "not created") };
})();