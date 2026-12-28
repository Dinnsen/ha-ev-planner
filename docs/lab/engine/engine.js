/* The Lab's engine: EV Planner's own planning code (Python, through Pyodide) for the page.

   import { createEngine } from "./engine/engine.js";
   const engine = await createEngine({ base: "lab/" });
   engine.mode      // "live" (Python ready) | "presets" (only the precomputed presets)
   engine.cars, engine.chargers, engine.presets
   await engine.run(scenario)   // -> Result; in "presets" mode the preset with that scenario, else {error: "offline"}

   It never throws. Pyodide comes from the CDN in a worker (on the page's thread where there are no module workers);
   when it is not there within `timeoutMs` (offline, blocked, slow), the engine stays on the presets. A Pyodide that
   arrives later still switches it to "live" (`engine.ready` resolves to the mode, and `onmode(mode)` is called).

   Options: base (the Lab's folder, with a trailing slash), wait (false: return at once on the presets, and go live in
   the background), timeoutMs, onmode, and for tests loadPyodide and fetch (both run on the calling thread). */

import { bootPython, cdnLoader } from "./core.js";

const TIMEOUT_MS = 15000;

/* The same JSON for the same data, whatever the order of the keys. */
export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .filter((key) => value[key] !== undefined)
      .map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`)
      .join(",")}}`;
  }
  return JSON.stringify(value);
}

function absolute(base) {
  const root = base.endsWith("/") ? base : `${base}/`;
  try {
    const here = typeof document !== "undefined" ? document.baseURI : globalThis.location?.href;
    return here ? new URL(root, here).href : root;
  } catch {
    return root;
  }
}

/* Python on the page's thread (tests, or a browser without module workers). */
function threadBackend({ loadPyodide, fetchText, base }) {
  let python = null;
  return {
    async boot() {
      python = await bootPython({ loadPyodide: loadPyodide || (await cdnLoader()), fetchText, base });
    },
    async run(text) {
      return python.runJson(text);
    },
  };
}

/* Python in a module worker. */
function workerBackend({ base }) {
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
  return {
    async boot() {
      worker.postMessage({ type: "boot", base });
      await ready;
    },
    run(text) {
      return new Promise((resolve) => {
        const id = (next += 1);
        waiting.set(id, resolve);
        worker.postMessage({ type: "run", id, text });
      });
    },
  };
}

export async function createEngine(options = {}) {
  const base = absolute(options.base ?? "lab/");
  const fetcher = options.fetch || (typeof fetch === "function" ? fetch.bind(globalThis) : null);
  const timeoutMs = options.timeoutMs ?? TIMEOUT_MS;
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
    fetchJson(`${base}presets/index.json`, { presets: [] }),
  ]);
  const loaded = (
    await Promise.all((index.presets || []).map((id) => fetchJson(`${base}presets/${id}.json`, null)))
  ).filter(Boolean);
  const results = new Map(loaded.map((preset) => [canonical(preset.scenario), preset.result]));

  const engine = {
    mode: "presets",
    error: null,
    cars,
    chargers,
    presets: loaded.map(({ result, ...preset }) => preset),
    ready: null,
    async run(scenario) {
      const key = canonical(scenario);
      // A preset's own scenario: its result is the code's (a test runs them again), so no need to wait for Python.
      if (results.has(key)) return structuredClone(results.get(key));
      if (engine.mode === "live" && backend) {
        try {
          const result = JSON.parse(await backend.run(JSON.stringify(scenario)));
          if (!result.error) return result;
          engine.error = result.error;
        } catch (err) {
          engine.error = String(err);
        }
      }
      return { error: "offline" };
    },
  };

  let backend = null;
  const inThread = options.loadPyodide || typeof Worker === "undefined";
  try {
    backend = inThread
      ? threadBackend({ loadPyodide: options.loadPyodide, fetchText, base })
      : workerBackend({ base });
  } catch (err) {
    engine.error = String(err);
  }
  const booting = backend
    ? backend.boot().then(
        () => {
          engine.mode = "live";
          engine.error = null;
          options.onmode?.("live");
          return "live";
        },
        (err) => {
          backend = null;
          engine.error = String(err?.message || err);
          return "presets";
        },
      )
    : Promise.resolve("presets");
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => resolve("presets"), timeoutMs);
  });
  engine.ready = booting.finally(() => clearTimeout(timer));
  if (options.wait !== false) await Promise.race([engine.ready, timeout]);
  return engine;
}
