/* The Lab's engine (scripts/site/lab/engine/engine.js) in node, without a network: the presets when Pyodide cannot
   be loaded, and "live" with a stand-in for Pyodide that runs the real lab.py through python3.13 (Pyodide's Python),
   from the files the engine wrote into its file system. */

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { canonical, createEngine } from "../scripts/site/lab/engine/engine.js";

const LAB = join(dirname(fileURLToPath(import.meta.url)), "..", "scripts", "site", "lab");
const PYTHON = ["python3.13", "python3.12", "python3"].find((cmd) => spawnSync(cmd, ["-c", "import sys; assert sys.version_info >= (3, 12)"]).status === 0);

/* fetch for "lab/…" from the source folder; anything else is offline. */
async function fakeFetch(url) {
  const path = String(url);
  if (!path.startsWith("lab/")) throw new TypeError("offline");
  try {
    const text = readFileSync(join(LAB, path.slice(4)), "utf8");
    return { ok: true, status: 200, text: async () => text };
  } catch {
    return { ok: false, status: 404, text: async () => "" };
  }
}

function preset(id) {
  return JSON.parse(readFileSync(join(LAB, "presets", `${id}.json`), "utf8"));
}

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
          const out = spawnSync(PYTHON, ["-I", "-c", code], { input: text, encoding: "utf8" });
          assert.equal(out.status, 0, out.stderr);
          return out.stdout;
        },
      };
    },
  });
}

test("without a network the engine is on the presets, and never throws", async () => {
  const engine = await createEngine({ base: "lab/", fetch: fakeFetch, timeoutMs: 3000 });
  assert.equal(engine.mode, "presets");
  assert.ok(engine.cars.length >= 15 && engine.chargers.length >= 10);
  assert.ok(engine.presets.length >= 6);
  for (const item of engine.presets) {
    assert.ok(item.id && item.title_da && item.title_en && item.blurb_da && item.blurb_en && item.scenario);
    assert.equal(item.result, undefined);
    const result = await engine.run(structuredClone(item.scenario));
    assert.deepEqual(result, preset(item.id).result);
  }
  const other = structuredClone(engine.presets[0].scenario);
  other.cars[0].soc = 11;
  assert.deepEqual(await engine.run(other), { error: "offline" });
  assert.equal(await engine.ready, "presets");
});

test("a Pyodide that fails or never comes leaves the presets", async () => {
  const failing = await createEngine({ base: "lab/", fetch: fakeFetch, loadPyodide: async () => { throw new Error("blocked"); } });
  assert.equal(failing.mode, "presets");
  assert.match(failing.error, /blocked/);
  const started = Date.now();
  const slow = await createEngine({ base: "lab/", fetch: fakeFetch, timeoutMs: 300, loadPyodide: () => new Promise(() => {}) });
  assert.equal(slow.mode, "presets");
  assert.ok(Date.now() - started < 3000);
  const nothing = await createEngine({ base: "lab/", fetch: async () => { throw new TypeError("offline"); }, timeoutMs: 300 });
  assert.equal(nothing.mode, "presets");
  assert.deepEqual(nothing.presets, []);
  assert.deepEqual(await nothing.run({}), { error: "offline" });
});

test("the key order of a scenario does not matter", () => {
  assert.equal(canonical({ b: 1, a: [1, { d: 2, c: 3 }] }), canonical({ a: [1, { c: 3, d: 2 }], b: 1 }));
});

test("live: the real lab.py from the engine's own files gives the presets' results", { skip: !PYTHON }, async () => {
  const root = mkdtempSync(join(tmpdir(), "evp-lab-"));
  try {
    let told = null;
    const engine = await createEngine({ base: "lab/", fetch: fakeFetch, loadPyodide: fakePyodide(root), onmode: (mode) => { told = mode; } });
    assert.equal(engine.mode, "live");
    assert.equal(told, "live");
    const one = preset("one-car");
    // A preset's own scenario is answered from the preset; with a key lab.py does not read, Python plans it again.
    assert.deepEqual(await engine.run(one.scenario), one.result);
    assert.deepEqual(await engine.run({ ...one.scenario, label: "again" }), one.result);
    const changed = structuredClone(one.scenario);
    changed.cars[0].soc = 70;
    const result = await engine.run(changed);
    assert.equal(result.error, undefined);
    assert.ok(result.tonight.a.kwh < one.result.tonight.a.kwh);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

/* In Chromium: the worker path, with the CDN blocked and with a stand-in Pyodide module served for it. */
test("in a browser: a worker, the presets when the CDN is blocked, live with a Pyodide", async () => {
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
  const STUB = `export async function loadPyodide(options) {
    const files = new Map();
    return {
      FS: { mkdirTree() {}, writeFile(path, text) { files.set(path, text); } },
      runPython() {},
      pyimport() { return { run_json: (text) => JSON.stringify({ stub: true, cars: JSON.parse(text).cars.length, files: files.size, index: options.indexURL }) }; },
    };
  }`;
  try {
    for (const live of [false, true]) {
      const context = await browser.newContext();
      await context.route(/cdn\.jsdelivr\.net/, (route) =>
        live && route.request().url().endsWith("/full/pyodide.mjs")
          ? route.fulfill({ status: 200, contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: STUB })
          : route.abort(),
      );
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.goto(url);
      const out = await page.evaluate(async () => {
        const { createEngine } = await import("/lab/engine/engine.js");
        const engine = await createEngine({ base: "lab/", timeoutMs: 5000 });
        const first = engine.presets[0];
        const result = await engine.run({ ...first.scenario, label: "changed" });
        return { mode: engine.mode, presets: engine.presets.length, result, error: engine.error };
      });
      assert.deepEqual(errors, []);
      assert.equal(out.mode, live ? "live" : "presets");
      assert.ok(out.presets >= 6);
      if (live) {
        assert.equal(out.result.stub, true);
        assert.ok(out.result.files >= 10);
        assert.match(out.result.index, /pyodide\/v[\d.]+\/full\/$/);
      } else {
        assert.deepEqual(out.result, { error: "offline" });
      }
      await context.close();
    }
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
});
