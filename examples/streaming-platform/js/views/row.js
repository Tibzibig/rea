// Content rows: paged horizontal carousels with arrow controls, page
// indicators, keyboard support and a delayed hover preview card.
import { formatRuntime, getTitle } from "../catalog.js";
import { cardArt, posterArt } from "../art.js";
import { $, $$, el, html, raw, toast } from "../dom.js";
import { startPreview } from "../preview.js";
import { navigate, setQuery } from "../router.js";
import {
  inMyList,
  progressFor,
  rate,
  ratingFor,
  toggleMyList,
} from "../store.js";

const HOVER_DELAY = 450;

export function perPage(width = window.innerWidth) {
  if (width >= 1400) return 6;
  if (width >= 1100) return 5;
  if (width >= 800) return 4;
  if (width >= 500) return 3;
  return 2;
}

function progressBar(title) {
  const p = progressFor(title.id);
  if (!p) return "";
  const pct = Math.round((p.position / p.duration) * 100);
  return `<span class="card-progress"><span style="width:${pct}%"></span></span>`;
}

function card(title, variant, index) {
  if (variant === "top10") {
    return html`<li class="row-item top10-item">
      <button
        class="card top10-card"
        data-title="${title.id}"
        aria-label="${index + 1}. ${title.name}"
      >
        <span class="top10-rank" aria-hidden="true">${index + 1}</span
        >${raw(posterArt(title))}
      </button>
    </li>`;
  }
  return html`<li class="row-item">
    <button class="card" data-title="${title.id}" aria-label="${title.name}">
      ${raw(cardArt(title))}${raw(title.isNew ? '<span class="badge-new">New</span>' : "")}${raw(progressBar(title))}
    </button>
  </li>`;
}

export function rowMarkup(label, titles, { variant = "", id = "" } = {}) {
  if (!titles.length) return "";
  return html`<section class="row ${variant}" data-row="${id || label}">
    <h2 class="row-title">
      ${label}<span class="row-indicators" aria-hidden="true"></span>
    </h2>
    <div class="row-viewport">
      <button class="row-arrow prev" aria-label="Previous titles" hidden>
        &#10094;
      </button>
      <ul class="row-track">
        ${titles.map((t, i) => card(t, variant, i))}
      </ul>
      <button class="row-arrow next" aria-label="More titles">&#10095;</button>
    </div>
  </section>`;
}

function setupRow(row) {
  const track = $(".row-track", row);
  const prev = $(".prev", row);
  const next = $(".next", row);
  const dots = $(".row-indicators", row);
  const count = track.children.length;
  let page = 0;

  const update = () => {
    const per = perPage();
    const pages = Math.max(1, Math.ceil(count / per));
    page = Math.min(page, pages - 1);
    row.style.setProperty("--per-page", per);
    track.style.transform = `translateX(${-page * 100}%)`;
    prev.hidden = page === 0;
    next.hidden = page >= pages - 1;
    dots.innerHTML = Array.from(
      { length: pages },
      (_, i) => `<span class="${i === page ? "on" : ""}"></span>`,
    ).join("");
    row.dataset.page = String(page);
  };
  prev.addEventListener("click", () => {
    page -= 1;
    update();
  });
  next.addEventListener("click", () => {
    page += 1;
    update();
  });
  row.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight" && !next.hidden) next.click();
    if (event.key === "ArrowLeft" && !prev.hidden) prev.click();
  });
  row.update = update;
  update();
}

// ---- Hover preview ----------------------------------------------------------

let hoverTimer;
let preview;
let previewClip = null;

function hidePreview() {
  previewClip?.stop();
  previewClip = null;
  preview?.remove();
  preview = null;
}

function removePreview() {
  clearTimeout(hoverTimer);
  hidePreview();
}

function previewMarkup(title) {
  const listed = inMyList(title.id);
  const rating = ratingFor(title.id);
  return html`<div
    class="preview-card"
    role="dialog"
    aria-label="${title.name} preview"
  >
    <div class="preview-art">${raw(cardArt(title))}</div>
    <div class="preview-body">
      <div class="preview-actions">
        <button class="round-btn play" data-act="play" aria-label="Play">
          &#9654;
        </button>
        <button
          class="round-btn"
          data-act="list"
          aria-label="${listed ? "Remove from My List" : "Add to My List"}"
        >
          ${raw(listed ? "&#10003;" : "+")}
        </button>
        <button
          class="round-btn ${rating === "up" ? "on" : ""}"
          data-act="up"
          aria-label="I like this"
        >
          &#128077;
        </button>
        <button class="round-btn more" data-act="info" aria-label="More info">
          &#8964;
        </button>
      </div>
      <p class="preview-meta">
        <span class="match">${title.match}% match</span
        ><span class="rating-box">${title.rating}</span
        ><span>${formatRuntime(title)}</span>
      </p>
      <p class="preview-tags">${title.genres.join(" • ")}</p>
    </div>
  </div>`;
}

function showPreview(cardButton) {
  const title = getTitle(cardButton.dataset.title);
  const rect = cardButton.getBoundingClientRect();
  preview = el(previewMarkup(title));
  const width = Math.max(rect.width * 1.5, 260);
  let left = rect.left + rect.width / 2 - width / 2;
  left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
  Object.assign(preview.style, {
    left: `${left + window.scrollX}px`,
    top: `${rect.top + window.scrollY - rect.height * 0.25}px`,
    width: `${width}px`,
  });
  preview.addEventListener("mouseleave", removePreview);
  preview.addEventListener("click", (event) => onPreviewAction(event, title));
  document.body.append(preview);
  previewClip = startPreview($(".preview-art", preview), title, { delay: 600 });
}

function onPreviewAction(event, title) {
  const act = event.target.closest("[data-act]")?.dataset.act;
  if (!act) return;
  if (act === "play") {
    removePreview();
    navigate(`/watch/${title.id}`);
  } else if (act === "info") {
    removePreview();
    setQuery("title", title.id);
  } else if (act === "list") {
    const added = toggleMyList(title.id);
    event.target.closest("button").innerHTML = added ? "&#10003;" : "+";
    toast(added ? "Added to My List" : "Removed from My List");
  } else if (act === "up") {
    const value = rate(title.id, "up");
    event.target.closest("button").classList.toggle("on", value === "up");
  }
}

export function bindRows(root) {
  for (const row of $$(".row", root)) setupRow(row);
  for (const button of $$(".card", root)) {
    button.addEventListener("click", () => {
      removePreview();
      setQuery("title", button.dataset.title);
    });
    button.addEventListener("mouseenter", () => {
      if (!window.matchMedia("(hover: hover)").matches) return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => {
        hidePreview();
        if (button.isConnected && button.matches(":hover")) showPreview(button);
      }, HOVER_DELAY);
    });
    button.addEventListener("mouseleave", (event) => {
      clearTimeout(hoverTimer);
      if (preview && !preview.contains(event.relatedTarget)) removePreview();
    });
  }
}

let resizeFrame;
window.addEventListener("resize", () => {
  cancelAnimationFrame(resizeFrame);
  resizeFrame = requestAnimationFrame(() => {
    removePreview();
    for (const row of $$(".row")) row.update?.();
  });
});
// Scrolling hides a visible preview; a pending one still opens if the pointer
// rests on its card once scrolling stops.
window.addEventListener("scroll", hidePreview, { passive: true });
window.addEventListener("hashchange", removePreview);
