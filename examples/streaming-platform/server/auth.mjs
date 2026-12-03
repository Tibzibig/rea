// Password hashing (scrypt) and cookie sessions. Session tokens are random
// 32-byte values; only their SHA-256 digest is stored in the database.
import {
  createHash,
  randomBytes,
  scrypt as scryptCb,
  timingSafeEqual,
} from "node:crypto";
import { promisify } from "node:util";

const scrypt = promisify(scryptCb);
const KEY_LENGTH = 64;
export const SESSION_COOKIE = "lumen_session";
const SESSION_TTL_MS = 30 * 24 * 3600 * 1000;

export async function hashPassword(password) {
  const salt = randomBytes(16);
  const key = await scrypt(password, salt, KEY_LENGTH);
  return `scrypt$${salt.toString("base64")}$${key.toString("base64")}`;
}

export async function verifyPassword(password, stored) {
  const [scheme, saltB64, keyB64] = String(stored).split("$");
  if (scheme !== "scrypt" || !saltB64 || !keyB64) return false;
  const expected = Buffer.from(keyB64, "base64");
  const actual = await scrypt(
    password,
    Buffer.from(saltB64, "base64"),
    expected.length,
  );
  return timingSafeEqual(actual, expected);
}

const digest = (token) => createHash("sha256").update(token).digest("hex");

export function createSession(db, userId) {
  const token = randomBytes(32).toString("base64url");
  db.prepare(
    "INSERT INTO sessions (token_hash, user_id, profile_id, expires_at) VALUES (?, ?, NULL, ?)",
  ).run(digest(token), userId, Date.now() + SESSION_TTL_MS);
  return token;
}

export function readCookie(req, name) {
  for (const part of (req.headers.cookie ?? "").split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

export function sessionCookie(token, secure) {
  const attrs = [
    `${SESSION_COOKIE}=${token}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Lax",
    `Max-Age=${token ? SESSION_TTL_MS / 1000 : 0}`,
  ];
  if (secure) attrs.push("Secure");
  return attrs.join("; ");
}

// Returns { tokenHash, user, profileId } or null.
export function loadSession(db, req) {
  const token = readCookie(req, SESSION_COOKIE);
  if (!token) return null;
  const row = db
    .prepare(
      `SELECT s.token_hash, s.profile_id, s.expires_at, u.id, u.email, u.role, u.plan
       FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?`,
    )
    .get(digest(token));
  if (!row) return null;
  if (row.expires_at < Date.now()) {
    db.prepare("DELETE FROM sessions WHERE token_hash = ?").run(row.token_hash);
    return null;
  }
  return {
    tokenHash: row.token_hash,
    profileId: row.profile_id,
    user: { id: row.id, email: row.email, role: row.role, plan: row.plan },
  };
}

export function endSession(db, session) {
  if (session)
    db.prepare("DELETE FROM sessions WHERE token_hash = ?").run(
      session.tokenHash,
    );
}

// Small fixed-window limiter for credential endpoints (per client address).
const attempts = new Map();
export function rateLimited(key, limit = 10, windowMs = 60_000) {
  const now = Date.now();
  const entry = attempts.get(key);
  if (!entry || entry.reset < now) {
    attempts.set(key, { count: 1, reset: now + windowMs });
    return false;
  }
  entry.count += 1;
  return entry.count > limit;
}
