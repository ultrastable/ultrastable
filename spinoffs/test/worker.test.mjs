// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
import test from "node:test";
import assert from "node:assert/strict";
import bundle from "../registry.js";
import { handle, cleanDomain, runChecks } from "../worker.js";
import { readFileSync } from "node:fs";

// DEPTH-1 retired every shallow app from the live bundle; the serving mechanics are still tested against those apps as fixtures.
const fixture = JSON.parse(readFileSync(new URL("./fixture-apps.json", import.meta.url), "utf8"));
Object.assign(bundle.apps, fixture.apps);
Object.assign(bundle.boards, fixture.boards);
bundle.retired.splice(0, bundle.retired.length, "retired-fixture");

const fakeFetch = async (url, o = {}) => {
  const u = String(url);
  if (u.startsWith("https://cloudflare-dns.com")) return Response.json({ Answer: u.includes("_dmarc") ? [] : [{ data: '"v=spf1 -all"' }] });
  if (u.endsWith("/.well-known/security.txt")) return new Response("Contact: mailto:a@b.c");
  if (u.startsWith("http://")) return new Response("", { status: 301, headers: { location: "https://example.org/" } });
  return new Response('<a href="/privacy">Privacy</a>', { headers: { "strict-transport-security": "max-age=1" } });
};

test("domain validation rejects ips, ports, paths and private names", () => {
  assert.equal(cleanDomain("https://Example.org/x?y"), "example.org");
  for (const bad of ["127.0.0.1", "localhost", "a.local", "example.org:8080", "", "x"]) assert.equal(cleanDomain(bad), null);
});

test("checks report pass, fail and unknown", async () => {
  const r = await runChecks("example.org", ["https", "hsts", "security-txt", "spf", "dmarc", "privacy", "terms"], fakeFetch);
  assert.equal(r.https.pass, true); assert.equal(r.hsts.pass, true); assert.equal(r["security-txt"].pass, true);
  assert.equal(r.spf.pass, true); assert.equal(r.dmarc.pass, false); assert.equal(r.privacy.pass, true); assert.equal(r.terms.pass, false);
});

test("serves the page, rejects unknown hosts and bad domains, answers metrics without a DB", async () => {
  assert.equal((await handle(new Request("https://blindspot.ultrastable.app/"), {})).status, 200);
  assert.equal((await handle(new Request("https://nope.ultrastable.app/"), {})).status, 404);
  assert.equal((await handle(new Request("https://ultrastable.app/"), {})).status, 404);
  const bad = await handle(new Request("https://blindspot.ultrastable.app/api/check?domain=127.0.0.1"), {});
  assert.equal(bad.status, 400);
  assert.equal((await bad.json()).code, "bad_domain");
  const m = await (await handle(new Request("https://blindspot.ultrastable.app/api/metrics"), {})).json();
  assert.equal(m.uses_7d, 0);
});

test("a check works end to end without a DB and stores nothing readable", async () => {
  const res = await handle(new Request("https://blindspot.ultrastable.app/api/check", { method: "POST", body: JSON.stringify({ domain: "example.org" }) }), {}, fakeFetch);
  const j = await res.json();
  assert.equal(j.ok, true); assert.equal(j.missing, 3); assert.ok(j.results.every(x => typeof x.title === "string"));
});

test("serves the IndexNow key file on an app host", async () => {
  const r = await handle(new Request("https://blindspot.ultrastable.app/ultrastable-indexnow-7f3a9c2e4b1d.txt"), {});
  assert.equal(await r.text(), "ultrastable-indexnow-7f3a9c2e4b1d");
});

test("a status board serves its facts with no database, no input and a freshness metric", async () => {
  const slug = Object.keys(bundle.apps).find(k => bundle.apps[k].archetype === "status-board");
  assert.ok(slug, "the loop has launched at least one board");
  const h = `https://${slug}.ultrastable.app`;
  const r = await handle(new Request(h + "/"), {});
  assert.equal(r.status, 200);
  const html = await r.text();
  assert.ok(html.includes(bundle.apps[slug].name)); assert.match(html, /<table/); assert.doesNotMatch(html, /<form/);
  const b = await (await handle(new Request(h + "/api/board"), {})).json();
  assert.ok(b.rows.length >= 1 && typeof b.source === "string");
  const m = await (await handle(new Request(h + "/api/metrics"), {})).json();
  assert.equal(typeof m.board_age_hours, "number");
  assert.equal((await handle(new Request(h + "/api/check?domain=example.org"), {})).status, 404);  // a board takes no input
});

test("CHILD-LINK-1: every live spinoff answers the child health contract for its parent", async () => {
  for (const slug of Object.keys(bundle.apps)) {
    if (bundle.retired.includes(slug)) continue;
    const r = await handle(new Request("https://" + slug + ".ultrastable.app/health"), {});
    assert.equal(r.status, 200, slug); const j = await r.json();
    assert.equal(j.ok, true); assert.equal(j.child, slug); assert.equal(j.parent, "ultrastable"); assert.equal(j.level, 1);
  }
  assert.equal((await handle(new Request("https://nope.ultrastable.app/health"), {})).status, 404, "an unknown child has no health");
});

test("curated-list serves items, manifest, metrics and escapes markup (DIRECTED-LAUNCH-1)", async () => {
  const base = "https://curated-fixture.ultrastable.app";
  const page = await (await handle(new Request(base + "/"), {})).text();
  assert.match(page, /Curated Fixture/); assert.doesNotMatch(page, /<b>x<\/b>/); assert.match(page, /&lt;b&gt;x&lt;\/b&gt;/);
  const items = await (await handle(new Request(base + "/api/items"), {})).json();
  assert.equal(items.items.length, 2);
  const m = await (await handle(new Request(base + "/.well-known/ultrastable.json"), {})).json();
  assert.equal(m.url, base + "/"); assert.equal(m.discoverable, true);
  assert.equal((await (await handle(new Request(base + "/api/metrics"), {})).json()).items, 2);
  assert.equal((await handle(new Request(base + "/nope"), {})).status, 404);
  assert.equal((await handle(new Request(base + "/health"), {})).status, 200);
});
