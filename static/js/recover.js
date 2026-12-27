const $ = id => document.getElementById(id);
const page = location.pathname.replace(/\/+$/, "");
const token = new URLSearchParams(location.hash.slice(1)).get("t") || "";
if (token) history.replaceState(null, "", location.pathname);   // remove the token from the address bar

function showError(msg) {
  $("okbox").classList.remove("show");
  $("error-text").textContent = msg;
  $("error").classList.add("show");
}
function showOk(msg) {
  $("error").classList.remove("show");
  $("ok-text").textContent = msg;
  $("okbox").classList.add("show");
}
function parseErr(d) {
  if (d && typeof d.detail === "string") return d.detail;
  if (d && Array.isArray(d.detail) && d.detail[0]) {
    const f = (d.detail[0].loc || []).slice(-1)[0];
    return (f ? f + ": " : "") + String(d.detail[0].msg).replace(/^Value error, /, "");
  }
  return "Something went wrong. Please try again.";
}
async function post(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(parseErr(data));
  return data;
}
const netErr = err => (err instanceof TypeError ? "Cannot reach the server. Is it running?" : err.message);

document.querySelectorAll(".eye").forEach(b => b.addEventListener("click", () => {
  const inp = b.parentElement.querySelector("input");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  b.innerHTML = '<i class="fa-solid ' + (show ? "fa-eye-slash" : "fa-eye") + '"></i>';
}));

if (page === "/forgot") {
  $("rc-title").textContent = "Forgot your password?";
  $("rc-text").textContent = "Enter your account email and we will send you a link to choose a new password.";
  $("f-forgot").classList.remove("hidden");

} else if (page === "/reset") {
  $("rc-title").textContent = "Choose a new password";
  $("rc-text").textContent = "Use at least 8 characters.";
  if (!token) {
    showError("This reset link is missing or incomplete. Please request a new one.");
    $("again").classList.remove("hidden");
  } else {
    $("f-reset").classList.remove("hidden");
  }

} else {
  $("rc-title").textContent = "Verifying your email";
  if (!token) {
    $("rc-title").textContent = "Verification failed";
    showError("This verification link is missing or incomplete.");
  } else {
    $("v-verify").classList.remove("hidden");
    post("/api/verify-email", { token }).then(() => {
      $("v-verify").classList.add("hidden");
      $("rc-title").textContent = "Email verified ✓";
      showOk("Thank you! Your email address is now verified.");
    }).catch(err => {
      $("v-verify").classList.add("hidden");
      $("rc-title").textContent = "Verification failed";
      showError(netErr(err));
      $("again").href = "/settings";
      $("again").textContent = "Open settings to resend";
      $("again").classList.remove("hidden");
    });
  }
}

$("f-forgot").addEventListener("submit", async e => {
  e.preventDefault();
  const email = $("email").value.trim();
  if (!/^\S+@\S+\.\S+$/.test(email)) return showError("Please enter a valid email address.");
  $("b-forgot").disabled = true;
  try {
    const d = await post("/api/forgot-password", { email });
    $("f-forgot").classList.add("hidden");
    showOk(d.message);
  } catch (err) { showError(netErr(err)); }
  $("b-forgot").disabled = false;
});

$("f-reset").addEventListener("submit", async e => {
  e.preventDefault();
  const a = $("pw1").value, b = $("pw2").value;
  if (a.length < 8) return showError("Password must be at least 8 characters.");
  if (a !== b) return showError("Passwords do not match.");
  $("b-reset").disabled = true;
  try {
    await post("/api/reset-password", { token, new_password: a });
    $("f-reset").classList.add("hidden");
    $("rc-title").textContent = "Password updated ✓";
    $("rc-text").textContent = "";
    showOk("Your password has been changed. You can log in with it now.");
  } catch (err) {
    showError(netErr(err));
    $("again").classList.remove("hidden");
  }
  $("b-reset").disabled = false;
});