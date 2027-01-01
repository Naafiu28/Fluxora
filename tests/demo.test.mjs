// Runs the same contract as the Python server against the in-browser demo: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { ahead, createDemo } from "../web/demo.js";

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const data = read("../fluxora/demo_data.json");
const has = (row, want) => Object.entries(want).every(([k, v]) => row[k] === v);
const days = (v) => (typeof v === "string" && /^@-?\d+$/.test(v) ? ahead(Number(v.slice(1))) : v);

test("the browser demo follows the same contract as the server", async () => {
  const api = createDemo(data);
  const tokens = { forged: "made-up" };
  for (const step of read("./contract.json")) {
    const who = step.as;
    if (who && !tokens[who]) {
      const { password } = data.users.find((u) => u.username === who);
      tokens[who] = (await api.request("POST", "/api/auth/login", { username: who, password })).data.token;
    }
    const [method, path] = step.do.split(" ");
    const body = Object.fromEntries(Object.entries(step.body ?? {}).map(([k, v]) => [k, days(v)]));
    let { status, data: out } = await api.request(method, path, body, tokens[who]);
    assert.equal(status, step.want, `${step.say}: ${JSON.stringify(out)}`);
    if ("count" in step) assert.equal(out.length, step.count, step.say);
    if (step.every) assert.ok(out.every((r) => has(r, step.every)), step.say);
    for (const key of Object.keys(step.all ?? {})) assert.ok(out.every((r) => typeof r[key] === "number"), step.say);
    if (step.find) out = out.find((r) => has(r, step.find));
    for (const [k, v] of Object.entries(step.has ?? {})) assert.equal(out[k], v, `${step.say}: ${k}`);
    for (const [k, v] of Object.entries(step.match ?? {})) assert.match(out[k], new RegExp(v), step.say);
  }
});

test("state survives a reload and can be reset", async () => {
  let saved = null;
  const store = { load: () => saved && structuredClone(saved), save: (s) => { saved = structuredClone(s); } };
  const first = createDemo(data, store);
  const { token } = (await first.request("POST", "/api/auth/login", { username: "admin", password: "admin123" })).data;
  await first.request("POST", "/api/invoices/1/pay", {}, token);
  const again = createDemo(data, store);
  assert.equal((await again.request("POST", "/api/invoices/1/pay", {}, token)).status, 409);
  again.reset();
  assert.equal((await again.request("GET", "/api/me", {}, token)).status, 401);
});
