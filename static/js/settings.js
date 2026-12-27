const $ = id => document.getElementById(id);

if (!TF.token()) location.replace("/auth");

const me = TF.user();
if (me) {
  $("name").value = me.name;
  $("s-email").textContent = me.email;
}

function showMsg(id, text, ok) {
  const m = $(id);
  m.textContent = text;
  m.className = "msg show " + (ok ? "ok" : "err");
}
function clearMsg(id) { $(id).className = "msg"; }

function parseErr(d) {
  if (d && typeof d.detail === "string") return d.detail;
  if (d && Array.isArray(d.detail) && d.detail[0]) {
    const f = (d.detail[0].loc || []).slice(-1)[0];
    return (f ? f + ": " : "") + String(d.detail[0].msg).replace(/^Value error, /, "");
  }
  return "Something went wrong. Please try again.";
}

async function api(path, method, body) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + TF.token() },
    body: JSON.stringify(body)
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    TF.clearAuth();
    location.replace("/auth");
    throw new Error("Session expired. Please log in again.");
  }
  if (!res.ok) throw new Error(parseErr(data));
  return data;
}

/* show / hide password */
document.querySelectorAll(".eye").forEach(b => b.addEventListener("click", () => {
  const inp = b.parentElement.querySelector("input");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  b.innerHTML = '<i class="fa-solid ' + (show ? "fa-eye-slash" : "fa-eye") + '"></i>';
  b.setAttribute("aria-label", show ? "Hide password" : "Show password");
}));

/* change name */
$("f-name").addEventListener("submit", async e => {
  e.preventDefault(); clearMsg("m-name");
  const name = $("name").value.trim();
  if (name.length < 2) return showMsg("m-name", "Name must be at least 2 characters.", false);
  $("b-name").disabled = true;
  try {
    const user = await api("/api/me", "PATCH", { name });
    TF.setAuth(TF.token(), user);
    showMsg("m-name", "Name updated. Reload the page to see it in the top bar.", true);
  } catch (err) {
    showMsg("m-name", err instanceof TypeError ? "Cannot reach the server." : err.message, false);
  }
  $("b-name").disabled = false;
});

/* change password */
$("f-pass").addEventListener("submit", async e => {
  e.preventDefault(); clearMsg("m-pass");
  const cur = $("cur").value, nw = $("new").value, nw2 = $("new2").value;
  if (!cur) return showMsg("m-pass", "Please enter your current password.", false);
  if (nw.length < 8) return showMsg("m-pass", "New password must be at least 8 characters.", false);
  if (nw !== nw2) return showMsg("m-pass", "New passwords do not match.", false);
  $("b-pass").disabled = true;
  try {
    await api("/api/change-password", "POST", { current_password: cur, new_password: nw });
    $("f-pass").reset();
    showMsg("m-pass", "Password updated successfully.", true);
  } catch (err) {
    showMsg("m-pass", err instanceof TypeError ? "Cannot reach the server." : err.message, false);
  }
  $("b-pass").disabled = false;
});

/* delete account: button unlocks only after password + the word DELETE */
function checkDel() {
  $("b-del").disabled = !($("del-pass").value && $("del-word").value === "DELETE");
}
$("del-pass").addEventListener("input", checkDel);
$("del-word").addEventListener("input", checkDel);

$("f-del").addEventListener("submit", async e => {
  e.preventDefault(); clearMsg("m-del");
  if ($("del-word").value !== "DELETE") return;
  $("b-del").disabled = true;
  try {
    await api("/api/delete-account", "POST", { password: $("del-pass").value });
    TF.clearAuth();
    TF.toast("Your account has been deleted.");
    setTimeout(() => (location.href = "/"), 1300);
  } catch (err) {
    showMsg("m-del", err instanceof TypeError ? "Cannot reach the server." : err.message, false);
    checkDel();
  }
});

$("snd-settings").appendChild(TF.sound.panel());


function paintVerify(verified) {
  $("v-text").textContent = verified
    ? "Your email address is verified ✓"
    : "Your email address is not verified yet. We will send a link to " + (TF.user() ? TF.user().email : "your email") + ".";
  $("b-ver").classList.toggle("hidden", verified);
}
$("b-ver").addEventListener("click", async () => {
  clearMsg("m-ver"); $("b-ver").disabled = true;
  try {
    const d = await api("/api/send-verification", "POST", {});
    showMsg("m-ver", d.already ? "Your email is already verified." : "Verification email sent. Check your inbox and spam folder.", true);
  } catch (err) {
    showMsg("m-ver", err instanceof TypeError ? "Cannot reach the server." : err.message, false);
  }
  $("b-ver").disabled = false;
});
api("/api/me", "GET").then(u => { TF.setAuth(TF.token(), u); paintVerify(!!u.verified); }).catch(() => paintVerify(false));