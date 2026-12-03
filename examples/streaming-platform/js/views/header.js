// Signed-in header: primary nav (collapses to a "Browse" menu on small
// screens), expanding search, notifications and the profile menu. The header
// turns opaque once the page scrolls.
import { CATALOG } from "../catalog.js";
import { LOGO, avatar } from "../art.js";
import { $, $$, debounce, html, raw } from "../dom.js";
import { currentRoute, navigate } from "../router.js";
import {
  account,
  activeProfile,
  isAdmin,
  selectProfile,
  signOut,
} from "../store.js";

export const NAV = [
  ["/browse", "Home"],
  ["/series", "Series"],
  ["/films", "Films"],
  ["/new", "New & Popular"],
  ["/mylist", "My List"],
];

function notifications() {
  return CATALOG.filter((x) => x.isNew)
    .slice(0, 4)
    .map(
      (x) =>
        html`<li>
          <a href="#/browse?title=${x.id}"
            ><strong>New arrival</strong><span>${x.name}</span></a
          >
        </li>`,
    );
}

function render(profile) {
  const others = account().profiles.filter((p) => p.id !== profile.id);
  const navItems = NAV.map(
    ([path, label]) =>
      html`<li><a href="#${path}" data-nav="${path}">${label}</a></li>`,
  );
  return html`<header class="app-header" id="app-header">
    <a href="#/browse" class="logo-link" aria-label="Lumen home"
      >${raw(LOGO)}</a
    >
    <nav class="primary-nav" aria-label="Primary">
      <button
        class="browse-toggle"
        aria-expanded="false"
        aria-controls="nav-list"
      >
        Browse &#9662;
      </button>
      <ul id="nav-list" class="nav-list">
        ${navItems}
      </ul>
    </nav>
    <div class="header-tools">
      <form class="search-box" role="search">
        <button
          type="button"
          class="icon-btn"
          data-search-toggle
          aria-label="Search"
        >
          &#128269;
        </button>
        <input
          type="search"
          name="q"
          placeholder="Titles, people, genres"
          aria-label="Search titles"
          autocomplete="off"
        />
      </form>
      ${raw(profile.kids ? "" : '<span class="kids-link">Kids</span>')}
      <div class="menu-wrap">
        <button
          class="icon-btn"
          data-menu="notify"
          aria-haspopup="true"
          aria-expanded="false"
          aria-label="Notifications"
        >
          &#128276;<span class="dot"></span>
        </button>
        <ul class="menu notify-menu" data-menu-panel="notify">
          ${notifications()}
        </ul>
      </div>
      <div class="menu-wrap">
        <button
          class="profile-btn"
          data-menu="profile"
          aria-haspopup="true"
          aria-expanded="false"
          aria-label="Profile menu"
        >
          ${raw(avatar(profile, 32))}<span class="caret">&#9662;</span>
        </button>
        <ul class="menu profile-menu" data-menu-panel="profile">
          ${others.map(
            (p) =>
              html`<li>
                <button data-switch="${p.id}">
                  ${raw(avatar(p, 28))}<span>${p.name}</span>
                </button>
              </li>`,
          )}
          <li><a href="#/profiles" data-manage-profiles>Manage profiles</a></li>
          <li><a href="#/account">Account</a></li>
          ${raw(isAdmin() ? '<li><a href="#/admin" data-admin-link>Admin dashboard</a></li>' : "")}
          <li><a href="#/help">Help center</a></li>
          <li class="sep"><button data-signout>Sign out of Lumen</button></li>
        </ul>
      </div>
    </div>
  </header>`;
}

function closeMenus(root) {
  for (const b of $$("[data-menu]", root))
    b.setAttribute("aria-expanded", "false");
  $(".browse-toggle", root).setAttribute("aria-expanded", "false");
}

function bindMenus(root) {
  for (const button of $$("[data-menu]", root)) {
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      const open = button.getAttribute("aria-expanded") === "true";
      closeMenus(root);
      button.setAttribute("aria-expanded", String(!open));
    });
  }
  const toggle = $(".browse-toggle", root);
  toggle.addEventListener("click", (event) => {
    event.stopPropagation();
    const open = toggle.getAttribute("aria-expanded") === "true";
    closeMenus(root);
    toggle.setAttribute("aria-expanded", String(!open));
  });
}

// Registered once; they act on whichever header is currently mounted.
document.addEventListener("click", () => {
  const root = $("#app-header");
  if (root) closeMenus(root);
});
document.addEventListener("keydown", (e) => {
  const root = $("#app-header");
  if (root && e.key === "Escape") closeMenus(root);
});

function bindSearch(root) {
  const form = $(".search-box", root);
  const input = form.q;
  const run = debounce(() => {
    const q = input.value.trim();
    if (q)
      navigate(`/search?q=${encodeURIComponent(q)}`, {
        replace: currentRoute().path === "/search",
      });
    else if (currentRoute().path === "/search") navigate("/browse");
  }, 250);
  $("[data-search-toggle]", form).addEventListener("click", () => {
    form.classList.add("open");
    input.focus();
  });
  input.addEventListener("input", run);
  input.addEventListener("blur", () => {
    if (!input.value) form.classList.remove("open");
  });
  form.addEventListener("submit", (e) => e.preventDefault());
}

export function mountHeader(container) {
  const profile = activeProfile();
  container.innerHTML = render(profile);
  const root = $("#app-header", container);
  bindMenus(root);
  bindSearch(root);
  for (const b of $$("[data-switch]", root)) {
    b.addEventListener("click", async () => {
      await selectProfile(Number(b.dataset.switch));
      navigate("/browse");
    });
  }
  $("[data-signout]", root).addEventListener("click", async () => {
    await signOut();
    navigate("/");
  });
  syncHeader();
}

// Highlight the active nav link, restore the search text and track scroll.
export function syncHeader() {
  const root = $("#app-header");
  if (!root) return;
  const { path, query } = currentRoute();
  for (const link of $$("[data-nav]", root)) {
    link.classList.toggle("active", link.dataset.nav === path);
  }
  const form = $(".search-box", root);
  if (path === "/search") {
    form.classList.add("open");
    if (document.activeElement !== form.q) form.q.value = query.get("q") ?? "";
  } else if (document.activeElement !== form.q) {
    form.q.value = "";
    form.classList.remove("open");
  }
  root.classList.toggle("scrolled", window.scrollY > 10);
}

window.addEventListener(
  "scroll",
  () => $("#app-header")?.classList.toggle("scrolled", window.scrollY > 10),
  { passive: true },
);
