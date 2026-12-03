// Muted autoplay previews for the billboard, hover cards and the details
// window. A preview fades in over the artwork once the video is playing and
// fades back out when it ends or is stopped. Only one sound setting exists
// for all previews, as on familiar streaming home pages.

const active = new Set();
let muted = true;

export function previewsMuted() {
  return muted;
}

export function setPreviewsMuted(value) {
  muted = value;
  for (const p of active) p.video.muted = value;
}

// The video for a title: the film itself, or the first episode with one.
export function previewAsset(title) {
  return title.asset ?? title.episodes?.find((e) => e.asset)?.asset ?? null;
}

// Starts a preview inside `container` after `delay` ms. Returns a handle
// with stop(); onEnd runs when the clip finishes on its own.
export function startPreview(
  container,
  title,
  { delay = 1200, start = 5, onEnd } = {},
) {
  const asset = previewAsset(title);
  const handle = { video: null, timer: 0, stop: () => {} };
  if (!asset || !container) return handle;
  handle.timer = setTimeout(() => {
    if (!container.isConnected) return;
    const video = document.createElement("video");
    video.className = "preview-video";
    video.muted = muted;
    video.playsInline = true;
    video.preload = "auto";
    video.src = `/media/${Number(asset.id)}`;
    video.addEventListener(
      "loadedmetadata",
      () => {
        if (video.duration > start * 2) video.currentTime = start;
      },
      { once: true },
    );
    video.addEventListener("playing", () =>
      container.classList.add("previewing"),
    );
    video.addEventListener("ended", () => {
      handle.stop();
      onEnd?.();
    });
    container.append(video);
    handle.video = video;
    active.add(handle);
    video.play().catch(() => handle.stop());
  }, delay);
  handle.stop = () => {
    clearTimeout(handle.timer);
    container.classList.remove("previewing");
    if (handle.video) {
      const video = handle.video;
      handle.video = null;
      active.delete(handle);
      video.pause();
      video.removeAttribute("src");
      video.load();
      video.remove();
    }
  };
  return handle;
}

export function pausePreviews(paused) {
  for (const p of active) {
    if (paused) p.video.pause();
    else p.video.play().catch(() => {});
  }
}

export function stopAllPreviews() {
  for (const p of active) p.stop();
}

// Leaving a page stops every preview it started.
window.addEventListener("hashchange", stopAllPreviews);
