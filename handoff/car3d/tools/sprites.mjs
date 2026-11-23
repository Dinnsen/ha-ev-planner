// Renders the cars' pictures from the 3D model: node sprites.mjs <outdir> <jobs.json>
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
const G = process.env.NODE_PATH;
const { chromium } = await import(path.join(G, "playwright/index.mjs"));
const root = "/home/claude/ha-ev-planner/handoff/car3d";
const srv = http.createServer((q, r) => {
  if (q.url === "/") { r.writeHead(200, { "content-type": "text/html" }); return r.end('<canvas id="c"></canvas><script type="module">import { Car3D } from "./car3d.js"; window.car = new Car3D(document.getElementById("c"), {}); window.car.spinning = false; window.ready = true;</script>'); }
  const f = path.join(root, q.url.split("?")[0]);
  if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "content-type": "text/javascript" }); fs.createReadStream(f).pipe(r);
}).listen(8766);
const out = process.argv[2];
const jobs = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const p = await b.newPage();
p.on("pageerror", (e) => console.error(String(e)));
await p.goto("http://localhost:8766/");
await p.waitForFunction(() => window.ready);
await p.evaluate(() => { window.car.draw = () => {}; window.car.animated = false; });
const SS = 2;
for (const j of jobs) {
  const t0 = Date.now();
  const b64 = await p.evaluate((j) => {
    const px = window.car.sprite(j);
    let s = ""; const CH = 0x8000;
    for (let i = 0; i < px.length; i += CH) s += String.fromCharCode.apply(null, px.subarray(i, i + CH));
    return btoa(s);
  }, { ...j, w: j.w * SS, h: j.h * SS, ppm: j.ppm * SS, gx: j.gx * SS, gy: j.gy * SS });
  const raw = Buffer.from(b64, "base64");
  fs.writeFileSync(path.join(out, `${j.name}.rgba`), raw);
  fs.writeFileSync(path.join(out, `${j.name}.json`), JSON.stringify({ w: j.w * SS, h: j.h * SS, to: [j.w, j.h] }));
  console.log(j.name, Date.now() - t0, "ms");
}
await b.close(); srv.close();
