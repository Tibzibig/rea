// Signed-in catalog pages: Home, Series, Films, New & Popular, My List and
// Search. Kids profiles only ever see kid-safe titles.
import { CATALOG, GENRES, getTitle } from "../catalog.js";
import { backdropArt, cardArt } from "../art.js";
import { $, $$, html, raw, toast } from "../dom.js";
import { navigate, setQuery } from "../router.js";
import {
  activeProfile,
  continueWatching,
  hasReminder,
  inMyList,
  recommendations,
  search,
  toggleMyList,
  toggleReminder,
} from "../store.js";
import {
  previewAsset,
  previewsMuted,
  setPreviewsMuted,
  startPreview,
} from "../preview.js";
import { bindRows, rowMarkup } from "./row.js";

function pool(kind) {
  const kids = activeProfile()?.kids;
  return CATALOG.filter(
    (t) => (!kids || t.kidSafe) && (!kind || t.kind === kind),
  );
}

const byPopularity = (list) =>
  [...list].sort((a, b) => b.popularity - a.popularity);

function billboard(title) {
  const listed = inMyList(title.id);
  return html`<section class="billboard">
    <div class="billboard-art">${raw(backdropArt(title))}</div>
    <div class="billboard-copy">
      ${raw(title.original ? '<p class="original-tag">&#9670; Lumen Original</p>' : "")}
      <h1 class="billboard-title">${title.name}</h1>
      <p class="billboard-syn">${title.synopsis}</p>
      <div class="billboard-actions">
        <button class="btn btn-light btn-lg" data-bb="play">
          &#9654; Play
        </button>
        <button class="btn btn-glass btn-lg" data-bb="info">
          &#9432; More info
        </button>
        <button
          class="round-btn"
          data-bb="list"
          aria-label="${listed ? "Remove from My List" : "Add to My List"}"
        >
          ${raw(listed ? "&#10003;" : "+")}
        </button>
      </div>
    </div>
    <div class="billboard-side">
      <button
        class="round-btn billboard-sound"
        data-bb="sound"
        aria-label="Turn sound on"
        hidden
      >
        &#128263;
      </button>
      <span class="billboard-rating rating-box">${title.rating}</span>
    </div>
  </section>`;
}

// Billboard preview: after a pause the clip plays muted behind the copy, the
// synopsis fades out, and a sound button appears. When the clip ends the
// artwork returns and the button turns into "replay". The clip pauses while
// the billboard is off screen or a details window is open.
function bindBillboardPreview(root, title) {
  const section = $(".billboard", root);
  const art = $(".billboard-art", root);
  const sound = $("[data-bb=sound]", root);
  if (!section || !previewAsset(title)) return;
  let handle;
  let ended = false;
  const updateSound = () => {
    sound.hidden = false;
    if (ended) {
      sound.innerHTML = "&#8635;";
      sound.setAttribute("aria-label", "Replay preview");
      return;
    }
    sound.innerHTML = previewsMuted() ? "&#128263;" : "&#128266;";
    sound.setAttribute(
      "aria-label",
      previewsMuted() ? "Turn sound on" : "Turn sound off",
    );
  };
  const play = (delay) => {
    ended = false;
    section.classList.remove("preview-ended");
    handle = startPreview(art, title, {
      delay,
      onEnd: () => {
        ended = true;
        section.classList.add("preview-ended");
        updateSound();
      },
    });
    updateSound();
  };
  sound.addEventListener("click", () => {
    if (ended) play(0);
    else setPreviewsMuted(!previewsMuted());
    updateSound();
  });
  let visible = true;
  let modalOpen = false;
  const sync = () => {
    const v = handle?.video;
    if (!v) return;
    if (visible && !modalOpen) v.play().catch(() => {});
    else v.pause();
  };
  new IntersectionObserver(
    ([entry]) => {
      visible = entry.intersectionRatio > 0.3;
      sync();
    },
    { threshold: [0, 0.3, 1] },
  ).observe(section);
  const onModal = (event) => {
    if (!section.isConnected) {
      document.removeEventListener("lumen-modal", onModal);
      return;
    }
    modalOpen = event.detail.open;
    sync();
  };
  document.addEventListener("lumen-modal", onModal);
  play(1500);
}

function bindBillboard(root, title) {
  bindBillboardPreview(root, title);
  $("[data-bb=play]", root)?.addEventListener("click", () =>
    navigate(`/watch/${title.id}`),
  );
  $("[data-bb=info]", root)?.addEventListener("click", () =>
    setQuery("title", title.id),
  );
  $("[data-bb=list]", root)?.addEventListener("click", (event) => {
    const added = toggleMyList(title.id);
    event.currentTarget.innerHTML = added ? "&#10003;" : "+";
    toast(added ? "Added to My List" : "Removed from My List");
  });
}

function genreRows(list) {
  return GENRES.map((g) =>
    rowMarkup(
      g,
      list.filter((t) => t.genres.includes(g)),
      { id: g },
    ),
  );
}

function homeRows(list) {
  const profile = activeProfile();
  const visible = new Set(list.map((t) => t.id));
  const resume = continueWatching()
    .filter((id) => visible.has(id))
    .map(getTitle);
  const mine = profile.myList.filter((id) => visible.has(id)).map(getTitle);
  const rows = [
    rowMarkup(`Continue watching for ${profile.name}`, resume, {
      id: "continue",
    }),
    '<div data-reco="top"></div>',
    rowMarkup("Top 10 today", byPopularity(list).slice(0, 10), {
      variant: "top10",
      id: "top10",
    }),
    rowMarkup("Trending now", byPopularity(list).slice(10, 28), {
      id: "trending",
    }),
    rowMarkup("My List", mine, { id: "mylist" }),
    rowMarkup(
      "New releases",
      list.filter((t) => t.isNew),
      { id: "new" },
    ),
    '<div data-reco="because"></div>',
    rowMarkup(
      "Lumen Originals",
      list.filter((t) => t.original),
      { id: "originals" },
    ),
  ];
  return [...rows, ...genreRows(list)];
}

// Personalized rows come from GET /api/recommendations and are filled in
// once the response arrives, so the rest of the page renders immediately.
async function fillRecommendations(root) {
  const profile = activeProfile();
  let reco;
  try {
    reco = await recommendations();
  } catch {
    return;
  }
  const titles = (ids) => ids.map(getTitle).filter(Boolean);
  const top = $("[data-reco=top]", root);
  if (top && reco.personalized) {
    top.innerHTML = rowMarkup(
      `Top picks for ${profile.name}`,
      titles(reco.forYou),
      {
        id: "picks",
      },
    );
    bindRows(top);
  }
  const because = $("[data-reco=because]", root);
  const source = reco.because && getTitle(reco.because.titleId);
  if (because && source) {
    because.innerHTML = rowMarkup(
      `Because you liked ${source.name}`,
      titles(reco.because.titles),
      { id: "because" },
    );
    bindRows(because);
  }
}

function catalogPage(root, { kind = null, heading = "" } = {}) {
  const list = pool(kind);
  const featured =
    byPopularity(list.filter((t) => t.original || t.isNew))[0] ?? list[0];
  const genreSelect = heading
    ? html`<div class="page-heading">
        <h1>${heading}</h1>
        <select class="genre-select" aria-label="Genre">
          <option value="">Genres</option>
          ${GENRES.map((g) => html`<option>${g}</option>`)}
        </select>
      </div>`
    : "";
  root.innerHTML = html`<main class="browse">
    ${raw(genreSelect)}${raw(billboard(featured))}
    <div class="rows">
      ${kind ? genreRows(byPopularity(list)) : homeRows(list)}
    </div>
  </main>`;
  bindBillboard(root, featured);
  bindRows(root);
  $(".genre-select", root)?.addEventListener("change", (event) => {
    const genre = event.target.value;
    for (const row of $$(".row", root))
      row.hidden = Boolean(genre) && row.dataset.row !== genre;
  });
}

function gridPage(root, heading, titles, empty) {
  root.innerHTML = html`<main class="browse grid-page">
    <h1 class="grid-heading">${raw(heading)}</h1>
    ${raw(titles.length ? "" : `<p class="empty-state">${empty}</p>`)}
    <ul class="title-grid">
      ${titles.map((t) => html`<li><button class="card" data-title="${t.id}" aria-label="${t.name}">${raw(cardArt(t))}</button></li>`)}
    </ul>
  </main>`;
  bindRows(root);
}

export function mountHome(root) {
  catalogPage(root);
  fillRecommendations(root);
}

export function mountSeries(root) {
  catalogPage(root, { kind: "series", heading: "Series" });
}

export function mountFilms(root) {
  catalogPage(root, { kind: "film", heading: "Films" });
}

export function mountMyList(root) {
  const visible = new Set(pool().map((t) => t.id));
  const titles = activeProfile()
    .myList.filter((id) => visible.has(id))
    .map(getTitle);
  gridPage(
    root,
    "My List",
    titles,
    "You haven't added any titles to your list yet. Use + on any title to save it here.",
  );
}

const TABS = [
  ["new", "New on Lumen"],
  ["soon", "Coming soon"],
  ["top-series", "Top 10 series"],
  ["top-films", "Top 10 films"],
];

export function mountNew(root, _params, query) {
  const tab = query.get("tab") ?? "new";
  const list = pool();
  let content;
  if (tab === "soon") {
    const soon = list.filter((t) => !t.isNew).slice(0, 8);
    content = html`<ol class="coming-list">
      ${soon.map(
        (t, i) =>
          html`<li class="coming-item">
            <div class="coming-date">
              <span>${["JAN", "FEB", "MAR"][i % 3]}</span
              ><strong>${((i * 3 + 4) % 28) + 1}</strong>
            </div>
            <div class="coming-art">${raw(backdropArt(t))}</div>
            <div class="coming-copy">
              <h3>${t.name}</h3>
              <p>${t.synopsis}</p>
              <p class="preview-tags">${t.genres.join(" • ")}</p>
              <button
                class="btn btn-outline"
                data-remind="${t.id}"
                aria-pressed="${hasReminder(t.id)}"
              >
                ${raw(hasReminder(t.id) ? "&#10003; Reminder set" : "&#128276; Remind me")}
              </button>
            </div>
          </li>`,
      )}
    </ol>`;
  } else {
    const titles = {
      new: list.filter((t) => t.isNew),
      "top-series": byPopularity(list.filter((t) => t.kind === "series")).slice(
        0,
        10,
      ),
      "top-films": byPopularity(list.filter((t) => t.kind === "film")).slice(
        0,
        10,
      ),
    }[tab];
    content = rowMarkup(TABS.find(([id]) => id === tab)[1], titles, {
      variant: tab.startsWith("top") ? "top10" : "",
      id: tab,
    });
  }
  root.innerHTML = html`<main class="browse new-page">
    <div class="tabs" role="tablist">
      ${TABS.map(
        ([id, label]) =>
          html`<a
            role="tab"
            class="tab ${id === tab ? "active" : ""}"
            aria-selected="${id === tab}"
            href="#/new?tab=${id}"
            >${label}</a
          >`,
      )}
    </div>
    <div class="rows">${raw(content)}</div>
  </main>`;
  bindRows(root);
  for (const button of $$("[data-remind]", root)) {
    button.addEventListener("click", () => {
      const on = toggleReminder(button.dataset.remind);
      button.setAttribute("aria-pressed", String(on));
      button.innerHTML = on ? "&#10003; Reminder set" : "&#128276; Remind me";
    });
  }
}

// Search runs on the server; a newer query supersedes any response still in
// flight so results never arrive out of order.
let searchSeq = 0;

export async function mountSearch(root, _params, query) {
  const q = query.get("q") ?? "";
  const seq = ++searchSeq;
  if (!root.querySelector(".grid-page")) {
    gridPage(root, "", [], "");
  }
  let response;
  try {
    response = await search(q);
  } catch {
    if (seq === searchSeq) toast("Search is unavailable right now.");
    return;
  }
  if (seq !== searchSeq) return;
  const results = response.results.map(getTitle).filter(Boolean);
  const suggest = response.related.length
    ? html`<p class="related">
        Explore titles related to:
        ${response.related.map((g) => html`<a href="#/search?q=${encodeURIComponent(g)}">${g}</a>`)}
      </p>`
    : "";
  gridPage(
    root,
    `${suggest}`,
    results,
    html`Your search for "${q}" did not have any matches. Try a title, genre or
    cast member.`,
  );
}
