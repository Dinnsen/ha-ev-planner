/* The Lab on the GitHub page (scripts/site/lab/ui): built on its development page with the stand-in engine
   (mock-engine.js), in a real browser. Cars and chargers are added, removed and dragged; a preset runs; the week is
   compared without and with Insight; the phone gets the app's state; Danish and English; reduced motion; a 360 px
   phone without sideways scrolling; and never an error in the console. */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, normalize, sep } from "node:path";
import { after, before, describe, test } from "node:test";

import { ROOT, keepPicture, launch } from "./lib/setup.mjs";

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".css": "text/css", ".webp": "image/webp", ".png": "image/png" };
/* Only the Lab and the app's frontend are served, as on the page. */
const ALLOWED = [join(ROOT, "scripts", "site", "lab"), join(ROOT, "custom_components", "ev_household_planner", "frontend")];

let browser;
let server;
let base;

before(async () => {
  browser = await launch();
  server = createServer(async (request, response) => {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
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

async function open({ size = DESKTOP, lang = "da", motion = false, query = "mock", dark = false } = {}) {
  const context = await browser.newContext({
    viewport: size, isMobile: size.width < 600, hasTouch: size.width < 600, colorScheme: dark ? "dark" : "light",
    reducedMotion: motion ? "no-preference" : "reduce", locale: lang === "da" ? "da-DK" : "en-GB",
  });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
  page.on("pageerror", (e) => errors.push(`uncaught: ${e.stack || e.message}`));
  page.on("requestfailed", (r) => errors.push(`failed: ${r.url()}`));
  await page.goto(`${base}?${query}${lang === "en" ? "&lang=en" : ""}`);
  await page.waitForFunction(() => document.querySelector(".lab")?.dataset.result === "ok");
  return { page, context, errors };
}

const scenario = (page) => page.evaluate(() => JSON.parse(JSON.stringify(window.lab.scenario)));
/* Waits for a run that started after `seq`. */
async function ran(page, seq) {
  await page.waitForFunction((s) => window.lab.seq > s && !document.querySelector(".lab").dataset.running, seq, { timeout: 5000 });
}
const seqOf = (page) => page.evaluate(() => window.lab.seq);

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

describe("the Lab", { concurrency: 3 }, () => {
  test("mounts with the first example and shows its results", async (t) => {
    await withPage(t, {}, async (page) => {
      assert.equal(await page.locator(".lab-preset").count(), 4);
      assert.equal(await page.locator('.lab-preset[aria-pressed="true"]').count(), 1);
      assert.equal(await page.locator(".lab-token-car").count(), 2);
      assert.equal(await page.locator(".lab-token-ch").count(), 2);
      assert.equal(await page.locator(".lab-token-house").count(), 1);
      assert.equal(await page.locator(".lab-token-add-car").count(), 1);
      assert.equal(await page.locator(".lab-token-add-charger").count(), 0, "two chargers: no room for a third");
      assert.equal(await page.locator(".lab-chip").count(), 2);
      assert.equal(await page.locator(".lab-wplan").count(), 2);
      assert.ok(await page.locator(".lab-night-svg .nt-car").count() >= 2, "both cars in tonight's chart");
      assert.ok(await page.locator(".lab-night-svg .nt-fuse").count(), "the fuse line");
      assert.ok(await page.locator(".lab-mock").isVisible(), "a mock says so");
      // the chip's numbers are the Result's
      const r = await page.evaluate(() => window.lab.result.tonight.a);
      const chip = await page.locator('.lab-chip[data-car="a"]').innerText();
      assert.ok(chip.includes(r.kwh.toLocaleString("da-DK", { minimumFractionDigits: 1, maximumFractionDigits: 1 })), chip);
      assert.ok(chip.includes(r.cost.toLocaleString("da-DK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })), chip);
    });
  });

  test("adds and removes cars and chargers", async (t) => {
    await withPage(t, {}, async (page) => {
      let seq = await seqOf(page);
      await page.locator(".lab-token-add-car").click();
      await ran(page, seq);
      assert.equal(await page.locator(".lab-token-car:not(.is-leaving)").count(), 3);
      assert.equal(await page.locator(".lab-token-add-car").count(), 0, "three cars: no room for a fourth");
      assert.equal((await scenario(page)).cars.length, 3);
      assert.equal(await page.locator(".lab-chip").count(), 3);
      // the new car is selected; remove it from the inspector
      assert.equal(await page.locator(".lab-token-car.is-selected").getAttribute("data-key"), "car:c");
      seq = await seqOf(page);
      await page.locator(".lab-remove").click();
      await ran(page, seq);
      assert.equal((await scenario(page)).cars.length, 2);
      // a charger away: its car moves to the other one
      seq = await seqOf(page);
      await page.locator('[data-key="ch:c2"]').click();
      await page.locator(".lab-remove").click();
      await ran(page, seq);
      let sc = await scenario(page);
      assert.equal(sc.chargers.length, 1);
      assert.ok(sc.cars.every((c) => c.charger === "c1"), "cars on the remaining charger");
      assert.equal(await page.locator(".lab-token-add-charger").count(), 1);
      seq = await seqOf(page);
      await page.locator(".lab-token-add-charger").click();
      await ran(page, seq);
      sc = await scenario(page);
      assert.equal(sc.chargers.length, 2);
      // Delete on a focused car removes it
      seq = await seqOf(page);
      await page.locator('[data-key="car:b"]').focus();
      await page.keyboard.press("Delete");
      await ran(page, seq);
      assert.deepEqual((await scenario(page)).cars.map((c) => c.id), ["a"]);
      assert.equal(await page.locator(".lab-preset.is-changed").count(), 1, "the example is marked as changed");
    });
  });

  test("a car dragged to the other charger is plugged in there; a tap selects", async (t) => {
    await withPage(t, {}, async (page) => {
      const car = page.locator('[data-key="car:a"]');
      const box = await car.boundingBox();
      const target = await page.locator('[data-key="ch:c2"]').boundingBox();
      const seq = await seqOf(page);
      await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
      await page.mouse.down();
      await page.mouse.move(box.x + box.width / 2 + 20, box.y + box.height / 2 - 10, { steps: 3 });
      await page.mouse.move(target.x + target.width / 2, target.y + target.height + box.height / 2 + 10, { steps: 8 });
      assert.ok(await page.locator('[data-key="ch:c2"].is-hot').count(), "the charger lights up under the car");
      await page.mouse.up();
      await ran(page, seq);
      assert.equal((await scenario(page)).cars.find((c) => c.id === "a").charger, "c2");
      // the inspector's buttons do the same without dragging
      await page.locator('[data-key="car:b"]').click();
      assert.equal(await page.locator(".lab-insp .lab-name").inputValue(), "Epiq");
      const seq2 = await seqOf(page);
      await page.locator('.lab-insp [data-k="plug-null"]').click();
      await ran(page, seq2);
      assert.equal((await scenario(page)).cars.find((c) => c.id === "b").charger, null);
      assert.ok((await page.locator('.lab-chip[data-car="b"]').innerText()).includes("Ikke sat i"));
    });
  });

  test("an example runs, and a change marks it as changed", async (t) => {
    await withPage(t, {}, async (page) => {
      const seq = await seqOf(page);
      await page.locator('[data-preset="three-cars-two-chargers"]').click();
      await ran(page, seq);
      assert.equal(await page.locator('[data-preset="three-cars-two-chargers"]').getAttribute("aria-pressed"), "true");
      assert.equal(await page.locator(".lab-chip").count(), 3);
      assert.equal((await scenario(page)).prices, "spiky");
      assert.equal(await page.locator('.lab-price[aria-checked="true"]').getAttribute("data-profile"), "spiky");
      // a slider: the departure of the first car
      const seq2 = await seqOf(page);
      const dep = page.locator('.lab-insp [data-k="departure"]');
      await dep.focus();
      await page.keyboard.press("ArrowRight");
      await ran(page, seq2);
      assert.equal((await scenario(page)).cars[0].departure, "07:15");
      assert.ok(await page.locator('[data-preset="three-cars-two-chargers"].is-changed').count());
    });
  });

  test("the week without and with Insight, and the difference", async (t) => {
    await withPage(t, {}, async (page) => {
      const week = await page.evaluate(() => window.lab.result.week);
      const kr = (v) => `${v.toLocaleString("da-DK", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} kr`;
      assert.equal(await page.locator('.lab-wplan[data-plan="without"] footer b').innerText(), kr(week.without.cost));
      assert.equal(await page.locator('.lab-wplan[data-plan="with"] footer b').innerText(), kr(week.with.cost));
      const diff = await page.locator(".lab-diff").innerText();
      assert.ok(diff.includes(kr(Math.abs(week.without.cost - week.with.cost))), diff);
      assert.equal(await page.locator('.lab-wplan[data-plan="without"] .lab-wcell').count(), 2 * 7);
      // the chosen plan follows the Insight switch
      assert.ok(await page.locator('.lab-wplan[data-plan="with"].is-chosen').count());
      const seq = await seqOf(page);
      await page.locator(".lab-strip-ins input").uncheck({ force: true });
      await ran(page, seq);
      assert.ok(await page.locator('.lab-wplan[data-plan="without"].is-chosen').count());
      assert.equal((await scenario(page)).insight, false);
      // more km on Sunday changes the week
      const seq2 = await seqOf(page);
      await page.locator('.lab-insp [data-k="week-sun"]').fill("400");
      await ran(page, seq2);
      assert.equal((await scenario(page)).cars[0].week.sun, 400);
    });
  });

  test("the model picker finds a model by search and keyboard", async (t) => {
    await withPage(t, {}, async (page) => {
      const input = page.locator('.lab-insp [data-k="model"]');
      await input.click();
      await input.fill("tesla 3");
      const options = page.locator(".lab-listbox [role=option]");
      assert.equal(await options.count(), 1);
      const seq = await seqOf(page);
      await page.keyboard.press("Enter");
      await ran(page, seq);
      const car = (await scenario(page)).cars[0];
      assert.equal(car.model, "tesla-model-3-rwd");
      assert.equal(car.capacity_kwh, 57.5);
      assert.ok((await page.locator(".lab-insp .lab-spec").innerText()).includes("57,5 kWh"));
      // "skoda" finds Škoda
      await page.locator('.lab-insp [data-k="model"]').fill("skoda");
      assert.ok((await page.locator(".lab-listbox [role=option]").count()) >= 3);
      await page.keyboard.press("Escape");
      assert.equal(await page.locator(".lab-listbox").isVisible(), false);
    });
  });

  test("the fuse box: fuse, meter and guard", async (t) => {
    await withPage(t, {}, async (page) => {
      await page.locator('[data-key="house"]').click();
      const seq = await seqOf(page);
      await page.locator('.lab-insp [data-k="fuse-35"]').click();
      await ran(page, seq);
      assert.equal((await scenario(page)).supply.fuse_a, 35);
      assert.ok((await page.locator(".lab-night-svg .nt-fuselbl").textContent()).includes("35"));
      const seq2 = await seqOf(page);
      await page.locator('.lab-insp [data-k="meter"]').uncheck({ force: true });
      await ran(page, seq2);
      const sc = await scenario(page);
      assert.equal(sc.supply.meter, false);
      assert.equal(sc.supply.guard, false, "no guard without a meter");
      assert.ok(await page.locator('.lab-insp [data-k="guard"]').isDisabled());
      // the "?" opens and closes with Escape
      const q = page.locator(".lab-insp .lab-q").first();
      await q.click();
      assert.equal(await q.getAttribute("aria-expanded"), "true");
      await page.keyboard.press("Escape");
      assert.equal(await q.getAttribute("aria-expanded"), "false");
    });
  });

  test("the phone shows the real app with the scenario's state", async (t) => {
    await withPage(t, {}, async (page) => {
      await page.locator(".lab-app").scrollIntoViewIfNeeded();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.app === "futuristic:front:da", null, { timeout: 20000 });
      const frame = page.frameLocator(".lab-frame");
      const names = await page.frames().find((f) => f.url().includes("app.html")).evaluate(() => {
        const panel = document.querySelector("ev-planner-panel");
        return { state: panel?._state?.vehicles?.map((v) => v.name), lang: document.documentElement.lang };
      });
      assert.deepEqual(names.state, ["Elroq", "Epiq"]);
      assert.equal(names.lang, "da");
      void frame;
      await page.locator('.lab-app [data-mode="simple"]').click();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.app === "simple:cars:da", null, { timeout: 20000 });
      await page.locator('.lab-app [data-tab="home"]').click();
      await page.waitForFunction(() => document.querySelector(".lab").dataset.app === "simple:home:da", null, { timeout: 20000 });
      // a new run sends the new state
      const seq = await seqOf(page);
      await page.locator('[data-key="car:a"]').click();
      await page.locator(".lab-insp .lab-name").fill("Familiebil");
      await ran(page, seq);
      await page.waitForFunction(() => {
        const f = [...document.querySelectorAll(".lab-frame")][0];
        return f?.contentDocument?.querySelector("ev-planner-panel")?._state?.vehicles?.[0]?.name === "Familiebil";
      }, null, { timeout: 10000 });
    });
  });

  test("Danish and English follow the page", async (t) => {
    await withPage(t, {}, async (page) => {
      assert.ok((await page.locator(".lab").innerText()).includes("Uden Insight"));
      await page.locator('.bar button[data-l="en"]').click();
      await page.waitForFunction(() => document.querySelector(".lab").innerText.includes("Without Insight"));
      const text = await page.locator(".lab").innerText();
      for (const word of ["Tonight", "With Insight", "The fuse box", "Examples"]) assert.ok(text.includes(word) || text.includes(word.replace("The fuse box", "Departure")), word);
      assert.ok(!/Uden Insight|I nat\b/.test(text), "no Danish left");
      const week = await page.evaluate(() => window.lab.result.week.without.cost);
      assert.equal(await page.locator('.lab-wplan[data-plan="without"] footer b').innerText(), `${week.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} kr`);
      assert.ok(/\d\d:\d\d/.test(await page.locator(".lab-chip-when").first().innerText()), "times as 22:15 in English");
    });
  });

  test("reduced motion: nothing flows or tweens", async (t) => {
    await withPage(t, { motion: false }, async (page) => {
      assert.equal(await page.locator(".lab-cables .cb-flow").count(), 0);
      assert.equal(await page.locator(".lab-night-svg animateTransform").count(), 0);
      const d = await page.locator(".lab-token-car").first().evaluate((el) => getComputedStyle(el).transitionDuration);
      assert.ok(d.split(",").every((x) => parseFloat(x) === 0), d);
    });
    await withPage(t, { motion: true }, async (page) => {
      assert.ok(await page.locator(".lab-cables .cb-flow").count(), "current flows in the cables");
      assert.ok(await page.locator(".lab-night-svg animateTransform").count(), "and in the chart");
    });
  });

  test("a 360 px phone has no sideways scrolling, in Danish and English", async (t) => {
    for (const lang of ["da", "en"]) {
      await withPage(t, { size: PHONE, lang }, async (page) => {
        const wide = () => page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok((await wide()) <= 360, `scrollWidth ${await wide()}`);
        for (const key of ["car:a", "ch:c1", "house"]) {
          await page.locator(`[data-key="${key}"]`).click();
          assert.ok((await wide()) <= 360, `${key}: scrollWidth ${await wide()}`);
        }
        await page.locator(".lab-insp .lab-q").first().click();
        assert.ok((await wide()) <= 360, `tip open: scrollWidth ${await wide()}`);
        const tip = await page.locator(".lab-tip:not([hidden])").boundingBox();
        assert.ok(tip.x >= 0 && tip.x + tip.width <= 360, `the tip is on screen: ${JSON.stringify(tip)} ${lang}`);
        const tokens = await page.locator(".lab-token").evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.right]; }));
        assert.ok(tokens.every(([l, r]) => l >= 0 && r <= 360), JSON.stringify(tokens));
      });
    }
  });

  test("offline: a calm banner, the examples run, other setups ask for the internet", async (t) => {
    await withPage(t, { query: "mock=presets" }, async (page) => {
      assert.ok(await page.locator(".lab-banner").isVisible());
      assert.equal(await page.locator(".lab").getAttribute("data-mode"), "presets");
      const seq = await seqOf(page);
      await page.locator('.lab-insp [data-k="target"]').focus();
      await page.keyboard.press("ArrowLeft");
      await ran(page, seq);
      assert.equal(await page.locator(".lab").getAttribute("data-result"), "offline");
      assert.ok(await page.locator(".lab-offline").isVisible());
      const seq2 = await seqOf(page);
      await page.locator(".lab-offline .lab-btn").click();
      await ran(page, seq2);
      assert.equal(await page.locator(".lab").getAttribute("data-result"), "ok");
      assert.equal(await page.locator(".lab-offline").isVisible(), false);
    });
  });

  test("keyboard: tokens are buttons in the picture's order", async (t) => {
    await withPage(t, {}, async (page) => {
      const keys = await page.locator(".lab-token").evaluateAll((els) => els.map((e) => e.dataset.key));
      assert.deepEqual(keys, ["house", "ch:c1", "ch:c2", "car:a", "car:b", "add:car"]);
      await page.locator('[data-key="ch:c1"]').focus();
      await page.keyboard.press("Enter");
      assert.equal(await page.locator(".lab-insp").getAttribute("data-kind"), "charger");
      await page.locator('[data-key="car:b"]').focus();
      await page.keyboard.press(" ");
      assert.equal(await page.locator(".lab-insp").getAttribute("data-kind"), "car");
      assert.equal(await page.locator(".lab-insp .lab-name").inputValue(), "Epiq");
      // arrow keys move within the price profiles
      const seq = await seqOf(page);
      await page.locator('.lab-price[aria-checked="true"]').focus();
      await page.keyboard.press("ArrowRight");
      await ran(page, seq);
      assert.equal((await scenario(page)).prices, "spring-dk2");
      for (const label of await page.locator(".lab-token").evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")))) assert.ok(label && !/undefined|NaN/.test(label), label);
    });
  });
});
