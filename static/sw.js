const CACHE = "typeflow-v6";   // naya version chahiye to v2, v3 kar dena

const SHELL = [
  "/", "/practice", "/leaderboard", "/auth", "/profile", "/offline",  "/friends", "/settings",  "/race", "/static/css/race.css", "/static/js/race.js",
  "/static/css/friends.css", "/static/js/friends.js",
  "/static/css/base.css", "/static/css/practice.css", "/static/css/auth.css",
  "/static/css/profile.css", "/static/css/leaderboard.css",
  "/static/js/common.js", "/static/js/practice.js", "/static/js/auth.js",
  "/static/js/profile.js", "/static/js/leaderboard.js",
  "/static/icons/icon-192.png", "/static/icons/icon-512.png",
  "/static/js/sound.js", "/static/css/sound.css",
];

self.addEventListener("install", e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => Promise.all(SHELL.map(url => c.add(url).catch(() => {}))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function networkFirst(req, fallbackUrl) {
  return fetch(req)
    .then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
      return res;
    })
    .catch(() =>
      caches.match(req, { ignoreSearch: true }).then(r => r || (fallbackUrl ? caches.match(fallbackUrl) : Response.error()))
    );
}

function staleWhileRevalidate(req) {
  return caches.match(req).then(cached => {
    const net = fetch(req)
      .then(res => {
        if (res && (res.ok || res.type === "opaque")) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
        return res;
      })
      .catch(() => cached);
    return cached || net;
  });
}

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  if (url.origin === location.origin && url.pathname.startsWith("/api/")) return;  // API kabhi cache nahi hogi

  if (req.mode === "navigate") { e.respondWith(networkFirst(req, "/offline")); return; }
  if (url.origin === location.origin) { e.respondWith(networkFirst(req)); return; }
  e.respondWith(staleWhileRevalidate(req));   // fonts, icons, chart.js (CDN)
});