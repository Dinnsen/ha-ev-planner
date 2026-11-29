/* The README's tour: every page in the three modes, in English and Danish, from the tests' own page and fixtures,
   so the pictures always show the panel as it is. Writes docs/images/tour/<lang>/<name>.jpg
   (made 600 px wide for the README with: convert <file> -resize 600x -strip -quality 82 <file>).

   Run it with:  NODE_PATH=$(npm root -g) node tests_frontend/readme-shots.mjs [name ...] */

import { mkdirSync } from "node:fs";
import { join } from "node:path";

import { PHONE, ROOT, fixture, launch, openPage, serve } from "./lib/setup.mjs";

const OUT = join(ROOT, "docs", "images", "tour");
const LAYOUT = { futuristic: "futuristic", classic: "simple", modern: "classic" };

/* name, mode, fixture, the page (tab, car, its view, a tile's sheet), the quick menu, a scroll, a change of state. */
const SHOTS = [
  { name: "futuristic-front", mode: "futuristic", tab: "front" },
  { name: "futuristic-front-departures", mode: "futuristic", tab: "front", scroll: ".x-front .x-deps-card" },
  { name: "futuristic-settings", mode: "futuristic", tab: "settings" },
  { name: "futuristic-cars", mode: "futuristic", tab: "cars" },
  { name: "futuristic-week", mode: "futuristic", tab: "cars", scroll: ".x-week, .x-weekcard, .x-card.x-week" },
  { name: "futuristic-car", mode: "futuristic", tab: "cars", car: "tesla_model_y" },
  { name: "futuristic-car-departures", mode: "futuristic", tab: "cars", car: "tesla_model_y", scroll: ".x-deps-card, .x-wkstrip" },
  { name: "futuristic-house", mode: "futuristic", tab: "home", state: "shared-supply" },
  { name: "futuristic-learning", mode: "futuristic", tab: "history" },
  { name: "futuristic-quick", mode: "futuristic", tab: "front", quick: true },
  { name: "classic-cars", mode: "classic", tab: "cars" },
  { name: "classic-car", mode: "classic", tab: "cars", car: "tesla_model_y" },
  { name: "classic-rules", mode: "classic", tab: "cars", car: "tesla_model_y", view: "rules" },
  { name: "classic-low-price", mode: "classic", tab: "cars", car: "tesla_model_y", view: "rules", tile: "price", rule: "low_price_charging", change: lowSteps },
  { name: "classic-settings", mode: "classic", tab: "settings" },
  { name: "modern-cars", mode: "modern", tab: "cars" },
  { name: "modern-car", mode: "modern", tab: "cars", car: "tesla_model_y" },
  { name: "modern-house", mode: "modern", tab: "home", state: "shared-supply" },
  { name: "guest", mode: "modern", tab: "guest", state: "guest-charging" },
  { name: "history", mode: "modern", tab: "past" },
  { name: "new-household", mode: "classic", tab: "cars", state: "empty" },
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
    for (const shot of SHOTS) {
      if (only.length && !only.includes(shot.name)) continue;
      const state = fixture(shot.state || "two-cars");
      state.mode_default = LAYOUT[shot.mode];
      shot.change?.(state);
      const { page, context, errors } = await openPage(browser, server.url, { size: PHONE, scale: 2, lang, now: state.now, motion: true });
      try {
        await page.evaluate((layout) => { window.harness.userData = { ev_planner_layout: layout, ev_planner_mode_asked: true }; }, LAYOUT[shot.mode]);
        await page.evaluate(([s, l]) => window.harness.mountPanel(s, { lang: l }).then(() => null), [state, lang]);
        await page.waitForTimeout(1500);
        const tap = (sel) => page.locator(`ev-planner-panel ${sel}`).first().click({ timeout: 5000 });
        await page.evaluate((tab) => window.harness.panel._setTab(tab), shot.tab);
        await page.waitForTimeout(800);
        if (shot.car) {
          await page.evaluate((id) => window.harness.panel._openCar(id), shot.car);
          await page.waitForTimeout(900);
        }
        if (shot.view) await tap(`[data-act="car-view"][data-view="${shot.view}"]`);
        if (shot.tile) await tap(`[data-act="tile"][data-tile="${shot.tile}"]`);
        if (shot.quick) await tap(".qfab");
        await page.waitForTimeout(1800);
        if (shot.rule) {
          await page.evaluate((key) => window.harness.panel.shadowRoot.querySelector(`.sheet .switch[data-key="${key}"]`)?.closest(".rule")?.scrollIntoView({ block: "start" }), shot.rule);
        }
        if (shot.scroll) {
          await page.evaluate((sel) => {
            const el = window.harness.panel.shadowRoot.querySelector(sel);
            if (el) el.scrollIntoView({ block: "start" });
            else window.scrollBy(0, 700);
          }, shot.scroll);
        }
        await page.waitForTimeout(700);
        await page.screenshot({ path: join(OUT, lang, `${shot.name}.jpg`), type: "jpeg", quality: 82 });
        console.log(lang, shot.name, errors.length ? `errors: ${errors.join("; ")}` : "ok");
      } catch (err) {
        failed = true;
        console.log(lang, shot.name, "FAILED", String(err).split("\n")[0]);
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
