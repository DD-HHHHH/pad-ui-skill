// Scoped, read-only exporter. No write calls, automatic downloads or library traversal.
figma.showUI(__html__, { width: 464, height: 556, themeColors: true });
let working = false,
  cancelled = false;
const checkProgress = () => ensure(!cancelled, "已取消，未保存不完整的数据");
function chooseRoots(key) {
  if (key === "all") return PAD.roots;
  if (own(PAD.pages, key)) return PAD.roots.filter((r) => r.namespace === key);
  ensure(knownRoot.has(key), "不在收录范围的入口");
  return [knownRoot.get(key)];
}
async function checkedRoots(chosen) {
  const indexes = new Map();
  const pages = new Set(chosen.map((r) => r.namespace));
  for (const ns of pages) {
    const page = await readPage(ns);
    // Compare top-level membership and order. Never traverse additional branches.
    const actual = page.children.filter((n) => !blocked(n));
    const expected = PAD.roots.filter((r) => r.namespace === ns);
    ensure(
      actual.length === expected.length &&
        actual.every(
          (n, i) => n.id === expected[i].id && n.name === expected[i].name,
        ),
      "一级入口或顺序已变化，请先复核范围 " + page.name,
    );
    for (const n of actual) indexes.set(n.id, n);
  }
  return indexes;
}
async function exportRows(key) {
  const chosen = chooseRoots(key);
  const selected = await checkedRoots(chosen);
  const all = chosen.reduce((x, n) => x + n.rows, 0);
  let delivered = 0;
  figma.ui.postMessage({
    type: "start",
    data: {
      format: "pad-layer-stream-1",
      fileKey: PAD.fileKey,
      edition: PAD.edition,
      roots: chosen.map((n) => n.id),
    },
  });
  for (const root of chosen) {
    const n = selected.get(root.id);
    belongs(n, root.namespace, root.id, false);
    const next = reader([n]);
    let more = true,
      count = 0;
    while (more) {
      checkProgress();
      const chunk = await next(180);
      checkProgress();
      count += chunk.rows.length;
      delivered += chunk.rows.length;
      ensure(
        count <= root.rows && chunk.rows.length,
        "图层数量变化 " + root.name,
      );
      figma.ui.postMessage({
        type: "part",
        data: { root: root.id, chunk },
        complete: delivered,
        total: all,
      });
      more = chunk.more;
    }
    ensure(count === root.rows, "子树数量不符 " + root.name);
  }
  ensure(all === delivered, "范围不完整");
  figma.ui.postMessage({ type: "end", data: { end: delivered } });
}
async function exportLocal() {
  const hashes = Object.keys(PAD.media);
  const allowed = hashes.map((h) => knownRoot.get(PAD.media[h].root));
  await checkedRoots(allowed);
  figma.ui.postMessage({
    type: "images",
    data: {
      format: "pad-local-images-1",
      fileKey: PAD.fileKey,
      edition: PAD.edition,
    },
  });
  let count = 0;
  for (const hash of hashes) {
    checkProgress();
    const r = PAD.media[hash];
    const n = await figma.getNodeByIdAsync(r.node);
    belongs(n, r.namespace, r.root, false);
    ensure(
      ["fills", "strokes"].some(
        (k) =>
          Array.isArray(n[k]) &&
          n[k].some((f) => f.type === "IMAGE" && f.imageHash === hash),
      ),
      "图片来源发生变化 " + r.node,
    );
    const image = figma.getImageByHash(hash);
    ensure(image, "原图片不可读 " + r.node);
    const bytes = await image.getBytesAsync();
    checkProgress();
    ensure(bytes.length === r.bytes, "图片内容已变化 " + r.node);
    figma.ui.postMessage({
      type: "image",
      hash,
      bytes,
      complete: ++count,
      total: hashes.length,
    });
  }
  figma.ui.postMessage({ type: "images-end" });
}
figma.ui.onmessage = async (m) => {
  if (!m) return;
  if (m.type === "options") {
    figma.ui.postMessage({
      type: "options",
      roots: PAD.roots,
      pages: PAD.pages,
    });
    return;
  }
  if (m.type === "cancel") {
    cancelled = true;
    return;
  }
  if (working || m.type !== "export") return;
  working = true;
  cancelled = false;
  try {
    confirmFile(m.fileKey);
    if (m.key === "media") await exportLocal();
    else await exportRows(m.key);
  } catch (error) {
    send("error", String(error));
  } finally {
    working = false;
  }
};
