/* The Lab's engine, v2: answers at once, offline, on any device.

   EV Planner's own planning code (lab.py with the released planning modules) planned a grid of typical households
   ahead of time (make_grid.py): each without and with Insight. The page rounds a visitor's household to the nearest
   of them (snap) and shows that one's Result. Nothing is planned in the browser unless the visitor asks for it
   (engine.live, Pyodide, loaded only by engine.live.load()).

   import { createEngine } from "./engine/engine.js";
   const engine = await createEngine({ base: "lab/" });   // loads cars.json, chargers.json, grid/index.json; never throws
   engine.cars       // [{id, brand, model, variant, name, years, year_from, year_to, capacity_kwh, max_ac_kw, phases,
                     //   kwh_per_100km, note}]
   engine.chargers   // [{id, brand, name, catalog, max_kw, phases, current_control, style, note}]
   engine.choices    // the grid's axes: {cars, chargers, fuse_a, meter, driving, soc, car}
   engine.values     // what each value stands for: {driving: {normal: {km, label, about}}, soc: {...}, car: {...}}
   engine.household  // what every household has in common (prices, house, target, departures, charger)
   engine.examples   // [{id, title: {da, en}, blurb: {da, en}, key}]
   engine.about      // {da, en}: how the answers are made (for a "?")
   engine.snap(setup) // -> {key, point, notes: [{da, en}], exact}
   await engine.result(key, {lang: "da" | "en"})   // -> Result, or {error}
   engine.live       // {available, loaded, load(), run(scenario)}: the real code in the browser, only on request

   setup: {cars: [{model, capacity_kwh, max_ac_kw, phases, kwh_per_100km, charger, soc, driving, km}],
           chargers: [{model, max_kw, phases, current_control}], fuse_a, meter, driving, soc, week}
   Every field may be missing; a car with model null is a typical car (64 kWh, 11 kW, 3 phases), a charger with model
   null an ordinary charger (11 kW, 3 phases, its current can be set). driving: "little" | "normal" | "much", or km
   in `week` ({mon..sun}) or a car's own `km`. soc: "low" | "half" | "high", or a percentage. */

import { bootPython, cdnLoader } from "./core.js";

const TYPICAL_CAR = { capacity_kwh: 64, max_ac_kw: 11, phases: 3 };
const TYPICAL_CHARGER = { max_kw: 11, phases: 3, current_control: true };
const TYPICAL_HOME_KW = 11; // catalog.TYPICAL_HOME_KW
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const CACHE = 24;
const SLOW_KW = 5.5; // below this a car is the grid's slow small car
const LARGE_KWH = 68; // from this a car is the grid's large car
const WEIGHTS = { cars: 100, chargers: 50, car: 5, fuse_a: 4, meter: 6, driving: 3, soc: 2 };

/* {da, en} */
const say = (da, en) => ({ da, en });
const da1 = (value) => String(Math.round(value * 10) / 10).replace(".", ",");
const en1 = (value) => String(Math.round(value * 10) / 10);

function absolute(base) {
  const root = base.endsWith("/") ? base : `${base}/`;
  try {
    const here = typeof document !== "undefined" ? document.baseURI : globalThis.location?.href;
    return here ? new URL(root, here).href : root;
  } catch {
    return root;
  }
}

const isNumber = (value) => typeof value === "number" && Number.isFinite(value);
const clone = (value) => (value === undefined ? value : JSON.parse(JSON.stringify(value)));

/* ---------------------------------------------------------------------------------------------------------------
   Unpacking a grid file (make_grid.pack undone) */

const DELETED = "$del";

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/* delta() undone: the base with the change on top. */
export function apply(base, change) {
  if (!(isObject(base) && isObject(change))) return clone(change);
  const out = clone(base);
  for (const [key, item] of Object.entries(change)) {
    if (key === DELETED) for (const gone of item) delete out[gone];
    else if (isObject(item) && isObject(out[key])) out[key] = apply(out[key], item);
    else out[key] = clone(item);
  }
  return out;
}

/* "2026-01-12T16:00:00+01:00" from a moment in ms, in a fixed offset of minutes (as Python's isoformat). */
function isoAt(ms, offset) {
  const shifted = new Date(ms + offset * 60000).toISOString().slice(0, 19);
  const sign = offset < 0 ? "-" : "+";
  const abs = Math.abs(offset);
  return `${shifted}${sign}${String(Math.floor(abs / 60)).padStart(2, "0")}:${String(abs % 60).padStart(2, "0")}`;
}

function clock(start) {
  const match = /([+-])(\d\d):(\d\d)$/.exec(start);
  const offset = match ? (match[1] === "-" ? -1 : 1) * (Number(match[2]) * 60 + Number(match[3])) : 0;
  const ms = Date.parse(start);
  return (quarters) => isoAt(ms + quarters * 900000, offset);
}

function times(value, at) {
  if (Array.isArray(value)) return value.map((item) => times(item, at));
  if (isObject(value)) {
    const out = {};
    for (const [key, item] of Object.entries(value)) out[key] = times(item, at);
    return out;
  }
  if (typeof value === "string" && /^@-?\d+$/.test(value)) return at(Number(value.slice(1)));
  return value;
}

function unpackApp(packed, shared) {
  const app = apply(shared.app, packed.rest);
  app.vehicles = packed.vehicles.map((item) => apply(shared.vehicle, item));
  app.chargers = packed.chargers.map((item) => apply(shared.charger, item));
  return app;
}

/* A grid file and shared.json -> the Result (the same as make_grid.result_for gives in Python). */
export function unpack(packed, shared) {
  const at = clock(shared.start);
  const body = times(packed, at);
  const { cars, cars_with: carsWith } = body.slots;
  body.slots = shared.slots.price.map((price, index) => ({
    t: at(index),
    price,
    house_a: shared.slots.house_a[index],
    cars: Object.fromEntries(Object.entries(cars).map(([vid, values]) => [vid, values[index]])),
    cars_with: Object.fromEntries(Object.entries(carsWith).map(([vid, values]) => [vid, values[index]])),
  }));
  body.app = unpackApp(body.app, shared);
  body.app_with = unpackApp(body.app_with, shared);
  return body;
}

/* The app's names in a language: "Bil 1" -> "Car 1" (the Result's names). */
export function localize(result, lang) {
  if (!result || !result.names || lang === "da") return result;
  const name = (id, fallback) => result.names[id]?.[lang] ?? fallback;
  const byDanish = new Map(Object.values(result.names).map((item) => [item.da, item[lang] ?? item.da]));
  for (const app of [result.app, result.app_with]) {
    if (!app) continue;
    for (const vehicle of app.vehicles || []) {
      vehicle.name = name(vehicle.id, vehicle.name);
      if (vehicle.charger) vehicle.charger.name = name(vehicle.charger.id, vehicle.charger.name);
    }
    for (const charger of app.chargers || []) {
      charger.name = name(charger.id, charger.name);
      if (charger.holder) charger.holder = byDanish.get(charger.holder) ?? charger.holder;
      if (charger.model_title) charger.model_title = byDanish.get(charger.model_title) ?? charger.model_title;
    }
  }
  return result;
}

/* ---------------------------------------------------------------------------------------------------------------
   Rounding a household to the grid */

function nearest(values, wanted) {
  let best = values[0];
  for (const value of values) if (Math.abs(value - wanted) < Math.abs(best - wanted)) best = value;
  return best;
}

/* What a car gets at home from its charger (kW), as lab.py works it out: the car's and the charger's current per
   phase, at most 32 A and the main fuse, on the phases both have. */
export function homeKw(car, charger, fuse) {
  const carPhases = car.phases === 1 ? 1 : 3;
  const chargerPhases = charger.phases === 1 ? 1 : 3;
  const phases = Math.min(carPhases, chargerPhases);
  let amps = Math.min((car.max_ac_kw * 1000) / (230 * carPhases), (charger.max_kw * 1000) / (230 * chargerPhases), 32);
  if (isNumber(fuse) && fuse > 0) amps = Math.min(amps, fuse);
  amps = Math.max(6, Math.round(amps));
  return (amps * 230 * phases) / 1000;
}

function kindOf(kw, capacity) {
  if (kw < SLOW_KW) return "small";
  return capacity >= LARGE_KWH ? "large" : "medium";
}

function weekTotal(km) {
  if (!isObject(km)) return null;
  const total = DAYS.reduce((sum, day) => sum + (isNumber(Number(km[day])) ? Number(km[day]) : 0), 0);
  return Number.isFinite(total) ? total : null;
}

function makeSnap(index, carsById, chargersById) {
  const axes = index.axes;
  const values = index.values;
  const keys = new Set(index.keys);
  const totals = Object.fromEntries(
    Object.entries(values.driving).map(([name, item]) => [name, weekTotal(item.km)]),
  );
  const levels = Object.fromEntries(Object.entries(values.soc).map(([name, item]) => [name, item.pct]));
  const point2key = (p) => [p.cars, p.chargers, p.fuse_a, p.meter ? "m" : "x", p.driving, p.soc, p.car].join("-");
  const key2point = (key) => {
    const [cars, chargers, fuse, meter, driving, soc, car] = key.split("-");
    return { cars: +cars, chargers: +chargers, fuse_a: +fuse, meter: meter === "m", driving, soc, car };
  };
  const label = (axis, value) => values[axis]?.[value]?.label ?? say(String(value), String(value));

  function drivingOf(setup, cars) {
    const named = [setup.driving, ...cars.map((car) => car.driving)].find((v) => typeof v === "string" && v in totals);
    const own = [weekTotal(setup.week), ...cars.map((car) => weekTotal(car.km))].filter(isNumber);
    if (!own.length) return { level: named || "normal", note: null };
    const total = own.reduce((a, b) => a + b, 0) / own.length;
    let level = "normal";
    let gap = Infinity;
    for (const [name, value] of Object.entries(totals)) {
      // Nearest on a ratio scale: 150 km a week is nearer 120 than 300.
      const distance = Math.abs(Math.log((total + 10) / (value + 10)));
      if (distance < gap) [level, gap] = [name, distance];
    }
    const at = totals[level];
    const note =
      Math.abs(total - at) > Math.max(30, at * 0.2)
        ? say(
            `Kørslen er regnet som "${label("driving", level).da.toLowerCase()}" (ca. ${Math.round(at)} km om ugen; jeres: ${Math.round(total)} km).`,
            `Driving is counted as "${label("driving", level).en.toLowerCase()}" (about ${Math.round(at)} km a week; yours: ${Math.round(total)} km).`,
          )
        : null;
    return { level, note };
  }

  function socOf(setup, cars) {
    const given = [setup.soc, ...cars.map((car) => car.soc)].filter((v) => v !== undefined && v !== null);
    const named = given.find((v) => typeof v === "string" && v in levels);
    const numbers = given.filter((v) => !(typeof v === "string" && v in levels)).map(Number).filter(Number.isFinite);
    if (named || !numbers.length) return { level: named || "half", note: null };
    const pct = numbers.reduce((a, b) => a + b, 0) / numbers.length;
    const level = Object.entries(levels).reduce((best, [name, value]) =>
      Math.abs(value - pct) < Math.abs(levels[best] - pct) ? name : best, Object.keys(levels)[0]);
    const note =
      Math.abs(levels[level] - pct) > 7
        ? say(
            `Batteriet i aften er regnet som ${levels[level]} % (jeres: ${Math.round(pct)} %).`,
            `The battery tonight is counted as ${levels[level]} % (yours: ${Math.round(pct)} %).`,
          )
        : null;
    return { level, note };
  }

  return function snap(setup = {}) {
    const notes = [];
    try {
      setup = isObject(setup) ? setup : {};
      const givenCars = Array.isArray(setup.cars) ? setup.cars.filter(isObject) : [];
      const givenChargers = Array.isArray(setup.chargers) ? setup.chargers.filter(isObject) : [];
      const maxCars = Math.max(...axes.cars);
      const maxChargers = Math.max(...axes.chargers);

      // How many cars and chargers.
      let cars = givenCars.length ? givenCars : [{ model: null }];
      if (!givenCars.length) notes.push(say("Ingen bil valgt: vi har regnet med én almindelig bil.", "No car chosen: we counted one ordinary car."));
      if (cars.length > maxCars) {
        notes.push(say(`Vi viser de første ${maxCars} biler.`, `We show the first ${maxCars} cars.`));
        cars = cars.slice(0, maxCars);
      }
      let chargers = givenChargers;
      if (!chargers.length) {
        notes.push(say("Ingen lader valgt: vi har regnet med én almindelig lader (11 kW).", "No charger chosen: we counted one ordinary charger (11 kW)."));
        chargers = [{ model: null }];
      }
      let chargerCount = Math.min(chargers.length, maxChargers, cars.length);
      if (chargers.length > chargerCount) {
        notes.push(
          cars.length < chargers.length && chargerCount === cars.length
            ? say(
                cars.length === 1 ? "Med én bil bruges kun én lader: vi har regnet med én." : `Med ${cars.length} biler bruges højst ${cars.length} ladere: vi har regnet med ${chargerCount}.`,
                cars.length === 1 ? "With one car only one charger is used: we counted one." : `With ${cars.length} cars at most ${cars.length} chargers are used: we counted ${chargerCount}.`,
              )
            : say(`Vi har regnet med ${chargerCount} ladere.`, `We counted ${chargerCount} chargers.`),
        );
      }
      chargerCount = Math.max(1, chargerCount);

      // The fuse.
      const fuseAxis = axes.fuse_a;
      const fuseGiven = Number(setup.fuse_a);
      let fuse;
      const hasFuse = Number.isFinite(fuseGiven) && fuseGiven > 0;
      if (hasFuse) {
        fuse = nearest(fuseAxis, fuseGiven);
      } else {
        fuse = fuseAxis.includes(25) ? 25 : fuseAxis[0];
        notes.push(say(`Ingen hovedsikring valgt: vi har regnet med ${fuse} A.`, `No main fuse chosen: we counted ${fuse} A.`));
      }
      const meter = Boolean(setup.meter);

      // Each car with its charger: battery and what it gets at home.
      const chargerSpecs = chargers.slice(0, chargerCount).map((item) => {
        const known = item.model ? chargersById.get(item.model) : null;
        return {
          // A 22 kW charger gives a typical Danish home 3 x 16 A (11 kW), as EV Planner's catalog suggests.
          max_kw: Math.min(TYPICAL_HOME_KW, isNumber(item.max_kw) ? item.max_kw : known?.max_kw ?? TYPICAL_CHARGER.max_kw),
          phases: isNumber(item.phases) ? item.phases : known?.phases ?? TYPICAL_CHARGER.phases,
          current_control: typeof item.current_control === "boolean" ? item.current_control : known?.current_control ?? TYPICAL_CHARGER.current_control,
          name: known?.name ?? null,
        };
      });
      const kinds = cars.map((item, index) => {
        const known = item.model ? carsById.get(item.model) : null;
        const spec = {
          capacity_kwh: isNumber(item.capacity_kwh) ? item.capacity_kwh : known?.capacity_kwh ?? TYPICAL_CAR.capacity_kwh,
          max_ac_kw: isNumber(item.max_ac_kw) ? item.max_ac_kw : known?.max_ac_kw ?? TYPICAL_CAR.max_ac_kw,
          phases: isNumber(item.phases) ? item.phases : known?.phases ?? TYPICAL_CAR.phases,
        };
        const at = Number.isInteger(item.charger) ? item.charger : index === 1 && chargerCount > 1 ? 1 : 0;
        const charger = chargerSpecs[Math.min(Math.max(at, 0), chargerSpecs.length - 1)];
        const kw = homeKw(spec, charger, fuse);
        return { spec, kw, kind: kindOf(kw, spec.capacity_kwh) };
      });

      // One kind of car for the household: the most common, else the middle one.
      const counts = {};
      for (const { kind } of kinds) counts[kind] = (counts[kind] || 0) + 1;
      const order = axes.car;
      // The most common kind; a tie goes to the first car's.
      let car = kinds[0].kind;
      for (const kind of order) if ((counts[kind] || 0) > (counts[car] || 0)) car = kind;
      if (kinds.some(({ kind }) => kind !== car))
        notes.push(say(
          `Bilerne er regnet som samme slags: "${label("car", car).da.toLowerCase()}".`,
          `The cars are counted as one kind: "${label("car", car).en.toLowerCase()}".`,
        ));
      const { level: driving, note: drivingNote } = drivingOf(setup, cars);
      const { level: soc, note: socNote } = socOf(setup, cars);

      let point = { cars: cars.length, chargers: chargerCount, fuse_a: fuse, meter, driving, soc, car };
      let key = point2key(point);
      if (!keys.has(key)) {
        // Not in the grid (three cars have fewer points): the nearest key, the cars and chargers kept if possible.
        let best = null;
        let gap = Infinity;
        for (const other of index.keys) {
          const p = key2point(other);
          let distance = 0;
          for (const axis of Object.keys(WEIGHTS)) {
            const list = axes[axis];
            distance += WEIGHTS[axis] * Math.abs(list.indexOf(p[axis]) - list.indexOf(point[axis]));
          }
          if (distance < gap) [best, gap] = [other, distance];
        }
        const moved = key2point(best);
        if (moved.car !== point.car)
          notes.push(say(
            `Med ${moved.cars} biler regner vi med "${label("car", moved.car).da.toLowerCase()}" for alle.`,
            `With ${moved.cars} cars we count "${label("car", moved.car).en.toLowerCase()}" for all of them.`,
          ));
        point = moved;
        key = best;
      }

      if (hasFuse && point.fuse_a !== fuseGiven) {
        const same = point.chargers === 1 && fuseGiven > point.fuse_a && point.fuse_a === Math.max(...fuseAxis.filter((f) => keys.has(point2key({ ...point, fuse_a: f }))));
        notes.push(
          same
            ? say(
                `Hovedsikringen er regnet som ${point.fuse_a} A (jeres: ${da1(fuseGiven)} A). Med én lader giver en større sikring næsten altid den samme plan.`,
                `The main fuse is counted as ${point.fuse_a} A (yours: ${en1(fuseGiven)} A). With one charger a larger fuse almost always gives the same plan.`,
              )
            : say(`Hovedsikringen er regnet som ${point.fuse_a} A (jeres: ${da1(fuseGiven)} A).`, `The main fuse is counted as ${point.fuse_a} A (yours: ${en1(fuseGiven)} A).`),
        );
      }
      // Each car against the grid's car.
      const grid = values.car[point.car];
      kinds.forEach(({ spec, kw }, index) => {
        const battery = Math.abs(spec.capacity_kwh - grid.capacity_kwh) > grid.capacity_kwh * 0.15;
        const power = Math.abs(kw - grid.power_kw) > grid.power_kw * 0.25;
        if (!battery && !power) return;
        const n = index + 1;
        notes.push(say(
          `Bil ${n} er regnet som ${grid.about.da} (jeres: ${da1(spec.capacity_kwh)} kWh, ca. ${da1(kw)} kW hjemme).`,
          `Car ${n} is counted as ${grid.about.en} (yours: ${en1(spec.capacity_kwh)} kWh, about ${en1(kw)} kW at home).`,
        ));
      });
      if (drivingNote) notes.push(drivingNote);
      if (socNote) notes.push(socNote);
      if (chargerSpecs.some((charger) => !charger.current_control))
        notes.push(say(
          "En af laderne kan kun tænde og slukke; beregningen bruger en lader, hvor strømmen kan skrues op og ned.",
          "One of the chargers can only switch on and off; the calculation uses a charger whose current can be turned up and down.",
        ));
      return { key, point, notes, exact: notes.length === 0 };
    } catch (err) {
      const key = index.keys.includes(index.examples?.[0]?.key) ? index.examples[0].key : index.keys[0];
      return { key, point: key ? key2point(key) : null, notes: [say("Vi viser et eksempel.", "We show an example.")], exact: false, error: String(err) };
    }
  };
}

/* ---------------------------------------------------------------------------------------------------------------
   The real code in the browser, only when asked (Pyodide from the CDN, about 10 MB) */

/* Python in a module worker, so the page stays smooth while it plans the week. */
function workerPython(base) {
  const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  const waiting = new Map();
  let next = 0;
  let booted;
  const ready = new Promise((resolve, reject) => {
    booted = { resolve, reject };
  });
  worker.onmessage = (event) => {
    const message = event.data || {};
    if (message.type === "ready") booted.resolve();
    else if (message.type === "failed") booted.reject(new Error(message.error));
    else if (message.type === "result" && waiting.has(message.id)) {
      waiting.get(message.id)(message.text);
      waiting.delete(message.id);
    }
  };
  worker.onerror = (event) => {
    booted.reject(new Error(event?.message || "worker"));
    for (const done of waiting.values()) done(JSON.stringify({ error: "worker" }));
    waiting.clear();
  };
  worker.postMessage({ type: "boot", base });
  return ready.then(() => ({
    runJson: (text) =>
      new Promise((resolve) => {
        const id = (next += 1);
        waiting.set(id, resolve);
        worker.postMessage({ type: "run", id, text });
      }),
  }));
}

function makeLive({ base, fetchText, loadPyodide }) {
  let python = null;
  let loading = null;
  const inThread = typeof loadPyodide === "function" || typeof Worker === "undefined";
  const live = {
    available: typeof loadPyodide === "function" || typeof Worker !== "undefined",
    loaded: false,
    error: null,
    /* Load Pyodide (about 10 MB from the CDN) and the planning code: true when it is ready. Never throws. */
    load() {
      if (loading) return loading;
      loading = (async () => {
        try {
          python = inThread
            ? await bootPython({ loadPyodide: loadPyodide || (await cdnLoader()), fetchText, base })
            : await workerPython(base);
          live.loaded = true;
          return true;
        } catch (err) {
          live.error = String(err?.message || err);
          loading = null;
          return false;
        }
      })();
      return loading;
    },
    /* lab.run(scenario) for a scenario of its own (see lab.py): the full Result, or {error}. */
    async run(scenario) {
      if (!python) return { error: "not loaded" };
      try {
        return JSON.parse(await python.runJson(JSON.stringify(scenario)));
      } catch (err) {
        return { error: String(err?.message || err) };
      }
    },
  };
  return live;
}

/* ---------------------------------------------------------------------------------------------------------------
   The engine */

export async function createEngine(options = {}) {
  const base = absolute(options.base ?? "lab/");
  const fetcher = options.fetch || (typeof fetch === "function" ? fetch.bind(globalThis) : null);
  const fetchText = async (url) => {
    if (!fetcher) throw new Error("no fetch");
    const response = await fetcher(url);
    if (!response.ok) throw new Error(`${response.status} ${url}`);
    return response.text();
  };
  const fetchJson = async (url, fallback) => {
    try {
      return JSON.parse(await fetchText(url));
    } catch {
      return fallback;
    }
  };

  const [cars, chargers, index] = await Promise.all([
    fetchJson(`${base}cars.json`, []),
    fetchJson(`${base}chargers.json`, []),
    fetchJson(`${base}grid/index.json`, null),
  ]);
  const grid = index && Array.isArray(index.keys) && index.keys.length ? index : null;
  const carsById = new Map((Array.isArray(cars) ? cars : []).map((car) => [car.id, car]));
  const chargersById = new Map((Array.isArray(chargers) ? chargers : []).map((item) => [item.id, item]));
  const cache = new Map();
  let shared = null;

  const snapGrid = grid ? makeSnap(grid, carsById, chargersById) : null;
  const count = grid ? grid.keys.length : 0;

  const engine = {
    version: 2,
    mode: grid ? "grid" : "offline",
    error: grid ? null : "no grid",
    cars: Array.isArray(cars) ? cars : [],
    chargers: Array.isArray(chargers) ? chargers : [],
    choices: grid ? clone(grid.axes) : {},
    values: grid ? clone(grid.values) : {},
    household: grid ? clone(grid.household) : null,
    examples: grid ? clone(grid.examples || []) : [],
    keys: grid ? [...grid.keys] : [],
    about: say(
      `Svarene er regnet på forhånd med EV Planners egen planlægning for ${count} typiske husstande, uden og med Insight. ` +
        "Jeres valg rundes til den nærmeste: bilen efter batteri og hvor hurtigt den lader hjemme, kørslen til lidt, normalt eller meget, og batteriet i aften til lavt, halvt eller højt. Priserne er et eksempel.",
      `The answers were worked out ahead with EV Planner's own planning for ${count} typical households, without and with Insight. ` +
        "Your choices are rounded to the nearest one: the car by its battery and how fast it charges at home, the driving to a little, normal or a lot, and the battery tonight to low, half or high. The prices are an example.",
    ),
    ready: Promise.resolve(grid ? "grid" : "offline"),
    snap(setup) {
      if (!snapGrid) return { key: null, point: null, notes: [], exact: false, error: "no grid" };
      return snapGrid(setup);
    },
    async result(key, { lang = "da" } = {}) {
      try {
        if (!grid || !grid.keys.includes(key)) return { error: grid ? "unknown" : "offline" };
        if (!cache.has(key)) {
          if (!shared) {
            shared = await fetchJson(`${base}grid/shared.json`, null);
            if (!shared) return { error: "offline" };
          }
          const packed = await fetchJson(`${base}grid/${key}.json`, null);
          if (!packed) return { error: "offline" };
          cache.set(key, unpack(packed, shared));
          while (cache.size > CACHE) cache.delete(cache.keys().next().value);
        }
        const result = structuredClone(cache.get(key));
        return localize(result, lang);
      } catch (err) {
        return { error: String(err?.message || err) };
      }
    },
    live: makeLive({ base, fetchText, loadPyodide: options.loadPyodide }),
  };
  engine.presets = engine.examples;
  return engine;
}
