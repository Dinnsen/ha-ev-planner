/* The README's feature cut-outs: one part of a page each (the price clock, tonight, the departures …), in English
   and Danish, from the tests' own page and fixtures. Writes docs/images/features/<lang>/<name>.jpg.

   Run it with:  NODE_PATH=$(npm root -g) node tests_frontend/readme-crops.mjs [name ...]
   then each is fitted into 560 x 400 on its own background, so the README's grid is even:
   for f in docs/images/features/{en,da}/*.jpg; do bg=$(convert "$f" -format '%[pixel:p{2,2}]' info:);
     convert "$f" -resize 560x400 -background "$bg" -gravity center -extent 560x400 -strip -quality 84 "$f"; done */

import { mkdirSync } from "node:fs";
import { join } from "node:path";

import { PHONE, ROOT, fixture, launch, openPage, serve } from "./lib/setup.mjs";

const OUT = join(ROOT, "docs", "images", "features");
const LAYOUT = { futuristic: "futuristic", classic: "simple", modern: "classic" };
const CHECK = { id: "charger_status:carport", key: "charger_status", subject: "carport", vars: { charger: "Carport", now: "Status", better: "Status Connector" }, fix: { kind: "charger" } };

/* name, mode, fixture, the page, and the part of it that is cut out. */
const CROPS = [
  { name: "clock", mode: "classic", tab: "cars", car: "tesla_model_y", part: "section.hero" },
  { name: "battery", mode: "classic", tab: "cars", car: "tesla_model_y", part: "section.panel.charging" },
  { name: "low-price", mode: "classic", tab: "cars", car: "tesla_model_y", view: "rules", tile: "price", part: ".sheet .rule:has(.low-steps)", change: lowSteps },
  { name: "tonight", mode: "futuristic", tab: "cars", part: ".x-tn" },
  { name: "week", mode: "futuristic", tab: "cars", part: ".x-week" },
  { name: "wheel", mode: "futuristic", tab: "front", part: ".x-wheel-card.cars" },
  { name: "departures", mode: "futuristic", tab: "front", part: ".x-deps-card" },
  { name: "quick", mode: "futuristic", tab: "front", quick: true, part: ".x-quick" },
  { name: "car3d", mode: "futuristic", tab: "cars", car: "tesla_model_y", part: ".x-car3d" },
  { name: "house", mode: "modern", tab: "home", state: "shared-supply", part: "section.ev-top" },
  { name: "house-wheel", mode: "futuristic", tab: "home", state: "shared-supply", part: ".x-wheel-card.house" },
  { name: "learning", mode: "futuristic", tab: "history", part: ".x-learned-card" },
  { name: "guest", mode: "modern", tab: "guest", state: "guest-charging", part: "section.panel.guest" },
  { name: "history", mode: "modern", tab: "past", part: "section.panel.hist-hero" },
  { name: "check", mode: "futuristic", tab: "front", part: ".x-check", change: (s) => (s.checks = [CHECK]) },
];

function lowSteps(state) {
  const car = state.vehicles.find((v) => v.id === "tesla_model_y");
  if (car) car.settings = { ...car.settings, low_price_charging: true, low_price_level: 1, low_price_soc: 50, low_price_steps: [[0.75, 80], [0.5, 100]] };
}

const only = process.argv.slice(2);
const browser = await launch();
const server = await serve();
let failed = false;
try {
  for (const lang of ["en", "da"]) {
    mkdirSync(join(OUT, lang), { recursive: true });
    for (const crop of CROPS) {
      if (only.length && !only.includes(crop.name)) continue;
      const state = fixture(crop.state || "two-cars");
      state.mode_default = LAYOUT[crop.mode];
      crop.change?.(state);
      const { page, context, errors } = await openPage(browser, server.url, { size: PHONE, scale: 2, lang, now: state.now, motion: true });
      try {
        await page.evaluate((layout) => { window.harness.userData = { ev_planner_layout: layout, ev_planner_mode_asked: true }; }, LAYOUT[crop.mode]);
        await page.evaluate(([s, l]) => window.harness.mountPanel(s, { lang: l }).then(() => null), [state, lang]);
        await page.waitForTimeout(1500);
        const tap = (sel) => page.locator(`ev-planner-panel ${sel}`).first().click({ timeout: 5000 });
        await page.evaluate((tab) => window.harness.panel._setTab(tab), crop.tab);
        await page.waitForTimeout(800);
        if (crop.car) {
          await page.evaluate((id) => window.harness.panel._openCar(id), crop.car);
          await page.waitForTimeout(900);
        }
        if (crop.view) await tap(`[data-act="car-view"][data-view="${crop.view}"]`);
        if (crop.tile) await tap(`[data-act="tile"][data-tile="${crop.tile}"]`);
        if (crop.quick) await tap(".qfab");
        await page.waitForTimeout(1800);
        // The bars and buttons that stay on the screen are not part of a cut-out.
        await page.evaluate(() => {
          const style = document.createElement("style");
          style.textContent = "nav.tabs, .qfab, .car-views, .hist-views, .x-views, .toast, .x-cambar { visibility: hidden !important; }";
          window.harness.panel.shadowRoot.appendChild(style);
        });
        const part = page.locator(`ev-planner-panel ${crop.part}`).first();
        await part.scrollIntoViewIfNeeded();
        await page.waitForTimeout(600);
        await part.screenshot({ path: join(OUT, lang, `${crop.name}.jpg`), type: "jpeg", quality: 88 });
        console.log(lang, crop.name, errors.length ? `errors: ${errors.join("; ")}` : "ok");
      } catch (err) {
        failed = true;
        console.log(lang, crop.name, "FAILED", String(err).split("\n")[0]);
      } finally {
        await context.close();
      }
    }
  }
} finally {
  await browser.close();
  await server.close();
}
process.exit(failed ? 1 : 0);
