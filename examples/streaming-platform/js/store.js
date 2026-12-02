// Persistent app state in localStorage. Accounts are demo-only: passwords are
// stored as a SHA-256 digest locally and never leave the browser.

const KEY = "lumen-state-v1";
const listeners = new Set();

function defaults() {
  return { accounts: {}, session: null, language: "en" };
}

let state = load();

function load() {
  try {
    const stored = localStorage.getItem(KEY);
    return stored ? { ...defaults(), ...JSON.parse(stored) } : defaults();
  } catch {
    return defaults();
  }
}

function save() {
  localStorage.setItem(KEY, JSON.stringify(state));
  for (const fn of listeners) fn(state);
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export async function digest(text) {
  const bytes = new TextEncoder().encode(text);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}

const AVATAR_COLORS = ["#7c5cff", "#f5b942", "#2ec4b6", "#ff6b6b", "#4dabf7"];

function newProfile(name, kids = false, index = 0) {
  return {
    id: `p${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
    name,
    kids,
    color: AVATAR_COLORS[index % AVATAR_COLORS.length],
    myList: [],
    ratings: {},
    progress: {},
  };
}

export function getLanguage() {
  return state.language;
}

export function setLanguage(language) {
  state.language = language;
  save();
}

export async function signUp(email, password, plan = "standard") {
  const key = email.toLowerCase();
  if (state.accounts[key]) return { ok: false, error: "exists" };
  state.accounts[key] = {
    email: key,
    passwordHash: await digest(password),
    plan,
    profiles: [
      newProfile(key.split("@")[0] || "You"),
      newProfile("Kids", true, 1),
    ],
  };
  state.session = { email: key, profileId: null };
  save();
  return { ok: true };
}

export async function signIn(email, password) {
  const acct = state.accounts[email.toLowerCase()];
  if (!acct || acct.passwordHash !== (await digest(password))) {
    return { ok: false, error: "invalid" };
  }
  state.session = { email: acct.email, profileId: null };
  save();
  return { ok: true };
}

export function accountExists(email) {
  return Boolean(state.accounts[email.toLowerCase()]);
}

export function signOut() {
  state.session = null;
  save();
}

export function account() {
  return state.session ? state.accounts[state.session.email] : null;
}

export function setPlan(plan) {
  account().plan = plan;
  save();
}

export function activeProfile() {
  const acct = account();
  if (!acct || !state.session.profileId) return null;
  return acct.profiles.find((p) => p.id === state.session.profileId) ?? null;
}

export function selectProfile(profileId) {
  state.session.profileId = profileId;
  save();
}

export function addProfile(name, kids) {
  const acct = account();
  if (acct.profiles.length >= 5) return null;
  const profile = newProfile(name, kids, acct.profiles.length);
  acct.profiles.push(profile);
  save();
  return profile;
}

export function updateProfile(profileId, changes) {
  const profile = account().profiles.find((p) => p.id === profileId);
  Object.assign(profile, changes);
  save();
}

export function deleteProfile(profileId) {
  const acct = account();
  if (acct.profiles.length <= 1) return false;
  acct.profiles = acct.profiles.filter((p) => p.id !== profileId);
  if (state.session.profileId === profileId) state.session.profileId = null;
  save();
  return true;
}

export function toggleMyList(titleId) {
  const profile = activeProfile();
  const i = profile.myList.indexOf(titleId);
  if (i === -1) profile.myList.unshift(titleId);
  else profile.myList.splice(i, 1);
  save();
  return i === -1;
}

export function inMyList(titleId) {
  return activeProfile()?.myList.includes(titleId) ?? false;
}

export function rate(titleId, value) {
  const profile = activeProfile();
  if (profile.ratings[titleId] === value) delete profile.ratings[titleId];
  else profile.ratings[titleId] = value;
  save();
  return profile.ratings[titleId] ?? null;
}

export function ratingFor(titleId) {
  return activeProfile()?.ratings[titleId] ?? null;
}

// progress[titleId] = { position, duration, episodeKey, updated }
export function saveProgress(titleId, entry) {
  const profile = activeProfile();
  if (!profile) return;
  if (entry.position / entry.duration > 0.95) delete profile.progress[titleId];
  else profile.progress[titleId] = { ...entry, updated: Date.now() };
  save();
}

export function progressFor(titleId) {
  return activeProfile()?.progress[titleId] ?? null;
}

export function continueWatching() {
  const progress = activeProfile()?.progress ?? {};
  return Object.entries(progress)
    .sort((a, b) => b[1].updated - a[1].updated)
    .map(([id]) => id);
}
