// Generated artwork: every poster, backdrop and avatar is an inline SVG built
// from the title's seeded colors, so no image files or external assets exist.
import { esc } from "./dom.js";

function shapes(title, w, h) {
  const c = `hsl(${title.hue2} 80% 62% / 0.55)`;
  switch (title.shape) {
    case 0:
      return `<circle cx="${w * 0.72}" cy="${h * 0.38}" r="${h * 0.26}" fill="${c}"/>`;
    case 1:
      return `<polygon points="${w * 0.15},${h} ${w * 0.55},${h * 0.2} ${w * 0.95},${h}" fill="${c}"/>`;
    case 2:
      return Array.from(
        { length: 5 },
        (_, i) =>
          `<rect x="${w * (0.1 + i * 0.17)}" y="${h * (0.3 + (i % 2) * 0.15)}" width="${w * 0.08}" height="${h * 0.6}" rx="4" fill="${c}"/>`,
      ).join("");
    default:
      return `<path d="M0 ${h * 0.7} Q ${w * 0.3} ${h * 0.35} ${w * 0.6} ${h * 0.65} T ${w} ${h * 0.5} V ${h} H 0 Z" fill="${c}"/>`;
  }
}

// Greedy word wrap so long names never run off the artwork.
function wrap(words, maxChars) {
  const lines = [];
  for (const word of words.split(" ")) {
    const last = lines.at(-1);
    if (last && last.length + word.length + 1 <= maxChars)
      lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

function caption(title, w, h) {
  const lines = wrap(title.name.toUpperCase(), w > h ? 16 : 9);
  const longest = Math.max(...lines.map((l) => l.length));
  const size = Math.min(h * 0.13, (w * 0.88) / (longest * 0.68));
  const top = h * 0.92 - size * 1.05 * (lines.length - 1);
  const spans = lines
    .map(
      (line, i) =>
        `<tspan x="${w * 0.06}" y="${top + i * size * 1.05}">${esc(line)}</tspan>`,
    )
    .join("");
  return `<text font-family="system-ui, sans-serif" font-weight="800" font-size="${size}" fill="#fff">${spans}</text>`;
}

function svg(title, w, h, withText) {
  const id = `g${title.id}x${w}`;
  const text = withText ? caption(title, w, h) : "";
  const badge =
    withText && title.original
      ? `<text x="${w * 0.06}" y="${h * 0.16}" font-family="system-ui" font-weight="900" font-size="${Math.max(12, Math.min(w, h) * 0.12)}" fill="#f5b942">&#9670;</text>`
      : "";
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid slice" role="img" aria-label="${esc(title.name)}"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="hsl(${title.hue} 70% 32%)"/><stop offset="1" stop-color="hsl(${title.hue2} 60% 14%)"/></linearGradient></defs><rect width="${w}" height="${h}" fill="url(#${id})"/>${shapes(title, w, h)}<rect width="${w}" height="${h}" fill="url(#shade)" opacity="0.8"/>${badge}${text}</svg>`;
}

// Landscape card (16:9) used in rows.
export function cardArt(title) {
  return svg(title, 320, 180, true);
}

// Backdrop for billboards and the detail modal (no baked-in text).
export function backdropArt(title) {
  return svg(title, 1280, 720, false);
}

// Tall poster used in the Top 10 row.
export function posterArt(title) {
  return svg(title, 200, 300, true);
}

export function avatar(profile, size = 96) {
  const initial = esc((profile.name[0] ?? "?").toUpperCase());
  const face = profile.kids
    ? `<circle cx="35" cy="40" r="5" fill="#111"/><circle cx="65" cy="40" r="5" fill="#111"/><path d="M30 62 Q50 82 70 62" stroke="#111" stroke-width="6" fill="none" stroke-linecap="round"/>`
    : `<text x="50" y="66" text-anchor="middle" font-family="system-ui" font-weight="800" font-size="46" fill="#111">${initial}</text>`;
  return `<svg width="${size}" height="${size}" viewBox="0 0 100 100" aria-hidden="true"><rect width="100" height="100" rx="10" fill="${esc(profile.color)}"/>${face}</svg>`;
}

export const SHADE_DEFS = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop offset="0.45" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="0.85"/></linearGradient></defs></svg>`;

export const LOGO = `<svg class="logo" viewBox="0 0 132 32" aria-label="Lumen"><circle cx="14" cy="16" r="11" fill="none" stroke="#f5b942" stroke-width="4"/><circle cx="14" cy="16" r="4" fill="#7c5cff"/><text x="32" y="24" font-family="system-ui, sans-serif" font-weight="800" font-size="22" fill="#fff" letter-spacing="2">LUMEN</text></svg>`;
