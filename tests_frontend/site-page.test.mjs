/* The GitHub page as it is published (docs/, built by scripts/build_site.py), with its calculator ("Prøv det med jeres
   hjem") on the real engine and the grid EV Planner's own planning code worked out ahead (docs/lab/grid/). Offline: the
   answer is there at once with no network and no Python; the numbers on the page are the grid's; a home where
   Insight costs more says so; three cars and two chargers; the phone with the app in Danish time for a visitor in New
   York; language and theme; and a 360 px phone without sideways scrolling, light and dark. */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";

import { keepPicture, launch } from "./lib/setup.mjs";
import { DOCS, offline, serveSite } from "./lib/site.mjs";

const DESKTOP = { width: 1280, height: 900 };

let browser;
before(async () => {
  browser = await launch();
});
after(async () => {
  await browser?.close();
});

/* The page at the calculator: {page, site, errors, outside}. `zone` is the visitor's time zone (not Denmark's, on purpose). */
async function open({ size = DESKTOP, lang = "da", theme = "light", zone = "America/New_York" } = {}) {
  const site = await serveSite();
  const context = await browser.newContext({
    viewport: size, isMobile: size.width < 600, hasTouch: size.width < 600, colorScheme: theme, locale: lang === "da" ? "da-DK" : "en-GB",
    timezoneId: zone, reducedMotion: "reduce",
  });
  const outside = await offline(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
  page.on("pageerror", (e) => errors.push(`uncaught: ${e.stack || e.message}`));
  await page.addInitScript((l) => { try { localStorage.setItem("evp-lang", l); } catch { /* none */ } }, lang);
  await page.goto(site.url);
  await page.locator("#lab").scrollIntoViewIfNeeded();
  await page.waitForFunction(() => document.querySelector(".lab")?.dataset.result === "ok", null, { timeout: 20000 });
  return { page, site, errors, context, outside };
}

async function withPage(t, options, work) {
  const opened = await open(options);
  try {
    await work(opened);
    assert.deepEqual(opened.errors, []);
  } catch (err) {
    await keepPicture(opened.page, `site-page ${t.name}`);
    throw err;
  } finally {
    await opened.context.close();
    await opened.site.close();
  }
}

const lab = (page) => page.evaluate(() => ({ key: window.EVP.lab.result.key, saving: window.EVP.lab.saving() }));
async function household(page, { cars, chargers = 1, ...rest }) {
  const before = await page.evaluate(() => window.EVP.lab.seq);
  await page.evaluate(({ cars, chargers, rest }) => {
    const L = window.EVP.lab;
    L.setup.cars = cars.map((id) => ({ item: id ? L.engine.cars.find((c) => c.id === id) : null }));
    L.setup.chargers = Array.from({ length: chargers }, () => ({ item: null }));
    L.set(rest);
  }, { cars, chargers, rest });
  await page.waitForFunction((s) => window.EVP.lab.seq > s && !document.querySelector(".lab").dataset.running, before);
  return lab(page);
}
const grid = async (key) => JSON.parse(await readFile(join(DOCS, "lab", "grid", `${key}.json`), "utf8"));

describe("the page", () => {
  test("the answer at once, offline, from the grid in docs/: no Python, nothing from outside", async (t) => {
    await withPage(t, {}, async ({ page, site, outside }) => {
      const { key, saving } = await lab(page);
      assert.equal(key, "1-1-25-m-normal-half-medium");
      const raw = await grid(key);
      // the two plans' bills as the grid has them
      assert.ok((await page.locator(".lab-plan-without .lab-big").innerText()).includes(String(Math.round(raw.week.without.cost))));
      assert.ok((await page.locator(".lab-plan-with .lab-big").innerText()).includes(String(Math.round(raw.week.with.cost))));
      assert.equal(saving.pct, Math.round((raw.saving.per_kwh / raw.week.without.avg_price) * 100));
      // only the page's own files, the small ones first, and no Python, stand-in engine or development page
      assert.deepEqual(outside, []);
      assert.ok(site.requests.includes("lab/grid/index.json") && site.requests.includes(`lab/grid/${key}.json`));
      assert.ok(!site.requests.some((r) => /\.py$|engine\/py\/|pyodide|mock|dev\.html|worker\.js/.test(r)), site.requests.join(" "));
      assert.equal(site.requests.filter((r) => r.startsWith("lab/grid/") && r !== "lab/grid/index.json" && r !== "lab/grid/shared.json").length, 1);
      const text = await page.locator("#lab-root").innerText();
      assert.doesNotMatch(text, /NaN|undefined|null|kunne ikke hentes|Testtal/);
    });
  });

  test("a home where Insight costs more: the page says so, and no saving is claimed (a result turned round)", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      // Since 2.5.2b44 no home in the grid costs more with Insight: this one's week is served the other way round
      // (unless docs/ still has the grid from before).
      const raw = await grid("2-2-16-x-much-half-large");
      if (raw.saving.per_kwh >= 0) {
        [raw.week.without, raw.week.with] = [raw.week.with, raw.week.without];
        for (const name of ["kr", "per_kwh", "pct", "end_kwh"]) raw.saving[name] = -raw.saving[name];
      }
      await page.route("**/lab/grid/2-2-16-x-much-half-large.json", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(raw) }));
      const big = await page.evaluate(() => window.EVP.lab.engine.cars.find((c) => c.capacity_kwh >= 78 && c.max_ac_kw >= 11 && c.phases === 3).id);
      const { key, saving } = await household(page, { cars: [big, big], chargers: 2, fuse_a: 16, meter: false, driving: "much" });
      assert.equal(key, "2-2-16-x-much-half-large");
      assert.ok(raw.saving.per_kwh < 0 && raw.saving.kr < 0);
      assert.equal(saving.state, "more");
      assert.match(await page.locator(".lab-save-h").innerText(), /Her koster Insight \d+ % mere/);
      assert.doesNotMatch(await page.locator(".lab-save").innerText(), /sparer|mindre pr\. kWh/);
    });
  });

  test("three cars and two chargers on a 16 A fuse: every car tonight, both plans, the fuse", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      const { key } = await household(page, { cars: [null, null, null], chargers: 2, fuse_a: 16 });
      // three cars are planned for 25 A and 35 A; the note says so
      assert.equal(key, "3-2-25-m-normal-half-medium");
      await page.locator('[data-focus="how"]').click();
      assert.match(await page.locator(".lab-r-head + .lab-qa").innerText(), /Hovedsikringen er regnet som 25 A \(jeres: 16 A\)/);
      assert.equal(await page.locator(".lab-tn-row:not(.lab-tn-head)").count(), 3);
      assert.equal(await page.locator(".lab-tn-cell").count(), 6);
      assert.match(await page.locator(".lab-fuse-t").textContent(), /25 A/);
      assert.doesNotMatch(await page.locator("#lab-root").innerText(), /NaN|undefined/);
    });
  });

  test("the phone: the real panel with the household's state, in Danish time for a visitor in New York", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      await page.locator(".lab-phone").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => document.querySelector(".lab")?.dataset.app, null, { timeout: 30000 });
      const frame = page.frameLocator(".lab-frame");
      // 16:00 in Denmark is 10:00 in New York: the panel greets the afternoon, as the household's clock has it.
      await frame.locator("ev-planner-panel").getByText(/God eftermiddag/).first().waitFor({ timeout: 15000 });
      await frame.locator("ev-planner-panel").getByText(/Bil 1/).first().waitFor({ timeout: 5000 });
      // The light page shows the light app; the dark theme switches it.
      assert.equal(await page.locator(".lab-phone").getAttribute("data-theme"), "light");
      await page.locator("#theme").click();
      await page.waitForFunction(() => document.querySelector(".lab-phone")?.dataset.theme === "dark");
    });
  });

  test("language and theme reach the calculator", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      const bg = () => page.locator(".lab-setup").evaluate((e) => getComputedStyle(e).backgroundColor);
      const light = await bg();
      await page.locator('.seg [data-l="en"]').click();
      await page.waitForFunction(() => document.querySelector(".lab-plan-without .lab-plan-h")?.textContent === "Without Insight");
      await page.waitForFunction(() => !document.querySelector(".lab").dataset.running);
      const text = await page.locator("#lab-root").innerText();
      assert.match(text, /Tonight/);
      assert.ok(!/I nat\b|Uden Insight|Bil 1/.test(text), "no Danish left");
      await page.locator("#theme").click();
      await page.waitForFunction((was) => getComputedStyle(document.querySelector(".lab-setup")).backgroundColor !== was, light);
    });
  });

  test("a 360 px phone: no sideways scrolling anywhere on the page, light and dark", async (t) => {
    for (const theme of ["light", "dark"]) {
      await withPage(t, { size: { width: 360, height: 780 }, theme }, async ({ page }) => {
        const wide = await page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok(wide <= 360, `${theme}: ${wide} px wide`);
      });
    }
  });
});
