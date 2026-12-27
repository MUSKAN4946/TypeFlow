const $ = id => document.getElementById(id);
if (!TF.token()) location.replace("/auth");

let page = 1, query = "", per = 25, total = 0, timer = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

async function api(path, method = "GET") {
  const res = await fetch(path, { method, headers: { Authorization: "Bearer " + TF.token() } });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) { TF.clearAuth(); location.replace("/auth"); throw new Error("Session expired."); }
  if (res.status === 404 && path === "/api/admin/stats") { location.replace("/"); throw new Error("Not an admin."); }
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong.");
  return data;
}

async function loadStats() {
  const s = await api("/api/admin/stats");
  $("s-users").textContent = s.users;
  $("s-verified").textContent = s.verified;
  $("s-blocked").textContent = s.blocked;
  $("s-new").textContent = s.new_7d;
  $("s-results").textContent = s.results;
  $("s-today").textContent = s.today;
}

function action(label, cls, fn, confirmText) {
  const b = el("button", "btn sm " + cls, label);
  b.onclick = async () => {
    if (confirmText && !confirm(confirmText)) return;
    b.disabled = true;
    try { await fn(); await refresh(); }
    catch (e) { TF.toast(e.message); b.disabled = false; }
  };
  return b;
}

function userRow(u) {
  const tr = el("tr");

  const who = el("td");
  who.append(el("div", "u-name", u.name), el("div", "u-mail", u.email));

  const st = el("td");
  if (u.admin) st.appendChild(el("span", "tag adm", "admin"));
  st.appendChild(el("span", "tag " + (u.verified ? "ok" : "dim"), u.verified ? "verified" : "unverified"));
  if (u.blocked) st.appendChild(el("span", "tag bad", "blocked"));

  const joined = new Date(u.joined).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  const acts = el("td");
  const box = el("div", "a-act");
  if (!u.admin) {
    if (u.blocked) box.appendChild(action("Unblock", "ghost", () => api("/api/admin/users/" + u.id + "/unblock", "POST")));
    else box.appendChild(action("Block", "ghost", () => api("/api/admin/users/" + u.id + "/block", "POST"),
      "Block " + u.email + "? They will be logged out of the API, cannot log in and disappear from leaderboards."));
    box.appendChild(action("Reset scores", "ghost", () => api("/api/admin/users/" + u.id + "/results", "DELETE"),
      "Delete all " + u.tests + " scores of " + u.email + "? This cannot be undone."));
    box.appendChild(action("Delete", "ghost warn", () => api("/api/admin/users/" + u.id, "DELETE"),
      "Permanently delete the account " + u.email + " and everything that belongs to it? This cannot be undone."));
  } else {
    box.appendChild(el("span", "muted", "-"));
  }
  acts.appendChild(box);

  tr.append(who, st, el("td", "num", String(u.tests)), el("td", "", joined), acts);
  return tr;
}

async function loadUsers() {
  const d = await api("/api/admin/users?q=" + encodeURIComponent(query) + "&page=" + page);
  total = d.total; per = d.per; page = d.page;
  const body = $("rows"); body.replaceChildren();
  if (!d.users.length) {
    const tr = el("tr"), td = el("td", "empty-row", "No users found.");
    td.colSpan = 5; tr.appendChild(td); body.appendChild(tr);
  } else {
    d.users.forEach(u => body.appendChild(userRow(u)));
  }
  const pages = Math.max(1, Math.ceil(total / per));
  $("count").textContent = total + (total === 1 ? " user" : " users");
  $("pageinfo").textContent = "Page " + page + " of " + pages;
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= pages;
}

async function refresh() { await Promise.all([loadStats(), loadUsers()]); }

$("q").addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(() => { query = $("q").value.trim(); page = 1; loadUsers().catch(e => TF.toast(e.message)); }, 300);
});
$("prev").addEventListener("click", () => { page--; loadUsers().catch(e => TF.toast(e.message)); });
$("next").addEventListener("click", () => { page++; loadUsers().catch(e => TF.toast(e.message)); });

(async () => {
  try {
    await refresh();
    $("loading").classList.add("hidden");
    $("content").classList.remove("hidden");
  } catch (e) {
    if (e instanceof TypeError) $("loading").textContent = "Cannot reach the server.";
  }
})();