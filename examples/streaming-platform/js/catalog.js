// Client view of the catalog: data comes from GET /api/catalog.

export const GENRES = [
  "Drama",
  "Comedy",
  "Thriller",
  "Sci-Fi",
  "Documentary",
  "Animation",
  "Romance",
  "Fantasy",
  "Crime",
  "Adventure",
];
export const RATINGS = ["G", "PG", "13+", "16+", "18+"];

export let CATALOG = [];
let BY_ID = new Map();

// The catalog is served by the API; app.js loads it before the first render
// and again after an admin edits it.
export async function loadCatalog() {
  const response = await fetch("/api/catalog", { credentials: "same-origin" });
  if (!response.ok) throw new Error(`catalog ${response.status}`);
  const { titles } = await response.json();
  CATALOG = titles;
  BY_ID = new Map(CATALOG.map((title) => [title.id, title]));
  return CATALOG;
}

export function getTitle(id) {
  return BY_ID.get(id);
}

export function formatRuntime(title) {
  if (title.kind === "series") {
    return `${title.seasons} Season${title.seasons > 1 ? "s" : ""}`;
  }
  const h = Math.floor(title.minutes / 60);
  return `${h}h ${title.minutes % 60}m`;
}

export function titleDurationSeconds(title, episode) {
  const minutes = episode ? episode.minutes : title.minutes;
  return minutes * 60;
}

export function similarTo(title, limit = 9) {
  return CATALOG.filter(
    (t) => t.id !== title.id && t.genres.some((g) => title.genres.includes(g)),
  ).slice(0, limit);
}

export function searchCatalog(query, pool = CATALOG) {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return pool.filter(
    (t) =>
      t.name.toLowerCase().includes(q) ||
      t.genres.some((g) => g.toLowerCase().includes(q)) ||
      t.cast.some((c) => c.toLowerCase().includes(q)) ||
      t.creator.toLowerCase().includes(q),
  );
}
