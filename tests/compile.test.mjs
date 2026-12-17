import test from "node:test";
import assert from "node:assert/strict";
import { compileRequest } from "../core/compile.mjs";
import { compileHTML } from "../core/html-renderer.mjs";

// Synthetic unit fixtures only. No review of an actual design is implied.
const layout = {
  namespace: "drafts",
  nodeId: "1:3",
  state: "normal",
  recordSha256: "a".repeat(64),
  variant: {},
};
const btn = {
  namespace: "components",
  nodeId: "2:3",
  state: "default",
  recordSha256: "b".repeat(64),
  variant: { size: "L", tone: "light" },
};
const proof = {
  fileKey: "same-file",
  edition: "c".repeat(64),
  name: "Synthetic",
  evidence: "fixture",
  root: "1:2",
  page: "1:1",
  size: [144, 40],
};
const sources = [
  { ...layout, ...proof, kind: "FRAME" },
  { ...btn, ...proof, kind: "COMPONENT", textIds: { Text: "2:4" } },
];
const catalog = [
  { ...btn, name: "Button", evidence: "synthetic", slots: ["caption"] },
];
const approvals = sources.map((x) => ({
  ...x,
  slots: ["caption"],
  mappingSha256: "d".repeat(64),
  reviewedBy: "test fixture",
  reviewEvidence: "synthetic only",
}));
const request = {
  layout,
  outputs: ["figma", "react", "vue"],
  components: [{ id: "b", name: "Button", businessSlots: { caption: "Save" } }],
};
const flags = {
  webReviewed: true,
  webEvidence: "fixture",
  figmaReviewed: true,
  figmaEvidence: "fixture",
};
const placement = {
  targetId: "1:4",
  targetPath: [0],
  componentId: btn.nodeId,
  targetMasterId: btn.nodeId,
  targetRecordSha256: "e".repeat(64),
  sourceNamespace: btn.namespace,
};
const maps = [
  {
    ...layout,
    ...flags,
    webTree: {
      id: "page",
      kind: "layout",
      children: [
        {
          id: "row",
          kind: "layout",
          props: { layout: "row" },
          children: [{ component: "b" }],
        },
      ],
    },
    figmaPlacements: { b: placement },
  },
  {
    ...btn,
    ...flags,
    kind: "button",
    componentId: btn.nodeId,
    webSlots: { caption: "label" },
    figmaSlots: { caption: "Text" },
  },
];
const compile = (r = request, m = maps, s = sources) =>
  compileRequest(r, catalog, approvals, m, s);
test("one file can bind a UI KIT master in an application layout", () => {
  const r = compile();
  assert.equal(r.ready, true);
  assert.equal(
    r.outputs.web.components[0].children[0].children[0].props.label,
    "Save",
  );
  assert.equal(r.outputs.figma.items[0].textSlots.Text, "Save");
  assert.equal(r.outputs.figma.items[0].targetId, "1:4");
  assert.equal(r.outputs.figma.items[0].sourceNamespace, btn.namespace);
  assert.equal(
    r.outputs.figma.items[0].recordSha256,
    r.plan.components[0].source.recordSha256,
  );
});
test("missing approval or source verification cannot emit", () => {
  assert.equal(
    compileRequest(request, catalog, [], maps, sources).outputs,
    null,
  );
  assert.equal(compileRequest(request, catalog, approvals, maps).outputs, null);
});
test("missing implementation cannot emit", () =>
  assert.equal(compile(request, []).outputs, null));
test("invalid or incomplete placements fail", () => {
  for (const figmaPlacements of [
    {},
    { b: { ...placement, componentId: "9:1" } },
    { b: { ...placement, targetMasterId: "1:0" } },
    { b: placement, b2: placement },
  ]) {
    assert.equal(
      compile(request, [{ ...maps[0], figmaPlacements }, maps[1]]).outputs,
      null,
    );
  }
});
test("missing or repeated placement blocks the whole output", () => {
  for (const webTree of [
    null,
    {
      id: "page",
      kind: "layout",
      children: [{ component: "b" }, { component: "b" }],
    },
  ]) {
    assert.equal(
      compile(request, [{ ...maps[0], webTree }, maps[1]]).outputs,
      null,
    );
  }
});
test("duplicate request IDs fail", () =>
  assert.equal(
    compile({
      ...request,
      components: [...request.components, ...request.components],
    }).outputs,
    null,
  ));
test("mistyped slots fail", () =>
  assert.equal(
    compile({
      ...request,
      components: [
        {
          ...request.components[0],
          businessSlots: { caption: ["not a label"] },
        },
      ],
    }).outputs,
    null,
  ));
test("Figma-only does not need web tree", () =>
  assert.equal(
    compile({ ...request, outputs: ["figma"] }, [
      { ...maps[0], webTree: null },
      maps[1],
    ]).ready,
    true,
  ));
test("external and stale masters cannot emit", () => {
  assert.equal(
    compile(request, [maps[0], { ...maps[1], componentKey: "external" }]).ready,
    false,
  );
  for (const part of [
    { fileKey: "another-file" },
    { edition: "f".repeat(64) },
    { state: "disabled", variant: { size: "S" } },
  ]) {
    assert.equal(
      compile(request, maps, [sources[0], { ...sources[1], ...part }]).ready,
      false,
    );
  }
});
test("mismatched state, variant or evidence flag cannot emit", () => {
  const item = request.components[0];
  for (const prop of [{ state: "inactive" }, { variant: { size: "S" } }])
    assert.equal(
      compile({ ...request, components: [{ ...item, ...prop }] }).ready,
      false,
    );
  assert.equal(
    compile({
      ...request,
      components: [{ ...item, variant: { tone: "light", size: "L" } }],
    }).ready,
    true,
  );
  for (const prop of [
    { webReviewed: "true" },
    { figmaEvidence: " " },
    { figmaReviewed: 1 },
  ])
    assert.equal(
      compile(request, [maps[0], { ...maps[1], ...prop }]).ready,
      false,
    );
});
test("standalone HTML escapes input, embeds CSS and includes the original plan", () => {
  const item = {
    ...request.components[0],
    businessSlots: { caption: "<script>example</script>" },
  };
  const r = compileHTML(
    { ...request, outputs: ["html"], components: [item] },
    catalog,
    approvals,
    maps,
    sources,
  );
  assert.ok(r.ready);
  assert.match(r.outputs.html, /&lt;script&gt;example/);
  assert.doesNotMatch(r.outputs.html, /@import|<script>example/);
  assert.match(r.outputs.html, /--pad-primary: #F98514/);
  assert.deepEqual(r.plan.outputs, ["html"]);
});
