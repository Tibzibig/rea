// Hash router: "#/path/segments?key=value". Routes register a pattern and a
// render function; guards redirect before a view renders.

const routes = [];
let notFound = () => {};
let current = { path: "", params: {}, query: new URLSearchParams() };
const afterRender = new Set();

export function route(pattern, render, options = {}) {
  const keys = [];
  const regex = new RegExp(
    `^${pattern.replace(/:(\w+)/g, (_, key) => {
      keys.push(key);
      return "([^/]+)";
    })}$`,
  );
  routes.push({ regex, keys, render, guard: options.guard });
}

export function fallback(render) {
  notFound = render;
}

export function parseHash(hash = location.hash) {
  const value = hash.replace(/^#/, "") || "/";
  const [path, search = ""] = value.split("?");
  return { path, query: new URLSearchParams(search) };
}

export function navigate(path, { replace = false } = {}) {
  const target = `#${path}`;
  if (replace) history.replaceState(null, "", target);
  else history.pushState(null, "", target);
  resolve();
}

// Update only the query string (e.g. open a modal) without re-rendering the
// page underneath; listeners decide what to do with the change.
export function setQuery(key, value) {
  const { path, query } = parseHash();
  if (value == null) query.delete(key);
  else query.set(key, value);
  const search = query.toString();
  history.pushState(null, "", `#${path}${search ? `?${search}` : ""}`);
  resolve();
}

export function currentRoute() {
  return current;
}

export function onRender(fn) {
  afterRender.add(fn);
}

let lastPath = null;

export function resolve() {
  const { path, query } = parseHash();
  for (const r of routes) {
    const match = path.match(r.regex);
    if (!match) continue;
    const params = Object.fromEntries(
      r.keys.map((k, i) => [k, decodeURIComponent(match[i + 1])]),
    );
    const redirect = r.guard?.();
    if (redirect && redirect !== path) {
      navigate(redirect, { replace: true });
      return;
    }
    const samePage = lastPath === path;
    current = { path, params, query };
    if (!samePage) {
      lastPath = path;
      r.render(params, query);
      window.scrollTo(0, 0);
    }
    for (const fn of afterRender) fn(current, samePage);
    return;
  }
  lastPath = path;
  current = { path, params: {}, query };
  notFound();
}

export function start() {
  window.addEventListener("popstate", resolve);
  window.addEventListener("hashchange", resolve);
  resolve();
}
