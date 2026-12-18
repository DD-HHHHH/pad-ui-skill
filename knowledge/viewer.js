"use strict";
(async function () {
  const $ = (id) => document.getElementById(id);
  const b64 = window.PAD_SNAPSHOT;
  if (!b64 || !window.DecompressionStream)
    throw Error(
      "请在支持 DecompressionStream 的新版浏览器中打开完整的 knowledge 目录",
    );
  const src = Uint8Array.from(atob(b64), (x) => x.charCodeAt(0));
  delete window.PAD_SNAPSHOT;
  const data = await new Response(
    new Blob([src]).stream().pipeThrough(new DecompressionStream("gzip")),
  ).json();
  const {
    coverage: cov,
    entries,
    pages,
    styles,
    rows,
    screens,
    aliases,
  } = data;
  const nodes = (data.nodes = new Map()),
    uses = new Map(),
    index = new Set(entries.map((e) => e.id)),
    redacted = new Set(data.masks);
  const pagesById = Object.fromEntries(
    Object.entries(pages).map(([k, [p]]) => [p, k]),
  );
  const kinds = {
    CANVAS: "页面",
    SECTION: "分区",
    FRAME: "画板",
    COMPONENT_SET: "组件集",
    COMPONENT: "组件",
    INSTANCE: "实例",
    RECTANGLE: "矩形",
    GROUP: "组",
    TEXT: "文字",
    VECTOR: "矢量",
    BOOLEAN_OPERATION: "布尔运算",
    LINE: "直线",
    ELLIPSE: "椭圆",
    icon: "图标",
    screen: "整屏",
    module: "模块",
    standard: "规范",
  };
  const type = (n) => kinds[screens[n.id] || n.kind] || n.kind;
  const fmt = (n) =>
    Number(Number(n).toFixed(2)).toLocaleString("en-US", {
      useGrouping: false,
      maximumFractionDigits: 2,
    });
  const total = (val) => Number(val).toLocaleString("en-US");
  for (const [
    id,
    p,
    name,
    kind,
    off,
    x,
    y,
    w,
    h,
    style,
    text,
    master,
  ] of rows) {
    const up = nodes.get(p);
    const ns = up?.ns || pagesById[id];
    const root = up?.kind === "CANVAS" || !up ? id : up.root;
    const n = {
      id,
      up,
      name,
      kind,
      off,
      hidden: !!(off || up?.hidden),
      x,
      y,
      w,
      h,
      s: styles[style],
      text,
      master,
      ns,
      root,
      children: [],
    };
    nodes.set(id, n);
    up?.children.push(n);
    if (master) {
      if (!uses.has(master)) uses.set(master, []);
      uses.get(master).push(n);
    }
  }
  delete data.rows;
  delete data.styles;
  const mainEntries = entries.map((e) => nodes.get(e.id));
  for (const n of nodes.values())
    if (n.id === n.root && !index.has(n.id)) {
      mainEntries.push(n);
      index.add(n.id);
    }
  const sort = (n) =>
    n.id === n.root && n.kind === "FRAME" && n.ns === "components"
      ? 0
      : ({
          screen: 0,
          SECTION: 1,
          COMPONENT_SET: 2,
          module: 3,
          standard: 3,
          COMPONENT: 4,
          icon: 6,
        }[screens[n.id] || n.kind] ?? 7);
  mainEntries.sort((a, b) => sort(a) - sort(b) || a.hidden - b.hidden);
  let current,
    selected,
    results = [],
    offset = 0,
    view = null,
    zoom = null,
    pane = "props",
    observer = null,
    focusMark = null;
  let ns = "drafts",
    indexSearch = "",
    toastTimer;
  const element = (parent, tag, txt, cls) => {
    const e = document.createElement(tag);
    if (txt !== undefined) e.textContent = txt;
    if (cls) e.className = cls;
    if (parent) parent.append(e);
    return e;
  };
  const button = (parent, txt, action, cls) => {
    const b = element(parent, "button", txt, cls);
    b.onclick = action;
    return b;
  };
  const notices = (parent, txt, warn = false) =>
    element(parent, "p", txt, "note" + (warn ? " warn" : ""));
  function toast(txt) {
    clearTimeout(toastTimer);
    $("toast").hidden = false;
    $("toast").textContent = txt;
    toastTimer = setTimeout(() => ($("toast").hidden = true), 2000);
  }
  const cnt = Object.values(cov.boards).reduce((a, b) => a + b, 0);
  for (const [label, num] of [
    ["条记录", nodes.size],
    ["个画板", cnt],
    ["个组件集", cov.componentSets],
    ["个组件", cov.components],
  ]) {
    const item = element($("totals"), "span");
    element(item, "strong", total(num));
    item.append(label);
  }
  const localPictures = new Set(data.localImages || []);
  if (localPictures.size) {
    document.querySelector(".brand h1 span").textContent = "本地私有";
    $("coverage").textContent = "含私有图片 · 勿分享";
  }
  $("coverage").onclick = () => {
    $("report").showModal();
  };
  for (const t of [
    `UI Design 的 ${total(cov.counts.drafts - 1)} 个子节点和 UI KIT 的 ${total(cov.counts.components - 1)} 个子节点全部可查。共 ${cov.roots} 个一级入口，排除 Section 3 整个分区。${total(nodes.size)} 条记录含两个页面节点和 ${total(cov.expanded)} 个实例内部图层。`,
    localPictures.size
      ? `含 ${localPictures.size} 项私有图片，可能含有个人或环境信息。请勿分发此目录或截图。已排除的设计图不会恢复。`
      : `保留 ${cov.images.bundled + cov.images["local-only"]} 项图片引用。${cov.images.bundled} 项随库提供，${cov.images["local-only"]} 项只保留索引。个人信息和环境样例已脱敏。范围外的 ${cov.masters.outsideScope} 个母版仅记录引用。`,
    "预览按图层参数绘制。缺失字体、局部遮罩、混合模式、图片裁剪和渐变在浏览器中可能与 Figma 有差异。请结合源节点、实例覆盖和原稿复核。",
  ])
    element($("notes"), "p", t);
  element($("notes"), "code", "版本 " + data.revision.slice(0, 16));
  function pageTabs() {
    for (const e of $("pages").children)
      e.setAttribute("aria-pressed", String(ns === e.dataset.page));
    $("root").replaceChildren(new Option("全部入口", ""));
    for (const t of data.sources)
      if (!ns || t.ns === ns)
        $("root").append(new Option(`${t.title} · ${t.id}`, t.id));
  }
  const svgIcon = (node, n) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [k, v] of Object.entries({
      viewBox: "0 0 20 20",
      width: 17,
      height: 17,
      stroke: "currentColor",
      "stroke-width": 1.45,
      fill: "none",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
    }))
      svg.setAttribute(k, v);
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute(
      "d",
      {
        COMPONENT_SET:
          "M10 2l3 3-3 3-3-3zM5 7l3 3-3 3-3-3zM15 7l3 3-3 3-3-3zM10 12l3 3-3 3-3-3z",
        COMPONENT: "M10 2 18 10 10 18 2 10Z",
        SECTION: "M2 5h6l2 2h8v10H2ZM2 9h16",
        TEXT: "M4 6V4H16V6M10 4V16M7 16H13",
        screen:
          "M5 2h10a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1ZM8 15h4",
        standard: "M3 2h11l3 3v13H3ZM6 8h8M6 12h6",
        icon: "M3 3H17V17H3ZM4 13l4-4 5 5 2-2",
      }[screens[n.id] || n.kind] || "M6 2v16M14 2v16M2 6h16M2 14h16",
    );
    svg.append(path);
    node.append(svg);
  };
  function markActive(scroll = false) {
    const active = results.indexOf(current);
    if (scroll && active >= offset && active < 450)
      appendRows(active + 1 - offset);
    for (const b of $("list").querySelectorAll(".row")) {
      const match = b.dataset.id === current?.id;
      b.setAttribute("aria-current", String(match));
      if (scroll && match) b.scrollIntoView({ block: "nearest" });
    }
  }
  function appendRows(count = 70) {
    $("list").querySelector(".more")?.remove();
    const fragment = document.createDocumentFragment();
    for (const n of results.slice(offset, offset + count)) {
      const b = button(fragment, "", () => open(n), "row");
      b.dataset.id = n.id;
      b.title = `${n.name} · ${n.id}`;
      if (n.kind.startsWith("COMPONENT")) b.dataset.component = "";
      if (current === n) b.setAttribute("aria-current", "true");
      svgIcon(b, n);
      const name = element(b, "span", n.name || "（无标题）");
      element(
        name,
        "small",
        `${n.hidden ? "隐藏 · " : ""}${type(n)} · ${n.id}`,
      );
      offset++;
    }
    if (offset < results.length)
      button(
        fragment,
        `继续显示 · 剩余 ${total(results.length - offset)} 项`,
        () => appendRows(100),
        "more",
      );
    $("list").append(fragment);
  }
  function search() {
    indexSearch = $("q").value.trim().toLowerCase();
    const phrase = indexSearch
      .replace(/^#/, "")
      .replace(/^(\d+)-(\d+)$/, "$1:$2");
    const exact = nodes.get(phrase.toUpperCase());
    const type = $("type").value,
      root = $("root").value;
    const expanded = type === "layer" || !!phrase;
    const alias = Object.entries(aliases)
      .find(([k]) => k.toLowerCase() === phrase)?.[1]
      .toLowerCase();
    results = [];
    if (exact) results = [exact];
    else {
      for (const n of expanded ? nodes.values() : mainEntries) {
        if (
          (ns && n.ns !== ns) ||
          (root && n.root !== root) ||
          (!$("showHidden").checked && n.hidden)
        )
          continue;
        if (
          type &&
          type !== "layer" &&
          type !== n.kind &&
          type !== screens[n.id]
        )
          continue;
        if (type === "FRAME" && !screens[n.id]) continue;
        if (!phrase && n.kind === "CANVAS" && type !== "layer") continue;
        if (phrase) {
          const label = n.name.toLowerCase();
          if (
            !label.includes(phrase) &&
            !n.id.toLowerCase().includes(phrase) &&
            !(alias && label.includes(alias)) &&
            !n.text?.toLowerCase().includes(phrase)
          )
            continue;
        }
        results.push(n);
      }
      if (phrase) {
        const rank = (n) =>
          (n.name.toLowerCase() === phrase ? 0 : 20) +
          (!index.has(n.id) ? 10 : 0) +
          sort(n);
        results.sort((a, b) => rank(a) - rank(b));
      }
    }
    $("list").replaceChildren();
    $("list").scrollTop = 0;
    $("count").textContent = total(results.length) + " 项";
    if (!results.length)
      element(
        $("list"),
        "p",
        "没有符合条件的资源。可切至「全部」或勾选隐藏层。",
        "empty",
      );
    offset = 0;
    appendRows();
  }
  const tabs = (id, key, action) => {
    for (const b of $(id).children) b.onclick = () => action(b.dataset[key]);
  };
  tabs("pages", "page", (value) => {
    ns = value;
    pageTabs();
    $("type").value = "";
    search();
    if (results[0]) open(results[0]);
  });
  tabs("detailTabs", "pane", (value) => {
    pane = value;
    details();
  });
  $("q").oninput = search;
  $("q").onkeydown = (e) => {
    if (e.key === "Enter" && results[0]) open(results[0]);
  };
  for (const id of ["root", "type", "showHidden"]) $(id).onchange = search;
  $("inspect").onclick = () => $("properties").classList.add("open");
  $("closeInspect").onclick = () => $("properties").classList.remove("open");
  document.addEventListener("keydown", (e) => {
    if (
      e.key === "/" &&
      document.activeElement !== $("q") &&
      !$("report").open
    ) {
      e.preventDefault();
      $("q").focus();
    }
    if (e.key === "Escape") $("properties").classList.remove("open");
  });
  function anchor(n) {
    current = n;
    selected = n;
    view = null;
    zoom = null;
    observer?.disconnect();
    $("board").replaceChildren();
    $("board").className = "";
    $("stage").scrollTop = 0;
    $("stage").scrollLeft = 0;
    const chain = [];
    for (let k = n.up; k; k = k.up) chain.unshift(k);
    $("crumb").replaceChildren();
    for (const k of chain.slice(-2)) {
      button($("crumb"), k.name, () => open(k));
      $("crumb").append(" / ");
    }
    element($("crumb"), "span", n.name).title = n.name;
    const directory = n.kind === "CANVAS" || n.kind === "SECTION";
    $("zoom").style.display = directory ? "none" : "flex";
    if (directory) {
      $("board").className = "directory";
      observer = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const box = entry.target;
            if (entry.isIntersecting && !box.firstChild) {
              const row = nodes.get(box.dataset.tile);
              if (["SECTION", "CANVAS"].includes(row.kind)) {
                element(box, "span", `${row.children.length} 项`);
                continue;
              }
              const { svg } = window.drawSource(data, row, true);
              svg.setAttribute("width", "92%");
              svg.setAttribute("height", 122);
              box.append(svg);
            } else if (!entry.isIntersecting) box.replaceChildren();
          }
        },
        { root: $("stage"), rootMargin: "125px" },
      );
      for (const c of n.children) {
        const b = button($("board"), "", () => open(c), "tile");
        const box = element(b, "div");
        box.dataset.tile = c.id;
        element(b, "strong", (c.hidden ? "隐藏 · " : "") + c.name);
        element(b, "small", type(c) + " · " + c.id);
        observer.observe(box);
      }
      $("status").textContent = `${n.children.length} 个直属图层 · 原稿顺序`;
    } else {
      view = window.drawSource(data, n);
      view.svg.onclick = (e) => {
        const layer = e.target.closest("[data-layer]");
        if (layer) select(nodes.get(layer.dataset.layer));
      };
      $("board").append(view.svg);
      resize();
      $("status").textContent =
        `${fmt(n.w)} × ${fmt(n.h)} px · 图层预览${n.hidden ? " · 隐藏层" : ""}${view.missing.size ? " · " + view.missing.size + " 个本地素材" : ""}`;
    }
    document.title = n.name + " · Pad UI 资源库";
    markActive(true);
    details();
  }
  function open(n, historyChange = true) {
    if (!n) return;
    if (historyChange && location.hash.slice(1) !== n.id)
      history.pushState({}, "", "#" + n.id);
    anchor(n);
  }
  function resize(factor = 1) {
    if (!view) return;
    const w = Math.max(1, current.w),
      h = Math.max(1, current.h);
    const space = $("stage"),
      inset = 2 * parseFloat(getComputedStyle(space).padding);
    const fit = Math.max(
      0.01,
      Math.min(
        (space.clientWidth - inset - 2) / w,
        (space.clientHeight - inset - 2) / h,
        5,
      ),
    );
    if (factor !== 1)
      zoom = Math.max(0.01, Math.min(20, (zoom || fit) * factor));
    const z = zoom || fit;
    $("fit").textContent = (z * 100).toFixed(z < 0.1 ? 1 : 0) + "%";
    view.svg.setAttribute("width", Math.max(1, w * z));
    view.svg.setAttribute("height", Math.max(1, h * z));
  }
  $("plus").onclick = () => resize(1.25);
  $("minus").onclick = () => resize(0.8);
  $("fit").onclick = () => {
    zoom = null;
    resize();
  };
  window.addEventListener("resize", () => resize());
  function select(n) {
    if (!n) return;
    selected = n;
    focusMark?.remove();
    const group = view?.seen.get(n.id);
    if (group && n !== current) {
      const mark = document.createElementNS(
        "http://www.w3.org/2000/svg",
        "rect",
      );
      const box =
        n.kind === "GROUP"
          ? group.getBBox()
          : { x: 0, y: 0, width: n.w, height: n.h };
      for (const k of ["x", "y", "width", "height"])
        mark.setAttribute(k, box[k]);
      mark.classList.add("highlight");
      group.append(mark);
      focusMark = mark;
    }
    details();
  }
  function details() {
    const n = selected,
      s = n.s;
    for (const b of $("detailTabs").children)
      b.setAttribute("aria-pressed", String(b.dataset.pane === pane));
    $("summary").replaceChildren();
    element(
      $("summary"),
      "small",
      `${pages[n.ns][1]} · ${type(n)}${n.hidden ? " · 隐藏" : ""}`,
    );
    element($("summary"), "h2", n.name);
    element($("summary"), "code", n.id);
    const panel = $("details");
    panel.replaceChildren();
    panel.scrollTop = 0;
    function group(label) {
      const box = element(panel, "section", undefined, "group");
      element(box, "h3", label);
      return box;
    }
    function pair(box, name, value, hex = null) {
      if (value == null || value === "") return;
      const item = element(box, "div", undefined, "pair");
      element(item, "span", name);
      const v = element(item, "b", String(value));
      if (hex) {
        const mark = element(null, "i", undefined, "swatch");
        mark.style.background = hex;
        v.prepend(mark);
      }
    }
    function link(box, k, inside = false) {
      if (!k) return;
      const b = button(
        box,
        k.name,
        () => (inside ? select(k) : open(k)),
        "node" + (k.hidden ? " dim" : ""),
      );
      b.title = k.name;
      if (k === n) b.setAttribute("aria-current", "true");
      element(b, "small", type(k) + " · " + k.id);
      return b;
    }
    function links(box, items, inside = false) {
      let at = 0;
      const append = () => {
        box.querySelector(".more")?.remove();
        for (const k of items.slice(at, at + 50)) link(box, k, inside);
        at += 50;
        if (at < items.length) button(box, "继续显示", append, "more");
      };
      append();
    }
    if (redacted.has(n.id)) notices(panel, "该图层含已脱敏的演示内容。", true);
    if (n.hidden)
      notices(panel, "该图层或其父级在原稿中隐藏，仅供查阅。", true);
    if (current !== n)
      button(panel, "返回 · " + current.name, () => select(current), "node");
    if (pane === "props") {
      const base = group("位置与尺寸");
      if (n.kind !== "CANVAS") {
        pair(base, "位置", fmt(n.x) + "，" + fmt(n.y));
        pair(base, "尺寸", fmt(n.w) + " × " + fmt(n.h) + " px");
        pair(
          base,
          "圆角",
          typeof s.cornerRadius === "number"
            ? fmt(s.cornerRadius) + " px"
            : s.cornerRadius?.mixed
              ? "混合"
              : null,
        );
        pair(
          base,
          "不透明度",
          s.opacity != null ? fmt(s.opacity * 100) + "%" : null,
        );
      }
      pair(base, "直属图层", n.children.length);
      pair(base, "记录", n.id.startsWith("I") ? "实例展开" : "源节点");
      if (n.up) link(group("父级"), n.up);
      if (s.layoutMode && s.layoutMode !== "NONE") {
        const box = group("自动布局");
        pair(
          box,
          "方向",
          { HORIZONTAL: "水平", VERTICAL: "垂直" }[s.layoutMode] ||
            s.layoutMode,
        );
        pair(box, "间距", fmt(s.itemSpacing || 0) + " px");
        pair(
          box,
          "内边距",
          [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft]
            .map((x) => fmt(x || 0))
            .join(" / "),
        );
        pair(box, "宽度", s.layoutSizingHorizontal);
        pair(box, "高度", s.layoutSizingVertical);
      }
      if (n.kind === "TEXT") {
        const box = group("文字");
        if (n.text) notices(box, n.text);
        pair(box, "字体", s.fontName?.family || "混合");
        pair(box, "字重", s.fontWeight);
        pair(
          box,
          "字号",
          typeof s.fontSize === "number" ? s.fontSize + " px" : "混合",
        );
        if (s.lineHeight?.value)
          pair(
            box,
            "行高",
            fmt(s.lineHeight.value) +
              (s.lineHeight.unit === "PIXELS" ? " px" : "%"),
          );
      }
      const paints = [
        ["填充", s.fills],
        ["描边", s.strokes],
      ];
      if (
        paints.some(([_, v]) => Array.isArray(v) && v.some((p) => p.visible))
      ) {
        const box = group("外观");
        for (const [k, v] of paints)
          for (const p of Array.isArray(v) ? v : []) {
            if (p.visible === false) continue;
            if (p.color) {
              const hex =
                "#" +
                ["r", "g", "b"]
                  .map((t) =>
                    Math.round(255 * p.color[t])
                      .toString(16)
                      .padStart(2, "0"),
                  )
                  .join("")
                  .toUpperCase();
              pair(
                box,
                k,
                hex +
                  (p.opacity !== 1 ? " · " + fmt(p.opacity * 100) + "%" : ""),
                hex,
              );
            } else if (p.type === "IMAGE")
              pair(
                box,
                k,
                localPictures.has(p.imageHash)
                  ? "私有图片 · 勿分享"
                  : data.images[p.imageHash]
                    ? "库内图片"
                    : "仅有本地索引",
              );
            else pair(box, k, p.type);
          }
      }
      if (s.variants && Object.keys(s.variants).length) {
        const box = group("变体");
        for (const [k, v] of Object.entries(s.variants)) pair(box, k, v);
      }
      if (n.master) {
        if (nodes.has(n.master)) link(group("母版"), nodes.get(n.master));
        else
          notices(
            panel,
            "母版 " + n.master + " 在收录范围之外，实例的显示图层已保留。",
          );
      }
      if (view?.missing.size)
        notices(panel, "灰色占位对应仅有本地索引的图片。");
    } else if (pane === "tree") {
      if (n.up) link(group("上一级"), n.up, n !== current);
      if (n.children.length)
        links(group("直属图层 · " + n.children.length), n.children, !!view);
      else notices(panel, "该图层没有子节点。");
      if (n !== current) button(panel, "单独打开此图层", () => open(n), "more");
    } else {
      if (n.master) {
        if (nodes.has(n.master)) link(group("母版"), nodes.get(n.master));
        else notices(panel, "母版 " + n.master + " 未在两页内定义。", true);
      }
      const usedBy = (n.kind === "COMPONENT_SET" ? n.children : [n]).flatMap(
        (k) => uses.get(k.id) || [],
      );
      if (usedBy.length) links(group("实例引用 · " + usedBy.length), usedBy);
      if (n.kind === "COMPONENT_SET")
        links(group("变体 · " + n.children.length), n.children);
      if (n.up?.kind === "COMPONENT_SET") link(group("所属组件集"), n.up);
      if (data.interactions[n.id]) {
        const box = group("交互目标");
        const dest = data.interactions[n.id];
        if (!dest.length) notices(box, "该交互没有指定其他目标。");
        for (const i of dest) {
          if (nodes.has(i)) link(box, nodes.get(i));
          else notices(box, "范围外目标 " + i);
        }
      }
      if (!panel.children.length)
        notices(
          panel,
          "这个图层没有直接绑定的母版、变体或交互目标。可从图层面板继续查看下级。",
        );
    }
    $("origin").href =
      `https://www.figma.com/design/${data.fileKey}/arena_pad?node-id=${encodeURIComponent(n.id.replaceAll(":", "-"))}`;
  }
  $("copy").onclick = async () => {
    const command = `python tools/knowledge.py show ${selected.ns} '${selected.id}' --with-masters`;
    try {
      await navigator.clipboard.writeText(command);
      toast("查询命令已复制");
    } catch {
      window.prompt("复制以下查询命令", command);
    }
  };
  const initial =
    nodes.get(decodeURIComponent(location.hash.slice(1))) ||
    nodes.get("59971:25405");
  ns = initial.ns;
  pageTabs();
  search();
  open(initial, false);
  window.addEventListener("hashchange", () =>
    open(
      nodes.get(decodeURIComponent(location.hash.slice(1))) || initial,
      false,
    ),
  );
  document.documentElement.dataset.rows = nodes.size;
  document.documentElement.dataset.edition = data.revision;
})().catch((e) => {
  document.getElementById("board").textContent =
    "离线资源读取失败。" + e.message;
  console.error(e);
});
