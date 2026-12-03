// Title detail modal, driven by the "?title=<id>" query so it deep-links and
// the browser Back button closes it. Signed-out visitors get a teaser version.
import { formatRuntime, getTitle, similarTo } from "../catalog.js";
import { backdropArt, cardArt } from "../art.js";
import { $, $$, el, html, raw, toast } from "../dom.js";
import { previewsMuted, setPreviewsMuted, startPreview } from "../preview.js";
import { navigate, setQuery } from "../router.js";
import {
  activeProfile,
  inMyList,
  progressFor,
  rate,
  ratingFor,
  toggleMyList,
} from "../store.js";

let dialog = null;
let openedId = null;
let returnFocus = null;

// Progress is stored per title for the last episode played, so only that
// episode shows a bar.
function episodeProgress(title, e) {
  const p = progressFor(title.id);
  if (!p || p.episodeKey !== `s${e.season}e${e.number}`) return "";
  return `<span class="card-progress ep-progress"><span style="width:${Math.round((p.position / p.duration) * 100)}%"></span></span>`;
}

function resumeLabel(title, resume) {
  if (!resume) return "Play";
  const m = /^s(\d+)e(\d+)$/.exec(resume.episodeKey ?? "");
  return m ? `Resume S${m[1]}:E${m[2]}` : "Resume";
}

function episodeList(title, season) {
  return title.episodes
    .filter((e) => e.season === season)
    .map(
      (e) =>
        html`<li>
          <button class="episode" data-episode="s${e.season}e${e.number}">
            <span class="ep-num">${e.number}</span>
            <span class="ep-art"
              >${raw(cardArt({ ...title, name: e.title, hue: (title.hue + e.number * 23) % 360 }))}${raw(episodeProgress(title, e))}</span
            >
            <span class="ep-text"
              ><span class="ep-head"
                ><strong>${e.title}</strong><span>${e.minutes}m</span></span
              ><span class="ep-syn">${e.synopsis}</span></span
            >
          </button>
        </li>`,
    );
}

function episodesSection(title) {
  if (title.kind !== "series") return "";
  // Open on the season of the episode being watched.
  const m = /^s(\d+)e/.exec(progressFor(title.id)?.episodeKey ?? "");
  const current = m ? Number(m[1]) : 1;
  const options = Array.from(
    { length: title.seasons },
    (_, i) =>
      html`<option value="${i + 1}" ${raw(i + 1 === current ? "selected" : "")}>
        Season ${i + 1}
      </option>`,
  );
  return html`<section class="modal-section">
    <div class="section-head">
      <h3>Episodes</h3>
      <select class="season-select" aria-label="Season">
        ${options}
      </select>
    </div>
    <ol class="episode-list">
      ${episodeList(title, current)}
    </ol>
  </section>`;
}

function similarSection(title) {
  return html`<section class="modal-section">
    <h3>More like this</h3>
    <div class="similar-grid">
      ${similarTo(title).map(
        (s) =>
          html`<button class="similar-card" data-similar="${s.id}">
            ${raw(cardArt(s))}
            <span class="similar-meta"
              ><span class="match">${s.match}% match</span>
              <span class="rating-box">${s.rating}</span> ${s.year}</span
            >
            <span class="similar-syn">${s.synopsis}</span>
          </button>`,
      )}
    </div>
  </section>`;
}

function render(title, signedIn) {
  const resume = signedIn ? progressFor(title.id) : null;
  const rating = signedIn ? ratingFor(title.id) : null;
  const listed = signedIn && inMyList(title.id);
  const actions = signedIn
    ? html`<button class="btn btn-light" data-act="play">
          &#9654; ${resumeLabel(title, resume)}
        </button>
        <button
          class="round-btn"
          data-act="list"
          aria-label="${listed ? "Remove from My List" : "Add to My List"}"
        >
          ${raw(listed ? "&#10003;" : "+")}
        </button>
        <span class="rate-group" role="group" aria-label="Rate">
          <button
            class="round-btn ${rating === "down" ? "on" : ""}"
            data-rate="down"
            aria-label="Not for me"
          >
            &#128078;
          </button>
          <button
            class="round-btn ${rating === "up" ? "on" : ""}"
            data-rate="up"
            aria-label="I like this"
          >
            &#128077;
          </button>
          <button
            class="round-btn ${rating === "love" ? "on" : ""}"
            data-rate="love"
            aria-label="Love this"
          >
            &#10084;
          </button>
        </span>`
    : html`<a class="btn btn-accent" href="#/signup">Join to watch</a>`;
  return html`<dialog class="title-modal" aria-label="${title.name}">
    <div class="modal-inner">
      <button class="modal-close" data-close aria-label="Close">
        &#10005;
      </button>
      <div class="modal-hero">
        ${raw(backdropArt(title))}
        ${raw(
          signedIn
            ? '<button class="round-btn modal-sound" data-modal-sound aria-label="Turn sound on" hidden>&#128263;</button>'
            : "",
        )}
        <div class="modal-hero-copy">
          <h2>${title.name}</h2>
          <div class="modal-actions">${raw(actions)}</div>
        </div>
      </div>
      <div class="modal-body">
        <div class="modal-info">
          <div>
            <p class="preview-meta">
              <span class="match">${title.match}% match</span
              ><span>${title.year}</span
              ><span class="rating-box">${title.rating}</span
              ><span>${formatRuntime(title)}</span><span class="hd">HD</span>
            </p>
            <p class="modal-synopsis">${title.synopsis}</p>
          </div>
          <dl class="modal-credits">
            <div>
              <dt>Cast:</dt>
              <dd>${title.cast.join(", ")}</dd>
            </div>
            <div>
              <dt>Genres:</dt>
              <dd>${title.genres.join(", ")}</dd>
            </div>
            <div>
              <dt>This title is:</dt>
              <dd>${title.tags.join(", ")}</dd>
            </div>
          </dl>
        </div>
        ${raw(signedIn ? episodesSection(title) : "")}
        ${raw(similarSection(title))}
        <section class="modal-section">
          <h3>About ${title.name}</h3>
          <p><span class="muted">Creator:</span> ${title.creator}</p>
          <p>
            <span class="muted">Maturity rating:</span>
            <span class="rating-box">${title.rating}</span>
          </p>
        </section>
      </div>
    </div>
  </dialog>`;
}

function close() {
  setQuery("title", null);
}

function bind(title, signedIn) {
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    close();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog || event.target.closest("[data-close]"))
      close();
  });
  $$("[data-similar]", dialog).forEach((b) =>
    b.addEventListener("click", () => setQuery("title", b.dataset.similar)),
  );
  if (!signedIn) return;
  $("[data-act=play]", dialog).addEventListener("click", () => {
    const resume = progressFor(title.id);
    navigate(
      `/watch/${title.id}${resume?.episodeKey ? `?ep=${resume.episodeKey}` : ""}`,
    );
  });
  $("[data-act=list]", dialog).addEventListener("click", (event) => {
    const added = toggleMyList(title.id);
    event.currentTarget.innerHTML = added ? "&#10003;" : "+";
    event.currentTarget.setAttribute(
      "aria-label",
      added ? "Remove from My List" : "Add to My List",
    );
    toast(added ? "Added to My List" : "Removed from My List");
  });
  $$("[data-rate]", dialog).forEach((b) =>
    b.addEventListener("click", () => {
      const value = rate(title.id, b.dataset.rate);
      $$("[data-rate]", dialog).forEach((x) =>
        x.classList.toggle("on", x.dataset.rate === value),
      );
    }),
  );
  const select = $(".season-select", dialog);
  const list = $(".episode-list", dialog);
  const bindEpisodes = () =>
    $$("[data-episode]", list).forEach((b) =>
      b.addEventListener("click", () =>
        navigate(`/watch/${title.id}?ep=${b.dataset.episode}`),
      ),
    );
  select?.addEventListener("change", () => {
    list.innerHTML = episodeList(title, Number(select.value)).join("");
    bindEpisodes();
  });
  if (select) bindEpisodes();
}

let heroClip = null;

function stopHeroClip() {
  heroClip?.stop();
  heroClip = null;
}

// Signed-in viewers get a muted clip behind the title, like the billboard.
function startHeroClip(title) {
  const hero = $(".modal-hero", dialog);
  const sound = $("[data-modal-sound]", dialog);
  if (!sound) return;
  const update = () => {
    sound.hidden = false;
    sound.innerHTML = previewsMuted() ? "&#128263;" : "&#128266;";
    sound.setAttribute(
      "aria-label",
      previewsMuted() ? "Turn sound on" : "Turn sound off",
    );
  };
  heroClip = startPreview(hero, title, { delay: 700 });
  sound.addEventListener("click", () => {
    setPreviewsMuted(!previewsMuted());
    update();
  });
  update();
}

function announce(open) {
  document.dispatchEvent(new CustomEvent("lumen-modal", { detail: { open } }));
}

function teardown() {
  if (!dialog) return;
  stopHeroClip();
  announce(false);
  dialog.close();
  dialog.remove();
  dialog = null;
  openedId = null;
  document.body.classList.remove("modal-open");
  returnFocus?.focus?.();
}

// Called after every route resolution: open, swap or close the modal.
export function syncModal(route) {
  const id = route.query.get("title");
  const title = id ? getTitle(id) : null;
  if (!title || route.path.startsWith("/watch")) {
    teardown();
    return;
  }
  if (id === openedId) return;
  const wasOpen = Boolean(dialog);
  if (!wasOpen) returnFocus = document.activeElement;
  stopHeroClip();
  dialog?.remove();
  const signedIn = Boolean(activeProfile());
  dialog = el(render(title, signedIn));
  openedId = id;
  document.body.append(dialog);
  document.body.classList.add("modal-open");
  dialog.showModal();
  dialog.scrollTop = 0;
  bind(title, signedIn);
  if (signedIn) startHeroClip(title);
  announce(true);
}
