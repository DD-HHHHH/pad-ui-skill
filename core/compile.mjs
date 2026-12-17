// The CLI obtains verified source metadata from tools/evidence.py in one batch.
// Calling this pure compiler directly is not a replacement for that verification.
import {
  matchRequest,
  sourceKey,
  nonempty,
  plain,
  sameVariant,
} from "./match.mjs";
import { supported } from "../packages/shared/model.mjs";

const own = (obj, key) =>
  obj && Object.hasOwn(obj, key) ? obj[key] : undefined;
const hash = (v) => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
const scalar = (v) =>
  typeof v === "string" || typeof v === "boolean" || Number.isFinite(v);
const identifier = (v) =>
  nonempty(v) && !["__proto__", "prototype", "constructor"].includes(v);
const webSlots = {
  button: ["label"],
  input: ["placeholder", "label", "value"],
  search: ["placeholder", "label", "value"],
  select: ["label", "value", "options"],
  radio: ["label", "value", "options"],
  checkbox: ["label", "value"],
  switch: ["label", "value"],
  tag: ["label"],
  badge: ["label"],
  textarea: ["placeholder", "label", "value"],
  link: ["label"],
  progress: ["label", "value"],
  table: ["rows"],
  pagination: ["label", "value"],
  tabs: ["label", "options", "value"],
  list: ["items"],
  empty: ["label", "text", "value"],
  alert: ["label", "text", "value"],
  statistic: ["label", "text", "value"],
  card: ["label"],
  layout: ["label"],
  skeleton: ["label"],
  divider: [],
};
function validValue(kind, k, v) {
  if (!webSlots[kind]?.includes(k)) return false;
  if (["label", "text", "placeholder"].includes(k))
    return typeof v === "string";
  if (k === "rows")
    return (
      Array.isArray(v) &&
      v.every(
        (r) =>
          plain(r) &&
          Object.keys(r).every((id) => identifier(id) && scalar(r[id])),
      )
    );
  if (k === "items") return Array.isArray(v) && v.every(scalar);
  if (k === "options")
    return (
      Array.isArray(v) &&
      v.every(
        (x) =>
          typeof x === "string" ||
          (plain(x) &&
            typeof x.label === "string" &&
            typeof x.value === "string"),
      )
    );
  if (["checkbox", "switch"].includes(kind)) return typeof v === "boolean";
  if (kind === "progress") return Number.isFinite(v) && v >= 0 && v <= 100;
  if (kind === "pagination") return Number.isInteger(v) && v > 0;
  return scalar(v);
}
function validFixed(kind, props) {
  if (!plain(props)) return false;
  for (const [k, v] of Object.entries(props)) {
    if (validValue(kind, k, v)) continue;
    if (k === "disabled" && typeof v === "boolean") continue;
    if (
      k === "columns" &&
      kind === "table" &&
      Array.isArray(v) &&
      v.every(
        (x) => plain(x) && identifier(x.key) && typeof x.label === "string",
      )
    )
      continue;
    if (
      k === "pages" &&
      kind === "pagination" &&
      Number.isInteger(v) &&
      v >= 1 &&
      v <= 100
    )
      continue;
    if (k === "layout" && ["row", "column"].includes(v)) continue;
    if (["tone", "variant"].includes(k) && nonempty(v)) continue;
    return false;
  }
  return true;
}
function layoutTree(tree, byId, seen, layoutIds) {
  if (!plain(tree)) throw Error("invalid layout tree");
  if (nonempty(tree.component)) {
    if (
      Object.keys(tree).length !== 1 ||
      !byId.has(tree.component) ||
      seen.has(tree.component)
    )
      throw Error("missing, modified or repeated placement: " + tree.component);
    seen.add(tree.component);
    return byId.get(tree.component);
  }
  if (
    !identifier(tree.id) ||
    layoutIds.has(tree.id) ||
    byId.has(tree.id) ||
    !["layout", "card"].includes(tree.kind) ||
    !Array.isArray(tree.children) ||
    !validFixed(tree.kind, tree.props ?? {})
  )
    throw Error("invalid layout container");
  layoutIds.add(tree.id);
  return {
    id: tree.id,
    kind: tree.kind,
    props: tree.props || {},
    children: tree.children.map((x) => layoutTree(x, byId, seen, layoutIds)),
  };
}
const failed = (blockers) => ({ ready: false, blockers, outputs: null });
function table(rows, label) {
  if (!Array.isArray(rows)) throw Error("invalid " + label);
  const indexed = new Map();
  for (const row of rows) {
    if (!plain(row) || !nonempty(row.namespace) || !nonempty(row.nodeId))
      throw Error("invalid " + label);
    const key = sourceKey(row);
    if (indexed.has(key)) throw Error("duplicate " + label);
    indexed.set(key, row);
  }
  return indexed;
}
export function compileRequest(
  request,
  catalog,
  approvals,
  mappings,
  sources = [],
) {
  const result = matchRequest(request, catalog, approvals);
  const blocks = [...result.blockers];
  const map = table(mappings, "implementation"),
    verified = table(sources, "source"),
    allowed = table(approvals, "approval");
  const targets = request.outputs ?? ["figma", "react", "vue"];
  if (
    !Array.isArray(targets) ||
    !targets.length ||
    new Set(targets).size !== targets.length ||
    targets.some((x) => !["figma", "react", "vue", "html"].includes(x))
  )
    throw Error("invalid outputs");
  const webNeeded = targets.some((x) => x !== "figma"),
    figmaNeeded = targets.includes("figma");
  const layout = request.layout;
  const eligible = (key, kind) => {
    const s = verified.get(key),
      a = allowed.get(key),
      m = map.get(key);
    return (
      s?.kind === kind &&
      !!a &&
      !!m &&
      hash(s.recordSha256) &&
      s.recordSha256 === a.recordSha256 &&
      s.recordSha256 === m.recordSha256 &&
      hash(s.edition) &&
      a.edition === s.edition &&
      nonempty(s.fileKey) &&
      nonempty(s.page) &&
      nonempty(s.root) &&
      nonempty(a.state) &&
      a.state === m.state &&
      sameVariant(s.variant, m.variant) &&
      sameVariant(s.variant, a.variant) &&
      nonempty(a.reviewedBy) &&
      nonempty(a.reviewEvidence) &&
      hash(a.mappingSha256) &&
      (!webNeeded || (m.webReviewed === true && nonempty(m.webEvidence))) &&
      (!figmaNeeded ||
        (m.figmaReviewed === true && nonempty(m.figmaEvidence))) &&
      !Object.hasOwn(m, "componentKey")
    );
  };
  if (!plain(layout) || !eligible(sourceKey(layout), "FRAME"))
    return failed([...blocks, { reason: "layout-not-approved" }]);
  const base = verified.get(sourceKey(layout));
  const layoutMapping = map.get(sourceKey(layout));
  const planSource = (s) => ({
    namespace: s.namespace,
    nodeId: s.nodeId,
    page: s.page,
    recordSha256: s.recordSha256,
    evidence: s.evidence,
    approval: "approved",
  });
  const web = [],
    items = [],
    components = [],
    seenTargets = new Set();
  for (const c of result.components) {
    const k = sourceKey(c.source),
      s = verified.get(k),
      a = allowed.get(k),
      m = map.get(k);
    if (
      !eligible(k, "COMPONENT") ||
      s.fileKey !== base.fileKey ||
      s.edition !== base.edition ||
      c.source.recordSha256 !== s.recordSha256 ||
      c.state !== a.state ||
      !sameVariant(c.variant, s.variant) ||
      !Array.isArray(a.slots) ||
      Object.keys(c.businessSlots).some((slot) => !a.slots.includes(slot))
    ) {
      blocks.push({
        id: c.id,
        reason: "missing-or-inconsistent-reviewed-implementation",
      });
      continue;
    }
    components.push({ ...c, source: planSource(s) });
    if (webNeeded) {
      if (
        !supported.includes(m.kind) ||
        !validFixed(m.kind, m.fixedProps ?? {})
      ) {
        blocks.push({ id: c.id, reason: "web-variant-not-supported" });
        continue;
      }
      const props = { ...m.fixedProps },
        used = new Set();
      for (const [slot, value] of Object.entries(c.businessSlots)) {
        const dest = own(m.webSlots, slot);
        if (!validValue(m.kind, dest, value) || used.has(dest)) {
          blocks.push({ id: c.id, reason: "invalid-web-slot:" + slot });
          continue;
        }
        used.add(dest);
        props[dest] = value;
      }
      web.push({
        id: c.id,
        kind: m.kind,
        source: k,
        recordSha256: s.recordSha256,
        variant: c.variant,
        state: c.state,
        props,
      });
    }
    if (figmaNeeded) {
      const placement = own(layoutMapping.figmaPlacements, c.id);
      if (
        !plain(placement) ||
        !nonempty(placement.targetId) ||
        m.componentId !== s.nodeId ||
        placement.componentId !== s.nodeId ||
        placement.sourceNamespace !== s.namespace ||
        !Array.isArray(placement.targetPath) ||
        !placement.targetPath.length ||
        !hash(placement.targetRecordSha256) ||
        (placement.targetMasterId !== s.nodeId && placement.allowSwap !== true)
      ) {
        blocks.push({ id: c.id, reason: "native-placement-mismatch" });
        continue;
      }
      if (seenTargets.has(placement.targetId)) {
        blocks.push({ id: c.id, reason: "duplicate-native-target" });
        continue;
      }
      seenTargets.add(placement.targetId);
      const textSlots = Object.create(null),
        textIds = Object.create(null);
      for (const [slot, value] of Object.entries(c.businessSlots)) {
        const dest = own(m.figmaSlots, slot);
        if (
          !identifier(dest) ||
          typeof value !== "string" ||
          Object.hasOwn(textSlots, dest) ||
          !nonempty(own(s.textIds, dest))
        ) {
          blocks.push({ id: c.id, reason: "invalid-native-text-slot:" + slot });
          continue;
        }
        textSlots[dest] = value;
        textIds[dest] = s.textIds[dest];
      }
      items.push({
        id: c.id,
        targetId: placement.targetId,
        targetPath: placement.targetPath,
        targetMasterId: placement.targetMasterId,
        targetRecordSha256: placement.targetRecordSha256,
        allowSwap: placement.allowSwap === true,
        componentId: s.nodeId,
        componentName: s.name,
        sourceNamespace: s.namespace,
        sourceRoot: s.root,
        recordSha256: s.recordSha256,
        variant: s.variant,
        state: c.state,
        componentSize: s.size,
        textSlots,
        textIds,
      });
    }
  }
  let root;
  if (webNeeded) {
    try {
      const seen = new Set();
      root = layoutTree(
        layoutMapping.webTree,
        new Map(web.map((c) => [c.id, c])),
        seen,
        new Set(),
      );
      if (seen.size !== web.length) throw Error("unplaced components");
    } catch (e) {
      blocks.push({ reason: "layout-placement-mismatch", detail: e.message });
    }
  }
  if (
    figmaNeeded &&
    (!plain(layoutMapping.figmaPlacements) ||
      Object.keys(layoutMapping.figmaPlacements).length !== items.length)
  )
    blocks.push({ reason: "unresolved-native-placements" });
  if (blocks.length) return failed(blocks);
  const plan = {
    fileKey: base.fileKey,
    edition: base.edition,
    outputs: targets,
    layout: planSource(base),
    components,
    blockers: [],
  };
  return {
    ready: true,
    blockers: [],
    plan,
    outputs: {
      ...(webNeeded
        ? { web: { components: [root], source: plan.layout } }
        : {}),
      ...(figmaNeeded
        ? {
            figma: {
              fileKey: base.fileKey,
              edition: base.edition,
              namespace: base.namespace,
              layoutId: base.nodeId,
              layoutRoot: base.root,
              layoutName: base.name,
              layoutSize: base.size,
              layoutRecordSha256: base.recordSha256,
              name: request.name,
              items,
            },
          }
        : {}),
    },
  };
}
