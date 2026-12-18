// Read-only snapshot of a resolved Pad subtree. No style library or other page traversal.

const excluded = (n) =>
  n.id === "142724:47123" ||
  (n.type === "SECTION" && n.name.trim().toLowerCase() === "section 3");
const groups = {
  appearance:
    "visible locked opacity blendMode isMask maskType clipsContent fills strokes strokeWeight strokeAlign dashPattern strokeTopWeight strokeRightWeight strokeBottomWeight strokeLeftWeight effects cornerRadius topLeftRadius topRightRadius bottomRightRadius bottomLeftRadius cornerSmoothing strokeCap strokeJoin",
  layout:
    "layoutMode layoutWrap primaryAxisSizingMode counterAxisSizingMode primaryAxisAlignItems counterAxisAlignItems layoutSizingHorizontal layoutSizingVertical layoutAlign layoutGrow layoutPositioning constraints paddingTop paddingRight paddingBottom paddingLeft itemSpacing counterAxisSpacing minWidth maxWidth minHeight maxHeight layoutGrids overflowDirection",
  text: "fontName fontSize fontWeight lineHeight letterSpacing textAlignHorizontal textAlignVertical textAutoResize textTruncation maxLines textCase textDecoration paragraphSpacing paragraphIndent",
  refs: "boundVariables explicitVariableModes fillStyleId strokeStyleId textStyleId effectStyleId gridStyleId reactions exportSettings",
  shape: "vectorPaths booleanOperation arcData",
};
function fields(n, keys) {
  const out = {};
  for (const k of keys.split(" ")) {
    if (!(k in n)) continue;
    try {
      const v = n[k];
      if (v === undefined) continue;
      out[k] = typeof v === "symbol" ? { mixed: true } : v;
    } catch (e) {
      out[k] = { unavailable: true };
    }
  }
  return out;
}
async function readNode(n, intern) {
  const style = {};
  for (const k of Object.keys(groups)) {
    if (k === "text" && n.type !== "TEXT") continue;
    const values = fields(n, groups[k]);
    if (Object.keys(values).length) style[k] = intern(values);
  }
  const info = {};
  if (n.type === "TEXT") {
    info.characters = n.characters;
    if (
      [n.fontSize, n.fontName, n.fills, n.lineHeight, n.letterSpacing].some(
        (v) => v === figma.mixed,
      )
    ) {
      info.segments = n.getStyledTextSegments([
        "fontName",
        "fontSize",
        "fills",
        "lineHeight",
        "letterSpacing",
        "textStyleId",
      ]);
    }
  }
  if (n.type === "COMPONENT" || n.type === "INSTANCE") {
    info.variants = n.variantProperties;
    if (n.type === "INSTANCE") {
      // Keep only the ID of the reference. Never walk a different page for a definition.
      try {
        const m = await n.getMainComponentAsync();
        info.master = m ? m.id : null;
      } catch (e) {
        info.master = null;
        info.unavailable = ["mainComponent"];
      }
      if ("overrides" in n && n.overrides.length) info.overrides = n.overrides;
    }
  }
  const m = n.relativeTransform;
  if (
    m &&
    (n.rotation ||
      m[0][0] !== 1 ||
      m[1][1] !== 1 ||
      m[1][0] !== 0 ||
      m[0][1] !== 0 ||
      m[0][2] !== n.x ||
      m[1][2] !== n.y)
  )
    info.transform = m;
  if (n.type === "VECTOR" && n.fills === figma.mixed) {
    info.regions = n.vectorNetwork.regions.map((r) => ({
      fills: r.fills || [],
      windingRule: r.windingRule,
      fillStyleId: r.fillStyleId || "",
    }));
  }
  if (n.type === "BOOLEAN_OPERATION")
    info.computedOutline = {
      fill: n.fillGeometry || [],
      stroke: n.strokeGeometry || [],
    };
  return [
    n.id,
    n.parent && n.parent.id,
    n.type,
    n.name,
    n.x,
    n.y,
    n.width,
    n.height,
    intern(style),
    intern(info),
  ];
}
function reader(roots) {
  const stack = roots.slice().reverse();
  let offset = 0;
  // Keep the traversal cursor between messages. Large sections are visited once.
  return async function next(limit) {
    const values = [],
      keys = new Map(),
      rows = [];
    function intern(value) {
      const key = JSON.stringify(value);
      if (!keys.has(key)) {
        keys.set(key, values.length);
        values.push(value);
      }
      return keys.get(key);
    }
    const from = offset;
    while (stack.length && rows.length < limit) {
      const n = stack.pop();
      if (!n || excluded(n)) continue;
      rows.push(await readNode(n, intern));
      offset++;
      if ("children" in n) {
        const children = n.children;
        for (let i = children.length - 1; i >= 0; i--)
          if (!excluded(children[i])) stack.push(children[i]);
      }
    }
    return { from, more: stack.length > 0, rows, values };
  };
}
