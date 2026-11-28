/* What Insight is, when its week plan is made to steer (2.5.0b112, the owner's decision): a pop-up from every place
   steering is switched on, in Classic, Modern and Futuristic, and behind "?" by the switch. It is information, not a
   question: closed, steering stays on. Its button opens Hjælp og log. Learning alone, or steering switched off, shows
   nothing. */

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

/* What Insight has learned: 21 days, the Tesla leaving at about 07.30 on weekdays and 10 at weekends. */
function learned(state) {
  const days = {};
  const start = new Date("2026-10-20T12:00:00");
  for (let i = 0; i < 21; i += 1) {
    const day = new Date(start.getTime() + i * 864e5);
    const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
    const weekend = day.getDay() === 0 || day.getDay() === 6;
    days[iso] = { km: 30, out: weekend ? 10 : 7.5 };
  }
  const [zoe, tesla] = state.vehicles.map((v) => v.id);
  return {
    cars: { [tesla]: { name: "Tesla Model Y", days: 21, trips: 40 }, [zoe]: { name: "Renault Zoe", days: 21, trips: 12 } },
    detail: { [tesla]: { days, week: [] }, [zoe]: { days: {}, week: [] } },
  };
}

const MODES = {
  simple: { ev_planner_layout: "simple", ev_planner_mode_asked: "simple" },
  classic: { ev_planner_layout: "classic", ev_planner_mode_asked: "classic" },
  futuristic: { ev_planner_layout: "futuristic", ev_planner_mode_asked: "futuristic" },
};

async function withPanel({ mode = "simple", lang = "en", settings = {}, insight = "learned" } = {}, run) {
  const state = fixture("two-cars");
  state.mode_default = "simple";
  state.settings = { ...state.settings, language: lang, insight: true, insight_use: false, ...settings };
  const opened = await openPage(browser, server.url, { now: state.now, size: PHONE, lang });
  const { page, context, errors } = opened;
  const tools = {
    page,
    state,
    tap: (selector) => page.locator(`ev-planner-panel ${selector}`).first().click({ timeout: 5000 }),
    has: (selector) => page.evaluate((s) => Boolean(window.harness.panel.shadowRoot.querySelector(s)), selector),
    popup: () => page.evaluate(() => window.harness.panel.shadowRoot.querySelector(".steer-info-root .steer-info")?.innerText || null),
    shown: () => page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".steer-info-root .steer-info"), null, { timeout: 5000 }),
    settings: () => page.evaluate((t) => window.harness.calls.filter((c) => c.type === t).map((c) => c.settings), `${DOMAIN}/settings`),
    push: (next) => page.evaluate((s) => window.harness.push(s), next),
  };
  try {
    await page.evaluate(([data, ins]) => { window.harness.userData = data; window.harness.insight = ins; }, [MODES[mode], insight === "learned" ? learned(state) : insight]);
    await page.evaluate(([s, l]) => window.harness.mountPanel(s, { lang: l }).then(() => null), [state, lang]);
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".tabs button"));
    await page.waitForFunction(() => window.harness.calls.filter((c) => c.type === "frontend/get_user_data").length >= 2);
    await page.waitForFunction((m) => window.harness.panel._mode() === m, mode);
    await page.waitForTimeout(150);
    await run(tools);
    assert.deepEqual(errors, [], "nothing in the console");
    assert.deepEqual(await page.evaluate(() => window.harness.unknown), [], "every command had an answer");
  } catch (err) {
    await keepPicture(page, `steer-info ${mode} ${err.message.slice(0, 40)}`);
    throw err;
  } finally {
    await context.close();
  }
}

/* Indstillinger → Insight: from Classic's tab, or from the profile menu (Modern, and Futuristic's sheet). */
async function openInsightSettings({ tap, page }, mode) {
  if (mode === "simple") {
    await tap('nav.tabs button[data-tab="settings"]');
    await tap('[data-act="tile"][data-tile="insight"]');
    return;
  }
  if (mode === "futuristic") {
    await page.evaluate(() => window.harness.panel._xSetOpen("insight"));
    await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector(".x-setlayer .sheet-body .rule"));
    return;
  }
  await tap(".prof");
  await tap('[data-prof="settings"]');
  await tap('[data-act="tile"][data-tile="insight"]');
}

const STEER = { simple: '.sheet [data-act="hh-steer"]', classic: '.sheet .switch[data-key="insight_use"]', futuristic: '.x-setlayer .switch[data-key="insight_use"]' };

test("steer info: switched on in Insight's settings, in each mode, the pop-up says what Insight is and has learned; closed, steering stays on", async () => {
  for (const mode of ["simple", "classic", "futuristic"]) {
    // Classic's switch turns learning on with steering; it starts with learning off there, as a household may have it.
    const settings = mode === "simple" ? { insight: false } : {};
    await withPanel({ mode, settings }, async (tools) => {
      const { tap, has, popup, shown, settings: sent, page } = tools;
      await openInsightSettings(tools, mode);
      assert.equal(await has(".steer-info-root"), false, `${mode}: not before it is switched on`);
      await tap(STEER[mode]);
      await shown();
      assert.deepEqual((await sent()).at(-1), mode === "simple" ? { insight: true, insight_use: true } : { insight_use: true }, `${mode}: steering is on`);
      const text = await popup();
      assert.match(text, /Insight now steers the charging/);
      assert.match(text, /learns the cars' habits/);
      assert.match(text, /cheapest hours/);
      assert.match(text, /Days: 21 · charges: 13/, `${mode}: what it learned from`);
      assert.match(text, /Tesla Model Y\s*weekdays at about 07:30 · weekends at about 10:00/, `${mode}: the Tesla's usual departures`);
      assert.match(text, /Renault Zoe\s*no usual departures yet/);
      assert.match(text, /experimental/);
      assert.match(text, /log package/);
      // An obvious way out, and closing it sends nothing: steering stays on.
      const count = (await sent()).length;
      await tap('.steer-info [data-f="steer-info-ok"]');
      assert.equal(await has(".steer-info-root"), false, `${mode}: closed`);
      assert.equal((await sent()).length, count, `${mode}: closing changes nothing`);
      // The same explanation behind "?" by the switch.
      await tap(`${mode === "futuristic" ? ".x-setlayer" : ".sheet"} [data-act="steer-info"]`);
      await shown();
      await tap('.steer-info [data-f="steer-info-x"]');
      assert.equal(await has(".steer-info-root"), false);
      assert.equal(await page.evaluate(() => window.harness.calls.filter((c) => c.type.endsWith("/settings")).length), count);
    });
  }
});

test("steer info: switched on in Insight's pop-up (Modern and Futuristic), over it, with its own \"?\"", async () => {
  for (const mode of ["classic", "futuristic"]) {
    await withPanel({ mode }, async ({ tap, has, shown, page, settings }) => {
      await page.evaluate(() => window.harness.panel._xInsightOpen());
      await page.waitForFunction(() => window.harness.panel.shadowRoot.querySelector('.x-insight [data-ins="toggle"]'));
      await tap('.x-insight [data-ins="toggle"]');
      await shown();
      assert.deepEqual((await settings()).at(-1), { insight_use: true });
      assert.ok(await has(".x-insight"), `${mode}: Insight's pop-up stays under it`);
      await tap('.steer-info [data-f="steer-info-ok"]');
      assert.equal(await has(".steer-info-root"), false);
      await tap('.x-insight [data-ins="why"]');
      await shown();
    });
  }
});

test("steer info: not shown when steering is switched off, nor when learning alone is switched on", async () => {
  // Steering on, switched off: nothing.
  for (const mode of ["simple", "classic", "futuristic"]) {
    await withPanel({ mode, settings: { insight_use: true } }, async (tools) => {
      const { tap, has, page, settings } = tools;
      await openInsightSettings(tools, mode);
      await tap(STEER[mode]);
      await page.waitForFunction(() => window.harness.calls.some((c) => c.type.endsWith("/settings")));
      await page.waitForTimeout(250);
      assert.deepEqual((await settings()).at(-1), { insight_use: false });
      assert.equal(await has(".steer-info-root"), false, `${mode}: switched off`);
    });
  }
  // Learning alone switched on (steering off): nothing.
  for (const mode of ["simple", "classic"]) {
    await withPanel({ mode, settings: { insight: false, insight_use: false } }, async (tools) => {
      const { tap, has, page, settings } = tools;
      await openInsightSettings(tools, mode);
      await tap('.sheet .switch[data-key="insight"]');
      await page.waitForFunction(() => window.harness.calls.some((c) => c.type.endsWith("/settings")));
      await page.waitForTimeout(250);
      assert.deepEqual((await settings()).at(-1), { insight: true });
      assert.equal(await has(".steer-info-root"), false, `${mode}: learning alone`);
    });
  }
});

test("steer info: its button opens Hjælp og log, in each mode", async () => {
  for (const mode of ["simple", "classic", "futuristic"]) {
    await withPanel({ mode }, async ({ tap, has, shown, page }) => {
      await page.evaluate(() => window.harness.panel._steerInfoOpen());
      await shown();
      await tap('.steer-info [data-f="steer-info-help"]');
      assert.equal(await has(".steer-info-root"), false);
      const where = mode === "futuristic" ? ".x-setlayer" : ".sheet";
      await page.waitForFunction((w) => window.harness.panel.shadowRoot.querySelector(`${w} [data-act="help-make"]`), where, { timeout: 5000 });
      if (mode !== "futuristic") assert.equal(await page.evaluate(() => window.harness.panel._sheet), "help");
    });
  }
});

test("steer info: in Danish and English, and plainly when nothing is learned yet", async () => {
  await withPanel({ mode: "simple", lang: "da", settings: { insight: false } }, async (tools) => {
    await openInsightSettings(tools, "simple");
    await tools.tap(STEER.simple);
    await tools.shown();
    const text = await tools.popup();
    assert.match(text, /Insight styrer nu opladningen/);
    assert.match(text, /lærer bilernes vaner/);
    assert.match(text, /Dage: 21 · opladninger: 13/);
    assert.match(text, /hverdage ca\. kl\. 07\.30 · weekend ca\. kl\. 10\.00/);
    assert.match(text, /eksperimentel/);
    assert.match(text, /logpakke/);
    assert.match(text, /Hjælp og log/);
  });
  const empty = (state) => ({ cars: Object.fromEntries(state.vehicles.map((v) => [v.id, { name: v.name, days: 0, trips: 0 }])), detail: {} });
  const state = fixture("two-cars");
  for (const v of state.vehicles) v.history = [];
  await withPanel({ mode: "futuristic", insight: empty(state) }, async ({ page, shown, popup, push, state: shownState }) => {
    await push({ ...shownState, vehicles: shownState.vehicles.map((v) => ({ ...v, history: [] })) });
    await page.evaluate(() => window.harness.panel._steerInfoOpen());
    await shown();
    assert.match(await popup(), /Nothing yet\. It learns from today/);
  });
});
