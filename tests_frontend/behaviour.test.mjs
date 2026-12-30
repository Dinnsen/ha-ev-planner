/* What the panel does when it is used: the commands it sends to Home Assistant, the house
   that is drawn again when its look changes, and the CSV file of the history. */

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { after, before, test } from "node:test";

import { DESKTOP, PHONE, fixture, keepPicture, launch, openPage, serve } from "./lib/setup.mjs";

const DOMAIN = "ev_household_planner";
let browser;
let server;

before(async () => {
  browser = await launch();
  server = await serve();
});

after(async () => {
  await browser?.close();
  await server?.close();
});

/* The panel on a page with a fixture; `run` gets helpers that work inside the panel's shadow root.
   `known: true` is for a fault that is known: no picture of it is kept. */
async function withPanel(name, options, run) {
  const state = typeof name === "string" ? fixture(name) : name;
  const opened = await openPage(browser, server.url, { now: state.now, ...options });
  const { page, context, errors } = opened;
  const tools = {
    page,
    state,
    // A real click with the mouse (Playwright's selectors look inside shadow roots).
    // A tab not in the bar (2.5.0b52) is opened from Mere.
    tap: async (selector) => {
      const tab = selector.match(/\.tabs button\[data-tab="([a-z]+)"\]$/);
      if (tab && !(await page.locator(`ev-planner-panel ${selector}`).count())) {
        await page.locator('ev-planner-panel .tabs button[data-tab="more"]').first().click({ timeout: 5000 });
        return page.locator(`ev-planner-panel [data-prof="tab"][data-t="${tab[1]}"]`).first().click({ timeout: 5000 });
      }
      return page.locator(`ev-planner-panel ${selector}`).first().click({ timeout: 5000 });
    },
    // A tap as on an iPhone, where the focus stays where it was.
    touch: (selector) =>
      page.evaluate((s) => {
        const el = window.harness.panel.shadowRoot.querySelector(s);
        if (!el) throw new Error(`Nothing to tap at ${s}`);
        el.click();
      }, selector),
    read: (selector, attribute = null) =>
      page.evaluate(([s, a]) => {
        const el = window.harness.panel.shadowRoot.querySelector(s);
        return el ? (a ? el.getAttribute(a) : el.textContent.trim()) : null;
      }, [selector, attribute]),
    calls: (type) => page.evaluate((t) => window.harness.calls.filter((c) => c.type === t), `${DOMAIN}/${type}`),
    waitForCall: (type) => page.waitForFunction((t) => window.harness.calls.some((c) => c.type === t), `${DOMAIN}/${type}`, { timeout: 5000 }),
    push: (next) => page.evaluate((s) => window.harness.push(s), next),
  };
  try {
    // `before` runs on the page before the panel comes (the companion app's bridge, the address, the insets).
    if (options.before) await page.evaluate(options.before);
    await page.evaluate(([s, o]) => window.harness.mountPanel(s, o).then(() => null), [state, { lang: options.lang || "en", dark: !!options.dark, hass: options.hass || null, safe: !!options.safe }]);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".tabs button"));
    await run(tools);
    assert.deepEqual(errors, [], "nothing in the console");
    assert.deepEqual(await page.evaluate(() => window.harness.unknown), [], "every command had an answer");
  } catch (err) {
    if (!options.known) await keepPicture(page, `behaviour ${err.message.slice(0, 40)}`);
    throw err;
  } finally {
    await context.close();
  }
}

test("the panel follows EV Planner once, and stops when it leaves the page", async () => {
  await withPanel("two-cars", {}, async ({ page, calls }) => {
    // Home Assistant gives the panel `hass` first and puts it on the page after: one subscription, not two.
    assert.equal((await calls("subscribe")).length, 1);
    assert.equal(await page.evaluate(() => window.harness.listeners.size), 1);
    await page.evaluate(() => window.harness.panel.remove());
    await page.waitForFunction(() => window.harness.listeners.size === 0);
  });
});

test("a mode button stores the mode at once", async () => {
  await withPanel("two-cars", {}, async ({ tap, read, calls, waitForCall, state }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    const button = '.x-modes button[data-mode="pause"]';
    assert.equal(await read(button, "aria-pressed"), "false");
    await tap(button);
    await waitForCall("vehicle_set");
    assert.deepEqual(await calls("vehicle_set"), [
      { type: `${DOMAIN}/vehicle_set`, vehicle_id: "tesla_model_y", settings: { mode: "pause" }, entry_id: state.entry_id },
    ]);
    assert.equal(await read(button, "aria-pressed"), "true");
    assert.equal(await read('.x-modes button[data-mode="smart"]', "aria-pressed"), "false");
  });
});

test("the battery's handle moves the week plan's own target of the day, and says so", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  const day = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"][new Date(car.deadline).getDay()];
  car.settings = { ...car.settings, day_targets: { [day]: 100 } };
  car.day_target = 100;
  car.target = 100;
  car.car_limit = 80;
  car.target_steps = null;
  await withPanel(state, { size: PHONE }, async ({ tap, read, page, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    assert.match(await read(".target-label"), /(Week plan|Ugeplan)/);
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".handle.target").focus());
    await page.keyboard.press("ArrowLeft");
    await waitForCall("vehicle_set");
    const sent = (await calls("vehicle_set")).at(-1).settings;
    assert.equal(sent.target_soc, undefined, "the usual target is left alone");
    assert.ok(sent.day_targets[day] < 100, "the day's own target moves");
    // The car's own limit only read: the warning offers to follow it.
    assert.ok(await read('[data-act="target-to-limit"]'));
  });
});

test("the steps of the target move at once when another is chosen", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ tap, read, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-act="tile"][data-tile="battery"]');
    assert.equal(await read('.sheet [data-act="tstep"][aria-checked="true"]', "data-value"), "auto");
    for (const step of ["5", "1", "10"]) {
      await tap(`.sheet [data-act="tstep"][data-value="${step}"]`);
      assert.equal(await read('.sheet [data-act="tstep"][aria-checked="true"]', "data-value"), step);
    }
    await waitForCall("vehicle_set");
    assert.equal((await calls("vehicle_set")).at(-1).settings.target_step, "10");
  });
});

test("Holiday waits for its day home: the picker is not drawn away while the car's state comes in", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.climate = { entity: "climate.tesla", on: false, inside: 18, outside: 4 };
  await withPanel(state, { size: PHONE }, async ({ tap, read, page, push }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.evaluate(() => { const sel = window.harness.panel.shadowRoot.querySelector("[data-trip-select]"); sel.value = "holiday"; sel.dispatchEvent(new Event("change", { bubbles: true })); });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("[data-trip-date]"));
    await page.evaluate(() => { window.__date = window.harness.panel.shadowRoot.querySelector("[data-trip-date]"); window.__date.blur(); });
    // New temperatures from the car, the picker not in focus (as on a phone while it is open).
    for (const inside of [19, 20, 21]) {
      await push({ ...state, vehicles: state.vehicles.map((v) => (v.id === "tesla_model_y" ? { ...v, climate: { ...v.climate, inside } } : v)) });
      await page.waitForTimeout(150);
    }
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("[data-trip-date]") === window.__date), true);
  });
});

test("a picture has nothing on it, and tapping it opens where it is changed", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ tap, touch, read, page }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    // The car's photo (or a camera to add one) is a round button by its name in the top (2.5.0b62).
    const onPicture = await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-carphoto button").length);
    assert.equal(onPicture, 0, "only the button itself");
    await tap('.x-top .x-carphoto[data-act="photo-look"]');
    // Settings → Look over the car's page, with the car's picture and its buttons in it (2.5.0b75: the car's look is
    // gathered there; its page has no Look of its own any more).
    assert.ok(await read('.x-setlayer [data-photo="tesla_model_y"] [data-act="photo"]'), "the picture is changed in Look");
    assert.equal(await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('[data-act="tile"]')].some((b) => b.dataset.tile === "look" && b.closest(".car-page"))), false, "no Look on the car's page");

    await touch('.x-setlayer header [data-act="sheet-close"]');
    await touch('[data-act="back"]');
    assert.equal(await page.evaluate(() => window.harness.panel._carId), null, "back on Biler");
  });
});

test("the house shows a car only when it is known to be there", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page }) => {
    const here = (v) => page.evaluate((car) => window.harness.panel._carIsHere(car), v);
    const charger = { id: "garage", name: "Garage" };
    assert.equal(await here({ home: true, connected: false, charger }), true, "home, not plugged in");
    assert.equal(await here({ home: false, connected: true, charging: true, charger }), false, "charging on the road");
    // At another charger at home, or with a charger that does not answer: its own location says home (a tester, 2.5.0b57).
    assert.equal(await here({ home: true, connected: true, charging: true, elsewhere: true, charger }), true, "at another charger at home");
    assert.equal(await here({ home: null, connected: true, elsewhere: true, charger }), false, "at another charger, place not known");
    // Without a location: only when it is plugged in at a charger here that says a car is.
    assert.equal(await here({ home: null, connected: false, charger }), false);
    assert.equal(await here({ home: null, connected: true, charger }), true);
    assert.equal(await here({ home: null, connected: true, charger_unsure: true, charger }), false);
  });
});

test("with a preset as the next departure, the battery's handle sets that preset's target, and the week plan says it is off until then", async () => {
  const state = fixture("two-cars");
  const v = state.vehicles.find((car) => car.id === "tesla_model_y");
  v.trip = { kind: "midday", at: "2026-11-12T12:00:00+01:00", target: 80, day: null };
  v.deadline = "2026-11-12T12:00:00+01:00";
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    // The cars first on Biler, each row a button to its page (a tester, 2.5.0b57).
    // In the top's picture since 2.5.0b59; glass cards under the top since 2.5.0b62.
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-wrap > .x-artcars .x-artcar[data-id="tesla_model_y"]')));
    await tap('.x-artcars .x-artcar[data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-page.view-now .x-deps-body .x-wkstrip"));
    // The selector under Smart, Lad nu and Pause (2.5.0b59), and Afgange before the prices.
    const order = await page.evaluate(() => {
      const root = window.harness.panel.shadowRoot;
      const hero = [...root.querySelector(".x-modes").parentNode.children].map((el) => el.className);
      const side = [...root.querySelector(".x-side").children].map((el) => el.className);
      return { hero, side };
    });
    assert.equal(order.hero.findIndex((c) => c.includes("x-gobox")), order.hero.findIndex((c) => c.includes("x-modes")) + 1, JSON.stringify(order.hero));
    assert.ok(order.side.findIndex((c) => c.includes("x-deps")) < order.side.findIndex((c) => c.includes("x-price")), JSON.stringify(order.side));
    assert.match(await read(".x-paused"), /off until/);
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-wk.skip").length) >= 1, "the departures before it are off");
    const model = await page.evaluate(() => { const m = window.harness.panel._batteryModel(); return { limit: m.limit, trip: m.trip }; });
    assert.equal(model.limit, 80);
    assert.ok(model.trip, "the handle belongs to the preset");
    await page.evaluate(() => { const m = window.harness.panel._batteryModel(); m.set({ target_soc: 90 }); m.commit(); });
    await waitForCall("vehicle_trip");
    const sent = (await calls("vehicle_trip")).at(-1);
    assert.equal(sent.only_target, true);
    assert.equal(sent.target, 90);
    assert.deepEqual(await calls("vehicle_set"), [], "the car's own target is left alone");
  });
});

test("the handle goes below the battery: at 99 % a preset at 100 % can be set back to 80 % (a tester, 2.5.0b65)", async () => {
  const state = fixture("two-cars");
  const v = state.vehicles.find((car) => car.id === "tesla_model_y");
  Object.assign(v, { soc: 99, target_steps: [50, 100, 10] });
  v.trip = { kind: "morning", at: "2026-11-12T06:00:00+01:00", target: 100, day: null };
  v.deadline = "2026-11-12T06:00:00+01:00";
  await withPanel(state, { size: PHONE }, async ({ page, tap, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('.x-artcars .x-artcar[data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".handle.target"));
    assert.equal(await page.evaluate(() => window.harness.panel._batteryModel().limit), 100);
    const handle = page.locator("ev-planner-panel .handle.target").first();
    await handle.focus();
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("ArrowLeft");
    assert.equal(await page.evaluate(() => window.harness.panel._batteryModel().limit), 80, "two steps of 10 down, under the battery's 99 %");
    await page.evaluate(() => window.harness.panel._batteryModel().commit());
    await waitForCall("vehicle_trip");
    assert.equal((await calls("vehicle_trip")).at(-1).target, 80);
  });
});

test("the week's editor pops in once: a tap and new numbers keep it where it is, without popping in again (2.5.0b66)", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "en" }, async ({ page }) => {
    await page.evaluate(() => window.harness.panel._setTab("cars"));
    // Opened and looked at in one go: a redraw of the page a moment later (its clock, the wheel) may already have
    // taken the pop-in off again, which is right and made this test fail now and then.
    const first = await page.evaluate(() => {
      window.harness.panel.shadowRoot.querySelectorAll('[data-act="x-cell"]')[2].click();
      return window.harness.panel.shadowRoot.querySelector(".x-week .x-ed").classList.contains("x-pop-in");
    });
    const look = () => page.evaluate(() => { const ed = window.harness.panel.shadowRoot.querySelector(".x-week .x-ed"); ed._m = ed._m || Math.random(); return [ed._m, ed.classList.contains("x-pop-in"), Math.round(ed.getBoundingClientRect().top)]; });
    assert.equal(first, true, "it pops in when it is opened");
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-ed [data-act="x-mode"][data-value="fast"]').click());
    const fast = await look();
    for (let i = 0; i < 3; i++) await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-ed [data-act="x-step"][data-d="5"]').click());
    await page.evaluate(() => window.harness.push(structuredClone(window.harness.panel._state)));
    const after = await look();
    assert.deepEqual(after, [fast[0], false, fast[2]], "the same editor, in the same place, not popping in");
  });
});

test("a car at home whose charger does not answer is shown at home, and says so", async () => {
  const state = fixture("two-cars");
  const v = state.vehicles.find((car) => car.id === "tesla_model_y");
  Object.assign(v, { home: true, connected: true, elsewhere: false, charger_down: true });
  await withPanel(state, { size: PHONE }, async ({ page, tap, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    assert.match(await read('.x-artcars .x-artcar[data-id="tesla_model_y"] small'), /charger does not answer/);
    assert.match(await read(".x-issue"), /does not answer/);
    await tap('.x-artcars .x-artcar[data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-notes")?.textContent.includes("does not answer"));
  });
});

test("Classic: the pages as in 2.5.0b43, with what EV Planner does now, and back to Futuristic", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._setLayout("classic"));
    const tabs = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll("header.bar nav.tabs button")].map((b) => b.dataset.tab));
    assert.deepEqual(tabs, ["home", "cars", "guest", "history", "past"], "the old tabs, in the bar");
    assert.equal(await page.evaluate(() => window.harness.panel.hasAttribute("classic")), true);
    assert.equal(await page.evaluate(() => window.harness.panel.getAttribute("look")), "frisk", "Classic's own default look");
    for (const tab of ["home", "cars", "guest", "history", "past"]) {
      await tap(`header.bar nav.tabs button[data-tab="${tab}"]`);
      assert.equal(await page.evaluate(() => Boolean(window.harness.panel.shadowRoot.querySelector(".content .x-top"))), false, `${tab}: no newer top`);
    }
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".content .home-hero, .content .page")), "the old pages");
    // A car's page as before, with the newer departures (once only, Auto or Fast …) in its week plan.
    await tap('header.bar nav.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-page.view-now .dial-wrap .dial"));
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".car-page .panel.charging .battery")), "the old battery");
    await tap("details.week-more summary");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("details.week-more .x-deps-body .x-wkstrip"));
    // The same commands: a mode is stored as in Futuristic.
    await tap('.car-page [data-act="mode"][data-mode="pause"]');
    await waitForCall("vehicle_set");
    assert.equal((await calls("vehicle_set")).at(-1).settings.mode, "pause");
    // The quick menu is there too.
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".qfab").hidden), false);
    // Back to Futuristic from Classic's Look.
    await tap(".prof");
    await tap('[data-prof="look"]');
    await tap('[data-act="layout"][data-value="futuristic"]');
    await page.waitForFunction(() => !window.harness.panel.hasAttribute("classic") && window.harness.panel.shadowRoot.querySelector(".content .x-top"));
    assert.equal(await page.evaluate(() => window.harness.userData.ev_planner_layout), "futuristic");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('nav.tabs button[data-tab="more"]')), "the newer tabs");
  });
});

test("Classic: the week plan opened stays open when the page is drawn again (GitHub #53)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, push, state }) => {
    await page.evaluate(() => window.harness.panel._setLayout("classic"));
    await tap('header.bar nav.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("details.week-more"));
    await tap("details.week-more summary");
    await page.waitForFunction(() => window.harness.panel._openWeek === true);
    // A change stored, a new state, and the whole page drawn again: still open.
    await push({ ...state });
    await page.evaluate(() => window.harness.panel._render());
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("details.week-more")?.open), true);
    // Folded up by the person: it stays so.
    await tap("details.week-more summary");
    // The fold's "toggle" comes a moment after it shuts: waited for, as a person is slower than that.
    await page.waitForFunction(() => window.harness.panel._openWeek === false);
    await page.evaluate(() => window.harness.panel._render());
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("details.week-more")?.open), false);
  });
});

test("changing a rule shows the plan it would give, then stores it", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall, state }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-act="tile"][data-tile="price"]');
    const key = await read('.sheet .switch[data-act="toggle"]', "data-key");
    assert.ok(key, "the sheet has a switch");
    const before = (await read(`.switch[data-key="${key}"]`, "aria-checked")) === "true";
    assert.equal(before, Boolean(state.vehicles.find((v) => v.id === "tesla_model_y").settings[key]));
    await tap(`.switch[data-key="${key}"]`);
    // The switch moves at once; the preview is asked for shortly after, and the change is stored after that.
    assert.equal(await read(`.switch[data-key="${key}"]`, "aria-checked"), String(!before));
    assert.deepEqual(await calls("vehicle_set"), []);
    await waitForCall("vehicle_preview");
    await waitForCall("vehicle_set");
    const expected = { vehicle_id: "tesla_model_y", settings: { [key]: !before }, entry_id: state.entry_id };
    assert.deepEqual(await calls("vehicle_preview"), [{ type: `${DOMAIN}/vehicle_preview`, ...expected }]);
    assert.deepEqual(await calls("vehicle_set"), [{ type: `${DOMAIN}/vehicle_set`, ...expected }]);
    const order = await page.evaluate(() => window.harness.calls.map((c) => c.type.split("/")[1]));
    assert.ok(order.indexOf("vehicle_preview") < order.indexOf("vehicle_set"), "the preview comes before the change is stored");
  });
});

test("a new household is shown what to set up, until there is a car, a charger and prices", async () => {
  await withPanel("empty", {}, async ({ page, read, push, state }) => {
    const steps = () => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".setup-steps li")].map((li) => `${li.dataset.step}:${li.classList.contains("done")}`));
    assert.deepEqual(await steps(), ["prices:true", "car:false", "charger:false", "supply:false", "energy:false", "notify:true"]);
    assert.equal(await read(".setup-count"), "2 of 6");
    assert.equal(await read(".setup a.btn", "href"), "/config/integrations/integration/ev_household_planner");
    assert.equal(await read(".x-empty"), null, "the steps stand in for the empty page");

    // A car is added: the steps stay over the car until there is a charger too.
    const full = fixture("two-cars");
    await push({ ...state, vehicles: full.vehicles });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('.setup-steps li[data-step="car"].done'), null, { timeout: 5000 });
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-wheel-card .x-wheel-host")), "Drejeskiven is shown under the steps");
    await push({ ...state, vehicles: full.vehicles, chargers: full.chargers });
    await page.waitForFunction(() => !window.harness.panel.shadowRoot.querySelector(".setup"), null, { timeout: 5000 });
  });
});

test("a plan on the price forecast says so, and a button makes it from the known prices", async () => {
  await withPanel("two-cars", {}, async ({ page, tap, read, calls, waitForCall, push, state }) => {
    const car = state.vehicles.find((v) => v.plan);
    const note = '.car-notes .basis [data-act="known-prices"]';
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    assert.equal(await read(note), null);
    await push({ ...state, vehicles: state.vehicles.map((v) => (v.id === car.id ? { ...v, plan_forecast: true, plan_other_cost: v.plan.cost + 12.5 } : v)) });
    await page.waitForFunction((s) => window.harness.panel.shadowRoot.querySelector(s), note, { timeout: 5000 });
    assert.equal((await read(note)).replace(/\s/g, " "), "Use known prices+DKK 12.50");
    assert.equal(await read(".car-notes .basis span"), "Price forecast");
    await tap(note);
    await waitForCall("vehicle_set");
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { known_prices: true });
    // Planned from the known prices: the note says so, and the forecast can be used again.
    await push({ ...state, vehicles: state.vehicles.map((v) => (v.id === car.id ? { ...v, plan_forecast: false, settings: { ...v.settings, known_prices: true } } : v)) });
    const back = '.car-notes .basis [data-act="forecast-prices"]';
    await page.waitForFunction((s) => window.harness.panel.shadowRoot.querySelector(s), back, { timeout: 5000 });
    await tap(back);
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 2, null, { timeout: 5000 });
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { known_prices: false });
  });
});

test("each place has its own picture and its own house", async () => {
  await withPanel("two-chargers", {}, async ({ page, tap, touch, read, calls, waitForCall, push, state }) => {
    const scene = () => page.evaluate(() => window.harness.panel._scene?.el.querySelector("svg.cs-main")?.innerHTML || "");
    // The house is in Huset's top now (2.5.0b56): counted in the scene itself.
    const count = (selector) => page.evaluate((s) => window.harness.panel._scene?.el.querySelectorAll(s.replace(".cscene ", "")).length ?? 0, selector);
    await tap('.tabs button[data-tab="home"]');
    // The home is shown first: its two chargers, and not the summer house's.
    assert.equal(await read('[data-act="place"][data-id="home"]', "aria-pressed"), "true");
    assert.equal(await count(".cscene .cs-charger"), 2);
    const home = await scene();

    await tap('[data-act="place"][data-id="summer"]');
    await page.waitForFunction((was) => window.harness.panel._scene?.el.querySelector("svg.cs-main")?.innerHTML !== was, home, { timeout: 5000 });
    assert.equal(await read('[data-act="place"][data-id="summer"]', "aria-pressed"), "true");
    assert.equal(await count(".cscene .cs-charger"), 1, "the summer house has its one charger");
    assert.equal(await count(".cscene .cs-car"), 0, "and no car is there");
    const cabin = await scene();

    // Each place's house is chosen by itself: the summer house starts as the wooden one.
    // Each place's house is chosen under Look (2.5.0b64: Settings → Places had it too).
    await tap(".prof");
    await tap('[data-prof="look"]');
    assert.equal(await read('[data-act="house-look"][data-site="home"][data-house="classic"]', "aria-pressed"), "true");
    assert.equal(await read('[data-act="house-look"][data-site="summer"][data-house="cabin"]', "aria-pressed"), "true");
    await touch('[data-act="house-look"][data-site="summer"][data-house="funkis"]');
    await waitForCall("settings");
    assert.deepEqual(await calls("settings"), [{ type: `${DOMAIN}/settings`, settings: { houses: { summer: "funkis" } }, entry_id: state.entry_id }]);

    await push({ ...state, settings: { ...state.settings, houses: { summer: "funkis" } } });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="house-look"][data-site="summer"][data-house="funkis"]')?.getAttribute("aria-pressed") === "true", null, { timeout: 5000 });
    assert.equal(await read('[data-act="house-look"][data-site="home"][data-house="classic"]', "aria-pressed"), "true", "the home keeps its house");
    await tap('[data-act="sheet-close"][data-f]');
    await tap('.tabs button[data-tab="home"]');
    // The place that was looked at is still the one shown.
    assert.equal(await read('[data-act="place"][data-id="summer"]', "aria-pressed"), "true");
    assert.notEqual(await scene(), cabin, "the summer house is drawn as the new house");
  });
});

test("the house's look is stored, and the house is drawn again when it changes", async () => {
  await withPanel("shared-supply", {}, async ({ page, tap, touch, read, calls, waitForCall, push, state }) => {
    const scene = () => page.evaluate(() => window.harness.panel._scene?.el.querySelector("svg.cs-main")?.innerHTML || "");
    await tap('.tabs button[data-tab="home"]');
    const classic = await scene();
    assert.ok(classic.includes("cs-wire"), "the classic house is drawn");

    // Each place's house is chosen under Look (2.5.0b64: Settings → Places had it too).
    await tap(".prof");
    await tap('[data-prof="look"]');
    assert.equal(await read('[data-act="house-look"][data-house="classic"]', "aria-pressed"), "true");
    // The focus is on the sheet's "Done" button and stays there: the choice must show all the same.
    await touch('[data-act="house-look"][data-house="angle"]');
    await waitForCall("settings");
    assert.deepEqual(await calls("settings"), [{ type: `${DOMAIN}/settings`, settings: { house: "angle" }, entry_id: state.entry_id }]);

    // Home Assistant stores it and sends the new state.
    await push({ ...state, settings: { ...state.settings, house: "angle" } });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="house-look"][data-house="angle"]')?.getAttribute("aria-pressed") === "true", null, { timeout: 5000 });
    await tap('[data-act="sheet-close"][data-f]');
    await tap('.tabs button[data-tab="home"]');
    const angle = await scene();
    assert.ok(angle.includes("cs-wire"), "the angle house is drawn");
    assert.notEqual(angle, classic, "the picture changed");

    // And back, while the Home tab is open: Home Assistant sends only what changed.
    await page.evaluate((settings) => window.harness.patch({ patch: { now: window.harness.state.now, settings } }), { ...state.settings, house: "classic" });
    await page.waitForFunction((was) => window.harness.panel._scene?.el.querySelector("svg.cs-main")?.innerHTML !== was, angle, { timeout: 5000 });
    assert.equal(await scene(), classic, "the classic house is back");
  });
});

/* Click "Export CSV" and read the file the browser was given: {name, bytes, text}. */
async function exported({ page, tap }) {
  const [download] = await Promise.all([page.waitForEvent("download"), tap('[data-act="hist-export"]')]);
  const bytes = await readFile(await download.path());
  return { name: download.suggestedFilename(), bytes, text: bytes.toString("utf8") };
}

test("the history as CSV: what the view shows, for Excel in English", async () => {
  await withPanel("two-cars", {}, async (tools) => {
    await tools.tap('.tabs button[data-tab="past"]');
    assert.equal(await tools.read('[data-act="hist-export"]'), "Export CSV");
    const file = await exported(tools);
    assert.equal(file.name, "ev-planner-2026-11-01-2026-11-30.csv");
    assert.deepEqual([...file.bytes.subarray(0, 3)], [0xef, 0xbb, 0xbf], "UTF-8 with a byte order mark");
    assert.deepEqual(file.text.slice(1).split("\r\n"), [
      "Start,End,Car or guest,Charger,kWh,Cost,Currency,Charge level at start (%),Charge level at end (%),Of which from the sun (kWh),Measured by",
      "2026-11-09 02:00,2026-11-09 03:50,Renault Zoe,Garage,19.80,22.40,DKK,44,80,0.00,Charge level",
      "2026-11-08 01:00,2026-11-08 04:05,Tesla Model Y,Garage,34.10,41.27,DKK,38,80,0.00,Power reading",
      "2026-11-07 19:20,2026-11-07 22:10,Guest: Kia e-Niro CX48213,Garage,31.20,61.40,DKK,35,,,",
      "2026-11-05 23:30,2026-11-06 03:30,Tesla Model Y,Garage,43.60,58.90,DKK,26,80,0.00,Power reading",
      "2026-11-04 13:10,2026-11-04 15:15,Renault Zoe,Garage,21.10,24.75,DKK,39,78,6.30,Time and charging power",
      "2026-11-02 02:15,2026-11-02 04:00,Tesla Model Y,Garage,18.60,21.67,DKK,57,80,0.00,Power reading",
      "",
    ]);
    // The rows are the charges in the list on the page (by price, all of them in one list).
    await tools.tap('[data-act="hist-sort"][data-value="price"]');
    assert.equal(await tools.page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".hist-body .lg-r").length), 6);

    // Another scope and period: one car, last month.
    await tools.tap('[data-act="hist-scope"][data-value="car:renault_zoe"]');
    await tools.tap('[data-act="hist-move"][data-step="-1"]');
    const october = await exported(tools);
    assert.equal(october.name, "ev-planner-2026-10-01-2026-10-31.csv");
    assert.deepEqual(october.text.slice(1).split("\r\n").slice(1), [
      "2026-10-30 01:00,2026-10-30 03:10,Renault Zoe,Garage,23.40,39.10,DKK,36,80,0.00,Power reading",
      "2026-10-22 02:30,2026-10-22 04:05,Renault Zoe,Garage,17.20,28.80,DKK,48,80,0.00,Power reading",
      "2026-10-15 00:30,2026-10-15 02:50,Renault Zoe,Garage,25.30,43.90,DKK,33,80,0.00,Power reading",
      "",
    ]);

    // A period without charges has nothing to export.
    await tools.tap('[data-act="hist-period"][data-value="day"]');
    assert.equal(await tools.read('[data-act="hist-export"]'), null);
  });
});

test("History: the month's receipt, the charges in weeks, sorting and a charge away's receipt (2.5.2b13)", async () => {
  const state = fixture("two-cars");
  const [zoe, tesla] = state.vehicles;
  zoe.history[0].mean_cost = 30; // 22,40 kr. at the plan's hours, 30 kr. at the day's mean price
  tesla.history.unshift(
    { id: "away", start: "2026-11-09T14:10:00+01:00", end: "2026-11-09T14:52:00+01:00", energy: 32, cost: 189, kind: "paid", place: "Clever Kolding", elsewhere: true, start_soc: 27, end_soc: 70 },
    { id: "open", start: "2026-11-03T17:20:00+01:00", end: "2026-11-03T17:58:00+01:00", energy: 24.5, cost: null, kind: null, place: "Ionity Fredericia", elsewhere: true, start_soc: 31, end_soc: 76 },
  );
  await withPanel(state, { lang: "da" }, async ({ page, tap, read, calls }) => {
    const all = (selector, f) => page.evaluate(([s, f]) => [...window.harness.panel.shadowRoot.querySelectorAll(s)].map((el) => new Function("el", `return ${f}`)(el)), [selector, f]);
    await tap('.tabs button[data-tab="past"]');
    // The receipt: the charges at the day's mean price against what they cost.
    assert.equal(await read(".rc-hero .rc-big"), "7,60kr.");
    assert.equal(await read(".rc-hero .rc-burst b"), "−25 %");
    // The charges in weeks, the newest open, its sum; the older folded.
    assert.deepEqual(await all(".lg-wh", "[el.querySelector('b').textContent, el.getAttribute('aria-expanded')]"), [["Uge 469. nov. · 2 ladninger", "true"], ["Uge 452.–8. nov. · 6 ladninger", "false"]]);
    assert.equal((await read(".lg-week .sum")).replace(/\s/g, " "), "211,40 kr.51,8 kWh");
    await tap('[data-act="hist-group"][data-value="w45"]');
    assert.equal((await all(".lg-r", "el.dataset.id")).length, 8);
    // The one away without a price waits on top: its amount, and Kontér.
    assert.equal(await read(".lg-wait .rc-row strong"), "Ionity Fredericia");
    await tap('[data-act="out-kind"][data-wait="1"][data-value="sub"]');
    await page.locator("ev-planner-panel #out-amount-wait").fill("99");
    await tap('[data-act="out-save"][data-wait="1"]');
    const { vehicle_id, history_id, cost, kind } = (await calls("outside_price")).at(-1);
    assert.deepEqual({ vehicle_id, history_id, cost, kind }, { vehicle_id: "tesla_model_y", history_id: "open", cost: 99, kind: "sub" });
    // By price: one list, the dearest first; a charge away opens into its receipt.
    await tap('[data-act="hist-sort"][data-value="price"]');
    assert.equal((await all(".lg-r", "el.dataset.id"))[0], "away");
    await tap('[data-act="hist-row"][data-id="away"]');
    assert.equal((await read(".lg-rc .rc-tot b")).replace(/\s/g, " "), "189,00 kr.");
    assert.match(await read(".lg-rc .rc-foot"), /^Hjemme havde det kostet ca\. /);
    // Only away: the filter.
    await tap('[data-act="hist-filter"][data-value="out"]');
    assert.deepEqual(await all(".lg-r", "el.dataset.id"), ["away", "open"]);
  });
});

test("the history as CSV in Danish: semicolons and decimal commas", async () => {
  await withPanel("two-cars", { lang: "da" }, async (tools) => {
    await tools.tap('.tabs button[data-tab="past"]');
    assert.equal(await tools.read('[data-act="hist-export"]'), "Eksportér CSV");
    const lines = (await exported(tools)).text.slice(1).split("\r\n");
    assert.equal(lines[0], "Start;Slut;Bil eller gæst;Lader;kWh;Pris;Valuta;Ladeniveau ved start (%);Ladeniveau ved slut (%);Heraf fra solen (kWh);Målt med");
    assert.equal(lines[1], "2026-11-09 02:00;2026-11-09 03:50;Renault Zoe;Garage;19,80;22,40;DKK;44;80;0,00;Ladeniveau");
    assert.equal(lines[3], "2026-11-07 19:20;2026-11-07 22:10;Gæst: Kia e-Niro CX48213;Garage;31,20;61,40;DKK;35;;;");
    assert.equal(lines.length, 8);
  });
});

test("the CSV keeps names with commas, quotes and formulas in one harmless cell", async () => {
  const state = fixture("two-cars");
  state.vehicles[0].name = '=2+3, "Zoe"';
  state.vehicles[0].history[0].cost = -1.5;
  await withPanel(state, {}, async (tools) => {
    await tools.tap('.tabs button[data-tab="past"]');
    const lines = (await exported(tools)).text.slice(1).split("\r\n");
    // A name is text, also when it looks like a formula; a negative cost stays a number.
    assert.equal(lines[1], '2026-11-09 02:00,2026-11-09 03:50,"\'=2+3, ""Zoe""",Garage,19.80,-1.50,DKK,44,80,0.00,Charge level');
  });
});

test("tonight's cars on a phone: a name that is too long ends in an ellipsis", async () => {
  await withPanel("shared-supply", { size: PHONE }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    const names = await page.evaluate(() =>
      [...window.harness.panel.shadowRoot.querySelectorAll(".x-tn-name b")].map((el) => ({
        name: el.textContent,
        ellipsis: getComputedStyle(el).textOverflow === "ellipsis" && getComputedStyle(el).overflowX === "hidden",
        inside: el.getBoundingClientRect().right <= el.parentElement.getBoundingClientRect().right + 0.5,
      })),
    );
    assert.deepEqual(names.map((n) => n.name), ["Renault Zoe", "Tesla Model Y"]);
    for (const n of names) assert.ok(n.ellipsis && n.inside, `${n.name} is shortened with "…" when it does not fit`);
  });
});

test("the Home tab's numbers fit in their chips", async () => {
  await withPanel("shared-supply", { size: DESKTOP, known: true }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="home"]');
    const spills = await page.evaluate(() =>
      [...window.harness.panel.shadowRoot.querySelectorAll(".now-chip")]
        .filter((el) => el.scrollWidth > el.clientWidth + 1)
        .map((el) => `${el.textContent.trim()}: ${el.scrollWidth}px of text in ${el.clientWidth}px`),
    );
    assert.deepEqual(spills, []);
  });
});

test("a change to one car leaves the rest of the state as it was", async () => {
  await withPanel("shared-supply", { known: true }, async ({ page, state }) => {
    const car = state.vehicles[0];
    await page.evaluate((changed) => window.harness.patch({ patch: {}, items: { vehicles: { [changed.id]: changed } } }), { ...car, name: "Changed" });
    const seen = await page.evaluate(() => {
      const s = window.harness.panel._state;
      return { names: s.vehicles.map((v) => v.name), chargers: s.chargers.length, prices: s.prices.length };
    });
    assert.equal(seen.names[0], "Changed");
    assert.deepEqual(seen.names.slice(1), state.vehicles.slice(1).map((v) => v.name));
    assert.equal(seen.chargers, state.chargers.length);
    assert.equal(seen.prices, state.prices.length);
    assert.deepEqual((await page.evaluate(() => window.harness.calls)).filter((c) => c.type.endsWith("/subscribe")).at(-1).changes, true);
  });
});

test("the grid's label shows an arrow and the power, and the words when it is tapped", async () => {
  await withPanel("shared-supply", { known: true }, async ({ page }) => {
    await page.locator('ev-planner-panel .tabs button[data-tab="home"]').click();
    const grid = page.locator('ev-planner-panel .cs-label[data-key="grid"]');
    await grid.waitFor();
    assert.equal(await grid.getAttribute("data-dir"), "in");
    assert.equal(await grid.locator(".cs-dir").count(), 1);
    assert.doesNotMatch(await grid.locator(".cs-v").innerText(), /buying/);
    await grid.click();
    const open = page.locator('ev-planner-panel .cs-label[data-key="grid"]');
    assert.match(await open.locator(".cs-v").innerText(), /buying/);
    assert.equal(await open.getAttribute("aria-expanded"), "true");
    // A car shows its level; the plan comes with a tap.
    const car = page.locator('ev-planner-panel .cs-label[data-key="car0"]');
    assert.match(await car.locator(".cs-v").innerText(), /^\d+\s?%$/);
  });
});

test("the clock's charging window is drawn in full when it sweeps in", async () => {
  await withPanel("two-cars", { size: PHONE, motion: true }, async ({ page, tap, state }) => {
    const car = state.vehicles.find((v) => v.plan?.segments?.length);
    // The round dial is Classic's car page now (2.5.0b88: the newer page has the Forside clock).
    await page.evaluate(() => window.harness.panel._setLayout("classic"));
    await tap('header.bar nav.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".dial .window.sweep"));
    const drawn = await page.evaluate(async () => {
      const windows = [...window.harness.panel.shadowRoot.querySelectorAll(".dial .window.sweep")];
      await Promise.all(windows.flatMap((w) => w.getAnimations().map((a) => a.finished)));
      return windows.map((w) => getComputedStyle(w).strokeDashoffset);
    });
    assert.ok(drawn.length > 0, "the window sweeps in");
    for (const offset of drawn) assert.equal(parseFloat(offset), 0, "and stays drawn when the sweep is over");
  });
});

test("each animation has a name of its own", async () => {
  const source = await readFile(new URL("../custom_components/ev_household_planner/frontend/ev-planner-panel.js", import.meta.url), "utf8");
  const seen = new Map();
  for (const [, name, body] of source.matchAll(/@keyframes ([\w-]+) (\{.*\})/g)) {
    // The same animation written twice does no harm; two different ones with one name do: the last wins.
    if (seen.has(name)) assert.equal(body, seen.get(name), `two different animations are called ${name}`);
    seen.set(name, body);
  }
  assert.ok(seen.size > 5);
});

test("a command that is tried again by itself is shown quietly, and as a problem when it keeps failing", async () => {
  await withPanel("two-cars", { size: PHONE, known: true }, async ({ page, tap, state }) => {
    const car = state.vehicles[0];
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    const show = (changes) => page.evaluate((changed) => window.harness.patch({ patch: {}, items: { vehicles: { [changed.id]: changed } } }), { ...car, ...changes });
    const seen = () => page.evaluate(() => {
      const root = window.harness.panel.shadowRoot;
      const card = root.querySelector(".car-notes");
      return {
        badge: root.querySelector('.tabs button[data-tab="cars"] em')?.textContent || null,
        notes: [...card.querySelectorAll(".note-line")].map((n) => [n.classList.contains("info") ? "info" : "bad", n.textContent.trim()]),
      };
    });
    await show({ control_error: "vehicle is offline", control_retry: "2026-01-14T21:24:00+01:00", problem: false });
    let now = await seen();
    assert.equal(now.badge, null, "no problem on the tab");
    assert.deepEqual(now.notes, [["info", "The command did not get through. Trying again at 21:24."]]);
    await show({ control_error: "vehicle is offline", control_retry: null, problem: false });
    now = await seen();
    assert.equal(now.badge, "1", "a problem once it keeps failing");
    assert.deepEqual(now.notes, [["bad", "Could not control charging: vehicle is offline"]]);
    await show({ control_error: null, control_retry: null, problem: false });
    now = await seen();
    assert.equal(now.badge, null);
    assert.deepEqual(now.notes, []);
  });
});

test("a charger with an unknown car asks which car it is, and stores the answer", async () => {
  await withPanel("two-chargers", { size: PHONE }, async ({ page, tap, calls, waitForCall, state }) => {
    await tap('.tabs button[data-tab="home"]');
    const list = await page.locator("ev-planner-panel .x-chargers").innerText();
    assert.match(list, /Unknown car/);
    assert.match(list, /Tesla Model Y is plugged in/);
    // Each place shows its own chargers: the summer house's is under the summer house, not the home.
    assert.doesNotMatch(list, /Skur/);
    await tap('[data-act="place"][data-id="summer"]');
    const there = await page.locator("ev-planner-panel .x-chargers").innerText();
    assert.match(there, /Skur/);
    assert.doesNotMatch(there, /Carport/);
    await tap('[data-act="place"][data-id="home"]');
    await tap('[data-act="open-charger"][data-id="carport"]');
    const who = page.locator("ev-planner-panel .who");
    assert.match(await who.innerText(), /cannot tell which one/);
    await tap('.who [data-act="occupant"][data-who="renault_zoe"]');
    await waitForCall("charger_occupant");
    assert.deepEqual(await calls("charger_occupant"), [
      { type: `${DOMAIN}/charger_occupant`, charger_id: "carport", occupant: "renault_zoe", entry_id: state.entry_id },
    ]);
  });
});

test("a car whose charger is not found yet says so, without a warning", async () => {
  await withPanel("two-chargers", {}, async ({ page, tap, state }) => {
    const car = state.vehicles.find((v) => v.control_error === "finding_charger") || state.vehicles[0];
    await tap('.tabs button[data-tab="cars"]');
    assert.equal(await page.locator('ev-planner-panel .tabs button[data-tab="cars"] em').count(), 0, "no problem on the tab");
    assert.equal(await page.locator("ev-planner-panel .x-issue").count(), 0, "and none over the cars");
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    assert.match(await page.locator("ev-planner-panel .car-notes").innerText(), /Finding the charger/);
  });
});

test("the household's departures: your own is added, changed and in every car's dropdown", async () => {
  await withPanel("two-cars", {}, async ({ page, tap, calls, waitForCall, state }) => {
    await tap(".prof");
    await tap('[data-prof="settings"]');
    await tap('[data-act="tile"][data-tile="departures"]');
    await tap('[data-act="dep-add"]');
    await waitForCall("settings");
    const added = (await calls("settings")).at(-1).settings.departures;
    assert.equal(added.at(-1).id, "holiday", "the holiday stays last");
    const own = added.at(-2);
    assert.equal(own.day, "tomorrow");
    assert.equal(own.time, "17:00");
    // Fridays, and only at the cheapest hours.
    await tap('[data-act="dep-set"][data-field="day"][data-value="fri"]');
    await tap('[data-act="dep-set"][data-field="price"][data-value="cheapest"]');
    const last = (await calls("settings")).at(-1).settings.departures.find((d) => d.id === own.id);
    assert.equal(last.day, "fri");
    assert.equal(last.price, "cheapest");
    // A car's dropdown has it.
    await tap('[data-act="sheet-close"][data-f]');
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${state.vehicles[0].id}"]`);
    const options = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll("[data-trip-select] option")].map((o) => o.value));
    assert.ok(options.includes(own.id), "the new departure is in the dropdown");
    assert.ok(options.includes("summer") && options.includes("holiday"));
  });
});

test("a car's messages are set in Settings → Messages, and the phones for all cars", async () => {
  await withPanel("two-cars", {}, async ({ tap, calls, waitForCall, state }) => {
    const car = state.vehicles[0];
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    await tap('[data-act="car-view"][data-view="rules"]');
    // The car's Messages tile leads to the household's settings, with this car open.
    await tap('[data-tile="notifications"][data-act="goto-settings"]');
    await tap('[data-ncar] [data-act="toggle"][data-key="live_notification"]');
    await waitForCall("vehicle_set");
    const set = (await calls("vehicle_set")).at(-1);
    assert.equal(set.vehicle_id, car.id);
    assert.equal(set.settings.live_notification, !car.settings?.live_notification);
    await tap('[data-act="phone-toggle"][data-phone="notify.mobile_app_iphone_15"]');
    await waitForCall("settings");
    assert.deepEqual((await calls("settings")).at(-1).settings.phones, ["notify.mobile_app_pixel_9", "notify.mobile_app_iphone_15"]);
  });
});

test("a switch in Settings → Messages shows its new state at once, and the sheet follows a new state (12/12)", async () => {
  await withPanel("two-cars", {}, async ({ page, tap, read, push, waitForCall, state }) => {
    const car = state.vehicles[0];
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-tile="notifications"][data-act="goto-settings"]');
    // The message centre's Live card: shown switched at once, before Home Assistant answers.
    const live = page.locator('ev-planner-panel .msg-centre [data-k="live"][data-toggle="on"]');
    await live.waitFor({ timeout: 5000 });
    const was = await live.getAttribute("aria-checked");
    await live.click();
    await waitForCall("vehicle_set");
    assert.notEqual(await live.getAttribute("aria-checked"), was);
    // A new state from Home Assistant: the sheet over the car's page is drawn again with it.
    const key = '[data-ncar] [data-act="toggle"][data-key="notify_done"]';
    const before = await read(key, "aria-checked");
    assert.ok(before === "true" || before === "false", "the car's own switches are in the sheet");
    await push({ ...state, vehicles: state.vehicles.map((v) => (v.id === car.id ? { ...v, settings: { ...v.settings, notify_done: before !== "true" } } : v)) });
    await page.waitForFunction(([s, b]) => window.harness.panel.shadowRoot.querySelector(s)?.getAttribute("aria-checked") !== b, [key, before], { timeout: 5000 });
  });
});

test("Insight can choose the messages, between the household's own times, and shows what it sent", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, language: "en", insight: true, messages_by: "insight", messages_from: "07:00", messages_to: "21:30" };
  state.messages_log = [
    { at: "2026-11-23T18:20:00+01:00", what: "sent", title: "Tonight", message: "Tesla: 54 %" },
    { at: "2026-11-23T21:05:00+01:00", what: "skipped", title: "Tonight", why: "budget" },
  ];
  await withPanel(state, {}, async ({ page, tap, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${state.vehicles[0].id}"]`);
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-tile="notifications"][data-act="goto-settings"]');
    const centre = (s) => page.locator(`ev-planner-panel .msg-centre ${s}`);
    await centre('[data-g="messages_by"][data-v="insight"][aria-pressed="true"]').waitFor({ timeout: 5000 });
    // One message for the evening and one for the morning, for the whole household.
    const titles = await centre(".phone .note .t span:first-child").allTextContents();
    assert.ok(titles.includes("Tonight") && titles.includes("Overnight"), titles.join(" | "));
    assert.ok(!titles.some((t) => /plugged in$/i.test(t)), "no message for each car plugged in");
    // What it sent, and what it left out.
    assert.equal(await centre(".log .logrow").count(), 2);
    assert.match(await centre(".log .logrow.skipped").textContent(), /enough for today/);
    // The household's own times.
    await centre('[data-g="messages_to"]').evaluate((el) => { el.value = "22:00"; el.dispatchEvent(new Event("change", { bubbles: true })); });
    await waitForCall("settings");
    assert.equal((await calls("settings")).at(-1).settings.messages_to, "22:00");
    await tap('.msg-centre [data-g="messages_by"][data-v="self"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("/settings")).length > 1);
    assert.equal((await calls("settings")).at(-1).settings.messages_by, "self");
  });
});

test("Only when there is something to do: chosen in the message centre, or asked when a summary is swiped away often (2.5.0b85)", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, language: "en", insight: true, messages_by: "insight", messages_fewer: ["morning"] };
  state.messages_suggest = ["evening"];
  state.messages_log = [{ at: "2026-11-23T07:00:00+01:00", what: "skipped", title: "Overnight", why: "fewer" }];
  await withPanel(state, {}, async ({ page, tap, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${state.vehicles[0].id}"]`);
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-tile="notifications"][data-act="goto-settings"]');
    const centre = (s) => page.locator(`ev-planner-panel .msg-centre ${s}`);
    await centre('.grp [data-g="fewer"][data-v="morning"][aria-pressed="true"]').waitFor({ timeout: 5000 });
    assert.equal(await centre('.grp [data-g="fewer"][data-v="evening"]').getAttribute("aria-pressed"), "false");
    assert.match(await centre(".ask").textContent(), /often swipe «Tonight» away/);
    assert.match(await centre(".log .logrow").first().textContent(), /fewer/);
    await tap('.msg-centre .ask [data-g="fewer"]');
    await waitForCall("settings");
    assert.deepEqual((await calls("settings")).at(-1).settings.messages_fewer, ["evening", "morning"]);
  });
});

test("Insight cannot choose the messages before Learning is on", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, language: "en", insight: false };
  await withPanel(state, {}, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${state.vehicles[0].id}"]`);
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-tile="notifications"][data-act="goto-settings"]');
    const chip = page.locator('ev-planner-panel .msg-centre [data-g="messages_by"][data-v="insight"]');
    await chip.waitFor({ timeout: 5000 });
    assert.equal(await chip.isDisabled(), true);
    assert.equal(await page.locator('ev-planner-panel .msg-centre [data-g="messages_from"]').count(), 0);
  });
});

test("a settings sheet stays where it is scrolled to when something in it changes", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 700 } }, async ({ page, tap }) => {
    await tap(".prof");
    await tap('[data-prof="settings"]');
    await tap('[data-act="tile"][data-tile="departures"]');
    await tap('[data-act="dep-open"][data-dep-id="weekend"]');
    const before = await page.evaluate(() => {
      const sheet = window.harness.panel.shadowRoot.querySelector(".sheet.in-page");
      sheet.scrollTop = 400;
      return sheet.scrollTop;
    });
    assert.ok(before > 100, "the sheet can scroll");
    // Clicked where it is (a real tap would first scroll it into view).
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-act="dep-set"][data-field="price"][data-value="cheapest"]').click());
    await page.waitForTimeout(100);
    const after = await page.evaluate(() => {
      const sheet = window.harness.panel.shadowRoot.querySelector(".sheet.in-page");
      return { top: sheet.scrollTop, stay: sheet.classList.contains("stay") };
    });
    assert.equal(after.top, before, "not back at the top");
    assert.ok(after.stay, "and it does not slide in again");
  });
});

/* A finger's swipe inside the panel: from the middle of `selector`, `dx` to the side and `dy` down. */
function swipe(page, selector, dx, dy) {
  return page.evaluate(
    async ([s, x, y]) => {
      const el = window.harness.panel.shadowRoot.querySelector(s);
      if (!el) throw new Error(`Nothing to swipe at ${s}`);
      const box = el.getBoundingClientRect();
      const [x0, y0] = [box.left + box.width / 2, box.top + Math.min(box.height / 2, 40)];
      const fire = (type, cx, cy) => {
        const touch = new Touch({ identifier: 1, target: el, clientX: cx, clientY: cy });
        el.dispatchEvent(new TouchEvent(type, { touches: type === "touchend" ? [] : [touch], changedTouches: [touch], bubbles: true, composed: true, cancelable: true }));
      };
      fire("touchstart", x0, y0);
      for (let i = 1; i <= 6; i += 1) fire("touchmove", x0 + (x * i) / 6, y0 + (y * i) / 6);
      fire("touchend", x0 + x, y0 + y);
      await new Promise((resolve) => setTimeout(resolve, 260));
    },
    [selector, dx, dy],
  );
}

test("Forside: Drejeskiven turns with the cars at home; each car's battery is fixed to its side, and its words open its page", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel")?.shadowRoot?.querySelector(".tag"), null, { timeout: 8000 });
    const wheel = await page.evaluate(() => {
      const r = window.harness.panel.shadowRoot, el = r.querySelector(".x-front ev-planner-wheel"), sr = el.shadowRoot;
      return { mode: el.getAttribute("mode"), tags: [...sr.querySelectorAll(".tag")].map((b) => [b.dataset.id, b.classList.contains("l") ? "l" : "r"]), cards: getComputedStyle(sr.querySelector(".pills")).display, canvas: !!sr.querySelector("canvas"), colours: el.m.cars.map((c) => /^#[0-9a-f]{6}$/i.test(c.color)), charges: el.m.cars.map((c) => c.charges.length > 0), tonight: !!r.querySelector(".x-front .x-tn") };
    });
    assert.equal(wheel.mode, "cars");
    assert.ok(wheel.canvas && !wheel.tonight);
    assert.deepEqual(wheel.tags.map((t) => t[1]), ["l", "r"], "the first car to the left, the second to the right");
    assert.equal(wheel.cards, "none", "no cards under the disc");
    assert.deepEqual(wheel.colours, [true, true], "the cars' colours reach the canvas as #rrggbb");
    assert.ok(wheel.charges.some(Boolean), "a plan is in the ring");
    // A car's words open its page on the Cars tab.
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel").shadowRoot.querySelector('.tag[data-id="tesla_model_y"]').click());
    assert.equal(await page.evaluate(() => [window.harness.panel._tab, window.harness.panel._carId].join()), "cars,tesla_model_y");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.car-page[data-id="tesla_model_y"]')), "the car's page is shown");
  });
});

test("Drejeskiven: a car with no charge before its departure has enough for it, not ready for it (2.5.0b114)", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel")?.m?.cars?.length, null, { timeout: 8000 });
    const said = await page.evaluate(() => {
      const el = window.harness.panel.shadowRoot.querySelector("ev-planner-wheel");
      const V = el.st.T;
      const car = { ...el.m.cars[0], charging: false, say: null, deps: [{ h: V + 15 }] };
      const home = el._home(car, V);
      return {
        home,
        none: el._next({ ...car, charges: [] }, V, true),
        charged: el._next({ ...car, charges: [{ a: V + 30, b: V + 32, level: 80 }] }, V, true),
        before: el._next({ ...car, charges: [{ a: V + 26, b: V + 28, level: 80 }, { a: V + 10, b: V + 12, level: 80 }].slice(1) }, V, true),
        ready: el._t("n_ready_plain", { when: "x" }).replace("x", ""),
        enough: el._t("n_enough_plain", { when: "x" }).replace("x", ""),
      };
    });
    assert.ok(said.home, "the fixture's first car is at home");
    assert.ok(said.none.startsWith(said.enough.trim()), `no charge: ${said.none}`);
    assert.ok(said.charged.startsWith(said.enough.trim()), `a charge only after it: ${said.charged}`);
    assert.ok(!said.before.startsWith(said.enough.trim()), `a charge before it is said as the charge: ${said.before}`);
  });
});

test("Huset: Husets hjul has the house's design, its things and the cars; Lad nu opens the quick menu for the car", async () => {
  const state = fixture("shared-supply");
  await withPanel({ ...state, settings: { ...state.settings, house: "angle" } }, { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.evaluate(() => window.harness.panel._setTab("home"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('ev-planner-wheel[mode="house"]')?.shadowRoot?.querySelector(".pill"), null, { timeout: 8000 });
    const wheel = await page.evaluate(() => { const el = window.harness.panel.shadowRoot.querySelector('ev-planner-wheel[mode="house"]'); return { design: el.lay.key, pills: [...el.shadowRoot.querySelectorAll(".pill")].map((b) => b.dataset.id), tags: [...el.shadowRoot.querySelectorAll(".tag")].map((b) => b.dataset.id) }; });
    assert.equal(wheel.design, "angle", "the design from Husets billede");
    assert.ok(wheel.pills.includes("grid"), "the grid is always there");
    // The cars' batteries and words are on the disc and in its sky (2.5.0b64), not among the house's tags.
    assert.equal(wheel.tags.length, 2, "each car has its words in the sky");
    assert.ok(wheel.pills.every((id) => ["sun", "battery", "heat", "grid"].includes(id)), "the tags on the disc's foot are the house's");
    const car = wheel.tags[0];
    await page.evaluate((id) => window.harness.panel.shadowRoot.querySelector('ev-planner-wheel[mode="house"]')._focus(id), car);
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('ev-planner-wheel[mode="house"]').shadowRoot.querySelector('.detail button[data-a="quick-now"]').click());
    assert.deepEqual(await page.evaluate(() => [window.harness.panel._quick?.tab, window.harness.panel._quick?.pick]), ["now", [car]], "the quick menu opens on Lad nu for that car; nothing is started");
    assert.equal(await page.evaluate(() => window.harness.calls.filter((c) => /mode|charge_now|vehicle_set/.test(c.type)).length), 0, "nothing was sent");
  });
});

test("on a phone Insight's row of pages sits above the floating tab bar", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const detail = { week: Array.from({ length: 7 }, (_, i) => ({ p50: 5 + i, p90: 20 + i })) };
  const insight = { enabled: true, cars: { [a]: { name: "Renault", days: 34 }, [b]: { name: "Tesla", days: 20 } }, detail: { [a]: detail, [b]: detail }, score: { scored: 4, rate: 0.86, saved: 214 } };
  await withPanel({ ...state, settings: { ...state.settings, insight: true } }, { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.evaluate((data) => { window.harness.insight = data; }, insight);
    await page.evaluate(() => window.harness.panel._setTab("history"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight")?.shadowRoot.querySelector("nav.tabs button"), null, { timeout: 8000 });
    const [row, bar] = await page.evaluate(() => {
      const root = window.harness.panel.shadowRoot;
      return [root.querySelector("ev-planner-insight").shadowRoot.querySelector("nav.tabs").getBoundingClientRect().bottom, root.querySelector(".app > nav.tabs").getBoundingClientRect().top];
    });
    assert.ok(row <= bar, `the row (${row}) ends above the bar (${bar})`);
  });
});

test("Learning with Insight: the cars' day has home, plugged in and the battery, its ? opens, room under it (2.5.0b68)", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const detail = { week: Array.from({ length: 7 }, (_, i) => ({ p50: 5 + i, p90: 20 + i })) };
  const home = Array.from({ length: 24 }, (_, h) => (h >= 7 && h < 16 ? 0.2 : 0.95));
  const insight = { enabled: true, cars: { [a]: { name: "Renault", days: 34, home, sources: { soc: "sensor.soc_a" } }, [b]: { name: "Tesla", days: 20, home: null, sources: {} } }, detail: { [a]: detail, [b]: detail }, score: { scored: 4, rate: 0.86, saved: 214 } };
  const now = Date.parse(state.now);
  const statistics = { "sensor.soc_a": Array.from({ length: 24 * 10 }, (_, k) => ({ start: now - k * 3600e3, mean: 40 + (k % 24) })) };
  await withPanel({ ...state, settings: { ...state.settings, insight: true } }, { size: { width: 390, height: 844 } }, async ({ page, tap }) => {
    await page.evaluate(([data, rows]) => { window.harness.insight = data; window.harness.statistics = rows; }, [insight, statistics]);
    await page.evaluate(() => window.harness.panel._setTab("history"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight")?.shadowRoot.querySelector("nav.tabs button"), null, { timeout: 8000 });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-learned-card .x-lanesoc"), null, { timeout: 8000 });
    const card = await page.evaluate(() => {
      const r = window.harness.panel.shadowRoot, c = r.querySelector(".x-learned-card");
      return { home: c.querySelectorAll(".x-lanehome").length, soc: c.querySelectorAll(".x-lanesoc").length, key: [...c.querySelectorAll(".x-lanekey i")].map((i) => i.className), gap: r.querySelector(".insight-host").getBoundingClientRect().top - c.getBoundingClientRect().bottom };
    });
    assert.deepEqual([card.home, card.soc, card.key], [1, 1, ["home", "plug", "soc"]], "Renault has home and its battery, Tesla neither");
    assert.ok(card.gap >= 14, `room under the card: ${card.gap}`);
    // Learning's page stays while Insight is in it: the "?" still opens its words, and the charts are not drawn anew.
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector(".x-learned-card .x-lanesvg").kept = 1; });
    await tap('.x-learned-card [data-pop="lanes"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-learned-card .x-popover"), null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-learned-card .x-lanesvg").kept), 1);
    await tap('.x-learned-card [data-pop="lanes"]');
    await page.waitForFunction(() => !window.harness.panel.shadowRoot.querySelector(".x-learned-card .x-popover"), null, { timeout: 3000 });
    // Insight's own row of pages: a dock as tall as the quick button, in line with it at its left.
    const [row, fab] = await page.evaluate(() => {
      const r = window.harness.panel.shadowRoot, b = (e) => e.getBoundingClientRect();
      return [b(r.querySelector("ev-planner-insight").shadowRoot.querySelector("nav.tabs")), b(r.querySelector(".app > .qfab"))].map((x) => ({ bottom: x.bottom, height: x.height, left: x.left, right: x.right }));
    });
    assert.ok(Math.abs(row.bottom - fab.bottom) < 1 && Math.abs(row.height - fab.height) < 1 && row.right <= fab.left - 6, `${JSON.stringify(row)} ${JSON.stringify(fab)}`);
  });
});

test("a theme following the sun: the house and the wheel in the page's own day at dawn; a car's climate shown in the picture (2.5.0b68)", async () => {
  const state = fixture("two-cars");
  state.vehicles[0].climate = { entity: "climate.renault", on: true, inside: 4, outside: 2 };
  await withPanel(state, { size: { width: 390, height: 844 } }, async ({ page }) => {
    // The sun just up (2°): the page is in its day, so is the house (not between day and night), and the wheel at now.
    await page.evaluate(() => { const panel = window.harness.panel; panel._setTheme("sand"); panel.hass = { ...panel._hass, states: { ...panel._hass.states, "sun.sun": { entity_id: "sun.sun", state: "above_horizon", attributes: { elevation: 2 } } } }; });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel")?.style.getPropertyValue("--wheel-ink"), null, { timeout: 8000 });
    await page.waitForTimeout(600);
    const seen = await page.evaluate(() => {
      const panel = window.harness.panel, r = panel.shadowRoot;
      const all = [], walk = (root) => root.querySelectorAll("*").forEach((e) => { if (e.matches(".cs-clim")) all.push(e); if (e.shadowRoot) walk(e.shadowRoot); });
      walk(r);
      const clim = [...new Set(all)].map((g) => `${g.dataset.id}:${g.classList.contains("on")}:${g.classList.contains("cool")}`);
      return { dark: panel.hasAttribute("dark"), light: panel._sceneLight(), ink: r.querySelector("ev-planner-wheel").style.getPropertyValue("--wheel-ink"), clim };
    });
    assert.deepEqual([seen.dark, seen.light], [false, 0]);
    assert.notEqual(seen.ink, "#fff", "the wheel's words in the day's ink, not white on a dusk sky");
    assert.ok(seen.clim.includes("renault_zoe:true:false"), seen.clim.join(" "));
    assert.ok(seen.clim.includes("tesla_model_y:false:false"), seen.clim.join(" "));
  });
});

test("one top for every sub page: Forside's street with the camera gone in to the drive (2.5.0b62)", async () => {
  await withPanel("shared-supply", { size: { width: 390, height: 844 }, lang: "da" }, async ({ page }) => {
    const top = () => page.evaluate(() => {
      const t = window.harness.panel.shadowRoot.querySelector(".content .x-top");
      const s = t.querySelector(".x-street");
      return { cls: [...t.classList].filter((c) => ["front", "house", "sub"].includes(c)).join(), street: s ? [...s.classList].filter((c) => c !== "x-street").join() : "", height: Math.round(t.getBoundingClientRect().height), title: t.querySelector("h1").getBoundingClientRect().top };
    });
    assert.equal((await top()).cls, "front");
    const home = await page.evaluate((t) => window.harness.panel._setTab(t), "home").then(top);
    assert.deepEqual([home.cls, home.street], ["front,house", "big,zoom"], "Huset goes in to the house in Forside's street");
    const subs = [];
    for (const tab of ["cars", "history", "past", "guest"]) { await page.evaluate((t) => window.harness.panel._setTab(t), tab); subs.push(await top()); }
    for (const t of subs) assert.deepEqual([t.cls, t.street], ["sub", "drive"], "the sub pages' one top, gone in to the drive");
    assert.equal(new Set(subs.map((t) => t.height)).size, 1, `the same height: ${subs.map((t) => t.height)}`);
    assert.equal(new Set(subs.map((t) => Math.round(t.title))).size, 1, "the title in the same place");
    await page.evaluate(() => window.harness.panel._setTab("history"));
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-learned-card .x-laneridge").length) >= 1, "Learning shows when the cars are plugged in, in a card");
    await page.evaluate(() => window.harness.panel._setTab("cars"));
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-act="open-car"]').click());
    const car = await top();
    assert.deepEqual([car.cls, car.street], ["sub", "drive"], "a car's page: the same top");
    assert.equal(car.height, subs[0].height);
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top .x-street.drive[data-car]")), "gone in to that car");
  });
});

test("the five themes, each by day and by night; the page follows the sun, or is always day or night (2.5.0b62)", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 844 }, lang: "da" }, async ({ page }) => {
    const look = () => page.evaluate(() => { const p = window.harness.panel; return [p.getAttribute("xtheme"), p.hasAttribute("xlight"), p.style.getPropertyValue("--x-bg").trim()]; });
    assert.deepEqual(await look(), ["nordlys", false, "#070d1a"], "Nordlys is the default; the evening is night");
    await page.evaluate(() => { const h = window.harness.hass; window.harness.panel.hass = { ...h, states: { ...h.states, "sun.sun": { ...h.states["sun.sun"], state: "above_horizon", attributes: { elevation: 28 } } } }; });
    assert.deepEqual(await look(), ["nordlys", true, "#eef2f6"], "following the sun: day");
    await page.evaluate(() => window.harness.panel._setLight("night"));
    assert.deepEqual(await look(), ["nordlys", false, "#070d1a"], "always night");
    await page.evaluate(() => window.harness.panel._setTheme("sand"));
    assert.deepEqual(await look(), ["sand", false, "#15100b"]);
    assert.deepEqual(await page.evaluate(() => [window.harness.userData.ev_planner_theme, window.harness.userData.ev_planner_light]), ["sand", "night"]);
    // The themes before 2.5.0b62 (Auto, Lys, Mørk, Himmel) were the light: they set it.
    await page.evaluate(() => window.harness.panel._setTheme("light"));
    assert.deepEqual(await look(), ["sand", true, "#f6efe4"]);
  });
});

test("Huset frames the house and its labels: every label 16 px or more inside the top (2.5.0b62)", async () => {
  for (const house of ["classic", "angle"]) {
    const state = fixture("shared-supply");
    state.settings.house = house;
    await withPanel(state, { size: { width: 390, height: 844 }, lang: "da" }, async ({ page }) => {
      await page.evaluate(() => window.harness.panel._setTab("home"));
      await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-street.zoom")?.shadowRoot?.querySelector(".cs-label"));
      await page.waitForTimeout(700);
      const edges = await page.evaluate(() => {
        const slot = window.harness.panel.shadowRoot.querySelector(".x-street.zoom");
        const b = slot.getBoundingClientRect();
        return [...slot.shadowRoot.querySelectorAll(".cs-label")].map((l) => { const r = l.getBoundingClientRect(); return Math.min(r.left - b.left, b.right - r.right); });
      });
      assert.ok(edges.length >= 3 && edges.every((e) => e >= 15.5), `${house}: ${edges.map((e) => e.toFixed(1))}`);
      assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-top.house .x-round[data-act="x-scene-edit"]')), "Move things is a round button");
    });
  }
});

test("one street for every top: the camera travels from page to page, and an administrator sets each kind's own (2.5.0b63)", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 844 }, lang: "da" }, async ({ page, tap, waitForCall, calls }) => {
    const world = () => page.evaluate(() => { const p = window.harness.panel; const w = p._world; w.el._mark = w.el._mark || Math.random(); return { mark: w.el._mark, view: w.view, Z: w.cam.Z, in: !!p.shadowRoot.querySelector(".content .x-top").contains(w.el) }; });
    const seen = [];
    for (const tab of ["front", "home", "cars"]) { await page.evaluate((t) => window.harness.panel._setTab(t), tab); await page.waitForTimeout(150); seen.push(await world()); }
    await tap('.x-artcars [data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForTimeout(150);
    seen.push(await world());
    assert.deepEqual(seen.map((w) => w.view), ["front", "home", "cars", "car"]);
    assert.equal(new Set(seen.map((w) => w.mark)).size, 1, "the same street in every top");
    assert.ok(seen.every((w) => w.in), "in the page's own top");
    assert.ok(seen[3].Z > seen[2].Z, "a car's page goes closer than Biler");
    // Look → the picture: the camera of this kind of page, dragged and kept for the household.
    await tap(".prof");
    await tap('[data-prof="look"]');
    await tap('[data-act="x-cam-edit"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".content > .x-cambar"));
    await page.evaluate(() => window.harness.panel._xCamMove(-30, 10, 1.3));
    await tap('[data-act="x-cam-done"]');
    await waitForCall("layout");
    const saved = (await calls("layout")).at(-1).layout;
    const cam = Object.values(saved)[0].cameras.car;
    assert.equal(cam.length, 3);
    assert.ok(await page.evaluate(() => !window.harness.panel.shadowRoot.querySelector(".x-cambar")), "the bar is gone");
    assert.ok(Math.abs((await world()).Z - seen[3].Z * 1.3) < 0.05, "the car's page keeps the camera set");
  });
});

test("the week plan's climate: on or off for the day, and its temperature", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.climate = { entity: "climate.tesla", on: false, inside: 18, outside: 4 };
  await withPanel(state, { size: { width: 390, height: 844 }, lang: "da" }, async ({ page, waitForCall, calls }) => {
    await page.evaluate(() => window.harness.panel._setTab("cars"));
    const open = async (k) => { await page.evaluate((k) => window.harness.panel.shadowRoot.querySelector(`.x-week .x-cell[data-id="tesla_model_y"][data-k="${k}"]`).click(), k); };
    await open(1);
    const row = () => page.evaluate(() => { const b = window.harness.panel.shadowRoot.querySelector(".x-ed .x-clim-row"); return b ? [b.disabled, b.getAttribute("aria-pressed"), b.textContent.replace(/\s+/g, " ").trim()] : null; });
    const [off] = await row();
    assert.equal(off, false, "a day with a departure can have the climate");
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-ed .x-clim-row").click());
    await waitForCall("vehicle_set");
    const wd = Object.keys((await calls("vehicle_set")).at(-1).settings.day_climate)[0];
    assert.equal((await calls("vehicle_set")).at(-1).settings.day_climate[wd], 21);
    const s = state.vehicles.find((v) => v.id === "tesla_model_y").settings;
    s.day_climate = { [wd]: 21 };
    await page.evaluate((st) => window.harness.push(st), state);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-ed .x-clim-temp"));
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-ed [data-act="x-clim-temp"][data-d="0.5"]').click());
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 2);
    assert.equal((await calls("vehicle_set")).at(-1).settings.day_climate[wd], 21.5, "half a degree warmer");
  });
});

test("a swipe to the side changes the tab, and a scroll up and down does not", async () => {
  await withPanel("two-cars", { size: { width: 390, height: 844 } }, async ({ page, read }) => {
    const tab = () => read('.tabs button[aria-selected="true"]', "data-tab");
    assert.equal(await tab(), "front");
    await swipe(page, ".content", -160, 10);
    assert.equal(await tab(), "home");
    await swipe(page, ".content", 0, -200);
    assert.equal(await tab(), "home");
    await swipe(page, ".content", 160, -8);
    assert.equal(await tab(), "front");
    // The first tab has nothing before it.
    await swipe(page, ".content", 160, 0);
    assert.equal(await tab(), "front");
  });
});

test("the climate's sheet is closed by a swipe down, and its temperature is set by a swipe across the number or the wheel", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles[0];
  car.climate = { entity: "climate.car", on: false, started_at: null, inside: 14, outside: 6 };
  car.settings = { ...car.settings, climate_temperature: 21 };
  await withPanel(state, { size: { width: 390, height: 844 } }, async ({ page, tap, read, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${car.id}"]`);
    await tap('[data-act="climate-open"]');
    assert.ok(await read(".sheet.pop-climate .cabin-temp output"));
    // The wheel over the number: half a degree up.
    await page.locator("ev-planner-panel .cabin-temp output").hover();
    await page.mouse.wheel(0, -100);
    await waitForCall("vehicle_set");
    assert.equal((await calls("vehicle_set")).at(-1).settings.climate_temperature, 21.5);
    // A drag across the number: 48 px is three steps down.
    const box = await page.locator("ev-planner-panel .cabin-temp output").boundingBox();
    const before = (await calls("vehicle_set")).length;
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 - 50, box.y + box.height / 2, { steps: 5 });
    await page.mouse.up();
    await page.waitForFunction((n) => window.harness.calls.filter((c) => c.type.endsWith("/vehicle_set")).length > n, before, { timeout: 5000 });
    assert.equal((await calls("vehicle_set")).at(-1).settings.climate_temperature, 20);
    // A small pull lets it stay; a long one closes it.
    await swipe(page, ".sheet.pop-climate header", 0, 30);
    assert.ok(await read(".sheet.pop-climate"));
    await swipe(page, ".sheet.pop-climate header", 0, 220);
    assert.equal(await read(".sheet.pop-climate"), null);
  });
});

test("a rule changed just before leaving the car's page is still stored", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-act="tile"][data-tile="price"]');
    const key = await read('.sheet .switch[data-act="toggle"]', "data-key");
    const before = (await read(`.switch[data-key="${key}"]`, "aria-checked")) === "true";
    // The switch and, at once (before the change would be stored by itself), back to the cars.
    await page.evaluate((k) => {
      const panel = window.harness.panel;
      panel.shadowRoot.querySelector(`.switch[data-key="${k}"]`).click();
      panel._openCar(null);
    }, key);
    await waitForCall("vehicle_set");
    const sets = await calls("vehicle_set");
    assert.equal(sets.length, 1, "stored once");
    assert.deepEqual(sets[0].settings, { [key]: !before });
    // And not a second time, when the wait that was running is over.
    await page.waitForTimeout(900);
    assert.equal((await calls("vehicle_set")).length, 1);
  });
});

test("the guest's preview is made with the departure, the ceiling and the step that were just chosen", async () => {
  await withPanel("guest-charging", { size: PHONE }, async ({ page, waitForCall, calls }) => {
    await page.evaluate(() => window.harness.panel._setTab("guest"));
    await page.waitForTimeout(300);
    await page.evaluate(() => {
      window.harness.calls.length = 0;
      window.harness.panel._gchange({ departure: "evening", price_ceiling: 1.2, target_step: 5 });
    });
    await waitForCall("guest_preview");
    const inputs = (await calls("guest_preview")).at(-1).inputs;
    assert.equal(inputs.departure, "evening");
    assert.equal(inputs.price_ceiling, 1.2);
    assert.equal(inputs.target_step, 5);
  });
});

test("every time is shown on Home Assistant's clock, also from another time zone", async () => {
  const state = fixture("two-cars");
  await withPanel({ ...state, time_zone: "Asia/Tokyo" }, { size: PHONE }, async ({ page }) => {
    // The browser is in Copenhagen (the tests' time zone); Home Assistant is in Tokyo, eight hours ahead in winter.
    const shown = await page.evaluate(() => {
      const panel = window.harness.panel;
      return { time: panel._time("2026-01-15T07:00:00+09:00"), day: panel._day(new Date(Date.now()).toISOString()) };
    });
    assert.equal(shown.time, "07:00");
    assert.equal(shown.day, "Today");
  });
  await withPanel({ ...state, time_zone: "Europe/Copenhagen" }, { size: PHONE }, async ({ page }) => {
    assert.equal(await page.evaluate(() => window.harness.panel._time("2026-01-15T07:00:00+01:00")), "07:00");
    assert.equal(await page.evaluate(() => window.harness.panel._time("2026-01-15T07:00:00+09:00")), "23:00");
  });
});

test("Insight's page shows the evening, the cars, the prices, the charging, the learning and the ledger", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const days = Object.fromEntries(Array.from({ length: 40 }, (_, i) => [`2026-10-${String((i % 28) + 1).padStart(2, "0")}`, { km: 20 + i, used: 4 + i / 5, charged: i % 3 ? null : 12, temp: 10 - (i % 12), out: 7 + (i % 3) }]));
  const car = (name) => ({ name, sources: { soc: "sensor.soc", odometer: "sensor.odo", tracker: null, temperature: null, energy: null }, days: 40, first: "2026-10-01", km_30: 900, trips: 1 });
  const detail = { kwh_km: 0.17, cold: 0.02, week: Array.from({ length: 7 }, (_, i) => ({ p50: 5 + i, p90: 20 + i })), days, needs: { "2026-10-11": 30, "2026-10-12": 3 } };
  const outlook = { soc_kwh: 30, p50: 6, p90: 24, floor: 30, floor_pct: 50, reach: 0, ripe: true };
  const tonight = { price: 1.2, cars: { [a]: outlook, [b]: { ...outlook, reach: 3 } }, groups: [{ cars: [a, b], pick: a, wait: false, reason: "needed", both: true, chance: 0.4 }], wait: false };
  const insight = {
    enabled: true,
    cars: { [a]: car("Tesla"), [b]: car("Mercedes") },
    prices: 3,
    spot: 700,
    forecasts: 2,
    done: {},
    tonight,
    score: { scored: 4, hits: 3, rate: 0.75, waits: 1, saved: 12.5, ripe: false },
    window: [21, 7],
    detail: { [a]: detail, [b]: { ...detail, days: {} } },
    price_days: Object.fromEntries(Array.from({ length: 60 }, (_, i) => [`2026-0${9 + Math.floor(i / 30)}-${String((i % 30) + 1).padStart(2, "0")}`.replace("010-", "10-"), { night: i % 9 ? 1 + (i % 5) / 10 : null, mean: 2, own: i > 55 }])),
    errors: [0.1, 0.17, 0.24, 0.31, 0.38, 0.45],
    price_hours: {},
    rhythm: Array.from({ length: 7 }, (_, d) => Array.from({ length: 24 }, (_, h) => 1 + (h > 6 && h < 22 ? 0.6 : 0) + d / 50)),
    trips: [{ vehicle: a, start: "2026-10-10T07:00:00+02:00", end: "2026-10-10T07:40:00+02:00", from: "home", to: "work", km: 31.2, kwh: 5.1, temp: 8 }],
    ledger: { "2026-10-10": { cars: { [a]: outlook, [b]: outlook }, groups: [{ pick: a }] }, "2026-10-11": { cars: { [a]: outlook }, groups: [{ wait: true }] } },
  };
  // The week plan from this hour: the Tesla charges tonight from 01 to 04, the Mercedes on Friday at noon.
  const H = 168, flat = (v) => Array(H).fill(v), at4 = (from, to, kwh) => Array.from({ length: H }, (_, i) => (i >= from && i < to ? kwh : 0));
  const weekCar = (charges, kwh, level) => ({ charges, kwh, why: kwh.map((v) => (v ? "need" : null)), hard: flat(level - 5), typical: flat(level), home: flat(true), leaves: [], short: [], full_at: null, cost: 14, target: level, deadline: null, stay: [0, null], steer: true, learning: false, soc: level });
  const day = (charge) => Array.from({ length: 7 }, (_, n) => ({ kwh: n === charge ? 12 : 0, level: 60 }));
  insight.week = {
    at: "2026-11-10T21:00:00+01:00",
    start: "2026-11-10T21:00:00+01:00",
    step: 6,
    prices: Array.from({ length: H }, (_, i) => 1 + ((i + 21) % 24 < 6 ? 0 : 0.5)),
    kinds: Array.from({ length: H }, (_, i) => (i < 27 ? "known" : "forecast")),
    groups: [[a, b]],
    cars: {
      [a]: weekCar([{ start: "2026-11-11T01:00:00+01:00", end: "2026-11-11T04:00:00+01:00", from: 4, to: 7, kwh: 12, cost: 14, price: 1.17, why: "need", level: 70, guess: false }], at4(4, 7, 4), 60),
      [b]: weekCar([{ start: "2026-11-13T11:00:00+01:00", end: "2026-11-13T14:00:00+01:00", from: 62, to: 65, kwh: 12, cost: 12, price: 1, why: "cheap", level: 80, guess: true }], at4(62, 65, 4), 60),
    },
    steps: Array.from({ length: 11 }, () => ({ [a]: day(0), [b]: day(2) })),
  };
  // The week plan played over the last 90 days at each step.
  insight.runs = Array.from({ length: 11 }, (_, k) => ({ per_week: 2 + k / 5, per: { [a]: 1 + k / 10, [b]: 1 + k / 10 }, short: k ? 0 : 1, short_days: k ? [] : [["2026-10-12", a]], charged: [["2026-10-12", a], ["2026-10-14", b]], morning: 70, days: 88 }));
  // An hour of driving and a night of charging in Home Assistant's own statistics, for the days before the log.
  const hour = (day, h) => `2026-11-${String(day).padStart(2, "0")}T${String(h).padStart(2, "0")}:00:00+01:00`;
  const statistics = {
    // The last: the odometer caught up while the car stood at home.
    "sensor.odo": [{ start: hour(8, 7), change: 24 }, { start: hour(8, 16), change: 24 }, { start: hour(9, 7), change: 24.4 }, { start: hour(9, 16), change: 24.1 }, { start: hour(10, 19), change: 1.7 }],
    "sensor.soc": [{ start: hour(8, 6), mean: 70 }, { start: hour(8, 8), mean: 62 }, { start: hour(8, 15), mean: 62 }, { start: hour(8, 17), mean: 55 }, { start: hour(9, 3), mean: 80 }],
    "sensor.energy": [{ start: hour(9, 1), change: 9.5 }, { start: hour(9, 2), change: 6.2 }],
  };
  insight.cars[a].sources.energy = "sensor.energy";
  // Where the car was on those days, as Home Assistant's history has it: out to a place and home again.
  insight.cars[a].sources.tracker = "device_tracker.car";
  const at = (day, h, minute, lat, lon) => ({ s: "not_home", a: { latitude: lat, longitude: lon }, lu: new Date(hour(day, h)).getTime() / 1000 + minute * 60 });
  const history = { "device_tracker.car": [...[8, 9].flatMap((day) => [at(day, 6, 0, 55, 10), at(day, 7, 10, 55.05, 10.07), at(day, 7, 40, 55.15, 10.2), at(day, 16, 5, 55.1, 10.12), at(day, 16, 40, 55, 10)]), at(10, 19, 5, 55, 10.0004), at(10, 19, 40, 55.0002, 10)] };
  insight.cars[b].sources.soc = "sensor.soc_b";
  statistics["sensor.soc_b"] = [{ start: hour(7, 1), mean: 40 }, { start: hour(7, 2), mean: 52 }, { start: hour(7, 3), mean: 66 }, { start: hour(7, 4), mean: 70 }];
  await withPanel({ ...state, settings: { ...state.settings, insight: true } }, { size: PHONE }, async ({ page, tap, read, calls, push }) => {
    const tiles = [];
    await page.route("**/api/map_tiles/raster/**", (route) => { tiles.push(route.request().url()); return route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>' }); });
    await page.evaluate(([data, rows, past]) => { window.harness.insight = data; window.harness.statistics = rows; window.harness.history = past; window.harness.hass.config = { latitude: 55, longitude: 10 }; }, [insight, statistics, history]);
    await page.evaluate(() => window.harness.panel._setTab("history"));
    // Overview is kept but not shown in the row (Forside has it): it is opened from here to be tested.
    const overview = () => page.evaluate(() => { window.harness.panel.shadowRoot.querySelector("ev-planner-insight").tab = "plan"; });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight"));
    await overview();
    // The learning centre is a page of its own, fetched now: tonight in a picture, the timeline and three answers.
    const inside = (fn, arg) => page.evaluate(([code, value]) => new Function("root", "value", `return (${code})(root, value)`)(window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot, value), [fn.toString(), arg]);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight")?.shadowRoot.querySelector("#tl svg"));
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "recorder/statistics_during_period"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot.querySelectorAll("#tl circle").length > 0);
    assert.equal((await calls("insight")).length, 1);
    assert.equal(await inside((root) => root.querySelectorAll("nav.tabs button").length), 4);
    assert.equal(await inside((root) => root.querySelector('nav.tabs [data-tab="plan"]')), null, "Overview is not in the row");
    assert.match(await inside((root) => root.querySelector("#hero .hero").textContent), /Tesla/);
    assert.equal(await inside((root) => root.querySelectorAll("#hero svg clipPath").length), 2, "both cars are drawn by their sides");
    assert.ok(await inside((root) => root.querySelector("#hero #h-cab").getAttribute("d")), "the cable is drawn");
    // The car that charges next, from the week plan, and what to do about it.
    assert.match(await inside((root) => root.querySelector("#hero .hero").textContent), /Tesla.*tonight/);
    assert.match(await inside((root) => root.querySelector("#hero .hcue").textContent), /Tesla/);
    assert.match(await inside((root) => root.querySelector("#hero").textContent), /Mercedes charges/);
    assert.equal(await inside((root) => root.querySelectorAll("#hero .hstep").length), 0, "no steps under the picture");
    // The cars' week and its three answers are at the top of Charging (2.5.0b56).
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector("ev-planner-insight").tab = "lad"; });
    assert.equal(await inside((root) => root.querySelector("#p-lad .tl-card") && !root.querySelector("#p-lad").hidden), true, "the cars' week is on Charging");
    assert.equal(await inside((root) => root.querySelectorAll(".tl-q").length), 3);
    assert.match(await inside((root) => root.querySelector(".tl-q b").textContent), /Tesla/);
    // The week for the cars: seven days from the week plan, each car's level, and a bolt on the car that charges tonight.
    assert.equal(await inside((root) => root.querySelectorAll("#wkp .wkp-col").length), 7);
    // Insight steers here: Monday to Sunday (2.5.0b97). A night is named by the day it ends: Tuesday evening's is
    // Wednesday's, so Monday and Tuesday are empty columns, and the week plan's first night stands under Wednesday.
    const names = () => inside((root) => [...root.querySelectorAll("#wkp .wkp-col b")].map((b) => b.textContent));
    assert.deepEqual(await names(), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    assert.equal(await inside((root) => root.querySelectorAll("#wkp .wkp-col.off").length), 2);
    assert.equal(await inside((root) => [...root.querySelectorAll("#wkp .wkp-col")].findIndex((c) => c.dataset.wkp === "0")), 2);
    assert.match(await inside((root) => root.querySelector("#wkp .wkp-nav b").textContent), /^Week \d+$/);
    // The next week: the week plan's last two nights on Monday and Tuesday, the rest not planned yet. And back.
    await tap('ev-planner-insight #wkp [data-wkno="1"]');
    assert.deepEqual(await inside((root) => [...root.querySelectorAll("#wkp .wkp-col")].map((c) => c.dataset.wkp ?? "")), ["5", "6", "", "", "", "", ""]);
    assert.equal(await inside((root) => root.querySelector('#wkp [data-wkno="1"]').disabled), true);
    await tap('ev-planner-insight #wkp [data-wkno="-1"]');
    assert.equal(await inside((root) => root.querySelectorAll('#wkp .wkp-col[data-wkp="0"] .bat.chg').length), 1);
    assert.equal(await inside((root) => root.querySelectorAll("#tl-day .wkfact").length), 3, "both cars and the night's price, on one line");
    await tap('ev-planner-insight #wkp [data-wkp="2"]');
    assert.ok(await inside((root) => root.querySelector('#wkp [data-wkp="2"]').classList.contains("on")));
    assert.match(await inside((root) => root.querySelector("#tl-day").textContent), /cheapest/);
    // The timeline is wider than the page and scrolls by itself, both cars in it; a day is chosen by a tap, the zoom by + and −.
    assert.ok(await inside((root) => { const el = root.querySelector("#tl-scroll"); return el.scrollWidth > el.clientWidth && el.scrollLeft > 0; }));
    assert.equal(await inside((root) => root.querySelectorAll("#tl .tl-bf").length), 2);
    await inside((root) => root.querySelector('.tl-d[data-day="-2"]').dispatchEvent(new MouseEvent("click", { bubbles: true, composed: true })));
    assert.ok(await inside((root) => root.querySelector('.tl-d[data-day="-2"]').classList.contains("on")));
    assert.match(await inside((root) => root.querySelector("#tl-day").textContent), /48 km/);
    const wide = await inside((root) => root.querySelector("#tl svg").getBoundingClientRect().width);
    await tap('ev-planner-insight .tl-ctl [data-tlz="1"]');
    assert.ok((await inside((root) => root.querySelector("#tl svg").getBoundingClientRect().width)) > wide * 2);
    assert.equal(await inside((root) => root.querySelector('.tl-ctl [data-tlz="1"]').disabled), true);
    await tap("ev-planner-insight .tl-ctl [data-tlnow]");
    assert.equal(await inside((root) => root.querySelectorAll("#p-plan .chips button").length), 0, "no rows of buttons over the timeline");
    // A push from EV Planner does not draw the page again: the timeline is the same one, where it was left.
    await inside((root) => { root.querySelector("#tl svg").dataset.kept = "1"; });
    await push({ ...state, settings: { ...state.settings, insight: true } });
    assert.equal(await inside((root) => root.querySelector("#tl svg").dataset.kept), "1");
    // Driving: the logged trip with its places, and the older ones found in the odometer, told apart by how far.
    await tap('ev-planner-insight [data-tab="bil"]');
    assert.equal(await inside((root) => root.querySelectorAll("#trips circle").length), 5);
    // The map is a real one, asked for when Driving is first looked at: home, the place the car went to with how often, and its road.
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot.querySelector("#map .rsvg"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot.querySelector("#map .rtiles img"));
    assert.ok(tiles.length > 0 && tiles.every((url) => /\/api\/map_tiles\/raster\/\d+\/\d+\/\d+\.png\?token=tiles$/.test(url)), "the map's tiles are Home Assistant's own, opened by its token");
    assert.match(await inside((root) => root.querySelector("#map .rsvg").textContent), /Home/);
    assert.match(await inside((root) => root.querySelector("#map .rsvg").textContent), /≈ 24 km · 2×/);
    assert.match(await inside((root) => root.querySelector("#places").textContent), /work · 1×/, "a place without a position is listed under the map");
    assert.equal(await page.evaluate(() => window.harness.calls.filter((c) => c.type === "history/history_during_period").length), 1);
    assert.equal(await inside((root) => root.querySelectorAll("#clock path").length), 168);
    // A finger held on a chart reads it, and the page stays put.
    await inside((root) => { const el = root.querySelector("#clock"), r = el.querySelector("path[data-wd]").getBoundingClientRect(); el.dispatchEvent(new PointerEvent("pointerdown", { clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, pointerType: "touch", bubbles: true })); });
    await page.waitForTimeout(260);
    assert.equal(await inside((root) => root.querySelector("#clock").closest(".card").querySelector(":scope > .tip").hidden), false);
    await inside((root) => root.querySelector("#clock").dispatchEvent(new PointerEvent("pointerup", { pointerType: "touch", bubbles: true })));
    assert.match(await inside((root) => root.querySelector("#sum-bil").textContent), /trips/);
    assert.equal(await inside((root) => root.querySelectorAll("#sum-wk rect").length), 13);
    // A trip made often is given a name: kept with the settings by the car and how far it goes, and shown at once.
    // A tap on the place on the map chooses it, with its name ready to be written.
    // The map in the middle of the screen, not under the sticky row of pages.
    await inside((root) => root.querySelector("#map").scrollIntoView({ block: "center" }));
    await page.locator("ev-planner-panel ev-planner-insight #map g[data-mp]").first().click({ force: true });
    assert.match(await inside((root) => root.querySelector("#trip .facts").textContent), /2×driven in 90 days/);
    // The ten places driven to most, and the box folds away.
    await tap('ev-planner-insight [data-mi="top"]');
    assert.ok(await inside((root) => root.querySelectorAll("#trip .top10 button").length >= 1));
    assert.doesNotMatch(await inside((root) => root.querySelector("#trip .top10").textContent + root.querySelector("#places").textContent), /1[.,]7 km/, "kilometres at home are not a place");
    await tap('ev-planner-insight [data-mi="tog"]');
    assert.equal(await inside((root) => root.querySelector("#trip .top10")), null);
    await tap('ev-planner-insight [data-mi="trip"]');
    await page.locator("ev-planner-panel ev-planner-insight #nm-in").fill("Work place");
    await page.locator("ev-planner-panel ev-planner-insight #nm-in").press("Enter");
    assert.match(await inside((root) => root.querySelector("#map .rsvg").textContent), /Work place · 2×/);
    assert.deepEqual((await calls("settings")).at(-1).settings, { insight_names: { [a]: [{ km: 24.2, name: "Work place", lat: 55.15, lon: 10.2 }] } });
    // The map zooms with + and −.
    const zoomed = await inside((root) => root.querySelector("#map .rtiles img").src);
    await tap('ev-planner-insight #map [data-mz="1"]');
    assert.notEqual(await inside((root) => root.querySelector("#map .rtiles img").src), zoomed);
    // An explanation is behind the card's "?".
    assert.equal(await inside((root) => getComputedStyle(root.querySelector("#p-bil .card p.small")).display), "none");
    await tap("ev-planner-insight #p-bil .q");
    assert.equal(await inside((root) => getComputedStyle(root.querySelector("#p-bil .card.help-open p.small")).display), "block");
    await tap(`ev-planner-insight #carsel [data-car="${b}"]`);
    // Prices: now, hour by hour, the week, and the coming days three ways (the ways it may go flow on a canvas).
    await tap('ev-planner-insight [data-tab="pris"]');
    assert.match(await inside((root) => root.querySelector("#kpi-pris").textContent), /Now.*Cheapest in the next day.*Tomorrow/);
    assert.ok(await inside((root) => root.querySelectorAll("#bars48 [data-bh]").length >= 2));
    assert.ok(await inside((root) => root.querySelectorAll("#wkheat [data-wh]").length > 10));
    assert.ok(await inside((root) => root.querySelector("#wk-pris svg .known")));
    // A tap on the price's rhythm reads it, and the tip stays: it does not change the view above.
    const view = await inside((root) => root.querySelector("#view button.on").dataset.v);
    await inside((root) => { const el = root.querySelector("#rhythm"), cell = el.querySelector("[data-rv]"); cell.scrollIntoView({ block: "center" }); const r = cell.getBoundingClientRect(); for (const type of ["pointerdown", "pointerup"]) el.dispatchEvent(new PointerEvent(type, { clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, pointerType: "touch", bubbles: true })); cell.dispatchEvent(new MouseEvent("click", { bubbles: true, composed: true })); });
    const tip = (sel) => inside((root, s) => { const t = root.querySelector(s).closest(".card").querySelector(":scope > .tip"); return t && !t.hidden ? t.textContent : null; }, sel);
    assert.match(await tip("#rhythm"), /tends to cost/);
    assert.equal(await inside((root) => root.querySelector("#view button.on").dataset.v), view);
    // The tip of a chart that scrolls sideways is on its card, and inside it.
    assert.ok(await inside((root) => { const t = root.querySelector("#rhythm").closest(".card"), tp = t.querySelector(":scope > .tip"), a = t.getBoundingClientRect(), b = tp.getBoundingClientRect(); return b.left >= a.left && b.right <= a.right && b.top >= a.top; }));
    // A finger takes the price line by its handle, which the page never scrolls from.
    assert.equal(await inside((root) => getComputedStyle(root.querySelector("#wk-pris .tgrab")).touchAction), "none");
    // Charging: what was charged, and where the power came from.
    await tap('ev-planner-insight [data-v="paths"]');
    assert.equal(await inside((root) => root.querySelector("#wk-pris canvas").style.visibility), "visible");
    await tap('ev-planner-insight [data-v="prob"]');
    assert.ok(await inside((root) => root.querySelectorAll("#wk-pris .pbar").length > 10));
    await tap('ev-planner-insight [data-v="fan"]');
    await tap('ev-planner-insight [data-tab="lad"]');
    assert.match(await inside((root) => root.querySelector("#kpi-lad").textContent), /2 charges/);
    // The other car has no energy meter: its charging is seen as the battery rising while it stands still.
    assert.match(await inside((root) => root.querySelector("#flow").textContent), /Mercedes/);
    assert.ok(await inside((root) => root.querySelector("#flow svg .flow")));
    // Learned: four models with a ring each, and what was said against what was done.
    await tap('ev-planner-insight [data-tab="laer"]');
    assert.equal(await inside((root) => root.querySelectorAll("#models .model").length), 4);
    assert.match(await inside((root) => root.querySelector("#ledger-t").textContent), /3 of 4 days/);
    // The log as it is: a square for each of the 90 days, and what is learned from them.
    assert.equal(await inside((root) => root.querySelectorAll("#conveyor rect[data-k]").length), 90);
    assert.match(await inside((root) => root.querySelector("#conveyor .keep-kept").textContent), /The week's rhythm/);
    // A day of the log opens below it with what was kept that day; the hover tip stays inside the card.
    assert.equal(await inside((root) => getComputedStyle(root.querySelector("#conveyor")).position), "relative");
    const driven = await inside((root) => [...root.querySelectorAll("#conveyor rect[data-log]")].find((r) => r.getAttribute("fill") === "var(--accent)").dataset.log);
    await tap(`ev-planner-insight #conveyor rect[data-log="${driven}"]`);
    assert.match(await inside((root) => root.querySelector("#conveyor .logday").textContent), /km/);
    await tap("ev-planner-insight #conveyor .lx");
    assert.equal(await inside((root) => root.querySelector("#conveyor .logday")), null);
    // How careful: one slider, and what each choice would have done on the household's own days.
    assert.equal(await inside((root) => root.querySelectorAll("#c9-week i").length), 7);
    assert.equal(await inside((root) => root.querySelector("#c9-name").textContent), "Recommended");
    await inside((root) => { const input = root.querySelector("#c9lv"); input.value = "10"; input.dispatchEvent(new Event("input", { bubbles: true })); input.dispatchEvent(new Event("change", { bubbles: true })); });
    assert.equal(await inside((root) => root.querySelector("#c9-name").textContent), "Fill up");
    assert.deepEqual((await calls("settings")).at(-1).settings, { insight_style: 10 });
    await tap("ev-planner-insight [data-c9q]");
    assert.equal(await inside((root) => root.querySelector("#tl-sheet").hidden), false);
    assert.ok(await inside((root) => root.querySelectorAll("#tl-sheet .strip i").length > 80));
    await tap("ev-planner-insight #tl-close");
    // An answer opens a sheet; from it the history is one tap away, with a way back to where one was.
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector("ev-planner-insight").tab = "lad"; });
    await tap('ev-planner-insight .tl-q[data-tlsheet="kost"]');
    assert.equal(await inside((root) => root.querySelector("#tl-sheet").hidden), false);
    await tap('ev-planner-insight #tl-sheet [data-open="history"]');
    // The history is a tab of its own: the charging history alone, and back to Learning from the tab bar.
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "past");
    assert.ok(await read(".hist-controls"));
    assert.equal(await read(".learn-views"), null);
    await tap('.tabs button[data-tab="history"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight")?.shadowRoot.querySelector("#tl svg"));
    await tap('ev-planner-insight [data-tab="laer"]');
    assert.equal(await inside((root) => root.querySelector('#tabs button.on').dataset.tab), "laer");
    await overview();
    // Fetched once a minute, not for every look (and once more after the choice of how careful). No sideways scroll on a phone.
    assert.equal((await calls("insight")).length, 2);
    assert.equal(await page.evaluate(() => window.harness.calls.filter((c) => c.type === "recorder/statistics_during_period").length), 1);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    // Nothing unfinished is shown.
    assert.deepEqual(await inside((root) => [...root.querySelectorAll("*")].filter((el) => !el.children.length && /NaN|undefined|Infinity|\[object /.test(el.textContent)).map((el) => el.textContent.slice(0, 60))), []);
    // The settings sheet shows the same figures.
    await page.evaluate(() => window.harness.panel._setTab("settings"));
    await tap('[data-act="tile"][data-tile="insight"]');
    assert.ok(await read(".sheet .insight-card strong"));
    assert.match(await read(".sheet .insight-card small"), /01–04/);
  });
  // With Insight off: Learned as before, Driving dimmed with one line (Overview is not in the row).
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls }) => {
    await page.evaluate(() => window.harness.panel._setTab("history"));
    assert.equal(await read('.learn-views button[aria-selected="true"]', "data-value"), "learned");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".learn-views button.dim").length), 1);
    // On a phone Learning's pages sit above the floating tab bar, not behind it: a small dock as tall as the quick
    // button, in line with it at its left (2.5.0b68), the quick button where it is on every page.
    const box = await page.evaluate(() => { const r = window.harness.panel.shadowRoot; const b = (s) => r.querySelector(s).getBoundingClientRect(); return { views: b(".learn-views"), nav: b(".app > nav.tabs"), fab: b(".app > .qfab") }; });
    assert.ok(box.views.bottom <= box.nav.top, `${box.views.bottom} > ${box.nav.top}`);
    assert.ok(Math.abs(box.fab.bottom - box.views.bottom) < 1 && Math.abs(box.fab.height - box.views.height) < 1, `${JSON.stringify(box.fab)} ${JSON.stringify(box.views)}`);
    assert.ok(box.views.right <= box.fab.left - 6, `${box.views.right} > ${box.fab.left}`);
    await page.evaluate(() => window.harness.panel._setTab("front"));
    const front = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".app > .qfab").getBoundingClientRect().bottom);
    assert.equal(front, box.fab.bottom, "the quick button stays where it is");
    await page.evaluate(() => window.harness.panel._setTab("history"));
    await tap('[data-act="hist-view"][data-value="cars"]');
    assert.match(await read(".hist-page .hint"), /Insight/);
    assert.equal((await calls("insight")).length, 0);
  });
});

test("A charge away has its kWh, its place and Book, which takes its price in the list; a charge over midnight shows both days", async () => {
  const state = fixture("two-cars");
  const zoe = state.vehicles[0];
  zoe.history = [
    { id: "away", start: "2026-11-10T00:05:00+01:00", end: "2026-11-10T01:10:00+01:00", energy: 10.4, cost: null, start_soc: 60, end_soc: 80, reason: "away", periods: [], charging_minutes: 65, elsewhere: true, place: "Clever Kolding" },
    { id: "night", start: "2026-11-08T21:43:00+01:00", end: "2026-11-09T15:29:00+01:00", energy: 15.2, cost: 34.32, start_soc: 75, end_soc: 91, reason: "planned", periods: [], charging_minutes: 111, charger: "Garage" },
    ...zoe.history,
  ];
  await withPanel(state, { size: PHONE }, async ({ page, tap, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${zoe.id}"]`);
    await tap('[data-act="car-view"][data-view="history"]');
    const rows = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".car-history .sessions li")].map((li) => ({ cls: li.className, when: li.querySelector(".when b").textContent, nums: li.querySelector(".nums").textContent.trim(), what: li.querySelector(".what span").textContent })));
    assert.equal(rows[0].cls, "elsewhere");
    // Kontering (2.5.2b8): its kWh and Book, no price yet; where it was.
    assert.match(rows[0].nums, /10[.,]4 kWh/);
    assert.match(rows[0].nums, /Book/);
    assert.match(rows[0].what, /Clever Kolding · 60 % → 80 %/);
    assert.equal(rows[1].when, "8–9");
    assert.match(rows[1].nums, /34/);
    // The month at the top of the car's history, as drawn.
    assert.ok(await read(".x-hist .x-histbig"), "the month's cost");
    // Book: the amount and the kind in the row, saved as the charge's price.
    await tap('.car-history [data-act="out-edit"][data-id="away"]');
    await page.locator("ev-planner-panel #out-amount").fill("189");
    await tap('.car-history [data-act="out-save"][data-id="away"]');
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/outside_price"), null, { timeout: 5000 });
    const sent = await page.evaluate(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/outside_price"));
    assert.equal(sent.length, 1);
    assert.equal(sent[0].vehicle_id, zoe.id);
    assert.equal(sent[0].history_id, "away");
    assert.equal(sent[0].cost, 189);
    assert.equal(sent[0].kind, "paid");
  });
});

test("the week plan's next charges on Home and on a car without a plan of its own", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const charge = (start, end, kwh) => ({ start, end, kwh, cost: kwh, price: 1, why: "cheap", level: 80, guess: false, from: 0, to: 1 });
  state.settings = { ...state.settings, insight: true, insight_use: true };
  state.week = {
    start: "2026-11-10T21:00:00+01:00",
    groups: [[a, b]],
    cars: {
      [a]: { charges: [charge("2026-11-13T11:00:00+01:00", "2026-11-13T14:00:00+01:00", 20)], target: 60, steer: true },
      [b]: { charges: [charge("2026-11-14T10:00:00+01:00", "2026-11-14T12:00:00+01:00", 8)], target: 60, steer: true },
    },
  };
  await withPanel(state, { size: DESKTOP }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="home"]');
    // Nothing in the next day: each car waits for its next charge in the week plan.
    const notes = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-tonight-link .x-tl-car small")].map((el) => el.textContent));
    assert.deepEqual(notes, ["waits until Fri", "waits until Sat"]);
    await tap('.tabs button[data-tab="cars"]');
    assert.match(await page.locator("ev-planner-panel .x-tn-h").innerText(), /No car needs to charge tonight/);
  });
});

test("the house on Home has the light of now: dark before the sun is known in a dark app, and it follows the sun", async () => {
  const state = fixture("shared-supply");
  await withPanel(state, { size: DESKTOP }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="home"]');
    const look = () => page.evaluate(() => window.harness.panel._scene.el.classList.contains("is-dark"));
    // The app opens in dark mode before Home Assistant has told the sun: the house is drawn at night, not white.
    await page.evaluate(() => {
      const panel = window.harness.panel, states = { ...panel._hass.states };
      delete states["sun.sun"];
      panel.hass = { ...panel._hass, states, themes: { darkMode: true } };
      panel._scene.light = null;
      panel._render();
    });
    assert.equal(await look(), true);
    // The sun comes up: the house follows at once, with no update from the planner.
    await page.evaluate(() => { const panel = window.harness.panel; panel.hass = { ...panel._hass, states: { ...panel._hass.states, "sun.sun": { entity_id: "sun.sun", state: "above_horizon", attributes: { elevation: 30 } } } }; });
    assert.equal(await look(), false);
  });
});

test("the house's day opens from the profile menu, each season its own day, and closes again", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read }) => {
    await tap(".prof");
    assert.ok(await read('[data-prof="houseday"] .prev'), "it is marked as a preview");
    await tap('[data-prof="houseday"]');
    const inside = (selector, attribute = null) =>
      page.evaluate(([s, a]) => {
        const el = window.harness.panel.shadowRoot.querySelector("ev-planner-houseday")?.shadowRoot?.querySelector(s);
        return el ? (a ? el.getAttribute(a) : el.textContent.trim()) : null;
      }, [selector, attribute]);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-houseday")?.shadowRoot?.querySelector(".hour-card"), null, { timeout: 5000 });
    assert.equal(await read(".hd-layer", "role"), "dialog");
    assert.equal(await inside("h1"), "Husets døgn");
    // The page fits the phone: nothing sideways.
    assert.ok(await page.evaluate(() => { const l = window.harness.panel.shadowRoot.querySelector(".hd-layer"); return l.scrollWidth <= l.clientWidth; }), "no sideways scroll");
    const heights = [];
    for (const season of ["winter", "spring", "summer", "autumn"]) {
      await page.locator(`ev-planner-panel ev-planner-houseday [data-season="${season}"]`).click();
      assert.equal(await inside(`[data-season="${season}"]`, "aria-pressed"), "true");
      assert.ok((await inside(".headline")).length > 10, `${season} has its headline`);
      const moments = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("ev-planner-houseday").shadowRoot.querySelectorAll(".moment").length);
      assert.ok(moments >= 3 && moments <= 4, `${season} has its moments`);
      // Moving through the day: the hour card keeps its size.
      for (const index of [0, moments - 1]) {
        await page.locator(`ev-planner-panel ev-planner-houseday [data-moment="${index}"]`).click();
        heights.push(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector("ev-planner-houseday").shadowRoot.querySelector(".hour-card").getBoundingClientRect().height));
      }
    }
    assert.equal(new Set(heights).size, 1, "the hour card is always the same size");
    await page.keyboard.press("Escape");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".hd-layer")), null, "Escape closes it");

    await tap(".prof");
    await tap('[data-prof="houseday"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-houseday")?.shadowRoot?.querySelector('[data-act="close"]'));
    await page.locator('ev-planner-panel ev-planner-houseday [data-act="close"]').click();
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".hd-layer")), null, "the close button closes it");
  });
});

test("Forside has the big top: the date, a greeting and the street; Huset and the other pages a small top", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read }) => {
    assert.equal(await read('.tabs button[aria-selected="true"]', "data-tab"), "front", "the app opens on Forside");
    assert.equal(await read('.tabs button[data-tab="front"] span'), "Forside");
    assert.ok(await read(".x-top.front .x-over"), "the date is over the greeting");
    assert.match(await read(".x-top.front h1"), /^God /);
    assert.ok(await read(".x-top.front .x-hello p"), "one line under the greeting");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top.front .x-street.big .vj-stage") === null), "the street is drawn out of the tests' reach");
    // The brand, the menu and the profile are in the top itself.
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top.front .x-dock .bar .brand")), "the brand is in the top");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top.front .x-dock .bar .prof")), "the profile is in the top");
    await tap('.tabs button[data-tab="home"]');
    assert.equal(await read('.tabs button[data-tab="home"] span'), "Huset");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top.front.house .x-street.big.zoom")), "Huset has Forside's street in its top, gone in to the house");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-top.house .x-street.zoom").shadowRoot.querySelector(".vj-host.live .cscene .cs-label")), "the house and its labels are in the top");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-scene-card")), null, "no card of its own");
    await tap('.tabs button[data-tab="cars"]');
    assert.equal(await read(".x-top.small h1"), "Biler");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-rib i").length), 0, "no price dots in the small top");
    // On a phone the tabs float at the bottom.
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".app > nav.tabs")), "the tabs float at the bottom on a phone");
    // A tap on the tab you are on goes to the top.
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector(".content").scrollTop = 300; });
    await tap('.tabs button[data-tab="cars"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".content").scrollTop === 0, null, { timeout: 3000 });
  });
});

test("on a tablet the tabs are pills at the bottom of each page's top; on a PC a rail at the left, and the cards sit side by side", async () => {
  await withPanel("two-cars", { size: { width: 960, height: 900 }, lang: "da" }, async ({ page, tap }) => {
    for (const tab of ["home", "cars", "guest", "history", "past"]) {
      await tap(`.tabs button[data-tab="${tab}"]`);
      const where = await page.evaluate(() => {
        const root = window.harness.panel.shadowRoot;
        const nav = root.querySelector("nav.tabs");
        const top = root.querySelector(".content .x-top");
        const brand = root.querySelector(".bar .brand").getBoundingClientRect();
        const r = nav.getBoundingClientRect(), t = top.getBoundingClientRect();
        return { inTop: top.contains(nav), bottom: t.bottom - r.bottom, brandTop: brand.top - t.top, docked: top.contains(root.querySelector(".bar")) };
      });
      assert.ok(where.inTop && where.docked, `${tab}: the tabs and the brand are in the top`);
      assert.ok(where.bottom >= 0 && where.bottom < 40, `${tab}: the tabs sit at the bottom of the top (${where.bottom})`);
      assert.ok(where.brandTop >= 0 && where.brandTop < 40, `${tab}: the brand at the top of the top (${where.brandTop})`);
    }
  });
  await withPanel("two-cars", { size: { width: 1440, height: 900 }, lang: "da" }, async ({ page, tap }) => {
    for (const tab of ["front", "home", "cars", "guest", "history", "past"]) {
      await tap(`.tabs button[data-tab="${tab}"]`);
      const where = await page.evaluate(() => {
        const root = window.harness.panel.shadowRoot;
        const r = root.querySelector("nav.tabs").getBoundingClientRect();
        const brand = root.querySelector(".bar .brand").getBoundingClientRect();
        const content = root.querySelector(".content .x-wrap").getBoundingClientRect();
        return { left: r.left, top: r.top, height: r.height, width: r.width, brand: [brand.left, brand.top], cards: content.left };
      });
      assert.ok(where.left === 0 && where.top === 0 && where.height >= 899 && where.width < 300, `${tab}: the tabs are a rail at the left (${JSON.stringify(where)})`);
      assert.ok(where.brand[0] < 60 && where.brand[1] < 60, `${tab}: the brand at the rail's top`);
      assert.ok(where.cards >= where.width, `${tab}: the cards start right of the rail`);
    }
    await tap('.tabs button[data-tab="cars"]');
    const [a, b] = await page.evaluate(() => [".x-tn", ".x-week"].map((s) => window.harness.panel.shadowRoot.querySelector(s).getBoundingClientRect().toJSON()));
    assert.ok(Math.abs(a.top - b.top) < 2 && b.left > a.right, "tonight and the week side by side");
    // Nothing wider than the column of 1240 px.
    const wide = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-wrap").getBoundingClientRect().width);
    assert.ok(wide <= 1240, `the column is ${wide} px`);
  });
});

/* 3/12 18.24: neither car was plugged in, and tonight's picture had the cable in the Mercedes (2.5.1b6). The cable goes to
   a car that is plugged in, on whichever side it stands; with none, it hangs rolled up on the charger. */
test("tonight's picture: the cable only in a car that is plugged in", async () => {
  const state = fixture("two-cars");
  for (const v of state.vehicles) Object.assign(v, { connected: false, charging: false, status: "unplugged", home: true });
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-tn .tn-pic")?.shadowRoot?.querySelector("svg"), null, { timeout: 8000 });
    const cables = () => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelector(".x-tn .tn-pic").shadowRoot.querySelectorAll(".hcab")].map((p) => p.getAttribute("d")));
    let drawn = await cables();
    assert.equal(drawn.length, 1, "one cable");
    assert.doesNotMatch(drawn[0], / C /, "rolled up: it reaches no car");
    // The second car in the charger: the cable to it, on the right.
    await page.evaluate(() => {
      const p = window.harness.panel;
      const cars = p._tonightCars();
      Object.assign(p._state.vehicles.find((v) => v.id === cars[1].id), { connected: true, status: "planned" });
      p._render();
    });
    await page.waitForFunction(() => [...window.harness.panel.shadowRoot.querySelector(".x-tn .tn-pic").shadowRoot.querySelectorAll(".hcab")].some((p) => / C /.test(p.getAttribute("d"))));
    drawn = await cables();
    assert.equal(drawn.length, 1);
    assert.match(drawn[0], /^M204 100 C /, "from the charger's right, to the car on the right");
  });
});

test("Cars opens with tonight as in Learning and the cars' week; a day opens its editor: ready by, target, applies and climate", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.climate = { entity: "climate.tesla", on: false, inside: 18, outside: 4 };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    assert.equal(await read(".x-tn .x-tn-when b"), "I aften");
    assert.ok((await read(".x-tn .x-tn-h")).length > 5, "tonight says who charges");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-tn .tn-pic")?.shadowRoot?.querySelector("svg"), null, { timeout: 8000 });
    const blocks = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-tn-car")].map((b) => b.dataset.id));
    assert.ok(blocks.length >= 1, "a block for each car at home");
    const order = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-cars > *")].map((el) => el.className));
    assert.ok(order.findIndex((c) => c.includes("x-tn")) < order.findIndex((c) => c.includes("x-week")), "the week is under tonight");
    // Thursday of the Tesla: the editor opens under the week.
    await tap('[data-act="x-cell"][data-id="tesla_model_y"][data-k="2"]');
    assert.equal(await read(".x-week .x-ed", "data-ed"), "tesla_model_y");
    const labels = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-week .x-ed .x-field > small")].map((el) => el.textContent));
    assert.deepEqual(labels, ["Klar kl.", "Mål", "Gælder"]);
    // Fast: the day gets its own target and is fixed.
    await tap('.x-ed [data-act="x-mode"][data-value="fast"]');
    await waitForCall("vehicle_set");
    const sent = (await calls("vehicle_set")).at(-1).settings;
    const day = Object.keys(sent.day_targets)[0];
    assert.deepEqual(sent.day_fixed, [day]);
    await tap('.x-ed [data-act="x-step"][data-d="5"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 2);
    assert.equal((await calls("vehicle_set")).at(-1).settings.day_targets[day], sent.day_targets[day] + 5);
    // Climate to the departure, and only this day: a one-off departure.
    await tap('.x-ed [data-act="x-clim"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 3);
    assert.ok((await calls("vehicle_set")).at(-1).settings.day_climate[day] > 0);
    // Only this day: the date gets its own change, and a second date's does not take the first one's away.
    await tap('.x-ed [data-act="x-scope"][data-value="once"]');
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type.endsWith("vehicle_set") && c.settings.day_once));
    const once = (await calls("vehicle_set")).at(-1).settings.day_once;
    assert.deepEqual(Object.keys(once), ["2026-11-12"]);
    assert.match(once["2026-11-12"].time, /^\d{2}:\d{2}$/);
    assert.equal((await calls("vehicle_trip")).length, 0, "no trip: the car's one trip is not used for it");
    await tap('[data-act="x-cell"][data-id="tesla_model_y"][data-k="4"]');
    await tap('.x-ed [data-act="x-scope"][data-value="once"]');
    await page.waitForFunction(() => Object.keys(window.harness.calls.filter((c) => c.type.endsWith("vehicle_set") && c.settings.day_once).at(-1).settings.day_once).length === 2);
    assert.deepEqual(Object.keys((await calls("vehicle_set")).at(-1).settings.day_once), ["2026-11-12", "2026-11-14"]);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-cell.once").length), 2, "both dates are marked");
    await tap('[data-act="x-ed-close"]');
    assert.equal(await read(".x-week .x-ed"), null, "closed again");
  });
});

test("a car Insight steers: the target is Auto until it is moved, then Fast for that day, and the battery is drawn over the prices", async () => {
  const state = fixture("two-cars");
  const a = "tesla_model_y";
  state.settings = { ...state.settings, insight: true, insight_use: true };
  state.week = { start: "2026-11-10T21:00:00+01:00", groups: [[a]], cars: { [a]: { charges: [], target: 70, steer: true } } };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, push, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${a}"]`);
    assert.match(await read(".x-nexthead .x-ctl small"), /INSIGHT STYRER/);
    assert.match(await read(".target-label .tgt-chip.auto"), /Auto/);
    assert.ok(await page.evaluate(() => Boolean(window.harness.panel.shadowRoot.querySelector(".x-price-body svg path"))), "the battery's line over the prices");
    // Moving the handle gives the departure's day a target of its own, and makes it Fast.
    const day = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"][new Date(state.vehicles.find((v) => v.id === a).deadline).getDay()];
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".handle.target").focus());
    await page.keyboard.press("ArrowLeft");
    await waitForCall("vehicle_set");
    const sent = (await calls("vehicle_set")).at(-1).settings;
    assert.ok(isFinite(sent.day_targets[day]) && sent.target_soc === undefined, "the day's own target, not the usual one");
    assert.deepEqual(sent.day_fixed, [day]);
    // A day's own target that is not Fast is only a wish: still Auto.
    const car = state.vehicles.find((v) => v.id === a);
    car.day_target = 77;
    car.settings = { ...(car.settings || {}), day_targets: { [day]: 77 }, day_fixed: [] };
    await push(state);
    await page.waitForFunction(() => !window.harness.panel._vcommitting && window.harness.panel.shadowRoot.querySelector(".target-label .tgt-chip.auto"));
    car.settings = { ...car.settings, day_fixed: [day] };
    await push(state);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".target-label .tgt-chip.fast"));
    assert.match(await read(".target-label"), /Fast · .*77 %/);
    await tap(".target-label .tgt-back");
    assert.equal(await page.evaluate(() => JSON.stringify(window.harness.panel._vdraft?.day_fixed)), "[]");
  });
});


test("the quick menu: Lad nu to a level for one car, the climate and the next departure a tap away", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="home"]');
    await tap(".qfab");
    assert.ok(await read(".x-quick"), "the quick menu opens");
    assert.equal(await read(".qfab", "aria-expanded"), "true");
    await tap('.x-quick [data-q="pick"][data-id="tesla_model_y"]');
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-quick .x-qs").length), 1, "only the car picked");
    await tap('.x-quick [data-q="preset"][data-p="full"]');
    assert.match(await read(".x-quick .x-qtag"), /til 100 %/);
    await tap('.x-quick [data-q="toggle-now"]');
    await waitForCall("vehicle_set");
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { mode: "charge_now", now_target: 100 });
    assert.ok(await read(".x-quick .x-qtoast"), "it says what it did");
    // Klar kl.: tomorrow at 08, with the target Insight or the plan picks.
    await tap('.x-quick [data-tab-q="ready"]');
    await tap('.x-quick [data-q="time"][data-v="08:00"]');
    await tap('.x-quick [data-q="save"]');
    await waitForCall("vehicle_trip");
    const trip = (await calls("vehicle_trip")).at(-1);
    assert.deepEqual([trip.vehicle_id, trip.kind, trip.date, trip.time, trip.target], ["tesla_model_y", "once", "2026-11-11", "08:00", null]);
    // The button closes it again.
    await tap(".qfab");
    assert.equal(await read(".x-quick"), null);
  });
});

test("the quick menu stays put: the same window, its bottom fixed whichever tile is open, under the status bar, also when new numbers come", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, waitForCall, calls }) => {
    await tap(".qfab");
    // Its height is its panel's own (2.5.0b64: the tallest panel's height made it reach up under the status bar).
    const look = () => page.evaluate(() => { const el = window.harness.panel.shadowRoot.querySelector(".x-quick"); el._mark = el._mark || Math.random(); const b = el.getBoundingClientRect(); return [el._mark, Math.round(b.bottom)]; });
    const tops = () => page.evaluate(() => Math.round(window.harness.panel.shadowRoot.querySelector(".x-quick").getBoundingClientRect().top));
    assert.ok((await tops()) >= 16, "below the top of the screen");
    const first = await look();
    for (const tab of ["climate", "ready", "now"]) {
      await tap(`.x-quick [data-tab-q="${tab}"]`);
      assert.deepEqual(await look(), first, `${tab}: the same window, the same size`);
    }
    await page.evaluate(() => { const p = window.harness.panel; p._state = structuredClone(p._state); p._render(); });
    assert.deepEqual(await look(), first, "an update does not build it anew");
    // Klar kl. from the week plan or a departure (2.5.0b59).
    await tap('.x-quick [data-q="pick"][data-id="tesla_model_y"]');
    await tap('.x-quick [data-tab-q="ready"]');
    await page.evaluate(() => { const sel = window.harness.panel.shadowRoot.querySelector('.x-quick select[data-q="src"]'); sel.value = "morning"; sel.dispatchEvent(new Event("change", { bubbles: true })); });
    await tap('.x-quick [data-q="save-src"]');
    await waitForCall("vehicle_trip");
    assert.deepEqual((({ vehicle_id, kind }) => [vehicle_id, kind])((await calls("vehicle_trip")).at(-1)), ["tesla_model_y", "morning"]);
    await page.evaluate(() => { const sel = window.harness.panel.shadowRoot.querySelector('.x-quick select[data-q="src"]'); sel.value = "week"; sel.dispatchEvent(new Event("change", { bubbles: true })); });
    await tap('.x-quick [data-q="save-src"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_trip")).length >= 2);
    assert.equal((await calls("vehicle_trip")).at(-1).kind, null, "back to the week plan");
  });
});

test("Huset keeps its picture when new numbers come: it neither jumps nor pops up again", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="home"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-street.zoom")?.shadowRoot?.querySelector(".cs-label"));
    const mark = () => page.evaluate(() => { const el = window.harness.panel.shadowRoot.querySelector(".x-street.zoom"); el._mark = el._mark || Math.random(); return el._mark; });
    const before = await mark();
    await page.evaluate(() => { const p = window.harness.panel; const s = structuredClone(p._state); s.vehicles[0].soc = 55; p._state = s; p._render(); });
    assert.equal(await mark(), before, "the same street");
    // The labels over the lamp posts and the fade.
    assert.ok(await page.evaluate(() => { const st = window.harness.panel.shadowRoot.querySelector(".x-street.zoom").shadowRoot; const l = st.querySelector(".cs-label"); const b = l.getBoundingClientRect(); return st.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)?.closest(".cs-label") === l; }));
  });
});

test("Insight's pop-up opens from the top, shows what it has learned, and turns Insight off and on", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, insight: true, insight_use: true };
  const [a, b] = state.vehicles.map((v) => v.id);
  const detail = { week: Array.from({ length: 7 }, (_, i) => ({ p50: 5 + i, p90: 20 + i })) };
  const insight = { enabled: true, cars: { [a]: { name: "Renault", days: 34 }, [b]: { name: "Tesla", days: 20 } }, detail: { [a]: detail, [b]: detail }, score: { scored: 4, rate: 0.86, saved: 214 } };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    await page.evaluate((data) => { window.harness.insight = data; }, insight);
    await tap('.tabs button[data-tab="front"]');
    await tap('[data-act="insight-open"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-insight .x-ring"), null, { timeout: 5000 });
    assert.match(await read(".x-insight .x-over2"), /34 DAGE/);
    assert.equal(await read(".x-insight .x-ring b"), "86 %");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-insight .x-insrow:not(.head)").length), 2, "a row for each car's week");
    assert.equal(await read('.x-insight [data-ins="toggle"]', "aria-checked"), "true");
    await tap('.x-insight [data-ins="toggle"]');
    await waitForCall("settings");
    assert.deepEqual((await calls("settings")).at(-1).settings, { insight_use: false });
    assert.equal(await read('.x-insight [data-ins="toggle"]', "aria-checked"), "false");
    await page.keyboard.press("Escape");
    assert.equal(await read(".x-insight"), null, "Escape closes it");
  });
});

test("Look: the look, light or dark, the house and each car's body, in a sheet over the page; Færdig closes it", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(".prof");
    await tap('[data-prof="look"]');
    assert.ok(await read(".x-setlayer .sheet .x-lookbox"), "Look is a sheet with the house in it");
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "cars", "over the page it was opened on");
    // The EV Planner layout and its colours; Frisk and Hverdag are Classic's looks only (2.5.0b75).
    assert.equal(await read('.x-setlayer [data-act="layout"][data-value="futuristic"]', "aria-pressed"), "true", "EV Planner is the default");
    // Called Futuristic since 2.5.0b111 (the owner's three modes: Classic, Modern, Futuristic).
    assert.match(await read('.x-setlayer [data-act="layout"][data-value="futuristic"]'), /Futuristic/);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll('.x-setlayer [data-act="look"]').length), 0, "no Frisk or Hverdag here");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll('.x-themes [data-act="x-theme"]').length), 5, "the five themes");
    await tap('[data-act="x-theme"][data-value="fjord"]');
    assert.equal(await page.evaluate(() => window.harness.panel.getAttribute("xtheme")), "fjord");
    assert.equal(await page.evaluate(() => window.harness.userData.ev_planner_theme), "fjord");
    assert.equal(await read('[data-act="x-theme"][data-value="fjord"]', "aria-pressed"), "true");
    await tap('[data-act="x-light"][data-value="day"]');
    assert.equal(await page.evaluate(() => window.harness.panel.hasAttribute("xlight")), true);
    assert.equal(await page.evaluate(() => window.harness.userData.ev_planner_light), "day");
    await tap('[data-act="x-light"][data-value="night"]');
    assert.equal(await page.evaluate(() => window.harness.panel.hasAttribute("xlight")), false);
    await tap('[data-act="x-body"][data-id="tesla_model_y"][data-value="sedan"]');
    await waitForCall("vehicle_set");
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { body: "sedan" });
    // The paint and the place in the drive are here too (2.5.0b75).
    await tap('[data-act="x-paint"][data-id="tesla_model_y"][data-value="black"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/vehicle_set").length >= 2);
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { paint: "black" });
    assert.ok(await read('[data-act="x-spot"][data-id="tesla_model_y"][data-value="left"]'));
    await tap('.x-setlayer [data-act="sheet-close"][data-f]');
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "cars", "still where it was opened");
    await page.waitForFunction(() => !window.harness.panel.shadowRoot.querySelector(".x-setlayer"));
  });
});

test("the profile's tiles and Settings' tiles open the same sheet; Settings is not drawn anew under it", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap(".prof");
    await tap('[data-prof="days"]');
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "cars", "no detour over Settings");
    assert.ok(await read('.x-setlayer .sheet[role="dialog"] [data-act="sheet-close"][data-f]'), "the sheet has Færdig");
    await tap('.x-setlayer [data-act="sheet-close"][data-f]');
    await tap(".prof");
    await tap('[data-prof="settings"]');
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "settings");
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector(".settings-page .tile")._kept = 1; });
    await tap('.settings-page .tile[data-tile="billing"]');
    const field = () => page.evaluate(() => !!window.harness.panel.shadowRoot.querySelector(".x-setlayer .sheet #price-add"));
    assert.ok(await field(), "the section opens as the same sheet");
    await page.evaluate(() => window.harness.panel._render());
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".settings-page .tile")._kept), 1, "the tiles are kept when the page is drawn again");
    assert.ok(await field(), "and the sheet stays open");
  });
});

test("More opens from the bottom with only the pages that are not in the bar and Husets døgn", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="more"]');
    const more = await page.evaluate(() => {
      const m = window.harness.panel.shadowRoot.querySelector(".prof-menu");
      const r = m.getBoundingClientRect();
      return { more: m.classList.contains("more"), items: [...m.querySelectorAll(".prof-tiles [data-prof]")].map((b) => b.dataset.t || b.dataset.prof), low: r.bottom > innerHeight * .7 };
    });
    assert.deepEqual(more, { more: true, items: ["guest", "past", "houseday"], low: true });
  });
});

test("the profile menu drops from the top as six tiles, and a tap beside it only closes it", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap(".prof");
    const tiles = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".prof-tiles [data-prof]")].map((b) => b.dataset.prof));
    assert.deepEqual(tiles, ["houseday", "look", "settings", "notifications", "days", "help"]);
    const tab = await page.evaluate(() => window.harness.panel._tab);
    // A tap low on the page, where a tab lies under the menu's shade.
    await page.mouse.click(195, 800);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".prof-menu").hidden), true);
    assert.equal(await page.evaluate(() => window.harness.panel._tab), tab, "the tab under it was not tapped");
  });
});

test("tonight's boxes show every car, one that is out says so; Forside's top has no holiday pill", async () => {
  const state = fixture("two-cars");
  const [away, home] = state.vehicles;
  away.home = false;
  state.settings = { ...state.settings, days: { ...(state.settings.days || {}) } };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    const boxes = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-tn-car")].map((b) => `${b.dataset.id}:${b.classList.contains("out")}`));
    assert.deepEqual(boxes, [`${away.id}:true`, `${home.id}:false`], "every car has a box; the one that is out is marked");
    assert.equal(await read(`.x-tn-car.out[data-id="${away.id}"] small.away`), "Ikke hjemme");
    await tap('.tabs button[data-tab="home"]');
    assert.equal(await read(".x-tonight-link .x-tl-car.out small.away"), "Ikke hjemme", "Huset's cars card shows it too");
    assert.equal(await read(".x-tonight-link .tn-pic"), null, "and does not repeat tonight's picture");
    await tap('.tabs button[data-tab="front"]');
    assert.equal(await read(".x-top.front .x-pill.fest"), null, "no holiday pill");
    // Every car away: a line instead of the picture, and the boxes still there.
    home.home = false;
    await page.evaluate((s) => window.harness.push(s), state);
    await tap('.tabs button[data-tab="cars"]');
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-tn-car.out").length), 2);
    assert.match(await read(".x-tn .x-away"), /Ingen af bilerne er hjemme/);
  });
});

test("registered to handle the safe areas, the top runs up under the status bar", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page }) => {
    assert.equal(await page.evaluate(() => window.harness.panel.hasAttribute("safe")), false);
    await page.evaluate(() => { window.harness.panel.panel = { config: { safe_area: true } }; });
    assert.equal(await page.evaluate(() => window.harness.panel.hasAttribute("safe")), true);
  });
});

/* The phone's insets as Home Assistant's frontend tells them (the companion apps and its own debug tool set these on
   the page; the test browser's env() is 0). */
const INSETS = () => {
  document.documentElement.style.setProperty("--app-safe-area-inset-top", "47px");
  document.documentElement.style.setProperty("--app-safe-area-inset-bottom", "30px");
};
const topOf = (page, selector) =>
  page.evaluate((s) => {
    const panel = window.harness.panel;
    const el = panel.shadowRoot.querySelector(s);
    if (!el) return null;
    const box = el.getBoundingClientRect();
    return box.width ? Math.round(box.top - panel.getBoundingClientRect().top) : null;
  }, selector);

test("the top bar is never under the phone's status bar, in either layout, and never pushed down twice (2.5.0b107)", async () => {
  // Registered to handle the safe areas (Home Assistant 2026.9 and later): the panel pads itself, by the inset once.
  for (const classic of [false, true]) {
    await withPanel("two-cars", { size: PHONE, safe: true, before: () => { document.documentElement.style.setProperty("--app-safe-area-inset-top", "47px"); document.documentElement.style.setProperty("--app-safe-area-inset-bottom", "30px"); history.replaceState(null, "", "?home"); } }, async ({ page }) => {
      if (classic) {
        await page.evaluate(() => window.harness.panel._setLayout("classic"));
        await page.waitForFunction(() => window.harness.panel.hasAttribute("classic"));
      }
      const layout = classic ? "Classic" : "EV Planner";
      for (const sel of [".bar .brand", ".bar .prof", ".home-go"]) {
        const top = await topOf(page, sel);
        assert.ok(top >= 47 && top < 94, `${layout}: ${sel} below the status bar, not twice (${top})`);
      }
      if (classic) {
        // Classic's tab bar on a phone lies at the bottom, above the system's bar (GitHub #40).
        const pad = await page.evaluate(() => parseFloat(getComputedStyle(window.harness.panel.shadowRoot.querySelector("nav.tabs")).paddingBottom));
        assert.ok(pad >= 30, `Classic's tabs above the system's bar (${pad})`);
      }
      // The profile's menu opens under the status bar's height too.
      await page.locator("ev-planner-panel .bar .prof").first().click();
      const menu = await page.evaluate(() => {
        const m = window.harness.panel.shadowRoot.querySelector(".prof-menu");
        const first = m.querySelector("button");
        return Math.round(first.getBoundingClientRect().top);
      });
      assert.ok(menu >= 47, `${layout}: the menu's first item below the status bar (${menu})`);
    });
  }
  // Not registered (Home Assistant before 2026.9): Home Assistant pads the panel's box itself, so the panel adds nothing.
  for (const classic of [false, true]) {
    const tops = [];
    for (const insets of [false, true]) {
      await withPanel("two-cars", { size: PHONE, before: insets ? INSETS : undefined }, async ({ page }) => {
        if (classic) {
          await page.evaluate(() => window.harness.panel._setLayout("classic"));
          await page.waitForFunction(() => window.harness.panel.hasAttribute("classic"));
        }
        tops.push(await topOf(page, ".bar .brand"));
      });
    }
    assert.equal(tops[1], tops[0], `${classic ? "Classic" : "EV Planner"} unregistered: the same top with the insets as without`);
  }
  // The home-screen app (app.html): its page gives the inset itself; the panel adds nothing to it.
  await withPanel("two-cars", { size: PHONE, before: INSETS }, async ({ page }) => {
    await page.evaluate(() => {
      const panel = window.harness.panel;
      panel.setAttribute("app", "");
      panel.style.setProperty("--evp-safe-top", "40px");
    });
    const top = await topOf(page, ".bar .brand");
    assert.ok(top >= 40 && top < 80, `the app: below its own inset, once (${top})`);
  });
});

test("the button back to Home Assistant is on every page and tab once it is shown (2.5.0b107)", async () => {
  const state = fixture("two-chargers");
  for (const classic of [false, true]) {
    await withPanel(state, { size: PHONE, safe: true, before: () => history.replaceState(null, "", "?home") }, async ({ page }) => {
      if (classic) {
        await page.evaluate(() => window.harness.panel._setLayout("classic"));
        await page.waitForFunction(() => window.harness.panel.hasAttribute("classic"));
      }
      const tappable = () =>
        page.evaluate(() => {
          const root = window.harness.panel.shadowRoot;
          return [...root.querySelectorAll(".home-go")].some((el) => {
            const box = el.getBoundingClientRect();
            if (!box.width) return false;
            const hit = root.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
            return Boolean(hit && el.contains(hit));
          });
        });
      const paths = ["", "/car/" + state.vehicles[0].id, "/charger/" + state.chargers[0].id, "/guest", "/history", "/settings"];
      for (const path of paths) {
        await page.evaluate((p) => window.harness.panel._applyPath(p), path);
        await page.waitForTimeout(150);
        assert.ok(await tappable(), `${classic ? "Classic" : "EV Planner"}: on ${path || "the first page"}`);
      }
      for (const tab of ["front", "home", "cars", "learn", "past", "guest", "settings"]) {
        await page.evaluate((t) => window.harness.panel._setTab(t), tab);
        await page.waitForTimeout(150);
        assert.ok(await tappable(), `${classic ? "Classic" : "EV Planner"}: on the tab ${tab}`);
      }
      if (!classic) {
        // Look as a page: its top hides the bar on a phone, and has the button of its own.
        await page.evaluate(() => { const p = window.harness.panel; p._setTab("settings"); p._sheet = "look"; p._render(); });
        await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-top.look"));
        assert.ok(await tappable(), "on Look");
        await page.locator('ev-planner-panel .x-lookrow [data-act="ha-home"]').click();
        assert.equal(await page.evaluate(() => location.pathname), "/", "it goes to Home Assistant's front page");
      }
    });
  }
});

test("in the companion app the button back to Home Assistant comes only with ?home; elsewhere also with the sidebar hidden (2.5.0b107)", async () => {
  const shown = async (options) => {
    let out = null;
    await withPanel("two-cars", { size: PHONE, ...options }, async ({ page }) => {
      out = await page.evaluate(() => Boolean(window.harness.panel.shadowRoot.querySelector(".home-go")));
    });
    return out;
  };
  const android = () => { window.externalApp = { getExternalAuth() {} }; };
  const ios = () => { window.webkit = { messageHandlers: { getExternalAuth: { postMessage() {} } } }; };
  assert.equal(await shown({ before: android, hass: { dockedSidebar: "always_hidden" } }), false, "Android's app, the sidebar hidden");
  assert.equal(await shown({ before: ios, hass: { kioskMode: true } }), false, "iOS's app as a kiosk");
  assert.equal(await shown({ before: () => { window.externalApp = { getExternalAuth() {} }; history.replaceState(null, "", "?home"); } }), true, "Android's app with ?home");
  assert.equal(await shown({ before: () => { window.webkit = { messageHandlers: { getExternalAuth: { postMessage() {} } } }; history.replaceState(null, "", "?home"); } }), true, "iOS's app with ?home");
  assert.equal(await shown({ hass: { dockedSidebar: "always_hidden" } }), true, "a browser with the sidebar hidden, as before");
  assert.equal(await shown({ hass: { kioskMode: true } }), true, "a browser as a kiosk, as before");
  assert.equal(await shown({}), false, "a browser, nothing asked");
});

test("the quick button is on every page, opens with the car whose page it is, and Klar kl. can ask for the climate", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.climate = { entity: "climate.tesla", on: false, inside: 14, outside: 4 };
  car.settings = { ...car.settings, climate_temperature: 20.5 };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    for (const tab of ["home", "cars", "past"]) {
      await tap(`.tabs button[data-tab="${tab}"]`);
      assert.equal(await read(".qfab", "hidden"), null, `the quick button on ${tab}`);
    }
    await tap('.tabs button[data-tab="cars"]');
    await tap('.x-tn-car[data-id="tesla_model_y"]');
    assert.equal(await read(".qfab", "hidden"), null, "the quick button on a car's page");
    await tap(".qfab");
    assert.equal(await read('.x-quick [data-q="pick"][data-id="tesla_model_y"]', "aria-pressed"), "true", "the car of the page is picked");
    await tap('.x-quick [data-tab-q="ready"]');
    assert.match(await read(".x-quick .x-qother span"), /Andet/, "the other time is a word until one is chosen");
    assert.match(await read('.x-quick [data-q="ready-clim"]'), /Klima til afgang/);
    await tap('.x-quick [data-q="ready-clim"]');
    assert.equal(await read('.x-quick [data-q="ready-clim"]', "aria-pressed"), "true");
    await tap('.x-quick [data-q="save"]');
    await waitForCall("vehicle_trip");
    assert.equal((await calls("vehicle_trip")).at(-1).climate, 20.5);
  });
});

test("press and hold on a chart shows the value under the finger; a car's chart shows its charge windows", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, read }) => {
    const hold = async (sel) => {
      const box = await page.evaluate((s) => { const el = window.harness.panel.shadowRoot.querySelector(s); el.scrollIntoView({ block: "center" }); const r = el.getBoundingClientRect(); return [r.x + r.width * 0.4, r.y + r.height / 2]; }, sel);
      await page.mouse.move(box[0], box[1]);
      await page.mouse.down();
      // The tip comes at once; a busy machine (the wheel's module loading beside it) may take a moment.
      await page.waitForFunction((q) => window.harness.panel.shadowRoot.querySelector(q)?.textContent.trim(), `${sel} .x-tip`, { timeout: 3000 }).catch(() => null);
      const tip = await read(`${sel} .x-tip`);
      await page.mouse.up();
      return tip;
    };
    // Forside's wheel fetches its module first; the charts are held once it has arrived.
    await page.waitForFunction(() => customElements.get("ev-planner-wheel"), null, { timeout: 8000 });
    await tap('.tabs button[data-tab="cars"]');
    assert.match(await hold(".x-strip[data-scrub]"), /\d\d[.:]\d\d.*kr/, "tonight's prices");
    assert.match(await hold('.x-graph[data-scrub="week"]'), /\d\d[.:]\d\d.*%/, "the cars' week, with each car's battery");
    await tap('.x-tn-car[data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('.x-pchart[data-scrub="car"]'), null, { timeout: 5000 });
    assert.match(await hold('.x-pchart[data-scrub="car"]'), /\d\d[.:]\d\d.*kr/, "the car's prices");
    const wins = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-pchart .x-cwin b")].map((b) => b.textContent));
    assert.ok(wins.length >= 1 && wins.every((w) => /\d\d[.:]\d\d–\d\d[.:]\d\d/.test(w)), `the charge windows: ${wins}`);
  });
});

test("with a one-off departure, tonight follows the car's own plan, not the week plan that does not know it", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const charge = (start, end, kwh) => ({ start, end, kwh, cost: kwh, price: 1, why: "cheap", level: 80, guess: false, from: 0, to: 1 });
  state.settings = { ...state.settings, insight: true, insight_use: true };
  state.week = { start: "2026-11-10T21:00:00+01:00", groups: [[a, b]], cars: { [a]: { charges: [], target: 60, steer: true }, [b]: { charges: [charge("2026-11-11T09:00:00+01:00", "2026-11-11T15:00:00+01:00", 30)], target: 100, steer: true } } };
  const tesla = state.vehicles.find((v) => v.id === b);
  tesla.deadline = "2026-11-11T09:00:00+01:00";
  tesla.trip = { kind: "once", at: tesla.deadline, target: 100, day: "2026-11-11" };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    const text = await page.locator("ev-planner-panel .x-tn").innerText();
    assert.match(text, /21[.:]?00?–02|21–02|21–03/, "the car's own plan (21:00–02:30)");
    assert.doesNotMatch(text, /09–15/, "not the week plan's charge after the departure");
  });
});

test("Test opsætning: an administrator runs the checks and sees each with its line and a ? (2.5.0b70)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall, push, state }) => {
    await page.evaluate(() => window.harness.panel._setTab("settings"));
    await tap('[data-act="tile"][data-tile="selftest"]');
    await tap('[data-act="st-run"]');
    await waitForCall("selftest");
    assert.equal((await calls("selftest"))[0].live, false);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelectorAll(".st-list .st-row").length === 3);
    const lines = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".st-list .st-text")].map((el) => el.textContent));
    assert.deepEqual(lines, ["Carport: answers", "Tesla Model Y: SoC is 13 h old", "No prices for today"]);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".st-list .st-fail").length), 1);
    // "?" explains the check.
    await tap('.st-list .st-fail [data-act="help"]');
    assert.match(await read(".st-list .help-pop"), /prices for today/);
    // The live test asks first.
    await tap('[data-act="st-live"]');
    assert.ok(await read(".st-confirm"));
    await tap('[data-act="st-live-yes"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/selftest").length === 2);
    assert.equal((await calls("selftest"))[1].live, true);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelectorAll(".st-list .st-row").length === 4);
    // A failed test is a card on Forside, to the test.
    await push({ ...state, selftest: { at: state.now, state: "fail", running: false, checks: [{ key: "prices", state: "fail", vars: { why: "no_today" } }] } });
    await page.evaluate(() => window.harness.panel._setTab("front"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="st-open"]'));
    assert.match(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-act="st-open"]').closest(".x-issue").textContent), /setup has a problem/);
  });
});

/* Two chargers and two cars (2.5.0b87): each car hangs on its own charger in the clock, also before EV Planner has
   found out which is where; a car at the summer house's charger is "i Sommerhus", not "ude"; a third car is "+1". */
test("the car's page has the Forside clock with the car alone on it (2.5.0b88)", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap, state }) => {
    const tesla = state.vehicles[1];
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${tesla.id}"]`);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-carwheel ev-planner-wheel")?.shadowRoot?.querySelector(".tag"));
    const model = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-carwheel ev-planner-wheel").m);
    assert.deepEqual(model.cars.map((c) => c.id), [tesla.id], "the car alone");
    assert.equal(model.chargers, 1);
    const tags = await page.locator("ev-planner-panel .x-carwheel ev-planner-wheel .tag").allInnerTexts();
    assert.equal(tags.length, 1);
    assert.match(tags[0], /TESLA|Tesla/);
    // The other car's page: the same clock with that car.
    await page.evaluate((id) => window.harness.panel._openCar(id), state.vehicles[0].id);
    await page.waitForFunction((id) => window.harness.panel.shadowRoot.querySelector(".x-carwheel ev-planner-wheel")?.m?.cars?.[0]?.id === id, state.vehicles[0].id);
    // Forside keeps both.
    await page.evaluate(() => window.harness.panel._setTab("front"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-wheel-card ev-planner-wheel")?.m?.cars?.length === 2);
  });
});

test("two chargers and two cars are drawn each at its own charger, in light and dark", async () => {
  const situations = {
    "both plugged, not found yet": (s) => { for (const v of s.vehicles) Object.assign(v, { connected: true, charger: null }); },
    "one at each": (s) => { Object.assign(s.vehicles[0], { connected: true, charger: { id: "carport", name: "Carport" } }); Object.assign(s.vehicles[1], { connected: true, charger: { id: "garage", name: "Garage" } }); },
    "only one plugged": (s) => { Object.assign(s.vehicles[0], { connected: false, charger: null }); Object.assign(s.vehicles[1], { connected: true, charger: { id: "garage", name: "Garage" } }); },
    "one at the summer house": (s) => { Object.assign(s.vehicles[0], { connected: true, home: false, charger: { id: "cabin", name: "Skur" } }); },
  };
  for (const dark of [false, true]) {
    for (const [name, set] of Object.entries(situations)) {
      const state = fixture("two-chargers");
      set(state);
      await withPanel(state, { size: PHONE, lang: "da", dark }, async ({ page }) => {
        await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel")?.shadowRoot?.querySelector(".tag"));
        const model = await page.evaluate(() => window.harness.panel._xWheelModel("cars"));
        assert.equal(model.chargers, 2, name);
        const at = Object.fromEntries(model.cars.map((c) => [c.id, c.charger]));
        if (name === "both plugged, not found yet") assert.deepEqual(Object.values(at).sort(), [0, 1], `${name}: one charger each`);
        if (name === "one at each") assert.deepEqual([at[state.vehicles[0].id], at[state.vehicles[1].id]], [1, 0], name);
        if (name === "one at the summer house") {
          assert.equal(model.cars.find((c) => c.id === state.vehicles[0].id).place, "Sommerhus");
          const tags = await page.locator("ev-planner-panel ev-planner-wheel .tag").allInnerTexts();
          assert.ok(tags.some((t) => /i Sommerhus/.test(t)), tags.join(" | "));
        }
        // The pictures to look at, when asked for (EVP_PICTURES=folder).
        if (process.env.EVP_PICTURES) await page.screenshot({ path: `${process.env.EVP_PICTURES}/two-chargers-${dark ? "dark" : "light"}-${name.replace(/\W+/g, "-")}.png` });
      });
    }
  }
  // A third car at home: "+1 bil" on the clock.
  const three = fixture("two-chargers");
  three.vehicles.push({ ...three.vehicles[0], id: "kia", name: "Kia EV3" });
  await withPanel(three, { size: PHONE, lang: "da" }, async ({ page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-wheel")?.shadowRoot?.querySelector(".tag"));
    assert.equal((await page.evaluate(() => window.harness.panel._xWheelModel("cars"))).more, 1);
    assert.equal(await page.locator("ev-planner-panel ev-planner-wheel .more").innerText(), "+1 bil");
  });
});

test("a warning on Forside lies under the clock, not hidden behind it (2.5.0b86)", async () => {
  const state = fixture("two-cars");
  const tesla = state.vehicles[1];
  tesla.plan = { ...tesla.plan, short: true, end_soc: 19 };
  tesla.target = 90;
  await withPanel(state, { size: PHONE }, async ({ page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-front .x-issue"));
    const boxes = await page.evaluate(() => {
      const root = window.harness.panel.shadowRoot;
      const r = (s) => root.querySelector(s).getBoundingClientRect();
      return { issue: r(".x-front .x-issue"), clock: r(".x-front .x-lift") };
    });
    assert.ok(boxes.issue.top >= boxes.clock.bottom - 1, `the warning (${boxes.issue.top}) under the clock (${boxes.clock.bottom})`);
  });
  // Short, but the plan gets it to its target after all: no warning.
  const after = fixture("two-cars");
  after.vehicles[1].plan = { ...after.vehicles[1].plan, short: true, end_soc: 19 };
  after.vehicles[1].target = 18;
  await withPanel(after, { size: PHONE }, async ({ page }) => {
    await page.waitForTimeout(300);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-front .x-issue").length), 0);
  });
});

test("Test opsætning says which of a charger's entities does not answer, and uses the new one in a tap (2.5.0b84)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => {
      window.harness.selftest = { at: "2026-11-10T21:40:00+01:00", state: "fail", live: false, auto: false, checks: [
        { key: "charger", state: "fail", name: "Garage", vars: { missing: 0, silent: 1, count: 4, charger: "garage_id", bad: [
          { role: "current", entity: "number.box_max_current", name: "Box max current", state: "unavailable", choices: [{ entity: "number.box_charger_max_current", name: "Box charger max current" }] },
        ] } },
      ] };
      window.harness.panel._setTab("settings");
    });
    await tap('[data-act="tile"][data-tile="selftest"]');
    await tap('[data-act="st-run"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".st-list .st-fail"));
    await tap('.st-list .st-fail [data-act="help"]');
    const text = await read(".st-list .st-bad");
    assert.match(text, /Current: Box max current/);
    assert.match(text, /number\.box_max_current/);
    assert.match(text, /does not answer/);
    await tap('.st-bad [data-act="st-swap"]');
    await waitForCall("charger_entity");
    const call = (await calls("charger_entity"))[0];
    assert.deepEqual([call.charger, call.role, call.entity_id], ["garage_id", "current", "number.box_charger_max_current"]);
  });
});

test("Test opsætning fails on a plug state EV Planner does not know, and Ret puts it right in a tap (2.5.2b30)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => {
      window.harness.selftest = { at: "2026-12-20T21:40:00+01:00", state: "fail", live: false, auto: false, checks: [
        { key: "car_plug_states", state: "fail", name: "Mercedes", vars: { states: "5", finding: "car_plug_states:mercedes" } },
        { key: "car_plug", state: "warn", name: "Mercedes", vars: { better: "Charge Coupler AC Status", finding: "car_plug:mercedes" } },
      ] };
      window.harness.panel._setTab("settings");
    });
    await tap('[data-act="tile"][data-tile="selftest"]');
    await tap('[data-act="st-run"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".st-list .st-fail"));
    assert.match(await read(".st-list .st-fail .st-text"), /Mercedes: .* 5/);
    assert.match(await read(".st-list .st-warn"), /Charge Coupler AC Status/);
    await tap('.st-list .st-fail [data-act="st-fix"]');
    await waitForCall("check");
    const call = (await calls("check"))[0];
    assert.deepEqual([call.finding, call.action], ["car_plug_states:mercedes", "fix"]);
  });
});

test("the car in 3D on its page, and its own photo instead when the car is shown by its photo (2.5.0b71)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => {
      const p = window.harness.panel;
      return p.shadowRoot.querySelector(".x-car3d .x-c3d-canvas") || p.shadowRoot.querySelector(".x-car3d .x-carimg");
    });
    // Drawn again with new figures: the same canvas, not a new one each time.
    const first = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-car3d canvas, .x-car3d .x-carimg").tagName);
    await page.evaluate(() => window.harness.push({ ...window.harness.state }));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-car3d canvas").length), first === "CANVAS" ? 1 : 0);
  });
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.settings = { ...car.settings, body: "photo" };
  car.image = "/frontend/cars/sedan-white.webp";
  await withPanel(state, { size: PHONE }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-car3d .x-carimg.photo"));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-car3d canvas").length), 0);
  });
});

test("settings checks: yellow cards on Forside, two and +n, a fix in one tap with Fortryd, and Skjul (2.5.0b73)", async () => {
  const state = fixture("two-cars");
  state.checks = [
    { id: "limit_low:tesla_model_y", key: "limit_low", subject: "tesla_model_y", vars: { car: "Tesla", limit: 80, target: 90, to: 90 }, fix: { kind: "car_limit", value: 90 } },
    { id: "no_prices:", key: "no_prices", subject: null, vars: {}, fix: { kind: "open_setup" } },
    { id: "soc_silent:renault", key: "soc_silent", subject: "renault", vars: { car: "Renault", hours: 30 }, fix: null },
  ];
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._setTab("front"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelectorAll(".x-check").length === 2);
    assert.match(await read(".x-check .x-ck-line"), /Tesla: the car's limit is 80 %, the target is 90 %/);
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-check a[href*="integrations"]')), "no prices: to the setup");
    await tap('[data-act="ck-more"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelectorAll(".x-check").length === 3);
    await tap('[data-act="ck-fix"][data-id="limit_low:tesla_model_y"]');
    await waitForCall("check");
    assert.deepEqual((await calls("check"))[0], { type: "ev_household_planner/check", finding: "limit_low:tesla_model_y", action: "fix", entry_id: state.entry_id });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".toast .toast-act"));
    await tap(".toast .toast-act");
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/check").length === 2);
    assert.equal((await calls("check"))[1].action, "undo");
    await tap('[data-act="ck-hide"][data-id="soc_silent:renault"]');
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/check").length === 3);
    assert.equal((await calls("check"))[2].action, "hide");
  });
});

test("the battery's size learned from charges: a card under Lært and a suggestion that is only made with a tap (2.5.0b76)", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  car.capacity_learned = { kwh: 72.1, n: 5 };
  state.checks = [
    { id: "capacity:tesla_model_y", key: "capacity", subject: "tesla_model_y", vars: { car: "Tesla", kwh: 72, have: 77, n: 5 }, fix: { kind: "vehicle", changes: { capacity: 72.1 } } },
  ];
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._setTab("front"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-check"));
    assert.match(await read(".x-check .x-ck-line"), /Tesla looks to have 72 kWh, not 77 kWh/);
    assert.match(await read('[data-act="ck-fix"][data-id="capacity:tesla_model_y"]'), /Use 72 kWh/);
    const learned = await page.evaluate(() => {
      const p = window.harness.panel;
      return p._learnedCarHtml(p._state.vehicles.find((v) => v.id === "tesla_model_y"));
    });
    assert.match(learned, /learn-capacity/);
    assert.match(learned, /about 72 kWh/);
    assert.match(learned, /learned from 5 charges/);
    await tap('[data-act="ck-fix"][data-id="capacity:tesla_model_y"]');
    await waitForCall("check");
    assert.equal((await calls("check"))[0].action, "fix");
  });
});

test("Steder: the car in the house meter, Auto with what was learned, Ja and Nej (2.5.0b77)", async () => {
  const state = fixture("two-cars");
  state.home = { grid_kw: 1.2, solar_kw: null, battery_kw: null, cars_kw: 0, house_kw: 1.2, house_includes_cars: false, house_meter_learned: false, devices: [], history: false };
  state.checks = [{ id: "house_meter:", key: "house_meter", subject: null, vars: { includes: false }, fix: null }];
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._setTab("front"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-check"));
    assert.match(await read(".x-check .x-ck-line"), /The house meter does not count the car/);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll('.x-check [data-act="ck-fix"]').length), 0, "only to know: no fix");
    await page.evaluate(() => window.harness.panel._setTab("settings"));
    await tap('[data-act="tile"][data-tile="places"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="hh-set"][data-value="auto"]'));
    assert.match(await read('[data-act="hh-set"][data-value="auto"]'), /Auto \(no\)/);
    await tap('[data-act="hh-set"][data-value="yes"]');
    await waitForCall("settings");
    assert.deepEqual((await calls("settings"))[0].settings, { house_includes_cars: "yes" });
  });
});

test("Steder: Pause by current limit only for an Easee charger with a current, off until it is switched on (2.5.0b109)", async () => {
  const state = fixture("two-chargers");
  state.chargers = state.chargers.map((c) => ({ ...c, easee_current: c.id === "garage" }));
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._setTab("settings"));
    await tap('[data-act="tile"][data-tile="places"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="pause-current"]'));
    const ids = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('[data-act="pause-current"]')].map((b) => b.dataset.id));
    assert.deepEqual(ids, ["garage"], "only the Easee charger with a current");
    assert.equal(await read('[data-act="pause-current"][data-id="garage"]', "aria-checked"), "false", "off by default");
    assert.equal(await read('[data-act="pause-current"][data-id="garage"]', "aria-label"), "Pause med strømgrænse · Garage");
    // The explanation is behind the "?".
    assert.equal(await read(".help-pop"), null);
    await tap('[data-act="help"][data-help="pause-current-garage"]');
    assert.match(await read(".help-pop"), /0 A/);
    await tap('[data-act="pause-current"][data-id="garage"]');
    await waitForCall("settings");
    assert.deepEqual((await calls("settings")).at(-1).settings, { pause_by_current: ["garage"] });
    assert.equal(await read('[data-act="pause-current"][data-id="garage"]', "aria-checked"), "true");
  });
  // No Easee charger with a current: nothing to choose.
  await withPanel("two-chargers", { size: PHONE }, async ({ page, tap }) => {
    await page.evaluate(() => window.harness.panel._setTab("settings"));
    await tap('[data-act="tile"][data-tile="places"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="place-set"]'));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll('[data-act="pause-current"]').length), 0);
  });
});

test("Få hjælp from the profile menu: a line, the package with its code, what is sent, and GitHub (2.5.0b78)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._xSetOpen("help"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("#help-text"));
    await page.evaluate(() => {
      const el = window.harness.panel.shadowRoot.querySelector("#help-text");
      el.value = "It does not charge";
      el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    });
    await tap('[data-act="help-make"]');
    await waitForCall("help_bundle");
    assert.equal((await calls("help_bundle"))[0].message, "It does not charge");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".hp-code b"));
    assert.equal(await read(".hp-code b"), "EVP-7K3Q");
    assert.match(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-act="help-github"]').href), /github\.com\/Dinnsen\/ha-ev-planner\/issues\/new/);
    await tap('[data-act="help-show"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".hp-pre"));
    assert.match(await read(".hp-pre"), /It does not charge/);
  });
});

test("Få hjælp sends by itself when it is set up, with the full log when ticked, and shows the answers (2.5.0b79)", async () => {
  const state = fixture("two-cars");
  state.config = { ...state.config, help_send: true };
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => {
      window.harness.helpSent = [{ reference: "EVP-AAAA", at: "2026-11-20T10:00:00Z", state: "open", replies: [{ at: "2026-11-21T08:00:00Z", text: "Try a new cable" }], new: 1 }];
      window.harness.panel._xSetOpen("help");
    });
    await waitForCall("help_replies");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".hp-item.new .hp-reply"));
    assert.match(await read(".hp-item .hp-reply"), /Try a new cable/);
    await tap("#help-full");
    await tap('[data-act="help-make"]');
    await waitForCall("help_bundle");
    assert.equal((await calls("help_bundle"))[0].full_log, true);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="help-send"]'));
    // Every button has its icon and its words (2.5.0b81: "undefined" stood on two of them).
    assert.doesNotMatch(await read(".hp-acts"), /undefined/);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".hp-acts svg").length), 2);
    assert.match(await read(".hp-gh"), /public issue on GitHub/);
    await tap('[data-act="help-send"]');
    await waitForCall("help_send");
    const sent = (await calls("help_send"))[0];
    assert.equal(sent.reference, "EVP-7K3Q");
    assert.equal(sent.full_log, true);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".hp-done"));
    assert.match(await read(".hp-done"), /EVP-7K3Q/);
  });
});

test("the 3D car turns without going to the next page; the name is on one line (2.5.0b79)", async () => {
  await withPanel("two-cars", { size: PHONE }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-car3d"));
    const h1 = await page.evaluate(() => { const el = window.harness.panel.shadowRoot.querySelector(".x-top.small.sub .x-title h1"); return [el.scrollWidth <= el.clientWidth + 1, getComputedStyle(el).whiteSpace]; });
    assert.deepEqual(h1, [true, "nowrap"]);
    const box = await page.evaluate(() => { const r = window.harness.panel.shadowRoot.querySelector(".x-car3d").getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
    await page.mouse.move(box.x + 80, box.y);
    await page.mouse.down();
    await page.mouse.move(box.x - 120, box.y, { steps: 8 });
    await page.mouse.up();
    await page.waitForTimeout(400);
    assert.equal(await page.evaluate(() => window.harness.panel._carId), "tesla_model_y");
  });
});

/* PLANREGLER.md, rules 3 and 5 (2.5.0b82): one plan, said the same way everywhere. */
function steeredTesla(level = 80) {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const charge = (start, end, kwh, lvl) => ({ start, end, kwh, cost: kwh, price: 1, why: "need", level: lvl, guess: false, from: 0, to: 1 });
  state.settings = { ...state.settings, insight: true, insight_use: true };
  state.week = { start: "2026-11-10T21:00:00+01:00", groups: [[a, b]], cars: { [a]: { charges: [], target: 60, steer: true }, [b]: { charges: [charge("2026-11-11T03:00:00+01:00", "2026-11-11T06:00:00+01:00", 20, level)], target: level, steer: true } } };
  const tesla = state.vehicles.find((v) => v.id === b);
  tesla.plan = null;
  tesla.deadline = "2026-11-11T07:00:00+01:00";
  tesla.target = level;
  tesla.trip = null;
  Object.assign(tesla, { charging: false, control: "pause", status: "waiting", reason: "waiting", session: null });
  return { state, tesla };
}

test("the same next charge on Forside, the car's page and I aften", async () => {
  const { state, tesla } = steeredTesla();
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    const note = await page.evaluate((id) => { const p = window.harness.panel; return p._xCarNote(p._state.vehicles.find((v) => v.id === id)).text; }, tesla.id);
    assert.match(note, /03–06/, `Forside: ${note}`);
    await tap('.tabs button[data-tab="cars"]');
    assert.match(await page.locator("ev-planner-panel .x-tn").innerText(), /03–06/, "I aften");
    await page.evaluate((id) => window.harness.panel._openCar(id), tesla.id);
    await page.waitForTimeout(300);
    const text = await page.evaluate(() => window.harness.panel.shadowRoot.textContent);
    assert.match(text, /03–06/, "the car's page");
    assert.doesNotMatch(text, /06[.:]15–06[.:]30|06[.:]27/, "no charge of its own besides the week plan's");
  });
});

/* This morning's case (24/11, 08.16): both cars out, the Tesla has the night (00–06 to its Fast 100 %) and a short
   trip at 16, the Zoe a day charge 12–13. */
function morningCase() {
  const state = fixture("two-cars");
  state.now = "2026-11-10T08:16:00+01:00";
  const [zoe, tesla] = state.vehicles;
  const charge = (start, end, lvl) => ({ start, end, kwh: 10, cost: 10, price: 1, why: "need", level: lvl, guess: false, from: 0, to: 1 });
  state.settings = { ...state.settings, insight: true, insight_use: true, insight_window: true, insight_from: "20:00", insight_to: "07:00" };
  state.week = { start: "2026-11-10T08:00:00+01:00", groups: [[zoe.id, tesla.id]], cars: {
    [zoe.id]: { charges: [charge("2026-11-10T12:00:00+01:00", "2026-11-10T13:00:00+01:00", 36)], target: 36, steer: true },
    [tesla.id]: { charges: [charge("2026-11-10T15:00:00+01:00", "2026-11-10T16:00:00+01:00", 20), charge("2026-11-11T00:00:00+01:00", "2026-11-11T06:00:00+01:00", 100)], target: 20, steer: true },
  } };
  for (const v of [zoe, tesla]) Object.assign(v, { connected: false, home: false, at_home: false, charging: false, plan: null, trip: null, session: null });
  Object.assign(zoe, { deadline: "2026-11-11T07:00:00+01:00", target: 36 });
  Object.assign(tesla, { deadline: "2026-11-10T16:00:00+01:00", target: 20 });
  tesla.settings = { ...tesla.settings, use_ready_by: true, ready_by: "07:00", day_targets: { wed: 100 }, day_fixed: ["wed"] };
  zoe.settings = { ...zoe.settings, use_ready_by: true, ready_by: "07:00" };
  return { state, zoe, tesla };
}

test("I aften tells the night, each car its next departure, and today's goal after the morning (2.5.0b84)", async () => {
  const { state, zoe, tesla } = morningCase();
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    const head = await page.locator("ev-planner-panel .x-tn .x-tn-h").innerText();
    assert.match(head, /Tesla Model Y/, head);
    assert.match(head, /når den kommer hjem/, head);
    assert.match(head, /i nat 00–06/, head);
    assert.doesNotMatch(head, /12–13|Zoe/, head);
    const card = await page.locator("ev-planner-panel .x-tn").innerText();
    assert.match(card, /Renault Zoe lader 12–13, når den er hjemme\./, card);
    assert.match(card, /Tesla Model Y lader 15–16/, card);
    assert.match(card, /lader kl\. 00–06/, "the prices say the night's charge");
    // Each car: its next departure in the week plan, the Tesla's short trip under it.
    const tag = await page.locator(`ev-planner-panel .x-tn-car[data-id="${tesla.id}"] .x-tag`).innerText();
    assert.match(tag, /100 %/, tag);
    assert.match(tag, /først 20 % kl\. 16[.:]00/, tag);
    assert.match(await page.locator(`ev-planner-panel .x-tn-car[data-id="${zoe.id}"] .x-tag`).innerText(), /36 %/);
    // Today after the morning: the Tesla's goal at 16, the Zoe's day is done.
    const today = (id) => page.locator(`ev-planner-panel .x-cell[data-id="${id}"][data-k="0"]`).innerText();
    const t = await today(tesla.id);
    assert.match(t, /16[.:]00/, t);
    assert.match(t, /✦20/, t);
    assert.match(await today(zoe.id), /kørt/);
  });
});

/* 1/12 15.13: the Tesla's night to 100 % is two periods of one charge, 23.00–23.30 and 00.00–05.00 (the half hour
   before midnight is dearer). I aften said "i nat 23.00–23.30" and "Så har den 28 %", and the departure "lader
   23:00–23:30", as if the night were its first period (2.5.1b1). */
test("a night's charge in two periods is told as one: I aften, the departures and the clock (2.5.1b1)", async () => {
  const { state, tesla } = morningCase();
  state.now = "2026-11-10T15:13:00+01:00";
  const piece = (start, end, kwh, lvl) => ({ start, end, kwh, cost: kwh * 1.9, price: 1.9, why: "need", level: lvl, guess: false, from: 8, to: 9, run: 8 });
  state.week.cars[tesla.id].charges = [
    piece("2026-11-10T23:00:00+01:00", "2026-11-10T23:30:00+01:00", 4.4, 27.8),
    piece("2026-11-11T00:00:00+01:00", "2026-11-11T05:00:00+01:00", 43.9, 100),
  ];
  Object.assign(tesla, { deadline: "2026-11-11T07:00:00+01:00", target: 100, soc: 20 });
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    const card = await page.locator("ev-planner-panel .x-tn").innerText();
    assert.match(card, /i nat 23(?:[.:]00)?–05/, card);
    assert.match(card, /100 %/, card);
    assert.doesNotMatch(card, /23[.:]00–23[.:]30|28 %/, card);
    const next = await page.evaluate((id) => { const p = window.harness.panel; const c = p._nextCharge(p._state.vehicles.find((v) => v.id === id)); return [c.end, Math.round(c.kwh), c.soc]; }, tesla.id);
    assert.deepEqual(next, ["2026-11-11T05:00:00+01:00", 48, 100]);
    await page.evaluate((id) => window.harness.panel._openCar(id), tesla.id);
    await page.waitForTimeout(300);
    const text = await page.evaluate(() => window.harness.panel.shadowRoot.textContent);
    assert.doesNotMatch(text, /23[.:]00–23[.:]30/, "the car's page tells the charge as one");
  });
});

test("a Fast day the plan cannot reach says so", async () => {
  const { state, tesla } = steeredTesla(37);
  tesla.settings = { ...tesla.settings, schedule: { ...(tesla.settings?.schedule || {}), wed: "07:00" }, day_targets: { wed: 100 }, day_fixed: ["wed"], use_ready_by: true };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await page.evaluate((id) => window.harness.panel._openCar(id), tesla.id);
    await page.waitForTimeout(300);
    const text = await page.evaluate(() => window.harness.panel.shadowRoot.textContent);
    assert.match(text, /planen når kun ≈37 %/, "the wish and what the plan gets");
  });
});

test("on a PC in Home Assistant the pages' rail lies beside its sidebar, not under it (2.5.0b90)", async () => {
  await withPanel("two-cars", { size: { width: 1920, height: 1000 } }, async ({ page }) => {
    // Home Assistant's own sidebar: fixed at the left, the panel's box beside it.
    await page.evaluate(() => {
      const side = document.createElement("div");
      side.style.cssText = "position:fixed;left:0;top:0;bottom:0;width:256px;z-index:6;background:#1c1c1e";
      document.body.appendChild(side);
      const p = window.harness.panel;
      p.parentNode.style.paddingLeft = "256px";
      p.parentNode.style.boxSizing = "border-box";
      p._tab = "settings";
      p._render();
    });
    await page.waitForTimeout(400);
    const box = await page.evaluate(() => {
      const r = window.harness.panel.shadowRoot;
      const nav = r.querySelector("nav.tabs").getBoundingClientRect();
      const brand = r.querySelector(".bar .brand")?.getBoundingClientRect();
      return { nav: Math.round(nav.left), brand: brand ? Math.round(brand.left) : null, buttons: r.querySelectorAll("nav.tabs button").length };
    });
    assert.equal(box.nav, 256, "the rail begins where the panel begins");
    assert.ok(box.brand >= 256, "the brand is beside the sidebar");
    assert.ok(box.buttons >= 4);
  });
});

test("opened without a page in the address, the panel shows Forside, not a remembered Settings (2.5.0b90)", async () => {
  const state = fixture("two-cars");
  const opened = await openPage(browser, server.url, { now: state.now });
  try {
    const tab = await opened.page.evaluate(async (s) => {
      const h = window.harness;
      await h.mountPanel(s, { lang: "en" });
      h.panel.remove();
      localStorage.setItem("ev-planner-tab", "settings");
      const panel = document.createElement("ev-planner-panel");
      panel.panel = { config: { static_url: "/frontend", app_url: "/ev_planner_app", version: "test" } };
      panel.route = { prefix: "/ev-planner", path: "" };
      panel.hass = h.makeHass(s, { lang: "en" });
      document.body.appendChild(panel);
      h.panel = panel;
      return panel._tab;
    }, state);
    assert.equal(tab, "front");
  } finally {
    await opened.context.close();
  }
});

test("Hjælp og log is one place: a log package to send or save, with a name if one likes (2.5.0b90)", async () => {
  const state = fixture("two-cars");
  state.config = { ...state.config, help_send: true };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, calls, waitForCall }) => {
    await page.evaluate(() => window.harness.panel._xSetOpen("help"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("#help-name"));
    assert.match(await read('[data-act="help-make"]'), /Lav logpakke/);
    await page.evaluate(() => {
      const r = window.harness.panel.shadowRoot;
      for (const [id, value] of [["help-text", "Lader ikke"], ["help-name", "Jens"]]) {
        const el = r.querySelector(`#${id}`);
        el.value = value;
        el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      }
    });
    await tap('[data-act="help-make"]');
    await waitForCall("help_bundle");
    assert.equal((await calls("help_bundle"))[0].message, "Lader ikke\n\n— Jens");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-act="help-send"]'));
    assert.match(await read('[data-act="help-send"]'), /Send logpakke til udvikleren/);
    assert.match(await read('[data-act="help-share"]'), /Gem logpakke som fil/);
    // The big support file only with the full log ticked.
    assert.equal(await page.evaluate(() => !!window.harness.panel.shadowRoot.querySelector('[data-act="support-export"]')), false);
    // One tile in Settings, not two.
    const tiles = await page.evaluate(() => Object.keys(window.harness.panel._settingsSections?.() || {}));
    assert.ok(!tiles.includes("support"));
  });
});

test("on Pause the clock does not say it charges now, and the quick menu offers the departure's target (2.5.0b90)", async () => {
  const state = fixture("two-cars");
  const car = state.vehicles[0];
  car.mode = "pause";
  car.charging = false;
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page }) => {
    await page.evaluate((id) => { const p = window.harness.panel; p._tab = "cars"; p._carId = id; p._render(); }, car.id);
    await page.waitForTimeout(600);
    const text = await page.evaluate(() => {
      const host = window.harness.panel.shadowRoot.querySelector("ev-planner-wheel");
      return host?.shadowRoot?.textContent || "";
    });
    assert.doesNotMatch(text, /lader nu/);
    const to = await page.evaluate((id) => { const p = window.harness.panel; p._quick = { to: {} }; return p._xQuickTo(p._cars.find((v) => v.id === id)); }, car.id);
    assert.equal(to, Math.round(car.target));
  });
});

/* 2.5.0b97: the week views begin on Monday and can show the next week, only when Insight steers. */
const weekDays = (page, where) => page.evaluate((w) => [...window.harness.panel.shadowRoot.querySelectorAll(w)].map((e) => e.textContent.trim()), where);

test("without Insight Bilernes uge is seven days from today, with no week to choose", async () => {
  await withPanel("two-cars", PHONE, async ({ tap, page, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-week .x-days"));
    assert.deepEqual(await weekDays(page, ".x-week .x-days small"), ["10", "11", "12", "13", "14", "15", "16"]);
    assert.equal(await read(".x-wknav"), null);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-week .x-cell:disabled").length), 0);
  });
});

test("Insight steers: Bilernes uge and a car's departures show Monday to Sunday, and the next week", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, insight: true, insight_use: true };
  await withPanel(state, PHONE, async ({ tap, page, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-week .x-wknav"));
    // Tuesday 10 November 2026: the week is Monday 9 to Sunday 15, week 46.
    assert.deepEqual(await weekDays(page, ".x-week .x-days small"), ["9", "10", "11", "12", "13", "14", "15"]);
    assert.equal(await read(".x-week .x-days .today small"), "10");
    assert.match(await read(".x-week .x-wknav b"), /46/);
    // Monday has gone: its field is there, and cannot be changed. Today's can.
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-week .x-cell[data-k="-1"]').disabled), true);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-week .x-cell[data-k="0"]').disabled), false);
    await tap('.x-week .x-wknav button[data-d="1"]');
    assert.deepEqual(await weekDays(page, ".x-week .x-days small"), ["16", "17", "18", "19", "20", "21", "22"]);
    assert.match(await read(".x-week .x-wknav b"), /47/);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('.x-week .x-wknav button[data-d="1"]').disabled), true);
    // A day of the next week opens its editor like any other.
    await tap('.x-week .x-cell[data-k="6"]');
    assert.ok(await read(".x-week .x-ed"), "the editor of Monday the 16th");
    await tap('.x-week .x-wknav button[data-d="-1"]');
    assert.deepEqual(await weekDays(page, ".x-week .x-days small"), ["9", "10", "11", "12", "13", "14", "15"]);
    // The car's own page shows the same week.
    await tap(".x-week .x-wname");
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-page.view-now .x-deps-body .x-wkstrip"));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".x-deps-body .x-wkstrip .x-wk").length), 7);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-deps-body .x-wkstrip .x-wk").disabled), true);
    assert.match(await read(".x-deps-body .x-wknav b"), /46/);
  });
});

/* 2.5.0b99 (PLANREGLER.md, rule 16): Insight steers: the day is Insight's, without a departure, or a departure of
   one's own. A target belongs to a departure. */
test("Insight steers: a day is Insight's, without a departure, or a departure of one's own; a target belongs to a departure", async () => {
  const state = fixture("two-cars");
  state.settings = { ...state.settings, insight: true, insight_use: true };
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  // Thursday 12 November has no time of its own.
  car.settings = { ...car.settings, schedule: { ...(car.settings.schedule || {}), thu: "none" }, day_off: [], day_once: {} };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, calls }) => {
    const sets = () => page.evaluate(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length);
    const last = async () => (await calls("vehicle_set")).at(-1).settings;
    const kinds = () => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('.x-week .x-ed [data-act="x-kind"]')].map((b) => [b.dataset.value, b.textContent.trim(), b.classList.contains("on")]));
    const labels = () => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-week .x-ed .x-field > small")].map((el) => el.textContent));
    await tap('.tabs button[data-tab="cars"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-week .x-wknav"));
    await tap('[data-act="x-cell"][data-id="tesla_model_y"][data-k="2"]');
    // Insight's day: three choices, no target to set, and the scope beside them.
    assert.deepEqual((await kinds()).map((k) => [k[0], k[2]]), [["auto", true], ["off", false], ["other", false]]);
    assert.match((await kinds())[0][1], /Insight/);
    assert.equal((await kinds())[1][1], "Ingen afgang");
    assert.equal((await kinds())[2][1], "Afgang");
    assert.deepEqual(await labels(), ["Klar kl.", "Gælder"]);
    // No departure: for this date only, and Insight is told.
    await tap('.x-ed [data-act="x-kind"][data-value="off"]');
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type.endsWith("vehicle_set") && c.settings.day_off));
    let sent = await last();
    assert.deepEqual(sent.day_off, ["2026-11-12"]);
    assert.deepEqual(sent.day_once["2026-11-12"], { time: "none", target: null });
    assert.equal(await read('.x-week .x-cell[data-id="tesla_model_y"][data-k="2"] b'), "Ingen");
    assert.deepEqual((await kinds()).map((k) => k[2]), [false, true, false]);
    assert.deepEqual(await labels(), ["Klar kl.", "Gælder"]);
    // Every Thursday: the date's choice becomes the weekday's.
    let n = await sets();
    await tap('.x-ed [data-act="x-scope"][data-value="every"]');
    await page.waitForFunction((k) => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length > k, n);
    sent = await last();
    assert.deepEqual(sent.day_off, ["thu"]);
    assert.equal(sent.schedule.thu, "none");
    assert.equal(sent.day_once["2026-11-12"], undefined);
    // A departure of one's own: a time, and now a target can be set. It is the date's.
    n = await sets();
    await tap('.x-ed [data-act="x-kind"][data-value="other"]');
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type.endsWith("vehicle_set") && /^\d\d:\d\d$/.test(c.settings.day_once?.["2026-11-12"]?.time || "")));
    assert.deepEqual(await labels(), ["Klar kl.", "Mål", "Gælder"]);
    assert.deepEqual((await kinds()).map((k) => k[2]), [false, false, true]);
    const own = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('.x-week .x-ed [data-act="x-mode"]')].map((b) => b.textContent.trim()));
    assert.equal(own.length, 2);
    assert.equal(own[1], "Dit mål");
    // Back to Insight's day: the date is Insight's again, and not "Ingen afgang".
    n = await sets();
    await tap('.x-ed [data-act="x-kind"][data-value="auto"]');
    await page.waitForFunction((k) => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length > k, n);
    sent = await last();
    assert.deepEqual(sent.day_once["2026-11-12"], { time: "none", target: null });
    assert.ok(!sent.day_off.includes("2026-11-12"));
  });
});

test("without Insight the day's editor is as it was: no departure, the usual time, or another", async () => {
  await withPanel("two-cars", { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="x-cell"][data-id="tesla_model_y"][data-k="2"]');
    const kinds = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('.x-week .x-ed [data-act="x-kind"]')].map((b) => b.dataset.value));
    assert.deepEqual(kinds, ["none", "default", "other"]);
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-week").textContent.includes("Ingen afgang")), false);
  });
});

test("Insight steers: a day shows what the car has when it leaves, not what the last charge before it ended at", async () => {
  // 27/11: a Tesla charged to 100 % on Sunday stood with 100 on the days after, though it drives in between.
  const state = fixture("two-cars");
  const a = "tesla_model_y";
  const car = state.vehicles.find((v) => v.id === a);
  state.settings = { ...state.settings, insight: true, insight_use: true };
  car.settings = { ...car.settings, schedule: { ...(car.settings.schedule || {}), fri: "none" }, day_targets: {}, day_fixed: [], day_once: {}, day_off: [] };
  // Friday 13 November at noon (the household's clock): 63 hours into the week plan, three days from today.
  state.week = {
    start: "2026-11-10T21:00:00+01:00",
    groups: [[a]],
    cars: { [a]: {
      charges: [{ start: "2026-11-11T02:00:00+01:00", end: "2026-11-11T05:00:00+01:00", from: 5, to: 8, kwh: 30, cost: 20, price: 0.7, why: "need", level: 100, guess: false }],
      target: 100, steer: true, deadline: car.deadline, leaves: [{ hour: 63, day: 3, need: 12, level: 78.4 }],
    } },
  };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ tap, read }) => {
    await tap('.tabs button[data-tab="cars"]');
    assert.equal(await read(`.x-week .x-cell[data-id="${a}"][data-k="3"] b`), "✦78");
  });
});

test("Insight steers: the front page's departures show the week plan's learned departure, in italics with ✦", async () => {
  const state = fixture("two-cars");
  const a = "tesla_model_y";
  const car = state.vehicles.find((v) => v.id === a);
  state.settings = { ...state.settings, insight: true, insight_use: true };
  car.settings = { ...car.settings, use_ready_by: true, schedule: { mon: "none", tue: "none", wed: "none", thu: "none", fri: "none", sat: "none", sun: "none" }, day_targets: {}, day_fixed: [], day_once: {}, day_off: [] };
  state.week = {
    start: "2026-11-10T21:00:00+01:00",
    groups: [[a]],
    cars: { [a]: { charges: [], target: 80, steer: true, deadline: null, leaves: [{ hour: 63, day: 3, need: 12, level: 78.4, end_of_day: false }] } },
  };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ tap, read }) => {
    await tap('.tabs button[data-tab="front"]');
    const shown = await read(`.x-deps-card .x-dep[data-id="${a}"] i`);
    assert.ok(shown && shown.startsWith("12"), `expected the learned 12.00, got ${shown}`);
    assert.ok((await read(`.x-deps-card .x-dep[data-id="${a}"] em`)).startsWith("✦"));
  });
});

test("Insight steers: the battery's handle on a day Insight has set makes that date a departure of one's own, at Insight's time", async () => {
  const state = fixture("two-cars");
  const a = "tesla_model_y";
  const car = state.vehicles.find((v) => v.id === a);
  // The deadline as the household's clock has it (its own offset is in the text), whatever zone the test runs in.
  const at = new Date(car.deadline);
  const iso = car.deadline.slice(0, 10);
  const time = car.deadline.slice(11, 16);
  const wd = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"][new Date(`${iso}T12:00:00Z`).getUTCDay()];
  state.settings = { ...state.settings, insight: true, insight_use: true };
  // The day of the car's next departure has no time of its own: the departure is the one Insight has learned.
  car.settings = { ...car.settings, schedule: { ...(car.settings.schedule || {}), [wd]: "none" }, day_targets: {}, day_fixed: [], day_once: {}, day_off: [] };
  car.own_deadline = null;
  const start = new Date("2026-11-10T21:00:00+01:00");
  state.week = { start: "2026-11-10T21:00:00+01:00", groups: [[a]], cars: { [a]: { charges: [], target: 70, steer: true, deadline: car.deadline, leaves: [{ hour: Math.round((at - start) / 3600e3), day: 1, need: 12 }] } } };
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap, read, waitForCall, calls }) => {
    await tap('.tabs button[data-tab="cars"]');
    // Insight's departure stands in the day's field: its time and ✦ with the level.
    const k = Math.round((Date.parse(`${iso}T00:00:00Z`) - Date.UTC(2026, 10, 10)) / 86400e3);
    assert.match(await read(`.x-week .x-cell[data-id="${a}"][data-k="${k}"] b`), /^✦/);
    assert.ok(await read(`.x-week .x-cell[data-id="${a}"][data-k="${k}"] small i`), "Insight's time, in italics");
    await tap(`[data-act="open-car"][data-id="${a}"]`);
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".handle.target").focus());
    await page.keyboard.press("ArrowLeft");
    await waitForCall("vehicle_set");
    const sent = (await calls("vehicle_set")).at(-1).settings;
    assert.equal(sent.day_targets, undefined);
    assert.equal(sent.day_fixed, undefined);
    assert.equal(sent.day_once[iso].time, time);
    assert.ok(isFinite(sent.day_once[iso].target), "the date's own target");
  });
});

/* "Lad ved lav pris" in steps (2.5.0b110; PLANREGLER.md, rule 18). */
function lowPriceTesla(settings = {}) {
  const state = fixture("two-cars");
  const tesla = state.vehicles.find((v) => v.id === "tesla_model_y");
  tesla.settings = { ...tesla.settings, low_price_charging: true, low_price_level: 0.3, low_price_soc: 0, low_price_steps: [], ...settings };
  return { state, tesla };
}

test("steered by the week plan, no window says the plans disagree, not to raise the charger power (2.5.0b115)", async () => {
  await withPanel("two-cars", {}, async ({ page }) => {
    const said = await page.evaluate(() => {
      const panel = window.harness.panel;
      const v = { ...panel._cars[0], status: "no_window", problem: null };
      const shown = { error: null, plan: null };
      const plain = panel._carStatus(v, shown)[1];
      panel._state = { ...panel._state, settings: { ...panel._state.settings, insight_use: true }, week: { cars: { [v.id]: { steer: true } } } };
      return { plain, steered: panel._carStatus(v, shown)[1], wanted: panel._t("err_no_window_steered"), old: panel._t("err_no_window") };
    });
    assert.equal(said.plain, said.old, "without the week plan: as before");
    assert.equal(said.steered, said.wanted);
  });
});

test("a week with no departures left says so of that week, with Next week a tap away (2.5.0b115)", async () => {
  await withPanel("two-cars", {}, async ({ page }) => {
    const said = await page.evaluate(() => {
      const panel = window.harness.panel;
      panel._xWeekly = () => true;
      panel._xWeekNo = 0;
      const now = panel._xNoDepsHtml();
      panel._xWeekNo = 1;
      const next = panel._xNoDepsHtml();
      return { now, next, rest: panel._t("x_no_departures_rest"), week: panel._t("x_no_departures_week"), old: panel._t("x_no_departures") };
    });
    assert.ok(said.now.includes(said.rest) && said.now.includes('data-act="x-wkno"') && !said.now.includes(said.old));
    assert.ok(said.next.includes(said.week) && !said.next.includes('data-act="x-wkno"'));
  });
});

test("a departure picked once says until when, then the week plan (2.5.0b115)", async () => {
  await withPanel("two-cars", {}, async ({ page }) => {
    const said = await page.evaluate(() => {
      const panel = window.harness.panel;
      const v0 = panel._cars[0];
      const at = new Date(Date.now() + 12 * 3600e3).toISOString();
      const deps = panel._state.settings?.departures || [];
      const kind = (deps.find((d) => d.id !== "holiday") || { id: "morning" }).id;
      panel._tripPick = undefined;
      const withTrip = panel._goHtml({ ...v0, trip: { kind, at, target: null } }, v0.settings || {});
      const without = panel._goHtml({ ...v0, trip: null }, v0.settings || {});
      return { withTrip, without, word: panel._t("trip_once_until", { when: "" }).split(" ")[0] };
    });
    assert.ok(said.withTrip.includes("go-once") && said.withTrip.includes(said.word));
    assert.ok(!said.without.includes("go-once"));
  });
});

test("klar only with a charge before the departure; nok til without one, and the pill says what it leaves with (2.5.0b115)", async () => {
  await withPanel("two-cars", {}, async ({ page }) => {
    const said = await page.evaluate(() => {
      const panel = window.harness.panel;
      const v0 = panel._cars[0];
      const deadline = new Date(Date.now() + 10 * 3600e3).toISOString();
      const car = { ...v0, deadline, soc: 64, target: 60, charging: false };
      panel._nextCharge = () => null;
      const enough = panel._readyText(deadline, car);
      const sub = panel._carSubline({ ...car, mode: "smart", connected: true, elsewhere: false, home: true });
      panel._nextCharge = () => ({ start: new Date(Date.now() + 3600e3).toISOString(), end: new Date(Date.now() + 4 * 3600e3).toISOString() });
      const ready = panel._readyText(deadline, { ...car, soc: 40 });
      return { enough, sub, ready, nok: panel._t("enough_at", { time: "" }).trim(), klar: panel._t("ready_at", { time: "" }).trim() };
    });
    assert.ok(said.enough.startsWith(said.nok), said.enough);
    assert.ok(said.sub.includes(said.nok), said.sub);
    assert.ok(said.ready.startsWith(said.klar), said.ready);
  });
});

test("a night's charge is named by the morning it ends in: Tuesday 04.00 and Monday 22.00 are the night to Tuesday (2.5.0b115)", async () => {
  await withPanel("two-cars", {}, async ({ page }) => {
    const said = await page.evaluate(() => {
      const panel = window.harness.panel;
      const at = (m, d, h) => new Date(Date.UTC(2026, m, d, h - 1, 0)).toISOString(); // h o'clock in Copenhagen
      const tue = (h) => at(11, 1, h), mon = (h) => at(10, 30, h);
      return { early: panel._xChargesWhen(tue(4)), late: panel._xChargesWhen(mon(22)), day: panel._xChargesWhen(mon(13)), tue: panel._xDayShort(tue(13)), mon: panel._xDayShort(mon(13)), text: panel._t("x_charges_night", { day: "X" }) };
    });
    // 1 December is a Tuesday, 30 November a Monday.
    assert.ok(said.text.includes("X"));
    assert.equal(said.early, said.text.replace("X", said.tue), `Tuesday 04.00: ${said.early}`);
    assert.equal(said.late, said.text.replace("X", said.tue), `Monday 22.00: ${said.late}`);
    assert.ok(said.day.includes(said.mon) && said.day !== said.late, `Monday 13.00: ${said.day}`);
  });
});

test("Lad ved lav pris in steps: Til and the steps under the rule while it is on, a step added and removed, five at most (2.5.0b110)", async () => {
  const { state } = lowPriceTesla();
  await withPanel(state, { size: PHONE }, async ({ page, tap, read, calls, waitForCall }) => {
    await tap('.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await tap('[data-act="car-view"][data-view="rules"]');
    await tap('[data-act="tile"][data-tile="price"]');
    const rows = () => page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".sheet [data-low-row]").length);
    // Home Assistant sends the stored setting back.
    const stored = () =>
      page.evaluate(() => {
        const h = window.harness;
        const sent = h.calls.filter((c) => c.type.endsWith("vehicle_set")).at(-1);
        h.push({ ...h.state, vehicles: h.state.vehicles.map((v) => (v.id === sent.vehicle_id ? { ...v, settings: { ...v.settings, ...sent.settings } } : v)) });
      });
    // On: the first step's "Til" (also without Insight), no extra step yet, and a button to add one.
    assert.ok(await read('.sheet [data-set="low_price_soc"]', "data-max"), "Til is shown");
    assert.equal(await rows(), 0);
    // One row per step (2.5.0b113): the first price stands with its own level, not by the switch.
    assert.ok(
      await page.evaluate(() => {
        const row = window.harness.panel.shadowRoot.querySelector('.sheet [data-set="low_price_soc"]').closest(".low-row");
        return Boolean(row?.querySelector('[data-set="low_price_level"]'));
      }),
      "the first price and its level in one row",
    );
    assert.equal(await read('.sheet .rule-ctl [data-set="low_price_level"]', "data-max"), null);
    for (let n = 1; n <= 4; n += 1) {
      await tap('.sheet [data-act="low-step-add"]');
      assert.equal(await rows(), n);
    }
    // Five steps in all: no more can be added.
    assert.equal(await read('.sheet [data-act="low-step-add"]'), null);
    await waitForCall("vehicle_set");
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { low_price_steps: [[0.05, 100], [-0.2, 100], [-0.45, 100], [-0.7, 100]] });
    await stored();
    // A step removed, and a step's price and level changed: the list is stored.
    await tap('.sheet [data-act="low-step-del"][data-i="1"]');
    assert.equal(await rows(), 3);
    await page.evaluate(() => {
      const root = window.harness.panel.shadowRoot;
      for (const [part, value] of [["0", "0.75"], ["1", "90"]]) {
        const input = root.querySelector(`.sheet [data-lowstep="0"][data-part="${part}"]`);
        input.value = value;
        input.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
      }
    });
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 2, null, { timeout: 5000 });
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { low_price_steps: [[0.75, 90], [-0.45, 100], [-0.7, 100]] });
    await stored();
    assert.ok(await read('.sheet [data-act="low-step-add"]'), "room for one more");
    // Off: neither Til nor the steps are shown, and the steps are not sent away.
    await tap('.sheet .switch[data-key="low_price_charging"]');
    assert.equal(await read('.sheet [data-set="low_price_soc"]', "data-max"), null);
    assert.equal(await rows(), 0);
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type.endsWith("vehicle_set")).length >= 3, null, { timeout: 5000 });
    assert.deepEqual((await calls("vehicle_set")).at(-1).settings, { low_price_charging: false });
  });
});

test("a charge at a low price says the price and the step, the same on Forside and the car's page (2.5.0b110)", async () => {
  const { state, tesla } = lowPriceTesla({ low_price_steps: [[0.75, 100]] });
  Object.assign(tesla, { status: "charging_low_price", reason: "low_price", plan: null, low_step: { price: 0.72, step: 0.75, level: 100 } });
  await withPanel(state, { size: PHONE, lang: "da" }, async ({ page, tap }) => {
    const said = await page.evaluate((id) => { const p = window.harness.panel; return p._lowPriceText(p._state.vehicles.find((v) => v.id === id)); }, tesla.id);
    assert.match(said, /^Lav pris: 0,72\s?kr\.? \(grænse 0,75\s?kr\.?\)\. Lader til 100 %$/, said);
    // Forside: the clock's words for the car.
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-wheel-card ev-planner-wheel")?.shadowRoot?.querySelector(".tag"));
    const front = await page.locator("ev-planner-panel .x-wheel-card ev-planner-wheel .tag").allInnerTexts();
    assert.ok(front.some((text) => text.includes(said)), `Forside: ${front.join(" | ")}`);
    // The car's page: its clock and its status line say the same.
    await tap('.tabs button[data-tab="cars"]');
    await tap(`[data-act="open-car"][data-id="${tesla.id}"]`);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-carwheel ev-planner-wheel")?.shadowRoot?.querySelector(".tag"));
    const clock = await page.locator("ev-planner-panel .x-carwheel ev-planner-wheel .tag").allInnerTexts();
    assert.ok(clock.some((text) => text.includes(said)), `the car's clock: ${clock.join(" | ")}`);
    assert.equal(await page.locator("ev-planner-panel .car-page .status-line").innerText(), said);
  });
});

test("Learning's prices: the forecast card holds Energi Data Service against what the prices became, and Insight's correction (2.5.2b1)", async () => {
  const state = fixture("two-cars");
  const [a, b] = state.vehicles.map((v) => v.id);
  const detail = { week: Array.from({ length: 7 }, (_, i) => ({ p50: 5 + i, p90: 20 + i })) };
  const day = (k) => new Date(Date.UTC(2026, 10, 15 + k)).toISOString().slice(0, 10);
  const history = Array.from({ length: 20 }, (_, k) => ({ day: day(k), actual: 2.8 + (k % 4) * 0.3, raw: 1.4 + (k % 4) * 0.25, fixed: 2.6 + (k % 4) * 0.3, raw_err: 1.4, fixed_err: Math.max(0.34, 1.3 - k * 0.06), hours: 72 }));
  const forecast = {
    days: 20, hours: 2640, raw: 1.42, fixed: 0.34, errors: [0.1, 0.12, 0.15, 0.18, 0.21, 0.24],
    leads: [1, 2, 3, 4, 5, 6].map((lead) => ({ lead, hours: lead === 6 ? 0 : 400, raw: 1.4 + lead * 0.05, fixed: 0.3 + lead * 0.08 })),
    history, correction: Array.from({ length: 6 }, () => [1.31, 1.52, 1.18]),
  };
  const start = Date.parse(state.now);
  const ahead = Array.from({ length: 72 }, (_, k) => ({ start: new Date(start + k * 3600e3).toISOString(), price: k < 30 ? 2.4 : 2.37, forecast: k >= 30, raw: k < 30 ? 2.4 : 1.06 }));
  const insight = { enabled: true, cars: { [a]: { name: "Renault", days: 34 }, [b]: { name: "Tesla", days: 20 } }, detail: { [a]: detail, [b]: detail }, score: { scored: 4, rate: 0.86, saved: 214 }, forecast, ahead, errors: forecast.errors };
  await withPanel({ ...state, settings: { ...state.settings, insight: true } }, { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.evaluate((data) => { window.harness.insight = data; }, insight);
    await page.evaluate(() => window.harness.panel._setTab("history"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight")?.shadowRoot.querySelector("nav.tabs button"), null, { timeout: 8000 });
    await page.evaluate(() => { window.harness.panel.shadowRoot.querySelector("ev-planner-insight").tab = "pris"; });
    const inside = (fn) => page.evaluate((code) => new Function("root", `return (${code})(root)`)(window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot), fn.toString());
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector("ev-planner-insight").shadowRoot.querySelector("#fq-top .fq-tile"), null, { timeout: 8000 });
    const top = await inside((root) => [...root.querySelectorAll("#fq-top .fq-tile b")].map((b) => b.textContent));
    assert.equal(top.length, 2);
    assert.match(top[0], /0[.,]38/, "the corrected error a day ahead");
    assert.match(top[1], /76 %/, "how much better than Energi Data Service's own");
    assert.equal(await inside((root) => root.querySelectorAll("#fq-body polyline").length), 2, "History: Energi Data Service and Insight");
    await inside((root) => root.querySelector('[data-fv="ahead"]').click());
    assert.equal(await inside((root) => root.querySelectorAll(".fq-row").length), 5, "a row a day ahead that has been compared");
    await inside((root) => root.querySelector('[data-fv="learn"]').click());
    assert.match(await inside((root) => root.querySelector(".fq-table").textContent), /\+.*1[.,]31/, "what Insight adds now");
    const nights = await inside((root) => [...root.querySelectorAll(".fq-night")].map((n) => [n.querySelector("s")?.textContent || "", n.querySelector("b").textContent]));
    assert.ok(nights.some(([raw, fixed]) => /1[.,]06/.test(raw) && /2[.,]37/.test(fixed)), "a forecast night: Energi Data Service struck through, Insight's beside it");
  });
});

test("the car's price chart goes on after the published prices with the forecast, striped (2.5.2b1)", async () => {
  const state = fixture("two-cars");
  const start = Math.floor(Date.parse(state.now) / 3600e3) * 3600e3;
  state.prices = Array.from({ length: 48 }, (_, k) => ({ start: new Date(start + k * 3600e3).toISOString(), end: new Date(start + (k + 1) * 3600e3).toISOString(), price: 2 + (k % 5) * 0.2, forecast: k >= 30, ...(k >= 30 ? { raw: 1 } : {}) }));
  await withPanel(state, { size: { width: 390, height: 844 } }, async ({ page }) => {
    await page.evaluate(() => { const P = window.harness.panel; P._setTab("cars"); P._carId = P._cars[0].id; P._render(); });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-pbars .x-bar"), null, { timeout: 8000 });
    const bars = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".x-pbars i")].map((i) => i.classList.contains("fc")));
    assert.equal(bars.length, 48);
    assert.equal(bars.slice(0, 30).filter(Boolean).length, 0, "the published prices are not striped");
    assert.equal(bars.slice(30).filter(Boolean).length, 18, "the forecast after them is");
    assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".x-pfoot .x-fcleg")), "the foot says what the stripes are");
  });
});
