/* The Lab's Python in the browser: Pyodide with EV Planner's own planning modules (engine/py/manifest.json).
   Used by engine.js on the page's thread and by worker.js in a worker. No DOM here. */

export const PYODIDE_VERSION = "0.29.0";
/* Where Pyodide is loaded from: jsdelivr's Pyodide mirror, then the npm package on the same CDN. */
export const PYODIDE_URLS = [
  `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`,
  `https://cdn.jsdelivr.net/npm/pyodide@${PYODIDE_VERSION}/`,
];
const ROOT = "/lab";

/* loadPyodide from the CDN: the first address that answers. */
export async function cdnLoader() {
  let last;
  for (const indexURL of PYODIDE_URLS) {
    try {
      const mod = await import(/* @vite-ignore */ `${indexURL}pyodide.mjs`);
      return (options = {}) => mod.loadPyodide({ indexURL, ...options });
    } catch (err) {
      last = err;
    }
  }
  throw last || new Error("pyodide: no CDN");
}

/* Start Python, write the Lab's files into its file system and import lab.py. Resolves to {runJson(text) -> text}. */
export async function bootPython({ loadPyodide, fetchText, base }) {
  const manifest = JSON.parse(await fetchText(`${base}engine/py/manifest.json`));
  const files = await Promise.all(
    manifest.files.map(async (path) => [path, await fetchText(`${base}engine/${path}`)]),
  );
  // The cars' typical consumption (lab.py reads ../cars.json next to the engine).
  const cars = await fetchText(`${base}cars.json`).catch(() => "[]");
  const chargers = await fetchText(`${base}chargers.json`).catch(() => "[]");
  const py = await loadPyodide({ fullStdLib: false });
  const write = (path, text) => {
    const dir = path.slice(0, path.lastIndexOf("/"));
    if (dir) py.FS.mkdirTree(dir);
    py.FS.writeFile(path, text);
  };
  for (const [path, text] of files) write(`${ROOT}/engine/${path}`, text);
  // Each package's __init__.py is written here: GitHub Pages does not publish a file whose name begins with "_".
  for (const dir of manifest.packages || []) {
    const init = `${ROOT}/engine/${dir}/__init__.py`;
    py.FS.mkdirTree(`${ROOT}/engine/${dir}`);
    py.FS.writeFile(init, '"""EV Planner\'s planning modules for the Lab."""\n');
  }
  write(`${ROOT}/cars.json`, cars);
  write(`${ROOT}/chargers.json`, chargers);
  py.runPython(`import sys\nsys.path.insert(0, "${ROOT}/engine")\nimport lab`);
  const lab = py.pyimport("lab");
  return {
    runJson(text) {
      return String(lab.run_json(text));
    },
  };
}
