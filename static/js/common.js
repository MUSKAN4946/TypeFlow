(function () {
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
    del(k) { try { localStorage.removeItem(k); } catch (e) {} }
  };
  const root = document.documentElement;
  root.dataset.theme = store.get("tf-theme") ||
    (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");

  const TF = window.TF = {
    store,
    token: () => store.get("tf-token"),
    user() { try { return JSON.parse(store.get("tf-user") || "null"); } catch (e) { return null; } },
    setAuth(t, u) { store.set("tf-token", t); store.set("tf-user", JSON.stringify(u)); },
    clearAuth() { store.del("tf-token"); store.del("tf-user"); },
    logout() { TF.clearAuth(); location.href = "/"; },
    toast(msg) {
      let t = document.getElementById("toast");
      if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
      t.textContent = msg; t.classList.add("show");
      clearTimeout(TF._t); TF._t = setTimeout(() => t.classList.remove("show"), 2400);
    },
    setTheme(t) {
      root.dataset.theme = t; store.set("tf-theme", t); paintToggle();
      window.dispatchEvent(new Event("tf-theme"));
    }
  };

  function paintToggle() {
    const b = document.getElementById("theme-toggle");
    if (!b) return;
    b.innerHTML = '<i class="fa-solid ' + (root.dataset.theme === "dark" ? "fa-sun" : "fa-moon") + '"></i>';
    b.title = root.dataset.theme === "dark" ? "Switch to light mode" : "Switch to dark mode";
  }

  function paintAuth() {
    const box = document.getElementById("nav-auth");
    if (!box) return;
    box.replaceChildren();
    const u = TF.user();
    if (!u || !TF.token()) {
      const a = document.createElement("a");
      a.href = "/auth"; a.className = "btn primary sm"; a.textContent = "Log in";
      box.appendChild(a); return;
    }
    const chip = document.createElement("div"); chip.className = "user-chip";
    const av = document.createElement("span"); av.className = "avatar"; av.textContent = (u.name || "?")[0].toUpperCase();
    const nm = document.createElement("span"); nm.className = "uname"; nm.textContent = (u.name || "").split(" ")[0];
    const out = document.createElement("button"); out.className = "icon-btn"; out.title = "Log out";
    out.innerHTML = '<i class="fa-solid fa-right-from-bracket"></i>'; out.onclick = TF.logout;
    av.style.cursor = "pointer"; nm.style.cursor = "pointer";
    av.onclick = nm.onclick = () => (location.href = "/profile");
    chip.append(av, nm, out); box.appendChild(chip);
  }

  document.addEventListener("DOMContentLoaded", () => {
    paintToggle(); paintAuth();
    const tb = document.getElementById("theme-toggle");
    if (tb) tb.addEventListener("click", () => TF.setTheme(root.dataset.theme === "dark" ? "light" : "dark"));
    document.querySelectorAll("[data-soon]").forEach(el =>
      el.addEventListener("click", e => { e.preventDefault(); TF.toast("Coming soon 🚀"); }));
    if (TF.token()) {
      fetch("/api/me", { headers: { Authorization: "Bearer " + TF.token() } })
        .then(r => { if (r.status === 401) { TF.clearAuth(); paintAuth(); } })
        .catch(() => {});
    }
  });
})();



/* ---------- PWA: service worker + Install button ---------- */
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

let deferredInstall = null;
window.addEventListener("beforeinstallprompt", e => {
  e.preventDefault();
  deferredInstall = e;
  const right = document.querySelector(".nav-right");
  if (!right || document.getElementById("install-btn")) return;
  const b = document.createElement("button");
  b.id = "install-btn"; b.className = "btn ghost sm";
  b.innerHTML = '<i class="fa-solid fa-download"></i> Install app';
  b.onclick = async () => {
    if (!deferredInstall) return;
    deferredInstall.prompt();
    await deferredInstall.userChoice;
    deferredInstall = null; b.remove();
  };
  right.prepend(b);
});
window.addEventListener("appinstalled", () => {
  const b = document.getElementById("install-btn"); if (b) b.remove();
  if (window.TF) TF.toast("TypeFlow installed 🎉");
});