const $ = id => document.getElementById(id);
let mode = "login";

if (TF.token() && TF.user()) location.replace("/practice");   // already logged in

function setMode(m) {
  mode = m;
  const signup = m === "signup";
  $("tabs").dataset.mode = m;
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === m));
  $("f-name").classList.toggle("hidden", !signup);
  $("f-confirm").classList.toggle("hidden", !signup);
  $("meter").classList.toggle("hidden", !signup);
  $("meter-text").classList.toggle("hidden", !signup);
  $("forgot-link").classList.toggle("hidden", signup);
  $("btn-text").textContent = signup ? "Create account" : "Log in";
  $("switch-q").textContent = signup ? "Already have an account?" : "New here?";
  $("switch-link").textContent = signup ? "Log in" : "Create an account";
  $("password").autocomplete = signup ? "new-password" : "current-password";
  $("v-title").innerHTML = signup ? 'Start your<br><span class="grad">flow.</span>' : 'Welcome back,<br><span class="grad">typist.</span>';
  $("v-text").textContent = signup
    ? "Create a free account to save your results, track progress and compete on the leaderboard."
    : "Log in to continue your practice, keep your streak alive and climb the leaderboard.";
  document.title = (signup ? "Sign up" : "Log in") + " · TypeFlow";
  clearError();
}

document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => setMode(t.dataset.tab)));
$("switch-link").addEventListener("click", e => { e.preventDefault(); setMode(mode === "login" ? "signup" : "login"); });

/* eye icon: show / hide password */
document.querySelectorAll(".eye").forEach(b => b.addEventListener("click", () => {
  const inp = b.parentElement.querySelector("input");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  b.innerHTML = '<i class="fa-solid ' + (show ? "fa-eye-slash" : "fa-eye") + '"></i>';
  b.setAttribute("aria-label", show ? "Hide password" : "Show password");
  inp.focus();
}));

/* password strength */
function strength(p) {
  let s = 0;
  if (p.length >= 8) s++;
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++;
  if (/\d/.test(p)) s++;
  if (/[^A-Za-z0-9]/.test(p)) s++;
  return s;
}
$("password").addEventListener("input", () => {
  if (mode !== "signup") return;
  const p = $("password").value, s = p ? strength(p) : 0;
  $("meter").dataset.s = s;
  $("meter-text").textContent = p ? ["Too weak", "Weak", "Okay", "Good", "Strong"][s] : "Use 8+ characters, upper and lower case, a number and a symbol";
});

function showError(msg) {
  $("error-text").textContent = msg;
  $("error").classList.add("show");
  const c = $("auth-card"); c.classList.remove("shake"); void c.offsetWidth; c.classList.add("shake");
}
function clearError() { $("error").classList.remove("show"); }
function setLoading(on) {
  $("submit").disabled = on;
  $("btn-spin").classList.toggle("hidden", !on);
}
function parseErr(d) {
  if (d && typeof d.detail === "string") return d.detail;
  if (d && Array.isArray(d.detail) && d.detail[0]) {
    const f = (d.detail[0].loc || []).slice(-1)[0];
    return (f ? f[0].toUpperCase() + f.slice(1) + ": " : "") + String(d.detail[0].msg).replace(/^Value error, /, "");
  }
  return "Something went wrong. Please try again.";
}

$("form").addEventListener("submit", async e => {
  e.preventDefault(); clearError();
  const name = $("name").value.trim(), email = $("email").value.trim(), pw = $("password").value;

  if (mode === "signup" && name.length < 2) return showError("Please enter your name (at least 2 letters).");
  if (!/^\S+@\S+\.\S+$/.test(email)) return showError("Please enter a valid email address.");
  if (mode === "signup") {
    if (pw.length < 8) return showError("Password must be at least 8 characters.");
    if (pw !== $("confirm").value) return showError("Passwords do not match.");
  } else if (!pw) return showError("Please enter your password.");

  setLoading(true);
  try {
    const res = await fetch(mode === "login" ? "/api/login" : "/api/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(mode === "login" ? { email, password: pw } : { name, email, password: pw })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(parseErr(data));
    TF.setAuth(data.token, data.user);
    TF.toast(mode === "login" ? "Welcome back, " + data.user.name.split(" ")[0] + "! 👋" : "Account created! 🎉");
    setTimeout(() => location.href = "/practice", 700);
  } catch (err) {
    showError(err instanceof TypeError ? "Cannot reach the server. Is it running?" : err.message);
    setLoading(false);
  }
});

setMode(location.hash === "#signup" ? "signup" : "login");