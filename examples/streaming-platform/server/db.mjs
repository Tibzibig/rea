// SQLite schema, seeding and data access. Uses Node's built-in node:sqlite so
// the demo has no dependencies. The database owns all persistent state;
// HTTP handlers in api.mjs only translate requests into these calls.
import { DatabaseSync } from "node:sqlite";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { generateCatalog } from "./seed-data.mjs";

const SCHEMA = `
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
  plan TEXT NOT NULL DEFAULT 'standard' CHECK (plan IN ('basic', 'standard', 'premium')),
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  profile_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  kids INTEGER NOT NULL DEFAULT 0,
  color TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
  id INTEGER PRIMARY KEY,
  file TEXT NOT NULL,
  mime TEXT NOT NULL,
  size INTEGER NOT NULL,
  duration REAL,
  label TEXT,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS titles (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('film', 'series')),
  rating TEXT NOT NULL,
  year INTEGER NOT NULL,
  match INTEGER NOT NULL DEFAULT 80,
  minutes INTEGER NOT NULL DEFAULT 0,
  synopsis TEXT NOT NULL DEFAULT '',
  creator TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  hue INTEGER NOT NULL DEFAULT 260,
  hue2 INTEGER NOT NULL DEFAULT 30,
  shape INTEGER NOT NULL DEFAULT 0,
  is_new INTEGER NOT NULL DEFAULT 0,
  original INTEGER NOT NULL DEFAULT 0,
  popularity REAL NOT NULL DEFAULT 0.5,
  asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS genres (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS title_genres (
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  genre_id INTEGER NOT NULL REFERENCES genres(id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  PRIMARY KEY (title_id, genre_id)
);
CREATE TABLE IF NOT EXISTS people (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS credits (
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  person_id INTEGER NOT NULL REFERENCES people(id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  PRIMARY KEY (title_id, person_id)
);
CREATE TABLE IF NOT EXISTS episodes (
  id INTEGER PRIMARY KEY,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  season INTEGER NOT NULL,
  number INTEGER NOT NULL,
  name TEXT NOT NULL,
  minutes INTEGER NOT NULL,
  synopsis TEXT NOT NULL DEFAULT '',
  asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
  UNIQUE (title_id, season, number)
);
CREATE TABLE IF NOT EXISTS my_list (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  added_at INTEGER NOT NULL,
  PRIMARY KEY (profile_id, title_id)
);
CREATE TABLE IF NOT EXISTS ratings (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  value TEXT NOT NULL CHECK (value IN ('down', 'up', 'love')),
  PRIMARY KEY (profile_id, title_id)
);
CREATE TABLE IF NOT EXISTS progress (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  episode_key TEXT,
  position REAL NOT NULL,
  duration REAL NOT NULL,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (profile_id, title_id)
);
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  episode_key TEXT,
  watched_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS history_profile ON history(profile_id, watched_at DESC);
CREATE TABLE IF NOT EXISTS reminders (
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  title_id TEXT NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
  PRIMARY KEY (profile_id, title_id)
);
`;

export const AVATAR_COLORS = [
  "#7c5cff",
  "#f5b942",
  "#2ec4b6",
  "#ff6b6b",
  "#4dabf7",
];
export const KID_RATINGS = new Set(["G", "PG"]);

export function openDatabase(dataDir) {
  mkdirSync(dataDir, { recursive: true });
  const db = new DatabaseSync(join(dataDir, "lumen.db"));
  db.exec(SCHEMA);
  return db;
}

export function tx(db, fn) {
  db.exec("BEGIN");
  try {
    const result = fn();
    db.exec("COMMIT");
    return result;
  } catch (error) {
    db.exec("ROLLBACK");
    throw error;
  }
}

function idFor(db, table, name) {
  db.prepare(`INSERT OR IGNORE INTO ${table} (name) VALUES (?)`).run(name);
  return db.prepare(`SELECT id FROM ${table} WHERE name = ?`).get(name).id;
}

export function setTitleGenres(db, titleId, genres) {
  db.prepare("DELETE FROM title_genres WHERE title_id = ?").run(titleId);
  genres.forEach((g, i) =>
    db
      .prepare(
        "INSERT INTO title_genres (title_id, genre_id, position) VALUES (?, ?, ?)",
      )
      .run(titleId, idFor(db, "genres", g), i),
  );
}

export function setTitleCast(db, titleId, cast) {
  db.prepare("DELETE FROM credits WHERE title_id = ?").run(titleId);
  cast.forEach((name, i) =>
    db
      .prepare(
        "INSERT OR IGNORE INTO credits (title_id, person_id, position) VALUES (?, ?, ?)",
      )
      .run(titleId, idFor(db, "people", name), i),
  );
}

// Seed the catalog once; existing rows (including admin edits) are kept.
export function seedCatalog(db, assetIds = []) {
  if (db.prepare("SELECT COUNT(*) AS n FROM titles").get().n > 0) return false;
  const now = Date.now();
  let next = 0;
  const nextAsset = () =>
    assetIds.length ? assetIds[next++ % assetIds.length] : null;
  tx(db, () => {
    for (const t of generateCatalog()) {
      db.prepare(
        `INSERT INTO titles (id, name, kind, rating, year, match, minutes, synopsis,
          creator, tags, hue, hue2, shape, is_new, original, popularity, asset_id, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      ).run(
        t.id,
        t.name,
        t.kind,
        t.rating,
        t.year,
        t.match,
        t.minutes,
        t.synopsis,
        t.creator,
        JSON.stringify(t.tags),
        t.hue,
        t.hue2,
        t.shape,
        t.isNew ? 1 : 0,
        t.original ? 1 : 0,
        t.popularity,
        t.kind === "film" ? nextAsset() : null,
        now,
      );
      setTitleGenres(db, t.id, t.genres);
      setTitleCast(db, t.id, t.cast);
      for (const e of t.episodes) {
        db.prepare(
          `INSERT INTO episodes (title_id, season, number, name, minutes, synopsis, asset_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)`,
        ).run(
          t.id,
          e.season,
          e.number,
          e.title,
          e.minutes,
          e.synopsis,
          nextAsset(),
        );
      }
    }
  });
  return true;
}

// ---- Catalog reads ------------------------------------------------------------

function assetView(row, prefix = "") {
  const id = row[`${prefix}asset_id`];
  if (!id) return null;
  return { id, duration: row[`${prefix}asset_duration`] ?? null };
}

export function listTitles(db) {
  const titles = db
    .prepare(
      `SELECT t.*, a.duration AS asset_duration FROM titles t
       LEFT JOIN assets a ON a.id = t.asset_id ORDER BY t.id`,
    )
    .all();
  const genres = groupBy(
    db
      .prepare(
        `SELECT tg.title_id, g.name FROM title_genres tg JOIN genres g ON g.id = tg.genre_id
       ORDER BY tg.position`,
      )
      .all(),
  );
  const cast = groupBy(
    db
      .prepare(
        `SELECT c.title_id, p.name FROM credits c JOIN people p ON p.id = c.person_id
       ORDER BY c.position`,
      )
      .all(),
  );
  const episodes = new Map();
  for (const e of db
    .prepare(
      `SELECT e.*, a.duration AS asset_duration FROM episodes e
       LEFT JOIN assets a ON a.id = e.asset_id ORDER BY e.title_id, e.season, e.number`,
    )
    .all()) {
    if (!episodes.has(e.title_id)) episodes.set(e.title_id, []);
    episodes.get(e.title_id).push({
      id: e.id,
      season: e.season,
      number: e.number,
      title: e.name,
      minutes: e.minutes,
      synopsis: e.synopsis,
      asset: assetView(e),
    });
  }
  return titles.map((t) => toTitle(t, genres, cast, episodes));
}

function groupBy(rows) {
  const map = new Map();
  for (const r of rows) {
    if (!map.has(r.title_id)) map.set(r.title_id, []);
    map.get(r.title_id).push(r.name);
  }
  return map;
}

function toTitle(t, genres, cast, episodes) {
  const eps = episodes.get(t.id) ?? [];
  return {
    id: t.id,
    name: t.name,
    kind: t.kind,
    genres: genres.get(t.id) ?? [],
    rating: t.rating,
    kidSafe: KID_RATINGS.has(t.rating),
    year: t.year,
    match: t.match,
    minutes: t.minutes,
    seasons: new Set(eps.map((e) => e.season)).size,
    episodes: eps,
    hue: t.hue,
    hue2: t.hue2,
    shape: t.shape,
    isNew: Boolean(t.is_new),
    original: Boolean(t.original),
    popularity: t.popularity,
    synopsis: t.synopsis,
    cast: cast.get(t.id) ?? [],
    creator: t.creator,
    tags: JSON.parse(t.tags),
    asset: assetView(t),
  };
}

export function titleExists(db, id) {
  return Boolean(db.prepare("SELECT 1 FROM titles WHERE id = ?").get(id));
}
