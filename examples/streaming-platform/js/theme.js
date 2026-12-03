// Appearance: the original Lumen theme and a darker "Cinema" theme (black
// background, red accent). The choice is a device preference stored locally.
// Neither theme uses another service's logo, typeface or brand colors.

const KEY = "lumen-theme";
export const THEMES = [
  ["lumen", "Lumen (violet and amber)"],
  ["cinema", "Cinema (black and red)"],
];

export function currentTheme() {
  const saved = localStorage.getItem(KEY);
  return THEMES.some(([id]) => id === saved) ? saved : "lumen";
}

export function applyTheme(theme = currentTheme()) {
  document.documentElement.dataset.theme = theme;
}

export function setTheme(theme) {
  localStorage.setItem(KEY, theme);
  applyTheme(theme);
}

// Short original logo ident shown when a profile is chosen. Resolves when
// it finishes; skipped entirely for reduced-motion users.
export function playIdent(logoMarkup) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return Promise.resolve();
  }
  const overlay = document.createElement("div");
  overlay.className = "ident";
  overlay.setAttribute("aria-hidden", "true");
  overlay.innerHTML = `<div class="ident-logo">${logoMarkup}</div><div class="ident-flare"></div>`;
  document.body.append(overlay);
  return new Promise((done) => {
    setTimeout(() => {
      overlay.classList.add("out");
      setTimeout(() => {
        overlay.remove();
        done();
      }, 350);
    }, 1100);
  });
}
