// Client state backed by the Lumen API. The server owns accounts, profiles,
// lists, ratings, progress and history; this module keeps the current
// session in memory so views can read it synchronously, applies changes
// optimistically, and reconciles with the server response.

let me = { account: null, profileId: null, state: emptyState() };
const LANG_KEY = "lumen-language";

function emptyState() {
  return { myList: [], ratings: {}, progress: {}, reminders: [] };
}

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message || code);
    this.status = status;
    this.code = code;
  }
}

export async function api(
  path,
  { method = "GET", body, raw, headers = {}, keepalive } = {},
) {
  const init = {
    method,
    credentials: "same-origin",
    headers: { ...headers },
    keepalive,
  };
  if (raw !== undefined) {
    init.body = raw;
  } else if (body !== undefined) {
    init.headers["content-type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(path, init);
  const data = response.headers.get("content-type")?.includes("json")
    ? await response.json()
    : null;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      data?.error ?? "http_error",
      data?.message,
    );
  }
  return data;
}

function apply(view) {
  me = {
    account: view.account ?? null,
    profileId: view.profileId ?? null,
    state: view.state ?? emptyState(),
  };
}

export async function refresh() {
  apply(await api("/api/me"));
  return me;
}

// Fire-and-forget writes: the UI already reflects the change; on failure the
// session is reloaded from the server so the screen never drifts from it.
function sync(promise) {
  promise.catch(() => refresh().catch(() => {}));
}

// ---- Language (device preference) -----------------------------------------

export function getLanguage() {
  return localStorage.getItem(LANG_KEY) ?? "en";
}

export function setLanguage(language) {
  localStorage.setItem(LANG_KEY, language);
}

// ---- Account ----------------------------------------------------------------

export async function signUp(email, password, plan = "standard") {
  try {
    await api("/api/auth/signup", {
      method: "POST",
      body: { email, password, plan },
    });
  } catch (error) {
    if (error.code === "account_exists") return { ok: false, error: "exists" };
    return { ok: false, error: error.message };
  }
  await refresh();
  return { ok: true };
}

export async function signIn(email, password) {
  try {
    await api("/api/auth/login", { method: "POST", body: { email, password } });
  } catch (error) {
    return {
      ok: false,
      error: error.code === "too_many_attempts" ? "rate" : "invalid",
    };
  }
  await refresh();
  return { ok: true };
}

export async function accountExists(email) {
  const { exists } = await api(
    `/api/auth/exists?email=${encodeURIComponent(email)}`,
  );
  return exists;
}

export async function signOut() {
  await api("/api/auth/logout", { method: "POST" });
  apply({ account: null });
}

export async function cancelMembership() {
  await api("/api/account", { method: "DELETE" });
  apply({ account: null });
}

export function account() {
  return me.account;
}

export function isAdmin() {
  return me.account?.role === "admin";
}

export async function setPlan(plan) {
  await api("/api/account", { method: "PATCH", body: { plan } });
  me.account.plan = plan;
}

// ---- Profiles ---------------------------------------------------------------

export function activeProfile() {
  const profile = me.account?.profiles.find((p) => p.id === me.profileId);
  return profile ? { ...profile, ...me.state } : null;
}

export async function selectProfile(profileId) {
  apply(
    await api("/api/session/profile", { method: "PUT", body: { profileId } }),
  );
}

export async function addProfile(name, kids) {
  await api("/api/profiles", { method: "POST", body: { name, kids } });
  await refresh();
}

export async function updateProfile(profileId, changes) {
  await api(`/api/profiles/${profileId}`, { method: "PATCH", body: changes });
  await refresh();
}

export async function deleteProfile(profileId) {
  try {
    await api(`/api/profiles/${profileId}`, { method: "DELETE" });
  } catch (error) {
    if (error.code === "last_profile") return false;
    throw error;
  }
  await refresh();
  return true;
}

// ---- My List, ratings, reminders ---------------------------------------------

export function toggleMyList(titleId) {
  const list = me.state.myList;
  const i = list.indexOf(titleId);
  const added = i === -1;
  if (added) list.unshift(titleId);
  else list.splice(i, 1);
  sync(api(`/api/list/${titleId}`, { method: added ? "PUT" : "DELETE" }));
  return added;
}

export function inMyList(titleId) {
  return me.state.myList.includes(titleId);
}

export function rate(titleId, value) {
  const next = me.state.ratings[titleId] === value ? null : value;
  if (next) me.state.ratings[titleId] = next;
  else delete me.state.ratings[titleId];
  sync(
    api(`/api/ratings/${titleId}`, { method: "PUT", body: { value: next } }),
  );
  return next;
}

export function ratingFor(titleId) {
  return me.state.ratings[titleId] ?? null;
}

export function hasReminder(titleId) {
  return me.state.reminders.includes(titleId);
}

export function toggleReminder(titleId) {
  const on = !hasReminder(titleId);
  if (on) me.state.reminders.push(titleId);
  else me.state.reminders = me.state.reminders.filter((id) => id !== titleId);
  sync(api(`/api/reminders/${titleId}`, { method: on ? "PUT" : "DELETE" }));
  return on;
}

// ---- Playback progress and history ---------------------------------------------

// entry = { position, duration, episodeKey }
export function saveProgress(titleId, entry) {
  if (!me.profileId || !(entry.duration > 0)) return;
  if (entry.position / entry.duration > 0.95) delete me.state.progress[titleId];
  else me.state.progress[titleId] = { ...entry, updated: Date.now() };
  sync(
    api(`/api/progress/${titleId}`, {
      method: "PUT",
      body: entry,
      keepalive: true,
    }),
  );
}

export function progressFor(titleId) {
  return me.state.progress[titleId] ?? null;
}

export function continueWatching() {
  return Object.entries(me.state.progress)
    .sort((a, b) => b[1].updated - a[1].updated)
    .map(([id]) => id);
}

export async function viewingHistory() {
  const { history } = await api("/api/history");
  return history;
}

// Clears the title from viewing activity and Continue watching.
export async function forgetTitle(titleId) {
  await api(`/api/history/${titleId}`, { method: "DELETE" });
  delete me.state.progress[titleId];
}

export async function recommendations() {
  return api("/api/recommendations");
}

export async function search(query) {
  return api(`/api/search?q=${encodeURIComponent(query)}`);
}
