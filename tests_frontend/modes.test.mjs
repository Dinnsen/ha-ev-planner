/* The three modes (2.5.0b111, the owner's decision): Classic (new, "simple"), Modern (the old Classic, "classic")
   and Futuristic ("futuristic"). Which one a person lands on, the question asked once, each mode's tabs and pages,
   and Classic without a word of Insight until it is switched on. */

import assert from "node:assert/strict";
import { after, before, test } from "node:test";

import { PHONE, fixture, keepPicture, launch, openPage, serve } from "./lib/setup.mjs";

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

/* The panel with a household's state; `userData` is what Home Assistant keeps for the person. */
async function withPanel(state, { userData = {}, lang = "en", size = PHONE } = {}, run) {
  const opened = await openPage(browser, server.url, { now: state.now, size, lang });
  const { page, context, errors } = opened;
  const panel = (fn, arg) => page.evaluate(fn, arg);
  const tools = {
    page,
    state,
    tap: (selector) => page.locator(`ev-planner-panel ${selector}`).first().click({ timeout: 5000 }),
    tabs: () => panel(() => [...window.harness.panel.shadowRoot.querySelectorAll("nav.tabs button")].map((b) => b.dataset.tab)),
    has: (selector) => panel((s) => Boolean(window.harness.panel.shadowRoot.querySelector(s)), selector),
    text: () => panel(() => window.harness.panel.shadowRoot.querySelector(".app").innerText),
    mode: () => panel(() => ({ mode: window.harness.panel._mode(), classic: window.harness.panel.hasAttribute("classic"), simple: window.harness.panel.hasAttribute("simple") })),
    userData: () => panel(() => ({ ...(window.harness.userData || {}) })),
    calls: (type) => panel((t) => window.harness.calls.filter((c) => c.type === t), `${DOMAIN}/${type}`),
    push: (next) => panel((s) => window.harness.push(s), next),
  };
  try {
    await page.evaluate((data) => { window.harness.userData = data; }, userData);
    await page.evaluate(([s, l]) => window.harness.mountPanel(s, { lang: l }).then(() => null), [state, lang]);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".tabs button"));
    // The person's mode comes from Home Assistant after the first page: wait until it is applied.
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "frontend/get_user_data").length >= 2);
    await page.waitForTimeout(150);
    await run(tools);
    assert.deepEqual(errors, [], "nothing in the console");
    assert.deepEqual(await page.evaluate(() => window.harness.unknown), [], "every command had an answer");
  } catch (err) {
    await keepPicture(page, `modes ${err.message.slice(0, 40)}`);
    throw err;
  } finally {
    await context.close();
  }
}

const household = (mode, edit = (s) => s) => {
  const state = fixture("two-cars");
  if (mode) state.mode_default = mode;
  return edit(state) || state;
};

/* The Tesla's plan made on the price forecast: the car pages have "Use known prices" for it (not in Classic). */
const onForecast = (state) => {
  for (const v of state.vehicles) v.plan_forecast = true;
  return state;
};

/* Insight on and steering the Tesla (as behaviour.test.mjs `steeredTesla`). */
const insightOn = (state) => {
  const [a, b] = state.vehicles.map((v) => v.id);
  const charge = (start, end, kwh, lvl) => ({ start, end, kwh, cost: kwh, price: 1, why: "need", level: lvl, guess: false, from: 0, to: 1 });
  state.settings = { ...state.settings, insight: true, insight_use: true };
  state.week = { start: "2026-11-10T21:00:00+01:00", groups: [[a, b]], cars: { [a]: { charges: [], target: 60, steer: true }, [b]: { charges: [charge("2026-11-11T03:00:00+01:00", "2026-11-11T06:00:00+01:00", 20, 80)], target: 80, steer: true } } };
  return state;
};

const INSIGHT_WORDS = /insight|✦|learning|week plan steers/i;

test("modes: nothing stored, a new household or one from 2.3 lands on Classic, one from the betas on Futuristic", async () => {
  await withPanel(household("simple"), {}, async ({ mode, tabs, has, userData }) => {
    assert.deepEqual(await mode(), { mode: "simple", classic: true, simple: true });
    assert.deepEqual(await tabs(), ["cars", "home", "guest", "past", "settings"]);
    assert.equal(await has(".mode-ask-root"), false, "no question: nothing was chosen before");
    assert.deepEqual(await userData(), {}, "nothing is written for the person by landing");
  });
  await withPanel(household("futuristic"), {}, async ({ mode, has, tabs, userData }) => {
    assert.deepEqual(await mode(), { mode: "futuristic", classic: false, simple: false });
    assert.ok(await has(".content .x-top"), "the newer pages");
    assert.ok((await tabs()).includes("more"));
    assert.equal(await has(".mode-ask-root"), false);
    assert.deepEqual(await userData(), {});
  });
});

test("modes: Futuristic stored is unchanged, whatever the household's default", async () => {
  await withPanel(household("simple"), { userData: { ev_planner_layout: "futuristic" } }, async ({ mode, has, tabs, userData }) => {
    assert.deepEqual(await mode(), { mode: "futuristic", classic: false, simple: false });
    assert.ok(await has(".content .x-top"));
    assert.ok((await tabs()).includes("more"));
    assert.equal(await has(".mode-ask-root"), false, "no question for Futuristic");
    assert.deepEqual(await userData(), { ev_planner_layout: "futuristic" });
  });
});

test("modes: the old Classic stored is asked once, Classic or Modern, and stays Modern until it is answered", async () => {
  // Answered Modern: stays as it was, and is never asked again.
  await withPanel(household("futuristic"), { userData: { ev_planner_layout: "classic" } }, async ({ mode, has, tabs, tap, userData, page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".mode-ask-root .sheet.mode-ask"));
    assert.deepEqual(await mode(), { mode: "classic", classic: true, simple: false }, "Modern until answered");
    assert.deepEqual(await tabs(), ["home", "cars", "guest", "history", "past"], "Modern's tabs under the question");
    const choices = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll(".mode-ask [data-mode-pick]")].map((b) => [b.dataset.modePick, b.querySelector("strong").textContent]));
    assert.deepEqual(choices, [["simple", "Classic"], ["classic", "Modern"]]);
    // The explanation is behind "?".
    assert.equal(await has(".mode-ask .help-pop"), false);
    await tap(".mode-ask [data-mode-help]");
    assert.ok(await has(".mode-ask .help-pop"));
    // A tap beside it does not answer it.
    await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".mode-ask-root .scrim").click());
    assert.ok(await has(".mode-ask-root"), "still asked");
    await tap('.mode-ask [data-mode-pick="classic"]');
    assert.equal(await has(".mode-ask-root"), false);
    assert.deepEqual(await userData(), { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" });
    assert.deepEqual(await mode(), { mode: "classic", classic: true, simple: false });
  });
  await withPanel(household("futuristic"), { userData: { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" } }, async ({ mode, has }) => {
    assert.equal(await has(".mode-ask-root"), false, "asked once only");
    assert.deepEqual(await mode(), { mode: "classic", classic: true, simple: false });
  });
  // Answered Classic: the new Classic from then on.
  await withPanel(household("futuristic"), { userData: { ev_planner_layout: "classic" } }, async ({ mode, tabs, tap, userData, page }) => {
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".mode-ask-root .sheet.mode-ask"));
    await tap('.mode-ask [data-mode-pick="simple"]');
    assert.deepEqual(await mode(), { mode: "simple", classic: true, simple: true });
    assert.deepEqual(await tabs(), ["cars", "home", "guest", "past", "settings"]);
    assert.deepEqual(await userData(), { ev_planner_layout: "simple", ev_planner_mode_asked: "simple" });
  });
});

test("modes: the pickers show Classic, Modern and Futuristic in that order, in each mode", async () => {
  const picker = (page) => page.evaluate(() => [...window.harness.panel.shadowRoot.querySelectorAll('[data-act="layout"]')].map((b) => [b.dataset.value, b.textContent.trim(), b.getAttribute("aria-pressed")]));
  const order = (on) => [["simple", "Classic", String(on === "simple")], ["classic", "Modern", String(on === "classic")], ["futuristic", "Futuristic", String(on === "futuristic")]];
  for (const lang of ["en", "da"]) {
    await withPanel(household("simple"), { lang }, async ({ page, tap }) => {
      // Classic: from the profile menu, and in Indstillinger.
      await tap(".prof");
      await tap('[data-prof="look"]');
      assert.deepEqual(await picker(page), order("simple"), "the profile menu's Look");
      await tap('.sheet [data-act="sheet-close"]');
      await tap('nav.tabs button[data-tab="settings"]');
      await tap('[data-act="tile"][data-tile="look"]');
      assert.deepEqual(await picker(page), order("simple"), "Indstillinger → Look");
      // Modern.
      await tap('[data-act="layout"][data-value="classic"]');
      await page.waitForFunction(() => !window.harness.panel.hasAttribute("simple") && window.harness.panel.hasAttribute("classic"));
      await tap('.sheet [data-act="sheet-close"]');
      await tap(".prof");
      await tap('[data-prof="look"]');
      assert.deepEqual(await picker(page), order("classic"), "Modern's Look");
      // Futuristic.
      await tap('[data-act="layout"][data-value="futuristic"]');
      await page.waitForFunction(() => !window.harness.panel.hasAttribute("classic") && window.harness.panel.shadowRoot.querySelector(".content .x-top"));
      await page.evaluate(() => window.harness.panel._setTab("front"));
      await page.waitForTimeout(200);
      await tap(".prof");
      await tap('[data-prof="look"]');
      await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-layouts"));
      assert.deepEqual(await picker(page), order("futuristic"), "Futuristic's Look");
      // And back to Classic from there.
      await tap('.x-layouts [data-act="layout"][data-value="simple"]');
      await page.waitForFunction(() => window.harness.panel.hasAttribute("simple"));
    });
  }
});

test("modes: each mode's tabs and pages", async () => {
  await withPanel(household("simple"), {}, async ({ page, tap, tabs, has }) => {
    const pages = {};
    for (const [mode, expected] of [
      ["simple", ["cars", "home", "guest", "past", "settings"]],
      ["classic", ["home", "cars", "guest", "history", "past"]],
    ]) {
      await page.evaluate((m) => window.harness.panel._setLayout(m), mode);
      await page.waitForFunction((m) => window.harness.panel._mode() === m, mode);
      assert.deepEqual(await tabs(), expected, `${mode}: the tabs`);
      for (const tab of expected) {
        await tap(`nav.tabs button[data-tab="${tab}"]`);
        await page.waitForFunction((t) => window.harness.panel._tab === t, tab);
        assert.equal(await has(".content .x-top"), false, `${mode} ${tab}: the older pages`);
        pages[`${mode}/${tab}`] = await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".content").firstElementChild?.className || "");
      }
    }
    // Classic's pages are Modern's: Hjem, Gæst, Historik and Indstillinger.
    for (const tab of ["home", "guest", "past"]) assert.equal(pages[`simple/${tab}`], pages[`classic/${tab}`], `${tab} as in Modern`);
    assert.match(pages["simple/settings"], /settings-page/);
    await page.evaluate(() => window.harness.panel._setLayout("futuristic"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".content .x-top"));
    assert.ok((await tabs()).includes("more"), "Futuristic's tabs");
  });
});

/* GitHub #46 (2.5.1b4): guests turned off for the household, there is no guest in any mode, and the switch under
   Afregning med gæster turns them on again. */
test("modes: guests off, no guest tab, card or answer in any mode", async () => {
  const off = household("simple", (state) => {
    state.settings = { ...state.settings, guests: false };
    state.chargers = state.chargers.map((c, i) => (i === 0 ? { ...c, unknown: true, choices: state.vehicles.map((v) => v.id) } : c));
    return state;
  });
  await withPanel(off, {}, async ({ page, tabs, has, tap, calls }) => {
    for (const [mode, expected] of [
      ["simple", ["cars", "home", "past", "settings"]],
      ["classic", ["home", "cars", "history", "past"]],
    ]) {
      await page.evaluate((m) => window.harness.panel._setLayout(m), mode);
      await page.waitForFunction((m) => window.harness.panel._mode() === m, mode);
      assert.deepEqual(await tabs(), expected, `${mode}: no guest tab`);
    }
    assert.equal(await has('.content [data-act="tab"][data-tab="guest"]'), false, "no guest card on Hjem");
    const who = () => page.evaluate(() => { const p = window.harness.panel; return p._chargerWhoHtml(p._state.chargers.find((c) => c.unknown)); });
    assert.match(await who(), /data-act="occupant"/, "the charger page asks which car");
    assert.doesNotMatch(await who(), /data-who="guest"/, "\"which car?\" offers no guest");
    await page.evaluate(() => window.harness.panel._setTab("guest"));
    assert.notEqual(await page.evaluate(() => window.harness.panel._tab), "guest", "the guest page cannot be opened");
    await page.evaluate(() => window.harness.panel._setLayout("futuristic"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".content .x-top"));
    assert.equal((await tabs()).includes("guest"), false, "Futuristic's bar");
    assert.equal(await page.evaluate(() => window.harness.panel._xMoreHtml().includes('data-t="guest"')), false, "nor under More");
    // The switch, under Afregning med gæster.
    await page.evaluate(() => window.harness.panel._setLayout("simple"));
    await page.waitForFunction(() => window.harness.panel._mode() === "simple");
    await page.evaluate(() => { window.harness.panel._tab = "settings"; window.harness.panel._sheet = "billing"; window.harness.panel._render(); });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('[data-key="guests"]'));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector('[data-key="guests"]').getAttribute("aria-checked")), "false");
    await tap('[data-key="guests"]');
    await page.waitForFunction(() => window.harness.calls.some((c) => c.type === "ev_household_planner/settings"));
    const sent = await calls("settings");
    assert.deepEqual(sent.at(-1).settings, { guests: true });
  });
});

test("modes: Classic's Biler is the cars, then the cars' week, and nothing else", async () => {
  await withPanel(household("simple"), {}, async ({ page, has }) => {
    assert.equal(await page.evaluate(() => window.harness.panel._tab), "cars", "Biler is the front page");
    const parts = await page.evaluate(() => [...window.harness.panel.shadowRoot.querySelector(".content > .page").children].map((el) => el.className));
    assert.deepEqual(parts.map((c) => c.split(" ").find((k) => ["cars-grid", "wk-card", "setup"].includes(k)) || c), ["cars-grid", "wk-card"]);
    assert.equal(await has(".content .tn-card"), false, "no tonight card");
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelectorAll(".content .cars-grid .vcard").length), 2);
    // The header with the icon and the profile, and the quick menu, as in Modern.
    assert.ok(await has("header.bar .brand"));
    assert.ok(await has("header.bar .prof"));
    assert.equal(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".qfab").hidden), false);
    await page.locator("ev-planner-panel .qfab").click();
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-quick"));
  });
  // Modern's Biler keeps its tonight card.
  await withPanel(household(null), { userData: { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" } }, async ({ tap, has }) => {
    await tap('nav.tabs button[data-tab="cars"]');
    assert.ok(await has(".content .wk-card"));
    assert.ok(await has(".content .tn-card"), "Modern as before");
  });
});

test("modes: Classic's car page has no forecast control and nothing of Insight while it is off, and Insight's things once it is on", async () => {
  // Modern has the control (what Classic leaves out is there to leave out).
  await withPanel(household(null, onForecast), { userData: { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" } }, async ({ tap, page }) => {
    await tap('nav.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('.car-notes [data-act="known-prices"]'));
  });
  await withPanel(household("simple", onForecast), {}, async ({ tap, page, has, text, tabs, push, state }) => {
    assert.equal(await has('.content [data-act="known-prices"]'), false, "not on the cars' cards");
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-page.view-now .car-notes"));
    await page.waitForTimeout(200);
    assert.equal(await has('[data-act="known-prices"], [data-act="forecast-prices"], .basis'), false, "no forecast control");
    assert.equal(await has(".steer-pill"), false);
    assert.doesNotMatch(await text(), INSIGHT_WORDS, "the car page");
    for (const view of ["rules", "history"]) {
      await tap(`[data-act="car-view"][data-view="${view}"]`);
      await page.waitForTimeout(200);
      assert.doesNotMatch(await text(), INSIGHT_WORDS, `the car's ${view}`);
    }
    for (const tab of ["cars", "home", "guest", "past"]) {
      await tap(`nav.tabs button[data-tab="${tab}"]`);
      await page.waitForTimeout(150);
      assert.doesNotMatch(await text(), INSIGHT_WORDS, `the tab ${tab}`);
    }
    await tap(".prof");
    assert.doesNotMatch(await text(), INSIGHT_WORDS, "the profile menu");
    await page.keyboard.press("Escape");
    // The car's own choice of prices is kept: only the button is hidden.
    assert.equal((await page.evaluate(() => window.harness.calls.filter((c) => c.type === "ev_household_planner/vehicle_set"))).length, 0);

    // Insight switched on: Classic shows its things as Modern does.
    await push(insightOn(structuredClone(state)));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('nav.tabs button[data-tab="history"]'));
    assert.deepEqual(await tabs(), ["cars", "home", "guest", "history", "past", "settings"], "Læring comes");
    await tap('nav.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".car-page .steer-pill"));
    assert.equal(await has('[data-act="known-prices"], [data-act="forecast-prices"]'), false, "the forecast control stays out of Classic");
  });
});

test("modes: Insight steering is switched on in Classic's Indstillinger", async () => {
  const checked = (page, s) => page.evaluate((sel) => window.harness.panel.shadowRoot.querySelector(sel)?.getAttribute("aria-checked"), s);
  await withPanel(household("simple", (s) => { s.settings = { ...s.settings, insight: false, insight_use: false }; return s; }), {}, async ({ tap, page, has, tabs, calls, push, state }) => {
    await tap('nav.tabs button[data-tab="settings"]');
    await tap('[data-act="tile"][data-tile="insight"]');
    // Both switches: learning, and the week plan steering (the one that shows Insight in Classic).
    assert.equal(await checked(page, '.sheet .switch[data-key="insight"]'), "false");
    assert.equal(await checked(page, '.sheet .switch[data-act="hh-steer"]'), "false");
    await tap('.sheet .switch[data-act="hh-steer"]');
    await page.waitForFunction((t) => window.harness.calls.some((c) => c.type === t), `${DOMAIN}/settings`);
    assert.deepEqual((await calls("settings")).at(-1).settings, { insight: true, insight_use: true }, "steering needs learning: both on");
    // What Insight is comes up (2.5.0b112; steer-info.test.mjs): closed, steering stays on.
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".steer-info-root .steer-info"));
    await tap('.steer-info [data-f="steer-info-ok"]');
    await push({ ...state, settings: { ...state.settings, insight: true, insight_use: true } });
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('nav.tabs button[data-tab="history"]'));
    assert.ok((await tabs()).includes("history"));
    assert.equal(await checked(page, '.sheet .switch[data-act="hh-steer"]'), "true");
    // Off again: steering only; what is learned goes on.
    await tap('.sheet .switch[data-act="hh-steer"]');
    await page.waitForFunction((t) => window.harness.calls.filter((c) => c.type === t).length >= 2, `${DOMAIN}/settings`);
    assert.deepEqual((await calls("settings")).at(-1).settings, { insight_use: false });
    assert.equal(await has('.sheet .switch[data-key="insight_use"]'), false, "one switch for steering in Classic");
  });
});

test("modes: learning alone shows nothing of Insight in Classic", async () => {
  const learning = (s) => {
    insightOn(s);
    s.settings = { ...s.settings, insight_use: false };
    for (const car of Object.values(s.week.cars)) car.steer = false;
    // The Tesla without a plan of its own: a page that showed the week plan would show its 03–06.
    Object.assign(s.vehicles.find((v) => v.id === "tesla_model_y"), { plan: null, status: "waiting", control: "pause", charging: false, session: null });
    return s;
  };
  await withPanel(household("simple", learning), {}, async ({ tap, page, has, text, tabs }) => {
    assert.deepEqual(await tabs(), ["cars", "home", "guest", "past", "settings"], "no Læring");
    for (const tab of ["cars", "home", "guest", "past"]) {
      await tap(`nav.tabs button[data-tab="${tab}"]`);
      await page.waitForTimeout(150);
      assert.doesNotMatch(await text(), INSIGHT_WORDS, `the tab ${tab}`);
      assert.equal(await has(".hero-pill.ins, .steer-pill"), false, `${tab}: no Insight pill`);
    }
    await tap('nav.tabs button[data-tab="cars"]');
    await tap('[data-act="open-car"][data-id="tesla_model_y"]');
    await page.waitForTimeout(250);
    assert.doesNotMatch(await text(), INSIGHT_WORDS, "the car page");
    assert.doesNotMatch(await text(), /03[.:]00–06[.:]00|03–06/, "nothing of the week plan's charges");
  });
  // Modern shows learning as before, and the week plan's charge on the car's card.
  await withPanel(household(null, learning), { userData: { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" } }, async ({ tabs, tap, text }) => {
    assert.ok((await tabs()).includes("history"));
    await tap('nav.tabs button[data-tab="cars"]');
    assert.match(await text(), /03[.:]00–06[.:]00|03–06/);
  });
});

test("modes: switching modes keeps every setting", async () => {
  await withPanel(household("simple", onForecast), {}, async ({ page, calls, userData, state }) => {
    const before = await page.evaluate(() => JSON.stringify(window.harness.state));
    for (const mode of ["classic", "futuristic", "simple", "futuristic", "classic", "simple"]) {
      await page.evaluate((m) => window.harness.panel._setLayout(m), mode);
      await page.waitForFunction((m) => window.harness.panel._mode() === m, mode);
      await page.waitForTimeout(100);
    }
    // Nothing of the household's or the cars' was sent: only the person's mode is kept, with Home Assistant.
    const sent = await page.evaluate(() => window.harness.calls.filter((c) => c.type.startsWith("ev_household_planner/") && !/subscribe|history|insight|state|statistics/.test(c.type)).map((c) => c.type));
    assert.deepEqual(sent, []);
    assert.equal(await page.evaluate(() => JSON.stringify(window.harness.state)), before);
    assert.deepEqual(await userData(), { ev_planner_layout: "simple", ev_planner_mode_asked: "classic" });
    assert.deepEqual(await calls("settings"), []);
    assert.ok(state.vehicles.every((v) => v.plan_forecast));
  });
});

test("modes: the standalone app and the embedded pop-ups work in every mode", async () => {
  for (const layout of ["simple", "classic", "futuristic"]) {
    await withPanel(household("simple"), { userData: { ev_planner_layout: layout, ev_planner_mode_asked: layout } }, async ({ page }) => {
      await page.waitForFunction((m) => window.harness.panel._mode() === m, layout);
      // The car in a pop-up, as a card opens it: always the newer car page, never asked anything.
      // As the cards make them: the car in a pop-up ("embed"), and the app card ("card").
      const made = (kind) => page.evaluate(async (k) => {
        const panel = document.createElement("ev-planner-panel");
        panel.panel = { config: {} };
        panel.narrow = true;
        if (k === "embed") panel.embed = { view: "/car/tesla_model_y" };
        else { panel.setAttribute("card", ""); panel.route = { path: "/cars" }; }
        document.body.appendChild(panel);
        panel.hass = window.harness.hass;
        for (let i = 0; i < 150 && !panel.shadowRoot?.querySelector(".content > *:not(.loading)"); i += 1) await new Promise((r) => setTimeout(r, 20));
        await new Promise((r) => setTimeout(r, 100));
        const out = { page: Boolean(panel.shadowRoot.querySelector(".content > *:not(.loading)")), classic: panel.hasAttribute("classic"), asked: Boolean(panel.shadowRoot.querySelector(".mode-ask-root")) };
        panel.remove();
        return out;
      }, kind);
      assert.deepEqual(await made("embed"), { page: true, classic: false, asked: false }, `${layout}: the pop-up`);
      assert.deepEqual(await made("card"), { page: true, classic: false, asked: false }, `${layout}: the app card`);
      // The app on the home screen: the panel with "app".
      await page.evaluate(() => window.harness.panel.setAttribute("app", ""));
      await page.evaluate(() => window.harness.panel._render());
      assert.ok(await page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".content > *")), `${layout}: the app`);
    });
  }
});
