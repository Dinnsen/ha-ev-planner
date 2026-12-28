/* The Lab's planning in a worker, so the page stays smooth while Python plans the week.
   Messages in: {type: "boot", base} once, then {type: "run", id, text}. Out: {type: "ready"} | {type: "failed", error}
   | {type: "result", id, text}. */

import { bootPython, cdnLoader } from "./core.js";

let python = null;

async function fetchText(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  return response.text();
}

self.onmessage = async (event) => {
  const message = event.data || {};
  if (message.type === "boot") {
    try {
      python = await bootPython({ loadPyodide: await cdnLoader(), fetchText, base: message.base });
      self.postMessage({ type: "ready" });
    } catch (err) {
      self.postMessage({ type: "failed", error: String(err && err.message ? err.message : err) });
    }
    return;
  }
  if (message.type === "run") {
    let text;
    try {
      text = python ? python.runJson(message.text) : JSON.stringify({ error: "not ready" });
    } catch (err) {
      text = JSON.stringify({ error: String(err) });
    }
    self.postMessage({ type: "result", id: message.id, text });
  }
};
