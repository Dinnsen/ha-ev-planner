/* "Prøv det med jeres hjem" on the GitHub page (scripts/site/lab/ui): the calculator on its development page with the
   real engine (engine.js and the grid EV Planner's own planning code worked out ahead, scripts/site/lab/grid), in a
   real browser. The defaults give an answer at once; cars and chargers are found by searching (variants too); the
   week and tonight are always shown without and with Insight side by side; what Insight saves is told honestly, and
   a home where it costs more, or where a car runs short, is told so plainly; the phone gets the app's state with
   neutral names, without and with Insight; Danish and English; a 360 px phone one question at a time without
   sideways scrolling; reduced motion; and never an error in the console. */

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
  await page.goto(`${base}?theme=${dark ? "dark" : "light"}${lang === "en" ? "&lang=en" : ""}`);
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
/* The household the calculator shows: the grid's key. */
const keyOf = (page) => page.evaluate(() => window.lab.result.key);
/* A whole household at once, as a visitor would click it: {cars: [model id | null], chargers: n, …}. */
async function household(page, { cars, chargers = 1, ...rest }) {
  const seq = await seqOf(page);
  const before = await keyOf(page);
  await page.evaluate(({ cars, chargers, rest }) => {
    const L = window.lab;
    L.setup.cars = cars.map((id) => ({ item: id ? L.engine.cars.find((c) => c.id === id) : null }));
    L.setup.chargers = Array.from({ length: chargers }, () => ({ item: null }));
    L.set(rest);
  }, { cars, chargers, rest });
  const want = await page.evaluate(() => window.lab.engine.snap(window.lab.toSetup()).key);
  if (want !== before) await answered(page, seq);
  return page.evaluate(() => ({ key: window.lab.result.key, saving: window.lab.saving() }));
}
const setup = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.lab.toSetup())));
/* A grid point served the other way round: its week with Insight as without, and without as with. Since 2.5.2b44 (each
   car at its share of the fuse in the week plan) no home in the grid costs more with Insight, so the page's honest
   words for one that does are tried on a result made up like this. */
async function turnedRound(page, key) {
  const raw = JSON.parse(await readFile(join(ROOT, "scripts", "site", "lab", "grid", `${key}.json`), "utf8"));
  assert.ok(raw.saving.per_kwh > 0, `${key}: Insight is not cheaper here`);
  [raw.week.without, raw.week.with] = [raw.week.with, raw.week.without];
  for (const name of ["kr", "per_kwh", "pct", "end_kwh"]) raw.saving[name] = -raw.saving[name];
  await page.route(`**/grid/${key}.json`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(raw) }));
}
const options = (page) => page.locator(".lab-combo-list:not([hidden]) .lab-opt").allInnerTexts();
const tile = (page, focus) => page.locator(`[data-focus="${focus}"]`).locator("xpath=..");

describe("the calculator", { concurrency: 3 }, () => {
  test("the defaults give an answer at once: without and with Insight side by side, from the grid", async (t) => {
    await withPage(t, {}, async (page) => {
      const R = await page.evaluate(() => window.lab.result);
      // the real engine's answer for one ordinary car on an ordinary charger
      assert.equal(R.key, "1-1-25-m-normal-half-medium");
      assert.ok(!R.mock);
      assert.equal(await page.locator('[data-focus="car-0"]').inputValue(), "En typisk elbil");
      assert.equal(await page.locator('[data-focus="charger-0"]').inputValue(), "En almindelig lader");
      const without = page.locator(".lab-plan-without");
      const withI = page.locator(".lab-plan-with");
      const a = await without.boundingBox();
      const b = await withI.boundingBox();
      assert.ok(Math.abs(a.y - b.y) < 2 && b.x > a.x + a.width - 1, "the two plans side by side");
      assert.ok((await without.innerText()).includes(`${Math.round(R.week.without.cost)}\u00a0kr`));
      assert.ok((await withI.innerText()).includes(`${Math.round(R.week.with.cost)}\u00a0kr`));
      assert.match(await without.innerText(), /Strøm nok til alle ugens ture/);
      // the saving: the price per kWh compared, so the same power is counted both ways
      const F = await page.evaluate(() => window.lab.saving());
      assert.equal(F.state, "save");
      assert.equal(F.pct, Math.round((R.saving.per_kwh / R.week.without.avg_price) * 100));
      assert.ok(Math.abs(F.kr - R.saving.per_kwh * R.week.with.kwh) < 0.01);
      assert.match(await page.locator(".lab-save-h").innerText(), new RegExp(`Med Insight koster strømmen ${F.pct} % mindre`));
      assert.match(await page.locator(".lab-save").innerText(), new RegExp(`ca\\. ${Math.round(F.kr)}\u00a0kr mindre på en uge`));
      // the bill is lower partly because the battery ends the week lower: said, not hidden
      assert.ok(R.saving.end_kwh < -1);
      assert.match(await page.locator(".lab-save").innerText(), /Regningen er \d+\u00a0kr lavere\. En del af det er, at batteriet ender ugen med ca\. \d+ kWh mindre/);
      assert.ok(await page.locator(".lab-facts li").count() >= 2, "what Insight did");
      // the week: two rows of seven nights
      assert.equal(await page.locator(".lab-wrow-without .lab-wday").count(), 7);
      assert.equal(await page.locator(".lab-wrow-with .lab-wday").count(), 7);
      // tonight, without and with Insight, from the engine's tonight and tonight_with
      const cells = page.locator(".lab-tn-row:not(.lab-tn-head) .lab-tn-cell");
      assert.equal(await cells.count(), 2);
      assert.match(await cells.nth(0).innerText(), /^kl\. 01\.15–05\.00\n21 kWh · 12\u00a0kr\n80 % kl\. 7/);
      assert.match(await cells.nth(1).innerText(), /^kl\. 01\.00–04\.00\n21 kWh · 12\u00a0kr\n80 % kl\. 7/);
      // the night chart with the fuse, without Insight first
      assert.equal(await page.locator(".lab-night .lab-fuse").count(), 1);
      assert.match(await page.locator(".lab-fuse-t").textContent(), /Hovedsikring 25 A/);
      assert.equal(await page.locator(".lab-chart").getAttribute("data-plan"), "without");
      // no Insight switch, no "could not be fetched", no Python or stand-in engine
      const text = await page.locator("#lab-root").innerText();
      assert.doesNotMatch(text, /kunne ikke hentes|Pyodide|beregneren|Testtal/i);
      assert.equal(await page.locator('#lab-root [role="switch"], #lab-root input[type="checkbox"]').count(), 0);
      assert.ok(!requested.some((p) => /pyodide|mock|\.py$|engine\/py\//i.test(p)), requested.join(" "));
      assert.ok(requested.some((p) => p.endsWith("/grid/1-1-25-m-normal-half-medium.json")));
      // the rounding and the example prices, calmly, behind "?"
      await page.locator('[data-focus="how"]').click();
      assert.match(await page.locator(".lab-r-head + .lab-qa").innerText(), /Priserne er et eksempel/);
    });
  });

  test("honest: a home where Insight costs more says so, and why (a result turned round)", async (t) => {
    await withPage(t, {}, async (page) => {
      // two large cars, each on its own charger, on a 16 A fuse without a meter, driving a lot: its week turned round
      await turnedRound(page, "2-2-16-x-much-half-large");
      const big = await page.evaluate(() => window.lab.engine.cars.find((c) => c.capacity_kwh >= 78 && c.max_ac_kw >= 11 && c.phases === 3).id);
      const { key, saving } = await household(page, { cars: [big, big], chargers: 2, fuse_a: 16, meter: false, driving: "much" });
      assert.match(key, /^2-2-16-x-much-half-large$/);
      assert.equal(saving.state, "more");
      assert.ok(saving.kr <= -1 && saving.pct <= -1);
      const box = page.locator(".lab-save");
      assert.ok(await box.evaluate((n) => n.classList.contains("is-more")));
      assert.match(await page.locator(".lab-save-h").innerText(), new RegExp(`Her koster Insight ${-saving.pct} % mere`));
      const text = await box.innerText();
      assert.match(text, /Insight samler opladningen på færre nætter|Sådan bliver det i nogle hjem/);
      assert.match(text, /billigst at lade Insight være slået fra/);
      assert.doesNotMatch(text, /sparer|mindre pr\. kWh/);
      // no "saving" anywhere else either
      assert.doesNotMatch(await page.locator(".lab-sticky").innerText(), /billigere/);
    });
  });

  test("honest: a car that runs short on a trip with Insight is told plainly", async (t) => {
    await withPage(t, {}, async (page) => {
      // three cars at one charger, driving a lot
      const { key, saving } = await household(page, { cars: [null, null, null], chargers: 1, fuse_a: 25, driving: "much" });
      assert.equal(key, "3-1-25-m-much-half-medium");
      assert.deepEqual(saving.shortWith, ["b", "c"]);
      assert.deepEqual(saving.shortWithout, []);
      assert.match(await page.locator(".lab-plan-with .lab-trips").innerText(), /Bil 2 og Bil 3 manglede strøm til en tur/);
      assert.match(await page.locator(".lab-plan-without .lab-trips").innerText(), /Strøm nok til alle ugens ture/);
      assert.match(await page.locator(".lab-save-warn").innerText(), /med Insight manglede Bil 2 og Bil 3 strøm til en af ugens ture/);
      await page.locator('[data-focus="details"]').click();
      assert.match(await page.locator(".lab-table").innerText(), /Manglede strøm til en tur\s+Nej\s+Bil 2: \d+ kWh/);
    });
  });

  test("tonight with Insight: the chart shows either plan", async (t) => {
    await withPage(t, {}, async (page) => {
      await household(page, { cars: [null, null, null], chargers: 2 });
      const R = await page.evaluate(() => window.lab.result);
      assert.equal(R.key, "3-2-25-m-normal-half-medium");
      assert.equal(await page.locator(".lab-tn-row:not(.lab-tn-head)").count(), 3);
      // Bil 3 waits for a cheaper night with Insight, and the words say which
      assert.equal(R.tonight_with.c.kwh, 0);
      assert.match(await page.locator(".lab-tn-row:not(.lab-tn-head)").nth(2).locator(".lab-tn-with").innerText(), /Lader ikke i nat\nStrøm nok til i morgen\. Lader \w+ nat, hvor det er billigere\./);
      const areas = () => page.locator(".lab-night .lab-a-car").evaluateAll((ps) => ps.map((p) => p.getAttribute("d")).join("|"));
      const before = await areas();
      await page.locator('.lab-chart-seg [data-plan="with"]').click();
      assert.equal(await page.locator(".lab-chart").getAttribute("data-plan"), "with");
      assert.notEqual(await areas(), before);
      assert.equal(await page.locator('.lab-chart-seg [data-plan="with"]').getAttribute("aria-checked"), "true");
    });
  });

  test("cars are found by searching, with their variants", async (t) => {
    await withPage(t, {}, async (page) => {
      const input = page.locator('[data-focus="car-0"]');
      await input.click();
      assert.equal(await input.getAttribute("aria-expanded"), "true");
      await input.fill("model 3");
      let found = await options(page);
      for (const v of ["Long Range AWD", "Long Range RWD", "Performance", "RWD", "Standard Range Plus"]) assert.ok(found.some((x) => x.startsWith("Tesla Model 3") && x.includes(v)), `${v} in ${found}`);
      assert.ok(!found.some((x) => x.includes("Model Y")), "Model Y is not Model 3");
      await input.fill("MODEL 3 long range rwd");
      found = await options(page);
      assert.equal(found.length, 1);
      assert.match(found[0], /Tesla Model 3 Long Range RWD\s+75 kWh · 11 kW · 2024–/);
      const seq = await seqOf(page);
      await page.keyboard.press("Enter");
      assert.equal(await input.inputValue(), "Tesla Model 3 Long Range RWD");
      assert.equal(await input.getAttribute("aria-expanded"), "false");
      assert.equal((await setup(page)).cars[0].model, "tesla-model-3-long-range-rwd-2024");
      assert.match(await page.locator(".lab-combo-sub").first().innerText(), /75 kWh · 11 kW/);
      // a 75 kWh car is the grid's large car
      await answered(page, seq);
      assert.equal(await keyOf(page), "1-1-25-m-normal-half-large");
      // accents and case do not matter; "id4" finds ID.4; numbers find variants
      for (const [q, want] of [["skoda enyaq 85", /Škoda Enyaq 85/], ["ioniq", /Ioniq 5[\s\S]*Ioniq 6/], ["id4", /Volkswagen ID\.4/], ["model 3 performance", /Model 3 Performance/]]) {
        await input.fill(q);
        assert.match((await options(page)).join("\n"), want, q);
      }
      await input.fill("zzz");
      assert.match(await page.locator(".lab-combo-none").innerText(), /Ingen bil passer/);
      assert.deepEqual(await options(page), ["En typisk elbil\nca. 64 kWh · 11 kW, hvis I ikke kan finde jeres"]);
      await page.keyboard.press("Escape");
      assert.equal(await input.inputValue(), "Tesla Model 3 Long Range RWD");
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
      // three cars on one charger: three search fields, three cars in the picture and tonight
      let seq = await seqOf(page);
      await tile(page, "cars-3").click();
      await answered(page, seq);
      assert.equal(await keyOf(page), "3-1-25-m-normal-half-medium");
      assert.equal(await page.locator('[data-focus^="car-"]').count(), 3);
      assert.equal(await page.locator(".sc-car.is-on").count(), 3);
      assert.match(await page.locator(".lab-step[data-step=chargers] .lab-hint").innerText(), /Bilerne deler laderen/);
      assert.equal(await page.locator(".lab-wrow-without .lab-wday").first().locator(".lab-wbars i").count(), 3);
      assert.match(await page.locator(".lab-legend").innerText(), /Bil 1[\s\S]*Bil 2[\s\S]*Bil 3/);
      assert.equal(await page.locator(".lab-tn-row:not(.lab-tn-head)").count(), 3);
      seq = await seqOf(page);
      await tile(page, "chargers-2").click();
      await answered(page, seq);
      assert.equal(await keyOf(page), "3-2-25-m-normal-half-medium");
      assert.equal(await page.locator(".sc-charger.is-on").count(), 2);
      // the other questions reach the engine
      seq = await seqOf(page);
      await tile(page, "fuse-35").click();
      await answered(page, seq);
      assert.match(await page.locator(".lab-fuse-t").textContent(), /35 A/);
      seq = await seqOf(page);
      await tile(page, "meter-false").click();
      await answered(page, seq);
      seq = await seqOf(page);
      await tile(page, "driving-much").click();
      await answered(page, seq);
      seq = await seqOf(page);
      await tile(page, "soc-low").click();
      await answered(page, seq);
      assert.equal(await keyOf(page), "3-2-35-x-much-low-medium");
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

  test("the phone shows the app with the result's state and neutral names, without and with Insight", async (t) => {
    await withPage(t, {}, async (page) => {
      const seq = await seqOf(page);
      await tile(page, "cars-2").click();
      await answered(page, seq);
      await page.locator(".lab-app").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => /^futuristic:front:da$/.test(document.querySelector("#lab-root").dataset.app || ""), null, { timeout: 15000 });
      let state = await page.evaluate(() => window.lab.appState());
      assert.deepEqual(state.vehicles.map((v) => v.name), ["Bil 1", "Bil 2"]);
      assert.ok(state.chargers.every((c, i) => c.name === `Lader ${i + 1}`));
      const R = await page.evaluate(() => window.lab.result);
      assert.equal(state.vehicles[0].plan.cost, R.app.vehicles[0].plan.cost);
      // with Insight: the app's state with Insight's plan
      const sent = +(await page.evaluate(() => document.querySelector("#lab-root").dataset.appSent));
      await page.locator('[data-appplan="with"]').click();
      await page.waitForFunction((n) => +document.querySelector("#lab-root").dataset.appSent > n, sent);
      state = await page.evaluate(() => window.lab.appState());
      assert.equal(state.vehicles[0].plan.cost, R.app_with.vehicles[0].plan.cost);
      // the panel in the frame
      await page.frameLocator(".lab-frame").locator("ev-planner-panel").waitFor();
      await page.locator('[data-mode="simple"]').click();
      await page.waitForFunction(() => /^simple:cars:da$/.test(document.querySelector("#lab-root").dataset.app || ""), null, { timeout: 15000 });
    });
  });

  test("English, and back to Danish", async (t) => {
    await withPage(t, { lang: "en" }, async (page) => {
      assert.equal(await page.locator(".lab-plan-without .lab-plan-h").innerText(), "Without Insight");
      assert.match(await page.locator(".lab-plan-with .lab-plan-h").innerText(), /With Insight/);
      assert.match(await page.locator(".lab-save-h").innerText(), /With Insight, power costs \d+ % less/);
      assert.equal(await page.locator('[data-focus="car-0"]').inputValue(), "A typical electric car");
      assert.match(await page.locator(".lab-tn-row:not(.lab-tn-head) .lab-tn-car").first().innerText(), /^Car 1$/);
      assert.match(await page.locator(".lab-tn-cell").first().innerText(), /^01:15–05:00/);
      assert.match(await page.locator(".lab-step[data-step=driving]").innerText(), /about 45 km a day/);
      await page.locator('.bar [data-l="da"]').click();
      await page.waitForFunction(() => document.querySelector(".lab-plan-without .lab-plan-h")?.textContent === "Uden Insight");
      assert.match(await page.locator(".lab-tn-row:not(.lab-tn-head) .lab-tn-car").first().innerText(), /^Bil 1$/);
      await page.waitForFunction(() => !document.querySelector("#lab-root").dataset.running);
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
      // the plans stay side by side on the phone too, and so does tonight
      const a = await page.locator(".lab-plan-without").boundingBox();
      const b = await page.locator(".lab-plan-with").boundingBox();
      assert.ok(Math.abs(a.y - b.y) < 2 && b.x + b.width <= 360);
      const c0 = await page.locator(".lab-tn-cell").nth(0).boundingBox();
      const c1 = await page.locator(".lab-tn-cell").nth(1).boundingBox();
      assert.ok(Math.abs(c0.y - c1.y) < 2 && c1.x + c1.width <= 360);
      for (let i = 0; i < 4; i++) await page.locator('[data-focus="back"]').click();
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
      await page.keyboard.press("ArrowLeft");
      await page.waitForFunction(() => window.lab.result?.key === "1-1-16-m-normal-half-medium");
      assert.equal((await setup(page)).fuse_a, 16);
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
      assert.equal(await page.locator(".lab-table tbody tr").count(), 4);
    });
  });
});
