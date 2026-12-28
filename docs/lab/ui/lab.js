/* EV Planner's Lab: build a household (cars, chargers, the fuse, the house) on a drawn driveway, and see what EV
   Planner plans for it tonight and this week, without and with Insight, plus the app itself in a phone.

   mountLab(root, engine, {theme})
     root:   an element (the page's <div id="lab-root">).
     engine: the engine from engine/engine.js (createEngine), or a promise of it (the Lab draws itself at once and
             waits). An engine made with `wait: false` starts on its presets and goes live in the background: the
             Lab shows the presets at once, says it is fetching the calculator, and plans live when it is there.
     theme:  "light" | "dark" for the phone; the page's `evp:theme` event changes it. The language follows the
             page (body.lang-da / lang-en, the `evp:lang` event).
   Every number shown comes from the engine's Result (see site-contract.md). The development page (dev.html) can
   hand it the stand-in engine (mock-engine.js); the Lab itself never picks it. */

const NS = "http://www.w3.org/2000/svg";
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const CAR_IDS = ["a", "b", "c"];
const CHARGER_IDS = ["c1", "c2"];
const FUSES = [16, 20, 25, 35, 50, 63];
const PRICE_PROFILES = ["winter-dk1", "spring-dk2", "flat", "spiky"];
/* A pictogram of each price profile (its shape, not its numbers). */
const PROFILE_SHAPE = {
  "winter-dk1": [5, 4, 4, 5, 8, 9, 8, 8, 9, 13, 15, 12, 8],
  "spring-dk2": [4, 3, 3, 4, 7, 6, 3, 1, 2, 5, 9, 10, 6],
  flat: [7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7],
  spiky: [2, 0, 0, 1, 9, 14, 9, 7, 8, 14, 16, 10, 4],
};

const T = {
  presets: ["Eksempler", "Examples"],
  changed: ["ændret", "changed"],
  board: ["Indkørslen", "The driveway"],
  boardHelp: [
    "Tryk på en bil, en lader eller eltavlen for at ændre den. Træk en bil hen til en lader for at sætte den i, eller væk for at tage den ud.",
    "Tap a car, a charger or the fuse box to change it. Drag a car to a charger to plug it in, or away to unplug it.",
  ],
  addCar: ["Tilføj bil", "Add car"],
  addCharger: ["Tilføj lader", "Add charger"],
  remove: ["Fjern", "Remove"],
  fusebox: ["Eltavlen", "The fuse box"],
  car: ["Bil", "Car"],
  charger: ["Lader", "Charger"],
  name: ["Navn", "Name"],
  model: ["Model", "Model"],
  modelSearch: ["Søg model", "Search model"],
  modelHelp: [
    "Opslag på nummerplade kræver en privat nøgle og kan ikke bruges på en offentlig side, så her vælger du modellen. Batteri og ladeeffekt følger med modellen.",
    "A number plate lookup needs a private key and cannot be used on a public page, so pick the model here. Battery and charging power come with the model.",
  ],
  noMatch: ["Ingen model passer", "No model matches"],
  battery: ["Batteri nu", "Battery now"],
  target: ["Mål", "Target"],
  departure: ["Afgang", "Departure"],
  plugged: ["Sat i", "Plugged into"],
  none: ["Ingen", "None"],
  week: ["Kørsel i ugen", "Driving this week"],
  weekHelp: [
    "Kilometer pr. dag. Motoren regner dem om til kWh med et typisk forbrug for modellen. Insight bruger ugen til at lade på de billigste nætter.",
    "Kilometres per day. The engine turns them into kWh with a typical consumption for the model. Insight uses the week to charge on the cheapest nights.",
  ],
  km: ["km", "km"],
  chargerModel: ["Ladermodel", "Charger model"],
  controls: ["styrer strømmen", "sets the current"],
  onOff: ["kun tænd/sluk", "on/off only"],
  phases: ["faser", "phases"],
  phase1: ["fase", "phase"],
  fuse: ["Hovedsikring", "Main fuse"],
  fuseHelp: ["Sikringen pr. fase. Alt i huset og alle biler deles om den.", "The fuse per phase. Everything in the house and all cars share it."],
  meter: ["Måler på huset", "Meter on the house"],
  meterHelp: [
    "Med en måler ser EV Planner husets forbrug hvert minut og deler resten mellem bilerne. Uden holdes husets forventede top fri.",
    "With a meter EV Planner sees the house's use every minute and shares the rest between the cars. Without one, the house's expected peak is kept free.",
  ],
  guard: ["Vagten", "The guard"],
  guardHelp: [
    "Vagten skruer ned for bilerne, når huset topper, så sikringen aldrig springer. Den kræver en måler.",
    "The guard turns the cars down when the house peaks, so the fuse never blows. It needs a meter.",
  ],
  heatPump: ["Varmepumpe", "Heat pump"],
  houseBase: ["Huset om natten", "The house at night"],
  houseEvening: ["Huset om aftenen", "The house in the evening"],
  insight: ["Insight", "Insight"],
  insightHelp: [
    "Insight lærer husstandens uge og lægger én plan for hele ugen. Uden Insight lades hver bil til sit mål hver nat. Begge planer vises herunder.",
    "Insight learns the household's week and makes one plan for the whole week. Without Insight each car is charged to its target every night. Both plans are shown below.",
  ],
  prices: ["Priser", "Prices"],
  "p-winter-dk1": ["Vinter, DK1", "Winter, DK1"],
  "p-spring-dk2": ["Forår, DK2", "Spring, DK2"],
  "p-flat": ["Fast pris", "Flat price"],
  "p-spiky": ["Store udsving", "Big swings"],
  tonight: ["I nat", "Tonight"],
  tonightHelp: [
    "Fra kl. 16 til kl. 10. Farvebåndet er prisen, det grå er huset, og bilerne ligger ovenpå. Den røde streg er sikringen.",
    "From 16:00 to 10:00. The coloured band is the price, the grey is the house, and the cars sit on top. The red line is the fuse.",
  ],
  price: ["Pris", "Price"],
  lowest: ["laveste", "lowest"],
  house: ["Huset", "The house"],
  peak: ["Top", "Peak"],
  time: ["Tid", "Time"],
  scrub: ["Gå gennem natten", "Step through the night"],
  charges: ["Lader", "Charges"],
  noCharge: ["Lader ikke i nat", "No charge tonight"],
  notPlugged: ["Ikke sat i en lader", "Not plugged in"],
  ready: ["Klar", "Ready"],
  notReady: ["Ikke klar", "Not ready"],
  by: ["kl.", "by"],
  weekPlans: ["Ugen", "The week"],
  weekPlansHelp: [
    "Uden Insight: hver bil til sit mål før hver afgang, i de billigste kvarter, under sikringen. Med Insight: ugeplanen ud fra bilernes kørsel.",
    "Without Insight: each car to its target before every departure, in the cheapest quarters, under the fuse. With Insight: the week plan from the cars' driving.",
  ],
  without: ["Uden Insight", "Without Insight"],
  with: ["Med Insight", "With Insight"],
  inUse: ["Valgt", "Chosen"],
  total: ["I alt", "Total"],
  saves: ["Insight sparer", "Insight saves"],
  costsMore: ["Insight koster", "Insight costs"],
  more: ["mere", "more"],
  same: ["Samme pris med og uden Insight", "The same price with and without Insight"],
  notes: ["Værd at vide", "Worth knowing"],
  app: ["Appen", "The app"],
  appHelp: [
    "Det er EV Planners rigtige app, tegnet med opsætningen her. Intet sendes nogen steder hen; knapperne gør ingenting.",
    "This is EV Planner's real app, drawn with the setup here. Nothing is sent anywhere; the buttons do nothing.",
  ],
  appWait: ["Henter appen …", "Loading the app …"],
  appTitle: ["EV Planner-appen med din opsætning", "The EV Planner app with your setup"],
  classic: ["Classic", "Classic"],
  futuristic: ["Futuristic", "Futuristic"],
  "tab-front": ["Forside", "Front"],
  "tab-cars": ["Biler", "Cars"],
  "tab-home": ["Hjem", "Home"],
  "tab-house": ["Huset", "House"],
  "tab-learning": ["Læring", "Learning"],
  loading: ["Henter beregneren …", "Loading the calculator …"],
  running: ["Beregner …", "Calculating …"],
  connectingBanner: [
    "Eksemplerne er klar. Beregneren hentes i baggrunden, så du også kan prøve dine egne ændringer.",
    "The examples are ready. The calculator loads in the background, so you can try your own changes too.",
  ],
  liveBanner: ["Beregneren er klar: alt, du ændrer, regnes med EV Planners egen kode.", "The calculator is ready: everything you change is planned by EV Planner's own code."],
  offlineBanner: [
    "Beregneren kunne ikke hentes her, så kun eksemplerne kan vises.",
    "The calculator could not be loaded here, so only the examples can be shown.",
  ],
  offlineResult: ["Den her opsætning kræver beregneren, som ikke kunne hentes.", "This setup needs the calculator, which could not be loaded."],
  waitResult: ["Beregneren hentes. Din ændring regnes, så snart den er klar.", "The calculator is loading. Your change is calculated as soon as it is ready."],
  backToPreset: ["Tilbage til eksemplet", "Back to the example"],
  failed: ["Beregningen fejlede", "The calculation failed"],
  mock: ["Mock: testtal", "Mock: test numbers"],
  help: ["Forklaring", "Explanation"],
  close: ["Luk", "Close"],
  mon: ["Man", "Mon"], tue: ["Tir", "Tue"], wed: ["Ons", "Wed"], thu: ["Tor", "Thu"], fri: ["Fre", "Fri"], sat: ["Lør", "Sat"], sun: ["Søn", "Sun"],
  dragHint: ["Slip ved en lader", "Drop at a charger"],
  unplug: ["Slip for at tage ud", "Drop to unplug"],
  carsN: ["biler", "cars"],
  car1: ["bil", "car"],
  chargersN: ["ladere", "chargers"],
  charger1: ["lader", "charger"],
  kwhDay: ["kWh pr. nat", "kWh per night"],
  noCars: ["Ingen biler på indkørslen endnu.", "No cars on the driveway yet."],
  unpluggedPill: ["Ikke sat i", "Not plugged in"],
  unpluggedHint: ["Træk bilen hen til en lader, eller vælg en under \u201dSat i\u201d.", "Drag the car to a charger, or pick one under \u201cPlugged into\u201d."],
};

const COLORS = { a: "var(--lab-ca)", b: "var(--lab-cb)", c: "var(--lab-cc)" };
const CONNECT_MS = 45000; // how long the Lab says the calculator is coming, before it says it could not be had
const HEX = { a: "#33cdbf", b: "#93a0ff", c: "#f08cc0" }; // the page's night colours (--na, --nb) and a third

/* ------------------------------------------------------------------ small helpers */
const clone = (x) => JSON.parse(JSON.stringify(x));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fold = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
/* The engine's sentences, with "80 %" and "25 A" kept on one line. */
const tidy = (text) => String(text || "").replace(/(\d) (%|A\b|kr\b|kWh\b|km\b)/g, "$1\u00a0$2").replace(/(\d\u00a0A)-/g, "$1\u2011");
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = (t) => 1 - Math.pow(1 - t, 3);
let uid = 0;
const nextId = (p) => `${p}-${++uid}`;

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : document.createTextNode(kid));
  return el;
}
function s(tag, attrs = {}, parent) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}

/* "2026-01-12T22:15:00+01:00" -> minutes since the start's midnight, in the scenario's own time (not the visitor's). */
function wall(iso) {
  if (!iso) return null;
  const m = /T(\d\d):(\d\d)/.exec(iso);
  return m ? +m[1] * 60 + +m[2] : null;
}

/* ------------------------------------------------------------------ the Lab */
export function mountLab(root, engineOrPromise, options = {}) {
  const lab = new Lab(root, options);
  Promise.resolve(engineOrPromise)
    .then((engine) => lab.start(engine))
    .catch((err) => lab.fail(err));
  return lab;
}

class Lab {
  constructor(root, options = {}) {
    this.root = root;
    this.theme = options.theme === "dark" ? "dark" : options.theme === "light" ? "light" : this.pageTheme();
    this.engine = null;
    this.scenario = null;
    this.presetId = null;
    this.sel = { kind: "house", id: null };
    this.result = null;
    this.shown = null; // what the charts show now (for the tweening)
    this.seq = 0;
    this.timer = null;
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.lang = this.pageLang();
    this.appMode = "futuristic";
    this.appTab = "front";
    this.scrubAt = null;
    root.classList.add("lab");
    root.dataset.state = "loading";
    this.drawShell();
    this.watchLang();
    document.addEventListener("evp:theme", (e) => {
      const theme = e.detail?.theme === "light" ? "light" : "dark";
      if (theme !== this.theme) {
        this.theme = theme;
        this.sendApp();
      }
    });
    matchMedia("(prefers-reduced-motion: reduce)").addEventListener?.("change", (e) => { this.reduced = e.matches; });
  }

  t(key) {
    const v = T[key];
    return v ? v[this.lang === "en" ? 1 : 0] : key;
  }

  pageLang() {
    const html = document.documentElement;
    if (document.body?.classList.contains("lang-en")) return "en";
    if (document.body?.classList.contains("lang-da")) return "da";
    return String(html.lang || "da").toLowerCase().startsWith("en") ? "en" : "da";
  }

  pageTheme() {
    const set = document.documentElement.dataset.theme;
    if (set === "dark" || set === "light") return set;
    return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  watchLang() {
    const check = () => {
      const l = this.pageLang();
      if (l !== this.lang) {
        this.lang = l;
        this.redraw();
      }
    };
    document.addEventListener("evp:lang", () => queueMicrotask(check));
    const mo = new MutationObserver(check);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang", "class"] });
    if (document.body) mo.observe(document.body, { attributes: true, attributeFilter: ["class"] });
  }

  /* ---------- numbers ---------- */
  num(v, d = 0) {
    if (v === null || v === undefined || Number.isNaN(+v)) return "–";
    return (+v).toLocaleString(this.lang === "en" ? "en-GB" : "da-DK", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  kr(v) {
    return `${this.num(v, 2)} kr`;
  }
  clock(min) {
    if (min === null || min === undefined) return "–";
    const m = ((Math.round(min) % 1440) + 1440) % 1440;
    const hh = String(Math.floor(m / 60)).padStart(2, "0");
    const mm = String(m % 60).padStart(2, "0");
    return this.lang === "en" ? `${hh}:${mm}` : `${hh}.${mm}`;
  }
  dayName(date) {
    const [y, m, d] = String(date).split("-").map(Number);
    const wd = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
    return this.t(DAYS[wd]);
  }

  /* A "?" with its explanation. */
  q(key) {
    const id = nextId("lab-tip");
    const wrap = h("span", { class: "lab-qwrap" });
    const btn = h("button", { type: "button", class: "lab-q", "aria-expanded": "false", "aria-controls": id, "aria-label": `${this.t("help")}` }, "?");
    const tip = h("span", { class: "lab-tip", id, role: "note", hidden: true }, this.t(key));
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = btn.getAttribute("aria-expanded") !== "true";
      this.root.querySelectorAll(".lab-q[aria-expanded=true]").forEach((b) => b !== btn && this.closeTip(b));
      btn.setAttribute("aria-expanded", String(open));
      tip.hidden = !open;
      if (open) {
        tip.style.marginLeft = "";
        const r = tip.getBoundingClientRect();
        const vw = document.documentElement.clientWidth;
        let dx = 0;
        if (r.right > vw - 10) dx = vw - 10 - r.right;
        if (r.left + dx < 10) dx = 10 - r.left;
        if (dx) tip.style.marginLeft = `${Math.round(dx)}px`;
      }
    });
    wrap.append(btn, tip);
    return wrap;
  }
  closeTip(btn) {
    btn.setAttribute("aria-expanded", "false");
    const tip = this.root.querySelector(`#${btn.getAttribute("aria-controls")}`);
    if (tip) tip.hidden = true;
  }

  /* ------------------------------------------------------------------ the frame */
  drawShell() {
    const r = this.root;
    r.innerHTML = "";
    r.setAttribute("lang", this.lang);
    this.el = {};
    const E = this.el;
    E.banner = h("div", { class: "lab-banner", role: "status", hidden: true });
    E.presets = h("div", { class: "lab-presets", role: "list", "aria-label": this.t("presets") });
    E.presetsHead = h("div", { class: "lab-presets-head" }, h("h3", { class: "lab-h" }, this.t("presets")), h("span", { class: "lab-mock", hidden: true }, this.t("mock")));
    // the board
    E.stage = h("div", { class: "lab-stage" });
    E.ground = s("svg", { class: "lab-ground", "aria-hidden": "true" });
    E.cables = s("svg", { class: "lab-cables", "aria-hidden": "true" });
    E.tokens = h("div", { class: "lab-tokens" });
    E.dragHint = h("div", { class: "lab-draghint", "aria-hidden": "true" });
    E.stage.append(E.ground, E.cables, E.tokens, E.dragHint);
    E.boardLive = h("div", { class: "lab-sr", "aria-live": "polite" });
    E.strip = h("div", { class: "lab-strip" });
    E.board = h(
      "div",
      { class: "lab-board" },
      h("div", { class: "lab-board-head" }, h("h3", { class: "lab-h lab-h-night" }, this.t("board")), this.q("boardHelp")),
      E.stage,
      E.strip,
      E.boardLive,
    );
    E.insp = h("div", { class: "lab-insp", "aria-live": "off" });
    E.build = h("div", { class: "lab-build" }, E.board, E.insp);
    // results
    E.progress = h("div", { class: "lab-progress", "aria-hidden": "true" });
    E.status = h("span", { class: "lab-status", role: "status" });
    E.night = h("div", { class: "lab-night" });
    E.chips = h("div", { class: "lab-chips" });
    E.week = h("div", { class: "lab-week" });
    E.notes = h("ul", { class: "lab-notes" });
    E.offline = h("div", { class: "lab-offline", hidden: true });
    E.results = h(
      "div",
      { class: "lab-results" },
      E.progress,
      h("div", { class: "lab-res-head" }, h("h3", { class: "lab-h" }, this.t("tonight")), this.q("tonightHelp"), E.status),
      E.night,
      E.chips,
      h("div", { class: "lab-res-head" }, h("h3", { class: "lab-h" }, this.t("weekPlans")), this.q("weekPlansHelp")),
      E.week,
      E.notes,
      E.offline,
    );
    E.app = h("div", { class: "lab-app" });
    E.out = h("div", { class: "lab-out" }, E.results, E.app);
    r.append(E.banner, h("div", { class: "lab-top" }, E.presetsHead, E.presets), E.build, E.out);
    this.drawSkeleton();
    // closing a "?" with Escape or by tapping elsewhere
    if (!this.docWired) {
      this.docWired = true;
      document.addEventListener("click", (e) => {
        if (!this.root.contains(e.target) || !e.target.closest(".lab-qwrap")) this.root.querySelectorAll(".lab-q[aria-expanded=true]").forEach((b) => this.closeTip(b));
      });
      this.root.addEventListener("keydown", (e) => {
        if (e.key === "Escape") this.root.querySelectorAll(".lab-q[aria-expanded=true]").forEach((b) => { this.closeTip(b); b.focus(); });
      });
      new ResizeObserver(() => this.layout()).observe(this.root);
    }
  }

  drawSkeleton() {
    const E = this.el;
    E.status.textContent = this.t("loading");
    this.root.dataset.state = "loading";
    E.presets.replaceChildren(...[0, 1, 2].map(() => h("div", { class: "lab-preset lab-skel", "aria-hidden": "true" })));
    E.insp.replaceChildren(h("div", { class: "lab-skel lab-skel-block" }));
    E.night.replaceChildren(h("div", { class: "lab-skel lab-skel-chart" }));
  }

  fail(err) {
    console.warn("EV Planner Lab:", err);
    this.root.dataset.state = "error";
    this.el.status.textContent = this.t("failed");
  }

  start(engine) {
    this.engine = engine;
    this.root.dataset.state = "ready";
    this.mode = engine.mode || "live";
    // An engine still fetching Python (createEngine with wait: false): the presets now, live when it is there.
    if (this.mode !== "live" && engine.ready && typeof engine.ready.then === "function") {
      this.mode = "connecting";
      const settled = engine.ready.then((m) => m, () => "presets");
      const giveUp = new Promise((done) => setTimeout(() => done("presets"), CONNECT_MS));
      this.connecting = Promise.race([settled, giveUp]).then((m) => {
        this.connecting = null;
        this.setMode(m === "live" || engine.mode === "live" ? "live" : "presets");
      });
      // Python that comes after all (a slow network): live from then on.
      settled.then((m) => { if (m === "live" && this.mode !== "live") this.setMode("live"); });
    }
    this.root.dataset.mode = this.mode;
    const first = engine.presets?.[0];
    this.scenario = first ? clone(first.scenario) : this.defaultScenario();
    this.presetId = first ? first.id : null;
    this.sel = this.scenario.cars.length ? { kind: "car", id: this.scenario.cars[0].id } : { kind: "house", id: null };
    this.redraw();
    this.run(true);
  }

  defaultScenario() {
    const m = this.engine.cars[0];
    const c = this.engine.chargers[0];
    return {
      start: "2026-01-12T16:00:00+01:00", insight: true, prices: "winter-dk1",
      house: { base_a: 3, evening_a: 9, heat_pump: false },
      supply: { fuse_a: 25, phases: 3, meter: true, guard: true },
      chargers: c ? [{ id: "c1", name: "Carport", model: c.id, max_kw: c.max_kw, phases: c.phases, current_control: !!c.current_control }] : [],
      cars: m ? [{ id: "a", name: this.shortName(m.name), model: m.id, capacity_kwh: m.capacity_kwh, max_ac_kw: m.max_ac_kw, phases: m.phases, soc: 35, target: 80, departure: "07:00", charger: c ? "c1" : null, week: { mon: 50, tue: 50, wed: 50, thu: 50, fri: 50, sat: 30, sun: 30 } }] : [],
    };
  }

  /* Everything drawn again: on start and when the page's language changes. */
  redraw() {
    if (!this.engine) {
      this.drawShell();
      return;
    }
    const keepApp = this.el?.app;
    const frame = this.frame;
    this.drawShell();
    this.root.dataset.state = "ready";
    this.el.mock = this.root.querySelector(".lab-mock");
    this.el.mock.hidden = !this.engine.mock;
    this.drawBanner();
    this.drawPresets();
    this.tokens = new Map();
    this.drawStrip();
    this.layout();
    this.drawInspector();
    this.drawApp(frame);
    if (this.result) this.showResult(this.result, true);
    else this.el.status.textContent = this.t("running");
    void keepApp;
  }

  /* "connecting" (the presets, Python on its way), "presets" (Python could not be had) or "live". */
  setMode(mode) {
    const was = this.mode;
    this.mode = mode;
    this.root.dataset.mode = mode;
    if (!this.el) return;
    this.drawBanner(was === "connecting" && mode === "live");
    if (mode === "live" && this.problem === "offline") this.run(true);
  }

  drawBanner(justLive = false) {
    const E = this.el;
    clearTimeout(this.bannerTimer);
    const key = { connecting: "connectingBanner", presets: "offlineBanner" }[this.mode] || (justLive ? "liveBanner" : null);
    E.banner.hidden = !key;
    E.banner.dataset.kind = this.mode;
    if (!key) return;
    E.banner.replaceChildren(h("span", { class: "lab-banner-dot", "aria-hidden": "true" }), h("span", {}, this.t(key)));
    // "ready" is said once, then the banner goes
    if (justLive) this.bannerTimer = setTimeout(() => { E.banner.classList.add("is-going"); setTimeout(() => { E.banner.hidden = true; E.banner.classList.remove("is-going"); }, 400); }, 4000);
  }

  /* ------------------------------------------------------------------ presets */
  drawPresets() {
    const list = this.engine.presets || [];
    this.el.presets.replaceChildren(
      ...list.map((p) => {
        const sc = p.scenario;
        const pic = s("svg", { viewBox: "0 0 120 36", class: "lab-preset-pic", "aria-hidden": "true" });
        (sc.chargers || []).forEach((c, i) => s("rect", { x: 6 + i * 16, y: 4, width: 10, height: 13, rx: 2.5, class: "lab-pp-ch" }, pic));
        (sc.cars || []).forEach((c, i) => {
          const g = s("g", { transform: `translate(${44 + i * 24} 4)` }, pic);
          s("rect", { x: 0, y: 0, width: 16, height: 28, rx: 6, fill: HEX[c.id] || HEX.a }, g);
          s("rect", { x: 3, y: 6, width: 10, height: 6, rx: 2, fill: "rgba(0,0,0,.35)" }, g);
        });
        const n = (sc.cars || []).length;
        const m = (sc.chargers || []).length;
        const meta = `${n} ${n === 1 ? this.t("car1") : this.t("carsN")}, ${m} ${m === 1 ? this.t("charger1") : this.t("chargersN")}, ${sc.supply?.fuse_a ?? "–"} A`;
        const btn = h(
          "button",
          { type: "button", class: "lab-preset", "data-preset": p.id, "aria-pressed": String(p.id === this.presetId), role: "listitem" },
          pic,
          h("b", {}, tidy(this.lang === "en" ? p.title_en : p.title_da)),
          h("span", { class: "lab-preset-blurb" }, tidy(this.lang === "en" ? p.blurb_en : p.blurb_da)),
          h("span", { class: "lab-preset-meta" }, meta),
        );
        btn.addEventListener("click", () => this.loadPreset(p.id));
        return btn;
      }),
    );
    this.watchPresetEdge();
  }

  /* The strip of examples fades at its right edge while there is more to scroll to. */
  watchPresetEdge() {
    const el = this.el.presets;
    const mark = () => el.classList.toggle("is-end", el.scrollLeft + el.clientWidth >= el.scrollWidth - 4);
    el.addEventListener("scroll", mark, { passive: true });
    new ResizeObserver(mark).observe(el);
    mark();
  }

  loadPreset(id) {
    const p = (this.engine.presets || []).find((x) => x.id === id);
    if (!p) return;
    this.scenario = clone(p.scenario);
    this.presetId = id;
    this.sel = this.scenario.cars.length ? { kind: "car", id: this.scenario.cars[0].id } : { kind: "house", id: null };
    this.markPreset();
    this.drawStrip();
    this.layout();
    this.drawInspector();
    this.run(true);
  }

  markPreset() {
    const same = (this.engine.presets || []).find((p) => p.id === this.presetId);
    const unchanged = same && JSON.stringify(same.scenario) === JSON.stringify(this.scenario);
    this.el.presets.querySelectorAll(".lab-preset").forEach((b) => {
      const mine = b.dataset.preset === this.presetId;
      b.setAttribute("aria-pressed", String(mine && unchanged));
      b.classList.toggle("is-changed", mine && !unchanged);
      let tag = b.querySelector(".lab-preset-changed");
      if (mine && !unchanged && !tag) b.append(h("span", { class: "lab-preset-changed" }, this.t("changed")));
      if ((!mine || unchanged) && tag) tag.remove();
    });
  }

  /* A change by the person: the board and the inspector follow, and the engine runs a moment later. */
  changed({ board = true, inspector = false, strip = false } = {}) {
    this.markPreset();
    if (board) this.layout();
    if (inspector) this.drawInspector();
    if (strip) this.drawStrip();
    this.run(false);
  }

  /* ------------------------------------------------------------------ the strip under the board: Insight and prices */
  drawStrip() {
    const sc = this.scenario;
    const ins = h(
      "label",
      { class: "lab-switch lab-switch-night" },
      h("input", { type: "checkbox", role: "switch", checked: !!sc.insight, onchange: (e) => { sc.insight = e.target.checked; this.changed({ board: false }); this.markWeek(); } }),
      h("span", { class: "lab-switch-track", "aria-hidden": "true" }),
      h("span", { class: "lab-switch-label" }, this.t("insight")),
    );
    const prices = h("div", { class: "lab-prices", role: "radiogroup", "aria-label": this.t("prices") });
    const current = Array.isArray(sc.prices) ? null : sc.prices;
    for (const id of PRICE_PROFILES) {
      const shape = PROFILE_SHAPE[id];
      const svg = s("svg", { viewBox: "0 0 48 18", class: "lab-spark", "aria-hidden": "true" });
      s("polyline", { points: shape.map((v, i) => `${i * 4},${16 - v}`).join(" "), fill: "none", stroke: "currentColor", "stroke-width": 1.6, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      const b = h("button", { type: "button", role: "radio", class: "lab-price", "aria-checked": String(current === id), tabindex: current === id || (!current && id === PRICE_PROFILES[0]) ? "0" : "-1", "data-profile": id }, svg, h("span", {}, this.t(`p-${id}`)));
      b.addEventListener("click", () => {
        sc.prices = id;
        prices.querySelectorAll(".lab-price").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.changed({ board: false });
      });
      prices.append(b);
    }
    this.radioKeys(prices, ".lab-price");
    this.el.strip.replaceChildren(h("div", { class: "lab-strip-ins" }, ins, this.q("insightHelp")), h("div", { class: "lab-strip-prices" }, h("span", { class: "lab-strip-label" }, this.t("prices")), prices));
  }

  /* Arrow keys move between the radios of a group, as a radio group does. */
  radioKeys(group, sel) {
    group.addEventListener("keydown", (e) => {
      const keys = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
      if (!(e.key in keys)) return;
      const all = [...group.querySelectorAll(sel)].filter((b) => !b.disabled);
      const i = all.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const next = all[(i + keys[e.key] + all.length) % all.length];
      next.focus();
      next.click();
    });
  }

  /* ------------------------------------------------------------------ the board */
  geometry() {
    const W = Math.max(280, this.el.stage.clientWidth || 600);
    const narrow = W < 560;
    const chH = narrow ? 52 : 62;
    const wallH = chH + 6 + (narrow ? 34 : 40);
    const carW = clamp(Math.round(W * 0.12), 50, 92);
    const carH = Math.round(carW * 1.9);
    const minH = wallH + 34 + carH + 46;
    // the board may be stretched to the inspector's height beside it: the driveway gets longer
    const H = Math.max(minH, Math.round(this.el.stage.getBoundingClientRect().height) || 0);
    return { W, H, minH, wallH, carW, carH, chH, narrow };
  }

  /* Where each thing stands on the board. */
  positions(g) {
    const sc = this.scenario;
    const pos = {};
    const left = g.narrow ? 14 : 22;
    const boxW = g.narrow ? 62 : 76;
    pos.house = { x: left, y: Math.max(8, g.wallH - 26 - boxW * 1.16), w: boxW, h: Math.round(boxW * 1.16) };
    const chFrom = left + boxW + (g.narrow ? 18 : 40);
    const chSpan = g.W - chFrom - 16;
    const nCh = sc.chargers.length + (sc.chargers.length < 2 ? 1 : 0);
    const chW = g.narrow ? 42 : 50;
    for (let i = 0; i < nCh; i++) {
      const cx = chFrom + (chSpan * (i + 0.5)) / Math.max(nCh, 2) + (nCh === 1 ? chSpan / 4 : 0);
      const key = i < sc.chargers.length ? sc.chargers[i].id : "+charger";
      pos[key] = { x: Math.round(cx - chW / 2), y: g.wallH - g.chH - 6, w: chW, h: g.chH, cx };
    }
    const nCars = sc.cars.length + (sc.cars.length < 3 ? 1 : 0);
    const slotW = (g.W - 24) / 3;
    for (let i = 0; i < nCars; i++) {
      const key = i < sc.cars.length ? sc.cars[i].id : "+car";
      const cx = 12 + slotW * (i + 0.5);
      pos[key] = { x: Math.round(cx - g.carW / 2), y: Math.round(g.wallH + 34 + (g.H - g.minH) * 0.4), w: g.carW, h: g.carH, cx };
    }
    return pos;
  }

  layout() {
    if (!this.engine || !this.scenario || !this.el?.stage) return;
    const g = this.geometry();
    this.g = g;
    const pos = this.positions(g);
    this.pos = pos;
    const E = this.el;
    E.stage.style.minHeight = `${g.minH}px`;
    this.drawGround(g, pos);
    const want = new Set(["house", ...this.scenario.chargers.map((c) => `ch:${c.id}`), ...this.scenario.cars.map((c) => `car:${c.id}`)]);
    if (this.scenario.chargers.length < 2) want.add("add:charger");
    if (this.scenario.cars.length < 3) want.add("add:car");
    // away with what is no longer there
    for (const [key, el] of this.tokens) {
      if (!want.has(key)) {
        this.tokens.delete(key);
        if (this.reduced) el.remove();
        else {
          el.classList.add("is-leaving");
          el.disabled = true;
          setTimeout(() => el.remove(), 260);
        }
      }
    }
    for (const key of want) {
      let el = this.tokens.get(key);
      const fresh = !el;
      if (fresh) {
        el = this.makeToken(key);
        this.tokens.set(key, el);
        E.tokens.append(el);
        if (!this.reduced && this.drawnOnce) {
          el.classList.add("is-entering");
          requestAnimationFrame(() => requestAnimationFrame(() => el.classList.remove("is-entering")));
        }
      }
      this.fillToken(key, el, g);
      const p = this.posOf(key);
      if (p && !el.classList.contains("is-dragging")) {
        el.style.width = `${p.w}px`;
        el.style.height = `${p.h}px`;
        el.style.transform = `translate(${p.x}px, ${p.y}px)`;
      }
    }
    // tab order follows the picture: fuse box, chargers, cars
    const order = [...want].map((k) => this.tokens.get(k));
    order.forEach((el) => E.tokens.append(el));
    this.drawCables();
    this.drawnOnce = true;
  }

  posOf(key) {
    const [kind, id] = key.split(":");
    if (kind === "house") return this.pos.house;
    if (kind === "ch") return this.pos[id];
    if (kind === "car") return this.pos[id];
    if (kind === "add") return this.pos[id === "car" ? "+car" : "+charger"];
    return null;
  }

  makeToken(key) {
    const [kind, id] = key.split(":");
    const el = h("button", { type: "button", class: `lab-token lab-token-${kind === "add" ? `add lab-token-add-${id}` : kind}`, "data-key": key });
    if (kind === "car") {
      el.style.setProperty("--c", COLORS[id]);
      this.dragWire(el, id);
    } else if (kind === "add") {
      el.addEventListener("click", () => (id === "car" ? this.addCar() : this.addCharger()));
    } else {
      el.addEventListener("click", () => this.select(kind === "house" ? "house" : "charger", id || null));
    }
    el.addEventListener("keydown", (e) => {
      if ((e.key === "Delete" || e.key === "Backspace") && (kind === "car" || kind === "ch")) {
        e.preventDefault();
        kind === "car" ? this.removeCar(id) : this.removeCharger(id);
      }
    });
    return el;
  }

  fillToken(key, el, g) {
    const [kind, id] = key.split(":");
    const sc = this.scenario;
    const selected = (kind === "house" && this.sel.kind === "house") || (kind === "car" && this.sel.kind === "car" && this.sel.id === id) || (kind === "ch" && this.sel.kind === "charger" && this.sel.id === id);
    el.classList.toggle("is-selected", !!selected);
    if (kind !== "add") el.setAttribute("aria-pressed", String(!!selected));
    const sig = JSON.stringify([kind, id, this.lang, g.narrow, kind === "house" ? [sc.supply, sc.house.heat_pump] : kind === "car" ? sc.cars.find((c) => c.id === id) : kind === "ch" ? sc.chargers.find((c) => c.id === id) : null, this.liveOf(kind, id)]);
    if (el.dataset.sig === sig) return;
    el.dataset.sig = sig;
    if (kind === "house") {
      const sup = sc.supply;
      el.setAttribute("aria-label", `${this.t("fusebox")}: ${sup.fuse_a} A, ${sup.phases} ${this.t("phases")}${sup.meter ? `, ${this.t("meter")}` : ""}${sup.meter && sup.guard ? `, ${this.t("guard")}` : ""}${sc.house.heat_pump ? `, ${this.t("heatPump")}` : ""}`);
      el.innerHTML = `<svg viewBox="0 0 76 88" class="lab-fusebox" aria-hidden="true">
        <rect x="3" y="3" width="70" height="82" rx="9" class="fb-body"/>
        <rect x="11" y="11" width="54" height="30" rx="5" class="fb-face"/>
        <text x="38" y="32" text-anchor="middle" class="fb-amps">${sup.fuse_a} A</text>
        ${[0, 1, 2].slice(0, sup.phases === 1 ? 1 : 3).map((i) => `<rect x="${sup.phases === 1 ? 33 : 17 + i * 16}" y="48" width="10" height="16" rx="2" class="fb-breaker"/>`).join("")}
        <g transform="translate(10 68)" class="fb-icons">
          ${sup.meter ? `<g class="fb-on"><circle cx="7" cy="7" r="6.2"/><path d="M7 7 L10.5 3.8"/></g>` : `<g class="fb-off"><circle cx="7" cy="7" r="6.2"/></g>`}
          ${sup.meter && sup.guard ? `<path class="fb-on" d="M28 1.5 L34 4 V8 C34 11 31.5 13 28 14 C24.5 13 22 11 22 8 V4 Z"/>` : ""}
          ${sc.house.heat_pump ? `<g class="fb-on fb-fan"><circle cx="49" cy="7" r="6.2"/><path d="M49 7 L49 2 M49 7 L53.5 9.5 M49 7 L44.5 9.5"/></g>` : ""}
        </g>
      </svg><span class="lab-token-label">${esc(this.t("fusebox"))}</span>`;
    } else if (kind === "ch") {
      const c = sc.chargers.find((x) => x.id === id);
      const live = this.liveOf("ch", id);
      el.classList.toggle("is-live", live);
      el.setAttribute("aria-label", `${this.t("charger")} ${c.name}, ${this.modelName("charger", c.model)}, ${this.num(c.max_kw, c.max_kw % 1 ? 1 : 0)} kW`);
      el.innerHTML = `<svg viewBox="0 0 50 62" class="lab-wallbox" aria-hidden="true">
        <rect x="4" y="2" width="42" height="52" rx="10" class="wb-body"/>
        <rect x="12" y="10" width="26" height="4" rx="2" class="wb-led"/>
        <circle cx="25" cy="34" r="9" class="wb-socket"/>
        <circle cx="21.5" cy="32" r="1.6" class="wb-pin"/><circle cx="28.5" cy="32" r="1.6" class="wb-pin"/><circle cx="25" cy="37.5" r="1.6" class="wb-pin"/>
        <rect x="21" y="54" width="8" height="6" rx="2" class="wb-body"/>
      </svg><span class="lab-token-label">${esc(c.name)}<small>${this.num(c.max_kw, c.max_kw % 1 ? 1 : 0)} kW</small></span>`;
    } else if (kind === "car") {
      const c = sc.cars.find((x) => x.id === id);
      const live = this.liveOf("car", id);
      el.classList.toggle("is-live", live);
      const ch = sc.chargers.find((x) => x.id === c.charger);
      el.setAttribute("aria-label", `${c.name}, ${this.modelName("car", c.model)}, ${c.soc} % → ${c.target} %, ${this.t("departure")} ${this.clock(wall(`T${c.departure}`))}, ${ch ? `${this.t("plugged")} ${ch.name}` : this.t("notPlugged")}`);
      const socY = 92 - (c.soc / 100) * 52;
      const tgtY = 92 - (c.target / 100) * 52;
      el.innerHTML = `<svg viewBox="0 0 60 114" class="lab-car" aria-hidden="true">
        <defs><clipPath id="lab-cab-${id}"><rect x="13" y="40" width="34" height="52" rx="7"/></clipPath>
        <linearGradient id="lab-body-${id}" x1="0" x2="1"><stop offset="0" stop-color="${HEX[id]}" stop-opacity=".75"/><stop offset=".5" stop-color="${HEX[id]}"/><stop offset="1" stop-color="${HEX[id]}" stop-opacity=".75"/></linearGradient></defs>
        <rect x="2" y="20" width="6" height="16" rx="2" class="car-wheel"/><rect x="52" y="20" width="6" height="16" rx="2" class="car-wheel"/>
        <rect x="2" y="80" width="6" height="16" rx="2" class="car-wheel"/><rect x="52" y="80" width="6" height="16" rx="2" class="car-wheel"/>
        <path d="M14 4 C20 1 40 1 46 4 C52 7 54 14 54 24 L54 96 C54 106 50 112 40 112 L20 112 C10 112 6 106 6 96 L6 24 C6 14 8 7 14 4 Z" fill="url(#lab-body-${id})" class="car-body"/>
        <path d="M2 34 L6 31 L6 37 Z M58 34 L54 31 L54 37 Z" class="car-mirror"/>
        <path d="M12 30 C18 25 42 25 48 30 L47 40 L13 40 Z" class="car-glass"/>
        <path d="M13 92 L47 92 L45 101 C38 104 22 104 15 101 Z" class="car-glass"/>
        <rect x="13" y="40" width="34" height="52" rx="7" class="car-roof"/>
        <g clip-path="url(#lab-cab-${id})"><rect x="13" y="${socY}" width="34" height="${92 - socY}" class="car-soc"/></g>
        <line x1="15" x2="45" y1="${tgtY}" y2="${tgtY}" class="car-target"/>
        <text x="30" y="70" text-anchor="middle" class="car-pct">${c.soc}%</text>
        <path d="M11 6 L19 4 L18 8 Z M49 6 L41 4 L42 8 Z" class="car-lamp"/>
        <circle cx="10" cy="44" r="2.4" class="car-port"/>
      </svg><span class="lab-token-label">${esc(c.name)}</span>`;
    } else if (kind === "add") {
      const isCar = id === "car";
      el.setAttribute("aria-label", this.t(isCar ? "addCar" : "addCharger"));
      el.innerHTML = isCar
        ? `<svg viewBox="0 0 60 114" aria-hidden="true"><path d="M14 4 C20 1 40 1 46 4 C52 7 54 14 54 24 L54 96 C54 106 50 112 40 112 L20 112 C10 112 6 106 6 96 L6 24 C6 14 8 7 14 4 Z" class="add-outline"/><path d="M30 46 V68 M19 57 H41" class="add-plus"/></svg><span class="lab-token-label">${esc(this.t("addCar"))}</span>`
        : `<svg viewBox="0 0 50 62" aria-hidden="true"><rect x="4" y="2" width="42" height="52" rx="10" class="add-outline"/><path d="M25 17 V39 M14 28 H36" class="add-plus"/></svg><span class="lab-token-label">${esc(this.t("addCharger"))}</span>`;
    }
  }

  /* Whether a car (or a charger's car) charges tonight, by the Result. */
  liveOf(kind, id) {
    const tn = this.result?.tonight;
    if (!tn) return false;
    if (kind === "car") return (tn[id]?.kwh || 0) > 0 && !!this.scenario.cars.find((c) => c.id === id)?.charger;
    if (kind === "ch") return this.scenario.cars.some((c) => c.charger === id && (tn[c.id]?.kwh || 0) > 0);
    return false;
  }

  drawGround(g, pos) {
    const svg = this.el.ground;
    svg.setAttribute("viewBox", `0 0 ${g.W} ${g.H}`);
    svg.setAttribute("width", g.W);
    svg.setAttribute("height", g.H);
    svg.innerHTML = "";
    const defs = s("defs", {}, svg);
    const pat = s("pattern", { id: "lab-roof", width: 14, height: 10, patternUnits: "userSpaceOnUse" }, defs);
    s("path", { d: "M0 10 L14 10 M7 0 L7 10", class: "gr-roofline" }, pat);
    const asphalt = s("pattern", { id: "lab-asphalt", width: 6, height: 6, patternUnits: "userSpaceOnUse" }, defs);
    s("circle", { cx: 1.5, cy: 1.5, r: 0.6, class: "gr-grain" }, asphalt);
    s("circle", { cx: 4.5, cy: 4, r: 0.5, class: "gr-grain" }, asphalt);
    // the house, seen from above: its roof and the wall facing the driveway
    s("rect", { x: 0, y: 0, width: g.W, height: g.wallH, class: "gr-roof" }, svg);
    s("rect", { x: 0, y: 0, width: g.W, height: g.wallH, fill: "url(#lab-roof)" }, svg);
    s("line", { x1: 0, x2: g.W, y1: 10, y2: 10, class: "gr-ridge" }, svg);
    s("rect", { x: 0, y: g.wallH - 8, width: g.W, height: 8, class: "gr-wall" }, svg);
    // the driveway
    s("rect", { x: 0, y: g.wallH, width: g.W, height: g.H - g.wallH, class: "gr-drive" }, svg);
    s("rect", { x: 0, y: g.wallH, width: g.W, height: g.H - g.wallH, fill: "url(#lab-asphalt)" }, svg);
    const slotW = (g.W - 24) / 3;
    for (let i = 0; i <= 3; i++) {
      const x = 12 + slotW * i;
      s("line", { x1: x, x2: x, y1: g.wallH + 22, y2: g.H - 18, class: "gr-bay" }, svg);
    }
  }

  /* The cables from each charger to its car; a car on a charger that charges tonight has current flowing. */
  drawCables(drag = null) {
    const svg = this.el.cables;
    const g = this.g;
    svg.setAttribute("viewBox", `0 0 ${g.W} ${g.H}`);
    svg.setAttribute("width", g.W);
    svg.setAttribute("height", g.H);
    svg.innerHTML = "";
    const cable = (x1, y1, x2, y2, id, cls) => {
      const sag = Math.min(60, Math.abs(x2 - x1) * 0.25 + 26);
      const d = `M${x1} ${y1} C${x1} ${y1 + sag}, ${x2} ${y2 - sag}, ${x2} ${y2}`;
      s("path", { d, class: "cb-shadow" }, svg);
      s("path", { d, class: `cb-wire ${cls}`, style: `--c:${COLORS[id] || "var(--lab-acc)"}` }, svg);
      if (cls.includes("is-live") && !this.reduced) s("path", { d, class: "cb-flow", style: `--c:${COLORS[id]}` }, svg);
      s("circle", { cx: x2, cy: y2, r: 3.4, class: "cb-plug", style: `--c:${COLORS[id] || "var(--lab-acc)"}` }, svg);
    };
    for (const c of this.scenario.cars) {
      if (drag && drag.id === c.id) continue;
      const ch = this.pos[c.charger];
      const car = this.pos[c.id];
      if (!ch || !car) continue;
      const port = this.portOf(car);
      cable(ch.cx, ch.y + ch.h - 2, port.x, port.y, c.id, this.liveOf("car", c.id) ? "is-live" : "");
    }
    if (drag) {
      const target = drag.hot ? this.pos[drag.hot] : null;
      if (target) cable(target.cx, target.y + target.h - 2, drag.px, drag.py, drag.id, "is-drag");
    }
  }

  portOf(p) {
    return { x: p.x + p.w * (10 / 60), y: p.y + p.h * (44 / 114) };
  }

  /* Dragging a car to a charger (pointer); a tap selects it. */
  dragWire(el, id) {
    let st = null;
    el.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      const r = this.el.stage.getBoundingClientRect();
      const p = this.pos[id];
      st = { x0: e.clientX, y0: e.clientY, ox: e.clientX - r.left - p.x, oy: e.clientY - r.top - p.y, moved: false, pid: e.pointerId };
    });
    el.addEventListener("pointermove", (e) => {
      if (!st || e.pointerId !== st.pid) return;
      const dist = Math.hypot(e.clientX - st.x0, e.clientY - st.y0);
      if (!st.moved && dist < 7) return;
      if (!st.moved) {
        st.moved = true;
        try { el.setPointerCapture(e.pointerId); } catch { /* fine */ }
        el.classList.add("is-dragging");
        this.el.stage.classList.add("is-dragging");
      }
      const r = this.el.stage.getBoundingClientRect();
      const p = this.pos[id];
      const x = clamp(e.clientX - r.left - st.ox, -10, this.g.W - p.w + 10);
      const y = clamp(e.clientY - r.top - st.oy, 0, this.g.H - p.h);
      el.style.transform = `translate(${x}px, ${y}px) rotate(${clamp((e.clientX - st.x0) / 30, -8, 8)}deg)`;
      // the charger nearest the car's nose
      const nose = { x: x + p.w / 2, y };
      let hot = null;
      let best = 1e9;
      for (const c of this.scenario.chargers) {
        const cp = this.pos[c.id];
        const d = Math.hypot(cp.cx - nose.x, cp.y + cp.h - nose.y);
        if (d < best) { best = d; hot = c.id; }
      }
      if (best > Math.max(110, p.h * 0.9)) hot = null;
      st.hot = hot;
      for (const [key, t] of this.tokens) if (key.startsWith("ch:")) t.classList.toggle("is-hot", key === `ch:${hot}`);
      const port = this.portOf({ x, y, w: p.w, h: p.h });
      this.drawCables({ id, hot, px: port.x, py: port.y });
      const car = this.scenario.cars.find((c) => c.id === id);
      this.el.dragHint.textContent = hot ? this.scenario.chargers.find((c) => c.id === hot).name : car.charger ? this.t("unplug") : this.t("dragHint");
      this.el.dragHint.style.transform = `translate(${x + p.w / 2}px, ${y + p.h + 8}px) translateX(-50%)`;
      this.el.dragHint.classList.add("is-on");
    });
    const end = (e, cancel) => {
      if (!st || e.pointerId !== st.pid) return;
      const was = st;
      st = null;
      el.classList.remove("is-dragging");
      this.el.stage.classList.remove("is-dragging");
      this.el.dragHint.classList.remove("is-on");
      for (const [key, t] of this.tokens) if (key.startsWith("ch:")) t.classList.remove("is-hot");
      if (!was.moved) {
        if (!cancel) this.select("car", id);
        return;
      }
      el.dataset.dragged = "1";
      setTimeout(() => delete el.dataset.dragged, 0);
      const car = this.scenario.cars.find((c) => c.id === id);
      if (!cancel) {
        const target = was.hot || null;
        if (target !== car.charger) {
          car.charger = target;
          this.say(target ? `${car.name}: ${this.t("plugged")} ${this.scenario.chargers.find((c) => c.id === target).name}` : `${car.name}: ${this.t("notPlugged")}`);
        }
        this.sel = { kind: "car", id };
      }
      this.layout();
      this.drawInspector();
      if (!cancel) this.changed({ board: false });
    };
    el.addEventListener("pointerup", (e) => end(e, false));
    el.addEventListener("pointercancel", (e) => end(e, true));
    // a keyboard "click" (Enter/Space) has no pointer: it selects
    el.addEventListener("click", (e) => {
      if (e.detail === 0) this.select("car", id);
    });
  }

  say(text) {
    this.el.boardLive.textContent = text;
  }

  select(kind, id) {
    this.sel = { kind, id };
    this.layout();
    this.drawInspector();
  }

  /* ------------------------------------------------------------------ adding and removing */
  shortName(name) {
    const parts = String(name).split(" ");
    return parts.length > 1 ? parts.slice(1, 3).join(" ").replace(/\s+\d+.*$/, "") || parts[0] : parts[0];
  }

  modelName(kind, id) {
    const list = kind === "car" ? this.engine.cars : this.engine.chargers;
    return list.find((m) => m.id === id)?.name || id || "";
  }

  addCar() {
    const sc = this.scenario;
    const id = CAR_IDS.find((x) => !sc.cars.some((c) => c.id === x));
    if (!id) return;
    const used = new Set(sc.cars.map((c) => c.model));
    const m = this.engine.cars.find((x) => !used.has(x.id)) || this.engine.cars[0];
    const free = sc.chargers.find((ch) => !sc.cars.some((c) => c.charger === ch.id)) || sc.chargers[0];
    sc.cars.push({
      id, name: this.shortName(m.name), model: m.id, capacity_kwh: m.capacity_kwh, max_ac_kw: m.max_ac_kw, phases: m.phases,
      soc: 40, target: 80, departure: "07:00", charger: free ? free.id : null,
      week: { mon: 40, tue: 40, wed: 40, thu: 40, fri: 40, sat: 20, sun: 60 },
    });
    sc.cars.sort((a, b) => a.id.localeCompare(b.id));
    this.sel = { kind: "car", id };
    this.say(`${this.t("addCar")}: ${this.shortName(m.name)}`);
    this.changed({ inspector: true });
    this.focusToken(`car:${id}`);
  }

  addCharger() {
    const sc = this.scenario;
    const id = CHARGER_IDS.find((x) => !sc.chargers.some((c) => c.id === x));
    if (!id) return;
    const m = this.engine.chargers.find((c) => c.id === sc.chargers[0]?.model) || this.engine.chargers[0];
    const name = this.lang === "en" ? ["Carport", "Driveway"][CHARGER_IDS.indexOf(id)] : ["Carport", "Indkørsel"][CHARGER_IDS.indexOf(id)];
    sc.chargers.push({ id, name, model: m.id, max_kw: m.max_kw, phases: m.phases, current_control: !!m.current_control });
    sc.chargers.sort((a, b) => a.id.localeCompare(b.id));
    this.sel = { kind: "charger", id };
    this.say(`${this.t("addCharger")}: ${name}`);
    this.changed({ inspector: true });
    this.focusToken(`ch:${id}`);
  }

  removeCar(id) {
    const sc = this.scenario;
    const car = sc.cars.find((c) => c.id === id);
    sc.cars = sc.cars.filter((c) => c.id !== id);
    this.sel = sc.cars.length ? { kind: "car", id: sc.cars[0].id } : { kind: "house", id: null };
    this.say(`${this.t("remove")}: ${car?.name || ""}`);
    this.changed({ inspector: true });
    this.focusToken(sc.cars.length ? `car:${sc.cars[0].id}` : "add:car");
  }

  removeCharger(id) {
    const sc = this.scenario;
    const ch = sc.chargers.find((c) => c.id === id);
    sc.chargers = sc.chargers.filter((c) => c.id !== id);
    for (const c of sc.cars) if (c.charger === id) c.charger = sc.chargers[0]?.id || null;
    this.sel = sc.chargers.length ? { kind: "charger", id: sc.chargers[0].id } : { kind: "house", id: null };
    this.say(`${this.t("remove")}: ${ch?.name || ""}`);
    this.changed({ inspector: true });
    this.focusToken(sc.chargers.length ? `ch:${sc.chargers[0].id}` : "add:charger");
  }

  focusToken(key) {
    requestAnimationFrame(() => this.tokens.get(key)?.focus({ preventScroll: true }));
  }

  /* ------------------------------------------------------------------ the inspector */
  drawInspector() {
    const E = this.el;
    const { kind, id } = this.sel;
    let body;
    if (kind === "car" && this.scenario.cars.some((c) => c.id === id)) body = this.carInspector(id);
    else if (kind === "charger" && this.scenario.chargers.some((c) => c.id === id)) body = this.chargerInspector(id);
    else body = this.houseInspector();
    // keep the focus where it was, if that control is drawn again
    const focusKey = document.activeElement?.closest?.(".lab-insp") ? document.activeElement.dataset.k : null;
    E.insp.replaceChildren(body);
    E.insp.dataset.kind = kind;
    if (focusKey) E.insp.querySelector(`[data-k="${focusKey}"]`)?.focus({ preventScroll: true });
  }

  /* The name, written right in the inspector's title. */
  nameInput(thing, fallback) {
    const input = h("input", { type: "text", class: "lab-name", value: thing.name, maxlength: 18, "data-k": "name", "aria-label": this.t("name"), autocomplete: "off", spellcheck: "false" });
    input.addEventListener("input", () => {
      thing.name = input.value.trim() || fallback();
      this.changed({});
    });
    input.addEventListener("blur", () => { input.value = thing.name; });
    return input;
  }

  head(title, color, onRemove, label, kind = null) {
    const row = h("div", { class: "lab-insp-head" });
    if (kind === "charger") row.append(h("span", { class: "lab-insp-ic", "aria-hidden": "true", html: '<svg viewBox="0 0 50 62"><rect x="4" y="2" width="42" height="52" rx="10" fill="currentColor"/><circle cx="25" cy="34" r="9" fill="var(--lab-bg)"/></svg>' }));
    else if (color) row.append(h("span", { class: "lab-dot", style: `--c:${color}`, "aria-hidden": "true" }));
    row.append(typeof title === "string" ? h("h4", {}, title) : h("h4", { class: "lab-h4-edit" }, title));
    if (onRemove) row.append(h("button", { type: "button", class: "lab-remove", "data-k": "remove", onclick: onRemove, "aria-label": `${this.t("remove")} ${label}` }, h("span", { "aria-hidden": "true", html: "&times;" }), h("span", {}, this.t("remove"))));
    return row;
  }

  field(label, control, help, extra) {
    const f = h("div", { class: "lab-field" });
    const lab = h("div", { class: "lab-field-label" }, h("span", {}, label));
    if (help) lab.append(this.q(help));
    if (extra) lab.append(extra);
    f.append(lab, control);
    return f;
  }

  range({ k, min, max, step = 1, value, fmt, label, oninput, cls = "" }) {
    const id = nextId("lab-r");
    const out = h("output", { for: id, class: "lab-out-val" }, fmt(value));
    const input = h("input", { type: "range", id, min, max, step, value, "data-k": k, class: `lab-range ${cls}`, "aria-label": label, "aria-valuetext": fmt(value) });
    const paint = () => input.style.setProperty("--p", `${((input.value - min) / (max - min)) * 100}%`);
    paint();
    input.addEventListener("input", () => {
      const v = +input.value;
      out.textContent = fmt(v);
      input.setAttribute("aria-valuetext", fmt(v));
      paint();
      oninput(v);
    });
    return { input, out };
  }

  carInspector(id) {
    const sc = this.scenario;
    const car = sc.cars.find((c) => c.id === id);
    const wrap = h("div", { class: "lab-insp-body", style: `--c:${COLORS[id]}` });
    wrap.append(this.head(this.nameInput(car, () => this.shortName(this.modelName("car", car.model))), COLORS[id], () => this.removeCar(id), car.name));
    // model
    wrap.append(this.field(this.t("model"), this.modelPicker(car), "modelHelp"));
    // battery: now and target
    const fmtPct = (v) => `${v} %`;
    const soc = this.range({ k: "soc", min: 0, max: 100, value: car.soc, fmt: fmtPct, label: this.t("battery"), oninput: (v) => { car.soc = v; if (car.target < v) { car.target = v; tgt.input.value = v; tgt.out.textContent = fmtPct(v); } this.changed({}); } });
    const tgt = this.range({ k: "target", min: 20, max: 100, step: 5, value: car.target, fmt: fmtPct, label: this.t("target"), oninput: (v) => { car.target = v; this.changed({}); } });
    const batt = h("div", { class: "lab-trio" },
      h("label", { class: "lab-mini" }, h("span", {}, this.t("battery")), soc.out, soc.input),
      h("label", { class: "lab-mini" }, h("span", {}, this.t("target")), tgt.out, tgt.input));
    wrap.append(batt);
    // departure
    const dep = wall(`T${car.departure}`) ?? 420;
    const depR = this.range({ k: "departure", min: 240, max: 720, step: 15, value: dep, fmt: (v) => this.clock(v), label: this.t("departure"), oninput: (v) => { car.departure = `${String(Math.floor(v / 60)).padStart(2, "0")}:${String(v % 60).padStart(2, "0")}`; this.changed({}); } });
    batt.append(h("label", { class: "lab-mini" }, h("span", {}, this.t("departure")), depR.out, depR.input));
    // charger
    const seg = h("div", { class: "lab-seg", role: "radiogroup", "aria-label": this.t("plugged") });
    const opts = [...sc.chargers.map((c) => [c.id, c.name]), [null, this.t("none")]];
    for (const [cid, name] of opts) {
      const on = (car.charger || null) === cid;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-k": `plug-${cid}` }, name);
      b.addEventListener("click", () => {
        car.charger = cid;
        seg.querySelectorAll("button").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.changed({});
      });
      seg.append(b);
    }
    this.radioKeys(seg, "button");
    wrap.append(this.field(this.t("plugged"), seg));
    // the week
    const weekBox = h("div", { class: "lab-weekin" });
    for (const d of DAYS) {
      const v = car.week?.[d] ?? 0;
      const id2 = nextId("lab-w");
      const out = h("output", { for: id2 }, String(v));
      const input = h("input", { type: "range", id: id2, min: 0, max: 400, step: 10, value: v, class: "lab-vrange", "data-k": `week-${d}`, "aria-label": `${this.t(d)}, ${this.t("km")}`, "aria-valuetext": `${v} ${this.t("km")}` });
      const paint = () => input.style.setProperty("--p", `${(input.value / 400) * 100}%`);
      paint();
      input.addEventListener("input", () => {
        car.week = car.week || {};
        car.week[d] = +input.value;
        out.textContent = input.value;
        input.setAttribute("aria-valuetext", `${input.value} ${this.t("km")}`);
        paint();
        this.changed({ board: false });
      });
      weekBox.append(h("label", { class: "lab-day" }, out, input, h("span", {}, this.t(d))));
    }
    wrap.append(this.field(`${this.t("week")} (${this.t("km")})`, weekBox, "weekHelp"));
    return wrap;
  }

  modelPicker(car) {
    const list = this.engine.cars;
    const id = nextId("lab-lb");
    const box = h("div", { class: "lab-combo" });
    const input = h("input", {
      type: "text", class: "lab-text", role: "combobox", "aria-autocomplete": "list", "aria-expanded": "false", "aria-controls": id,
      placeholder: this.t("modelSearch"), value: this.modelName("car", car.model), "data-k": "model", autocomplete: "off", spellcheck: "false", "aria-label": this.t("model"),
    });
    const lb = h("ul", { class: "lab-listbox", id, role: "listbox", hidden: true, "aria-label": this.t("model") });
    const spec = h("div", { class: "lab-spec" });
    const paintSpec = () => {
      spec.replaceChildren(
        h("span", {}, `${this.num(car.capacity_kwh, car.capacity_kwh % 1 ? 1 : 0)} kWh`),
        h("span", {}, `${this.num(car.max_ac_kw, car.max_ac_kw % 1 ? 1 : 0)} kW`),
        h("span", {}, `${car.phases} ${car.phases === 1 ? this.t("phase1") : this.t("phases")}`),
      );
    };
    paintSpec();
    let active = -1;
    let shown = [];
    const open = (q) => {
      const f = fold(q);
      const words = f.split(/\s+/).filter(Boolean);
      shown = list.filter((m) => words.every((w) => fold(m.name).includes(w))).slice(0, 40);
      if (fold(q) === fold(this.modelName("car", car.model))) shown = list.slice(0, 40);
      lb.replaceChildren(
        ...(shown.length
          ? shown.map((m, i) => h("li", { role: "option", id: `${id}-${i}`, "aria-selected": String(m.id === car.model), "data-i": i },
              h("b", {}, m.name), h("span", {}, `${this.num(m.capacity_kwh, m.capacity_kwh % 1 ? 1 : 0)} kWh · ${this.num(m.max_ac_kw, m.max_ac_kw % 1 ? 1 : 0)} kW`)))
          : [h("li", { class: "lab-nomatch", role: "presentation" }, this.t("noMatch"))]),
      );
      lb.hidden = false;
      input.setAttribute("aria-expanded", "true");
      active = Math.max(0, shown.findIndex((m) => m.id === car.model));
      mark();
    };
    const close = () => {
      lb.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    };
    const mark = () => {
      lb.querySelectorAll("[role=option]").forEach((li, i) => li.classList.toggle("is-active", i === active));
      if (active >= 0 && shown[active]) {
        input.setAttribute("aria-activedescendant", `${id}-${active}`);
        lb.querySelector(`#${CSS.escape(`${id}-${active}`)}`)?.scrollIntoView({ block: "nearest" });
      }
    };
    const pick = (m) => {
      const oldAuto = car.name === this.shortName(this.modelName("car", car.model));
      Object.assign(car, { model: m.id, capacity_kwh: m.capacity_kwh, max_ac_kw: m.max_ac_kw, phases: m.phases });
      if (oldAuto) car.name = this.shortName(m.name);
      input.value = m.name;
      close();
      paintSpec();
      this.changed({ inspector: true });
    };
    input.addEventListener("focus", () => input.select());
    input.addEventListener("input", () => open(input.value));
    input.addEventListener("click", () => open(input.value));
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (lb.hidden) open(input.value);
        else active = clamp(active + (e.key === "ArrowDown" ? 1 : -1), 0, shown.length - 1);
        mark();
      } else if (e.key === "Enter") {
        if (!lb.hidden && shown[active]) { e.preventDefault(); pick(shown[active]); }
      } else if (e.key === "Escape") {
        if (!lb.hidden) { e.preventDefault(); e.stopPropagation(); close(); input.value = this.modelName("car", car.model); }
      }
    });
    input.addEventListener("blur", () => setTimeout(() => { if (!box.contains(document.activeElement)) { close(); input.value = this.modelName("car", car.model); } }, 150));
    lb.addEventListener("pointerdown", (e) => e.preventDefault());
    lb.addEventListener("click", (e) => {
      const li = e.target.closest("[role=option]");
      if (li) pick(shown[+li.dataset.i]);
    });
    box.append(input, lb, spec);
    return box;
  }

  chargerInspector(id) {
    const sc = this.scenario;
    const ch = sc.chargers.find((c) => c.id === id);
    const wrap = h("div", { class: "lab-insp-body" });
    wrap.append(this.head(this.nameInput(ch, () => this.t("charger")), "var(--lab-nmuted)", () => this.removeCharger(id), ch.name, "charger"));
    const listEl = h("div", { class: "lab-models", role: "radiogroup", "aria-label": this.t("chargerModel") });
    for (const m of this.engine.chargers) {
      const on = m.id === ch.model;
      const b = h("button", { type: "button", role: "radio", class: "lab-model", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-k": `cm-${m.id}` },
        h("b", {}, m.name),
        h("span", {}, `${this.num(m.max_kw, m.max_kw % 1 ? 1 : 0)} kW · ${m.phases} ${m.phases === 1 ? this.t("phase1") : this.t("phases")} · ${m.current_control ? this.t("controls") : this.t("onOff")}`));
      b.addEventListener("click", () => {
        Object.assign(ch, { model: m.id, max_kw: m.max_kw, phases: m.phases, current_control: !!m.current_control });
        listEl.querySelectorAll("button").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.changed({});
      });
      listEl.append(b);
    }
    this.radioKeys(listEl, "button");
    wrap.append(this.field(this.t("chargerModel"), listEl));
    return wrap;
  }

  houseInspector() {
    const sc = this.scenario;
    const wrap = h("div", { class: "lab-insp-body" });
    wrap.append(this.head(this.t("fusebox"), null, null));
    const seg = h("div", { class: "lab-seg lab-seg-fuse", role: "radiogroup", "aria-label": this.t("fuse") });
    for (const f of FUSES) {
      const on = sc.supply.fuse_a === f;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-k": `fuse-${f}` }, `${f} A`);
      b.addEventListener("click", () => {
        sc.supply.fuse_a = f;
        seg.querySelectorAll("button").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.changed({});
      });
      seg.append(b);
    }
    this.radioKeys(seg, "button");
    wrap.append(this.field(this.t("fuse"), seg, "fuseHelp"));
    const ph = h("div", { class: "lab-seg", role: "radiogroup", "aria-label": this.t("phases") });
    for (const n of [1, 3]) {
      const on = (sc.supply.phases || 3) === n;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-k": `ph-${n}` }, `${n} ${n === 1 ? this.t("phase1") : this.t("phases")}`);
      b.addEventListener("click", () => {
        sc.supply.phases = n;
        ph.querySelectorAll("button").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.changed({});
      });
      ph.append(b);
    }
    this.radioKeys(ph, "button");
    wrap.append(this.field(this.t("phases").replace(/^./, (c) => c.toUpperCase()), ph));
    const sw = (k, label, help, checked, onchange, disabled = false) => {
      const input = h("input", { type: "checkbox", role: "switch", checked, disabled, "data-k": k });
      input.addEventListener("change", () => onchange(input.checked));
      const row = h("div", { class: `lab-swrow${disabled ? " is-disabled" : ""}` }, h("label", { class: "lab-switch" }, input, h("span", { class: "lab-switch-track", "aria-hidden": "true" }), h("span", { class: "lab-switch-label" }, label)));
      if (help) row.append(this.q(help));
      return row;
    };
    wrap.append(
      h("div", { class: "lab-switches" },
        sw("meter", this.t("meter"), "meterHelp", !!sc.supply.meter, (v) => { sc.supply.meter = v; if (!v) sc.supply.guard = false; this.changed({ inspector: true }); }),
        sw("guard", this.t("guard"), "guardHelp", !!(sc.supply.meter && sc.supply.guard), (v) => { sc.supply.guard = v; this.changed({}); }, !sc.supply.meter),
        sw("heat", this.t("heatPump"), null, !!sc.house.heat_pump, (v) => { sc.house.heat_pump = v; this.changed({}); }),
      ),
    );
    const fmtA = (v) => `${this.num(v)} A`;
    const base = this.range({ k: "base", min: 1, max: 12, value: sc.house.base_a ?? 3, fmt: fmtA, label: this.t("houseBase"), oninput: (v) => { sc.house.base_a = v; this.changed({ board: false }); } });
    const eve = this.range({ k: "evening", min: 2, max: 24, value: sc.house.evening_a ?? 9, fmt: fmtA, label: this.t("houseEvening"), oninput: (v) => { sc.house.evening_a = v; this.changed({ board: false }); } });
    wrap.append(h("div", { class: "lab-pair" },
      h("label", { class: "lab-mini" }, h("span", {}, this.t("houseBase")), base.out, base.input),
      h("label", { class: "lab-mini" }, h("span", {}, this.t("houseEvening")), eve.out, eve.input)));
    return wrap;
  }

  /* ------------------------------------------------------------------ running the engine */
  run(now) {
    clearTimeout(this.timer);
    const go = () => this.runNow();
    if (now) go();
    else this.timer = setTimeout(go, 280);
  }

  async runNow() {
    // one run at a time (Pyodide is one thread): a change meanwhile runs when this one is done
    if (this.inflight) {
      this.pending = true;
      return;
    }
    this.inflight = true;
    this.pending = false;
    const seq = ++this.seq;
    const E = this.el;
    this.root.dataset.running = "1";
    E.status.textContent = this.t("running");
    let res;
    try {
      res = await this.engine.run(clone(this.scenario));
    } catch (err) {
      res = { error: String(err?.message || err) };
    }
    // A change while Python is still on its way: it is calculated when Python is there.
    if (res?.error === "offline" && this.connecting) {
      this.waiting = true;
      E.status.textContent = this.t("loading");
      this.showWaiting();
      await this.connecting;
      this.waiting = false;
      this.inflight = false;
      this.pending = false;
      this.runNow();
      return;
    }
    this.inflight = false;
    if (this.pending) {
      this.runNow();
      return;
    }
    if (seq !== this.seq) return;
    delete this.root.dataset.running;
    if (!res || res.error) {
      this.showProblem(res?.error || "unknown");
      return;
    }
    this.result = res;
    this.problem = null;
    this.showResult(res, false);
  }

  showWaiting() {
    const E = this.el;
    this.root.dataset.result = "waiting";
    E.offline.hidden = false;
    E.offline.replaceChildren(h("span", { class: "lab-offline-spin", "aria-hidden": "true" }), h("p", {}, this.t("waitResult")));
  }

  showProblem(code) {
    const E = this.el;
    this.problem = code;
    this.root.dataset.result = code === "offline" ? "offline" : "error";
    E.status.textContent = code === "offline" ? "" : `${this.t("failed")}: ${code}`;
    E.offline.hidden = false;
    const back = h("button", { type: "button", class: "lab-btn", onclick: () => this.loadPreset(this.presetId || this.engine.presets?.[0]?.id) }, this.t("backToPreset"));
    E.offline.replaceChildren(h("p", {}, code === "offline" ? this.t("offlineResult") : `${this.t("failed")}.`), code === "offline" && (this.engine.presets || []).length ? back : null);
  }

  showResult(res, instant) {
    const E = this.el;
    this.root.dataset.result = "ok";
    E.offline.hidden = true;
    E.status.textContent = "";
    this.layout(); // the cables' current follows the Result
    this.drawNight(res, instant);
    this.drawChips(res, instant);
    this.drawWeek(res, instant);
    this.drawNotes(res);
    this.sendApp();
  }

  /* ------------------------------------------------------------------ tonight's timeline */
  drawNight(res, instant) {
    const E = this.el;
    const slots = res.slots || [];
    const cars = this.scenario.cars.filter((c) => slots.some((s2) => s2.cars && c.id in s2.cars));
    const ids = cars.map((c) => c.id);
    const target = {
      price: slots.map((x) => +x.price || 0),
      house: slots.map((x) => +x.house_a || 0),
      cars: Object.fromEntries(ids.map((id) => [id, slots.map((x) => +(x.cars?.[id] || 0))])),
      fuse: +res.fuse_a || this.scenario.supply.fuse_a,
    };
    if (!E.nightSvg || !E.night.contains(E.nightSvg)) {
      E.night.replaceChildren();
      E.nightSvg = s("svg", { class: "lab-night-svg", role: "img" }, E.night);
      E.nightTip = h("div", { class: "lab-night-tip", "aria-hidden": "true" });
      E.scrub = h("input", { type: "range", class: "lab-scrub", min: 0, max: Math.max(0, slots.length - 1), value: 0, "aria-label": this.t("scrub") });
      E.scrubOut = h("div", { class: "lab-sr", "aria-live": "polite" });
      E.legend = h("div", { class: "lab-legend" });
      E.night.append(E.nightTip, E.scrub, E.legend, E.scrubOut);
      E.scrub.addEventListener("input", () => { this.scrubAt = +E.scrub.value; this.paintNight(); this.say2(); });
      E.scrub.addEventListener("blur", () => { this.scrubAt = null; this.paintNight(); });
      E.nightSvg.addEventListener("pointermove", (e) => {
        const r = E.nightSvg.getBoundingClientRect();
        const n = this.shownNight?.price.length || 0;
        if (!n) return;
        const x = e.clientX - r.left - this.nightBox.l;
        this.scrubAt = clamp(Math.floor((x / this.nightBox.w) * n), 0, n - 1);
        E.scrub.value = this.scrubAt;
        this.paintNight();
      });
      E.nightSvg.addEventListener("pointerleave", () => { if (document.activeElement !== E.scrub) { this.scrubAt = null; this.paintNight(); } });
      new ResizeObserver(() => this.paintNight()).observe(E.night);
    }
    E.scrub.max = Math.max(0, slots.length - 1);
    this.nightSlots = slots;
    this.nightIds = ids;
    E.legend.replaceChildren(
      h("span", { style: "--c:linear-gradient(90deg,#1fbf75,#f0c419,#e8553e)" }, this.t("price")),
      h("span", { style: "--c:var(--lab-house)" }, this.t("house")),
      ...cars.map((c) => h("span", { style: `--c:${COLORS[c.id]}` }, c.name)),
      h("span", { class: "lab-legend-fuse" }, `${this.t("fuse")} ${target.fuse} A`),
      h("span", { class: "lab-legend-peak" }, `${this.t("peak")} ${this.num(res.peak_a, 1)} A`),
    );
    E.nightSvg.setAttribute("aria-label", `${this.t("tonight")}: ${this.t("fuse")} ${target.fuse} A, ${this.t("peak")} ${this.num(res.peak_a, 1)} A. ${cars.map((c) => this.chipText(c, res.tonight?.[c.id])).join(". ")}`);
    // tween from what is shown to the new numbers
    const from = this.shownNight && this.shownNight.price.length === target.price.length ? this.shownNight : null;
    cancelAnimationFrame(this.nightRaf);
    if (!from || instant || this.reduced) {
      this.shownNight = target;
      this.paintNight();
      return;
    }
    const t0 = performance.now();
    const dur = 650;
    const lerp = (a, b, k) => a.map((v, i) => v + ((b[i] ?? 0) - v) * k);
    const fromCars = Object.fromEntries(ids.map((id) => [id, from.cars[id] || target.cars[id].map(() => 0)]));
    const step = (now) => {
      const k = ease(clamp((now - t0) / dur, 0, 1));
      this.shownNight = {
        price: lerp(from.price, target.price, k),
        house: lerp(from.house, target.house, k),
        cars: Object.fromEntries(ids.map((id) => [id, lerp(fromCars[id], target.cars[id], k)])),
        fuse: from.fuse + (target.fuse - from.fuse) * k,
      };
      this.paintNight();
      if (k < 1) this.nightRaf = requestAnimationFrame(step);
      else this.shownNight = target;
    };
    this.nightRaf = requestAnimationFrame(step);
  }

  say2() {
    const i = this.scrubAt;
    const sl = this.nightSlots?.[i];
    if (!sl) return;
    const parts = [this.clock(wall(sl.t)), `${this.t("price")} ${this.num(sl.price, 2)} kr`, `${this.t("house")} ${this.num(sl.house_a, 1)} A`];
    for (const id of this.nightIds) {
      const c = this.scenario.cars.find((x) => x.id === id);
      if (c) parts.push(`${c.name} ${this.num(sl.cars?.[id] || 0)} A`);
    }
    this.el.scrubOut.textContent = parts.join(", ");
  }

  paintNight() {
    const E = this.el;
    const d = this.shownNight;
    if (!d || !E.nightSvg) return;
    const W = Math.max(300, E.night.clientWidth || 600);
    const narrow = W < 560;
    const H = narrow ? 250 : 300;
    const l = narrow ? 30 : 40;
    const r = 12;
    const bandY = 10;
    const bandH = narrow ? 22 : 28;
    const top = bandY + bandH + 18;
    const bottom = H - 26;
    const w = W - l - r;
    this.nightBox = { l, w };
    const n = d.price.length;
    const svg = E.nightSvg;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("width", W);
    svg.setAttribute("height", H);
    svg.innerHTML = "";
    if (!n) return;
    const dx = w / n;
    const X = (i) => l + i * dx;
    // price band
    const lo = Math.min(...d.price);
    const hi = Math.max(...d.price);
    const defs = s("defs", {}, svg);
    const pc = (p) => {
      const k = hi > lo ? (p - lo) / (hi - lo) : 0.5;
      const stops = [[31, 191, 117], [240, 196, 25], [232, 85, 62]];
      const a = k < 0.5 ? stops[0] : stops[1];
      const b = k < 0.5 ? stops[1] : stops[2];
      const kk = k < 0.5 ? k * 2 : (k - 0.5) * 2;
      return `rgb(${a.map((v, j) => Math.round(v + (b[j] - v) * kk)).join(",")})`;
    };
    const grad = s("linearGradient", { id: "lab-pg", x1: 0, x2: 1 }, defs);
    d.price.forEach((p, i) => s("stop", { offset: `${((i + 0.5) / n) * 100}%`, "stop-color": pc(p) }, grad));
    // the band's height follows the price
    const bandPath = [`M${X(0)} ${bandY + bandH}`];
    d.price.forEach((p, i) => {
      const k = hi > lo ? (p - lo) / (hi - lo) : 0.5;
      const y = bandY + bandH - (0.25 + 0.75 * k) * bandH;
      bandPath.push(`L${X(i)} ${y} L${X(i + 1)} ${y}`);
    });
    bandPath.push(`L${X(n)} ${bandY + bandH} Z`);
    s("path", { d: bandPath.join(" "), fill: "url(#lab-pg)", class: "nt-band" }, svg);
    const pmin = d.price.indexOf(lo);
    s("text", { x: clamp(X(pmin + 0.5), l + 18, W - r - 18), y: bandY + bandH + 12, class: "nt-pricelbl", "text-anchor": "middle" }, svg).textContent = `${this.t("lowest")} ${this.num(lo, 2)} kr`;
    // amps scale
    const stackMax = Math.max(...d.house.map((v, i) => v + this.nightIds.reduce((a, id) => a + (d.cars[id]?.[i] || 0), 0)));
    const yMax = Math.max(d.fuse * 1.12, stackMax * 1.05, 10);
    const Y = (a) => bottom - (a / yMax) * (bottom - top);
    for (const a of [0, 10, 20, 30, 40, 50, 60].filter((a) => a < yMax)) {
      s("line", { x1: l, x2: W - r, y1: Y(a), y2: Y(a), class: "nt-grid" }, svg);
      s("text", { x: l - 6, y: Y(a) + 4, class: "nt-axis", "text-anchor": "end" }, svg).textContent = a;
    }
    s("text", { x: l - 6, y: top - 4, class: "nt-axis", "text-anchor": "end" }, svg).textContent = "A";
    // stacked areas, the house at the bottom
    const area = (lower, upper) => {
      let p = `M${X(0)} ${Y(upper[0])}`;
      for (let i = 0; i < n; i++) p += ` L${X(i)} ${Y(upper[i])} L${X(i + 1)} ${Y(upper[i])}`;
      for (let i = n - 1; i >= 0; i--) p += ` L${X(i + 1)} ${Y(lower[i])} L${X(i)} ${Y(lower[i])}`;
      return `${p} Z`;
    };
    let base = d.house.map(() => 0);
    let upper = d.house.slice();
    s("path", { d: area(base, upper), class: "nt-house" }, svg);
    for (const id of this.nightIds) {
      base = upper;
      upper = base.map((v, i) => v + (d.cars[id]?.[i] || 0));
      const pat = s("pattern", { id: `lab-flow-${id}`, width: 10, height: 10, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-35)" }, defs);
      s("rect", { width: 10, height: 10, fill: HEX[id] }, pat);
      s("rect", { width: 4, height: 10, fill: "rgba(255,255,255,.22)" }, pat);
      if (!this.reduced) s("animateTransform", { attributeName: "patternTransform", type: "translate", from: "0 0", to: "10 0", dur: "0.9s", repeatCount: "indefinite", additive: "sum" }, pat);
      s("path", { d: area(base, upper), fill: `url(#lab-flow-${id})`, class: "nt-car" }, svg);
    }
    // the fuse
    s("line", { x1: l, x2: W - r, y1: Y(d.fuse), y2: Y(d.fuse), class: "nt-fuse" }, svg);
    s("text", { x: W - r - 2, y: Y(d.fuse) - 6, class: "nt-fuselbl", "text-anchor": "end" }, svg).textContent = `${Math.round(d.fuse)} A`;
    // hours
    const slots = this.nightSlots || [];
    slots.forEach((sl, i) => {
      const m = wall(sl.t);
      if (m === null || m % 60 !== 0) return;
      const hr = m / 60;
      if (hr % (narrow ? 4 : 2) !== 0) return;
      s("line", { x1: X(i), x2: X(i), y1: bottom, y2: bottom + 4, class: "nt-tick" }, svg);
      s("text", { x: X(i), y: H - 8, class: "nt-axis", "text-anchor": "middle" }, svg).textContent = this.lang === "en" ? `${String(hr).padStart(2, "0")}` : `${String(hr).padStart(2, "0")}`;
    });
    // departures
    for (const c of this.scenario.cars) {
      const dep = wall(`T${c.departure}`);
      if (dep === null || !slots.length) continue;
      const startM = wall(slots[0].t);
      let rel = dep - startM;
      if (rel <= 0) rel += 1440;
      const i = rel / 15;
      if (i > n) continue;
      const g = s("g", { class: "nt-dep", style: `--c:${COLORS[c.id]}` }, svg);
      s("line", { x1: X(i), x2: X(i), y1: top - 4, y2: bottom, class: "nt-depline" }, g);
      s("path", { d: `M${X(i)} ${top - 10} l7 3.5 l-7 3.5 Z`, class: "nt-depflag" }, g);
    }
    // the cursor
    if (this.scrubAt !== null && this.scrubAt < n) {
      const i = this.scrubAt;
      s("rect", { x: X(i), y: bandY, width: Math.max(2, dx), height: bottom - bandY, class: "nt-cursor" }, svg);
      const sl = slots[i];
      if (sl) {
        const rows = [`<b>${this.clock(wall(sl.t))}</b> <span>${this.num(sl.price, 2)} kr/kWh</span>`, `<i style="--c:var(--lab-house)"></i>${this.t("house")} ${this.num(sl.house_a, 1)} A`];
        for (const id of this.nightIds) {
          const c = this.scenario.cars.find((x) => x.id === id);
          if (c) rows.push(`<i style="--c:${COLORS[id]}"></i>${esc(c.name)} ${this.num(sl.cars?.[id] || 0)} A`);
        }
        E.nightTip.innerHTML = rows.map((x) => `<div>${x}</div>`).join("");
        E.nightTip.classList.add("is-on");
        const tx = X(i) + dx / 2;
        E.nightTip.style.transform = `translate(${tx > W * 0.6 ? tx - 12 : tx + 12}px, ${top}px) translateX(${tx > W * 0.6 ? "-100%" : "0"})`;
      }
    } else E.nightTip.classList.remove("is-on");
  }

  /* ------------------------------------------------------------------ the cars' chips */
  chipText(c, tn) {
    if (!tn) return `${c.name}: –`;
    if (!c.charger) return `${c.name}: ${this.t("notPlugged")}`;
    const when = tn.start ? `${this.clock(wall(tn.start))}–${this.clock(wall(tn.end))}` : this.t("noCharge");
    return `${c.name}: ${when}, ${this.num(tn.kwh, 1)} kWh, ${this.kr(tn.cost)}, ${tn.ready ? this.t("ready") : this.t("notReady")} ${this.t("by")} ${this.clock(wall(`T${c.departure}`))}`;
  }

  drawChips(res, instant) {
    const E = this.el;
    const prev = this.prevChips || {};
    const now = {};
    if (!this.scenario.cars.length) {
      E.chips.replaceChildren(h("div", { class: "lab-empty" }, h("span", {}, this.t("noCars")), h("button", { type: "button", class: "lab-btn", onclick: () => this.addCar() }, `+ ${this.t("addCar")}`)));
      this.prevChips = now;
      return;
    }
    E.chips.replaceChildren(
      ...this.scenario.cars.map((c) => {
        const tn = res.tonight?.[c.id];
        const chip = h("article", { class: "lab-chip", style: `--c:${COLORS[c.id]}`, "data-car": c.id, "aria-label": this.chipText(c, tn) });
        if (!tn) return chip;
        if (!c.charger) {
          chip.classList.add("is-off");
          chip.append(
            h("div", { class: "lab-chip-top" }, h("span", { class: "lab-dot", "aria-hidden": "true" }), h("b", {}, c.name), h("span", { class: "lab-pill" }, this.t("unpluggedPill"))),
            h("div", { class: "lab-chip-when" }, this.t("noCharge")),
            h("p", { class: "lab-chip-why" }, this.t("unpluggedHint")),
          );
          return chip;
        }
        now[c.id] = tn;
        const ready = !!tn.ready;
        const plugged = !!c.charger;
        const when = !plugged ? this.t("notPlugged") : tn.start ? `${this.clock(wall(tn.start))}–${this.clock(wall(tn.end))}` : this.t("noCharge");
        const kwh = h("b", { class: "lab-count", "data-to": tn.kwh, "data-d": 1 }, this.num(tn.kwh, 1));
        const cost = h("b", { class: "lab-count", "data-to": tn.cost, "data-d": 2 }, this.num(tn.cost, 2));
        chip.append(
          h("div", { class: "lab-chip-top" }, h("span", { class: "lab-dot", "aria-hidden": "true" }), h("b", {}, c.name),
            h("span", { class: `lab-pill ${ready ? "is-ok" : "is-bad"}` }, `${ready ? "✓ " + this.t("ready") : this.t("notReady")} ${this.t("by")} ${this.clock(wall(`T${c.departure}`))}`)),
          h("div", { class: `lab-chip-when${plugged && tn.start ? "" : " is-text"}` }, when),
          h("div", { class: "lab-chip-nums" },
            h("span", {}, kwh, " kWh"),
            h("span", {}, cost, " kr"),
            h("span", { class: "lab-chip-soc" }, `${c.soc} % → `, h("b", {}, `${this.num(tn.end_soc)} %`))),
          h("p", { class: "lab-chip-why" }, tidy(this.lang === "en" ? tn.reason_en : tn.reason_da)),
        );
        if (!instant && !this.reduced && prev[c.id]) {
          this.countUp(kwh, prev[c.id].kwh, tn.kwh, 1);
          this.countUp(cost, prev[c.id].cost, tn.cost, 2);
        }
        return chip;
      }),
    );
    this.prevChips = now;
  }

  countUp(el, from, to, d, suffix = "") {
    if (from === to || this.reduced) { el.textContent = this.num(to, d) + suffix; return; }
    const t0 = performance.now();
    const step = (now) => {
      const k = ease(clamp((now - t0) / 700, 0, 1));
      el.textContent = this.num(from + (to - from) * k, d) + suffix;
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /* ------------------------------------------------------------------ the week, without and with Insight */
  drawWeek(res, instant) {
    const E = this.el;
    const wk = res.week || {};
    const cars = this.scenario.cars;
    if (!cars.length) {
      E.week.replaceChildren(h("div", { class: "lab-empty lab-empty-quiet" }, this.t("noCars")));
      this.weekSig = null;
      this.prevWeek = null;
      return;
    }
    const max = Math.max(1, ...["without", "with"].flatMap((k) => (wk[k]?.days || []).flatMap((d) => Object.values(d.cars || {}).map((x) => +x.kwh || 0))));
    const panel = (key) => {
      const plan = wk[key] || { days: [], cost: 0 };
      const chosen = (key === "with") === !!this.scenario.insight;
      const grid = h("div", { class: "lab-wgrid", style: `--n:${plan.days.length || 7}`, role: "table", "aria-label": this.t(key) });
      grid.append(h("div", { class: "lab-wrow lab-whead", role: "row" }, h("span", { role: "columnheader", class: "lab-wname" }, ""), ...plan.days.map((d) => h("span", { role: "columnheader" }, this.dayName(d.date)))));
      for (const c of cars) {
        const row = h("div", { class: "lab-wrow", role: "row", style: `--c:${COLORS[c.id]}` }, h("span", { role: "rowheader", class: "lab-wname" }, h("i", { class: "lab-dot", "aria-hidden": "true" }), h("span", {}, c.name)));
        plan.days.forEach((d, i) => {
          const x = d.cars?.[c.id] || { kwh: 0, cost: 0, charges: [] };
          const k = (+x.kwh || 0) / max;
          const times = (x.charges || []).map(([a, b]) => `${this.clock(wall(a))}–${this.clock(wall(b))}`).join(", ");
          const label = `${this.dayName(d.date)}: ${this.num(x.kwh, 1)} kWh, ${this.kr(x.cost)}${times ? `, ${times}` : ""}`;
          row.append(h("span", { role: "cell", class: `lab-wcell${x.kwh > 0 ? "" : " is-zero"}${k > 0.72 ? " is-tall" : ""}`, title: label, "aria-label": label, style: `--k:${k.toFixed(3)};--i:${i}` },
            h("i", { class: "lab-wbar", "aria-hidden": "true" }), h("small", { "aria-hidden": "true" }, x.kwh > 0 ? this.num(x.kwh, 0) : "")));
        });
        grid.append(row);
      }
      const total = h("b", { class: "lab-count" }, this.kr(plan.cost));
      const box = h("section", { class: `lab-wplan lab-wplan-${key}${chosen ? " is-chosen" : ""}`, "data-plan": key },
        h("header", {}, h("h4", {}, this.t(key)), chosen ? h("span", { class: "lab-chosen" }, this.t("inUse")) : null),
        grid,
        h("footer", {}, h("span", {}, this.t("total"), plan.avg_price ? h("small", { class: "lab-avg" }, ` · ${this.num(plan.avg_price, 2)} kr/kWh`) : null), total));
      const prev = this.prevWeek?.[key];
      if (prev !== undefined && !instant && !this.reduced) this.countUp(total, prev, plan.cost, 2, " kr");
      return box;
    };
    const a = wk.without?.cost ?? 0;
    const b = wk.with?.cost ?? 0;
    const diff = a - b;
    const pct = a > 0 ? Math.round((diff / a) * 100) : 0;
    const diffEl = h("div", { class: `lab-diff ${diff > 0.005 ? "is-save" : diff < -0.005 ? "is-cost" : "is-same"}`, role: "status" });
    const amount = h("b", { class: "lab-count" }, this.kr(Math.abs(diff)));
    if (Math.abs(diff) < 0.005) diffEl.append(h("span", {}, this.t("same")));
    else if (diff > 0) diffEl.append(h("span", {}, this.t("saves")), amount, h("span", { class: "lab-diff-pct" }, `${pct} %`));
    else diffEl.append(h("span", {}, this.t("costsMore")), amount, h("span", {}, this.t("more")));
    if (this.prevWeek && !instant && !this.reduced) this.countUp(amount, Math.abs(this.prevWeek.without - this.prevWeek.with), Math.abs(diff), 2, " kr");
    if (!instant && !this.reduced && this.prevWeek && Math.abs(this.prevWeek.without - this.prevWeek.with - diff) > 0.01) {
      diffEl.classList.add("is-bump");
    }
    const sig = JSON.stringify([this.lang, cars.map((c) => [c.id, c.name]), (wk.without?.days || []).map((d) => d.date), (wk.with?.days || []).map((d) => d.date)]);
    if (sig === this.weekSig && !instant && E.week.querySelector(".lab-wplans")) {
      // the same cars and days: the bars move to their new heights
      for (const key of ["without", "with"]) {
        const plan = wk[key] || { days: [], cost: 0 };
        const fresh = panel(key);
        const old = E.week.querySelector(`.lab-wplan-${key}`);
        const oldCells = old.querySelectorAll(".lab-wcell");
        fresh.querySelectorAll(".lab-wcell").forEach((cell, i) => {
          const o = oldCells[i];
          if (!o) return;
          o.style.setProperty("--k", cell.style.getPropertyValue("--k"));
          o.className = cell.className;
          o.title = cell.title;
          o.setAttribute("aria-label", cell.getAttribute("aria-label"));
          o.querySelector("small").textContent = cell.querySelector("small").textContent;
        });
        old.querySelector("footer").replaceWith(fresh.querySelector("footer"));
        void plan;
      }
      E.week.querySelector(".lab-diff").replaceWith(diffEl);
      this.markWeek();
    } else {
      E.week.replaceChildren(h("div", { class: "lab-wplans is-new" }, panel("without"), panel("with")), diffEl);
    }
    this.weekSig = sig;
    this.prevWeek = { without: a, with: b };
  }

  markWeek() {
    this.el.week.querySelectorAll(".lab-wplan").forEach((p) => {
      const chosen = (p.dataset.plan === "with") === !!this.scenario.insight;
      p.classList.toggle("is-chosen", chosen);
      const head = p.querySelector("header");
      const tag = head.querySelector(".lab-chosen");
      if (chosen && !tag) head.append(h("span", { class: "lab-chosen" }, this.t("inUse")));
      if (!chosen && tag) tag.remove();
    });
  }

  drawNotes(res) {
    const notes = res.notes || [];
    this.el.notes.hidden = !notes.length;
    this.el.notes.replaceChildren(...notes.map((n) => h("li", {}, tidy(this.lang === "en" ? n.en : n.da))));
    if (notes.length) this.el.notes.setAttribute("aria-label", this.t("notes"));
  }

  /* ------------------------------------------------------------------ the app in a phone */
  drawApp(frame) {
    const E = this.el;
    E.appCtl = h("div", { class: "lab-app-ctl" });
    if (!frame) {
      frame = h("iframe", { class: "lab-frame", title: this.t("appTitle"), tabindex: "0" });
      this.frame = frame;
      this.appReady = false;
      if (!this.msgWired) {
        this.msgWired = true;
        addEventListener("message", (e) => {
          if (e.source !== this.frame?.contentWindow) return;
          if (e.data?.type === "evp-app-ready") { this.appReady = true; this.sendApp(); }
          if (e.data?.type === "evp-app-shown") { this.root.dataset.app = `${e.data.mode}:${e.data.tab}:${e.data.lang}`; this.el.phone?.classList.add("is-shown"); }
        });
      }
    } else frame.title = this.t("appTitle");
    // the app's code is big: it is fetched when the phone comes near the screen
    const load = () => {
      if (frame.getAttribute("src")) return;
      const url = new URL("./app.html", import.meta.url);
      // where the app's files are, when not at ../../app/ (the development page and the tests)
      if (this.root.dataset.appBase) url.searchParams.set("app", this.root.dataset.appBase);
      frame.src = url.href;
    };
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); load(); } }, { rootMargin: "600px 0px" });
      io.observe(E.app);
    } else load();
    const wait = h("div", { class: "lab-phone-wait" }, h("i", { "aria-hidden": "true" }), h("span", {}, this.t("appWait")));
    E.phoneClock = h("span", {}, this.phoneClock());
    const bar = h("div", { class: "lab-phone-status", "aria-hidden": "true" }, E.phoneClock,
      h("span", { class: "lab-phone-icons", html: '<svg viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></svg><svg viewBox="0 0 27 12"><rect x=".5" y=".5" width="22" height="11" rx="3.2" fill="none" stroke="currentColor" opacity=".5"/><rect x="2.5" y="2.5" width="14" height="7" rx="1.6"/><rect x="24" y="4" width="2" height="4" rx="1" opacity=".5"/></svg>' }));
    const screen = h("div", { class: "lab-phone-screen" }, bar, wait, frame);
    const phone = h("div", { class: "lab-phone", "data-shown": this.root.dataset.app ? "1" : null }, h("span", { class: "lab-phone-notch", "aria-hidden": "true" }), screen);
    if (this.root.dataset.app) phone.classList.add("is-shown");
    E.phone = phone;
    E.app.replaceChildren(
      h("div", { class: "lab-res-head" }, h("h3", { class: "lab-h" }, this.t("app")), this.q("appHelp")),
      E.appCtl,
      phone,
    );
    this.drawAppCtl();
    if (!this.phoneRO) this.phoneRO = new ResizeObserver(() => this.scalePhone());
    this.phoneRO.disconnect();
    this.phoneRO.observe(screen);
    this.scalePhone();
  }

  /* Classic or Futuristic, and the app's main pages. */
  drawAppCtl() {
    const modes = h("div", { class: "lab-seg lab-seg-sm", role: "radiogroup", "aria-label": "Layout" });
    for (const [m, key] of [["simple", "classic"], ["futuristic", "futuristic"]]) {
      const on = this.appMode === m;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-mode": m }, this.t(key));
      b.addEventListener("click", () => {
        if (this.appMode === m) return;
        this.appMode = m;
        if (m === "simple" && this.appTab === "front") this.appTab = "cars";
        this.drawAppCtl();
        this.el.appCtl.querySelector(`[data-mode="${m}"]`)?.focus();
        this.sendApp();
      });
      modes.append(b);
    }
    this.radioKeys(modes, "button");
    const tabs = h("div", { class: "lab-tabs", role: "radiogroup", "aria-label": this.t("app") });
    // the app's own pages and names: Classic has Biler and Hjem; Futuristic has Forside, Biler, Huset and Læring
    const list = this.appMode === "simple" ? [["cars", "tab-cars"], ["home", "tab-home"]] : [["front", "tab-front"], ["cars", "tab-cars"], ["home", "tab-house"], ["history", "tab-learning"]];
    if (!list.some(([tab]) => tab === this.appTab)) this.appTab = list[0][0];
    for (const [tab, key] of list) {
      const on = this.appTab === tab;
      const b = h("button", { type: "button", role: "radio", "aria-checked": String(on), tabindex: on ? "0" : "-1", "data-tab": tab }, this.t(key));
      b.addEventListener("click", () => {
        this.appTab = tab;
        tabs.querySelectorAll("button").forEach((x) => { x.setAttribute("aria-checked", String(x === b)); x.tabIndex = x === b ? 0 : -1; });
        this.sendApp();
      });
      tabs.append(b);
    }
    this.radioKeys(tabs, "button");
    this.el.appCtl.replaceChildren(modes, tabs);
  }

  phoneClock() {
    return this.clock(wall(this.result?.app?.now) ?? 16 * 60);
  }

  scalePhone() {
    const screen = this.el.phone?.querySelector(".lab-phone-screen");
    if (!screen) return;
    const k = screen.clientWidth / 390;
    if (k > 0) screen.style.setProperty("--k", k.toFixed(4));
  }

  sendApp() {
    const state = this.result?.app;
    if (!state || !this.frame?.contentWindow || !this.appReady) return;
    if (this.el.phoneClock) this.el.phoneClock.textContent = this.phoneClock();
    const target = new URL(this.frame.src, location.href).origin;
    const insight = this.result?.app_insight || null;
    const dark = this.theme !== "light";
    this.el.phone?.setAttribute("data-theme", dark ? "dark" : "light");
    this.frame.contentWindow.postMessage({ type: "evp-lab-state", state, insight, lang: this.lang, mode: this.appMode, tab: this.appTab, dark }, target);
  }
}

export default mountLab;
