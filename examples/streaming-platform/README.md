# Lumen: streaming platform demo

Lumen is a complete, self-contained streaming platform built for learning:
member accounts, profiles, a catalog of films and series with seasons and
episodes, a video player, search, My List, viewing history,
recommendations and an admin dashboard. It follows the page organization
and interactions common to subscription video services, with original
branding and generated placeholder content (invented titles, generated
artwork, and abstract demo videos rendered by ffmpeg).

It has no dependencies: the server uses Node's built-in `node:http`,
`node:sqlite` and `node:crypto`. It is not part of the REA package and is
not published with it.

## Run it

```bash
node examples/streaming-platform/server/index.mjs
```

Then open <http://127.0.0.1:4173/>. The first start creates the database
and renders six demo videos with ffmpeg (about two minutes); later starts
reuse them. Without ffmpeg, titles play an animated fallback instead.

Options: `--port 8080`, `--data /path/to/dir`. Data (database and videos)
is stored in `examples/streaming-platform/data/`, which Git ignores.

**Admin sign-in:** `admin@lumen.local`. Set the password with
`LUMEN_ADMIN_PASSWORD=...` before the first start; otherwise a random one
is printed once in the terminal.

## Test it

```bash
node examples/streaming-platform/tests/e2e.mjs
```

The script starts the server on a fresh temporary database, drives headless
Chromium through every feature, checks API protections, and fails on any
console error or unexpected HTTP error. Pass `--screens <dir>` to save
screenshots. It needs the `playwright` package and a Chromium build.

## Features

| Area            | Behavior                                                                                                                                     |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Signed-out home | Hero with email capture, trending row, feature cards, single-open FAQ accordion, footer, language picker (EN/FR/ES)                          |
| Accounts        | Sign-up with plan choice, sign-in, sign-out, plan change, cancellation; scrypt password hashes; HttpOnly session cookies; login rate limit   |
| Profiles        | Up to five per account, add/edit/delete, kids profiles limited to G/PG titles (also enforced by the API); short logo ident on selection      |
| Catalog pages   | Billboard, paged carousels, Top 10, Continue watching, My List, Top picks, "Because you liked", genre rows and filters                       |
| Details window  | Deep link with `?title=`, Back closes it, ratings, "Resume S1:E3", season picker on the current season, per-episode progress, similar titles |
| Video previews  | Muted clips on the billboard (sound toggle, replay at the end), on hover cards and in the details window; paused when off screen             |
| Player          | Streams MP4 with HTTP Range seeking; play/pause, seek, skip, volume, speed, subtitles, episode list, up-next, full screen, shortcuts, resume |
| Player extras   | "Skip intro" during the opening seconds of an episode, "Next episode" during the credits                                                     |
| Appearance      | Account page theme picker: Lumen (violet and amber) or Cinema (black and red); stored on the device                                          |
| Search          | Server-side search across titles, genres, cast and creators, with related genres                                                             |
| History         | Viewing activity per profile with removal; progress syncs every 5 seconds                                                                    |
| Recommendations | Genre affinity from ratings, My List and history, excluding titles the profile already knows                                                 |
| Admin dashboard | Statistics, title/season/episode editing, video upload with progress, user roles and plans                                                   |

## Architecture

```
Browser (js/, styles/)  ──fetch──►  server/index.mjs ──► server/api.mjs, admin.mjs
   hash router, views                 static files,          │
   store.js = API client              /media/:id range ──►   ▼
                                                        server/db.mjs ──► SQLite (data/lumen.db)
                                                        server/media.mjs ──► data/media/*.mp4
```

- `server/db.mjs`: schema (users, sessions, profiles, titles, genres,
  people, episodes, assets, my_list, ratings, progress, history,
  reminders) and catalog reads.
- `server/auth.mjs`: password hashing, sessions, rate limiting.
- `server/http.mjs`: JSON parsing, validation, routing, same-origin check.
- `server/api.mjs`: member endpoints; `server/admin.mjs`: admin endpoints.
- `server/recommend.mjs`: recommendations; `server/media.mjs`: streaming,
  duration probing and demo video generation.
- `server/seed-data.mjs`: deterministic generator for the 72 seed titles.
- `js/store.js`: API client and in-memory session; `js/views/`: pages.
- `js/preview.js`: shared muted video previews; `js/theme.js`: themes and
  the logo ident; `styles/motion.css`: their styles.

### API summary

| Method and path                                    | Purpose                                 |
| -------------------------------------------------- | --------------------------------------- |
| `POST /api/auth/signup`, `/login`, `/logout`       | Accounts and sessions                   |
| `GET /api/me`                                      | Account, profiles and profile state     |
| `POST/PATCH/DELETE /api/profiles[/:id]`            | Manage profiles                         |
| `PUT /api/session/profile`                         | Choose the active profile               |
| `GET /api/catalog`, `/api/search?q=`               | Catalog and search                      |
| `GET /api/recommendations`                         | Personalized rows                       |
| `PUT/DELETE /api/list/:id`, `PUT /api/ratings/:id` | My List and ratings                     |
| `PUT /api/progress/:id`, `GET /api/history`        | Playback progress and viewing activity  |
| `GET /media/:assetId`                              | Video stream (signed-in, Range support) |
| `/api/admin/*`                                     | Stats, titles, episodes, assets, users  |

State-changing requests must be JSON (uploads excepted) and same-origin.

## Limits of the demo

- Video is single-quality MP4, not adaptive HLS/DASH, and has no DRM.
- No email delivery, so there is no password reset.
- Payments are not implemented; plans only change a field.
- SQLite suits one server process; a production deployment would use
  PostgreSQL, object storage and a CDN.
