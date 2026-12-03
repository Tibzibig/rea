// HTTP plumbing shared by the API: JSON bodies, typed errors, a tiny router
// and the same-origin check that protects state-changing requests.

export class HttpError extends Error {
  constructor(status, code, message) {
    super(message ?? code);
    this.status = status;
    this.code = code;
  }
}

export function sendJson(res, status, body, headers = {}) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    ...headers,
  });
  res.end(payload);
}

export async function readBody(req, limit = 64 * 1024) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw new HttpError(413, "body_too_large");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

export async function readJson(req) {
  if (!(req.headers["content-type"] ?? "").startsWith("application/json")) {
    throw new HttpError(415, "json_required");
  }
  const body = await readBody(req);
  if (!body.length) return {};
  try {
    const value = JSON.parse(body.toString("utf8"));
    if (value === null || typeof value !== "object" || Array.isArray(value)) {
      throw new Error("not an object");
    }
    return value;
  } catch {
    throw new HttpError(400, "invalid_json");
  }
}

// Browsers send Origin on cross-site POST/PUT/PATCH/DELETE. Requests whose
// Origin does not match the Host are refused (CSRF protection alongside
// SameSite=Lax cookies and the JSON content-type requirement).
export function assertSameOrigin(req) {
  const origin = req.headers.origin;
  if (!origin) return;
  let host;
  try {
    host = new URL(origin).host;
  } catch {
    throw new HttpError(403, "bad_origin");
  }
  if (host !== req.headers.host) throw new HttpError(403, "cross_origin");
}

export function createRouter() {
  const routes = [];
  const add = (method) => (pattern, handler) => {
    const keys = [];
    const regex = new RegExp(
      `^${pattern.replace(/:(\w+)/g, (_, k) => {
        keys.push(k);
        return "([^/]+)";
      })}$`,
    );
    routes.push({ method, regex, keys, handler });
  };
  return {
    get: add("GET"),
    post: add("POST"),
    put: add("PUT"),
    patch: add("PATCH"),
    delete: add("DELETE"),
    match(method, path) {
      let pathMatched = false;
      for (const r of routes) {
        const m = path.match(r.regex);
        if (!m) continue;
        pathMatched = true;
        if (r.method !== method) continue;
        const params = Object.fromEntries(
          r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])]),
        );
        return { handler: r.handler, params };
      }
      if (pathMatched) throw new HttpError(405, "method_not_allowed");
      return null;
    },
  };
}

// Field validation helpers: return the cleaned value or throw a 400.
export function str(value, field, { min = 0, max = 200 } = {}) {
  if (typeof value !== "string")
    throw new HttpError(400, "invalid_field", `${field} must be text`);
  const v = value.trim();
  if (v.length < min || v.length > max) {
    throw new HttpError(
      400,
      "invalid_field",
      `${field} must be ${min}-${max} characters`,
    );
  }
  return v;
}

export function int(value, field, { min = -Infinity, max = Infinity } = {}) {
  const n = Number(value);
  if (!Number.isInteger(n) || n < min || n > max) {
    throw new HttpError(
      400,
      "invalid_field",
      `${field} must be an integer in ${min}..${max}`,
    );
  }
  return n;
}

export function num(value, field, { min = -Infinity, max = Infinity } = {}) {
  const n = Number(value);
  if (!Number.isFinite(n) || n < min || n > max) {
    throw new HttpError(
      400,
      "invalid_field",
      `${field} must be a number in ${min}..${max}`,
    );
  }
  return n;
}

export function oneOf(value, field, allowed) {
  if (!allowed.includes(value)) {
    throw new HttpError(
      400,
      "invalid_field",
      `${field} must be one of ${allowed.join(", ")}`,
    );
  }
  return value;
}
