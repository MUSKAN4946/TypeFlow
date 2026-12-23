const $ = id => document.getElementById(id);

if (!TF.token()) location.replace("/auth");

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

async function api(path, method = "GET", body) {
  const opts = { method, headers: { Authorization: "Bearer " + TF.token() } };
  if (body) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) { TF.clearAuth(); location.replace("/auth"); throw new Error("Session expired."); }
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
  return data;
}

function showMsg(text, ok) {
  const m = $("m-add");
  m.textContent = text;
  m.className = "msg show " + (ok ? "ok" : "err");
}

function row(name, actions) {
  const r = el("div", "frow");
  r.append(el("span", "avatar", (name || "?")[0].toUpperCase()), el("span", "fname", name));
  const box = el("div", "fact");
  actions.forEach(([label, cls, fn]) => {
    const b = el("button", "btn sm " + cls, label);
    b.onclick = async () => {
      b.disabled = true;
      try { await fn(); await load(); }
      catch (e) { TF.toast(e.message); b.disabled = false; }
    };
    box.appendChild(b);
  });
  r.appendChild(box);
  return r;
}

function fill(id, countId, items, emptyText, actionsFor) {
  const box = $(id); box.replaceChildren();
  $(countId).textContent = items.length;
  if (!items.length) { box.appendChild(el("p", "empty-line", emptyText)); return; }
  items.forEach(i => box.appendChild(row(i.name, actionsFor(i))));
}

async function load() {
  try {
    const d = await api("/api/friends");
    fill("incoming", "c-in", d.incoming, "No pending requests.", i => [
      ["Accept", "primary", () => api("/api/friends/" + i.id + "/accept", "POST")],
      ["Decline", "ghost", () => api("/api/friends/" + i.id, "DELETE")]
    ]);
    fill("friends", "c-fr", d.friends, "No friends yet. Send a request above!", i => [
      ["Remove", "ghost", () => api("/api/friends/" + i.id, "DELETE")]
    ]);
    fill("outgoing", "c-out", d.outgoing, "You have no sent requests.", i => [
      ["Cancel", "ghost", () => api("/api/friends/" + i.id, "DELETE")]
    ]);
  } catch (e) {
    TF.toast(e instanceof TypeError ? "Cannot reach the server." : e.message);
  }
}

$("f-add").addEventListener("submit", async e => {
  e.preventDefault();
  const email = $("f-email").value.trim();
  if (!/^\S+@\S+\.\S+$/.test(email)) return showMsg("Please enter a valid email address.", false);
  $("b-add").disabled = true;
  try {
    const d = await api("/api/friends/request", "POST", { email });
    $("f-email").value = "";
    showMsg(d.message, true);
    await load();
  } catch (err) {
    showMsg(err instanceof TypeError ? "Cannot reach the server." : err.message, false);
  }
  $("b-add").disabled = false;
});

load();