/* A stand-in for the Lab's engine (scripts/site/lab/engine/engine.js), for development and the tests only.
   It is used when the page's address has `?mock`, or when a test asks for it. Its numbers are made up by a small
   greedy planner here, not by EV Planner's planning code: every Result says so in its notes, and the Lab shows a
   "mock" badge. The real engine runs rules.py, planner.py, supply.py and weekplan.py in Pyodide. */

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export const MOCK_CARS = [
  { id: "skoda-elroq-85", name: "Škoda Elroq 85", capacity_kwh: 77, max_ac_kw: 11, phases: 3, kwh_per_km: 0.17 },
  { id: "skoda-enyaq-85", name: "Škoda Enyaq 85", capacity_kwh: 77, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "skoda-epiq", name: "Škoda Epiq", capacity_kwh: 55, max_ac_kw: 11, phases: 3, kwh_per_km: 0.15 },
  { id: "tesla-model-y-lr", name: "Tesla Model Y Long Range", capacity_kwh: 75, max_ac_kw: 11, phases: 3, kwh_per_km: 0.16 },
  { id: "tesla-model-3-rwd", name: "Tesla Model 3 RWD", capacity_kwh: 57.5, max_ac_kw: 11, phases: 3, kwh_per_km: 0.14 },
  { id: "vw-id4-pro", name: "Volkswagen ID.4 Pro", capacity_kwh: 77, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "vw-id3-pro", name: "Volkswagen ID.3 Pro", capacity_kwh: 58, max_ac_kw: 11, phases: 3, kwh_per_km: 0.16 },
  { id: "kia-ev6-lr", name: "Kia EV6 Long Range", capacity_kwh: 77.4, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "hyundai-ioniq5-lr", name: "Hyundai Ioniq 5 Long Range", capacity_kwh: 77.4, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "renault-zoe-r135", name: "Renault Zoe R135", capacity_kwh: 52, max_ac_kw: 22, phases: 3, kwh_per_km: 0.16 },
  { id: "renault-5", name: "Renault 5 E-Tech 52 kWh", capacity_kwh: 52, max_ac_kw: 11, phases: 3, kwh_per_km: 0.15 },
  { id: "polestar-2-lr", name: "Polestar 2 Long Range", capacity_kwh: 78, max_ac_kw: 11, phases: 3, kwh_per_km: 0.19 },
  { id: "volvo-ex30", name: "Volvo EX30 Extended", capacity_kwh: 64, max_ac_kw: 11, phases: 3, kwh_per_km: 0.17 },
  { id: "mg4-standard", name: "MG4 Standard", capacity_kwh: 51, max_ac_kw: 6.6, phases: 1, kwh_per_km: 0.16 },
  { id: "nissan-leaf-40", name: "Nissan Leaf 40 kWh", capacity_kwh: 39, max_ac_kw: 6.6, phases: 1, kwh_per_km: 0.17 },
  { id: "peugeot-e208", name: "Peugeot e-208", capacity_kwh: 48, max_ac_kw: 7.4, phases: 1, kwh_per_km: 0.15 },
  { id: "bmw-ix1", name: "BMW iX1 xDrive30", capacity_kwh: 64.7, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "mercedes-eqa-250", name: "Mercedes EQA 250", capacity_kwh: 66.5, max_ac_kw: 11, phases: 3, kwh_per_km: 0.18 },
  { id: "ford-mach-e-er", name: "Ford Mustang Mach-E Extended", capacity_kwh: 88, max_ac_kw: 11, phases: 3, kwh_per_km: 0.2 },
].map((c) => ({ ...c, note: "" }));

export const MOCK_CHARGERS = [
  { id: "zaptec-go", name: "Zaptec Go 2", max_kw: 22, phases: 3, current_control: true, note: "" },
  { id: "easee-one", name: "Easee One", max_kw: 22, phases: 3, current_control: true, note: "" },
  { id: "wallbox-pulsar-plus", name: "Wallbox Pulsar Plus", max_kw: 11, phases: 3, current_control: true, note: "" },
  { id: "tesla-wall-connector", name: "Tesla Wall Connector", max_kw: 11, phases: 3, current_control: true, note: "" },
  { id: "ocpp-generic", name: "OCPP-lader", max_kw: 11, phases: 3, current_control: true, note: "" },
  { id: "switch-only", name: "Lader med kun tænd/sluk", max_kw: 11, phases: 3, current_control: false, note: "" },
  { id: "schuko", name: "Stikkontakt (granny)", max_kw: 2.3, phases: 1, current_control: false, note: "" },
];

const car = (id) => MOCK_CARS.find((c) => c.id === id);
const charger = (id) => MOCK_CHARGERS.find((c) => c.id === id);
const carIn = (key, name, model, extra) => {
  const m = car(model);
  return { id: key, name, model, capacity_kwh: m.capacity_kwh, max_ac_kw: m.max_ac_kw, phases: m.phases, ...extra };
};
const chargerIn = (key, name, model) => {
  const m = charger(model);
  return { id: key, name, model, max_kw: m.max_kw, phases: m.phases, current_control: m.current_control };
};
const week = (a, b, c, d, e, f, g) => ({ mon: a, tue: b, wed: c, thu: d, fri: e, sat: f, sun: g });

export const MOCK_PRESETS = [
  {
    id: "two-cars-one-fuse",
    title_da: "To biler, én sikring",
    title_en: "Two cars, one fuse",
    blurb_da: "To Škodaer på 25 A med måler og vagt.",
    blurb_en: "Two Škodas on 25 A with a meter and the guard.",
    scenario: {
      start: "2026-01-12T16:00:00+01:00", insight: true, prices: "winter-dk1",
      house: { base_a: 3, evening_a: 9, heat_pump: true },
      supply: { fuse_a: 25, phases: 3, meter: true, guard: true },
      chargers: [chargerIn("c1", "Carport", "zaptec-go"), chargerIn("c2", "Indkørsel", "zaptec-go")],
      cars: [
        carIn("a", "Elroq", "skoda-elroq-85", { soc: 38, target: 80, departure: "07:00", charger: "c1", week: week(60, 60, 60, 60, 120, 30, 200) }),
        carIn("b", "Epiq", "skoda-epiq", { soc: 24, target: 80, departure: "06:00", charger: "c2", week: week(80, 80, 80, 80, 80, 10, 10) }),
      ],
    },
  },
  {
    id: "one-car-no-meter",
    title_da: "Én bil uden måler",
    title_en: "One car, no meter",
    blurb_da: "En Tesla på 20 A uden måler i huset.",
    blurb_en: "A Tesla on 20 A without a house meter.",
    scenario: {
      start: "2026-01-12T16:00:00+01:00", insight: false, prices: "winter-dk1",
      house: { base_a: 3, evening_a: 8, heat_pump: false },
      supply: { fuse_a: 20, phases: 3, meter: false, guard: false },
      chargers: [chargerIn("c1", "Garage", "easee-one")],
      cars: [carIn("a", "Model Y", "tesla-model-y-lr", { soc: 30, target: 80, departure: "07:30", charger: "c1", week: week(45, 45, 45, 45, 45, 120, 20) })],
    },
  },
  {
    id: "three-cars-two-chargers",
    title_da: "Tre biler, to ladere",
    title_en: "Three cars, two chargers",
    blurb_da: "Tre biler deler to ladere og én 25 A-sikring.",
    blurb_en: "Three cars share two chargers and one 25 A fuse.",
    scenario: {
      start: "2026-01-12T16:00:00+01:00", insight: true, prices: "spiky",
      house: { base_a: 4, evening_a: 10, heat_pump: true },
      supply: { fuse_a: 25, phases: 3, meter: true, guard: true },
      chargers: [chargerIn("c1", "Carport", "easee-one"), chargerIn("c2", "Garage", "wallbox-pulsar-plus")],
      cars: [
        carIn("a", "ID.4", "vw-id4-pro", { soc: 35, target: 80, departure: "07:00", charger: "c1", week: week(70, 70, 70, 70, 70, 40, 40) }),
        carIn("b", "Zoe", "renault-zoe-r135", { soc: 50, target: 90, departure: "08:00", charger: "c2", week: week(30, 30, 30, 30, 30, 0, 160) }),
        carIn("c", "EX30", "volvo-ex30", { soc: 22, target: 80, departure: "06:30", charger: "c2", week: week(50, 50, 50, 50, 50, 20, 20) }),
      ],
    },
  },
  {
    id: "spring-sun",
    title_da: "Forår med lave priser",
    title_en: "Spring, low prices",
    blurb_da: "Én bil, lange ture i weekenden.",
    blurb_en: "One car, long trips at the weekend.",
    scenario: {
      start: "2026-04-13T16:00:00+02:00", insight: true, prices: "spring-dk2",
      house: { base_a: 2, evening_a: 7, heat_pump: false },
      supply: { fuse_a: 25, phases: 3, meter: true, guard: true },
      chargers: [chargerIn("c1", "Carport", "tesla-wall-connector")],
      cars: [carIn("a", "Kia", "kia-ev6-lr", { soc: 55, target: 80, departure: "07:15", charger: "c1", week: week(40, 40, 40, 40, 40, 250, 250) })],
    },
  },
];

/* ---------- prices: DKK/kWh per hour of day, with a little difference between days ---------- */
const PROFILES = {
  "winter-dk1": [0.92, 0.84, 0.79, 0.77, 0.81, 0.98, 1.42, 1.96, 2.08, 1.86, 1.71, 1.64, 1.58, 1.61, 1.72, 1.94, 2.38, 3.12, 3.36, 3.02, 2.41, 1.84, 1.38, 1.08],
  "spring-dk2": [0.72, 0.66, 0.62, 0.61, 0.64, 0.74, 1.02, 1.31, 1.18, 0.86, 0.52, 0.31, 0.24, 0.22, 0.38, 0.74, 1.18, 1.72, 1.94, 1.76, 1.42, 1.12, 0.94, 0.81],
  flat: Array(24).fill(1.65),
  spiky: [0.34, 0.12, 0.08, 0.06, 0.18, 0.62, 1.98, 3.12, 2.84, 2.02, 1.44, 1.32, 1.28, 1.36, 1.72, 2.56, 3.84, 4.62, 4.88, 3.96, 2.64, 1.48, 0.98, 0.61],
};
const DAY_SHIFT = [1.0, 0.94, 1.06, 0.88, 1.12, 0.72, 0.8, 0.98];

const hhmm = (s) => {
  const [h, m] = String(s || "07:00").split(":").map(Number);
  return h * 60 + (m || 0);
};
const pad = (n) => String(n).padStart(2, "0");
/* A local ISO time with the scenario's own offset. */
function iso(base, offsetMin, minutes) {
  const t = new Date(base.getTime() + minutes * 60000);
  const local = new Date(t.getTime() + offsetMin * 60000);
  const sign = offsetMin >= 0 ? "+" : "-";
  const off = Math.abs(offsetMin);
  return `${local.getUTCFullYear()}-${pad(local.getUTCMonth() + 1)}-${pad(local.getUTCDate())}T${pad(local.getUTCHours())}:${pad(local.getUTCMinutes())}:00${sign}${pad(Math.floor(off / 60))}:${pad(off % 60)}`;
}
const round = (v, d = 2) => Math.round(v * 10 ** d) / 10 ** d;

function priceAt(scenario, day, minuteOfDay) {
  if (Array.isArray(scenario.prices)) {
    const i = Math.floor((day * 1440 + minuteOfDay - 16 * 60) / 15);
    return scenario.prices[Math.max(0, Math.min(scenario.prices.length - 1, i))] ?? 1.5;
  }
  const p = PROFILES[scenario.prices] || PROFILES["winter-dk1"];
  const h = Math.floor(minuteOfDay / 60) % 24;
  const q = (minuteOfDay % 60) / 60;
  const v = p[h] * (1 - q) + p[(h + 1) % 24] * q;
  return round(v * DAY_SHIFT[day % DAY_SHIFT.length], 3);
}

function houseAt(scenario, minuteOfDay) {
  const h = scenario.house || {};
  const base = h.base_a ?? 3;
  const hour = minuteOfDay / 60;
  let a = base;
  if (hour >= 17 && hour < 20.5) a = h.evening_a ?? 9;
  else if (hour >= 20.5 && hour < 22) a = base + ((h.evening_a ?? 9) - base) * 0.45;
  else if (hour >= 6.5 && hour < 8.5) a = base + 2.5;
  if (h.heat_pump) a += hour < 6 || hour > 21 ? 2.6 : 1.8;
  // a little ripple so the band looks like a house, the same for every run of the same scenario
  a += Math.sin(minuteOfDay / 37) * 0.6 + Math.sin(minuteOfDay / 11) * 0.3;
  return round(Math.max(0.5, a), 1);
}

/* Amps per phase a car draws at full speed on its charger. */
function carAmps(c, ch) {
  const kw = Math.min(c.max_ac_kw || 11, ch ? ch.max_kw : 2.3);
  const phases = Math.min(c.phases || 3, ch ? ch.phases : 1);
  return { amps: Math.min(32, Math.round((kw * 1000) / (230 * phases))), phases };
}

/* Tonight: every car to its target by its departure, the cheapest quarters first, under the fuse. */
function planNight(scenario, needs) {
  const start = new Date(scenario.start);
  const offset = -start.getTimezoneOffset();
  const startMin = 16 * 60;
  const N = 72;
  const supply = scenario.supply || {};
  const fuse = supply.fuse_a || 25;
  const slots = [];
  for (let i = 0; i < N; i++) {
    const m = startMin + i * 15;
    const day = Math.floor(m / 1440);
    slots.push({ t: iso(start, offset, i * 15), price: priceAt(scenario, day, m % 1440), house_a: houseAt(scenario, m % 1440), cars: {} });
  }
  // Without a meter the house's expected peak is held back all night.
  const housePeak = Math.max(...slots.map((s) => s.house_a));
  const roomAt = (i) => fuse - (supply.meter ? slots[i].house_a + 1 : housePeak + 1);
  const used = Array(N).fill(0);
  const chargerBusy = {};
  const tonight = {};
  const cars = [...(scenario.cars || [])].sort((a, b) => hhmm(a.departure) - hhmm(b.departure));
  for (const c of cars) {
    for (const s of slots) s.cars[c.id] = 0;
    const ch = (scenario.chargers || []).find((x) => x.id === c.charger);
    const need = needs[c.id];
    if (!ch) {
      tonight[c.id] = { start: null, end: null, kwh: 0, cost: 0, end_soc: c.soc, ready: false, reason_da: "Ikke sat til en lader.", reason_en: "Not on a charger." };
      continue;
    }
    const { amps, phases } = carAmps(c, ch);
    const depIdx = Math.min(N, Math.max(1, Math.round((24 * 60 + hhmm(c.departure) - startMin) / 15)));
    const busy = (chargerBusy[ch.id] ||= Array(N).fill(false));
    const order = [...Array(depIdx).keys()].sort((a, b) => slots[a].price - slots[b].price || a - b);
    let left = need;
    let kwh = 0;
    let cost = 0;
    for (const i of order) {
      if (left <= 0.01) break;
      if (busy[i]) continue;
      const room = Math.floor(roomAt(i) - used[i]);
      const a = ch.current_control ? Math.min(amps, room) : room >= amps ? amps : 0;
      if (a < 6) continue;
      const e = Math.min(left, (a * 230 * phases) / 1000 / 4);
      const aUsed = ch.current_control ? Math.max(6, Math.ceil((e * 4 * 1000) / (230 * phases))) : a;
      slots[i].cars[c.id] = aUsed;
      used[i] += aUsed;
      busy[i] = true;
      left -= e;
      kwh += e;
      cost += e * slots[i].price;
    }
    const on = slots.map((s, i) => (s.cars[c.id] > 0 ? i : -1)).filter((i) => i >= 0);
    const endSoc = Math.min(100, Math.round(c.soc + (kwh / (c.capacity_kwh || 60)) * 100));
    const ready = left <= 0.05;
    tonight[c.id] = {
      start: on.length ? slots[on[0]].t : null,
      end: on.length ? iso(start, offset, (on[on.length - 1] + 1) * 15) : null,
      kwh: round(kwh, 1),
      cost: round(cost, 2),
      end_soc: endSoc,
      ready,
      reason_da: !need ? "Har nok i forvejen." : ready ? "De billigste kvarter før afgang, under sikringen." : "Der er ikke plads under sikringen nok kvarter før afgang.",
      reason_en: !need ? "Has enough already." : ready ? "The cheapest quarters before departure, under the fuse." : "There is not room under the fuse for enough quarters before departure.",
    };
  }
  const peak = Math.max(...slots.map((s, i) => s.house_a + used[i]));
  return { slots, tonight, peak_a: round(peak, 1), fuse };
}

/* The week: without Insight each car is filled to its target every night; with it, the energy for each day is bought
   on the cheapest night before it that has room in the battery (a crude picture of weekplan.py). */
function planWeek(scenario) {
  const start = new Date(scenario.start);
  const offset = -start.getTimezoneOffset();
  const dow = (start.getDay() + 6) % 7; // 0 = Monday
  const nightPrice = (d, quarters) => {
    const ps = [];
    for (let m = 22 * 60; m < 31 * 60; m += 15) ps.push(priceAt(scenario, d + Math.floor(m / 1440), m % 1440));
    ps.sort((a, b) => a - b);
    const take = ps.slice(0, Math.max(1, Math.min(ps.length, quarters)));
    return take.reduce((s, p) => s + p, 0) / take.length;
  };
  const plans = { without: { days: [], cost: 0 }, with: { days: [], cost: 0 } };
  for (let d = 0; d < 7; d++) {
    const date = iso(start, offset, d * 1440).slice(0, 10);
    plans.without.days.push({ date, cars: {} });
    plans.with.days.push({ date, cars: {} });
  }
  for (const c of scenario.cars || []) {
    const model = car(c.model) || { kwh_per_km: 0.17 };
    const cap = c.capacity_kwh || 60;
    const ch = (scenario.chargers || []).find((x) => x.id === c.charger);
    const kw = ch ? Math.min(c.max_ac_kw || 11, ch.max_kw) : 0;
    const use = Array.from({ length: 7 }, (_, d) => (c.week?.[DAYS[(dow + d + 1) % 7]] ?? 0) * model.kwh_per_km);
    const charges = (d, kwh) => {
      if (!kwh || !kw) return [];
      const hours = kwh / kw;
      const from = d * 1440 + 24 * 60 + 60; // 01:00
      return [[iso(start, offset, from), iso(start, offset, from + Math.round((hours * 60) / 15) * 15)]];
    };
    // Without: the night before each day, refill what the day uses (first night: up to the target).
    let firstNeed = Math.max(0, ((c.target - c.soc) / 100) * cap);
    for (let d = 0; d < 7; d++) {
      const kwh = ch ? (d === 0 ? firstNeed : use[d - 1]) : 0;
      const price = nightPrice(d, Math.ceil(((kwh / Math.max(kw, 1)) * 60) / 15));
      plans.without.days[d].cars[c.id] = { kwh: round(kwh, 1), cost: round(kwh * price, 2), charges: charges(d, kwh) };
      plans.without.cost += kwh * price;
    }
    // With: what each day uses, on the cheapest night before it that has room.
    const buy = Array(7).fill(0);
    if (ch) {
      buy[0] += Math.max(0, ((Math.min(c.target, 60) - c.soc) / 100) * cap);
      const room = cap * 0.7;
      for (let d = 0; d < 7; d++) {
        let need = d === 0 ? Math.max(0, firstNeed - buy[0]) * 0.5 : use[d - 1];
        const nights = [...Array(d + 1).keys()].sort((a, b) => nightPrice(a, 8) - nightPrice(b, 8));
        for (const n of nights) {
          if (need <= 0) break;
          const take = Math.min(need, room - buy[n]);
          if (take > 0) { buy[n] += take; need -= take; }
        }
        if (need > 0) buy[d] += need;
      }
    }
    for (let d = 0; d < 7; d++) {
      const kwh = buy[d];
      const price = nightPrice(d, Math.ceil(((kwh / Math.max(kw, 1)) * 60) / 15));
      plans.with.days[d].cars[c.id] = { kwh: round(kwh, 1), cost: round(kwh * price, 2), charges: charges(d, kwh) };
      plans.with.cost += kwh * price;
    }
    firstNeed = 0;
  }
  plans.without.cost = round(plans.without.cost, 2);
  plans.with.cost = round(plans.with.cost, 2);
  return plans;
}

let appBase = null;
async function appState(scenario, tonight) {
  if (!appBase) {
    try {
      appBase = await (await fetch(new URL("./mock-app.json", import.meta.url))).json();
    } catch {
      appBase = null;
    }
  }
  if (!appBase) return null;
  const state = JSON.parse(JSON.stringify(appBase));
  const proto = state.vehicles;
  state.vehicles = (scenario.cars || []).map((c, i) => {
    const v = JSON.parse(JSON.stringify(proto[i % proto.length]));
    const ch = (scenario.chargers || []).find((x) => x.id === c.charger);
    v.id = `car_${c.id}`;
    v.name = c.name;
    v.soc = c.soc;
    v.target = c.target;
    v.capacity = c.capacity_kwh;
    v.charger = ch ? { id: `ch_${ch.id}`, name: ch.name } : null;
    v.connected = !!ch;
    if (v.plan && tonight[c.id]) {
      v.plan.cost = tonight[c.id].cost;
      v.plan.energy = tonight[c.id].kwh;
      v.plan.end_soc = tonight[c.id].end_soc;
    }
    return v;
  });
  state.chargers = (scenario.chargers || []).map((ch, i) => {
    const x = JSON.parse(JSON.stringify(appBase.chargers[i % appBase.chargers.length]));
    x.id = `ch_${ch.id}`;
    x.name = ch.name;
    x.power = ch.max_kw;
    const holder = (scenario.cars || []).find((c) => c.charger === ch.id);
    x.holder = holder ? holder.name : null;
    x.connected = !!holder;
    return x;
  });
  if (state.supply) {
    state.supply.limit = scenario.supply?.fuse_a ?? 25;
    state.supply.meter = !!scenario.supply?.meter;
    state.supply.guard = !!scenario.supply?.guard;
    state.supply.cars = {};
    state.supply.cars_now = {};
  }
  return state;
}

export async function run(scenario) {
  const start = new Date(scenario.start);
  if (Number.isNaN(start.getTime())) return { error: "bad_scenario" };
  const needs = {};
  for (const c of scenario.cars || []) needs[c.id] = Math.max(0, ((c.target - c.soc) / 100) * (c.capacity_kwh || 60));
  const night = planNight(scenario, needs);
  const week = planWeek(scenario);
  const notes = [{ da: "Mock: tallene er lavet af en lille testmodel, ikke af EV Planner.", en: "Mock: the numbers come from a small test model, not from EV Planner." }];
  if (!scenario.supply?.meter) notes.push({ da: "Uden måler holdes husets forventede top fri hele natten.", en: "Without a meter, the house's expected peak is kept free all night." });
  if (night.peak_a > night.fuse) notes.push({ da: "Natten går over sikringen.", en: "The night goes over the fuse." });
  const app = await appState(scenario, night.tonight);
  return { fuse_a: night.fuse, slots: night.slots, tonight: night.tonight, week, peak_a: night.peak_a, notes, app, mock: true };
}

/* The engine's shape (see site-contract.md). `mode: "presets"` acts as the offline engine does. */
export async function createMockEngine({ mode = "live", delay = 120 } = {}) {
  const presets = MOCK_PRESETS.map((p) => JSON.parse(JSON.stringify(p)));
  return {
    mode,
    mock: true,
    cars: MOCK_CARS,
    chargers: MOCK_CHARGERS,
    presets,
    async run(scenario) {
      await new Promise((r) => setTimeout(r, delay));
      if (mode === "presets") {
        const same = presets.find((p) => JSON.stringify(p.scenario) === JSON.stringify(scenario));
        if (!same) return { error: "offline" };
      }
      return run(scenario);
    },
  };
}
