/* The Lab's engine v2 (scripts/site/lab/engine/engine.js) in node, without a network: it answers at once from the
   grid planned ahead (scripts/site/lab/grid/), rounds a household to it (snap), unpacks a Result exactly as the
   Python code has it, and loads Pyodide only when asked (engine.live.load()). */

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { apply, createEngine, homeKw, unpack } from "../scripts/site/lab/engine/engine.js";

const LAB = join(dirname(fileURLToPath(import.meta.url)), "..", "scripts", "site", "lab");
const PYTHON = ["python3.14", "python3.13", "python3.12", "python3"].find(
  (cmd) => spawnSync(cmd, ["-c", "import sys; assert sys.version_info >= (3, 12)"]).status === 0,
);
const INDEX = JSON.parse(readFileSync(join(LAB, "grid", "index.json"), "utf8"));

/* fetch for "lab/…" from the source folder (counted); anything else is offline. */
function fakeFetch(log = []) {
  return async (url) => {
    const path = String(url);
    log.push(path);
    if (!path.startsWith("lab/")) throw new TypeError("offline");
    try {
      const text = readFileSync(join(LAB, path.slice(4)), "utf8");
      return { ok: true, status: 200, text: async () => text };
    } catch {
      return { ok: false, status: 404, text: async () => "" };
    }
  };
}

/* make_grid.result_for(key) from Python: the Result the page must show. */
function python(key) {
  const code = `import sys, json; sys.path.insert(0, ${JSON.stringify(join(LAB, "engine"))}); import make_grid; print(json.dumps(make_grid.result_for(sys.argv[1]), ensure_ascii=False))`;
  const out = spawnSync(PYTHON, ["-I", "-c", code, key], { encoding: "utf8", maxBuffer: 1 << 26 });
  assert.equal(out.status, 0, out.stderr);
  return JSON.parse(out.stdout);
}

test("createEngine is instant: three small files, nothing else, never throws", async () => {
  const log = [];
  const started = Date.now();
  const engine = await createEngine({ base: "lab/", fetch: fakeFetch(log) });
  assert.ok(Date.now() - started < 2000);
  assert.deepEqual(log.sort(), ["lab/cars.json", "lab/chargers.json", "lab/grid/index.json"]);
  assert.equal(engine.mode, "grid");
  assert.ok(engine.cars.length >= 120 && engine.chargers.length >= 30);
  assert.deepEqual(Object.keys(engine.choices).sort(), ["car", "cars", "chargers", "driving", "fuse_a", "meter", "soc"]);
  assert.deepEqual(engine.choices.cars, [1, 2, 3]);
  assert.ok(engine.values.car.medium.about.da && engine.values.driving.much.km.sat > 100);
  assert.ok(engine.examples.length >= 3 && engine.examples.every((item) => INDEX.keys.includes(item.key)));
  assert.ok(engine.about.da.includes(String(INDEX.keys.length)));
  assert.equal(engine.live.loaded, false);
  assert.equal(await engine.ready, "grid");

  // No network at all: still an engine, with nothing in it.
  const nothing = await createEngine({ base: "lab/", fetch: async () => { throw new TypeError("offline"); } });
  assert.equal(nothing.mode, "offline");
  assert.deepEqual(nothing.cars, []);
  assert.equal(nothing.snap({}).key, null);
  assert.deepEqual(await nothing.result("1-1-25-m-normal-half-medium"), { error: "offline" });
});

test("snap rounds any household to a key of the grid and says what it rounded", async () => {
  const engine = await createEngine({ base: "lab/", fetch: fakeFetch() });
  const keys = new Set(INDEX.keys);
  const typical = engine.snap({ cars: [{ model: null }], chargers: [{ model: null }], fuse_a: 25, meter: true, driving: "normal", soc: "half" });
  assert.deepEqual(typical, { key: "1-1-25-m-normal-half-medium", point: { cars: 1, chargers: 1, fuse_a: 25, meter: true, driving: "normal", soc: "half", car: "medium" }, notes: [], exact: true });

  // Model ids from the list: the battery and what the car gets at home.
  const big = engine.snap({ cars: [{ model: "kia-ev9-2023" }], chargers: [{ model: "zaptec_go" }], fuse_a: 25, meter: true });
  assert.equal(big.point.car, "large");
  assert.ok(big.notes.some((note) => note.da.includes("Bil 1") && note.da.includes("99,8 kWh")), JSON.stringify(big.notes));
  const leaf = engine.snap({ cars: [{ model: "nissan-leaf-40-kwh-2018" }], chargers: [{ model: "easee_home" }], fuse_a: 25 });
  assert.equal(leaf.point.car, "small");
  const socket = engine.snap({ cars: [{ model: "tesla-model-y-long-range-awd-2025" }], chargers: [{ model: "schuko" }], fuse_a: 25 });
  assert.equal(socket.point.car, "small");
  assert.ok(socket.notes.some((note) => note.da.includes("2,3 kW")));
  assert.ok(socket.notes.some((note) => note.en.includes("only switch on and off")));

  // The fuse, the chargers, three cars.
  const twenty = engine.snap({ cars: [{ model: null }, { model: null }], chargers: [{ model: null }, { model: null }], fuse_a: 20, meter: true });
  assert.equal(twenty.point.fuse_a, 16);
  assert.ok(twenty.notes.some((note) => note.da === "Hovedsikringen er regnet som 16 A (jeres: 20 A)."));
  const oneCar = engine.snap({ cars: [{ model: null }], chargers: [{ model: null }, { model: null }], fuse_a: 35, meter: true });
  assert.equal(oneCar.point.chargers, 1);
  assert.equal(oneCar.point.fuse_a, 25);
  assert.ok(oneCar.notes.some((note) => note.da.startsWith("Med én bil bruges kun én lader")));
  const three = engine.snap({ cars: [{ model: "renault-zoe-r110-r135-52-kwh-2020" }, { model: null }, { model: null }], chargers: [{}, {}, {}], fuse_a: 63, meter: false });
  assert.deepEqual([three.point.cars, three.point.chargers, three.point.car], [3, 2, "medium"]);
  assert.ok(keys.has(three.key));

  // How much they drive and the battery tonight, as words or numbers.
  const week = { mon: 20, tue: 20, wed: 20, thu: 20, fri: 20, sat: 5, sun: 5 };
  assert.equal(engine.snap({ cars: [{}], chargers: [{}], fuse_a: 25, week }).point.driving, "little");
  assert.equal(engine.snap({ cars: [{ km: { ...week, sat: 500 } }], chargers: [{}], fuse_a: 25 }).point.driving, "much");
  assert.equal(engine.snap({ cars: [{}], chargers: [{}], fuse_a: 25, soc: 15 }).point.soc, "low");
  const odd = engine.snap({ cars: [{}], chargers: [{}], fuse_a: 25, soc: 90 });
  assert.equal(odd.point.soc, "high");
  assert.ok(odd.notes.some((note) => note.da.includes("70 %") && note.da.includes("90 %")));

  // Never throws, always a key.
  for (const junk of [undefined, null, 7, "x", { cars: "x" }, { cars: [null, 3] }, { fuse_a: -1, chargers: [{ model: "nope" }] }]) {
    const snap = engine.snap(junk);
    assert.ok(keys.has(snap.key), JSON.stringify(junk));
    assert.ok(snap.notes.every((note) => note.da && note.en));
  }
});

test("homeKw: a one-phase car on a 3 x 16 A charger gets 3.7 kW", () => {
  assert.equal(homeKw({ max_ac_kw: 7.4, phases: 1 }, { max_kw: 11, phases: 3 }, 25), 3.68);
  assert.ok(Math.abs(homeKw({ max_ac_kw: 11, phases: 3 }, { max_kw: 22, phases: 3 }, 25) - 11.04) < 1e-9);
  assert.ok(Math.abs(homeKw({ max_ac_kw: 11, phases: 3 }, { max_kw: 2.3, phases: 1 }, 25) - 2.3) < 1e-9);
});

test("result(key) is the Python Result, lazily, cached, in Danish or English", { skip: !PYTHON }, async () => {
  const log = [];
  const engine = await createEngine({ base: "lab/", fetch: fakeFetch(log) });
  for (const key of ["2-1-25-m-normal-half-medium", "3-2-35-x-much-low-medium"]) {
    const result = await engine.result(key);
    assert.deepEqual(result, python(key));
    assert.equal(result.week.without.days.length, 7);
    assert.ok(result.tonight_with && result.app_with && result.slots[0].cars_with);
  }
  assert.ok(log.includes("lab/grid/shared.json"));
  const fetched = log.length;
  const again = await engine.result("2-1-25-m-normal-half-medium");
  assert.equal(log.length, fetched);
  again.slots.length = 0; // a copy: the cache is untouched
  assert.equal((await engine.result("2-1-25-m-normal-half-medium")).slots.length, 72);
  const english = await engine.result("2-1-25-m-normal-half-medium", { lang: "en" });
  assert.deepEqual(english.app.vehicles.map((vehicle) => vehicle.name), ["Car 1", "Car 2"]);
  assert.equal(english.app_with.chargers[0].name, "Charger 1");
  assert.equal(english.app_with.chargers[0].holder, "Car 1");
  assert.deepEqual(await engine.result("nope"), { error: "unknown" });
});

test("a grid file that cannot be fetched is an error, not a throw", async () => {
  const base = fakeFetch();
  const engine = await createEngine({ base: "lab/", fetch: async (url) => (String(url).includes("/grid/1-") ? { ok: false, status: 404, text: async () => "" } : base(url)) });
  assert.deepEqual(await engine.result("1-1-25-m-normal-half-medium"), { error: "offline" });
});

test("unpack and apply undo make_grid's packing", () => {
  assert.deepEqual(apply({ a: 1, b: { c: 2, d: 3 } }, { b: { e: 4, $del: ["d"] }, $del: ["a"] }), { b: { c: 2, e: 4 } });
  const shared = { start: "2026-01-12T16:00:00+01:00", slots: { price: [1, 2], house_a: [3, 4] }, app: { now: null, prices: [] }, vehicle: { id: "a", x: 1 }, charger: { id: "c1" } };
  const packed = {
    start: "@0",
    deadline: "@60",
    slots: { cars: { a: [0, 16] }, cars_with: { a: [0, 0] } },
    app: { vehicles: [{ x: 2 }], chargers: [{}], rest: { now: "@0" } },
    app_with: { vehicles: [{}], chargers: [{}], rest: {} },
  };
  const result = unpack(packed, shared);
  assert.equal(result.deadline, "2026-01-13T07:00:00+01:00");
  assert.deepEqual(result.slots[1], { t: "2026-01-12T16:15:00+01:00", price: 2, house_a: 4, cars: { a: 16 }, cars_with: { a: 0 } });
  assert.deepEqual(result.app.vehicles, [{ id: "a", x: 2 }]);
  assert.equal(result.app.now, "2026-01-12T16:00:00+01:00");
});

/* Pyodide's part, played by a folder and python3. */
function fakePyodide(root) {
  return async () => ({
    FS: {
      mkdirTree: (dir) => mkdirSync(join(root, dir), { recursive: true }),
      writeFile: (path, text) => writeFileSync(join(root, path), text),
    },
    runPython: () => undefined,
    pyimport: (name) => {
      assert.equal(name, "lab");
      return {
        run_json: (text) => {
          const code = `import sys; sys.path.insert(0, ${JSON.stringify(join(root, "lab", "engine"))}); import lab; print(lab.run_json(sys.stdin.read()))`;
          const out = spawnSync(PYTHON, ["-I", "-c", code], { input: text, encoding: "utf8", maxBuffer: 1 << 26 });
          assert.equal(out.status, 0, out.stderr);
          return out.stdout;
        },
      };
    },
  });
}

test("live: never loaded unless asked; then the real lab.py from the engine's own files", { skip: !PYTHON }, async () => {
  const root = mkdtempSync(join(tmpdir(), "evp-lab-"));
  try {
    let asked = 0;
    const loader = fakePyodide(root);
    const engine = await createEngine({ base: "lab/", fetch: fakeFetch(), loadPyodide: (...args) => { asked += 1; return loader(...args); } });
    assert.equal(asked, 0);
    assert.deepEqual(await engine.live.run({}), { error: "not loaded" });
    assert.equal(await engine.live.load(), true);
    assert.equal(asked, 1);
    const key = "1-1-25-m-normal-half-medium";
    const scenario = JSON.parse(spawnSync(PYTHON, ["-I", "-c", `import sys, json; sys.path.insert(0, ${JSON.stringify(join(LAB, "engine"))}); import make_grid; print(json.dumps(make_grid.scenario(sys.argv[1])))`, key], { encoding: "utf8" }).stdout);
    const live = await engine.live.run(scenario);
    const grid = await engine.result(key);
    assert.deepEqual(live.week, grid.week);
    assert.deepEqual(live.tonight_with, grid.tonight_with);

    const failing = await createEngine({ base: "lab/", fetch: fakeFetch(), loadPyodide: async () => { throw new Error("blocked"); } });
    assert.equal(await failing.live.load(), false);
    assert.match(failing.live.error, /blocked/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

/* In Chromium: answers with the CDN blocked, and no request to it unless live.load() is called. */
test("in a browser: the grid answers at once and nothing is fetched from a CDN", async () => {
  const { launch } = await import("./lib/setup.mjs");
  const { createServer } = await import("node:http");
  const { readFile } = await import("node:fs/promises");
  const { extname, normalize, sep } = await import("node:path");
  const server = createServer(async (request, response) => {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    if (path === "/") {
      response.writeHead(200, { "content-type": "text/html" }).end("<!doctype html><title>lab</title>");
      return;
    }
    const file = normalize(join(LAB, path.replace(/^\/lab\//, "")));
    if (!path.startsWith("/lab/") || !file.startsWith(LAB + sep)) return response.writeHead(404).end();
    try {
      const type = { ".js": "text/javascript", ".json": "application/json" }[extname(file)] || "text/plain";
      response.writeHead(200, { "content-type": type }).end(await readFile(file));
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const url = `http://127.0.0.1:${server.address().port}/`;
  const browser = await launch();
  try {
    const context = await browser.newContext();
    const cdn = [];
    await context.route(/cdn\.jsdelivr\.net/, (route) => {
      cdn.push(route.request().url());
      return route.abort();
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(url);
    const out = await page.evaluate(async () => {
      const { createEngine } = await import("/lab/engine/engine.js");
      const started = performance.now();
      const engine = await createEngine({ base: "lab/" });
      const snap = engine.snap({ cars: [{ model: null }, { model: null }], chargers: [{ model: null }], fuse_a: 25, meter: true, driving: "normal", soc: "half" });
      const result = await engine.result(snap.key, { lang: "en" });
      const took = performance.now() - started;
      const loaded = await engine.live.load();
      return { key: snap.key, took, cars: result.app.vehicles.map((v) => v.name), saving: result.saving, loaded, error: engine.live.error };
    });
    assert.deepEqual(errors, []);
    assert.equal(out.key, "2-1-25-m-normal-half-medium");
    assert.deepEqual(out.cars, ["Car 1", "Car 2"]);
    assert.ok(typeof out.saving.kr === "number");
    assert.ok(out.took < 3000, out.took);
    // The CDN was asked only by live.load() (blocked here: it says so and does not throw).
    assert.equal(out.loaded, false);
    assert.ok(cdn.length >= 1 && cdn.every((u) => u.includes("pyodide")));
    await context.close();
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
});
