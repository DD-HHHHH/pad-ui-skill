import test from "node:test";
import assert from "node:assert/strict";
import { matchRequest } from "../core/match.mjs";
import { describe, supported } from "../packages/shared/model.mjs";
import { compareGeometry } from "../validation/geometry.mjs";
test("all supported kinds produce a descriptor", () => {
  for (const kind of supported)
    assert.ok(describe({ id: "x", kind, props: { label: "Example" } }).tag);
});
test("unknown kind fails instead of pretending", () =>
  assert.throws(() => describe({ id: "x", kind: "unknown" })));
test("shared event behavior", () => {
  let seen;
  const d = describe(
    { id: "x", kind: "checkbox" },
    { onChange: (...x) => (seen = x) },
  );
  d.children[0].attrs.onChange({ target: { type: "checkbox", checked: true } });
  assert.deepEqual(seen, ["x", true]);
});
test("matcher fails closed and checks business slots", () => {
  const catalog = [
    {
      namespace: "test",
      nodeId: "1",
      name: "Button",
      state: "default",
      evidence: "fixture",
      slots: ["label"],
    },
  ];
  const req = {
    components: [{ id: "b", name: "button", businessSlots: { label: "OK" } }],
  };
  assert.equal(matchRequest(req, catalog).blockers.length, 1);
  assert.equal(
    matchRequest(req, catalog, [{ namespace: "test", nodeId: "1" }]).components
      .length,
    1,
  );
  req.components[0].businessSlots = { color: "red" };
  assert.equal(
    matchRequest(req, catalog, [{ namespace: "test", nodeId: "1" }]).blockers[0]
      .reason,
    "unapproved-slot",
  );
});
test("geometry failure and tolerance", () => {
  const a = [{ id: "x", x: 0, y: 0, width: 10, height: 10 }];
  assert.equal(compareGeometry(a, [{ ...a[0], width: 11 }]).pass, true);
  assert.equal(compareGeometry(a, [{ ...a[0], width: 12 }]).pass, false);
  assert.equal(compareGeometry(a, []).pass, false);
});

test("source identity cannot collide through namespace punctuation", () => {
  const catalog = [
    {
      namespace: "a:b",
      nodeId: "c",
      name: "Button",
      evidence: "fixture",
      slots: [],
    },
  ];
  const req = { components: [{ id: "x", name: "Button" }] };
  assert.equal(
    matchRequest(req, catalog, [{ namespace: "a", nodeId: "b:c" }]).components
      .length,
    0,
  );
});
test("explicit node ID requires its namespace", () => {
  const catalog = [
    {
      namespace: "a",
      nodeId: "1",
      name: "Button",
      evidence: "fixture",
      slots: [],
    },
  ];
  assert.equal(
    matchRequest({ components: [{ id: "x", nodeId: "1" }] }, catalog, catalog)
      .components.length,
    0,
  );
});
test("prototype slot injection is rejected", () => {
  const catalog = [
    {
      namespace: "a",
      nodeId: "1",
      name: "Button",
      evidence: "fixture",
      slots: ["__proto__"],
    },
  ];
  const req = JSON.parse(
    '{"components":[{"id":"x","name":"Button","businessSlots":{"__proto__":"bad"}}]}',
  );
  assert.equal(matchRequest(req, catalog, catalog).components.length, 0);
});

test("geometry detects duplicate, extra, invalid and vacuous measurements", () => {
  const item = { id: "layer", x: -4, y: 0, width: 10, height: 0 };
  const rows = [item];
  for (const [a, b] of [
    [[], []],
    [[item, item], rows],
    [rows, [item, item]],
    [rows, [item, { ...item, id: "extra" }]],
    [rows, [{ ...item, height: -0.5 }]],
    [rows, [{ ...item, y: Infinity }]],
    [[{ ...item, id: "" }], [{ ...item, id: "" }]],
  ])
    assert.equal(compareGeometry(a, b).pass, false);
  assert.equal(compareGeometry(rows, rows).pass, true);
  assert.throws(() => compareGeometry(rows, rows, -1));
});
