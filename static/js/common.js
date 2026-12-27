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
        if (u.admin) {
      const ad = document.createElement("a");
      ad.href = "/admin"; ad.className = "btn ghost sm"; ad.textContent = "Admin";
      chip.appendChild(ad);
    }
    chip.append(av, nm, out); box.appendChild(chip);
  }




    function buildTabbar() {
    const skip = ["/auth", "/offline", "/forgot", "/reset", "/verify", "/admin"];
    if (skip.includes(location.pathname) || document.getElementById("tabbar")) return;
    const items = [
      ["/practice", "fa-keyboard", "Practice"],
      ["/leaderboard", "fa-trophy", "Ranks"],
      ["/race", "fa-flag-checkered", "Race"],
      ["/friends", "fa-user-group", "Friends"],
      ["/profile", "fa-user", "Profile"]
    ];
    const nav = document.createElement("nav");
    nav.id = "tabbar"; nav.className = "tabbar"; nav.setAttribute("aria-label", "Main");
    items.forEach(([href, icon, label]) => {
      const a = document.createElement("a");
      a.href = href;
      if (location.pathname === href) a.className = "on";
      const i = document.createElement("i"); i.className = "fa-solid " + icon;
      const s = document.createElement("span"); s.textContent = label;
      a.append(i, s); nav.appendChild(a);
    });
    document.body.appendChild(nav);
    document.body.classList.add("has-tabbar");
  }








  document.addEventListener("DOMContentLoaded", () => {
    paintToggle(); paintAuth();
    buildTabbar();
    const tb = document.getElementById("theme-toggle");
    if (tb) tb.addEventListener("click", () => TF.setTheme(root.dataset.theme === "dark" ? "light" : "dark"));
    document.querySelectorAll("[data-soon]").forEach(el =>
      el.addEventListener("click", e => { e.preventDefault(); TF.toast("Coming soon 🚀"); }));
    if (TF.token()) {
            fetch("/api/me", { headers: { Authorization: "Bearer " + TF.token() } })
        .then(r => {
          if (r.status === 401 || r.status === 403) { TF.clearAuth(); paintAuth(); return null; }
          return r.ok ? r.json() : null;
        })
        .then(u => { if (u) { TF.setAuth(TF.token(), u); paintAuth(); } })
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