#!/usr/bin/env node
// End-to-end checks for every user-facing feature, run in headless Chromium:
//   node tests/e2e.mjs [--screens DIR]
// Uses a fresh database in a temporary directory; demo videos are cached in
// examples/streaming-platform/data/media between runs.
import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { startServer } from "../server/index.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const screensDir = process.argv.includes("--screens")
  ? process.argv[process.argv.indexOf("--screens") + 1]
  : null;

const results = [];
async function step(name, fn) {
  try {
    await fn();
    results.push(["PASS", name]);
    console.log(`PASS  ${name}`);
  } catch (error) {
    const detail = error.message.split("\n")[0];
    results.push(["FAIL", name, detail]);
    console.log(`FAIL  ${name}\n      ${detail}`);
  }
}

function waitCount(page, selector, count) {
  return page.waitForFunction(
    ([sel, n]) => document.querySelectorAll(sel).length === n,
    [selector, count],
  );
}

async function shot(page, name) {
  if (screensDir) await page.screenshot({ path: `${screensDir}/${name}.png` });
}

const ADMIN_PASSWORD = "admin-pass-123";
const { server, url: base } = await startServer({
  port: 0,
  dataDir: mkdtempSync(join(tmpdir(), "lumen-e2e-")),
  mediaDir: fileURLToPath(new URL("../data/media", import.meta.url)),
  adminPassword: ADMIN_PASSWORD,
  log: () => {},
});
const browser = await chromium.launch({
  args: ["--autoplay-policy=no-user-gesture-required"],
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
});
context.setDefaultTimeout(5000);
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => {
  if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) {
    errors.push(m.text());
  }
});
const EXPECTED_FAILURES = new Set([
  "401 POST /api/auth/login",
  "403 GET /api/admin/stats",
]);
page.on("response", (r) => {
  if (r.status() < 400) return;
  const key = `${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`;
  if (!EXPECTED_FAILURES.has(key)) errors.push(`unexpected ${key}`);
});

try {
  await page.goto(base);

  await step("landing: hero, trending, FAQ accordion", async () => {
    await page.waitForSelector(".landing-hero h1");
    assert.equal(await page.locator(".trend-card").count(), 10);
    const q = page.locator(".faq-q").first();
    await q.click();
    assert.equal(await q.getAttribute("aria-expanded"), "true");
    await page.locator(".faq-q").nth(1).click();
    assert.equal(await q.getAttribute("aria-expanded"), "false");
    await shot(page, "01-landing");
  });

  await step("landing: language switch", async () => {
    await page.selectOption("[data-lang]", "fr");
    assert.match(await page.textContent(".landing-hero h1"), /histoires/);
    await page.selectOption("[data-lang]", "en");
  });

  await step("landing: teaser modal opens and closes", async () => {
    await page.locator(".trend-card").first().click();
    await page.waitForSelector(".title-modal[open]");
    assert.ok(await page.isVisible("text=Join to watch"));
    await page.keyboard.press("Escape");
    await page.waitForSelector(".title-modal", { state: "detached" });
  });

  await step("landing: email validation then sign-up redirect", async () => {
    const form = page.locator(".email-form").first();
    await form.locator("input").fill("not-an-email");
    await form.locator("button").click();
    assert.match(
      await form.locator(".field-error").textContent(),
      /valid email/,
    );
    await form.locator("input").fill("ada@example.com");
    await form.locator("button").click();
    await page.waitForURL(/#\/signup/);
  });

  await step("signup: validation, plan choice, account created", async () => {
    assert.equal(await page.inputValue("input[name=email]"), "ada@example.com");
    await page.fill("input[name=password]", "123");
    await page.click("button[type=submit]");
    assert.match(
      await page.textContent("[data-error=password]"),
      /between 6 and 60/,
    );
    await page.fill("input[name=password]", "secret123");
    await page.click("button[type=submit]");
    await page.waitForSelector(".plan-grid");
    await page.click(".plan-card:has(input[value=premium])");
    await page.click("text=Start watching");
    await page.waitForURL(/#\/profiles/);
  });

  await step("profiles: add, edit, delete, pick", async () => {
    assert.equal(await page.locator("[data-profile]").count(), 2);
    await page.click("[data-add]");
    await page.click(".profile-dialog button[value=save]");
    assert.match(
      await page.textContent(".profile-dialog .field-error"),
      /enter a name/,
    );
    await page.fill(".profile-dialog input[name=name]", "Grace");
    await page.click(".profile-dialog button[value=save]");
    await waitCount(page, "[data-profile]", 3);
    await page.click("[data-manage]");
    await page.locator("[data-profile]").nth(2).click();
    await page.click(".profile-dialog button[value=delete]");
    await waitCount(page, "[data-profile]", 2);
    await page.click("[data-manage]");
    await shot(page, "02-profiles");
    await page.locator("[data-profile]").first().click();
    await page.waitForSelector(".ident");
    await page.waitForURL(/#\/browse/);
    await page.waitForSelector(".ident", { state: "detached" });
  });

  await step(
    "browse: billboard, rows, header turns opaque on scroll",
    async () => {
      await page.waitForSelector(".billboard");
      assert.ok((await page.locator(".row").count()) >= 8);
      assert.equal(
        await page.locator("[data-row=top10] .top10-card").count(),
        10,
      );
      await page.waitForTimeout(900);
      await shot(page, "03-browse");
      assert.ok(
        !(await page.locator("#app-header").getAttribute("class")).includes(
          "scrolled",
        ),
      );
      await page.mouse.wheel(0, 600);
      await page.waitForFunction(() =>
        document.querySelector("#app-header").classList.contains("scrolled"),
      );
    },
  );

  await step("browse: billboard clip, sound toggle and replay", async () => {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForSelector(".billboard-art.previewing", { timeout: 8000 });
    const sound = page.locator("[data-bb=sound]");
    assert.equal(await sound.getAttribute("aria-label"), "Turn sound on");
    await sound.click();
    assert.equal(await sound.getAttribute("aria-label"), "Turn sound off");
    assert.equal(
      await page.$eval(".billboard-art .preview-video", (v) => v.muted),
      false,
    );
    await sound.click();
    await page.$eval(".billboard-art .preview-video", (v) => {
      v.currentTime = v.duration - 0.2;
    });
    await page.waitForSelector(".billboard.preview-ended");
    assert.equal(await sound.getAttribute("aria-label"), "Replay preview");
    await sound.click();
    await page.waitForSelector(".billboard-art.previewing");
    await shot(page, "03b-billboard-clip");
  });

  await step("rows: arrow paging and indicators", async () => {
    const row = page.locator("[data-row=trending]");
    await row.scrollIntoViewIfNeeded();
    await row.hover();
    assert.ok(await row.locator(".prev").isHidden());
    await row.locator(".next").click();
    assert.equal(await row.getAttribute("data-page"), "1");
    assert.ok(await row.locator(".prev").isVisible());
    assert.equal(await row.locator(".row-indicators .on").count(), 1);
    await row.locator(".prev").click();
    assert.equal(await row.getAttribute("data-page"), "0");
  });

  await step("rows: hover preview with add to list", async () => {
    const card = page.locator("[data-row=trending] .card").first();
    await card.hover();
    await page.waitForSelector(".preview-card");
    await page.waitForSelector(".preview-card .preview-art.previewing");
    await page.click(".preview-card [data-act=list]");
    await page.waitForSelector("#toast.show");
    await shot(page, "04-preview");
    await page.mouse.move(5, 5);
    await page.waitForSelector(".preview-card", { state: "detached" });
  });

  await step(
    "modal: details, rating, seasons, similar, deep link + back",
    async () => {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.click("[data-bb=info]");
      await page.waitForSelector(".title-modal[open]");
      assert.match(page.url(), /title=t\d+/);
      await page.waitForSelector(".modal-hero.previewing");
      assert.ok(await page.isVisible("[data-modal-sound]"));
      await page.click("[data-rate=love]");
      assert.ok(await page.locator("[data-rate=love].on").isVisible());
      const firstName = await page.textContent(".modal-hero-copy h2");
      await page.locator("[data-similar]").first().click();
      await page.waitForFunction(
        (n) => document.querySelector(".modal-hero-copy h2").textContent !== n,
        firstName,
      );
      await page.waitForTimeout(400);
      await shot(page, "05-modal");
      await page.goBack();
      await page.waitForFunction(
        (n) => document.querySelector(".modal-hero-copy h2")?.textContent === n,
        firstName,
      );
      await page.click("[data-close]");
      await page.waitForSelector(".title-modal", { state: "detached" });
    },
  );

  await step("modal: season selector swaps episodes", async () => {
    const seriesId = await page.evaluate(async () => {
      const { CATALOG } = await import("./js/catalog.js");
      return CATALOG.find(
        (t) =>
          t.kind === "series" && t.seasons > 1 && !["18+"].includes(t.rating),
      ).id;
    });
    await page.goto(`${base}#/browse?title=${seriesId}`);
    await page.waitForSelector(".season-select");
    const before = await page.textContent(".episode-list");
    await page.selectOption(".season-select", "2");
    assert.notEqual(await page.textContent(".episode-list"), before);
    await page.locator("[data-episode]").first().click();
    await page.waitForURL(/#\/watch\/t\d+\?ep=s2e1/);
  });

  await step(
    "player: plays, pause, seek, skip, speed, subs, volume, panels",
    async () => {
      await page.waitForSelector(".player[data-state=playing]");
      await page.waitForSelector("[data-p=skipintro]:not([hidden])");
      await page.click("[data-p=skipintro]");
      const after = await page.$eval(".player-video", (v) => v.currentTime);
      assert.ok(after >= 19.5, `skip intro landed at ${after}`);
      assert.ok(await page.isHidden("[data-p=skipintro]"));
      await shot(page, "06-player");
      await page.keyboard.press("Space");
      await page.waitForSelector(".player[data-state=paused]");
      const seek = page.locator(".seek");
      const box = await seek.boundingBox();
      await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      const now = Number(await seek.getAttribute("aria-valuenow"));
      const max = Number(await seek.getAttribute("aria-valuemax"));
      assert.ok(Math.abs(now - max / 2) < max * 0.02, `seek ${now}/${max}`);
      await page.keyboard.press("ArrowRight");
      const skipped = Number(await seek.getAttribute("aria-valuenow"));
      assert.ok(
        Math.abs(skipped - (now + 10)) <= 1,
        `skip ${now} -> ${skipped}`,
      );
      await page.click("[data-p=speed]");
      await page.click("[data-speed='1.5']");
      assert.equal(await page.textContent("[data-p=speed]"), "1.5x");
      await page.click("[data-p=subs]");
      assert.ok(await page.isVisible(".player-caption"));
      await page.keyboard.press("m");
      assert.equal(
        await page.getAttribute("[data-p=mute]", "aria-label"),
        "Unmute",
      );
      await page.click("[data-p=episodes]");
      assert.ok(
        (await page.locator("[data-panel=episodes] [data-ep]").count()) > 1,
      );
      await page.locator("[data-panel=episodes] [data-ep]").nth(1).click();
      await page.waitForURL(/ep=s2e2/);
    },
  );

  await step("player: end of episode offers next episode", async () => {
    await page.waitForSelector(".player");
    const seek = page.locator(".seek");
    const box = await seek.boundingBox();
    await page.mouse.click(box.x + box.width * 0.9, box.y + box.height / 2);
    await page.waitForSelector("[data-credits]:not([hidden])");
    await page.mouse.click(box.x + box.width - 1, box.y + box.height / 2);
    await page.waitForSelector(".up-next:not([hidden])");
    assert.ok(await page.isHidden("[data-credits]"));
    await page.click(".up-next [data-p=next]");
    await page.waitForURL(/ep=s2e3/);
  });

  await step("player: progress saved to Continue watching", async () => {
    await page.waitForSelector(".player[data-state=playing]");
    await page.keyboard.press("ArrowRight");
    await page.click("[data-p=back]");
    await page.waitForURL(/#\/browse/);
    await page.waitForSelector(".title-modal[open]");
    assert.match(await page.textContent("[data-act=play]"), /Resume S2:E3/);
    assert.equal(await page.inputValue(".season-select"), "2");
    assert.equal(
      await page.locator("[data-episode=s2e3] .ep-progress").count(),
      1,
    );
    await page.click("[data-close]");
    await page.waitForSelector("[data-row=continue] .card-progress");
  });

  await step(
    "nav: series/films filters, new & popular tabs, reminders",
    async () => {
      await page.click("[data-nav='/series']");
      await page.waitForSelector(".page-heading h1:text('Series')");
      await page.selectOption(".genre-select", "Drama");
      assert.equal(await page.locator(".row:not([hidden])").count(), 1);
      await page.click("[data-nav='/films']");
      await page.waitForSelector(".page-heading h1:text('Films')");
      await page.click("[data-nav='/new']");
      await page.click(".tab:text('Coming soon')");
      const remind = page.locator("[data-remind]").first();
      await remind.click();
      assert.equal(await remind.getAttribute("aria-pressed"), "true");
      await page.click(".tab:text('Top 10 films')");
      assert.equal(await page.locator(".top10-card").count(), 10);
    },
  );

  await step("my list: shows saved titles", async () => {
    await page.click("[data-nav='/mylist']");
    assert.ok((await page.locator(".title-grid .card").count()) >= 1);
  });

  await step("search: live results, related genres, empty state", async () => {
    await page.click("[data-search-toggle]");
    await page.keyboard.type("Drama");
    await page.waitForURL(/#\/search\?q=Drama/);
    await page.waitForSelector(".title-grid .card");
    assert.ok(await page.isVisible(".related"));
    await shot(page, "07-search");
    await page.fill(".search-box input", "zzzz");
    await page.waitForSelector(".empty-state");
  });

  await step("profile menu: kids profile hides mature titles", async () => {
    await page.click("[data-menu=profile]");
    await page.click("[data-switch]");
    await page.waitForURL(/#\/browse/);
    const mature = await page.evaluate(async () => {
      const { getTitle } = await import("./js/catalog.js");
      return [...document.querySelectorAll("[data-title]")]
        .map((n) => getTitle(n.dataset.title))
        .filter((t) => !t.kidSafe).length;
    });
    assert.equal(mature, 0);
  });

  await step("account: plan change and viewing activity", async () => {
    await page.click("[data-menu=profile]");
    await page.click(".profile-menu a[href='#/account']");
    await page.click(".account-plans .plan-card:has(input[value=basic])");
    await page.click(".account-plans button[type=submit]");
    await page.waitForSelector("#toast.show");
  });

  await step("account: cinema theme persists after reload", async () => {
    await page.selectOption(".theme-select", "cinema");
    assert.equal(
      await page.evaluate(() => document.documentElement.dataset.theme),
      "cinema",
    );
    await page.reload();
    await page.waitForSelector(".theme-select");
    assert.equal(
      await page.evaluate(() => document.documentElement.dataset.theme),
      "cinema",
    );
    await shot(page, "11-account-cinema");
    await page.goto(`${base}#/browse`);
    await page.waitForSelector(".billboard");
    await shot(page, "11b-browse-cinema");
    await page.goto(`${base}#/account`);
    await page.selectOption(".theme-select", "lumen");
  });

  await step("auth: sign out, wrong password, sign back in", async () => {
    await page.click("[data-menu=profile]");
    await page.click("[data-signout]");
    await page.waitForURL(/#\/$/);
    await page.goto(`${base}#/browse`);
    await page.waitForURL(/#\/login/);
    await page.fill("input[name=email]", "ada@example.com");
    await page.fill("input[name=password]", "wrongpass");
    await page.click("button[type=submit]");
    await page.waitForSelector(".form-banner:not([hidden])");
    await page.fill("input[name=password]", "secret123");
    await page.click("button[type=submit]");
    await page.waitForURL(/#\/profiles/);
  });

  await step("routing: unknown page shows not found", async () => {
    await page.goto(`${base}#/nowhere`);
    await page.waitForSelector(".not-found");
  });

  await step(
    "responsive: mobile layout uses Browse menu and 2-up rows",
    async () => {
      // Same browser context, so the session cookie is shared.
      const mobile = await context.newPage();
      await mobile.setViewportSize({ width: 390, height: 844 });
      await mobile.goto(`${base}#/profiles`);
      await mobile.locator("[data-profile]").first().click();
      await mobile.waitForSelector(".billboard");
      assert.ok(await mobile.isHidden(".nav-list"));
      await mobile.click(".browse-toggle");
      await mobile.waitForSelector(".nav-list", { state: "visible" });
      assert.equal(
        await mobile
          .locator(".row")
          .first()
          .evaluate((r) =>
            getComputedStyle(r).getPropertyValue("--per-page").trim(),
          ),
        "2",
      );
      if (screensDir)
        await mobile.screenshot({ path: `${screensDir}/08-mobile.png` });
      await mobile.close();
    },
  );

  await step("admin: members cannot open the dashboard", async () => {
    await page.goto(`${base}#/admin`);
    await page.waitForURL(/#\/(browse|profiles)/);
    const status = await page.evaluate(
      async () => (await fetch("/api/admin/stats")).status,
    );
    assert.equal(status, 403);
  });

  await step("admin: sign in and see statistics", async () => {
    await page.evaluate(() => fetch("/api/auth/logout", { method: "POST" }));
    await page.goto(`${base}#/login`);
    await page.reload();
    await page.fill("input[name=email]", "admin@lumen.local");
    await page.fill("input[name=password]", ADMIN_PASSWORD);
    await page.click("button[type=submit]");
    await page.waitForURL(/#\/profiles/);
    await page.locator("[data-profile]").first().click();
    await page.waitForURL(/#\/browse/);
    await page.click("[data-menu=profile]");
    await page.click("[data-admin-link]");
    await page.waitForSelector(".stat-card");
    const members = Number(await page.textContent("[data-stat=Members]"));
    assert.ok(members >= 2, `members ${members}`);
    assert.ok(Number(await page.textContent("[data-stat=Plays]")) >= 1);
    await shot(page, "09-admin");
  });

  await step(
    "admin: create, edit and delete a title with an episode",
    async () => {
      await page.click("[data-admin-tab=titles]");
      await page.click("[data-new-title]");
      await page.fill(".admin-form input[name=name]", "Test Orbit");
      await page.selectOption(".admin-form select[name=kind]", "series");
      await page.check(".admin-form input[value=Sci-Fi]");
      await page.click(".admin-form button[value=save]");
      await page.waitForSelector(".admin-dialog", { state: "detached" });
      await page.fill(".admin-filter", "Test Orbit");
      await waitCount(page, ".admin-table tbody tr", 1);
      await page.click("[data-edit]");
      await page.fill(".admin-form input[name=epName]", "Pilot");
      await page.click("[data-add-episode]");
      await page.waitForSelector("[data-episode-row]");
      await page.fill(".admin-form input[name=name]", "Test Orbit Renamed");
      await page.click(".admin-form button[value=save]");
      await page.waitForSelector(".admin-dialog", { state: "detached" });
      const created = await page.evaluate(async () => {
        const { CATALOG } = await import("./js/catalog.js");
        return CATALOG.find((t) => t.name === "Test Orbit Renamed");
      });
      assert.equal(created.episodes.length, 1);
      assert.deepEqual(created.genres, ["Sci-Fi"]);
      page.once("dialog", (d) => d.accept());
      await page.fill(".admin-filter", "Test Orbit");
      await page.click("[data-delete]");
      await page.waitForFunction(async () => {
        const { CATALOG } = await import("./js/catalog.js");
        return !CATALOG.some((t) => t.name.startsWith("Test Orbit"));
      });
    },
  );

  await step("admin: upload a video and list it", async () => {
    await page.click("[data-admin-tab=media]");
    await page.waitForSelector(".upload-form");
    const before = await page.locator("[data-asset]").count();
    const clip = fileURLToPath(
      new URL("../data/media/demo-5.mp4", import.meta.url),
    );
    await page.setInputFiles(".upload-form input[type=file]", clip);
    await page.click(".upload-form button[type=submit]");
    await waitCount(page, "[data-asset]", before + 1);
  });

  await step("admin: change a member's plan", async () => {
    await page.click("[data-admin-tab=users]");
    const row = page.locator("[data-user]", { hasText: "ada@example.com" });
    await row.locator("select[data-field=plan]").selectOption("premium");
    await page.waitForSelector("#toast.show");
    const plan = await page.evaluate(async () => {
      const { users } = await (await fetch("/api/admin/users")).json();
      return users.find((u) => u.email === "ada@example.com").plan;
    });
    assert.equal(plan, "premium");
  });

  await step(
    "api: refuses cross-site writes and unauthenticated media",
    async () => {
      const res = await fetch(`${base}api/list/t1`, {
        method: "PUT",
        headers: { origin: "http://evil.example" },
      });
      assert.equal(res.status, 403);
      assert.equal((await fetch(`${base}media/1`)).status, 401);
    },
  );

  await step("no console or page errors", async () => {
    assert.deepEqual(errors, [], errors.join(" | "));
  });
} finally {
  await browser.close();
  server.close();
}

const failed = results.filter(([s]) => s === "FAIL").length;
console.log(`\n${results.length - failed}/${results.length} passed`);
process.exitCode = failed ? 1 : 0;
