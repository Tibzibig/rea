# Lumen: streaming-platform UI study

Lumen is an educational rebuild of the interaction patterns common to
subscription video sites, with original branding and generated placeholder
content. It is a standalone static app: no build step, no dependencies, no
network requests, and no real video or images. It is not part of the REA
package and is not published with it.

## Run it

```bash
node examples/streaming-platform/serve.mjs
```

Then open <http://127.0.0.1:4173/>. All data (accounts, profiles, lists,
progress) lives in the browser's local storage; clear site data to reset.

## Test it

```bash
node examples/streaming-platform/tests/e2e.mjs
```

The script starts the local server, drives headless Chromium through every
feature below, and fails on any console or page error. Pass
`--screens <dir>` to save screenshots. It needs the `playwright` package and
a Chromium build.

## What it covers

| Area             | Behavior                                                                                                                                                        |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Signed-out home  | Hero with email capture and validation, trending row, feature cards, single-open FAQ accordion, footer, language picker (EN/FR/ES)                              |
| Sign in/up       | Field validation, two-step sign-up with plan choice, wrong-password banner                                                                                      |
| Profiles         | Picker, manage mode, add/edit/delete dialogs, kids profiles limited to G/PG titles                                                                              |
| Header           | Opaque-on-scroll, active nav, expanding live search, notifications and profile menus, "Browse" menu on narrow screens                                           |
| Catalog pages    | Billboard, paged carousels with arrows and page indicators, Top 10 row, Continue watching, My List, "Because you liked"                                         |
| Hover preview    | Delayed expanding card with play, add to list, rate and details                                                                                                 |
| Details window   | Deep-linked with `?title=`, Back closes it, ratings, season picker, episodes, similar titles                                                                    |
| Series/Films     | Genre filter                                                                                                                                                    |
| New & Popular    | Tabs, Top 10 lists, "Remind me" toggles                                                                                                                         |
| Player           | Simulated stream on a canvas; play/pause, seek with hover time, skip, volume/mute, speed, subtitles, episodes, up-next, full screen, keyboard shortcuts, resume |
| Account and help | Plan change, profiles, viewing activity, cancel, help center                                                                                                    |

Layout adapts at 500, 800, 1100 and 1400 px (2 to 6 cards per row).

## Structure

- `js/app.js`: route table and guards
- `js/router.js`: hash router; query-only changes keep the current page
- `js/store.js`: local-storage state (accounts, profiles, lists, progress)
- `js/catalog.js`: seeded generator for 72 invented titles
- `js/art.js`: generated SVG posters, backdrops, avatars and logo
- `js/views/`: one module per page or component
- `styles/`: base, signed-out, catalog and player styles
