/* A stand-in for the Lab's engine (Engine API v2, see site-contract-v2.md), for the development page (dev.html ?mock)
   and the tests only. The public page never loads it.

   Its plans are made up by a small greedy planner here, NOT by EV Planner's planning code, and every Result says so
   in its notes ("Testtal"). The real engine looks up answers that EV Planner's own code worked out beforehand.

     const engine = await createMockEngine();
     engine.cars, engine.chargers, engine.choices
     engine.snap(setup)          // -> {key, notes:[{da,en}]}
     await engine.result(key)    // -> Result (slots, tonight, week.without / week.with, notes, app)
*/

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

/* A catalogue with variants, roughly right; the numbers only steer the stand-in. */
const car = (id, brand, model, variant, capacity_kwh, max_ac_kw, kwh_per_100km, phases = 3) => ({
  id, brand, model, variant, name: [brand, model, variant].filter(Boolean).join(" "), capacity_kwh, max_ac_kw, phases, kwh_per_100km,
});
export const MOCK_CARS = [
  car("tesla-model-3-standard", "Tesla", "Model 3", "Standard", 57.5, 11, 14),
  car("tesla-model-3-lr", "Tesla", "Model 3", "Long Range", 75, 11, 14.5),
  car("tesla-model-3-performance", "Tesla", "Model 3", "Performance", 79, 11, 16),
  car("tesla-model-y-standard", "Tesla", "Model Y", "Standard", 57.5, 11, 15.5),
  car("tesla-model-y-lr", "Tesla", "Model Y", "Long Range", 75, 11, 16.5),
  car("skoda-enyaq-60", "Škoda", "Enyaq", "60", 59, 11, 17),
  car("skoda-enyaq-85", "Škoda", "Enyaq", "85", 77, 11, 17.5),
  car("skoda-elroq-50", "Škoda", "Elroq", "50", 52, 11, 16),
  car("skoda-elroq-85", "Škoda", "Elroq", "85", 77, 11, 16.5),
  car("vw-id3-pure", "Volkswagen", "ID.3", "Pure", 52, 11, 15),
  car("vw-id3-pro", "Volkswagen", "ID.3", "Pro", 59, 11, 15.5),
  car("vw-id3-pro-s", "Volkswagen", "ID.3", "Pro S", 77, 11, 15.5),
  car("vw-id4-pure", "Volkswagen", "ID.4", "Pure", 52, 11, 17),
  car("vw-id4-pro", "Volkswagen", "ID.4", "Pro", 77, 11, 18),
  car("vw-id7-pro", "Volkswagen", "ID.7", "Pro", 77, 11, 16),
  car("vw-id7-pro-s", "Volkswagen", "ID.7", "Pro S", 86, 11, 16.5),
  car("kia-ev3-standard", "Kia", "EV3", "Standard", 58.3, 11, 15.5),
  car("kia-ev3-lr", "Kia", "EV3", "Long Range", 81.4, 11, 16),
  car("kia-ev6-lr", "Kia", "EV6", "Long Range", 84, 11, 17.5),
  car("kia-niro-ev", "Kia", "Niro EV", "", 64.8, 11, 16),
  car("hyundai-ioniq5-63", "Hyundai", "Ioniq 5", "63 kWh", 63, 11, 17),
  car("hyundai-ioniq5-84", "Hyundai", "Ioniq 5", "84 kWh", 84, 11, 17.5),
  car("hyundai-ioniq6-77", "Hyundai", "Ioniq 6", "77 kWh", 77.4, 11, 15),
  car("hyundai-kona-48", "Hyundai", "Kona Electric", "48 kWh", 48.4, 11, 15),
  car("hyundai-kona-65", "Hyundai", "Kona Electric", "65 kWh", 65.4, 11, 15.5),
  car("volvo-ex30-single", "Volvo", "EX30", "Single Motor", 51, 11, 16),
  car("volvo-ex30-extended", "Volvo", "EX30", "Extended Range", 64, 11, 16.5),
  car("volvo-ex40", "Volvo", "EX40", "", 79, 11, 18),
  car("polestar-2-standard", "Polestar", "2", "Standard Range", 67, 11, 17),
  car("polestar-2-lr", "Polestar", "2", "Long Range", 79, 11, 17.5),
  car("mg4-standard", "MG", "MG4", "Standard", 51, 6.6, 16, 1),
  car("mg4-lr", "MG", "MG4", "Long Range", 64, 11, 16.5),
  car("byd-atto3", "BYD", "Atto 3", "", 60.5, 11, 17),
  car("byd-dolphin", "BYD", "Dolphin", "", 60.4, 11, 15.5),
  car("renault-5-40", "Renault", "5 E-Tech", "40 kWh", 40, 11, 14.5),
  car("renault-5-52", "Renault", "5 E-Tech", "52 kWh", 52, 11, 15),
  car("renault-zoe-r135", "Renault", "Zoe", "R135", 52, 22, 16),
  car("peugeot-e208", "Peugeot", "e-208", "", 48.1, 7.4, 15, 1),
  car("mercedes-eqa-250", "Mercedes", "EQA", "250+", 70.5, 11, 17),
  car("audi-q4-45", "Audi", "Q4 e-tron", "45", 77, 11, 18),
  car("cupra-born-58", "Cupra", "Born", "58 kWh", 59, 11, 15.5),
  car("cupra-born-77", "Cupra", "Born", "77 kWh", 77, 11, 16),
  car("bmw-ix1", "BMW", "iX1", "eDrive20", 64.7, 11, 16.5),
  car("bmw-i4", "BMW", "i4", "eDrive40", 81, 11, 16.5),
  car("ford-explorer-ext", "Ford", "Explorer", "Extended Range", 77, 11, 17),
  car("nissan-leaf-40", "Nissan", "Leaf", "40 kWh", 39, 6.6, 17, 1),
  car("nissan-leaf-62", "Nissan", "Leaf", "e+ 62 kWh", 59, 6.6, 17.5, 1),
  car("fiat-500e", "Fiat", "500e", "42 kWh", 42, 11, 14.5),
];

const charger = (id, brand, name, max_kw, phases, current_control, note = "") => ({ id, brand, name, max_kw, phases, current_control, note });
export const MOCK_CHARGERS = [
  charger("zaptec_go", "Zaptec", "Zaptec Go", 22, 3, true),
  charger("zaptec_go_2", "Zaptec", "Zaptec Go 2", 22, 3, true),
  charger("zaptec_pro", "Zaptec", "Zaptec Pro", 22, 3, true),
  charger("easee_home", "Easee", "Easee Home", 22, 3, true),
  charger("easee_charge", "Easee", "Easee Charge Lite", 22, 3, true),
  charger("wallbox_pulsar_plus", "Wallbox", "Wallbox Pulsar Plus", 22, 3, true),
  charger("wallbox_pulsar_max", "Wallbox", "Wallbox Pulsar Max", 22, 3, true),
  charger("tesla_wall_connector", "Tesla", "Tesla Wall Connector (Gen 3)", 11, 3, false),
  charger("ctek_chargestorm", "CTEK", "CTEK Chargestorm Connected 3", 22, 3, true),
  charger("defa_power", "DEFA", "DEFA Power", 22, 3, true),
  charger("go_e_gemini", "go-e", "go-e Charger Gemini", 22, 3, true),
  charger("clever", "Clever", "Clever-boks", 11, 3, false),
  charger("monta", "Monta", "Lader via Monta", 22, 3, false),
  charger("portable", "", "Mobil lader (11 kW)", 11, 3, false),
  charger("schuko", "", "Almindelig stikkontakt", 2.3, 1, false),
];

export const MOCK_CHOICES = {
  cars: [1, 2, 3],
  chargers: [1, 2],
  fuse_a: [16, 20, 25, 35],
  meter: [false, true],
  driving: ["little", "normal", "much"],
  soc: ["low", "half", "high"],
  battery: ["small", "medium", "large"],
  power: ["3.7", "7.4", "11"],
};

const BATTERY = { small: 45, medium: 64, large: 80 };
const SOC = { low: 20, half: 50, high: 80 };
// km a day, Monday first: a little on weekdays, a longer trip at the weekend
const DRIVING = {
  little: [15, 15, 15, 15, 20, 30, 10],
  normal: [45, 45, 45, 45, 55, 70, 30],
  much: [90, 90, 90, 90, 110, 150, 60],
};
const nearest = (list, v) => list.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a));
const avg = (xs) => xs.reduce((s, x) => s + x, 0) / Math.max(1, xs.length);

/* ------------------------------------------------------------------ snap */
export function snap(setup = {}) {
  const C = MOCK_CHOICES;
  const cars = (setup.cars?.length ? setup.cars : [{}]).slice(0, Math.max(...C.cars));
  const chargers = (setup.chargers?.length ? setup.chargers : [{}]).slice(0, Math.max(...C.chargers));
  const spec = (c) => ({ ...(MOCK_CARS.find((m) => m.id === c.model) || {}), ...Object.fromEntries(Object.entries(c).filter(([, v]) => v !== null && v !== undefined)) });
  const carSpecs = cars.map(spec);
  const chSpecs = chargers.map((c) => ({ ...(MOCK_CHARGERS.find((m) => m.id === c.model) || {}), ...c }));
  const cap = avg(carSpecs.map((c) => c.capacity_kwh || 64));
  const battery = cap < 54 ? "small" : cap < 72 ? "medium" : "large";
  const kw = avg(carSpecs.map((c, i) => Math.min(c.max_ac_kw || 11, chSpecs[i % chSpecs.length]?.max_kw || 11, 11)));
  const power = String(nearest([3.7, 7.4, 11], kw));
  const fuse = nearest(C.fuse_a, +setup.fuse_a || 25);
  let driving = C.driving.includes(setup.driving) ? setup.driving : "normal";
  const notes = [];
  if (setup.week && typeof setup.week === "object") {
    const km = avg(DAYS.map((d) => +setup.week[d] || 0));
    driving = Object.entries(DRIVING).reduce((a, [k, v]) => (Math.abs(avg(v) - km) < Math.abs(avg(DRIVING[a]) - km) ? k : a), "normal");
    notes.push({ da: `Jeres uge er regnet som ${{ little: "lidt", normal: "normal", much: "meget" }[driving]} kørsel (ca. ${Math.round(avg(DRIVING[driving]))} km om dagen).`, en: `Your week is counted as ${{ little: "little", normal: "normal", much: "a lot of" }[driving]} driving (about ${Math.round(avg(DRIVING[driving]))} km a day).` });
  }
  const soc = C.soc.includes(setup.soc) ? setup.soc : "half";
  const meter = !!setup.meter;
  notes.unshift({
    da: `Vi har regnet med ${cars.length > 1 ? "biler" : "en bil"} på ca. ${BATTERY[battery]} kWh, der lader med ${power.replace(".", ",")} kW.`,
    en: `We counted on ${cars.length > 1 ? "cars" : "a car"} of about ${BATTERY[battery]} kWh, charging at ${power} kW.`,
  });
  if (fuse !== +setup.fuse_a && setup.fuse_a) notes.push({ da: `Hovedsikringen er regnet som ${fuse} A.`, en: `The main fuse is counted as ${fuse} A.` });
  const key = [`n${cars.length}`, `c${chargers.length}`, `f${fuse}`, `m${meter ? 1 : 0}`, `d${driving}`, `s${soc}`, `b${battery}`, `p${power}`].join("-");
  return { key, notes };
}

function parseKey(key) {
  const m = /^n(\d)-c(\d)-f(\d+)-m([01])-d(\w+)-s(\w+)-b(\w+)-p([\d.]+)$/.exec(String(key));
  if (!m) return null;
  return { cars: +m[1], chargers: +m[2], fuse: +m[3], meter: m[4] === "1", driving: m[5], soc: m[6], battery: m[7], power: +m[8] };
}

/* ------------------------------------------------------------------ the stand-in planner */
const PRICES = [0.92, 0.84, 0.79, 0.77, 0.81, 0.98, 1.42, 1.96, 2.08, 1.86, 1.71, 1.64, 1.58, 1.61, 1.72, 1.94, 2.38, 3.12, 3.36, 3.02, 2.41, 1.84, 1.38, 1.08];
const DAY_SHIFT = [1.0, 1.12, 0.74, 1.08, 0.82, 1.18, 0.66, 0.9];
const round = (v, d = 2) => Math.round(v * 10 ** d) / 10 ** d;
const pad = (n) => String(n).padStart(2, "0");
const START = Date.UTC(2026, 0, 12, 15, 0); // Monday 12 January 2026, 16:00 in Denmark
const iso = (min) => {
  const t = new Date(START + min * 60000 + 3600000);
  return `${t.getUTCFullYear()}-${pad(t.getUTCMonth() + 1)}-${pad(t.getUTCDate())}T${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}:00+01:00`;
};
/* minutes from the start (Monday 16:00) */
const priceAt = (min) => {
  const abs = 16 * 60 + min;
  const day = Math.floor(abs / 1440);
  const m = abs % 1440;
  const h = Math.floor(m / 60);
  const q = (m % 60) / 60;
  return round((PRICES[h] * (1 - q) + PRICES[(h + 1) % 24] * q) * DAY_SHIFT[day % DAY_SHIFT.length], 3);
};
const houseAt = (min, g) => {
  const hour = ((16 * 60 + min) % 1440) / 60;
  let a = 3;
  if (hour >= 17 && hour < 20.5) a = 9;
  else if (hour >= 20.5 && hour < 22) a = 6;
  else if (hour >= 6.5 && hour < 8.5) a = 5.5;
  a += Math.sin(min / 37) * 0.6 + Math.sin(min / 11) * 0.3 + (g.cars > 2 ? 1 : 0);
  return round(Math.max(0.5, a), 1);
};

function plan(g) {
  const cap = BATTERY[g.battery] || 64;
  const kw = g.power;
  const phases = kw > 7.4 ? 3 : 1;
  const amps = Math.min(16, Math.round((kw * 1000) / (230 * phases)));
  const deps = [7 * 60, 6 * 60 + 30, 8 * 60];
  const ids = ["a", "b", "c"].slice(0, g.cars);
  const soc = SOC[g.soc] ?? 50;
  const target = 80;

  /* tonight: 16:00 -> 10:00, 72 quarters */
  const N = 72;
  const slots = Array.from({ length: N }, (_, i) => ({ t: iso(i * 15), price: priceAt(i * 15), house_a: houseAt(i * 15, g), cars: Object.fromEntries(ids.map((id) => [id, 0])) }));
  const housePeak = Math.max(...slots.map((s) => s.house_a));
  const room = (i) => g.fuse - (g.meter ? slots[i].house_a + 1 : housePeak + 1);
  const used = Array(N).fill(0);
  const busy = Array.from({ length: g.chargers }, () => Array(N).fill(false));
  const tonight = {};
  ids.forEach((id, k) => {
    const dep = deps[k];
    const depIdx = Math.round((24 * 60 + dep - 16 * 60) / 15);
    const need = Math.max(0, ((target - soc) / 100) * cap);
    const ch = busy[k % g.chargers];
    const order = [...Array(depIdx).keys()].sort((a, b) => slots[a].price - slots[b].price || a - b);
    let left = need;
    let kwh = 0;
    let cost = 0;
    for (const i of order) {
      if (left <= 0.01) break;
      if (ch[i]) continue;
      const a = Math.min(amps, Math.floor(room(i) - used[i]));
      if (a < 6) continue;
      const e = Math.min(left, (a * 230 * phases) / 1000 / 4);
      slots[i].cars[id] = a;
      used[i] += a;
      ch[i] = true;
      left -= e;
      kwh += e;
      cost += e * slots[i].price;
    }
    const on = slots.map((s, i) => (s.cars[id] > 0 ? i : -1)).filter((i) => i >= 0);
    tonight[id] = {
      start: on.length ? slots[on[0]].t : null,
      end: on.length ? iso((on[on.length - 1] + 1) * 15) : null,
      kwh: round(kwh, 1),
      cost: round(cost, 2),
      end_soc: Math.min(100, Math.round(soc + (kwh / cap) * 100)),
      target,
      deadline: iso(24 * 60 + dep - 16 * 60),
      ready: left <= 0.05,
      reason_da: "Testtal.",
      reason_en: "Test numbers.",
    };
  });

  /* the week: without Insight each night refills what the next day uses; with it, the cheapest nights take it */
  const night = (d) => avg([0, 1, 2, 3, 4, 5].map((h) => priceAt(d * 1440 + (8 + h) * 60)));
  const week = { without: { days: [], cost: 0, kwh: 0 }, with: { days: [], cost: 0, kwh: 0 } };
  for (let d = 0; d < 7; d++) {
    for (const p of ["without", "with"]) week[p].days.push({ date: iso(d * 1440).slice(0, 10), cars: {} });
  }
  ids.forEach((id, k) => {
    const per100 = 16.5;
    const use = DRIVING[g.driving] || DRIVING.normal;
    const daily = DAYS.map((_, d) => (use[(d + 1) % 7] * (1 - k * 0.15) * per100) / 100);
    const first = Math.max(0, ((target - soc) / 100) * cap);
    const charges = (d, kwh) => {
      if (kwh < 0.05) return [];
      const from = d * 1440 + 9 * 60; // 01:00
      return [[iso(from), iso(from + Math.ceil(((kwh / kw) * 60) / 15) * 15)]];
    };
    const put = (p, d, kwh) => {
      const price = night(d);
      week[p].days[d].cars[id] = { kwh: round(kwh, 1), cost: round(kwh * price, 2), charges: charges(d, kwh) };
      week[p].cost += kwh * price;
      week[p].kwh += kwh;
    };
    for (let d = 0; d < 7; d++) put("without", d, d === 0 ? first : daily[d - 1]);
    const buy = Array(7).fill(0);
    const total = first + daily.slice(0, 6).reduce((s, x) => s + x, 0);
    const order = [...Array(7).keys()].sort((a, b) => night(a) - night(b));
    let left = total;
    const max = cap * 0.7;
    for (const d of order) {
      const take = Math.min(left, max, kw * 8);
      buy[d] = take;
      left -= take;
      if (left <= 0) break;
    }
    for (let d = 0; d < 7; d++) put("with", d, buy[d]);
    // the battery when the car leaves each morning
    for (const p of ["without", "with"]) {
      let level = soc;
      (week[p].leaves ||= {})[id] = week[p].days.map((day, d) => {
        level = Math.min(100, level + ((day.cars[id]?.kwh || 0) / cap) * 100);
        const at = { t: iso(d * 1440 + 15 * 60 - 16 * 60 + 24 * 60 - 9 * 60), soc: round(level, 1) };
        level = Math.max(0, level - (daily[d] / cap) * 100);
        return at;
      });
    }
  });
  for (const p of ["without", "with"]) {
    week[p].avg_price = round(week[p].cost / Math.max(1, week[p].kwh), 2);
    week[p].cost = round(week[p].cost, 2);
    week[p].kwh = round(week[p].kwh, 1);
    week[p].end_soc = Object.fromEntries(ids.map((id) => [id, target]));
    week[p].short_kwh = {};
  }
  const peak = Math.max(...slots.map((s, i) => s.house_a + used[i]));
  return { slots, tonight, week, peak_a: round(peak, 1), ids, cap, soc, target };
}

let appBase = null;
async function appState(g, p) {
  if (!appBase) {
    try {
      appBase = await (await fetch(new URL("./mock-app.json", import.meta.url))).json();
    } catch {
      appBase = null;
    }
  }
  if (!appBase) return null;
  const state = JSON.parse(JSON.stringify(appBase));
  state.now = "2026-01-12T16:00:00+01:00";
  const proto = state.vehicles;
  state.chargers = Array.from({ length: g.chargers }, (_, i) => {
    const x = JSON.parse(JSON.stringify(appBase.chargers[i % appBase.chargers.length]));
    x.id = `lader_${i + 1}`;
    x.name = `Lader ${i + 1}`;
    x.holder = i < g.cars ? `Bil ${i + 1}` : null;
    x.connected = i < g.cars;
    return x;
  });
  state.vehicles = p.ids.map((id, i) => {
    const v = JSON.parse(JSON.stringify(proto[i % proto.length]));
    v.id = `bil_${i + 1}`;
    v.name = `Bil ${i + 1}`;
    v.soc = p.soc;
    v.target = p.target;
    v.capacity = p.cap;
    v.charger = { id: `lader_${(i % g.chargers) + 1}`, name: `Lader ${(i % g.chargers) + 1}` };
    v.connected = true;
    if (v.plan) {
      v.plan.cost = p.tonight[id].cost;
      v.plan.energy = p.tonight[id].kwh;
      v.plan.end_soc = p.tonight[id].end_soc;
    }
    return v;
  });
  if (state.supply) {
    state.supply.limit = g.fuse;
    state.supply.meter = g.meter;
    state.supply.cars = {};
    state.supply.cars_now = {};
  }
  return state;
}

export async function result(key) {
  const g = parseKey(key);
  if (!g) return { error: "unknown_key" };
  const p = plan(g);
  const notes = [
    { da: "Testtal: lavet af en lille testmodel, ikke af EV Planner.", en: "Test numbers: made by a small test model, not by EV Planner." },
    { da: "Priserne er et eksempel fra en vinteruge, ikke dagens priser.", en: "The prices are an example winter week, not today's prices." },
  ];
  return { fuse_a: g.fuse, slots: p.slots, tonight: p.tonight, week: p.week, peak_a: p.peak_a, notes, app: await appState(g, p), mock: true };
}

export async function createMockEngine({ delay = 80 } = {}) {
  return {
    mock: true,
    cars: MOCK_CARS,
    chargers: MOCK_CHARGERS,
    choices: MOCK_CHOICES,
    snap,
    async result(key) {
      await new Promise((r) => setTimeout(r, delay));
      return result(key);
    },
    live: { available: false },
  };
}
