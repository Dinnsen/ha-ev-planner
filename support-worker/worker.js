// EV Planner: "Få hjælp" (2.5.0b79, phase B).
//
// Receives a help package from a household's Home Assistant and files it as an issue in a private GitHub repo, with
// the package and the screenshot as files beside it. The app never holds a GitHub token; this Worker does, as a
// secret. The developer answers in the issue; the app asks for the answer with the package's code and its own key.
//
// Settings (Workers & Pages -> evp-help -> Settings -> Variables and Secrets):
//   GITHUB_TOKEN  secret: a fine-grained token for REPO only, Issues and Contents: read and write
//   REPO          text:   owner/name of the private repo, e.g. Dinnsen/ev-planner-support
//   LIMITS        KV namespace binding (EVP_LIMITS): how many packages came in this hour, and code -> issue
//
// Paste this file into the Worker's editor (or `npx wrangler deploy` with wrangler.toml) and deploy.

const MAX_BYTES = 4_000_000; // the whole request: the package and a screenshot made small by the app
const PER_HOUR_IP = 5; // packages from one address in an hour
const PER_HOUR_ALL = 60; // packages from everyone in an hour
const CODE = /^EVP-[A-HJ-NP-Z2-9]{4}$/;
const KEY = /^[0-9a-f]{32}$/;
const ANSWERS = new Set(["OWNER", "MEMBER", "COLLABORATOR"]);

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return answer(null, 204);
    const url = new URL(request.url);
    try {
      if (request.method === "POST" && url.pathname === "/report") return await report(request, env);
      if (request.method === "GET" && url.pathname === "/reply") return await reply(url, env);
      if (request.method === "GET" && url.pathname === "/") return answer({ ok: true, service: "evp-help" });
      return answer({ error: "not_found" }, 404);
    } catch (err) {
      console.log("failed", err && err.stack ? err.stack : String(err));
      return answer({ error: "failed" }, 500);
    }
  },
};

/* ---------- a new package */

async function report(request, env) {
  if (!env.GITHUB_TOKEN || !env.REPO) return answer({ error: "not_set_up" }, 503);
  const size = Number(request.headers.get("content-length") || 0);
  if (size > MAX_BYTES) return answer({ error: "too_big" }, 413);
  const text = await request.text();
  if (text.length > MAX_BYTES) return answer({ error: "too_big" }, 413);
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    return answer({ error: "bad_request" }, 400);
  }
  const code = String(body.reference || "");
  const key = String(body.key || "");
  if (!CODE.test(code) || !KEY.test(key) || typeof body.bundle !== "object" || body.bundle === null) return answer({ error: "bad_request" }, 400);

  // Not too many: per address and in all, this hour.
  if (env.LIMITS) {
    const hour = new Date().toISOString().slice(0, 13);
    const ip = request.headers.get("cf-connecting-ip") || "?";
    const mine = `ip:${await sha(ip)}:${hour}`;
    const all = `all:${hour}`;
    const [n, total] = await Promise.all([env.LIMITS.get(mine), env.LIMITS.get(all)]);
    if (Number(n || 0) >= PER_HOUR_IP || Number(total || 0) >= PER_HOUR_ALL) return answer({ error: "too_many" }, 429);
    await Promise.all([
      env.LIMITS.put(mine, String(Number(n || 0) + 1), { expirationTtl: 7200 }),
      env.LIMITS.put(all, String(Number(total || 0) + 1), { expirationTtl: 7200 }),
    ]);
  }

  const folder = `reports/${code}`;
  // The package first: a code that is taken already gives 409, and the app makes a new one.
  const put = await gh(env, "PUT", `/repos/${env.REPO}/contents/${folder}/${code}.json`, {
    message: `${code}: package`,
    content: b64(new TextEncoder().encode(JSON.stringify(body.bundle, null, 2))),
  });
  if (put.status === 422) return answer({ error: "code_taken" }, 409);
  if (!put.ok) return answer({ error: "github", status: put.status }, 502);

  let shot = "";
  const image = body.image;
  if (image && typeof image.data === "string" && /^image\/(jpeg|png|webp)$/.test(String(image.type || ""))) {
    const ext = image.type.split("/")[1].replace("jpeg", "jpg");
    const res = await gh(env, "PUT", `/repos/${env.REPO}/contents/${folder}/screenshot.${ext}`, { message: `${code}: screenshot`, content: image.data });
    if (res.ok) shot = `screenshot.${ext}`;
  }

  const bundle = body.bundle;
  const message = clip(String(bundle.message || body.message || ""), 4000);
  const versions = bundle.versions || {};
  const lines = Array.isArray(bundle.timeline) ? bundle.timeline.slice(-40).map((l) => clip(String(l), 300)) : [];
  const failed = Array.isArray(body.selftest) ? body.selftest.slice(0, 10).map((l) => `- ${clip(String(l), 200)}`) : [];
  const base = `https://github.com/${env.REPO}/blob/HEAD/${folder}`;
  const issueBody = [
    `**${code}**`,
    "",
    message || "_(ingen tekst)_",
    "",
    `EV Planner ${versions.ev_planner || "?"} · Home Assistant ${versions.home_assistant || "?"} · ${bundle.language || "?"}${body.full_log ? " · fuld log" : ""}`,
    "",
    `Pakke: [${code}.json](${base}/${code}.json)${shot ? ` · Skærmbillede: [${shot}](${base}/${shot})` : ""}`,
    ...(shot ? ["", `![skærmbillede](${base}/${shot}?raw=true)`] : []),
    ...(failed.length ? ["", "Test opsætning:", ...failed] : []),
    ...(lines.length ? ["", "<details><summary>Tidslinje</summary>", "", "```", ...lines, "```", "</details>"] : []),
    "",
    `<!-- evp-key:${await sha(key)} -->`,
  ].join("\n");
  const issue = await gh(env, "POST", `/repos/${env.REPO}/issues`, { title: `${code}: ${clip(message.split("\n")[0], 70) || "Hjælp"}`, body: issueBody, labels: ["help"] });
  if (!issue.ok) return answer({ error: "github", status: issue.status }, 502);
  const made = await issue.json();
  if (env.LIMITS) await env.LIMITS.put(`code:${code}`, JSON.stringify({ issue: made.number, key: await sha(key) }));
  return answer({ ok: true, reference: code, issue: made.number });
}

/* ---------- the developer's answers */

async function reply(url, env) {
  if (!env.GITHUB_TOKEN || !env.REPO) return answer({ error: "not_set_up" }, 503);
  const code = String(url.searchParams.get("reference") || "");
  const key = String(url.searchParams.get("key") || "");
  if (!CODE.test(code) || !KEY.test(key)) return answer({ error: "bad_request" }, 400);
  const hash = await sha(key);
  let number = null;
  const known = env.LIMITS ? await env.LIMITS.get(`code:${code}`) : null;
  if (known) {
    const k = JSON.parse(known);
    if (k.key !== hash) return answer({ error: "not_found" }, 404);
    number = k.issue;
  } else {
    const found = await gh(env, "GET", `/search/issues?q=${encodeURIComponent(`repo:${env.REPO} in:title ${code}`)}`);
    const items = found.ok ? (await found.json()).items || [] : [];
    const hit = items.find((i) => String(i.title || "").startsWith(code) && String(i.body || "").includes(`evp-key:${hash}`));
    if (!hit) return answer({ error: "not_found" }, 404);
    number = hit.number;
  }
  const [issueRes, commentsRes] = await Promise.all([
    gh(env, "GET", `/repos/${env.REPO}/issues/${number}`),
    gh(env, "GET", `/repos/${env.REPO}/issues/${number}/comments?per_page=50`),
  ]);
  if (!issueRes.ok || !commentsRes.ok) return answer({ error: "github" }, 502);
  const issue = await issueRes.json();
  const comments = await commentsRes.json();
  const replies = comments
    .filter((c) => ANSWERS.has(c.author_association))
    .map((c) => ({ at: c.created_at, text: clip(String(c.body || ""), 4000) }));
  return answer({ reference: code, state: issue.state, replies });
}

/* ---------- small things */

function gh(env, method, path, body) {
  return fetch(`https://api.github.com${path}`, {
    method,
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      accept: "application/vnd.github+json",
      "x-github-api-version": "2022-11-28",
      "user-agent": "evp-help-worker",
      ...(body ? { "content-type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
}

function answer(value, status = 200) {
  return new Response(value === null ? null : JSON.stringify(value), {
    status,
    headers: {
      "content-type": "application/json",
      "access-control-allow-origin": "*",
      "access-control-allow-methods": "GET, POST, OPTIONS",
      "access-control-allow-headers": "content-type",
    },
  });
}

async function sha(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function b64(bytes) {
  let out = "";
  for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(out);
}

function clip(text, n) {
  return text.length > n ? `${text.slice(0, n - 1)}…` : text;
}
