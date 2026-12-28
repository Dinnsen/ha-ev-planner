/* The GitHub page as it is published (docs/, built by scripts/build_site.py), with its Lab running EV Planner's own
   planning code: Pyodide's CDN is played by a stand-in that hands the engine's files to python3 (lib/site.mjs), so
   every number here comes from the real lab.py, from the files in docs/. The examples at once and live in the
   background; a change while Python is still coming; the CDN blocked; three cars, two chargers and a small fuse;
   the phone with the scenario's own state in Danish time; language and theme; and a 360 px phone. */

import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";

import { keepPicture, launch } from "./lib/setup.mjs";
import { PYTHON, routeCdn, serveSite } from "./lib/site.mjs";

const DESKTOP = { width: 1280, height: 900 };

let browser;
before(async () => {
  browser = await launch();
});
after(async () => {
  await browser?.close();
});

/* The page at the Lab: {page, site, errors}. `zone` is the visitor's time zone (not Denmark's, on purpose). */
async function open({ live = true, bootMs = 0, size = DESKTOP, lang = "da", theme = "light", zone = "America/New_York" } = {}) {
  const site = await serveSite({ bootMs });
  const context = await browser.newContext({
    viewport: size, isMobile: size.width < 600, hasTouch: size.width < 600, colorScheme: theme, locale: lang === "da" ? "da-DK" : "en-GB",
    timezoneId: zone, reducedMotion: "reduce",
  });
  await routeCdn(context, { live });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
  page.on("pageerror", (e) => errors.push(`uncaught: ${e.stack || e.message}`));
  await page.addInitScript((l) => { try { localStorage.setItem("evp-lang", l); } catch { /* none */ } }, lang);
  await page.goto(site.url);
  await page.locator("#lab").scrollIntoViewIfNeeded();
  await page.waitForFunction(() => document.querySelector(".lab")?.dataset.result === "ok", null, { timeout: 20000 });
  return { page, site, errors, context };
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

const lab = (page, fn, arg) => page.evaluate(fn, arg);
const live = (page) => page.waitForFunction(() => document.querySelector(".lab")?.dataset.mode === "live", null, { timeout: 20000 });
/* A run asked for after `runs`, done and drawn. */
async function settled(page, site, runs) {
  for (let i = 0; i < 200 && site.runs <= runs; i++) await page.waitForTimeout(50);
  assert.ok(site.runs > runs, "Python was asked");
  await page.waitForFunction(() => { const r = document.querySelector(".lab"); return !r.dataset.running && r.dataset.result === "ok"; }, null, { timeout: 20000 });
}
const da = (value, d) => value.toLocaleString("da-DK", { minimumFractionDigits: d, maximumFractionDigits: d });

describe("the page", { skip: !PYTHON && "no python3" }, () => {
  test("the examples at once, then live from the files in docs/, with lab.py's own numbers", async (t) => {
    await withPage(t, {}, async ({ page, site }) => {
      await live(page);
      // The engine wrote the files it fetched into Python, and the package's __init__.py itself (GitHub Pages
      // leaves out files beginning with "_").
      assert.ok(site.files.includes("/lab/engine/lab.py") && site.files.includes("/lab/engine/py/evp/__init__.py"), site.files.join(" "));
      assert.ok(!site.requests.some((r) => r.split("/").some((part) => part.startsWith("_") && !r.startsWith("__py/"))), "nothing beginning with _ asked for");
      assert.ok(!site.requests.some((r) => /mock|dev\.html/.test(r)), "never the stand-in engine");
      assert.equal(await page.locator(".lab-mock:visible").count(), 0);
      // A change: Python plans it, and the chip shows what lab.py said.
      const runs = site.runs;
      await page.locator('.lab-insp [data-k="soc"]').fill("70");
      await settled(page, site, runs);
      const { scenario, result } = site.last;
      assert.equal(scenario.cars[0].soc, 70);
      const chip = await page.locator(".lab-chip").first().innerText();
      assert.ok(chip.includes(da(result.tonight.a.kwh, 1)), chip);
      assert.ok(chip.includes(da(result.tonight.a.cost, 2)), chip);
      const totals = await page.locator(".lab-wplan footer b").allInnerTexts();
      assert.deepEqual(totals, [`${da(result.week.without.cost, 2)} kr`, `${da(result.week.with.cost, 2)} kr`]);
      assert.ok(!/NaN|undefined|null/.test(await page.locator("#lab-root").innerText()));
    });
  });

  test("while Python is coming: the examples work, a change waits calmly and is planned when it is there", async (t) => {
    await withPage(t, { bootMs: 2500 }, async ({ page, site }) => {
      assert.equal(await lab(page, () => document.querySelector(".lab").dataset.mode), "connecting");
      assert.match(await page.locator(".lab-banner").innerText(), /hentes i baggrunden/);
      await page.locator('.lab-insp [data-k="soc"]').fill("60");
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "waiting");
      assert.match(await page.locator(".lab-offline").innerText(), /regnes, så snart/);
      await live(page);
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "ok", null, { timeout: 20000 });
      assert.equal(site.last.scenario.cars[0].soc, 60);
      assert.match(await page.locator(".lab-banner").innerText(), /klar/);
    });
  });

  test("the CDN blocked: the examples, and a change says the calculator could not be had", async (t) => {
    await withPage(t, { live: false }, async ({ page, site }) => {
      await page.waitForFunction(() => document.querySelector(".lab").dataset.mode === "presets", null, { timeout: 20000 });
      assert.match(await page.locator(".lab-banner").innerText(), /kunne ikke hentes/);
      await page.locator(".lab-preset").nth(2).click();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "ok");
      await page.locator('.lab-insp [data-k="soc"]').fill("20");
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "offline");
      await page.locator(".lab-offline .lab-btn").click();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "ok");
      assert.equal(site.runs, 0);
    });
  });

  test("three cars, two chargers, a 16 A fuse and Insight: every number from lab.py, none missing", async (t) => {
    await withPage(t, {}, async ({ page, site }) => {
      await live(page);
      await page.locator('.lab-preset[data-preset="busy-household"]').click();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.result === "ok");
      let runs = site.runs;
      await page.locator(".lab-token-add-car").click();
      await settled(page, site, runs);
      runs = site.runs;
      await page.locator(".lab-token-house").click();
      await page.locator('[data-k="fuse-16"]').click();
      await settled(page, site, runs);
      const { scenario, result } = site.last;
      assert.equal(scenario.cars.length, 3);
      assert.equal(scenario.supply.fuse_a, 16);
      assert.equal(await page.locator(".lab-chip").count(), 3);
      assert.match(await page.locator(".lab-legend").innerText(), /16 A/);
      assert.match(await page.locator(".lab-legend").innerText(), new RegExp(da(result.peak_a, 1)));
      // the week: a row for each car in both plans, and the difference as lab.py has it
      assert.equal(await page.locator(".lab-wplan-with .lab-wrow:not(.lab-whead)").count(), 3);
      const diff = Math.abs(result.week.without.cost - result.week.with.cost);
      assert.ok((await page.locator(".lab-diff").innerText()).includes(da(diff, 2)));
      // a car taken out of its charger does not charge, and says so
      runs = site.runs;
      await page.locator(".lab-token-car").first().click();
      await page.locator('[data-k="plug-null"]').click();
      await settled(page, site, runs);
      assert.equal(site.last.result.tonight.a.kwh, 0);
      assert.match(await page.locator('.lab-chip[data-car="a"]').innerText(), /Ikke sat i/);
      assert.ok(!/NaN|undefined/.test(await page.locator("#lab-root").innerText()));
    });
  });

  test("the phone: the real panel with the scenario's state, in Danish time for a visitor in New York", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      await page.locator(".lab-phone").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => document.querySelector(".lab")?.dataset.app, null, { timeout: 30000 });
      const frame = page.frameLocator(".lab-frame");
      // 16:00 in Denmark is 10:00 in New York: the panel greets the afternoon, as the household's clock has it.
      await frame.locator("ev-planner-panel").getByText(/God eftermiddag/).first().waitFor({ timeout: 15000 });
      await frame.locator("ev-planner-panel").getByText(/Elroq/).first().waitFor({ timeout: 5000 });
      // The light page shows the light app; the dark theme switches it.
      assert.equal(await page.locator(".lab-phone").getAttribute("data-theme"), "light");
      await page.locator("#theme").click();
      await page.waitForFunction(() => document.querySelector(".lab-phone")?.dataset.theme === "dark");
    });
  });

  test("language and theme reach the Lab", async (t) => {
    await withPage(t, {}, async ({ page }) => {
      const bg = () => page.locator(".lab-insp").evaluate((e) => getComputedStyle(e).backgroundColor);
      const light = await bg();
      await page.locator('.seg [data-l="en"]').click();
      await page.waitForFunction(() => document.querySelector(".lab")?.getAttribute("lang") === "en");
      const text = await page.locator("#lab-root").innerText();
      assert.match(text, /Tonight/);
      assert.ok(!/I nat\b|Uden Insight/.test(text), "no Danish left");
      await page.locator("#theme").click();
      await page.waitForFunction((was) => getComputedStyle(document.querySelector(".lab-insp")).backgroundColor !== was, light);
      assert.notEqual(await bg(), light);
    });
  });

  test("a 360 px phone: no sideways scrolling anywhere on the page, light and dark", async (t) => {
    for (const theme of ["light", "dark"]) {
      await withPage(t, { size: { width: 360, height: 780 }, theme }, async ({ page }) => {
        await live(page);
        const wide = await page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok(wide <= 360, `${theme}: ${wide} px wide`);
      });
    }
  });
});
