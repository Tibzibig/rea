// Member API: accounts, profiles, catalog, search, My List, ratings, progress,
// history, reminders and recommendations.
import {
  createSession,
  endSession,
  hashPassword,
  rateLimited,
  sessionCookie,
  verifyPassword,
} from "./auth.mjs";
import {
  AVATAR_COLORS,
  KID_RATINGS,
  listTitles,
  titleExists,
  tx,
} from "./db.mjs";
import {
  HttpError,
  int,
  num,
  oneOf,
  readJson,
  sendJson,
  str,
} from "./http.mjs";
import { recommend } from "./recommend.mjs";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PLANS = ["basic", "standard", "premium"];
const MAX_PROFILES = 5;

export function requireUser(ctx) {
  if (!ctx.session) throw new HttpError(401, "sign_in_required");
  return ctx.session.user;
}

export function requireProfile(ctx) {
  requireUser(ctx);
  if (!ctx.session.profileId) throw new HttpError(409, "profile_required");
  return ctx.db
    .prepare("SELECT * FROM profiles WHERE id = ? AND user_id = ?")
    .get(ctx.session.profileId, ctx.session.user.id);
}

function ownedProfile(ctx, id) {
  const profile = ctx.db
    .prepare("SELECT * FROM profiles WHERE id = ? AND user_id = ?")
    .get(int(id, "profile", { min: 1 }), requireUser(ctx).id);
  if (!profile) throw new HttpError(404, "profile_not_found");
  return profile;
}

function knownTitle(ctx, id) {
  if (!titleExists(ctx.db, id)) throw new HttpError(404, "title_not_found");
  return id;
}

function profileView(p) {
  return { id: p.id, name: p.name, kids: Boolean(p.kids), color: p.color };
}

function addProfile(db, userId, name, kids) {
  const count = db
    .prepare("SELECT COUNT(*) AS n FROM profiles WHERE user_id = ?")
    .get(userId).n;
  if (count >= MAX_PROFILES) throw new HttpError(409, "profile_limit");
  const { lastInsertRowid } = db
    .prepare(
      "INSERT INTO profiles (user_id, name, kids, color, created_at) VALUES (?, ?, ?, ?, ?)",
    )
    .run(
      userId,
      name,
      kids ? 1 : 0,
      AVATAR_COLORS[count % AVATAR_COLORS.length],
      Date.now(),
    );
  return Number(lastInsertRowid);
}

// Everything the client needs to render a signed-in session in one call.
function meView(ctx) {
  const { db, session } = ctx;
  if (!session) return { account: null };
  const profiles = db
    .prepare("SELECT * FROM profiles WHERE user_id = ? ORDER BY id")
    .all(session.user.id)
    .map(profileView);
  const pid = session.profileId;
  const state = { myList: [], ratings: {}, progress: {}, reminders: [] };
  if (pid) {
    state.myList = db
      .prepare(
        "SELECT title_id FROM my_list WHERE profile_id = ? ORDER BY added_at DESC",
      )
      .all(pid)
      .map((r) => r.title_id);
    for (const r of db
      .prepare("SELECT title_id, value FROM ratings WHERE profile_id = ?")
      .all(pid)) {
      state.ratings[r.title_id] = r.value;
    }
    for (const r of db
      .prepare("SELECT * FROM progress WHERE profile_id = ?")
      .all(pid)) {
      state.progress[r.title_id] = {
        position: r.position,
        duration: r.duration,
        episodeKey: r.episode_key,
        updated: r.updated_at,
      };
    }
    state.reminders = db
      .prepare("SELECT title_id FROM reminders WHERE profile_id = ?")
      .all(pid)
      .map((r) => r.title_id);
  }
  return { account: { ...session.user, profiles }, profileId: pid, state };
}

function registerAuth(router) {
  router.post("/api/auth/signup", async (ctx) => {
    if (rateLimited(`signup:${ctx.ip}`))
      throw new HttpError(429, "too_many_attempts");
    const body = await readJson(ctx.req);
    const email = str(body.email, "email", { max: 254 }).toLowerCase();
    if (!EMAIL_RE.test(email)) throw new HttpError(400, "invalid_email");
    const password = str(body.password, "password", { min: 6, max: 60 });
    const plan = oneOf(body.plan ?? "standard", "plan", PLANS);
    const passwordHash = await hashPassword(password);
    const userId = tx(ctx.db, () => {
      if (ctx.db.prepare("SELECT 1 FROM users WHERE email = ?").get(email)) {
        throw new HttpError(409, "account_exists");
      }
      const id = Number(
        ctx.db
          .prepare(
            "INSERT INTO users (email, password_hash, plan, created_at) VALUES (?, ?, ?, ?)",
          )
          .run(email, passwordHash, plan, Date.now()).lastInsertRowid,
      );
      addProfile(ctx.db, id, email.split("@")[0].slice(0, 20) || "You", false);
      addProfile(ctx.db, id, "Kids", true);
      return id;
    });
    const token = createSession(ctx.db, userId);
    sendJson(
      ctx.res,
      201,
      { ok: true },
      { "set-cookie": sessionCookie(token, ctx.secure) },
    );
  });

  router.post("/api/auth/login", async (ctx) => {
    if (rateLimited(`login:${ctx.ip}`))
      throw new HttpError(429, "too_many_attempts");
    const body = await readJson(ctx.req);
    const email = str(body.email, "email", { max: 254 }).toLowerCase();
    const password = str(body.password, "password", { max: 200 });
    const user = ctx.db
      .prepare("SELECT * FROM users WHERE email = ?")
      .get(email);
    if (!user || !(await verifyPassword(password, user.password_hash))) {
      throw new HttpError(401, "invalid_credentials");
    }
    const token = createSession(ctx.db, user.id);
    sendJson(
      ctx.res,
      200,
      { ok: true },
      { "set-cookie": sessionCookie(token, ctx.secure) },
    );
  });

  router.post("/api/auth/logout", (ctx) => {
    endSession(ctx.db, ctx.session);
    sendJson(
      ctx.res,
      200,
      { ok: true },
      { "set-cookie": sessionCookie("", ctx.secure) },
    );
  });

  router.get("/api/auth/exists", (ctx) => {
    const email = (ctx.url.searchParams.get("email") ?? "").toLowerCase();
    const exists = Boolean(
      ctx.db.prepare("SELECT 1 FROM users WHERE email = ?").get(email),
    );
    sendJson(ctx.res, 200, { exists });
  });

  router.get("/api/me", (ctx) => sendJson(ctx.res, 200, meView(ctx)));

  router.patch("/api/account", async (ctx) => {
    const user = requireUser(ctx);
    const body = await readJson(ctx.req);
    ctx.db
      .prepare("UPDATE users SET plan = ? WHERE id = ?")
      .run(oneOf(body.plan, "plan", PLANS), user.id);
    sendJson(ctx.res, 200, { ok: true });
  });

  router.delete("/api/account", (ctx) => {
    const user = requireUser(ctx);
    if (user.role === "admin") throw new HttpError(409, "admin_cannot_cancel");
    ctx.db.prepare("DELETE FROM users WHERE id = ?").run(user.id);
    sendJson(
      ctx.res,
      200,
      { ok: true },
      { "set-cookie": sessionCookie("", ctx.secure) },
    );
  });
}

function registerProfiles(router) {
  router.post("/api/profiles", async (ctx) => {
    const user = requireUser(ctx);
    const body = await readJson(ctx.req);
    const id = addProfile(
      ctx.db,
      user.id,
      str(body.name, "name", { min: 1, max: 20 }),
      Boolean(body.kids),
    );
    sendJson(ctx.res, 201, { id });
  });

  router.patch("/api/profiles/:id", async (ctx) => {
    const profile = ownedProfile(ctx, ctx.params.id);
    const body = await readJson(ctx.req);
    const name =
      body.name === undefined
        ? profile.name
        : str(body.name, "name", { min: 1, max: 20 });
    const kids = body.kids === undefined ? profile.kids : body.kids ? 1 : 0;
    ctx.db
      .prepare("UPDATE profiles SET name = ?, kids = ? WHERE id = ?")
      .run(name, kids, profile.id);
    sendJson(ctx.res, 200, { ok: true });
  });

  router.delete("/api/profiles/:id", (ctx) => {
    const profile = ownedProfile(ctx, ctx.params.id);
    const count = ctx.db
      .prepare("SELECT COUNT(*) AS n FROM profiles WHERE user_id = ?")
      .get(profile.user_id).n;
    if (count <= 1) throw new HttpError(409, "last_profile");
    ctx.db.prepare("DELETE FROM profiles WHERE id = ?").run(profile.id);
    sendJson(ctx.res, 200, { ok: true });
  });

  router.put("/api/session/profile", async (ctx) => {
    const body = await readJson(ctx.req);
    const profile = ownedProfile(ctx, body.profileId);
    ctx.db
      .prepare("UPDATE sessions SET profile_id = ? WHERE token_hash = ?")
      .run(profile.id, ctx.session.tokenHash);
    ctx.session.profileId = profile.id;
    sendJson(ctx.res, 200, meView(ctx));
  });
}

function visibleTitles(ctx) {
  const titles = listTitles(ctx.db);
  const profile = ctx.session?.profileId ? requireProfile(ctx) : null;
  return profile?.kids
    ? titles.filter((t) => KID_RATINGS.has(t.rating))
    : titles;
}

function registerCatalog(router) {
  router.get("/api/catalog", (ctx) =>
    sendJson(ctx.res, 200, { titles: listTitles(ctx.db) }),
  );

  router.get("/api/search", (ctx) => {
    requireProfile(ctx);
    const q = (ctx.url.searchParams.get("q") ?? "")
      .trim()
      .toLowerCase()
      .slice(0, 100);
    if (!q)
      return sendJson(ctx.res, 200, { query: q, results: [], related: [] });
    const results = visibleTitles(ctx).filter(
      (t) =>
        t.name.toLowerCase().includes(q) ||
        t.genres.some((g) => g.toLowerCase().includes(q)) ||
        t.cast.some((c) => c.toLowerCase().includes(q)) ||
        t.creator.toLowerCase().includes(q),
    );
    const related = [...new Set(results.flatMap((t) => t.genres))].slice(0, 6);
    sendJson(ctx.res, 200, {
      query: q,
      results: results.map((t) => t.id),
      related,
    });
  });

  router.get("/api/recommendations", (ctx) => {
    const profile = requireProfile(ctx);
    sendJson(ctx.res, 200, recommend(ctx.db, profile, visibleTitles(ctx)));
  });
}

function registerActivity(router) {
  router.put("/api/list/:titleId", (ctx) => {
    const profile = requireProfile(ctx);
    ctx.db
      .prepare(
        "INSERT OR IGNORE INTO my_list (profile_id, title_id, added_at) VALUES (?, ?, ?)",
      )
      .run(profile.id, knownTitle(ctx, ctx.params.titleId), Date.now());
    sendJson(ctx.res, 200, { inList: true });
  });

  router.delete("/api/list/:titleId", (ctx) => {
    const profile = requireProfile(ctx);
    ctx.db
      .prepare("DELETE FROM my_list WHERE profile_id = ? AND title_id = ?")
      .run(profile.id, ctx.params.titleId);
    sendJson(ctx.res, 200, { inList: false });
  });

  router.put("/api/ratings/:titleId", async (ctx) => {
    const profile = requireProfile(ctx);
    const titleId = knownTitle(ctx, ctx.params.titleId);
    const body = await readJson(ctx.req);
    if (body.value === null) {
      ctx.db
        .prepare("DELETE FROM ratings WHERE profile_id = ? AND title_id = ?")
        .run(profile.id, titleId);
    } else {
      ctx.db
        .prepare(
          `INSERT INTO ratings (profile_id, title_id, value) VALUES (?, ?, ?)
           ON CONFLICT (profile_id, title_id) DO UPDATE SET value = excluded.value`,
        )
        .run(
          profile.id,
          titleId,
          oneOf(body.value, "value", ["down", "up", "love"]),
        );
    }
    sendJson(ctx.res, 200, { value: body.value });
  });

  router.put("/api/progress/:titleId", async (ctx) => {
    const profile = requireProfile(ctx);
    const titleId = knownTitle(ctx, ctx.params.titleId);
    const body = await readJson(ctx.req);
    const duration = num(body.duration, "duration", { min: 1, max: 86_400 });
    const position = num(body.position, "position", { min: 0, max: duration });
    const episodeKey =
      body.episodeKey == null
        ? null
        : str(body.episodeKey, "episodeKey", { max: 20 });
    const now = Date.now();
    tx(ctx.db, () => {
      if (position / duration > 0.95) {
        ctx.db
          .prepare("DELETE FROM progress WHERE profile_id = ? AND title_id = ?")
          .run(profile.id, titleId);
      } else {
        ctx.db
          .prepare(
            `INSERT INTO progress (profile_id, title_id, episode_key, position, duration, updated_at)
             VALUES (?, ?, ?, ?, ?, ?)
             ON CONFLICT (profile_id, title_id) DO UPDATE SET episode_key = excluded.episode_key,
               position = excluded.position, duration = excluded.duration, updated_at = excluded.updated_at`,
          )
          .run(profile.id, titleId, episodeKey, position, duration, now);
      }
      // One history row per title/episode per viewing session (30 minutes).
      const last = ctx.db
        .prepare(
          `SELECT id, watched_at FROM history WHERE profile_id = ? AND title_id = ?
           AND IFNULL(episode_key, '') = IFNULL(?, '') ORDER BY watched_at DESC LIMIT 1`,
        )
        .get(profile.id, titleId, episodeKey);
      if (last && now - last.watched_at < 30 * 60_000) {
        ctx.db
          .prepare("UPDATE history SET watched_at = ? WHERE id = ?")
          .run(now, last.id);
      } else {
        ctx.db
          .prepare(
            "INSERT INTO history (profile_id, title_id, episode_key, watched_at) VALUES (?, ?, ?, ?)",
          )
          .run(profile.id, titleId, episodeKey, now);
      }
    });
    sendJson(ctx.res, 200, { ok: true });
  });

  router.get("/api/history", (ctx) => {
    const profile = requireProfile(ctx);
    const rows = ctx.db
      .prepare(
        `SELECT title_id, episode_key, watched_at FROM history WHERE profile_id = ?
         ORDER BY watched_at DESC LIMIT 200`,
      )
      .all(profile.id);
    sendJson(ctx.res, 200, {
      history: rows.map((r) => ({
        titleId: r.title_id,
        episodeKey: r.episode_key,
        watchedAt: r.watched_at,
      })),
    });
  });

  router.delete("/api/history/:titleId", (ctx) => {
    const profile = requireProfile(ctx);
    tx(ctx.db, () => {
      ctx.db
        .prepare("DELETE FROM history WHERE profile_id = ? AND title_id = ?")
        .run(profile.id, ctx.params.titleId);
      ctx.db
        .prepare("DELETE FROM progress WHERE profile_id = ? AND title_id = ?")
        .run(profile.id, ctx.params.titleId);
    });
    sendJson(ctx.res, 200, { ok: true });
  });

  router.put("/api/reminders/:titleId", (ctx) => {
    const profile = requireProfile(ctx);
    ctx.db
      .prepare(
        "INSERT OR IGNORE INTO reminders (profile_id, title_id) VALUES (?, ?)",
      )
      .run(profile.id, knownTitle(ctx, ctx.params.titleId));
    sendJson(ctx.res, 200, { reminder: true });
  });

  router.delete("/api/reminders/:titleId", (ctx) => {
    const profile = requireProfile(ctx);
    ctx.db
      .prepare("DELETE FROM reminders WHERE profile_id = ? AND title_id = ?")
      .run(profile.id, ctx.params.titleId);
    sendJson(ctx.res, 200, { reminder: false });
  });
}

export function registerMemberApi(router) {
  registerAuth(router);
  registerProfiles(router);
  registerCatalog(router);
  registerActivity(router);
}
