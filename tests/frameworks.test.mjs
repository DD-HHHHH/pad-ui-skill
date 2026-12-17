import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createSSRApp, h } from "vue";
import { renderToString } from "vue/server-renderer";
import { Pad as R } from "../packages/react/index.mjs";
import { Pad as V } from "../packages/vue/index.mjs";
const components = [
  { id: "b", kind: "button", props: { label: "Save" } },
  { id: "i", kind: "input", props: { label: "Name", value: "Sample" } },
  { id: "t", kind: "tag", props: { label: "Ready", tone: "green" } },
];
test("React and Vue render matching component identity and business text", async () => {
  const react = renderToStaticMarkup(
    React.createElement(R, { components, onChange: () => {} }),
  );
  const vue = await renderToString(
    createSSRApp({ render: () => h(V, { components }) }),
  );
  for (const html of [react, vue])
    for (const x of [
      'data-pad-id="b"',
      'data-pad-id="i"',
      'data-pad-id="t"',
      "Save",
      "Sample",
      "Ready",
    ])
      assert.ok(html.includes(x), x);
});
