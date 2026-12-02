// Account page (membership, plan change, profiles, viewing activity) and a
// small help center reachable from the footer and profile menu.
import { getTitle } from "../catalog.js";
import { avatar } from "../art.js";
import { $, html, raw, toast } from "../dom.js";
import { navigate } from "../router.js";
import {
  account,
  activeProfile,
  continueWatching,
  setPlan,
  signOut,
} from "../store.js";
import { PLANS } from "./auth.js";
import { formatTime } from "./player.js";

export function mountAccount(root) {
  const acct = account();
  const profile = activeProfile();
  const history = continueWatching().map(getTitle);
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
      <h2>Profiles</h2>
      <ul class="account-profiles">
        ${acct.profiles.map((p) => html`<li>${raw(avatar(p, 40))}<span>${p.name}</span>${raw(p.kids ? '<span class="rating-box">Kids</span>' : "")}</li>`)}
      </ul>
      <a class="btn btn-outline" href="#/profiles">Manage profiles</a>
    </section>
    <section class="account-card">
      <h2>Viewing activity — ${profile.name}</h2>
      ${raw(history.length ? "" : '<p class="muted">Nothing watched yet.</p>')}
      <ul class="activity">
        ${history.map((t) => {
          const p = profile.progress[t.id];
          return html`<li>
            <a href="#/browse?title=${t.id}">${t.name}</a
            ><span class="muted"
              >${p.episodeKey ? `${p.episodeKey.toUpperCase()} · ` : ""}${formatTime(p.position)}
              watched</span
            >
          </li>`;
        })}
      </ul>
    </section>
  </main>`;
  $(".account-plans", root).addEventListener("submit", (event) => {
    event.preventDefault();
    setPlan(event.target.plan.value);
    toast("Plan updated");
  });
  $("[data-cancel]", root).addEventListener("click", () => {
    if (!confirm("Cancel your demo membership and sign out?")) return;
    signOut();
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
