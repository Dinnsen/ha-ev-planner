/* The home-screen app (app.html) talks to this Home Assistant only (security, 2.5.1b8).

   Before, a link with a forged sign-in answer (auth_callback with a state naming another server) made the app take
   tokens from that server, keep them, connect to it, and import the panel code its get_panels answer named: another
   server's JavaScript ran on Home Assistant's address. Here the app runs on a made-up Home Assistant address, with a
   made-up attacker beside it; nothing may ever reach the attacker, and the app must still sign in and load as before.

   Run: NODE_PATH=$(npm root -g) node --test app-security.test.mjs */
import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { extname, join } from "node:path";
import { launch, ROOT } from "./lib/setup.mjs";

const HA = "http://ha.test:8123";
const EVIL = "https://attacker.example";
const APP = join(ROOT, "custom_components", "ev_household_planner", "app");
const KEY = "ev-planner-hass-tokens";
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png" };
const OWN = "/ev_household_planner_static/ev-planner-panel.js";
const state = (hassUrl) => Buffer.from(JSON.stringify({ hassUrl, clientId: `${hassUrl}/` })).toString("base64");
const tokens = (hassUrl) => ({ hassUrl, clientId: `${hassUrl}/`, access_token: "a", refresh_token: "r", expires_in: 3600, expires: Date.now() + 3600e3, token_type: "Bearer" });

let browser;
before(async () => { browser = await launch(); });
after(async () => { await browser?.close(); });

/* A page on the made-up Home Assistant. `moduleUrl` is what its get_panels answer names. Every request to the
   attacker is recorded (and answered as the attacker would), so a test can say none was made. */
async function open({ moduleUrl = `${OWN}?v=1` } = {}) {
  const context = await browser.newContext();
  const evil = [];
  const own = [];
  await context.route(`${EVIL}/**`, async (route) => {
    evil.push(route.request().url());
    const url = new URL(route.request().url());
    if (url.pathname === "/auth/token") {
      await route.fulfill({ status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify({ access_token: "x", refresh_token: "x", expires_in: 1800, token_type: "Bearer" }) });
    } else {
      await route.fulfill({ status: 200, contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: "window.__evil = true;" });
    }
  });
  await context.route(`${HA}/**`, async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.startsWith("/ev_planner_app/")) {
      const file = join(APP, url.pathname.slice("/ev_planner_app/".length));
      try {
        await route.fulfill({ status: 200, contentType: TYPES[extname(file)] || "application/octet-stream", body: await readFile(file) });
      } catch {
        await route.fulfill({ status: 404, body: "" });
      }
    } else if (url.pathname === OWN) {
      own.push(url.href);
      await route.fulfill({ status: 200, contentType: "text/javascript", body: "window.__own = true; customElements.define('ev-planner-panel', class extends HTMLElement {});" });
    } else if (url.pathname === "/auth/token") {
      await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ access_token: "a", refresh_token: "r", expires_in: 1800, token_type: "Bearer" }) });
    } else {
      // /auth/authorize (where a sign-in starts), and a blank page to set up storage on.
      await route.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><title>ha</title>" });
    }
  });
  await context.routeWebSocket(/attacker\.example/, (ws) => { evil.push(ws.url()); ws.close(); });
  await context.routeWebSocket(/ha\.test:8123\/api\/websocket/, (ws) => {
    ws.send(JSON.stringify({ type: "auth_required", ha_version: "2026.12.0" }));
    ws.onMessage((raw) => {
      const message = JSON.parse(String(raw));
      if (message.type === "auth") {
        ws.send(JSON.stringify({ type: "auth_ok", ha_version: "2026.12.0" }));
        return;
      }
      const result = message.type === "get_panels"
        ? { "ev-planner": { component_name: "custom", url_path: "ev-planner", config: { version: "1", _panel_custom: { name: "ev-planner-panel", module_url: moduleUrl } } } }
        : null;
      ws.send(JSON.stringify({ id: message.id, type: "result", success: true, result }));
    });
  });
  const page = await context.newPage();
  return { context, page, evil, own };
}

const stored = (page) => page.evaluate((key) => localStorage.getItem(key), KEY);
const setStorage = async (page, values) => {
  await page.goto(`${HA}/blank`);
  await page.evaluate((v) => { for (const [k, val] of Object.entries(v)) localStorage.setItem(k, JSON.stringify(val)); }, values);
};

test("a forged sign-in answer is refused: nothing is sent to its server, and sign-in starts again here", async () => {
  const { context, page, evil } = await open();
  try {
    await page.goto(`${HA}/ev_planner_app/app.html?auth_callback=1&code=x&state=${state(EVIL)}`);
    await page.waitForURL(`${HA}/auth/authorize**`, { timeout: 10000 });
    assert.deepEqual(evil, [], "nothing reached the other server");
    assert.equal(await stored(page), null, "no tokens kept");
  } finally {
    await context.close();
  }
});

test("a forged sign-in answer leaves the sign-in this browser has", async () => {
  const { context, page, evil, own } = await open();
  try {
    await setStorage(page, { [KEY]: tokens(HA) });
    await page.goto(`${HA}/ev_planner_app/app.html?auth_callback=1&code=x&state=${state(EVIL)}#car/tesla`);
    await page.waitForFunction(() => window.__own === true, null, { timeout: 10000 });
    assert.deepEqual(evil, []);
    assert.equal(JSON.parse(await stored(page)).hassUrl, HA, "its own sign-in is kept");
    assert.equal(new URL(page.url()).search, "", "the forged answer is gone from the address");
    assert.equal(new URL(page.url()).hash, "#car/tesla", "where it was going is kept");
    assert.equal(own.length, 1);
  } finally {
    await context.close();
  }
});

test("tokens saved for another server are removed and never used", async () => {
  const { context, page, evil } = await open();
  try {
    await setStorage(page, { [KEY]: tokens(EVIL) });
    await page.goto(`${HA}/ev_planner_app/app.html`);
    await page.waitForURL(`${HA}/auth/authorize**`, { timeout: 10000 });
    assert.deepEqual(evil, [], "no connection to the other server");
    assert.equal(await stored(page), null, "the other server's tokens are removed");
  } finally {
    await context.close();
  }
});

test("Home Assistant's own sign-in is used only when it is for this address, and is never removed", async () => {
  const { context, page, evil } = await open();
  try {
    await setStorage(page, { hassTokens: tokens(EVIL) });
    await page.goto(`${HA}/ev_planner_app/app.html`);
    await page.waitForURL(`${HA}/auth/authorize**`, { timeout: 10000 });
    assert.deepEqual(evil, []);
    assert.notEqual(await page.evaluate(() => localStorage.getItem("hassTokens")), null, "left as it is");
  } finally {
    await context.close();
  }
  const ok = await open();
  try {
    await setStorage(ok.page, { hassTokens: tokens(HA) });
    await ok.page.goto(`${HA}/ev_planner_app/app.html`);
    await ok.page.waitForFunction(() => window.__own === true, null, { timeout: 10000 });
    assert.deepEqual(ok.evil, []);
  } finally {
    await ok.context.close();
  }
});

test("the panel is EV Planner's own, from here: an address from another server is never imported", async () => {
  const { context, page, evil, own } = await open({ moduleUrl: `${EVIL}/x.js` });
  try {
    await setStorage(page, { [KEY]: tokens(HA) });
    await page.goto(`${HA}/ev_planner_app/app.html`);
    await page.waitForFunction(() => /panel|Could not load|Kunne ikke/i.test(document.getElementById("msg")?.textContent || ""), null, { timeout: 10000 });
    assert.deepEqual(evil, [], "the other server's module is not fetched");
    assert.equal(own.length, 0);
    assert.equal(await page.evaluate(() => window.__evil === true), false);
  } finally {
    await context.close();
  }
});

test("a sign-in here works as before: tokens kept for this address, and the panel loaded", async () => {
  const { context, page, evil, own } = await open();
  try {
    await page.goto(`${HA}/ev_planner_app/app.html?auth_callback=1&code=x&state=${state(HA)}`);
    await page.waitForFunction(() => window.__own === true, null, { timeout: 10000 });
    assert.deepEqual(evil, []);
    assert.equal(JSON.parse(await stored(page)).hassUrl, HA);
    assert.equal(own.length, 1);
    // The panel element is made a moment after the module has run (the release's run once looked too soon).
    await page.waitForFunction(() => Boolean(document.querySelector("ev-planner-panel")), null, { timeout: 10000 });
  } finally {
    await context.close();
  }
});
