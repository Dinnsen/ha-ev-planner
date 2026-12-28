/* "Prøv det med jeres hjem" on the GitHub page (scripts/site/lab/ui): the calculator on its development page with the
   stand-in engine (mock-engine-v2.js, Engine API v2), in a real browser. The defaults give an answer at once; cars and
   chargers are found by searching (variants too); the week is always shown without and with Insight side by side,
   with the saving; the phone gets the app's state with neutral names; Danish and English; a 360 px phone one
   question at a time without sideways scrolling; reduced motion; and never an error in the console. */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, normalize, sep } from "node:path";
import { after, before, describe, test } from "node:test";

import { ROOT, keepPicture, launch } from "./lib/setup.mjs";

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".css": "text/css", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml" };
/* Only the calculator and the app's frontend are served, as on the page. */
const ALLOWED = [join(ROOT, "scripts", "site", "lab"), join(ROOT, "custom_components", "ev_household_planner", "frontend")];

let browser;
let server;
let base;
const requested = [];

before(async () => {
  browser = await launch();
  server = createServer(async (request, response) => {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    requested.push(path);
    const file = normalize(join(ROOT, path));
    if (!ALLOWED.some((dir) => file.startsWith(dir + sep))) {
      response.writeHead(404).end();
      return;
    }
    try {
      const body = await readFile(file);
      response.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream", "cache-control": "no-store" }).end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  base = `http://127.0.0.1:${server.address().port}/scripts/site/lab/ui/dev.html`;
});

after(async () => {
  await browser?.close();
  await new Promise((resolve) => server?.close(resolve));
});

const DESKTOP = { width: 1280, height: 900 };
const PHONE = { width: 360, height: 780 };

async function open({ size = DESKTOP, lang = "da", motion = false, dark = false } = {}) {
  const context = await browser.newContext({
    viewport: size, isMobile: size.width < 600, hasTouch: size.width < 600, colorScheme: dark ? "dark" : "light",
    reducedMotion: motion ? "no-preference" : "reduce", locale: lang === "da" ? "da-DK" : "en-GB",
  });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error" && !/favicon/.test(m.location()?.url || "")) errors.push(`console: ${m.text()} ${m.location()?.url || ""}`); });
  page.on("pageerror", (e) => errors.push(`uncaught: ${e.stack || e.message}`));
  // a request the closing page cuts off (the app's code, still coming) is not a failure
  page.on("requestfailed", (r) => { if (!/ERR_ABORTED/.test(r.failure()?.errorText || "")) errors.push(`failed: ${r.url()} ${r.failure()?.errorText}`); });
  await page.route("**/favicon.ico", (route) => route.fulfill({ status: 204, body: "" }));
  await page.goto(`${base}?mock&theme=${dark ? "dark" : "light"}${lang === "en" ? "&lang=en" : ""}`);
  await page.waitForFunction(() => document.querySelector("#lab-root")?.dataset.result === "ok");
  return { page, context, errors };
}

async function withPage(t, options, work) {
  const { page, context, errors } = await open(options);
  try {
    await work(page, errors);
    assert.deepEqual(errors, []);
  } catch (err) {
    await keepPicture(page, `site-lab ${t.name}`);
    throw err;
  } finally {
    await context.close();
  }
}

/* Waits for an answer to a choice made after `seq`. */
const seqOf = (page) => page.evaluate(() => window.lab.seq);
async function answered(page, seq) {
  await page.waitForFunction((s) => window.lab.seq > s && !document.querySelector("#lab-root").dataset.running, seq, { timeout: 5000 });
}
const setup = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.lab.toSetup())));
const options = (page) => page.locator(".lab-combo-list:not([hidden]) .lab-opt").allInnerTexts();
const tile = (page, focus) => page.locator(`[data-focus="${focus}"]`).locator("xpath=..");

describe("the calculator", { concurrency: 3 }, () => {
  test("the defaults give an answer at once: without and with Insight side by side", async (t) => {
    await withPage(t, {}, async (page) => {
      const R = await page.evaluate(() => window.lab.result);
      // a typical car on an ordinary charger: no model is picked for the visitor
      assert.equal(await page.locator('[data-focus="car-0"]').inputValue(), "En typisk elbil");
      assert.equal(await page.locator('[data-focus="charger-0"]').inputValue(), "En almindelig lader");
      const without = page.locator(".lab-plan-without");
      const withI = page.locator(".lab-plan-with");
      assert.ok(await without.isVisible());
      assert.ok(await withI.isVisible());
      const a = await without.boundingBox();
      const b = await withI.boundingBox();
      assert.ok(Math.abs(a.y - b.y) < 2 && b.x > a.x + a.width - 1, "the two plans side by side");
      assert.ok((await without.innerText()).includes(`${Math.round(R.week.without.cost)}\u00a0kr`));
      assert.ok((await withI.innerText()).includes(`${Math.round(R.week.with.cost)}\u00a0kr`));
      // the saving in kroner, and what Insight did differently
      const save = Math.round(R.week.without.cost - R.week.with.cost);
      assert.ok(save > 0);
      assert.match(await page.locator(".lab-save-h").innerText(), new RegExp(`sparer I ${save}\u00a0kr`));
      assert.ok(await page.locator(".lab-facts li").count() >= 2, "what Insight did");
      // the week: two rows of seven nights; tonight in words; the night chart with the fuse
      assert.equal(await page.locator(".lab-wrow-without .lab-wday").count(), 7);
      assert.equal(await page.locator(".lab-wrow-with .lab-wday").count(), 7);
      assert.match(await page.locator(".lab-sentences li").first().innerText(), /^Bil 1 (lader kl\. .+ og er klar kl\. |har strøm nok)/);
      assert.equal(await page.locator(".lab-night .lab-fuse").count(), 1);
      assert.match(await page.locator(".lab-fuse-t").textContent(), /Hovedsikring 25 A/);
      // no Insight switch, no "could not be fetched", no Python
      const text = await page.locator("#lab-root").innerText();
      assert.doesNotMatch(text, /kunne ikke hentes|Pyodide|beregneren/i);
      assert.equal(await page.locator('#lab-root [role="switch"], #lab-root input[type="checkbox"]').count(), 0);
      assert.ok(!requested.some((p) => /pyodide/i.test(p)));
      // the rounding, calmly, behind "?"
      await page.locator('[data-focus="how"]').click();
      assert.match(await page.locator(".lab-r-head + .lab-qa").innerText(), /Vi har regnet med en bil på ca\. \d+ kWh/);
    });
  });

  test("cars are found by searching, with their variants", async (t) => {
    await withPage(t, {}, async (page) => {
      const input = page.locator('[data-focus="car-0"]');
      await input.click();
      assert.equal(await input.getAttribute("aria-expanded"), "true");
      await input.fill("model 3");
      let found = await options(page);
      for (const v of ["Standard", "Long Range", "Performance"]) assert.ok(found.some((x) => x.startsWith("Tesla Model 3") && x.includes(v)), `${v} in ${found}`);
      assert.ok(!found.some((x) => x.includes("Model Y")), "Model Y is not Model 3");
      await input.fill("MODEL 3 long");
      found = await options(page);
      assert.equal(found.length, 1);
      assert.match(found[0], /Tesla Model 3 Long Range\s+75 kWh · 11 kW/);
      let seq = await seqOf(page);
      await page.keyboard.press("Enter");
      await answered(page, seq);
      assert.equal(await input.inputValue(), "Tesla Model 3 Long Range");
      assert.equal(await input.getAttribute("aria-expanded"), "false");
      assert.equal((await setup(page)).cars[0].model, "tesla-model-3-lr");
      assert.match(await page.locator(".lab-combo-sub").first().innerText(), /75 kWh · 11 kW/);
      // accents and case do not matter; "id4" finds ID.4; numbers find variants
      for (const [q, want] of [["skoda enyaq 85", /Škoda Enyaq 85/], ["ioniq", /Ioniq 5[\s\S]*Ioniq 6/], ["id4", /Volkswagen ID\.4/], ["model 3 standard", /Model 3 Standard/]]) {
        await input.fill(q);
        assert.match((await options(page)).join("\n"), want, q);
      }
      // the keyboard: down once and Enter picks the second; Escape keeps what was there
      await input.fill("ioniq");
      await page.keyboard.press("ArrowDown");
      await page.keyboard.press("Enter");
      assert.equal((await setup(page)).cars[0].model, "hyundai-ioniq5-84");
      assert.equal(await input.inputValue(), "Hyundai Ioniq 5 84 kWh");
      await input.click();
      await input.fill("zzz");
      assert.match(await page.locator(".lab-combo-none").innerText(), /Ingen bil passer/);
      assert.deepEqual(await options(page), ["En typisk elbil\nca. 64 kWh · 11 kW, hvis I ikke kan finde jeres"]);
      await page.keyboard.press("Escape");
      assert.equal(await input.inputValue(), "Hyundai Ioniq 5 84 kWh");
    });
  });

  test("chargers are found by searching; more cars and chargers", async (t) => {
    await withPage(t, {}, async (page) => {
      const input = page.locator('[data-focus="charger-0"]');
      await input.click();
      await input.fill("easee");
      const found = await options(page);
      assert.ok(found.length >= 2 && found.every((x) => x.startsWith("Easee")), String(found));
      await page.locator(".lab-combo-list:not([hidden]) .lab-opt").first().click();
      assert.equal((await setup(page)).chargers[0].model, "easee_home");
      assert.equal(await input.inputValue(), "Easee Home");
      let seq = await seqOf(page);
      // three cars on one charger: three search fields, three cars in the picture and in tonight's words
      seq = await seqOf(page);
      await tile(page, "cars-3").click();
      await answered(page, seq);
      assert.equal(await page.locator('[data-focus^="car-"]').count(), 3);
      assert.equal(await page.locator(".sc-car.is-on").count(), 3);
      assert.match(await page.locator(".lab-step[data-step=chargers] .lab-hint").innerText(), /Bilerne deler laderen/);
      assert.equal(await page.locator(".lab-wrow-without .lab-wday").first().locator(".lab-wbars i").count(), 3);
      assert.match(await page.locator(".lab-legend").innerText(), /Bil 1[\s\S]*Bil 2[\s\S]*Bil 3/);
      assert.equal(await page.locator(".lab-sentences li:not(.lab-sent-all)").count(), 3);
      seq = await seqOf(page);
      await tile(page, "chargers-2").click();
      await answered(page, seq);
      assert.equal(await page.locator('[data-focus^="charger-"]').count(), 2);
      assert.equal(await page.locator(".sc-charger.is-on").count(), 2);
      const s = await setup(page);
      assert.equal(s.cars.length, 3);
      assert.equal(s.chargers.length, 2);
      // the other questions reach the engine
      seq = await seqOf(page);
      await tile(page, "fuse-16").click();
      await answered(page, seq);
      assert.match(await page.locator(".lab-fuse-t").textContent(), /16 A/);
      await tile(page, "meter-false").click();
      await tile(page, "driving-much").click();
      seq = await seqOf(page);
      await tile(page, "soc-low").click();
      await answered(page, seq);
      const s2 = await setup(page);
      assert.deepEqual([s2.fuse_a, s2.meter, s2.driving, s2.soc], [16, false, "much", "low"]);
      // the days one by one
      await page.locator('[data-focus="perday"]').click();
      const sat = page.locator('[data-focus="day-sat"]');
      const before = await sat.getAttribute("aria-valuenow");
      await sat.focus();
      await page.keyboard.press("ArrowUp");
      assert.equal(+(await sat.getAttribute("aria-valuenow")), Math.min(4, +before + 1));
      await page.waitForFunction(() => !!window.lab.toSetup().week);
    });
  });

  test("the phone shows the app with the result's state and neutral names", async (t) => {
    await withPage(t, {}, async (page) => {
      await tile(page, "cars-2").click();
      await page.locator(".lab-app").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => /^futuristic:front:da$/.test(document.querySelector("#lab-root").dataset.app || ""), null, { timeout: 15000 });
      const state = await page.evaluate(() => window.lab.appState());
      assert.deepEqual(state.vehicles.map((v) => v.name), ["Bil 1", "Bil 2"]);
      assert.ok(state.chargers.every((c, i) => c.name === `Lader ${i + 1}`));
      // the panel in the frame shows the cars' names
      const frame = page.frameLocator(".lab-frame");
      await frame.locator("ev-planner-panel").waitFor();
      await page.locator('[data-mode="simple"]').click();
      await page.waitForFunction(() => /^simple:cars:da$/.test(document.querySelector("#lab-root").dataset.app || ""), null, { timeout: 15000 });
    });
  });

  test("English, and back to Danish", async (t) => {
    await withPage(t, { lang: "en" }, async (page) => {
      assert.equal(await page.locator(".lab-plan-without .lab-plan-h").innerText(), "Without Insight");
      assert.match(await page.locator(".lab-plan-with .lab-plan-h").innerText(), /With Insight/);
      assert.match(await page.locator(".lab-save-h").innerText(), /With Insight you save \d+\u00a0kr in a week/);
      assert.equal(await page.locator('[data-focus="car-0"]').inputValue(), "A typical electric car");
      assert.match(await page.locator(".lab-sentences li").first().innerText(), /^Car 1 /);
      await page.locator('.bar [data-l="da"]').click();
      await page.waitForFunction(() => document.querySelector(".lab-plan-without .lab-plan-h")?.textContent === "Uden Insight");
      assert.match(await page.locator(".lab-sentences li").first().innerText(), /^Bil 1 /);
    });
  });

  test("a 360 px phone: one question at a time, no sideways scrolling", async (t) => {
    await withPage(t, { size: PHONE }, async (page) => {
      const wide = () => page.evaluate(() => document.documentElement.scrollWidth);
      assert.equal(await wide(), 360);
      assert.equal(await page.locator(".lab-step:visible").count(), 1);
      assert.equal(await page.locator(".lab-step.is-on").getAttribute("data-step"), "cars");
      for (const name of ["chargers", "fuse", "meter", "driving", "soc"]) {
        await page.locator('[data-focus="next"]').click();
        assert.equal(await page.locator(".lab-step.is-on").getAttribute("data-step"), name);
        assert.equal(await page.locator(".lab-step:visible").count(), 1);
        assert.equal(await wide(), 360, name);
      }
      assert.match(await page.locator('[data-focus="next"]').innerText(), /Se resultatet/);
      await page.locator('[data-focus="back"]').click();
      assert.equal(await page.locator(".lab-step.is-on").getAttribute("data-step"), "driving");
      await page.locator('[data-focus="perday"]').click();
      assert.equal(await wide(), 360, "the days");
      // the plans stay side by side on the phone too
      const a = await page.locator(".lab-plan-without").boundingBox();
      const b = await page.locator(".lab-plan-with").boundingBox();
      assert.ok(Math.abs(a.y - b.y) < 2 && b.x + b.width <= 360);
      // the search list fits
      await page.locator(".lab-step.is-on .lab-combo-in").count();
      await page.locator('[data-focus="back"]').click();
      await page.locator('[data-focus="back"]').click();
      await page.locator('[data-focus="back"]').click();
      await page.locator('[data-focus="back"]').click();
      await page.locator('[data-focus="car-0"]').click();
      await page.locator('[data-focus="car-0"]').fill("e");
      const list = await page.locator(".lab-combo-list:not([hidden])").boundingBox();
      assert.ok(list.x >= 0 && list.x + list.width <= 360);
      const over = await page.evaluate(() => [...document.querySelectorAll("#lab-root *")].filter((n) => {
        const r = n.getBoundingClientRect();
        return r.width > 0 && r.right > 361 && !n.closest(".lab-frame");
      }).map((n) => `${n.tagName}.${n.getAttribute("class")} ${Math.round(n.getBoundingClientRect().right)}`));
      assert.deepEqual(over, []);
      assert.equal(await wide(), 360);
    });
  });

  test("reduced motion: nothing moves; otherwise the week grows in", async (t) => {
    await withPage(t, {}, async (page) => {
      assert.equal(await page.locator(".lab-wbars i").first().evaluate((n) => getComputedStyle(n).animationName), "none");
      assert.equal(await page.locator(".lab-reveal").count(), 0);
    });
    await withPage(t, { motion: true, dark: true }, async (page) => {
      assert.equal(await page.locator(".lab-wbars i").first().evaluate((n) => getComputedStyle(n).animationName), "lab-grow");
      // a new answer draws the night again
      const seq = await seqOf(page);
      await tile(page, "soc-low").click();
      await answered(page, seq);
      assert.equal(await page.locator(".lab-reveal").count(), 1);
      assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
    });
  });

  test("the keyboard: tiles with arrows, the night chart with arrows", async (t) => {
    await withPage(t, {}, async (page) => {
      await page.locator('[data-focus="fuse-25"]').focus();
      const seq = await seqOf(page);
      await page.keyboard.press("ArrowRight");
      await answered(page, seq);
      assert.equal((await setup(page)).fuse_a, 35);
      const chart = page.locator(".lab-night");
      await chart.focus();
      await page.keyboard.press("ArrowRight");
      await page.keyboard.press("ArrowRight");
      assert.ok(await page.locator(".lab-tip").isVisible());
      assert.match(await page.locator(".lab-tip").innerText(), /kl\. 16\.15[\s\S]*kr\/kWh[\s\S]*Huset/);
      // details behind a button
      assert.ok(await page.locator(".lab-details").isHidden());
      await page.locator('[data-focus="details"]').click();
      assert.ok(await page.locator(".lab-details").isVisible());
      assert.equal(await page.locator(".lab-table tbody tr").count(), 3);
    });
  });
});
