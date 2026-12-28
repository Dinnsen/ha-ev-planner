/* The built page (docs/) served as GitHub Pages serves it, under /ha-ev-planner/, without a network.

     const site = await serveSite()   // {url, close, requests}
     await offline(context)           // every request to another site fails, as with no network

   The calculator needs nothing from outside: its answers were planned ahead (docs/lab/grid/). */

import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, normalize, sep } from "node:path";

import { ROOT } from "./setup.mjs";

export const DOCS = join(ROOT, "docs");
export const PREFIX = "/ha-ev-planner/";

const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json", ".css": "text/css", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml",
  ".md": "text/plain; charset=utf-8",
};

export async function serveSite() {
  const site = { requests: [] };
  const server = createServer(async (request, response) => {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    if (path === "/") return response.writeHead(302, { location: PREFIX }).end();
    if (!path.startsWith(PREFIX)) return response.writeHead(404).end();
    const rel = path.slice(PREFIX.length);
    site.requests.push(rel);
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
  site.close = () => new Promise((resolve) => server.close(resolve));
  return site;
}

/* No network for a browser context: anything not from the test server fails (and is counted). */
export async function offline(context, outside = []) {
  await context.route((url) => !url.href.startsWith("http://127.0.0.1"), (route) => {
    outside.push(route.request().url());
    return route.abort();
  });
  return outside;
}
