// prepare_plugins.py inserts versioned page, root and source metadata before this file.
const knownRoot = new Map(PAD.roots.map((row) => [row.id, row]));
const own = (obj, name) =>
  obj && Object.prototype.hasOwnProperty.call(obj, name);
const validId = (id) => typeof id === "string" && /^\d+:\d+$/.test(id);
const object = (v) => !!v && typeof v === "object" && !Array.isArray(v);
const text = (v) => typeof v === "string" && v.trim().length > 0;
function ensure(value, reason) {
  if (!value) throw Error(reason);
}
function blocked(n) {
  return (
    !n ||
    n.id === PAD.excluded ||
    (n.type === "SECTION" && n.name.trim().toLowerCase() === "section 3")
  );
}
function confirmFile(key) {
  ensure(
    key === PAD.fileKey && (!figma.fileKey || figma.fileKey === PAD.fileKey),
    "请核对原稿链接中的文件键",
  );
}
async function readPage(ns) {
  ensure(own(PAD.pages, ns), "未知来源页");
  const [pageId, name] = PAD.pages[ns];
  const page = await figma.getNodeByIdAsync(pageId);
  ensure(
    page && page.type === "PAGE" && page.name === name,
    "页面 ID 或标题不一致",
  );
  if (typeof page.loadAsync === "function") await page.loadAsync();
  return page;
}
function belongs(node, ns, rootId, visibleOnly) {
  const root = knownRoot.get(rootId);
  ensure(root && root.namespace === ns, "入口不在核对范围内");
  let cur = node;
  while (cur && cur.type !== "PAGE") {
    ensure(!blocked(cur), "已排除的分区");
    if (visibleOnly)
      ensure(cur.visible !== false && cur.opacity !== 0, "不能复用隐藏来源");
    if (cur.parent && cur.parent.type === "PAGE") {
      ensure(cur.id === rootId && cur.name === root.name, "原稿入口发生变化");
      ensure(
        cur.parent.id === PAD.pages[ns][0] &&
          cur.parent.name === PAD.pages[ns][1],
        "源页面不一致",
      );
      return;
    }
    cur = cur.parent;
  }
  throw Error("图层不在允许的页面中");
}
function send(type, message) {
  figma.ui.postMessage({ type, message });
}
figma.skipInvisibleInstanceChildren = false;
