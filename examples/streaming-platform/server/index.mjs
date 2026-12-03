#!/usr/bin/env node
// Lumen server: static front end, JSON API, video streaming and admin.
//   node server/index.mjs [--port 4173] [--data ./data]
// Admin sign-in: admin@lumen.local with LUMEN_ADMIN_PASSWORD, or a random
// password printed on first start.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { extname, join, normalize, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { registerAdminApi } from "./admin.mjs";
import { registerMemberApi } from "./api.mjs";
import { hashPassword, loadSession } from "./auth.mjs";
import { openDatabase, seedCatalog } from "./db.mjs";
import {
  HttpError,
  assertSameOrigin,
  createRouter,
  sendJson,
} from "./http.mjs";
import { registerDemoAssets, streamAsset } from "./media.mjs";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const STATIC_DIRS = ["js", "styles"];
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
};
const SECURITY_HEADERS = {
  "x-content-type-options": "nosniff",
  "referrer-policy": "same-origin",
  "x-frame-options": "DENY",
  "content-security-policy":
    "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'",
};
export const ADMIN_EMAIL = "admin@lumen.local";

async function ensureAdmin(db, password, log) {
  if (db.prepare("SELECT 1 FROM users WHERE role = 'admin'").get()) return null;
  const chosen = password ?? randomBytes(9).toString("base64url");
  db.prepare(
    "INSERT INTO users (email, password_hash, role, plan, created_at) VALUES (?, ?, 'admin', 'premium', ?)",
  ).run(ADMIN_EMAIL, await hashPassword(chosen), Date.now());
  db.prepare(
    "INSERT INTO profiles (user_id, name, kids, color, created_at) VALUES ((SELECT id FROM users WHERE email = ?), 'Admin', 0, '#7c5cff', ?)",
  ).run(ADMIN_EMAIL, Date.now());
  if (!password) log(`Created ${ADMIN_EMAIL} with password: ${chosen}`);
  return chosen;
}

async function serveStatic(req, res, pathname) {
  const relative = pathname === "/" ? "index.html" : pathname.slice(1);
  const top = relative.split("/")[0];
  if (relative !== "index.html" && !STATIC_DIRS.includes(top)) return false;
  const file = normalize(join(ROOT, relative));
  if (!file.startsWith(ROOT.endsWith(sep) ? ROOT : ROOT + sep)) return false;
  try {
    const body = await readFile(file);
    res.writeHead(200, {
      ...SECURITY_HEADERS,
      "content-type": TYPES[extname(file)] ?? "application/octet-stream",
      "cache-control": "no-cache",
    });
    res.end(req.method === "HEAD" ? undefined : body);
    return true;
  } catch {
    return false;
  }
}

export async function startServer({
  port = 4173,
  host = "127.0.0.1",
  dataDir = join(ROOT, "data"),
  mediaDir = join(dataDir, "media"),
  adminPassword = process.env.LUMEN_ADMIN_PASSWORD,
  demoMedia = true,
  log = console.log,
} = {}) {
  const db = openDatabase(dataDir);
  const assetIds = demoMedia ? await registerDemoAssets(db, mediaDir, log) : [];
  seedCatalog(db, assetIds);
  const generatedAdminPassword = await ensureAdmin(db, adminPassword, log);

  const router = createRouter();
  registerMemberApi(router);
  registerAdminApi(router);

  const server = createServer(async (req, res) => {
    const url = new URL(req.url, "http://localhost");
    const ctx = {
      req,
      res,
      url,
      db,
      mediaDir,
      ip: req.socket.remoteAddress,
      secure: Boolean(req.socket.encrypted),
      session: null,
      params: {},
    };
    try {
      if (url.pathname.startsWith("/api/")) {
        if (req.method !== "GET" && req.method !== "HEAD")
          assertSameOrigin(req);
        ctx.session = loadSession(db, req);
        const match = router.match(req.method, url.pathname);
        if (!match) throw new HttpError(404, "not_found");
        ctx.params = match.params;
        await match.handler(ctx);
        return;
      }
      const media = /^\/media\/(\d+)$/.exec(url.pathname);
      if (media) {
        ctx.session = loadSession(db, req);
        if (!ctx.session) throw new HttpError(401, "sign_in_required");
        streamAsset(ctx, media[1]);
        return;
      }
      if (req.method === "GET" || req.method === "HEAD") {
        if (await serveStatic(req, res, decodeURIComponent(url.pathname)))
          return;
      }
      throw new HttpError(404, "not_found");
    } catch (error) {
      if (res.headersSent) {
        res.destroy();
        return;
      }
      const status = error instanceof HttpError ? error.status : 500;
      if (status === 500) log(error);
      sendJson(res, status, {
        error: error instanceof HttpError ? error.code : "server_error",
        message:
          error instanceof HttpError
            ? error.message
            : "Unexpected server error",
      });
    }
  });
  await new Promise((done) => server.listen(port, host, done));
  server.on("close", () => db.close());
  return {
    server,
    db,
    url: `http://${host}:${server.address().port}/`,
    generatedAdminPassword,
  };
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  const arg = (name, fallback) => {
    const i = process.argv.indexOf(name);
    return i === -1 ? fallback : process.argv[i + 1];
  };
  const { url } = await startServer({
    port: Number(arg("--port", process.env.PORT ?? 4173)),
    dataDir: arg("--data", undefined),
  });
  console.log(`Lumen is running at ${url}`);
}
