// Signed-out marketing page: header with language picker, hero with email
// capture, trending row, feature bands, FAQ accordion and footer.
import { CATALOG } from "../catalog.js";
import { LOGO, posterArt } from "../art.js";
import { $, $$, html, raw } from "../dom.js";
import { LANGUAGES, t } from "../i18n.js";
import { navigate, setQuery } from "../router.js";
import { accountExists, getLanguage, setLanguage } from "../store.js";

const FEATURES = [
  [
    "Watch on the big screen",
    "Stream to smart TVs, consoles and streaming sticks with one tap.",
    "tv",
  ],
  [
    "Download and go",
    "Save episodes to your phone and keep watching without a connection.",
    "download",
  ],
  [
    "Every screen you own",
    "Phones, tablets, laptops and TVs — your place is saved everywhere.",
    "devices",
  ],
  [
    "Profiles made for kids",
    "A bright, safe space with only age-appropriate titles.",
    "kids",
  ],
];

const FAQ = [
  [
    "What is Lumen?",
    "Lumen is a demonstration streaming service built for learning. Every title, synopsis and image is generated placeholder content.",
  ],
  [
    "How much does it cost?",
    "Nothing. Plans exist only to demonstrate the plan picker and account page; no payment is ever collected.",
  ],
  [
    "Where can I watch?",
    "Anywhere this page runs. The layout adapts from small phones up to wide desktop screens.",
  ],
  [
    "How do I cancel?",
    "Open Account from the profile menu and choose Cancel membership, or simply sign out.",
  ],
  [
    "What can I watch?",
    "Seventy-two invented series and films across ten genres, with seasons, episodes and recommendations.",
  ],
  [
    "Is it good for kids?",
    "Kids profiles only show titles rated G or PG, and the interface is simplified for younger viewers.",
  ],
];

const FOOTER = [
  "Help center",
  "Account",
  "Devices",
  "Careers",
  "Terms of use",
  "Privacy",
  "Cookie settings",
  "Accessibility",
  "Contact us",
  "About this demo",
];

function emailForm(id) {
  return html`<form class="email-form" data-form="${id}" novalidate>
    <p class="email-prompt">${t("emailPrompt")}</p>
    <div class="email-row">
      <label class="float-field">
        <input
          type="email"
          name="email"
          placeholder=" "
          autocomplete="email"
          required
        />
        <span>${t("email")}</span>
      </label>
      <button class="btn btn-accent btn-lg" type="submit">
        ${t("start")} &rsaquo;
      </button>
    </div>
    <p class="field-error" role="alert"></p>
  </form>`;
}

function featureIcon(kind) {
  const glyph = {
    tv: "&#128250;",
    download: "&#11015;",
    devices: "&#128241;",
    kids: "&#127880;",
  }[kind];
  return raw(`<div class="feature-icon" aria-hidden="true">${glyph}</div>`);
}

function render() {
  const trending = [...CATALOG]
    .sort((a, b) => b.popularity - a.popularity)
    .slice(0, 10);
  const languageOptions = LANGUAGES.map(
    ([code, label]) =>
      html`<option
        value="${code}"
        ${raw(code === getLanguage() ? "selected" : "")}
      >
        ${label}
      </option>`,
  );
  return html`<div class="landing">
    <header class="landing-header">
      ${raw(LOGO)}
      <div class="landing-actions">
        <select class="lang-select" aria-label="Language" data-lang>
          ${languageOptions}
        </select>
        <a class="btn btn-accent" href="#/login">${t("signIn")}</a>
      </div>
    </header>
    <section class="landing-hero">
      <div class="hero-mosaic" aria-hidden="true">
        ${CATALOG.slice(0, 24).map((x) => posterArt(x))}
      </div>
      <div class="hero-copy">
        <h1>${t("heroTitle")}</h1>
        <p class="hero-sub">${t("heroSub")}</p>
        ${raw(emailForm("hero"))}
      </div>
    </section>
    <section class="landing-section">
      <h2>${t("trending")}</h2>
      <ol class="trending-row">
        ${trending.map(
          (x, i) =>
            html`<li>
              <button
                class="trend-card"
                data-preview="${x.id}"
                aria-label="${x.name}"
              >
                ${raw(posterArt(x))}<span class="trend-rank">${i + 1}</span>
              </button>
            </li>`,
        )}
      </ol>
    </section>
    <section class="landing-section">
      <h2>${t("reasons")}</h2>
      <div class="feature-grid">
        ${FEATURES.map(
          ([title, body, kind]) =>
            html`<article class="feature-card">
              <h3>${title}</h3>
              <p>${body}</p>
              ${featureIcon(kind)}
            </article>`,
        )}
      </div>
    </section>
    <section class="landing-section">
      <h2>${t("faq")}</h2>
      <ul class="faq">
        ${FAQ.map(
          ([q, a], i) =>
            html`<li class="faq-item">
              <button
                class="faq-q"
                aria-expanded="false"
                aria-controls="faq-${i}"
              >
                <span>${q}</span
                ><span class="faq-icon" aria-hidden="true">+</span>
              </button>
              <div class="faq-a" id="faq-${i}" role="region"><p>${a}</p></div>
            </li>`,
        )}
      </ul>
      ${raw(emailForm("footer"))}
    </section>
    <footer class="site-footer">
      <p>${t("footerQuestion")}</p>
      <ul class="footer-links">
        ${FOOTER.map((label) => html`<li><a href="#/help">${label}</a></li>`)}
      </ul>
      <p class="footer-note">
        Lumen — an educational demo. All content is placeholder.
      </p>
    </footer>
  </div>`;
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function bind(root) {
  $("[data-lang]", root).addEventListener("change", (event) => {
    setLanguage(event.target.value);
    mount(root);
  });
  for (const button of $$(".faq-q", root)) {
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") === "true";
      for (const other of $$(".faq-q", root))
        other.setAttribute("aria-expanded", "false");
      button.setAttribute("aria-expanded", String(!open));
    });
  }
  for (const card of $$("[data-preview]", root)) {
    card.addEventListener("click", () =>
      setQuery("title", card.dataset.preview),
    );
  }
  for (const form of $$(".email-form", root)) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const email = form.email.value.trim();
      const error = $(".field-error", form);
      if (!EMAIL_RE.test(email)) {
        error.textContent = "Please enter a valid email address.";
        form.classList.add("invalid");
        return;
      }
      sessionStorage.setItem("lumen-email", email);
      accountExists(email)
        .then((exists) => navigate(exists ? "/login" : "/signup"))
        .catch(() => navigate("/signup"));
    });
    form.email.addEventListener("input", () => {
      form.classList.remove("invalid");
      $(".field-error", form).textContent = "";
    });
  }
}

export function mount(root) {
  root.innerHTML = render();
  document.documentElement.lang = getLanguage();
  bind(root);
}
