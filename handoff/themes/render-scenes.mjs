import { fixture, launch, openPage, serve } from "/home/claude/ha-ev-planner/tests_frontend/lib/setup.mjs";
import { readFileSync } from "node:fs";
const themes = JSON.parse(readFileSync("/home/claude/work/themes.json", "utf8"));
const only = process.argv[2];
const browser = await launch(); const server = await serve();
for (const [name, t] of Object.entries(themes)) {
  if (only && only !== name) continue;
  for (const light of ["day", "night"]) {
    const state = fixture("two-cars");
    const { page, context } = await openPage(browser, server.url, { size: { width: 620, height: 844 }, scale: 3, lang: "da", now: state.now, motion: false });
    await page.evaluate(([s, light]) => {
      const h = window.harness; const mk = h.makeHass.bind(h);
      h.makeHass = (...a) => { const hass = mk(...a); hass.states["sun.sun"] = { entity_id: "sun.sun", state: light === "day" ? "above_horizon" : "below_horizon", attributes: { elevation: light === "day" ? 30 : -30 } }; return hass; };
      return h.mountPanel(s, { lang: "da" }).then(() => null);
    }, [state, light]);
    await page.waitForTimeout(2500);
    await page.evaluate(([map]) => {
      const p = window.harness.panel; const slot = p.shadowRoot.querySelector(".x-street.big"); const root = slot._vj;
      const st = document.createElement("style"); st.textContent = ".vj-sky{display:none!important} *{animation:none!important;transition:none!important}"; root.appendChild(st);
      // hide everything but the street
      const top = slot.closest(".x-top");
      for (const el of top.children) if (el !== slot) el.style.visibility = "hidden";
      for (const el of p.shadowRoot.querySelectorAll(".x-wrap, nav.tabs, .qfab, .x-rail")) el.style.display = "none";
      p.style.background = "transparent"; document.documentElement.style.background = "transparent"; document.body.style.background = "transparent";
      p.shadowRoot.querySelectorAll(".app, .content, .x-top").forEach((e) => { e.style.background = "transparent"; e.style.backgroundImage = "none"; });
      if (!map) return;
      const hsl = (r, g, b) => { r /= 255; g /= 255; b /= 255; const mx = Math.max(r, g, b), mn = Math.min(r, g, b); let h = 0, s = 0; const l = (mx + mn) / 2; if (mx !== mn) { const d = mx - mn; s = l > .5 ? d / (2 - mx - mn) : d / (mx + mn); h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; } return [h, s, l]; };
      const conv = (c) => { const m = /rgba?\(([^)]+)\)/.exec(c); if (!m) return null; const [r, g, b, a = 1] = m[1].split(/[, /]+/).map(Number); let [h, s, l] = hsl(r, g, b);
        const warm = h < 70 || h > 330, green = h >= 100 && h < 190;
        if (s > 0.35 && warm) return null;                       // lamps, tail lights, windows keep their glow
        if (s > 0.3 && green) { h = map.acc; s = Math.min(1, s * map.accS); }   // wires, charging
        else { h = map.hue + (map.spread || 0) * ((l - .5)); s = Math.min(1, s * map.sat + map.add); l = Math.max(0, Math.min(1, l * map.lum + map.lift)); }
        return `hsla(${h.toFixed(0)},${(s * 100).toFixed(0)}%,${(l * 100).toFixed(0)}%,${a})`; };
      const walk = (r) => { for (const el of r.querySelectorAll("*")) { if (el.shadowRoot) walk(el.shadowRoot); if (!(el instanceof SVGElement)) continue; const cs = getComputedStyle(el);
        for (const prop of ["fill", "stroke", "stop-color", "flood-color"]) { const v = cs.getPropertyValue(prop); if (v && v.startsWith("rgb")) { const n = conv(v); if (n) el.style.setProperty(prop, n, "important"); } } } };
      walk(root);
    }, [t[light]]);
    await page.waitForTimeout(400);
    const el = page.locator("ev-planner-panel .x-street.big").first();
    await el.screenshot({ path: `/home/claude/work/img/${name}-${light}.png`, omitBackground: true });
    await context.close();
  }
  console.log(name);
}
await browser.close(); await server.close();
