// Run with: npm test
import assert from "node:assert/strict";
import test from "node:test";

process.env.NODE_ENV = "production";
const config = (await import("../next.config.mjs")).default;
const all = async () => {
  const rules = (await config.headers?.()) ?? [];
  const rule = rules.find((r) => r.source === "/:path*");
  return Object.fromEntries((rule?.headers ?? []).map((h) => [h.key.toLowerCase(), h.value]));
};
const policy = async () =>
  Object.fromEntries(((await all())["content-security-policy"] ?? "").split(";").map((d) => {
    const [name, ...values] = d.trim().split(/\s+/);
    return [name, values];
  }));

test("no other site can show this one inside a frame", async () => {
  assert.equal((await all())["x-frame-options"], "DENY");
  assert.deepEqual((await policy())["frame-ancestors"], ["'none'"]);
});

test("scripts, forms and connections stay on this site", async () => {
  const p = await policy();
  assert.deepEqual(p["default-src"], ["'self'"]);
  assert.ok(!p["script-src"].some((s) => s === "'unsafe-eval'" || s === "*" || s.startsWith("http")));
  assert.deepEqual(p["form-action"], ["'self'"]);
  assert.deepEqual(p["base-uri"], ["'self'"]);
  assert.deepEqual(p["object-src"], ["'none'"]);
  assert.deepEqual(p["connect-src"], ["'self'", "https://*.cartocdn.com"]);
});

test("the map may start its worker and draw its icons", async () => {
  const p = await policy();
  assert.ok(p["worker-src"].includes("blob:"));
  for (const s of ["data:", "blob:"]) assert.ok(p["img-src"].includes(s));
});

test("addresses with invitation tokens are not passed on, and types are not guessed", async () => {
  const h = await all();
  assert.equal(h["referrer-policy"], "strict-origin-when-cross-origin");
  assert.equal(h["x-content-type-options"], "nosniff");
  assert.equal(config.poweredByHeader, false);
});
