// Offline fake of the plugin's read API over the published Pad snapshot.
// Exercises the real exporter and split_export.py. Does not connect to Figma.
import assert from "node:assert/strict";
import {
  createReadStream,
  readFileSync,
  openSync,
  closeSync,
  writeSync,
  mkdirSync,
  existsSync,
} from "node:fs";
import { createInterface } from "node:readline";
import { join, resolve, sep } from "node:path";
import { gunzipSync, createGunzip } from "node:zlib";
import { spawnSync } from "node:child_process";
import vm from "node:vm";
import { ROOT } from "../tools/offline.mjs";

const dir = resolve(process.argv[2] || join(ROOT, ".private/roundtrip"));
assert.ok(
  dir.startsWith(resolve(ROOT, ".private") + sep) && !existsSync(dir),
  "use a new folder inside .private",
);
mkdirSync(dir, { recursive: true });
function python(args) {
  const run = spawnSync(
    process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"),
    args,
    { cwd: ROOT, encoding: "utf8" },
  );
  assert.equal(run.status, 0, run.stderr || run.stdout);
  return JSON.parse(run.stdout);
}
python([
  "tools/prepare_plugins.py",
  "--export-id",
  "10000000000000000",
  "--out",
  join(dir, "plugin"),
]);
const source = readFileSync(join(dir, "plugin/export/code.js"), "utf8");
const spec = JSON.parse(
  readFileSync(join(ROOT, "standards/figma-link-input.json")),
);
const readZip = (path) =>
  JSON.parse(gunzipSync(readFileSync(join(ROOT, path))));
const vectors = readZip("pad/vectors.json.gz"),
  outlines = readZip("pad/outlines.json.gz");
const mixed = Symbol("mixed"),
  graph = new Map(),
  pages = [];
const section3 = {
  id: spec.excluded[0].node_id,
  type: "SECTION",
  name: "Section 3",
  get children() {
    throw Error("accessed excluded branch");
  },
};
for (const ns of Object.keys(spec.pages)) {
  const stream = createReadStream(
    join(ROOT, "pad/layers", ns + ".jsonl.gz"),
  ).pipe(createGunzip());
  for await (const line of createInterface({ input: stream })) {
    const n = JSON.parse(line),
      e = n.effective;
    if (!e) {
      const page = { id: n.id, type: "PAGE", name: n.name, children: [] };
      pages.push(page);
      graph.set(n.id, page);
      continue;
    }
    const up =
      n.parentId ||
      [n.parentIndex.guid.sessionID, n.parentIndex.guid.localID].join(":");
    const parent = graph.get(up);
    const layer = Object.assign({}, e, {
      parent,
      id: n.id,
      name: n.name,
      children: [],
      variantProperties: e.variants,
      relativeTransform: e.transform,
    });
    for (const [k, v] of Object.entries(layer))
      if (v?.mixed === true) layer[k] = mixed;
    if (layer.type === "INSTANCE")
      layer.getMainComponentAsync = async () =>
        e.master ? { id: e.master } : null;
    if (layer.type === "TEXT") layer.getStyledTextSegments = () => e.segments;
    if (e.pathsHash) layer.vectorPaths = vectors[e.pathsHash];
    if (e.emptyVectorPaths) layer.vectorPaths = [];
    if (e.outlineHash) {
      layer.fillGeometry = outlines[e.outlineHash].fill;
      layer.strokeGeometry = outlines[e.outlineHash].stroke;
    }
    if (e.regions) layer.vectorNetwork = { regions: e.regions };
    parent.children.push(layer);
    graph.set(n.id, layer);
  }
}
pages[0].children.push(section3);
const key = spec.source_file_key;
const streams = [];
let fd, last;
const figma = {
  fileKey: key,
  mixed,
  showUI() {},
  getNodeByIdAsync: async (id) => graph.get(id),
  ui: {
    postMessage: (m) => {
      if (m.type === "error") throw Error(m.message);
      if (m.type === "part" || m.type === "end" || m.type === "start")
        writeSync(fd, JSON.stringify(m.data) + "\n");
      if (m.type === "end") last = m.data.end;
    },
  },
};
vm.runInNewContext(source, { figma, __html__: "" });
for (const ns of Object.keys(spec.pages)) {
  const file = join(dir, ns + ".jsonl");
  streams.push(file);
  fd = openSync(file, "wx");
  try {
    await figma.ui.onmessage({ type: "export", key: ns, fileKey: key });
  } finally {
    closeSync(fd);
  }
  assert.equal(
    last,
    Object.values(spec.pages[ns].types).reduce((a, b) => a + b, 0),
  );
}
const report = python([
  "tools/split_export.py",
  ...streams,
  "--out",
  join(dir, "live"),
]);
assert.ok(report.complete);
assert.equal(report.roots, spec.targets.length);
assert.equal(report.rows, graph.size - 2);
console.log("Scoped offline plugin round trip", JSON.stringify(report));
const equality = python(["tools/compare_export.py", join(dir, "live")]);
assert.ok(equality.pass && equality.compared === report.rows);
console.log(
  "Compared all effective layer fields and geometry",
  JSON.stringify(equality),
);
