#!/usr/bin/env node
// Kept for the original command: `node serve.mjs [port]` now starts the full
// Lumen server (API, database, video streaming and admin).
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { startServer } from "./server/index.mjs";

export { startServer };

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  const { url } = await startServer({ port: Number(process.argv[2] ?? 4173) });
  console.log(`Lumen is running at ${url}`);
}
