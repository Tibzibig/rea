// Composition root: route table, guards and page chrome.
import { SHADE_DEFS } from "./art.js";
import { $, html } from "./dom.js";
import { fallback, onRender, route, start } from "./router.js";
import { loadCatalog } from "./catalog.js";
import { applyTheme } from "./theme.js";
import { account, activeProfile, isAdmin, refresh } from "./store.js";
import { mountAdmin } from "./views/admin.js";
import { mountAccount, mountHelp } from "./views/account.js";
import { mountLogin, mountSignup } from "./views/auth.js";
import {
  mountFilms,
  mountHome,
  mountMyList,
  mountNew,
  mountSearch,
  mountSeries,
} from "./views/browse.js";
import { mountHeader, syncHeader } from "./views/header.js";
import { mount as mountLanding } from "./views/landing.js";
import { syncModal } from "./views/modal.js";
import { getSession, mountPlayer, stopPlayer } from "./views/player.js";
import { mount as mountProfiles, resetManaging } from "./views/profiles.js";

const app = $("#app");
document.body.insertAdjacentHTML("afterbegin", SHADE_DEFS);

const signedOutOnly = () =>
  account() ? (activeProfile() ? "/browse" : "/profiles") : null;
const needsAccount = () => (account() ? null : "/login");
const needsProfile = () =>
  !account() ? "/login" : activeProfile() ? null : "/profiles";
const needsAdmin = () => needsProfile() ?? (isAdmin() ? null : "/browse");

// Plain pages replace the whole app; catalog pages share the signed-in header.
function page(mount) {
  return (params, query) => {
    stopPlayer();
    app.className = "";
    mount(app, params, query);
  };
}

function withHeader(mount) {
  return (params, query) => {
    stopPlayer();
    app.className = "signed-in";
    app.innerHTML = '<div id="header-slot"></div><div id="page"></div>';
    mountHeader($("#header-slot", app));
    mount($("#page", app), params, query);
  };
}

route("/", page(mountLanding), { guard: signedOutOnly });
route("/login", page(mountLogin), { guard: signedOutOnly });
route("/signup", page(mountSignup), { guard: signedOutOnly });
route("/help", page(mountHelp));
route(
  "/profiles",
  page((root) => {
    resetManaging();
    mountProfiles(root);
  }),
  { guard: needsAccount },
);
route("/browse", withHeader(mountHome), { guard: needsProfile });
route("/series", withHeader(mountSeries), { guard: needsProfile });
route("/films", withHeader(mountFilms), { guard: needsProfile });
route("/new", withHeader(mountNew), { guard: needsProfile });
route("/mylist", withHeader(mountMyList), { guard: needsProfile });
route("/search", withHeader(mountSearch), { guard: needsProfile });
route("/account", withHeader(mountAccount), { guard: needsProfile });
route("/admin", withHeader(mountAdmin), { guard: needsAdmin });
route("/watch/:id", page(mountPlayer), { guard: needsProfile });

fallback(() => {
  stopPlayer();
  app.className = "";
  app.innerHTML = html`<main class="not-found">
    <h1>Lost your way?</h1>
    <p>
      We can't find that page. Head back to the home page to keep exploring.
    </p>
    <a class="btn btn-light" href="#/">Lumen home</a>
  </main>`;
});

// Query-only changes (search text, New & Popular tab, ?title= modal) reuse the
// rendered page where they can.
onRender((current, samePage) => {
  // Switching episodes keeps the /watch path but must reload the player.
  if (samePage && current.path.startsWith("/watch/")) {
    const playing = getSession();
    if (playing?.episodeKey && playing.episodeKey !== current.query.get("ep")) {
      mountPlayer(app, current.params, current.query);
    }
  }
  if (samePage && ["/search", "/new"].includes(current.path)) {
    const mount = current.path === "/search" ? mountSearch : mountNew;
    const pageRoot = $("#page");
    if (pageRoot && !current.query.get("title")) {
      mount(pageRoot, current.params, current.query);
    }
  }
  syncHeader();
  syncModal(current);
});

// Load the session and catalog from the API before the first render.
async function boot() {
  applyTheme();
  try {
    await Promise.all([refresh(), loadCatalog()]);
  } catch {
    app.innerHTML = html`<main class="not-found">
      <h1>Lumen is unavailable</h1>
      <p>
        The server could not be reached. Check that it is running, then reload.
      </p>
    </main>`;
    return;
  }
  start();
}

boot();
