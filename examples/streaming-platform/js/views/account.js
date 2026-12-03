// Account page (membership, plan change, profiles, viewing activity) and a
// small help center reachable from the footer and profile menu.
import { getTitle } from "../catalog.js";
import { avatar } from "../art.js";
import { $, $$, html, raw, toast } from "../dom.js";
import { navigate } from "../router.js";
import {
  account,
  activeProfile,
  cancelMembership,
  progressFor,
  forgetTitle,
  setPlan,
  viewingHistory,
} from "../store.js";
import { THEMES, currentTheme, setTheme } from "../theme.js";
import { PLANS } from "./auth.js";
import { formatTime } from "./player.js";

function activityMarkup(entries) {
  if (!entries.length) return '<p class="muted">Nothing watched yet.</p>';
  return html`<ul class="activity">
    ${entries.map(({ title, entry }) => {
      const p = progressFor(title.id);
      const when = new Date(entry.watchedAt).toLocaleDateString();
      const detail = [
        entry.episodeKey ? entry.episodeKey.toUpperCase() : "",
        p ? `${formatTime(p.position)} watched` : "",
      ]
        .filter(Boolean)
        .join(" · ");
      return html`<li>
        <span class="muted">${when}</span>
        <a href="#/browse?title=${title.id}">${title.name}</a>
        <span class="muted">${detail}</span>
        <button
          class="icon-btn"
          data-forget="${title.id}"
          aria-label="Remove ${title.name} from viewing activity"
        >
          &#10005;
        </button>
      </li>`;
    })}
  </ul>`;
}

// One row per title: the newest history entry wins.
function latestPerTitle(history) {
  const seen = new Set();
  const out = [];
  for (const entry of history) {
    const title = getTitle(entry.titleId);
    if (!title || seen.has(entry.titleId)) continue;
    seen.add(entry.titleId);
    out.push({ title, entry });
  }
  return out;
}

async function renderActivity(root) {
  const slot = $("[data-activity]", root);
  try {
    slot.innerHTML = activityMarkup(latestPerTitle(await viewingHistory()));
  } catch {
    slot.innerHTML = '<p class="muted">Viewing activity is unavailable.</p>';
    return;
  }
  for (const b of $$("[data-forget]", slot)) {
    b.addEventListener("click", async () => {
      await forgetTitle(b.dataset.forget);
      toast("Removed from viewing activity");
      renderActivity(root);
    });
  }
}

export function mountAccount(root) {
  const acct = account();
  const profile = activeProfile();
  root.innerHTML = html`<main class="account-page">
    <h1>Account</h1>
    <section class="account-card">
      <h2>Membership</h2>
      <p><strong>${acct.email}</strong></p>
      <p class="muted">Password: ••••••••</p>
      <button class="btn btn-outline" data-cancel>Cancel membership</button>
    </section>
    <section class="account-card">
      <h2>Plan</h2>
      <form class="plan-form account-plans">
        <div class="plan-grid" role="radiogroup">
          ${PLANS.map(
            (p) =>
              html`<label class="plan-card"
                ><input
                  type="radio"
                  name="plan"
                  value="${p.id}"
                  ${raw(p.id === acct.plan ? "checked" : "")}
                /><span class="plan-name">${p.name}</span
                ><span>${p.quality}</span></label
              >`,
          )}
        </div>
        <button class="btn btn-accent" type="submit">Save plan</button>
      </form>
    </section>
    <section class="account-card">
      <h2>Appearance</h2>
      <label class="check"
        >Theme
        <select class="theme-select" aria-label="Theme">
          ${THEMES.map(
            ([id, label]) =>
              html`<option
                value="${id}"
                ${raw(id === currentTheme() ? "selected" : "")}
              >
                ${label}
              </option>`,
          )}
        </select></label
      >
    </section>
    <section class="account-card">
      <h2>Profiles</h2>
      <ul class="account-profiles">
        ${acct.profiles.map(
          (p) =>
            html`<li>
              ${raw(avatar(p, 40))}<span>${p.name}</span>${raw(
                p.kids ? '<span class="rating-box">Kids</span>' : "",
              )}
            </li>`,
        )}
      </ul>
      <a class="btn btn-outline" href="#/profiles">Manage profiles</a>
    </section>
    <section class="account-card">
      <h2>Viewing activity — ${profile.name}</h2>
      <div data-activity><p class="muted">Loading…</p></div>
    </section>
  </main>`;
  renderActivity(root);
  $(".theme-select", root).addEventListener("change", (event) => {
    setTheme(event.target.value);
  });
  $(".account-plans", root).addEventListener("submit", async (event) => {
    event.preventDefault();
    await setPlan(event.target.plan.value);
    toast("Plan updated");
  });
  $("[data-cancel]", root).addEventListener("click", async () => {
    if (!confirm("Cancel your demo membership? This deletes the account.")) {
      return;
    }
    try {
      await cancelMembership();
    } catch (error) {
      toast(
        error.code === "admin_cannot_cancel"
          ? "Admin accounts cannot be cancelled."
          : error.message,
      );
      return;
    }
    navigate("/");
  });
}

const HELP = [
  [
    "Getting started",
    "Create an account from the home page, pick a plan, then choose a profile.",
  ],
  [
    "Playback shortcuts",
    "Space or K play/pause · ← → skip 10s · ↑ ↓ volume · M mute · C subtitles · F full screen · Esc leave.",
  ],
  [
    "Profiles",
    "Up to five profiles per account. Kids profiles only show titles rated G or PG.",
  ],
  [
    "My List and ratings",
    "Use + to save titles and the thumbs buttons to rate them. Ratings shape the “Because you liked” row.",
  ],
  [
    "Resetting the demo",
    "All data lives in this browser's local storage. Clear site data to start over.",
  ],
];

export function mountHelp(root) {
  root.innerHTML = html`<main class="account-page help-page">
    <p><a href="#/">&larr; Back</a></p>
    <h1>Help center</h1>
    ${HELP.map(
      ([q, a]) =>
        html`<section class="account-card">
          <h2>${q}</h2>
          <p>${a}</p>
        </section>`,
    )}
  </main>`;
}
