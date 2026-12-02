// Sign-in and the two-step sign-up flow (credentials, then plan choice).
import { LOGO } from "../art.js";
import { $, html, raw } from "../dom.js";
import { navigate } from "../router.js";
import { signIn, signUp } from "../store.js";

export const PLANS = [
  {
    id: "basic",
    name: "Basic",
    price: "$0 demo",
    quality: "HD (720p)",
    screens: 1,
  },
  {
    id: "standard",
    name: "Standard",
    price: "$0 demo",
    quality: "Full HD (1080p)",
    screens: 2,
  },
  {
    id: "premium",
    name: "Premium",
    price: "$0 demo",
    quality: "4K + HDR",
    screens: 4,
  },
];

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function shell(body) {
  return html`<div class="auth-page">
    <header class="auth-header">
      <a href="#/" aria-label="Home">${raw(LOGO)}</a>
    </header>
    <main class="auth-card">${raw(body)}</main>
  </div>`;
}

function field(name, label, type, value = "") {
  return html`<label class="float-field">
      <input
        name="${name}"
        type="${type}"
        placeholder=" "
        value="${value}"
        autocomplete="${type === "password" ? "current-password" : "email"}"
      />
      <span>${label}</span>
    </label>
    <p class="field-error" data-error="${name}" role="alert"></p>`;
}

function validate(form) {
  let ok = true;
  const email = form.email.value.trim();
  const password = form.password.value;
  const setError = (name, message) => {
    $(`[data-error="${name}"]`, form).textContent = message;
    form[name].classList.toggle("has-error", Boolean(message));
    if (message) ok = false;
  };
  setError("email", EMAIL_RE.test(email) ? "" : "Please enter a valid email.");
  setError(
    "password",
    password.length >= 6 && password.length <= 60
      ? ""
      : "Your password must contain between 6 and 60 characters.",
  );
  return ok;
}

export function mountLogin(root) {
  const remembered = sessionStorage.getItem("lumen-email") ?? "";
  root.innerHTML = shell(
    html`<h1>Sign in</h1>
      <form class="auth-form" novalidate>
        <p class="form-banner" role="alert" hidden></p>
        ${raw(field("email", "Email", "email", remembered))}
        ${raw(field("password", "Password", "password"))}
        <button class="btn btn-accent btn-block" type="submit">Sign in</button>
        <label class="check"
          ><input type="checkbox" name="remember" checked /> Remember me</label
        >
      </form>
      <p class="muted">New here? <a href="#/signup">Create an account</a>.</p>`,
  );
  const form = $(".auth-form", root);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!validate(form)) return;
    const result = await signIn(form.email.value.trim(), form.password.value);
    if (!result.ok) {
      const banner = $(".form-banner", form);
      banner.hidden = false;
      banner.textContent =
        "That email and password don't match an account. Try again or create an account.";
      return;
    }
    navigate("/profiles");
  });
}

export function mountSignup(root) {
  const remembered = sessionStorage.getItem("lumen-email") ?? "";
  root.innerHTML = shell(
    html`<p class="step">Step 1 of 2</p>
      <h1>Create your account</h1>
      <form class="auth-form" data-step="1" novalidate>
        <p class="form-banner" role="alert" hidden></p>
        ${raw(field("email", "Email", "email", remembered))}
        ${raw(field("password", "Choose a password", "password"))}
        <button class="btn btn-accent btn-block" type="submit">Next</button>
      </form>
      <p class="muted">Already a member? <a href="#/login">Sign in</a>.</p>`,
  );
  const form = $(".auth-form", root);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!validate(form)) return;
    showPlans(root, form.email.value.trim(), form.password.value);
  });
}

function showPlans(root, email, password) {
  root.innerHTML = shell(
    html`<p class="step">Step 2 of 2</p>
      <h1>Choose the plan that's right for you</h1>
      <form class="plan-form">
        <div class="plan-grid" role="radiogroup">
          ${PLANS.map(
            (p) =>
              html`<label class="plan-card"
                ><input
                  type="radio"
                  name="plan"
                  value="${p.id}"
                  ${raw(p.id === "standard" ? "checked" : "")}
                />
                <span class="plan-name">${p.name}</span>
                <span class="plan-price">${p.price}</span>
                <span>${p.quality}</span>
                <span
                  >${p.screens} screen${p.screens > 1 ? "s" : ""} at a
                  time</span
                ></label
              >`,
          )}
        </div>
        <p class="form-banner" role="alert" hidden></p>
        <button class="btn btn-accent btn-block" type="submit">
          Start watching
        </button>
      </form>`,
  );
  const form = $(".plan-form", root);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const result = await signUp(email, password, form.plan.value);
    if (!result.ok) {
      const banner = $(".form-banner", form);
      banner.hidden = false;
      banner.textContent =
        "An account with this email already exists. Sign in instead.";
      return;
    }
    sessionStorage.removeItem("lumen-email");
    navigate("/profiles");
  });
}
