// Full-screen player. Titles with a video asset stream it from /media/:id
// through a <video> element (seeking uses HTTP Range requests). Titles
// without one fall back to a canvas animation driven by a simulated clock.
// Both share the same controls: seek, skip, speed, volume, subtitles,
// episodes, up-next, full screen, keyboard shortcuts and resume.
import { getTitle, titleDurationSeconds } from "../catalog.js";
import { $, $$, html, raw } from "../dom.js";
import { navigate } from "../router.js";
import { progressFor, saveProgress } from "../store.js";

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5];
const CAPTIONS = [
  "[ambient music]",
  "Did you hear that?",
  "We don't have much time.",
  "Keep moving.",
  "[distant thunder]",
  "This changes everything.",
  "Trust me.",
];

let session = null;

export function formatTime(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}

function parseEpisode(title, key) {
  if (title.kind !== "series") return null;
  const match = /^s(\d+)e(\d+)$/.exec(key ?? "");
  const wanted = match
    ? { s: Number(match[1]), e: Number(match[2]) }
    : { s: 1, e: 1 };
  return (
    title.episodes.find(
      (x) => x.season === wanted.s && x.number === wanted.e,
    ) ?? title.episodes[0]
  );
}

function nextEpisode(title, episode) {
  if (!episode) return null;
  const i = title.episodes.indexOf(episode);
  return title.episodes[i + 1] ?? null;
}

function surface(asset) {
  return asset
    ? `<video class="player-canvas player-video" src="/media/${Number(asset.id)}" preload="auto" playsinline aria-label="Video"></video>`
    : '<canvas class="player-canvas" aria-label="Video"></canvas>';
}

function render(title, episode) {
  const label = episode
    ? html`<strong>${title.name}</strong> S${episode.season}:E${episode.number}
        “${episode.title}”`
    : html`<strong>${title.name}</strong>`;
  return html`<div class="player" tabindex="-1">
    ${raw(surface(episode ? episode.asset : title.asset))}
    <div class="player-spinner" hidden></div>
    <p class="player-caption" hidden></p>
    <div class="player-flash" aria-hidden="true"></div>
    <div class="player-top">
      <button class="icon-btn" data-p="back" aria-label="Back to browse">
        &#8592;
      </button>
    </div>
    <div class="player-bottom">
      <div
        class="seek"
        role="slider"
        aria-label="Seek"
        tabindex="0"
        aria-valuemin="0"
      >
        <div class="seek-buffer"></div>
        <div class="seek-fill"></div>
        <div class="seek-thumb"></div>
        <span class="seek-tip" hidden></span>
      </div>
      <div class="player-controls">
        <button class="icon-btn" data-p="toggle" aria-label="Play">
          &#9654;
        </button>
        <button class="icon-btn" data-p="rew" aria-label="Back 10 seconds">
          &#8634;10
        </button>
        <button class="icon-btn" data-p="fwd" aria-label="Forward 10 seconds">
          10&#8635;
        </button>
        <div class="volume">
          <button class="icon-btn" data-p="mute" aria-label="Mute">
            &#128266;
          </button>
          <input
            type="range"
            min="0"
            max="1"
            step="0.05"
            value="1"
            aria-label="Volume"
            data-p="volume"
          />
        </div>
        <span class="player-time">0:00 / 0:00</span>
        <span class="player-label">${raw(label)}</span>
        ${raw(nextEpisode(title, episode) ? '<button class="icon-btn" data-p="next" aria-label="Next episode">&#9197;</button>' : "")}
        ${raw(episode ? '<button class="icon-btn" data-p="episodes" aria-label="Episodes">&#9776;</button>' : "")}
        <button
          class="icon-btn"
          data-p="subs"
          aria-label="Subtitles"
          aria-pressed="false"
        >
          CC
        </button>
        <button class="icon-btn" data-p="speed" aria-label="Playback speed">
          1x
        </button>
        <button class="icon-btn" data-p="fs" aria-label="Full screen">
          &#x26F6;
        </button>
      </div>
    </div>
    <div class="player-panel" data-panel="speed" hidden>
      <h3>Playback speed</h3>
      ${SPEEDS.map((s) => html`<button data-speed="${s}" class="${s === 1 ? "on" : ""}">${s}x</button>`)}
    </div>
    <div class="player-panel episodes-panel" data-panel="episodes" hidden></div>
    <button class="btn btn-glass player-corner" data-p="skipintro" hidden>
      Skip intro
    </button>
    <button
      class="btn btn-light player-corner"
      data-p="next"
      data-credits
      hidden
    >
      &#9654; Next episode
    </button>
    <div class="up-next" hidden>
      <p>Next episode in <span data-countdown>10</span></p>
      <button class="btn btn-light" data-p="next">&#9654; Next episode</button>
    </div>
  </div>`;
}

function draw(ctx, title, t) {
  const { width: w, height: h } = ctx.canvas;
  const grad = ctx.createLinearGradient(0, 0, w, h);
  grad.addColorStop(0, `hsl(${(title.hue + t * 4) % 360} 60% 22%)`);
  grad.addColorStop(1, `hsl(${(title.hue2 + t * 2) % 360} 55% 8%)`);
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 7; i += 1) {
    const x = w / 2 + Math.cos(t * 0.3 + i) * w * 0.3;
    const y = h / 2 + Math.sin(t * 0.4 + i * 1.7) * h * 0.25;
    ctx.beginPath();
    ctx.fillStyle = `hsl(${(title.hue2 + i * 40) % 360} 80% 60% / 0.25)`;
    ctx.arc(x, y, 30 + 20 * Math.sin(t + i), 0, Math.PI * 2);
    ctx.fill();
  }
}

function createSession(root, title, episode) {
  const asset = episode ? episode.asset : title.asset;
  const duration = asset?.duration || titleDurationSeconds(title, episode);
  const episodeKey = episode ? `s${episode.season}e${episode.number}` : null;
  const saved = progressFor(title.id);
  const start = saved && saved.episodeKey === episodeKey ? saved.position : 0;
  return {
    root,
    title,
    episode,
    duration,
    episodeKey,
    time: start,
    playing: false,
    speed: 1,
    volume: 1,
    muted: false,
    subs: false,
    lastFrame: 0,
    lastSave: 0,
    idleTimer: 0,
    raf: 0,
    countdown: null,
    canvas: $(".player-canvas", root),
    video: $("video", root),
    ctx: $("canvas.player-canvas", root)?.getContext("2d") ?? null,
  };
}

// Demo timing for episode intros and end credits (seconds).
const INTRO = { from: 2, to: 20 };
const CREDITS = 12;

function updateCorner(s) {
  const series = Boolean(s.episode) && s.duration > INTRO.to * 2;
  const inIntro = series && s.time >= INTRO.from && s.time < INTRO.to;
  const inCredits =
    Boolean(nextEpisode(s.title, s.episode)) &&
    s.duration - s.time <= CREDITS &&
    $(".up-next", s.root).hidden;
  $("[data-p=skipintro]", s.root).hidden = !inIntro;
  $("[data-credits]", s.root).hidden = !inCredits;
}

function updateUi(s) {
  updateCorner(s);
  const pct = (s.time / s.duration) * 100;
  $(".seek-fill", s.root).style.width = `${pct}%`;
  $(".seek-thumb", s.root).style.left = `${pct}%`;
  $(".seek-buffer", s.root).style.width = `${Math.min(100, pct + 8)}%`;
  const seek = $(".seek", s.root);
  seek.setAttribute("aria-valuemax", String(Math.round(s.duration)));
  seek.setAttribute("aria-valuenow", String(Math.round(s.time)));
  seek.setAttribute("aria-valuetext", formatTime(s.time));
  $(".player-time", s.root).textContent =
    `${formatTime(s.time)} / ${formatTime(s.duration)}`;
  const toggle = $("[data-p=toggle]", s.root);
  toggle.innerHTML = s.playing ? "&#10074;&#10074;" : "&#9654;";
  toggle.setAttribute("aria-label", s.playing ? "Pause" : "Play");
  const caption = $(".player-caption", s.root);
  caption.hidden = !s.subs;
  if (s.subs)
    caption.textContent = CAPTIONS[Math.floor(s.time / 6) % CAPTIONS.length];
  s.root.dataset.state = s.playing ? "playing" : "paused";
}

function persist(s) {
  saveProgress(s.title.id, {
    position: s.time,
    duration: s.duration,
    episodeKey: s.episodeKey,
  });
}

function tick(s, now) {
  if (session !== s) return;
  const dt = s.lastFrame ? (now - s.lastFrame) / 1000 : 0;
  s.lastFrame = now;
  if (s.video) {
    // The media element owns the clock; mirror it for the controls.
    s.time = s.video.currentTime;
    s.playing = !s.video.paused && !s.video.ended;
    if (Number.isFinite(s.video.duration)) s.duration = s.video.duration;
  } else if (s.playing) {
    s.time = Math.min(s.duration, s.time + dt * s.speed);
    if (s.time >= s.duration) onEnded(s);
  }
  if (s.playing && now - s.lastSave > 5000) {
    s.lastSave = now;
    persist(s);
  }
  if (s.ctx) draw(s.ctx, s.title, s.time);
  updateUi(s);
  s.raf = requestAnimationFrame((n) => tick(s, n));
}

function onEnded(s) {
  s.playing = false;
  persist(s);
  const next = nextEpisode(s.title, s.episode);
  if (!next) return;
  const box = $(".up-next", s.root);
  box.hidden = false;
  let remaining = 10;
  s.countdown = setInterval(() => {
    remaining -= 1;
    $("[data-countdown]", s.root).textContent = String(remaining);
    if (remaining <= 0) goNext(s);
  }, 1000);
}

function goNext(s) {
  const next = nextEpisode(s.title, s.episode);
  if (next)
    navigate(`/watch/${s.title.id}?ep=s${next.season}e${next.number}`, {
      replace: true,
    });
}

function flash(s, symbol) {
  const node = $(".player-flash", s.root);
  node.textContent = symbol;
  node.classList.remove("go");
  void node.offsetWidth;
  node.classList.add("go");
}

function seekTo(s, seconds) {
  s.time = Math.max(0, Math.min(s.duration, seconds));
  if (s.video) s.video.currentTime = s.time;
  $(".up-next", s.root).hidden = true;
  clearInterval(s.countdown);
  persist(s);
  updateUi(s);
}

function wake(s) {
  s.root.classList.add("active");
  clearTimeout(s.idleTimer);
  s.idleTimer = setTimeout(() => {
    if (s.playing && !$$(".player-panel:not([hidden])", s.root).length)
      s.root.classList.remove("active");
  }, 3000);
}

export function getSession() {
  return session;
}

export function stopPlayer() {
  if (!session) return;
  persist(session);
  cancelAnimationFrame(session.raf);
  clearInterval(session.countdown);
  clearTimeout(session.idleTimer);
  if (session.video) {
    session.video.pause();
    session.video.removeAttribute("src");
    session.video.load();
  }
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  session = null;
}

export function mountPlayer(root, params, query) {
  stopPlayer();
  const title = getTitle(params.id);
  if (!title) {
    navigate("/browse", { replace: true });
    return;
  }
  const episode = parseEpisode(title, query.get("ep"));
  root.innerHTML = render(title, episode);
  const playerRoot = $(".player", root);
  const s = createSession(playerRoot, title, episode);
  session = s;
  if (s.ctx) {
    const resize = () => {
      s.canvas.width = playerRoot.clientWidth;
      s.canvas.height = playerRoot.clientHeight;
    };
    resize();
    new ResizeObserver(resize).observe(playerRoot);
  }
  bindControls(s);
  if (s.video) startVideo(s);
  else s.playing = true;
  wake(s);
  playerRoot.focus();
  s.raf = requestAnimationFrame((n) => tick(s, n));
}

// Resume from saved progress, then autoplay. Browsers may refuse autoplay
// with sound; retry muted so playback still starts.
function startVideo(s) {
  const v = s.video;
  const spinner = $(".player-spinner", s.root);
  v.addEventListener("waiting", () => (spinner.hidden = false));
  v.addEventListener("playing", () => (spinner.hidden = true));
  v.addEventListener("ended", () => onEnded(s));
  v.addEventListener("error", () => {
    spinner.hidden = true;
    $(".player-caption", s.root).hidden = false;
    $(".player-caption", s.root).textContent =
      "This video could not be loaded.";
  });
  v.addEventListener(
    "loadedmetadata",
    () => {
      if (s.time > 0 && s.time < v.duration - 1) v.currentTime = s.time;
    },
    { once: true },
  );
  v.play().catch(() => {
    v.muted = true;
    s.muted = true;
    setVolume(s, s.volume, true);
    v.play().catch(() => {});
  });
}

// ---- Controls ---------------------------------------------------------------

function togglePlay(s) {
  if (s.time >= s.duration) seekTo(s, 0);
  s.playing = !s.playing;
  if (s.video) {
    if (s.playing) s.video.play().catch(() => {});
    else s.video.pause();
  }
  s.lastFrame = 0;
  flash(s, s.playing ? "▶" : "❚❚");
  persist(s);
}

function setVolume(s, volume, muted = s.muted) {
  s.volume = Math.max(0, Math.min(1, volume));
  s.muted = muted || s.volume === 0;
  if (s.video) {
    s.video.volume = s.volume;
    s.video.muted = s.muted;
  }
  $("[data-p=volume]", s.root).value = String(s.muted ? 0 : s.volume);
  const mute = $("[data-p=mute]", s.root);
  mute.innerHTML = s.muted ? "&#128263;" : "&#128266;";
  mute.setAttribute("aria-label", s.muted ? "Unmute" : "Mute");
}

function togglePanel(s, name) {
  for (const panel of $$(".player-panel", s.root)) {
    panel.hidden = panel.dataset.panel !== name || !panel.hidden;
  }
  if (name === "episodes") renderEpisodesPanel(s);
}

function renderEpisodesPanel(s) {
  const panel = $("[data-panel=episodes]", s.root);
  const season = s.episode.season;
  panel.innerHTML = html`<h3>Season ${season}</h3>
    <ol>
      ${s.title.episodes
        .filter((e) => e.season === season)
        .map(
          (e) =>
            html`<li>
              <button
                data-ep="s${e.season}e${e.number}"
                class="${e === s.episode ? "on" : ""}"
              >
                ${e.number}. ${e.title} <span>${e.minutes}m</span>
              </button>
            </li>`,
        )}
    </ol>`;
  for (const b of $$("[data-ep]", panel)) {
    b.addEventListener("click", () =>
      navigate(`/watch/${s.title.id}?ep=${b.dataset.ep}`, { replace: true }),
    );
  }
}

function seekFromPointer(s, event) {
  const rect = $(".seek", s.root).getBoundingClientRect();
  const ratio = Math.max(
    0,
    Math.min(1, (event.clientX - rect.left) / rect.width),
  );
  return ratio * s.duration;
}

function bindSeek(s) {
  const seek = $(".seek", s.root);
  const tip = $(".seek-tip", s.root);
  let dragging = false;
  seek.addEventListener("pointerdown", (event) => {
    dragging = true;
    seek.setPointerCapture(event.pointerId);
    seekTo(s, seekFromPointer(s, event));
  });
  seek.addEventListener("pointermove", (event) => {
    const at = seekFromPointer(s, event);
    tip.hidden = false;
    tip.textContent = formatTime(at);
    tip.style.left = `${(at / s.duration) * 100}%`;
    if (dragging) seekTo(s, at);
  });
  seek.addEventListener("pointerup", () => {
    dragging = false;
  });
  seek.addEventListener("pointerleave", () => {
    tip.hidden = true;
  });
}

// Shortcuts work wherever focus is while the player is mounted.
document.addEventListener("keydown", (event) => {
  if (session) handleKey(session, event);
});

function handleKey(s, event) {
  const actions = {
    " ": () => togglePlay(s),
    k: () => togglePlay(s),
    ArrowRight: () => seekTo(s, s.time + 10),
    ArrowLeft: () => seekTo(s, s.time - 10),
    ArrowUp: () => setVolume(s, s.volume + 0.1, false),
    ArrowDown: () => setVolume(s, s.volume - 0.1),
    m: () => setVolume(s, s.volume || 1, !s.muted),
    f: () => toggleFullscreen(s),
    c: () => toggleSubs(s),
    Escape: () => (document.fullscreenElement ? null : leave(s)),
  };
  const action = actions[event.key];
  if (!action || event.target.matches?.("input, select, textarea")) return;
  event.preventDefault();
  action();
  wake(s);
}

function toggleFullscreen(s) {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  else s.root.requestFullscreen?.().catch(() => {});
}

function toggleSubs(s) {
  s.subs = !s.subs;
  $("[data-p=subs]", s.root).setAttribute("aria-pressed", String(s.subs));
  updateUi(s);
}

function leave(s) {
  persist(s);
  navigate(`/browse?title=${s.title.id}`);
}

function selectSpeed(s, button) {
  s.speed = Number(button.dataset.speed);
  if (s.video) s.video.playbackRate = s.speed;
  $("[data-p=speed]", s.root).textContent = `${s.speed}x`;
  for (const b of $$("[data-speed]", s.root))
    b.classList.toggle("on", b === button);
  togglePanel(s, null);
}

function bindControls(s) {
  const handlers = {
    back: () => leave(s),
    toggle: () => togglePlay(s),
    rew: () => seekTo(s, s.time - 10),
    fwd: () => seekTo(s, s.time + 10),
    mute: () => setVolume(s, s.volume || 1, !s.muted),
    next: () => goNext(s),
    skipintro: () => seekTo(s, INTRO.to),
    episodes: () => togglePanel(s, "episodes"),
    speed: () => togglePanel(s, "speed"),
    subs: () => toggleSubs(s),
    fs: () => toggleFullscreen(s),
  };
  s.root.addEventListener("click", (event) => {
    const button = event.target.closest("[data-p]");
    const speed = event.target.closest("[data-speed]");
    if (button && handlers[button.dataset.p]) handlers[button.dataset.p]();
    else if (speed) selectSpeed(s, speed);
    else if (event.target === s.canvas) togglePlay(s);
    wake(s);
  });
  $("[data-p=volume]", s.root).addEventListener("input", (event) => {
    setVolume(s, Number(event.target.value), false);
  });
  s.root.addEventListener("pointermove", () => wake(s));
  bindSeek(s);
}
