// Placeholder catalog. Every title, synopsis and person name is invented and
// generated deterministically so the app needs no network or media assets.

const ADJECTIVES = [
  "Silent",
  "Crimson",
  "Hollow",
  "Electric",
  "Paper",
  "Midnight",
  "Glass",
  "Northern",
  "Burning",
  "Quiet",
  "Velvet",
  "Iron",
  "Last",
  "Distant",
  "Wild",
  "Golden",
  "Broken",
  "Hidden",
  "Neon",
  "Salt",
];
const NOUNS = [
  "Harbor",
  "Orchard",
  "Signal",
  "Kingdom",
  "Archive",
  "Tide",
  "Circuit",
  "Lantern",
  "Meridian",
  "Garden",
  "Frontier",
  "Echo",
  "Atlas",
  "Comet",
  "Parade",
  "Vault",
  "Hollow",
  "Canyon",
  "Station",
  "Choir",
];
const FIRST = [
  "Ari",
  "Noa",
  "Teo",
  "Mina",
  "Jules",
  "Ravi",
  "Ines",
  "Kai",
  "Lior",
  "Sana",
  "Oskar",
  "Yara",
  "Bram",
  "Zuri",
  "Elio",
  "Maren",
];
const LAST = [
  "Vance",
  "Okafor",
  "Lindqvist",
  "Moreau",
  "Haddad",
  "Castell",
  "Brightwater",
  "Nakamura",
  "Ferreira",
  "Quill",
  "Adeyemi",
  "Sorensen",
];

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
const KID_SAFE = new Set(["G", "PG"]);

const PLOTS = [
  "A reluctant {role} uncovers a secret that ties a small town to a decades-old disappearance.",
  "When the power fails across the city, a {role} must lead strangers through one impossible night.",
  "Two rivals are forced to share a {place} and discover they want the same forbidden thing.",
  "An unlikely crew of misfits plans one last job inside a {place} nobody has ever left.",
  "A {role} wakes up with someone else's memories and a deadline only they can see.",
  "Three generations of one family return to the {place} that made — and nearly broke — them.",
  "A cheerful {role} accidentally becomes the most wanted person on the planet.",
  "Deep beneath the ice, a {role} hears a signal that should not exist.",
];
const ROLES = [
  "cartographer",
  "night nurse",
  "street magician",
  "botanist",
  "radio host",
  "detective",
  "pastry chef",
  "ship's engineer",
  "archivist",
];
const PLACES = [
  "lighthouse",
  "orbital station",
  "seaside hotel",
  "vineyard",
  "border town",
  "museum",
  "submarine",
  "boarding school",
];

// Small seeded PRNG (mulberry32) so the catalog is identical on every load.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function pick(rand, list) {
  return list[Math.floor(rand() * list.length)];
}

function person(rand) {
  return `${pick(rand, FIRST)} ${pick(rand, LAST)}`;
}

function makeEpisodes(rand, seasons) {
  const result = [];
  for (let s = 1; s <= seasons; s += 1) {
    const count = 4 + Math.floor(rand() * 5);
    for (let e = 1; e <= count; e += 1) {
      result.push({
        season: s,
        number: e,
        title: `${pick(rand, ADJECTIVES)} ${pick(rand, NOUNS)}`,
        minutes: 38 + Math.floor(rand() * 22),
        synopsis: pick(rand, PLOTS)
          .replace("{role}", pick(rand, ROLES))
          .replace("{place}", pick(rand, PLACES)),
      });
    }
  }
  return result;
}

function makeTitle(index) {
  const rand = rng(index * 7919 + 17);
  const kind = rand() < 0.55 ? "series" : "film";
  const genres = [pick(rand, GENRES)];
  const second = pick(rand, GENRES);
  if (second !== genres[0]) genres.push(second);
  let rating = pick(rand, RATINGS);
  if (genres.includes("Animation") && rand() < 0.7)
    rating = pick(rand, ["G", "PG"]);
  const seasons = kind === "series" ? 1 + Math.floor(rand() * 4) : 0;
  const name = `The ${pick(rand, ADJECTIVES)} ${pick(rand, NOUNS)}`;
  return {
    id: `t${index}`,
    name: rand() < 0.35 ? name.replace("The ", "") : name,
    kind,
    genres,
    rating,
    kidSafe: KID_SAFE.has(rating),
    year: 2008 + Math.floor(rand() * 19),
    match: 70 + Math.floor(rand() * 30),
    minutes: kind === "film" ? 85 + Math.floor(rand() * 70) : 0,
    seasons,
    episodes: kind === "series" ? makeEpisodes(rand, seasons) : [],
    hue: Math.floor(rand() * 360),
    hue2: Math.floor(rand() * 360),
    shape: Math.floor(rand() * 4),
    isNew: rand() < 0.22,
    original: rand() < 0.3,
    popularity: rand(),
    synopsis: pick(rand, PLOTS)
      .replace("{role}", pick(rand, ROLES))
      .replace("{place}", pick(rand, PLACES)),
    cast: [person(rand), person(rand), person(rand)],
    creator: person(rand),
    tags: [
      pick(rand, [
        "Gripping",
        "Witty",
        "Heartfelt",
        "Dark",
        "Feel-good",
        "Suspenseful",
        "Quirky",
        "Epic",
      ]),
      pick(rand, [
        "Slow burn",
        "Binge-worthy",
        "Award-winning",
        "Cult favorite",
        "Ensemble",
      ]),
    ],
  };
}

export const CATALOG = Array.from({ length: 72 }, (_, i) => makeTitle(i + 1));
const BY_ID = new Map(CATALOG.map((title) => [title.id, title]));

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
