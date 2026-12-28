/* The built page (docs/) served as GitHub Pages serves it, under /ha-ev-planner/, with a stand-in for Pyodide's CDN:
   the Lab's engine loads "pyodide.mjs" from jsdelivr, and here that module is a small one that hands the files the
   engine writes into Python's file system to a real python3, which runs the Lab's own lab.py. So the page runs the
   real planning code, from the files in docs/, without a network.

     const site = await serveSite({ bootMs })   // {url, close, runs}
     await routeCdn(context, site, { live: true })   // live: false blocks the CDN (the presets only)

   `bootMs` holds Python back a while, as a real Pyodide takes seconds to come. */

import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, extname, join, normalize, sep } from "node:path";

import { ROOT } from "./setup.mjs";

export const DOCS = join(ROOT, "docs");
export const PREFIX = "/ha-ev-planner/";
export const PYTHON = ["python3.13", "python3.12", "python3"].find(
  (cmd) => spawnSync(cmd, ["-c", "import sys; assert sys.version_info >= (3, 12)"]).status === 0,
);

const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json", ".css": "text/css", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml",
  ".py": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8",
};

/* What the CDN's pyodide.mjs is here: loadPyodide gives an FS that keeps the files, and a lab module whose run_json
   asks the test server (a synchronous request: Python's calls are synchronous too). */
const STUB = `export async function loadPyodide(options) {
  const files = {};
  const ask = (path, body) => {
    const x = new XMLHttpRequest();
    x.open("POST", path, false);
    x.send(body);
    if (x.status !== 200) throw new Error("python: " + x.responseText);
    return x.responseText;
  };
  const config = JSON.parse(ask("${PREFIX}__py/hello", "{}"));
  if (config.bootMs) await new Promise((r) => setTimeout(r, config.bootMs));
  return {
    FS: { mkdirTree() {}, writeFile(path, text) { files[path] = String(text); } },
    runPython(code) { ask("${PREFIX}__py/boot", JSON.stringify({ files, code, indexURL: options && options.indexURL })); },
    pyimport(name) {
      if (name !== "lab") throw new Error("no module " + name);
      return { run_json: (text) => ask("${PREFIX}__py/run", text) };
    },
  };
}`;

const LOOP = `import sys
sys.path.insert(0, sys.argv[1])
import lab
for line in sys.stdin:
    sys.stdout.write(lab.run_json(line).replace("\\n", " ") + "\\n")
    sys.stdout.flush()
`;

/* python3 running lab.py from the files the engine wrote, one scenario a line. */
function pythonLab(files) {
  const root = mkdtempSync(join(tmpdir(), "evp-site-"));
  for (const [path, text] of Object.entries(files)) {
    const file = normalize(join(root, path));
    if (!file.startsWith(root + sep)) throw new Error(`outside: ${path}`);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, text);
  }
  const child = spawn(PYTHON, ["-I", "-c", LOOP, join(root, "lab", "engine")], { stdio: ["pipe", "pipe", "inherit"] });
  let buffer = "";
  const waiting = [];
  child.stdout.setEncoding("utf8");
  child.stdout.on("data", (chunk) => {
    buffer += chunk;
    let i;
    while ((i = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, i);
      buffer = buffer.slice(i + 1);
      waiting.shift()?.(line);
    }
  });
  let queue = Promise.resolve();
  return {
    run(text) {
      const done = queue.then(
        () =>
          new Promise((resolve) => {
            waiting.push(resolve);
            child.stdin.write(`${text.replace(/\n/g, " ")}\n`);
          }),
      );
      queue = done;
      return done;
    },
    close() {
      child.kill();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

export async function serveSite({ bootMs = 0 } = {}) {
  const pythons = [];
  let python = null;
  const site = { runs: 0, boots: 0, files: null, last: null, bootMs, requests: [] };
  const body = (request) =>
    new Promise((resolve) => {
      let text = "";
      request.setEncoding("utf8");
      request.on("data", (chunk) => (text += chunk));
      request.on("end", () => resolve(text));
    });
  const server = createServer(async (request, response) => {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    if (path === "/") {
      response.writeHead(302, { location: PREFIX }).end();
      return;
    }
    if (!path.startsWith(PREFIX)) return response.writeHead(404).end();
    const rel = path.slice(PREFIX.length);
    site.requests.push(rel);
    if (rel.startsWith("__py/") && request.method === "POST") {
      const text = await body(request);
      try {
        if (rel === "__py/hello") return response.writeHead(200).end(JSON.stringify({ bootMs: site.bootMs }));
        if (rel === "__py/boot") {
          const { files } = JSON.parse(text);
          python?.close();
          python = pythonLab(files);
          pythons.push(python);
          site.boots += 1;
          site.files = Object.keys(files).sort();
          return response.writeHead(200).end("ok");
        }
        if (rel === "__py/run") {
          site.runs += 1;
          const out = await python.run(text);
          site.last = { scenario: JSON.parse(text), result: JSON.parse(out) };
          return response.writeHead(200).end(out);
        }
      } catch (err) {
        return response.writeHead(500).end(String(err));
      }
      return response.writeHead(404).end();
    }
    // As GitHub Pages (Jekyll): no file whose name begins with "_" or ".".
    if (rel.split("/").some((part) => part.startsWith("_") || part.startsWith("."))) return response.writeHead(404).end();
    const file = normalize(join(DOCS, rel || "index.html"));
    if (file !== DOCS && !file.startsWith(DOCS + sep)) return response.writeHead(403).end();
    try {
      const data = await readFile(file.endsWith(sep) ? join(file, "index.html") : file);
      response.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream", "cache-control": "no-store" }).end(data);
    } catch {
      response.writeHead(404, { "content-type": "text/plain" }).end("Not found");
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  site.url = `http://127.0.0.1:${server.address().port}${PREFIX}`;
  site.close = () => {
    for (const p of pythons) p.close();
    return new Promise((resolve) => server.close(resolve));
  };
  return site;
}

/* The CDN for a browser context: Pyodide's module is the stand-in above (live), or nothing answers (offline). */
export async function routeCdn(context, { live = true } = {}) {
  await context.route(/cdn\.jsdelivr\.net/, (route) =>
    live && /\/pyodide\.mjs$/.test(route.request().url())
      ? route.fulfill({ status: 200, contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: STUB })
      : route.abort(),
  );
}
