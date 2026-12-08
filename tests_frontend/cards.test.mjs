/* The dashboard cards: loading them costs little (the panel's code is fetched when the first
   card is shown, not before), and each card draws with a household's state. */

import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";

import { DESKTOP, FRONTEND, PHONE, fixture, keepPicture, launch, openPage, serve } from "./lib/setup.mjs";

const DOMAIN = "ev_household_planner";
const PANEL = "/frontend/ev-planner-panel.js?v=test";
const CARDS = "/frontend/ev-planner-cards.js?v=test";
const TAGS = ["household", "car", "car-large", "guest", "charger", "bubble", "climate", "climate-tile", "climate-bubble", "learning", "place", "app", "car-next", "tonight", "wheel", "week"].map((kind) => `ev-planner-${kind}-card`);

/* Every card, as a dashboard would configure it for the two-cars household. */
const CONFIGS = [
  ["ev-planner-household-card", {}, "Tesla Model Y"],
  ["ev-planner-car-card", { vehicle: "tesla_model_y" }, "Tesla Model Y"],
  ["ev-planner-car-large-card", { vehicle: "renault_zoe" }, "Renault Zoe"],
  ["ev-planner-guest-card", {}, null],
  ["ev-planner-charger-card", { charger: "garage" }, "Garage"],
  ["ev-planner-bubble-card", { vehicle: "tesla_model_y" }, "Tesla Model Y"],
  ["ev-planner-bubble-card", { charger: "garage", name: "Wallbox" }, "Wallbox"],
  ["ev-planner-bubble-card", { guest: true }, null],
  ["ev-planner-car-card", { vehicle: "sold_last_year" }, "sold_last_year"],
  ["ev-planner-climate-card", { vehicle: "tesla_model_y" }, "Tesla Model Y"],
  ["ev-planner-climate-tile-card", { vehicle: "tesla_model_y" }, "Tesla Model Y"],
  ["ev-planner-climate-bubble-card", { vehicle: "tesla_model_y" }, "Tesla Model Y"],
  ["ev-planner-learning-card", { vehicle: "tesla_model_y" }, null],
  ["ev-planner-place-card", {}, null],
];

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

async function withPage(options, run) {
  const state = fixture("two-cars");
  // The Tesla's climate is on, for the climate cards.
  state.vehicles.find((v) => v.id === "tesla_model_y").climate = { entity: "climate.tesla_model_y", on: true, started_at: null, inside: 14.5, outside: 6 };
  const opened = await openPage(browser, server.url, { now: state.now, ...options });
  try {
    await run({ ...opened, state });
    assert.deepEqual(opened.errors, [], "nothing in the console");
  } catch (err) {
    await keepPicture(opened.page, `cards ${err.message.slice(0, 40)}`);
    throw err;
  } finally {
    await opened.context.close();
  }
}

/* Runs in the page: all the cards on the page, drawn. */
async function mountAll([state, configs, lang]) {
  const harness = window.harness;
  await harness.loadCards();
  harness.makeHass(state, { lang });
  const cards = configs.map(([type, config]) => harness.mountCard(type, config));
  for (let i = 0; i < 200 && cards.some((card) => !card.shadowRoot.querySelector("ha-card").childElementCount); i += 1) await new Promise((resolve) => setTimeout(resolve, 10));
  return cards.map((card) => card.shadowRoot.querySelector("ha-card").childElementCount);
}

test("loading the cards does not fetch the panel; the first card on the page does", async () => {
  await withPage({}, async ({ page, requests, state }) => {
    const before = await page.evaluate(async (tags) => {
      await window.harness.loadCards();
      return {
        defined: [...tags, "ev-planner-dialog", "ev-planner-card-editor"].filter((tag) => customElements.get(tag)),
        panel: Boolean(customElements.get("ev-planner-panel")),
        picker: window.customCards,
      };
    }, TAGS);
    // Registered at once, for dashboards and for the card picker.
    assert.deepEqual(before.defined, [...TAGS, "ev-planner-dialog", "ev-planner-card-editor"]);
    assert.deepEqual(before.picker.map((card) => card.type), TAGS);
    for (const card of before.picker) {
      assert.match(card.name, /^EV Planner – \S/);
      assert.ok(card.description.length > 10 && card.preview === true, `${card.type} is described`);
    }
    assert.ok(requests.includes(CARDS));
    assert.deepEqual(requests.filter((path) => path.includes("ev-planner-panel")), [], "the panel was not fetched with the cards");
    assert.equal(before.panel, false);

    // A card that is made and configured, but not on a page, still costs nothing.
    const made = await page.evaluate(async (s) => {
      window.harness.makeHass(s);
      const card = document.createElement("ev-planner-car-card");
      card.setConfig({ type: "custom:ev-planner-car-card", vehicle: "tesla_model_y" });
      card.hass = window.harness.hass;
      window.pending = card;
      const stub = await customElements.get("ev-planner-bubble-card").getStubConfig(window.harness.hass);
      let refused = "";
      try {
        card.setConfig({ type: "custom:ev-planner-car-card" });
      } catch (err) {
        refused = err.message;
      }
      return { size: card.getCardSize(), stub, refused, editor: customElements.get("ev-planner-car-card").getConfigElement().localName };
    }, state);
    // A card without its car is not refused: it asks for one, and the editor stays open (#50).
    assert.deepEqual(made, { size: 3, stub: { vehicle: "renault_zoe" }, refused: "", editor: "ev-planner-card-editor" });
    assert.deepEqual(requests.filter((path) => path.includes("ev-planner-panel")), []);

    // On the page: now the panel's code comes, once, from the address the panel itself uses.
    await page.evaluate(() => {
      window.pending.setConfig({ type: "custom:ev-planner-car-card", vehicle: "tesla_model_y" });
      document.body.appendChild(window.pending);
      document.body.appendChild(document.createElement("ev-planner-guest-card")).hass = window.harness.hass;
    });
    await page.waitForFunction(() => window.pending.shadowRoot.querySelector("ha-card .evc"), null, { timeout: 5000 });
    assert.deepEqual(requests.filter((path) => path.includes("ev-planner-panel")), [PANEL]);
    assert.match(await page.evaluate(() => window.pending.shadowRoot.textContent), /Tesla Model Y/);
  });
});

describe("every card draws in each look the household has chosen (#50: the large car card in Classic)", { concurrency: 3 }, () => {
  for (const look of ["simple", "classic", "futuristic"]) {
    test(look, async () => {
      await withPage({ size: PHONE, lang: "en" }, async ({ page, state }) => {
        state.mode_default = look;
        const drawn = await page.evaluate(mountAll, [state, CONFIGS, "en"]);
        assert.ok(drawn.every((count) => count > 0), `every card has content in ${look}: ${drawn.join()}`);
      });
    });
  }
});

describe("every card draws", { concurrency: 4 }, () => {
  for (const [device, size] of [["phone", PHONE], ["desktop", DESKTOP]]) {
    for (const lang of ["da", "en"]) {
      test(`${device}, ${lang}`, async () => {
        await withPage({ size, lang }, async ({ page, state }) => {
          const drawn = await page.evaluate(mountAll, [state, CONFIGS, lang]);
          assert.ok(drawn.every((count) => count > 0), `every card has content: ${drawn.join()}`);
          const seen = await page.evaluate(async ([tags, lang]) => {
            const harness = window.harness;
            const { TEXT } = await harness.loadPanel();
            const keys = new Set(Object.keys({ ...TEXT.en, ...TEXT.da }).filter((key) => TEXT[lang][key] !== key));
            const problems = [];
            const cards = [...document.querySelectorAll(tags.join(","))];
            for (const card of cards) {
              const name = `${card.localName} ${JSON.stringify(card._config)}`;
              for (const { text, where } of harness.texts(card)) {
                if (/\bundefined\b|\bNaN\b|\bnull\b|\[object /.test(text)) problems.push(`${name}: "${text}" (${where})`);
                else if (keys.has(text)) problems.push(`${name}: not translated: "${text}"`);
              }
              for (const attribute of harness.brokenAttributes(card)) problems.push(`${name}: ${attribute}`);
              const inner = card.shadowRoot.querySelector("ha-card");
              // The household card scrolls sideways when the line is long; nothing else is wider than its card.
              if (inner.scrollWidth > inner.clientWidth + 1) problems.push(`${name}: ${inner.scrollWidth}px of content in ${inner.clientWidth}px`);
              if (card.shadowRoot.querySelector(".evc-loading")) problems.push(`${name}: still loading`);
            }
            const page = document.scrollingElement;
            if (page.scrollWidth > page.clientWidth) problems.push(`the document is ${page.scrollWidth}px wide in a ${page.clientWidth}px window`);
            return { problems, texts: cards.map((card) => card.shadowRoot.textContent.replace(/\s+/g, " ").trim()), subscriptions: harness.calls.filter((c) => c.type.endsWith("/subscribe")).length };
          }, [TAGS, lang]);
          assert.deepEqual(seen.problems, []);
          CONFIGS.forEach(([type, , expected], i) => {
            if (expected) assert.ok(seen.texts[i].includes(expected), `${type} shows "${expected}": ${seen.texts[i].slice(0, 120)}`);
          });
          assert.match(seen.texts[1], /27 %/);
          assert.match(seen.texts[5], /27 % → 90 %/);
          // All cards on a page share one connection to EV Planner.
          assert.equal(seen.subscriptions, 1);
        });
      });
    }
  }
});

test("the Bubble card's menu sets the mode, and a tap on a card opens the car in a pop-up", async () => {
  await withPage({ size: PHONE }, async ({ page, state }) => {
    await page.evaluate(mountAll, [state, CONFIGS, "en"]);
    await page.locator('ev-planner-bubble-card [data-act="bub-modes"]').click();
    await page.locator('ev-planner-bubble-card .bub-menu [data-mode="charge_now"]').click();
    await page.waitForFunction((type) => window.harness.calls.some((c) => c.type === type), `${DOMAIN}/vehicle_set`, { timeout: 5000 });
    assert.deepEqual(
      await page.evaluate((type) => window.harness.calls.filter((c) => c.type === type), `${DOMAIN}/vehicle_set`),
      [{ type: `${DOMAIN}/vehicle_set`, vehicle_id: "tesla_model_y", settings: { mode: "charge_now" }, entry_id: state.entry_id }],
    );

    await page.locator("ev-planner-car-card .evc").first().click();
    await page.waitForFunction(() => document.querySelector("ev-planner-dialog")?.shadowRoot.querySelector("ev-planner-panel")?.shadowRoot.querySelector(".car-page"), null, { timeout: 5000 });
    const popup = await page.evaluate(() => {
      const dialog = document.querySelector("ev-planner-dialog");
      const panel = dialog.shadowRoot.querySelector("ev-planner-panel");
      return { id: panel.shadowRoot.querySelector(".car-page").dataset.id, embed: panel.hasAttribute("embed"), link: dialog.shadowRoot.querySelector("a.open").getAttribute("href") };
    });
    assert.deepEqual(popup, { id: "tesla_model_y", embed: true, link: "/ev-planner/car/tesla_model_y" });
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.querySelector("ev-planner-dialog").hidden === true, null, { timeout: 5000 });
  });
});

test("the pop-up and the card editor fetch the panel themselves when no card has", async () => {
  await withPage({ lang: "da" }, async ({ page, requests, state }) => {
    const result = await page.evaluate(async (s) => {
      const harness = window.harness;
      // Home Assistant's form, which is not here: it only keeps what the editor gives it.
      customElements.define("ha-form", class extends HTMLElement {});
      await harness.loadCards();
      harness.makeHass(s, { lang: "da" });
      const editor = document.body.appendChild(document.createElement("ev-planner-card-editor"));
      editor.setConfig({ type: "custom:ev-planner-car-card", vehicle: "tesla_model_y" });
      editor.hass = harness.hass;
      const early = Boolean(customElements.get("ev-planner-panel"));
      for (let i = 0; i < 200 && !(editor.querySelector("ha-form")?.schema?.[0]?.selector.select.options.length); i += 1) await new Promise((resolve) => setTimeout(resolve, 10));
      const form = editor.querySelector("ha-form");
      const changed = new Promise((resolve) => editor.addEventListener("config-changed", (ev) => resolve(ev.detail.config), { once: true }));
      form.dispatchEvent(new CustomEvent("value-changed", { detail: { value: { vehicle: "renault_zoe", name: "", tap_action: "popup" } } }));

      const dialog = document.body.appendChild(document.createElement("ev-planner-dialog"));
      dialog.showDialog({ view: "guest", title: "Gæst", hass: harness.hass });
      for (let i = 0; i < 200 && !dialog.shadowRoot.querySelector("ev-planner-panel")?.shadowRoot.querySelector(".guest-page"); i += 1) await new Promise((resolve) => setTimeout(resolve, 10));
      return {
        early,
        fields: form.schema.map((item) => item.name),
        cars: form.schema[0].selector.select.options,
        labels: form.schema.map((item) => form.computeLabel(item)),
        data: form.data,
        changed: await changed,
        guest: Boolean(dialog.shadowRoot.querySelector("ev-planner-panel")?.shadowRoot.querySelector(".guest-page")),
        open: dialog.shadowRoot.querySelector("a.open")?.textContent,
      };
    }, state);
    assert.equal(result.early, false, "the editor was made before the panel was fetched");
    assert.deepEqual(result.fields, ["vehicle", "name", "tap_action"]);
    assert.deepEqual(result.cars, [{ value: "renault_zoe", label: "Renault Zoe" }, { value: "tesla_model_y", label: "Tesla Model Y" }]);
    assert.deepEqual(result.labels, ["Bil", "Navn (valgfrit)", "Tryk på kortet"]);
    assert.equal(result.data.vehicle, "tesla_model_y");
    assert.deepEqual(result.changed, { type: "custom:ev-planner-car-card", vehicle: "renault_zoe" });
    assert.equal(result.guest, true, "the pop-up shows the guest page");
    assert.match(result.open, /Åbn i EV Planner/);
    assert.deepEqual(requests.filter((path) => path.includes("ev-planner-panel")), [PANEL]);
  });
});

test("the whole planner as a card: its own tabs, and the address stays", async () => {
  await withPage({ size: PHONE }, async ({ page, state }) => {
    const before = await page.evaluate(() => location.pathname);
    await page.evaluate(async (s) => {
      await window.harness.loadCards();
      window.harness.makeHass(s);
      const card = document.createElement("ev-planner-app-card");
      card.setConfig({ type: "custom:ev-planner-app-card", view: "home" });
      card.hass = window.harness.hass;
      document.body.appendChild(card);
    }, state);
    await page.waitForFunction(() => document.querySelector("ev-planner-app-card")?.shadowRoot?.querySelector("ev-planner-panel")?.shadowRoot?.querySelector(".tabs button"), null, { timeout: 8000 });
    const seen = await page.evaluate(() => {
      const panel = document.querySelector("ev-planner-app-card").shadowRoot.querySelector("ev-planner-panel");
      panel._setTab("guest");
      return { card: panel.hasAttribute("card"), menu: panel.shadowRoot.querySelector("ha-menu-button") === null, tab: panel._tab, path: location.pathname };
    });
    assert.deepEqual(seen, { card: true, menu: true, tab: "guest", path: before });
    // The tab bar and the quick button stay inside the card, also when the card is shorter than the screen (2.5.2b14).
    const inside = await page.evaluate(async () => {
      const card = document.querySelector("ev-planner-app-card");
      card.style.cssText = "display:block;margin:40px 0;--evp-app-height:520px";
      await new Promise((resolve) => setTimeout(resolve, 300));
      const box = card.shadowRoot.querySelector("ha-card").getBoundingClientRect();
      const root = card.shadowRoot.querySelector("ev-planner-panel").shadowRoot;
      return [".tabs", ".qfab"].map((s) => root.querySelector(s)).filter(Boolean).map((el) => {
        const r = el.getBoundingClientRect();
        return r.top >= box.top - 1 && r.bottom <= box.bottom + 1 && r.left >= box.left - 1 && r.right <= box.right + 1;
      });
    });
    assert.ok(inside.length > 0 && inside.every(Boolean), `inside the card: ${inside}`);
  });
});

test("a card just added, without its car or charger, asks for one instead of failing (#50)", async () => {
  await withPage({ size: PHONE }, async ({ page, state }) => {
    const said = await page.evaluate(async (s) => {
      await window.harness.loadCards();
      window.harness.makeHass(s);
      const out = [];
      for (const [tag, config] of [["ev-planner-car-large-card", {}], ["ev-planner-charger-card", {}], ["ev-planner-bubble-card", {}]]) {
        const card = document.createElement(tag);
        card.setConfig({ type: `custom:${tag}`, ...config });
        card.hass = window.harness.hass;
        document.body.appendChild(card);
        out.push(card);
      }
      await new Promise((resolve) => setTimeout(resolve, 1500));
      return out.map((card) => card.shadowRoot.querySelector(".evc-msg")?.textContent);
    }, state);
    assert.deepEqual(said, ["Choose a car in the card's settings.", "Choose a charger in the card's settings.", "Choose a car, a charger or the guest in the card's settings."]);
  });
});

test("the climate cards' clay car finds its colours and shadows, also for a car whose id starts with a digit", async () => {
  await withPage({ size: DESKTOP }, async ({ page, state }) => {
    // Home Assistant's ids are ULIDs: "01M59TAC…". CSS.escape makes "\30 1M59…" of one, which no url(#…) can name.
    const tesla = state.vehicles.find((v) => v.id === "tesla_model_y");
    tesla.id = "01M59TAC12D9P50SH4HK4RN1JA";
    const configs = ["climate", "climate-tile", "climate-bubble"].map((kind) => [`ev-planner-${kind}-card`, { vehicle: tesla.id }]);
    await page.evaluate(mountAll, [state, configs, "en"]);
    const missing = await page.evaluate(() =>
      [...document.querySelectorAll("#cards > *")].flatMap((card) => {
        const root = card.shadowRoot;
        const svg = root.querySelector("svg.cabin");
        if (!svg) return [`${card.localName}: no cabin`];
        const refs = [...svg.querySelectorAll("*")].flatMap((el) => ["fill", "stroke", "filter", "clip-path"].map((name) => el.getAttribute(name)).filter((value) => value?.startsWith("url(")));
        return refs.map((ref) => ref.slice(5, -1)).filter((id) => !/^[A-Za-z][\w-]*$/.test(id) || !root.getElementById(id)).map((id) => `${card.localName}: ${id}`);
      }),
    );
    assert.deepEqual(missing, []);
  });
});

test("the place card's labels stay put when Home Assistant sends an update (they do not pop in again)", async () => {
  await withPage({ size: DESKTOP }, async ({ page, state }) => {
    await page.evaluate(mountAll, [state, [["ev-planner-place-card", {}]], "en"]);
    await page.waitForFunction(() => document.querySelector("ev-planner-place-card")?.shadowRoot?.querySelector(".cs-label"), null, { timeout: 8000 });
    const same = await page.evaluate(async () => {
      const card = document.querySelector("ev-planner-place-card");
      const labels = () => [...card.shadowRoot.querySelectorAll(".cs-label")];
      const before = labels();
      // A dashboard gets a new hass for every entity that changes anywhere in the house.
      for (let i = 0; i < 3; i += 1) {
        card.hass = { ...card.hass };
        await new Promise((resolve) => setTimeout(resolve, 20));
      }
      const after = labels();
      return { count: before.length, kept: after.length === before.length && after.every((el, i) => el === before[i]) };
    });
    assert.ok(same.count > 0, "the picture has labels");
    assert.equal(same.kept, true);
  });
});

test("while the week plan steers, the cards tell its next charge as the panel does: one charge at a time, also for a car out of the plug", async () => {
  await withPage({ lang: "en" }, async ({ page, state }) => {
    state.settings = { ...state.settings, insight: true, insight_use: true };
    const tesla = state.vehicles.find((v) => v.id === "tesla_model_y");
    const zoe = state.vehicles.find((v) => v.id === "renault_zoe");
    // The Tesla waits for its night, laid out with Thursday's charge in the same plan (2.5.2b2: two charges a day
    // apart). Before, the cards said "22:00–02:00" from its first start to its last end.
    tesla.status = "planned";
    tesla.control = "pause";
    tesla.plan = {
      ...tesla.plan,
      segments: [
        { start: "2026-11-10T22:00:00+01:00", end: "2026-11-10T22:30:00+01:00" },
        { start: "2026-11-11T01:00:00+01:00", end: "2026-11-11T04:00:00+01:00" },
        { start: "2026-11-12T23:00:00+01:00", end: "2026-11-13T02:00:00+01:00" },
      ],
      start: "2026-11-10T22:00:00+01:00",
      end: "2026-11-13T02:00:00+01:00",
    };
    zoe.plan = null;
    state.week = {
      cars: {
        tesla_model_y: {
          steer: true,
          charges: [
            { start: "2026-11-10T22:00:00+01:00", end: "2026-11-10T22:30:00+01:00", kwh: 5, cost: 6, level: 35, run: 1 },
            { start: "2026-11-11T01:00:00+01:00", end: "2026-11-11T04:00:00+01:00", kwh: 30, cost: 30, level: 90, run: 1 },
            { start: "2026-11-12T23:00:00+01:00", end: "2026-11-13T02:00:00+01:00", kwh: 20, cost: 22, level: 80, run: 2 },
          ],
        },
        renault_zoe: { steer: true, charges: [{ start: "2026-11-12T01:00:00+01:00", end: "2026-11-12T03:00:00+01:00", kwh: 12, cost: 11, level: 80, run: 3 }] },
      },
    };
    const configs = [
      ["ev-planner-car-card", { vehicle: "tesla_model_y" }],
      ["ev-planner-car-card", { vehicle: "renault_zoe" }],
      ["ev-planner-bubble-card", { vehicle: "tesla_model_y" }],
      ["ev-planner-bubble-card", { vehicle: "renault_zoe" }],
      ["ev-planner-household-card", {}],
      ["ev-planner-charger-card", { charger: "garage" }],
      ["ev-planner-car-large-card", { vehicle: "tesla_model_y" }],
    ];
    await page.evaluate(mountAll, [state, configs, "en"]);
    const texts = await page.evaluate(() => [...document.querySelectorAll("[class], ev-planner-car-card, ev-planner-bubble-card, ev-planner-household-card, ev-planner-charger-card, ev-planner-car-large-card")]
      .filter((el) => el.shadowRoot && el.localName.startsWith("ev-planner-"))
      .map((el) => el.shadowRoot.textContent.replace(/\s+/g, " ").trim()));
    const [car, zoeCard, bubble, zoeBubble, household, charger, large] = texts;
    // The Tesla's night as one charge, its own cost; not to Thursday.
    assert.match(car, /22–04/);
    assert.match(car, /36,00|36\.00/);
    assert.doesNotMatch(car, /02:00|02\.00/);
    assert.match(large, /22–04/);
    assert.match(bubble, /starts 22[:.]00/);
    // The Zoe out of the plug: its charge on Thursday night, and that it is not plugged in.
    assert.match(zoeCard, /Thu 01–03/);
    assert.match(zoeBubble, /Thu 01–03/);
    assert.match(zoeBubble, /plugged/i);
    assert.match(household, /22[:.]00/);
    assert.match(charger, /Tesla Model Y at 22[:.]00/);
  });
});

test("the cards in the newer design: each a part of the panel's pages, drawn by the panel, and another page opens in the pop-up", async () => {
  await withPage({ lang: "en", size: DESKTOP }, async ({ page, state }) => {
    state.settings = { ...state.settings, insight: true, insight_use: true };
    const seen = await page.evaluate(async (s) => {
      const harness = window.harness;
      await harness.loadCards();
      harness.makeHass(s, { lang: "en" });
      const cards = [
        ["ev-planner-car-next-card", { vehicle: "tesla_model_y" }],
        ["ev-planner-tonight-card", {}],
        ["ev-planner-wheel-card", {}],
        ["ev-planner-week-card", {}],
      ].map(([type, config]) => harness.mountCard(type, config));
      const inner = (card) => card.shadowRoot.querySelector("ev-planner-panel")?.shadowRoot;
      for (let i = 0; i < 400 && cards.some((card) => !inner(card)?.querySelector(".x-part .x-card")); i += 1) await new Promise((r) => setTimeout(r, 10));
      await new Promise((r) => setTimeout(r, 800));
      const out = cards.map((card) => ({
        part: card.shadowRoot.querySelector("ev-planner-panel")?.hasAttribute("part"),
        text: inner(card)?.querySelector(".content")?.textContent.replace(/\s+/g, " ").trim() || "",
        tabs: Boolean(inner(card)?.querySelector("nav.tabs button:not([hidden])")?.offsetParent),
        wide: card.getBoundingClientRect().width,
        inner: inner(card)?.querySelector(".x-part > .x-card, .x-part .x-next")?.getBoundingClientRect().width || 0,
        wheel: Boolean(inner(card)?.querySelector("ev-planner-wheel")),
      }));
      // Another page asked for from a part (a car in "I aften") opens in the pop-up; the card stays as it is.
      cards[1].shadowRoot.querySelector("ev-planner-panel")._openCar("renault_zoe");
      await new Promise((r) => setTimeout(r, 300));
      const dialog = document.querySelector("ev-planner-dialog");
      return { out, popup: dialog && !dialog.hidden ? dialog.shadowRoot.querySelector("ev-planner-panel")?._embed?.view : null, still: inner(cards[1]).querySelector(".x-part .x-tn-h") !== null };
    }, state);
    const [car, tonight, wheel, week] = seen.out;
    for (const one of seen.out) {
      assert.equal(one.part, true);
      assert.equal(one.tabs, false, "no tabs in a card");
      assert.ok(Math.abs(one.inner - one.wide) < 2, `the part is as wide as its card: ${one.inner} in ${one.wide}`);
    }
    assert.match(car.text, /Tesla Model Y/);
    assert.match(car.text, /Smart/);
    assert.equal(car.wheel, true, "the car's clock");
    assert.match(tonight.text, /Renault Zoe/);
    assert.equal(wheel.wheel, true, "the cars' clock");
    assert.match(week.text, /Renault Zoe/);
    assert.equal(seen.popup, "car/renault_zoe");
    assert.equal(seen.still, true);
  });
});

test("a card whose panel code cannot be fetched says so and tries again; from EV Planner's own address when not beside it (#50)", async () => {
  await withPage({ size: PHONE }, async ({ page, state, errors }) => {
    const { readFile } = await import("node:fs/promises");
    const { join } = await import("node:path");
    const body = await readFile(join(FRONTEND, "ev-planner-panel.js"));
    // Nowhere: the card says so instead of standing empty.
    await page.route("**/ev-planner-panel.js*", (route) => route.abort());
    const said = await page.evaluate(async (s) => {
      await window.harness.loadCards();
      window.harness.makeHass(s);
      const card = window.harness.mountCard("ev-planner-car-large-card", { vehicle: "tesla_model_y" });
      for (let i = 0; i < 200 && !card.shadowRoot.querySelector(".evc-fail"); i += 1) await new Promise((resolve) => setTimeout(resolve, 10));
      return card.shadowRoot.querySelector(".evc-fail")?.textContent;
    }, state);
    assert.equal(said, "EV Planner could not be loaded. Reload the page.");
    // Not beside the cards (an old copy loaded them), but at EV Planner's own address: the card is drawn.
    await page.unroute("**/ev-planner-panel.js*");
    await page.route("**/frontend/ev-planner-panel.js*", (route) => route.abort());
    await page.route("**/ev_household_planner_static/ev-planner-panel.js*", (route) => route.fulfill({ status: 200, contentType: "text/javascript", body }));
    const drawn = await page.evaluate(async () => {
      const card = document.querySelector("ev-planner-car-large-card");
      for (let i = 0; i < 600 && (card.shadowRoot.querySelector(".evc-fail") || !card.shadowRoot.querySelector("ha-card").childElementCount); i += 1) await new Promise((resolve) => setTimeout(resolve, 10));
      return { fail: Boolean(card.shadowRoot.querySelector(".evc-fail")), children: card.shadowRoot.querySelector("ha-card").childElementCount };
    });
    assert.equal(drawn.fail, false);
    assert.ok(drawn.children > 0);
    // The failed fetches and EV Planner's own note of them are expected here.
    errors.splice(0, errors.length, ...errors.filter((line) => !/EV Planner|ev-planner-panel|net::ERR|Failed to fetch|dynamically imported/i.test(line)));
  });
});
