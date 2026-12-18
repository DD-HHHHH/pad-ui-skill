import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const read = (path) =>
  readFileSync(new URL("../" + path, import.meta.url), "utf8");
const shared = read("tools/figma-scope.js"),
  native = read("packages/figma/code.js");
const source = {
  fileKey: "local-test",
  edition: "e".repeat(64),
  pages: { drafts: ["1:1", "UI Design"], components: ["2:1", "UI KIT"] },
  roots: [
    { namespace: "drafts", id: "1:2", name: "Tasks", rows: 4 },
    { namespace: "components", id: "2:2", name: "Buttons", rows: 3 },
  ],
  excluded: "1:99",
  sources: {
    "1:3": ["FRAME", "drafts", "1:2", "a".repeat(64)],
    "1:4": ["INSTANCE", "drafts", "1:2", "b".repeat(64)],
    "2:3": ["COMPONENT", "components", "2:2", "c".repeat(64)],
  },
};
function basePlan() {
  return {
    fileKey: source.fileKey,
    edition: source.edition,
    namespace: "drafts",
    layoutId: "1:3",
    layoutRoot: "1:2",
    layoutName: "Tasks",
    layoutSize: [768, 1150],
    layoutRecordSha256: "a".repeat(64),
    name: "Output",
    items: [
      {
        id: "a",
        targetId: "1:4",
        targetPath: [0],
        targetMasterId: "1:7",
        targetRecordSha256: "b".repeat(64),
        allowSwap: true,
        sourceNamespace: "components",
        sourceRoot: "2:2",
        componentId: "2:3",
        componentSize: [80, 32],
        componentName: "Primary",
        state: "default",
        recordSha256: "c".repeat(64),
        variant: { style: "light" },
        textSlots: { Label: "Submit" },
        textIds: { Label: "2:4" },
      },
    ],
  };
}
function host() {
  const rows = new Map(),
    messages = [],
    loads = [];
  function node(type, id, name, parent, other = {}) {
    const n = {
      type,
      id,
      name,
      parent,
      visible: true,
      opacity: 1,
      children: [],
      ...other,
    };
    rows.set(id, n);
    if (parent) parent.children.push(n);
    n.findAll = (fn) =>
      n.children.flatMap((k) => [k, ...k.findAll(() => true)]).filter(fn);
    return n;
  }
  const page = node("PAGE", "1:1", "UI Design"),
    kit = node("PAGE", "2:1", "UI KIT");
  const section = node("SECTION", "1:2", "Tasks", page),
    group = node("FRAME", "2:2", "Buttons", kit);
  const layout = node("FRAME", "1:3", "Tasks", section, {
    width: 768,
    height: 1150,
  });
  const current = { id: "1:7" },
    original = node("INSTANCE", "1:4", "Entry", layout, {
      getMainComponentAsync: async () => current,
    });
  const master = node("COMPONENT", "2:3", "Primary", group, {
    width: 80,
    height: 32,
    variantProperties: { style: "light" },
  });
  const slot = node("TEXT", "2:4", "Label", master, {
    characters: "Original",
    fontName: { family: "Inter", style: "Regular" },
  });
  let frame = null,
    instance = null,
    field = null,
    failFontAt = 0;
  layout.clone = () => {
    frame = node("FRAME", "3:1", "Tasks", section, {
      width: 768,
      height: 1150,
    });
    frame.remove = () => {
      frame.removed = true;
      frame.parent.children = frame.parent.children.filter((c) => c !== frame);
    };
    let link = current;
    instance = node("INSTANCE", "3:2", "Copy", frame, {
      getMainComponentAsync: async () => link,
      swapComponent: (m) => {
        link = m;
        field = node("TEXT", "3:3", "Label", instance, {
          fontName: slot.fontName,
          characters: "Original",
        });
      },
    });
    return frame;
  };
  page.appendChild = (f) => {
    f.parent.children = f.parent.children.filter((x) => x !== f);
    page.children.push(f);
    f.parent = page;
  };
  const figma = {
    fileKey: source.fileKey,
    currentPage: page,
    showUI() {},
    ui: { postMessage: (m) => messages.push(m) },
    getNodeByIdAsync: async (id) => rows.get(id),
    mixed: Symbol(),
    loadFontAsync: async (value) => {
      loads.push(value);
      if (loads.length === failFontAt) throw Error("Font changed");
    },
    viewport: { center: { x: 500, y: 500 }, scrollAndZoomIntoView() {} },
  };
  vm.runInNewContext(shared + "\n" + native, {
    figma,
    __html__: "",
    PAD: source,
  });
  return {
    figma,
    layout,
    section,
    slot,
    master,
    original,
    page,
    failAfterCopy: () => {
      failFontAt = 2;
    },
    get frame() {
      return frame;
    },
    get field() {
      return field;
    },
    async execute(plan = basePlan()) {
      await figma.ui.onmessage({
        type: "generate",
        fileKey: source.fileKey,
        plan: JSON.stringify(plan),
      });
      return messages.at(-1);
    },
  };
}
test("native: only changes the cloned instance, within the source file", async () => {
  const h = host(),
    reply = await h.execute({ ready: true, outputs: { figma: basePlan() } });
  assert.equal(reply.type, "result", reply.message);
  assert.equal(h.field.characters, "Submit");
  assert.equal(h.slot.characters, "Original");
  assert.equal(h.page.selection[0], h.frame);
  assert.equal(h.layout.name, "Tasks");
  assert.equal(h.section.children.length, 1);
  assert.equal(h.layout.children[0], h.original);
});
test("native: wrong file, parent, edition, hidden node or unavailable font blocks before clone", async () => {
  for (const change of [
    (h, p) => (p.edition = "stale"),
    (h, p) => (h.figma.fileKey = "other"),
    (h, p) => (h.section.name = "Section 3"),
    (h, p) => (p.items[0].targetPath = [1]),
    (h, p) => (p.items[0].componentKey = "external"),
    (h, p) => (h.original.visible = false),
    (h, p) => (h.slot.hasMissingFont = true),
    (h, p) => (h.slot.fontName = h.figma.mixed),
    (h, p) => (p.items[0].recordSha256 = "d".repeat(64)),
    (h, p) => (p.items[0].allowSwap = false),
    (h, p) => (p.items[0].textIds.Label = "2:14"),
    (h, p) => p.items.push(p.items[0]),
    (h, p) => (h.master.variantProperties.style = "dark"),
    (h, p) => (p.items[0].componentId = "1:99"),
  ]) {
    const h = host(),
      p = basePlan();
    change(h, p);
    assert.equal((await h.execute(p)).type, "error", String(change));
    assert.equal(h.frame, null);
  }
});
test("native: failed editing removes its own clone and preserves the source", async () => {
  const h = host();
  h.failAfterCopy();
  assert.equal((await h.execute()).type, "error");
  assert.equal(h.frame.removed, true);
  assert.equal(h.page.children.length, 1);
  assert.equal(h.section.children[0], h.layout);
  assert.equal(h.slot.characters, "Original");
});
