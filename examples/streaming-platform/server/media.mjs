// Video delivery with HTTP Range support (seeking), duration probing, and
// generation of original demo clips from ffmpeg's procedural sources.
import { spawn } from "node:child_process";
import { createReadStream, existsSync, mkdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { HttpError } from "./http.mjs";

function run(cmd, args) {
  return new Promise((resolve) => {
    const child = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    child.stdout.on("data", (d) => (out += d));
    child.on("error", () => resolve({ code: -1, out }));
    child.on("close", (code) => resolve({ code, out }));
  });
}

export async function probeDuration(path) {
  const { code, out } = await run("ffprobe", [
    "-v",
    "error",
    "-show_entries",
    "format=duration",
    "-of",
    "csv=p=0",
    path,
  ]);
  const seconds = Number(out.trim());
  return code === 0 && Number.isFinite(seconds) ? seconds : null;
}

// Abstract, procedurally generated visuals: no third-party footage.
const DEMO_SOURCES = [
  ["Mandelbrot dive", "mandelbrot=size=640x360:rate=24"],
  [
    "Cellular life",
    "life=size=640x360:rate=24:mold=10:r=24:ratio=0.1:death_color=#1b1440:life_color=#f5b942",
  ],
  ["Spectrum bars", "testsrc2=size=640x360:rate=24,hue=H=t*0.6"],
  [
    "Automaton weave",
    "cellauto=size=640x360:rate=24:rule=110,scale=640:360,negate,colorchannelmixer=rr=0.5:gg=0.4:bb=1",
  ],
  ["Gradient drift", "gradients=size=640x360:rate=24:speed=0.02:n=4"],
  [
    "Plasma tide",
    "mandelbrot=size=640x360:rate=24:start_scale=0.6:end_scale=0.001,hue=H=t*0.3",
  ],
];
const CLIP_SECONDS = 75;

// Create the demo clips that are missing; returns [{ label, file }].
export async function ensureDemoClips(mediaDir, log = () => {}) {
  mkdirSync(mediaDir, { recursive: true });
  const clips = [];
  for (const [i, [label, source]] of DEMO_SOURCES.entries()) {
    const file = `demo-${i + 1}.mp4`;
    const path = join(mediaDir, file);
    if (!existsSync(path)) {
      log(`Generating demo clip ${i + 1}/${DEMO_SOURCES.length}: ${label}`);
      const tone = 220 + i * 55;
      const { code } = await run("ffmpeg", [
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        source,
        "-f",
        "lavfi",
        "-i",
        `sine=frequency=${tone}:sample_rate=44100,volume=0.08`,
        "-t",
        String(CLIP_SECONDS),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "30",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "64k",
        "-movflags",
        "+faststart",
        path,
      ]);
      if (code !== 0) {
        log(
          `ffmpeg could not create ${file}; titles will use the animated fallback.`,
        );
        continue;
      }
    }
    clips.push({ label, file, path });
  }
  return clips;
}

export async function registerDemoAssets(db, mediaDir, log) {
  const existing = db
    .prepare("SELECT id FROM assets WHERE file LIKE 'demo-%' ORDER BY id")
    .all();
  if (existing.length) return existing.map((r) => r.id);
  const ids = [];
  for (const clip of await ensureDemoClips(mediaDir, log)) {
    const { lastInsertRowid } = db
      .prepare(
        "INSERT INTO assets (file, mime, size, duration, label, created_at) VALUES (?, ?, ?, ?, ?, ?)",
      )
      .run(
        clip.file,
        "video/mp4",
        statSync(clip.path).size,
        await probeDuration(clip.path),
        clip.label,
        Date.now(),
      );
    ids.push(Number(lastInsertRowid));
  }
  return ids;
}

// GET /media/:id: streams an asset, honoring a single "bytes=" range.
export function streamAsset(ctx, id) {
  const asset = ctx.db
    .prepare("SELECT file, mime FROM assets WHERE id = ?")
    .get(Number(id));
  if (!asset) throw new HttpError(404, "asset_not_found");
  const path = join(ctx.mediaDir, asset.file);
  let size;
  try {
    size = statSync(path).size;
  } catch {
    throw new HttpError(404, "asset_missing");
  }
  const headers = {
    "content-type": asset.mime,
    "accept-ranges": "bytes",
    "cache-control": "private, max-age=3600",
  };
  const range = /^bytes=(\d*)-(\d*)$/.exec(ctx.req.headers.range ?? "");
  if (!range) {
    ctx.res.writeHead(200, { ...headers, "content-length": size });
    createReadStream(path).pipe(ctx.res);
    return;
  }
  let start = range[1] === "" ? size - Number(range[2]) : Number(range[1]);
  let end = range[1] !== "" && range[2] !== "" ? Number(range[2]) : size - 1;
  start = Math.max(0, start);
  end = Math.min(end, size - 1);
  if (start > end || start >= size) {
    ctx.res.writeHead(416, { "content-range": `bytes */${size}` });
    ctx.res.end();
    return;
  }
  ctx.res.writeHead(206, {
    ...headers,
    "content-range": `bytes ${start}-${end}/${size}`,
    "content-length": end - start + 1,
  });
  createReadStream(path, { start, end }).pipe(ctx.res);
}
