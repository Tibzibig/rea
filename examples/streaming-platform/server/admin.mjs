// Admin API: dashboard statistics, catalog management (titles, episodes,
// video assets) and user management. Every route requires role = admin.
import { createWriteStream } from "node:fs";
import { rm } from "node:fs/promises";
import { pipeline } from "node:stream/promises";
import { join } from "node:path";
import { randomBytes } from "node:crypto";
import { requireUser } from "./api.mjs";
import { setTitleCast, setTitleGenres, titleExists, tx } from "./db.mjs";
import {
  HttpError,
  int,
  num,
  oneOf,
  readJson,
  sendJson,
  str,
} from "./http.mjs";
import { probeDuration } from "./media.mjs";

const RATINGS = ["G", "PG", "13+", "16+", "18+"];
const MAX_UPLOAD = 1024 * 1024 * 1024;
const VIDEO_TYPES = { "video/mp4": ".mp4", "video/webm": ".webm" };

function requireAdmin(ctx) {
  const user = requireUser(ctx);
  if (user.role !== "admin") throw new HttpError(403, "admin_only");
  return user;
}

function assetRef(ctx, value) {
  if (value === null || value === undefined || value === "") return null;
  const id = int(value, "assetId", { min: 1 });
  if (!ctx.db.prepare("SELECT 1 FROM assets WHERE id = ?").get(id)) {
    throw new HttpError(400, "unknown_asset");
  }
  return id;
}

function list(value, field, max) {
  if (!Array.isArray(value))
    throw new HttpError(400, "invalid_field", `${field} must be a list`);
  return [
    ...new Set(value.map((v) => str(v, field, { min: 1, max: 60 }))),
  ].slice(0, max);
}

// Validate a title payload; `partial` allows PATCH with a subset of fields.
function titleFields(ctx, body, partial) {
  const out = {};
  const has = (k) => body[k] !== undefined;
  const need = (k) => {
    if (!partial && !has(k)) throw new HttpError(400, "missing_field", k);
    return has(k);
  };
  if (need("name")) out.name = str(body.name, "name", { min: 1, max: 120 });
  if (need("kind")) out.kind = oneOf(body.kind, "kind", ["film", "series"]);
  if (need("rating")) out.rating = oneOf(body.rating, "rating", RATINGS);
  if (need("year")) out.year = int(body.year, "year", { min: 1888, max: 2100 });
  if (has("minutes"))
    out.minutes = int(body.minutes, "minutes", { min: 0, max: 600 });
  if (has("synopsis"))
    out.synopsis = str(body.synopsis, "synopsis", { max: 1000 });
  if (has("creator")) out.creator = str(body.creator, "creator", { max: 120 });
  if (has("match")) out.match = int(body.match, "match", { min: 0, max: 100 });
  if (has("popularity"))
    out.popularity = num(body.popularity, "popularity", { min: 0, max: 1 });
  if (has("hue")) out.hue = int(body.hue, "hue", { min: 0, max: 359 });
  if (has("hue2")) out.hue2 = int(body.hue2, "hue2", { min: 0, max: 359 });
  if (has("isNew")) out.is_new = body.isNew ? 1 : 0;
  if (has("original")) out.original = body.original ? 1 : 0;
  if (has("tags")) out.tags = JSON.stringify(list(body.tags, "tags", 6));
  if (has("assetId")) out.asset_id = assetRef(ctx, body.assetId);
  return {
    columns: out,
    genres: has("genres") ? list(body.genres, "genres", 4) : null,
    cast: has("cast") ? list(body.cast, "cast", 12) : null,
  };
}

function writeTitle(ctx, id, fields) {
  const cols = Object.keys(fields.columns);
  if (cols.length) {
    ctx.db
      .prepare(
        `UPDATE titles SET ${cols.map((c) => `${c} = ?`).join(", ")} WHERE id = ?`,
      )
      .run(...cols.map((c) => fields.columns[c]), id);
  }
  if (fields.genres) setTitleGenres(ctx.db, id, fields.genres);
  if (fields.cast) setTitleCast(ctx.db, id, fields.cast);
}

function registerStats(router) {
  router.get("/api/admin/stats", (ctx) => {
    requireAdmin(ctx);
    const count = (sql) => ctx.db.prepare(sql).get().n;
    const top = ctx.db
      .prepare(
        `SELECT t.id, t.name, COUNT(*) AS plays FROM history h JOIN titles t ON t.id = h.title_id
         GROUP BY t.id ORDER BY plays DESC LIMIT 10`,
      )
      .all();
    const since = Date.now() - 7 * 24 * 3600 * 1000;
    const daily = ctx.db
      .prepare(
        `SELECT strftime('%Y-%m-%d', watched_at / 1000, 'unixepoch') AS day, COUNT(*) AS plays
         FROM history WHERE watched_at >= ? GROUP BY day ORDER BY day`,
      )
      .all(since);
    sendJson(ctx.res, 200, {
      users: count("SELECT COUNT(*) AS n FROM users"),
      profiles: count("SELECT COUNT(*) AS n FROM profiles"),
      titles: count("SELECT COUNT(*) AS n FROM titles"),
      episodes: count("SELECT COUNT(*) AS n FROM episodes"),
      assets: count("SELECT COUNT(*) AS n FROM assets"),
      plays: count("SELECT COUNT(*) AS n FROM history"),
      activeSessions: ctx.db
        .prepare("SELECT COUNT(*) AS n FROM sessions WHERE expires_at > ?")
        .get(Date.now()).n,
      plans: ctx.db
        .prepare("SELECT plan, COUNT(*) AS n FROM users GROUP BY plan")
        .all(),
      top,
      daily,
    });
  });
}

function registerTitles(router) {
  router.post("/api/admin/titles", async (ctx) => {
    requireAdmin(ctx);
    const fields = titleFields(ctx, await readJson(ctx.req), false);
    const id = `t${Date.now().toString(36)}${randomBytes(2).toString("hex")}`;
    tx(ctx.db, () => {
      ctx.db
        .prepare(
          "INSERT INTO titles (id, name, kind, rating, year, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        )
        .run(
          id,
          fields.columns.name,
          fields.columns.kind,
          fields.columns.rating,
          fields.columns.year,
          Date.now(),
        );
      writeTitle(ctx, id, fields);
    });
    sendJson(ctx.res, 201, { id });
  });

  router.patch("/api/admin/titles/:id", async (ctx) => {
    requireAdmin(ctx);
    if (!titleExists(ctx.db, ctx.params.id))
      throw new HttpError(404, "title_not_found");
    const fields = titleFields(ctx, await readJson(ctx.req), true);
    tx(ctx.db, () => writeTitle(ctx, ctx.params.id, fields));
    sendJson(ctx.res, 200, { ok: true });
  });

  router.delete("/api/admin/titles/:id", (ctx) => {
    requireAdmin(ctx);
    const { changes } = ctx.db
      .prepare("DELETE FROM titles WHERE id = ?")
      .run(ctx.params.id);
    if (!changes) throw new HttpError(404, "title_not_found");
    sendJson(ctx.res, 200, { ok: true });
  });

  router.post("/api/admin/titles/:id/episodes", async (ctx) => {
    requireAdmin(ctx);
    const titleId = ctx.params.id;
    const title = ctx.db
      .prepare("SELECT kind FROM titles WHERE id = ?")
      .get(titleId);
    if (!title) throw new HttpError(404, "title_not_found");
    if (title.kind !== "series") throw new HttpError(409, "not_a_series");
    const body = await readJson(ctx.req);
    const season = int(body.season, "season", { min: 1, max: 50 });
    const number =
      body.number === undefined
        ? (ctx.db
            .prepare(
              "SELECT MAX(number) AS n FROM episodes WHERE title_id = ? AND season = ?",
            )
            .get(titleId, season).n ?? 0) + 1
        : int(body.number, "number", { min: 1, max: 500 });
    try {
      const { lastInsertRowid } = ctx.db
        .prepare(
          `INSERT INTO episodes (title_id, season, number, name, minutes, synopsis, asset_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)`,
        )
        .run(
          titleId,
          season,
          number,
          str(body.name, "name", { min: 1, max: 120 }),
          int(body.minutes ?? 45, "minutes", { min: 1, max: 600 }),
          str(body.synopsis ?? "", "synopsis", { max: 1000 }),
          assetRef(ctx, body.assetId),
        );
      sendJson(ctx.res, 201, { id: Number(lastInsertRowid), season, number });
    } catch (error) {
      if (String(error.message).includes("UNIQUE"))
        throw new HttpError(409, "episode_exists");
      throw error;
    }
  });

  router.patch("/api/admin/episodes/:id", async (ctx) => {
    requireAdmin(ctx);
    const id = int(ctx.params.id, "episode", { min: 1 });
    const body = await readJson(ctx.req);
    const updates = {};
    if (body.name !== undefined)
      updates.name = str(body.name, "name", { min: 1, max: 120 });
    if (body.minutes !== undefined)
      updates.minutes = int(body.minutes, "minutes", { min: 1, max: 600 });
    if (body.synopsis !== undefined)
      updates.synopsis = str(body.synopsis, "synopsis", { max: 1000 });
    if (body.assetId !== undefined)
      updates.asset_id = assetRef(ctx, body.assetId);
    const sets = Object.keys(updates).map((c) => `${c} = ?`);
    const args = Object.values(updates);
    if (!sets.length) throw new HttpError(400, "nothing_to_update");
    const { changes } = ctx.db
      .prepare(`UPDATE episodes SET ${sets.join(", ")} WHERE id = ?`)
      .run(...args, id);
    if (!changes) throw new HttpError(404, "episode_not_found");
    sendJson(ctx.res, 200, { ok: true });
  });

  router.delete("/api/admin/episodes/:id", (ctx) => {
    requireAdmin(ctx);
    const { changes } = ctx.db
      .prepare("DELETE FROM episodes WHERE id = ?")
      .run(int(ctx.params.id, "episode", { min: 1 }));
    if (!changes) throw new HttpError(404, "episode_not_found");
    sendJson(ctx.res, 200, { ok: true });
  });
}

function registerAssets(router) {
  router.get("/api/admin/assets", (ctx) => {
    requireAdmin(ctx);
    const assets = ctx.db
      .prepare(
        `SELECT a.id, a.label, a.mime, a.size, a.duration, a.created_at,
          (SELECT COUNT(*) FROM titles t WHERE t.asset_id = a.id) +
          (SELECT COUNT(*) FROM episodes e WHERE e.asset_id = a.id) AS used_by
         FROM assets a ORDER BY a.id DESC`,
      )
      .all();
    sendJson(ctx.res, 200, { assets });
  });

  // Raw upload: body is the video file; X-Filename names it for the admin list.
  router.post("/api/admin/assets", async (ctx) => {
    requireAdmin(ctx);
    const mime = (ctx.req.headers["content-type"] ?? "").split(";")[0];
    const ext = VIDEO_TYPES[mime];
    if (!ext)
      throw new HttpError(415, "video_required", "Upload an MP4 or WebM file");
    const declared = Number(ctx.req.headers["content-length"]);
    if (!Number.isFinite(declared) || declared <= 0)
      throw new HttpError(411, "length_required");
    if (declared > MAX_UPLOAD) throw new HttpError(413, "upload_too_large");
    const file = `upload-${Date.now()}-${randomBytes(4).toString("hex")}${ext}`;
    const path = join(ctx.mediaDir, file);
    try {
      await pipeline(ctx.req, createWriteStream(path, { flags: "wx" }));
    } catch (error) {
      await rm(path, { force: true });
      throw error;
    }
    const label = decodeURIComponent(
      String(ctx.req.headers["x-filename"] ?? file),
    ).slice(0, 120);
    const duration = await probeDuration(path);
    const { lastInsertRowid } = ctx.db
      .prepare(
        "INSERT INTO assets (file, mime, size, duration, label, created_at) VALUES (?, ?, ?, ?, ?, ?)",
      )
      .run(file, mime, declared, duration, label, Date.now());
    sendJson(ctx.res, 201, { id: Number(lastInsertRowid), duration });
  });
}

function registerUsers(router) {
  router.get("/api/admin/users", (ctx) => {
    requireAdmin(ctx);
    const users = ctx.db
      .prepare(
        `SELECT u.id, u.email, u.role, u.plan, u.created_at,
          (SELECT COUNT(*) FROM profiles p WHERE p.user_id = u.id) AS profiles,
          (SELECT COUNT(*) FROM history h JOIN profiles p ON p.id = h.profile_id WHERE p.user_id = u.id) AS plays
         FROM users u ORDER BY u.id`,
      )
      .all();
    sendJson(ctx.res, 200, { users });
  });

  router.patch("/api/admin/users/:id", async (ctx) => {
    const admin = requireAdmin(ctx);
    const id = int(ctx.params.id, "user", { min: 1 });
    const body = await readJson(ctx.req);
    if (id === admin.id && body.role === "member")
      throw new HttpError(409, "cannot_demote_self");
    if (body.role !== undefined) {
      ctx.db
        .prepare("UPDATE users SET role = ? WHERE id = ?")
        .run(oneOf(body.role, "role", ["member", "admin"]), id);
    }
    if (body.plan !== undefined) {
      ctx.db
        .prepare("UPDATE users SET plan = ? WHERE id = ?")
        .run(oneOf(body.plan, "plan", ["basic", "standard", "premium"]), id);
    }
    sendJson(ctx.res, 200, { ok: true });
  });

  router.delete("/api/admin/users/:id", (ctx) => {
    const admin = requireAdmin(ctx);
    const id = int(ctx.params.id, "user", { min: 1 });
    if (id === admin.id) throw new HttpError(409, "cannot_delete_self");
    const { changes } = ctx.db
      .prepare("DELETE FROM users WHERE id = ?")
      .run(id);
    if (!changes) throw new HttpError(404, "user_not_found");
    sendJson(ctx.res, 200, { ok: true });
  });
}

export function registerAdminApi(router) {
  registerStats(router);
  registerTitles(router);
  registerAssets(router);
  registerUsers(router);
}
