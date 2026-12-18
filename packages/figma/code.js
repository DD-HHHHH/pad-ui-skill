// Native editable output. Never import a component from another file.
// Original frames are never renamed, edited or detached.
figma.showUI(__html__, { width: 464, height: 510, themeColors: true });
let running = false;
const near = (a, b) =>
  typeof a === "number" && typeof b === "number" && Math.abs(a - b) <= 0.05;
const matchesSize = (n, size) =>
  Array.isArray(size) &&
  size.length === 2 &&
  near(n.width, size[0]) &&
  near(n.height, size[1]);
const sameVariant = (a, b) =>
  object(a) &&
  object(b) &&
  Object.keys(a).length === Object.keys(b).length &&
  Object.keys(a).every((k) => own(b, k) && b[k] === a[k]);
const permittedLabel = (name) =>
  text(name) &&
  !["__proto__", "constructor", "prototype", "〔已脱敏〕"].includes(name);
async function resolveSource(id, kind, ns, root, sha) {
  ensure(validId(id) && own(PAD.sources, id), "来源缺失、隐藏或超出范围");
  const row = PAD.sources[id];
  ensure(
    row[0] === kind && row[1] === ns && row[2] === root && row[3] === sha,
    "节点或记录摘要不匹配",
  );
  const n = await figma.getNodeByIdAsync(id);
  ensure(n && n.type === kind && !n.removed, "Figma 节点已变化 " + id);
  belongs(n, ns, root, true);
  return n;
}
function follow(root, path) {
  ensure(Array.isArray(path) && path.length > 0, "缺少目标路径");
  let cur = root;
  for (const i of path) {
    ensure(
      Number.isInteger(i) &&
        i >= 0 &&
        cur.type !== "INSTANCE" &&
        cur.children &&
        cur.children[i],
      "实例位置已变更",
    );
    cur = cur.children[i];
    ensure(
      !blocked(cur) && cur.visible !== false && cur.opacity !== 0,
      "目标已经隐藏或排除",
    );
  }
  return cur;
}
function onlyText(root, name) {
  const hits = root.findAll((n) => {
    if (n.type !== "TEXT" || n.name !== name) return false;
    let cur = n;
    while (cur && cur.id !== root.id) {
      if (cur.visible === false || cur.opacity === 0 || blocked(cur))
        return false;
      cur = cur.parent;
    }
    return !!cur;
  });
  ensure(hits.length === 1, "未找到唯一可见文字图层 " + name);
  const node = hits[0];
  ensure(
    node.fontName && node.fontName !== figma.mixed && !node.hasMissingFont,
    "混合字体或缺少字体 " + name,
  );
  return node;
}
async function preflight(plan) {
  ensure(
    object(plan) &&
      plan.edition === PAD.edition &&
      plan.fileKey === PAD.fileKey,
    "文件或资源版本不符",
  );
  ensure(Array.isArray(plan.items) && plan.items.length, "复用计划为空");
  const namespaces = new Set([plan.namespace]);
  for (const item of plan.items) {
    ensure(
      object(item) && !own(item, "componentKey") && text(item.state),
      "不能导入外部母版或缺失状态",
    );
    namespaces.add(item.sourceNamespace);
  }
  for (const ns of namespaces) await readPage(ns);
  const layout = await resolveSource(
    plan.layoutId,
    "FRAME",
    plan.namespace,
    plan.layoutRoot,
    plan.layoutRecordSha256,
  );
  ensure(
    layout.name === plan.layoutName && matchesSize(layout, plan.layoutSize),
    "布局名称或尺寸变化",
  );
  const targets = new Set(),
    prepared = [];
  for (const item of plan.items) {
    ensure(!targets.has(item.targetId), "重复的目标实例");
    targets.add(item.targetId);
    const target = await resolveSource(
      item.targetId,
      "INSTANCE",
      plan.namespace,
      plan.layoutRoot,
      item.targetRecordSha256,
    );
    ensure(
      follow(layout, item.targetPath).id === target.id,
      "目标不属于该布局或顺序变化",
    );
    const original = await target.getMainComponentAsync();
    ensure(
      (original ? original.id : null) === item.targetMasterId,
      "原始母版发生变化",
    );
    const master = await resolveSource(
      item.componentId,
      "COMPONENT",
      item.sourceNamespace,
      item.sourceRoot,
      item.recordSha256,
    );
    ensure(
      item.targetMasterId === master.id || item.allowSwap === true,
      "没有确认替换母版",
    );
    ensure(
      master.name === item.componentName &&
        matchesSize(master, item.componentSize) &&
        sameVariant(master.variantProperties || {}, item.variant),
      "母版名称、尺寸或变体发生变化",
    );
    ensure(
      object(item.textSlots) &&
        object(item.textIds) &&
        Object.keys(item.textSlots).length === Object.keys(item.textIds).length,
      "文字插槽不完整",
    );
    for (const name of Object.keys(item.textSlots)) {
      ensure(
        permittedLabel(name) &&
          typeof item.textSlots[name] === "string" &&
          own(item.textIds, name),
        "不允许的文字值",
      );
      const field = onlyText(master, name);
      ensure(field.id === item.textIds[name], "源文字图层已变更");
      await figma.loadFontAsync(field.fontName);
    }
    prepared.push({ item, master });
  }
  return { layout, prepared };
}
figma.ui.onmessage = async (message) => {
  if (!message || message.type !== "generate" || running) return;
  running = true;
  let frame = null;
  const page = figma.currentPage;
  try {
    confirmFile(message.fileKey);
    const raw = JSON.parse(message.plan);
    const plan =
      raw && raw.ready === true && raw.outputs ? raw.outputs.figma : raw;
    const { layout, prepared } = await preflight(plan);
    ensure(figma.currentPage.id === page.id, "页面已切换，请重新确认输出位置");
    frame = layout.clone();
    page.appendChild(frame);
    frame.name = text(plan.name) ? plan.name : "Pad · " + layout.name;
    frame.x = figma.viewport.center.x - frame.width / 2;
    frame.y = figma.viewport.center.y - frame.height / 2;
    for (const { item, master } of prepared) {
      const instance = follow(frame, item.targetPath);
      ensure(instance.type === "INSTANCE", "副本实例已变更");
      const old = await instance.getMainComponentAsync();
      ensure((old ? old.id : null) === item.targetMasterId, "副本母版不一致");
      if (!old || old.id !== master.id) instance.swapComponent(master);
      const actual = await instance.getMainComponentAsync();
      ensure(actual && actual.id === master.id, "替换母版失败");
      for (const name of Object.keys(item.textSlots)) {
        const field = onlyText(instance, name);
        await figma.loadFontAsync(field.fontName);
        field.characters = item.textSlots[name];
      }
    }
    page.selection = [frame];
    figma.viewport.scrollAndZoomIntoView([frame]);
    send("result", "已创建可编辑副本。请复核布局、字体、覆盖与原型交互。");
  } catch (error) {
    if (frame && !frame.removed) frame.remove();
    send("error", String(error));
  } finally {
    running = false;
  }
};
