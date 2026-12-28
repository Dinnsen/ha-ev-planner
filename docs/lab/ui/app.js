/* The Lab's phone: EV Planner's real panel (custom_components/ev_household_planner/frontend, copied to docs/app/ by
   build_site.py to docs/app/frontend/) with a Home Assistant that is not there. The Lab sends the scenario's state by postMessage:
     {type: "evp-lab-state", state, lang: "da"|"en", mode: "simple"|"futuristic", tab, dark}
   and this page answers {type: "evp-app-ready"} when it can take one, and {type: "evp-app-shown", tab, mode, lang}
   each time it has drawn one. The panel's clock is set to the state's own `now`, so tonight's plan is tonight. */

const params = new URLSearchParams(location.search);
// The panel's files: docs/app/frontend/ on the page (build_site.py copies the integration's frontend there).
const APP_BASE = new URL(params.get("app") || "../../app/frontend/", location.href).href;
const DOMAIN = "ev_household_planner";
// The live 3D car needs a graphics card and is heavy in a small frame: the panel's pictures are used instead.
globalThis.EVP_NO_3D = true;

/* ---------- the clock: the state's `now`, running on from there ---------- */
const RealDate = Date;
let delta = 0;
function FakeDate(...args) {
  if (!new.target) return new RealDate(RealDate.now() + delta).toString();
  return args.length ? new RealDate(...args) : new RealDate(RealDate.now() + delta);
}
FakeDate.prototype = RealDate.prototype;
FakeDate.now = () => RealDate.now() + delta;
FakeDate.parse = RealDate.parse;
FakeDate.UTC = RealDate.UTC;
Object.setPrototypeOf(FakeDate, RealDate);
globalThis.Date = FakeDate;
const setNow = (iso) => {
  const t = new RealDate(iso).getTime();
  if (!Number.isNaN(t)) delta = t - RealDate.now();
};

/* ---------- a Home Assistant that is not there ---------- */
const DARK = {
  "primary-text-color": "#e1e1e1", "secondary-text-color": "#9b9b9b", "card-background-color": "#1c1c1c",
  "primary-background-color": "#111111", "secondary-background-color": "#202020", "divider-color": "rgba(225, 225, 225, .12)",
  "primary-color": "#03a9f4", "accent-color": "#ff9800",
};
const LIGHT = {
  "primary-text-color": "#212121", "secondary-text-color": "#727272", "card-background-color": "#ffffff",
  "primary-background-color": "#fafafa", "secondary-background-color": "#e5e5e5", "divider-color": "rgba(0, 0, 0, .12)",
  "primary-color": "#03a9f4", "accent-color": "#ff9800",
};

if (!customElements.get("ha-card")) {
  customElements.define(
    "ha-card",
    class extends HTMLElement {
      constructor() {
        super();
        this.attachShadow({ mode: "open" }).innerHTML = `<style>:host{display:block;position:relative;box-sizing:border-box;background:var(--ha-card-background,var(--card-background-color,#fff));color:var(--primary-text-color);border-radius:var(--ha-card-border-radius,12px);border:1px solid var(--ha-card-border-color,var(--divider-color,#e0e0e0))}</style><slot></slot>`;
      }
    },
  );
}

const app = { state: null, mode: "futuristic", lang: "da", dark: true, tab: null, panel: null, listeners: new Set(), hass: null, insight: null };

function answer(message) {
  const type = String(message.type || "").replace(`${DOMAIN}/`, "");
  const state = app.state || {};
  switch (type) {
    case "state":
      return state;
    case "insight":
      return app.insight || {};
    case "frontend/get_user_data": {
      const data = { ev_planner_layout: app.mode, ev_planner_mode_asked: app.mode, ev_planner_light: app.dark ? "night" : "day" };
      return { value: data[message.key] ?? null };
    }
    case "history":
      return { period: message.period, unit: "hour", rows: [], typical_day: [] };
    case "vehicle_preview": {
      const car = (state.vehicles || []).find((v) => v.id === message.vehicle_id);
      return { plan: car?.plan || null, error: car?.plan ? null : car?.plan_error || null, deadline: car?.deadline || null };
    }
    case "map_tiles/access_token":
      return { token: "" };
    case "recorder/statistics_during_period":
    case "history/history_during_period":
      return {};
    case "help_replies":
      return { sent: [] };
    default:
      // Everything else changes something in a real home: here nothing happens.
      return null;
  }
}

function makeHass() {
  const vars = app.dark ? DARK : LIGHT;
  for (const [k, v] of Object.entries(vars)) document.documentElement.style.setProperty(`--${k}`, v);
  document.documentElement.style.colorScheme = app.dark ? "dark" : "light";
  document.body.style.background = app.dark ? "#070d1a" : "#fafafa";
  document.documentElement.lang = app.lang;
  const callWS = async (message) => answer(message);
  return {
    hassUrl: (path = "") => new URL(path, location.href).toString(),
    language: app.lang,
    locale: { language: app.lang, number_format: "language", time_format: "24" },
    themes: { darkMode: app.dark },
    states: { "sun.sun": { entity_id: "sun.sun", state: "below_horizon", attributes: { elevation: -24, rising: false } } },
    connection: {
      subscribeMessage: async (callback) => {
        app.listeners.add(callback);
        queueMicrotask(() => app.listeners.has(callback) && app.state && callback(app.state));
        return () => app.listeners.delete(callback);
      },
      sendMessagePromise: callWS,
    },
    callWS,
    user: { id: "lab", name: "Lab", is_admin: true },
    fetchWithAuth: async () => new Response("{}", { status: 404 }),
  };
}

let loading = null;
const loadPanel = () => (loading ||= import(new URL("ev-planner-panel.js", new URL(APP_BASE, location.href)).href));

async function mount() {
  await loadPanel();
  app.panel?.remove();
  try {
    localStorage.removeItem("ev-planner-tab");
  } catch {
    /* no storage */
  }
  app.listeners = new Set();
  app.hass = makeHass();
  const panel = document.createElement("ev-planner-panel");
  panel.panel = { config: { static_url: APP_BASE, app_url: "", version: "lab" } };
  panel.narrow = true;
  panel.route = { prefix: "", path: "" };
  panel.hass = app.hass;
  document.body.appendChild(panel);
  app.panel = panel;
  document.getElementById("wait")?.remove();
}

const tick = () => new Promise((r) => setTimeout(r, 30));

async function show(message) {
  const { state, lang = "da", mode = "futuristic", tab = null, dark = true, insight = null } = message;
  if (!state || typeof state !== "object") return;
  const remount = !app.panel || lang !== app.lang || dark !== app.dark || mode !== app.mode;
  app.state = state;
  app.insight = insight;
  app.lang = lang === "en" ? "en" : "da";
  app.dark = !!dark;
  app.mode = ["simple", "classic", "futuristic"].includes(mode) ? mode : "futuristic";
  if (state.now) setNow(state.now);
  if (remount) await mount();
  else for (const listener of [...app.listeners]) listener(state);
  await tick();
  if (tab && app.panel?._setTab && app.panel._tab !== tab) {
    try {
      app.panel._setTab(tab);
    } catch {
      /* a tab this mode does not have */
    }
  }
  app.tab = app.panel?._tab || tab;
  parent.postMessage({ type: "evp-app-shown", tab: app.tab, mode: app.mode, lang: app.lang }, "*");
}

let queue = Promise.resolve();
addEventListener("message", (event) => {
  if (event.source !== parent || event.origin !== location.origin) return;
  const data = event.data;
  if (!data || data.type !== "evp-lab-state") return;
  queue = queue.then(() => show(data)).catch((err) => console.warn("EV Planner preview:", err));
});

parent.postMessage({ type: "evp-app-ready" }, "*");
// The panel's code starts loading at once, while the Lab is still working out its first state.
loadPanel().catch((err) => {
  const wait = document.getElementById("wait");
  if (wait) wait.querySelector("span").textContent = "—";
  console.warn("EV Planner preview could not load the app:", err?.message || err);
});
