/* A geometric inspector, deliberately independent of the HTML adapter.
   Nodes use Figma's resolved frame coordinate space. GROUP descendants keep
   the coordinate system of the nearest frame. Never restyle a source preview. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  function el(parent, tag, attrs = {}) {
    const item = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs))
      if (v !== undefined && v !== null) item.setAttribute(k, String(v));
    if (parent) parent.append(item);
    return item;
  }
  const list = (v) =>
    Array.isArray(v)
      ? v.filter((x) => x.visible !== false && x.opacity !== 0)
      : [];
  const color = (c, a = 1) =>
    c
      ? `rgba(${[c.r, c.g, c.b].map((x) => Math.round(255 * x)).join(",")},${a * (c.a ?? 1)})`
      : "transparent";
  const corners = (s, w, h) =>
    [
      "topLeftRadius",
      "topRightRadius",
      "bottomRightRadius",
      "bottomLeftRadius",
    ].map((k) => Math.min(Number(s[k] ?? s.cornerRadius) || 0, w / 2, h / 2));
  const matrix = (m) =>
    `matrix(${m[0][0]} ${m[1][0]} ${m[0][1]} ${m[1][1]} ${m[0][2]} ${m[1][2]})`;
  const inverse = (m) => {
    const [[a, b, c], [d, e, f]] = m || [
      [1, 0, 0],
      [0, 1, 0],
    ];
    const det = a * e - b * d;
    if (Math.abs(det) < 1e-10)
      return [
        [1, 0, 0],
        [0, 1, 0],
      ];
    return [
      [e / det, -b / det, (b * f - c * e) / det],
      [-d / det, a / det, (c * d - a * f) / det],
    ];
  };
  const len = (v, size, def) =>
    v?.unit === "PERCENT"
      ? (v.value / 100) * size
      : v?.unit === "PIXELS"
        ? v.value
        : def;
  const fontName = (v) => v?.family?.replace(/["\\\n\r]/g, "") || "sans-serif";
  function textStyle(s, base) {
    const size = Number(s.fontSize) || base;
    return {
      fontFamily: `"${fontName(s.fontName)}", "Source Han Sans SC","Noto Sans CJK SC","PingFang SC","Microsoft Yahei",sans-serif`,
      fontSize: size + "px",
      fontWeight:
        s.fontWeight ||
        (/bold/i.test(s.fontName?.style)
          ? 700
          : /medium/i.test(s.fontName?.style)
            ? 500
            : 400),
      letterSpacing: len(s.letterSpacing, size, 0) + "px",
      lineHeight: len(s.lineHeight, size, size * 1.25) + "px",
      textDecoration:
        { UNDERLINE: "underline", STRIKETHROUGH: "line-through" }[
          s.textDecoration
        ] || "none",
    };
  }
  // SVG has no angular gradient primitive. Evaluate the source paint in its
  // own unit square, not the bounding box of the visible arc.
  const angularCache = new Map();
  function angularPaint(p, w, h) {
    const key = JSON.stringify([p, w, h]);
    if (angularCache.has(key)) return angularCache.get(key);
    const canvas = document.createElement("canvas");
    canvas.width = Math.min(1024, Math.max(8, Math.ceil(w * 2)));
    canvas.height = Math.min(1024, Math.max(8, Math.ceil(h * 2)));
    const ctx = canvas.getContext("2d");
    const [[a, b, c], [d, e, f]] = inverse(p.gradientTransform);
    ctx.scale(canvas.width, canvas.height);
    ctx.transform(a, d, b, e, c, f);
    const gradient = ctx.createConicGradient(0, 0.5, 0.5);
    for (const stop of p.gradientStops)
      gradient.addColorStop(stop.position, color(stop.color, p.opacity));
    ctx.fillStyle = gradient;
    ctx.fillRect(-100, -100, 200, 200);
    const src = canvas.toDataURL();
    if (angularCache.size >= 48)
      angularCache.delete(angularCache.keys().next().value);
    angularCache.set(key, src);
    return src;
  }
  let serial = 0;
  function draw(data, root, card = false) {
    const { nodes, paths, outlines, images } = data;
    const width = Math.max(root.w, 1),
      height = Math.max(root.h, 1);
    const svg = el(null, "svg", {
      xmlns: NS,
      viewBox: `0 0 ${width} ${height}`,
      width,
      height,
      role: "img",
      "aria-label": root.name,
    });
    const defs = el(svg, "defs");
    const id = () => `pad-${++serial}`;
    const ref = (k) => "url(#" + k + ")";
    const missing = new Set();
    const seen = new Map();
    function paint(p, w, h) {
      if (!p) return "none";
      if (p.type === "SOLID") return color(p.color, p.opacity);
      const uid = id();
      if (p.type === "GRADIENT_ANGULAR") {
        const pattern = el(defs, "pattern", {
          id: uid,
          patternUnits: "userSpaceOnUse",
          width: w,
          height: h,
          "data-paint": "angular",
        });
        el(pattern, "image", {
          width: w,
          height: h,
          preserveAspectRatio: "none",
          href: angularPaint(p, w, h),
        });
        return ref(uid);
      }
      if (p.type.startsWith("GRADIENT")) {
        const radial = p.type !== "GRADIENT_LINEAR";
        const g = el(defs, radial ? "radialGradient" : "linearGradient", {
          id: uid,
          gradientTransform: matrix(inverse(p.gradientTransform)),
          ...(!radial
            ? { x1: 0, y1: 0.5, x2: 1, y2: 0.5 }
            : { cx: 0.5, cy: 0.5, r: 0.5 }),
        });
        for (const stop of p.gradientStops)
          el(g, "stop", {
            offset: stop.position,
            "stop-color": color(stop.color, p.opacity),
          });
        return ref(uid);
      }
      if (p.type === "IMAGE") {
        const url = images[p.imageHash];
        const g = el(defs, "pattern", {
          id: uid,
          patternUnits: "userSpaceOnUse",
          height: h,
          width: w,
        });
        if (url) {
          let rect = {
            x: 0,
            y: 0,
            width: w,
            height: h,
            preserveAspectRatio:
              p.scaleMode === "FIT" ? "xMidYMid meet" : "xMidYMid slice",
          };
          if (p.scaleMode === "CROP" && p.imageTransform) {
            const m = inverse(p.imageTransform);
            rect = {
              width: 1,
              height: 1,
              preserveAspectRatio: "none",
              transform: `scale(${w},${h}) ${matrix(m)}`,
            };
          }
          const img = el(g, "image", {
            ...rect,
            href: url,
            opacity: p.opacity,
          });
          img.addEventListener("error", () => {
            svg.dataset.error = String(p.imageHash);
          });
        } else {
          missing.add(p.imageHash);
          el(g, "rect", { width: w, height: h, fill: "#e8e9ed" });
          if (w > 42 && h > 22) {
            const txt = el(g, "text", {
              x: w / 2,
              y: h / 2,
              fill: "#666",
              "font-size": Math.min(w / 6, h / 3, 16),
              "text-anchor": "middle",
              "dominant-baseline": "middle",
            });
            txt.textContent = "本地素材";
          }
        }
        return ref(uid);
      }
      return "none";
    }
    function shape(g, n, attrs = {}, mode = "fill") {
      const { s, w, h, kind } = n;
      const outline = outlines[s.outlineHash];
      const exact = data.contours?.[s.contour]?.[mode];
      if (exact) {
        for (const path of exact)
          el(g, "path", {
            d: path.data,
            "data-contour": mode,
            "fill-rule": path.windingRule === "EVENODD" ? "evenodd" : "nonzero",
            "clip-rule": path.windingRule === "EVENODD" ? "evenodd" : "nonzero",
            ...attrs,
          });
        return;
      }
      if (outline || kind === "VECTOR") {
        for (const path of (outline ? outline[mode] : paths[s.pathsHash]) ||
          []) {
          el(g, "path", {
            d: path.data,
            "fill-rule": path.windingRule === "EVENODD" ? "evenodd" : "nonzero",
            ...attrs,
          });
        }
      } else if (kind === "LINE") el(g, "line", { x2: w, y2: h, ...attrs });
      else if (kind === "ELLIPSE") {
        const arc = s.arcData;
        if (
          arc &&
          Math.abs(arc.endingAngle - arc.startingAngle) < Math.PI * 2 - 0.0001
        ) {
          const start = arc.startingAngle,
            end = arc.endingAngle,
            r = arc.innerRadius;
          const startX = w / 2 + (w / 2) * Math.cos(start),
            startY = h / 2 + (h / 2) * Math.sin(start);
          const pt = (a, t) =>
            `${w / 2 + ((t * w) / 2) * Math.cos(a)} ${h / 2 + ((t * h) / 2) * Math.sin(a)}`;
          const big = Math.abs(end - start) > Math.PI ? 1 : 0;
          const sweep = end > start ? 1 : 0;
          let d = `M${startX} ${startY} A${w / 2} ${h / 2} 0 ${big} ${sweep} ${pt(end, 1)}`;
          if (r > 0 && r < 1)
            d += ` L${pt(end, r)} A${(r * w) / 2} ${(r * h) / 2} 0 ${big} ${1 - sweep} ${pt(start, r)} Z`;
          else if (r !== 1 && mode !== "stroke") d += ` L${w / 2} ${h / 2} Z`;
          el(g, "path", { d, ...attrs });
        } else
          el(g, "ellipse", {
            cx: w / 2,
            cy: h / 2,
            rx: w / 2,
            ry: h / 2,
            ...attrs,
          });
      } else {
        const [a, b, c, d] = corners(s, w, h);
        if (a === b && b === c && c === d)
          el(g, "rect", { width: w, height: h, rx: a, ...attrs });
        else
          el(g, "path", {
            d: `M${a} 0 H${w - b} Q${w} 0 ${w} ${b} V${h - c} Q${w} ${h} ${w - c} ${h} H${d} Q0 ${h} 0 ${h - d} V${a} Q0 0 ${a} 0Z`,
            ...attrs,
          });
      }
    }
    function write(g, n) {
      const { w, h, s, text } = n;
      if (!text) return;
      const size =
        Number(s.fontSize) || Number(s.segments?.[0]?.fontSize) || 14;
      const nowrap =
        s.textAutoResize === "WIDTH_AND_HEIGHT" ||
        (!text.includes("\n") && h < 1.6 * size);
      const box = el(g, "foreignObject", {
        width: w + 0.7,
        height: h + 1,
        overflow: "visible",
      });
      const wrap = document.createElement("div");
      Object.assign(wrap.style, {
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent:
          { CENTER: "center", BOTTOM: "flex-end" }[s.textAlignVertical] ||
          "flex-start",
      });
      const paragraph = document.createElement("div");
      const fill = list(s.fills).at(-1);
      Object.assign(paragraph.style, textStyle(s, size), {
        textAlign: (s.textAlignHorizontal || "left").toLowerCase(),
        color: color(
          fill?.color ||
            fill?.gradientStops?.[0].color || { r: 0.18, g: 0.18, b: 0.18 },
          fill?.opacity,
        ),
        whiteSpace: nowrap ? "pre" : "pre-wrap",
        wordBreak: nowrap ? "normal" : "break-word",
      });
      if (text.includes("〔已脱敏〕")) {
        paragraph.textContent = "已脱敏";
        Object.assign(paragraph.style, {
          opacity: 0.7,
          fontSize: Math.min(size, w / 3.2) + "px",
          overflow: "hidden",
          whiteSpace: "nowrap",
        });
      } else if (s.segments?.length) {
        for (const p of s.segments) {
          const span = document.createElement("span");
          const f = list(p.fills).at(-1);
          Object.assign(span.style, textStyle(p, size), {
            color: f?.color ? color(f.color, f.opacity) : "inherit",
          });
          span.textContent = p.characters ?? text.slice(p.start, p.end);
          paragraph.append(span);
        }
      } else paragraph.textContent = text;
      if (s.textTruncation === "ENDING" && s.maxLines > 0) {
        Object.assign(paragraph.style, {
          display: "-webkit-box",
          webkitLineClamp: s.maxLines,
          webkitBoxOrient: "vertical",
          overflow: "hidden",
        });
      }
      wrap.append(paragraph);
      box.append(wrap);
    }
    function stroke(g, n, p) {
      const { s, w, h } = n;
      if (s.outlineHash) {
        shape(g, n, { fill: paint(p, w, h) }, "stroke");
        return;
      }
      const exact = data.contours?.[s.contour];
      if (exact?.stroke) {
        let clip;
        if (s.strokeAlign === "INSIDE" && exact.fill && n.kind !== "LINE") {
          const key = id();
          shape(el(defs, "clipPath", { id: key }), n);
          clip = ref(key);
        }
        shape(g, n, { fill: paint(p, w, h), "clip-path": clip }, "stroke");
        return;
      }
      const col = paint(p, w, h),
        sw = typeof s.strokeWeight === "number" ? s.strokeWeight : 1;
      const edges = [
        s.strokeTopWeight,
        s.strokeRightWeight,
        s.strokeBottomWeight,
        s.strokeLeftWeight,
      ];
      if (
        edges.every((a) => typeof a === "number") &&
        new Set(edges).size > 1
      ) {
        const points = [
          [0, 0],
          [w, 0],
          [w, h],
          [0, h],
        ];
        edges.forEach((width, j) => {
          if (width > 0)
            el(g, "line", {
              transform:
                "translate(" +
                ([0, -1, 0, 1][j] *
                  (s.strokeAlign === "INSIDE"
                    ? 1
                    : s.strokeAlign === "OUTSIDE"
                      ? -1
                      : 0) *
                  width) /
                  2 +
                " " +
                ([1, 0, -1, 0][j] *
                  (s.strokeAlign === "INSIDE"
                    ? 1
                    : s.strokeAlign === "OUTSIDE"
                      ? -1
                      : 0) *
                  width) /
                  2 +
                ")",
              x1: points[j][0],
              y1: points[j][1],
              x2: points[(j + 1) % 4][0],
              y2: points[(j + 1) % 4][1],
              stroke: col,
              "stroke-width": width,
            });
        });
        return;
      }
      const inset =
        s.strokeAlign === "INSIDE" &&
        !["LINE", "VECTOR"].includes(n.kind) &&
        s.arcData?.innerRadius !== 1;
      let clip;
      if (inset) {
        const key = id();
        shape(el(defs, "clipPath", { id: key }), n);
        clip = ref(key);
      }
      shape(
        g,
        n,
        {
          stroke: col,
          "stroke-width": sw * (inset ? 2 : 1),
          "clip-path": clip,
          fill: "none",
          "stroke-linecap": s.strokeCap === "ROUND" ? "round" : "butt",
          "stroke-linejoin": s.strokeJoin === "ROUND" ? "round" : "miter",
          "stroke-dasharray": s.dashPattern?.join(" "),
        },
        "stroke",
      );
    }
    function outlineShadow(group, n, fx) {
      // With showShadowBehindNode=false the shadow is cast by the outline,
      // then the *entire* covered area is subtracted even for translucent fills.
      const key = id();
      const margin = Math.ceil(
        fx.radius * 2 +
          Math.abs(fx.offset.x) +
          Math.abs(fx.offset.y) +
          Math.abs(fx.spread || 0) +
          2,
      );
      const filter = el(defs, "filter", {
        id: key,
        filterUnits: "userSpaceOnUse",
        "color-interpolation-filters": "sRGB",
        x: -margin,
        y: -margin,
        width: n.w + margin * 2,
        height: n.h + margin * 2,
      });
      if (fx.spread)
        el(filter, "feMorphology", {
          in: "SourceAlpha",
          operator: fx.spread > 0 ? "dilate" : "erode",
          radius: Math.abs(fx.spread),
        });
      el(filter, "feGaussianBlur", { stdDeviation: fx.radius / 2 });
      el(filter, "feOffset", {
        dx: fx.offset.x,
        dy: fx.offset.y,
        result: "offset",
      });
      el(filter, "feComposite", {
        in: "offset",
        in2: "SourceAlpha",
        operator: "out",
        result: "outside",
      });
      el(filter, "feFlood", {
        "flood-color": color(fx.color),
        result: "shade",
      });
      el(filter, "feComposite", {
        in: "shade",
        in2: "outside",
        operator: "in",
      });
      const cast = el(group, "g", {
        filter: ref(key),
        "pointer-events": "none",
      });
      shape(cast, n, { fill: "#000" });
    }
    function bitmap(g, n, p) {
      // Avoid rasterizing a scaled image twice through an SVG pattern.
      const key = id(),
        { w, h } = n;
      shape(el(defs, "clipPath", { id: key }), n);
      const wrapper = el(g, "g", { "clip-path": ref(key) });
      const img = el(wrapper, "image", {
        href: images[p.imageHash],
        width: w,
        height: h,
        opacity: p.opacity,
        preserveAspectRatio:
          p.scaleMode === "FIT" ? "xMidYMid meet" : "xMidYMid slice",
      });
      img.addEventListener("error", () => {
        svg.dataset.error = String(p.imageHash);
      });
    }
    function render(parent, n, main = false) {
      if (!main && n.off) return;
      const { s, kind, w, h } = n;
      const group = kind === "GROUP";
      let transform;
      if (main) transform = group ? `translate(${-n.x} ${-n.y})` : undefined;
      else if (!group)
        transform = s.transform
          ? matrix(s.transform)
          : `translate(${n.x} ${n.y})`;
      const g = el(parent, "g", {
        transform,
        opacity: s.opacity < 1 && (!main || s.opacity) ? s.opacity : undefined,
        "data-layer": n.id,
      });
      seen.set(n.id, g);
      const filters = [];
      for (const effect of list(s.effects)) {
        if (
          effect.type === "BACKGROUND_BLUR" &&
          !card &&
          w > 0 &&
          h > 0 &&
          effect.radius > 0 &&
          kind !== "GROUP"
        ) {
          const key = id();
          shape(el(defs, "clipPath", { id: key }), n);
          const layer = el(g, "foreignObject", {
            width: w,
            height: h,
            "clip-path": ref(key),
            "pointer-events": "none",
          });
          const glass = document.createElement("div");
          Object.assign(glass.style, {
            width: "100%",
            height: "100%",
            backdropFilter: "blur(" + effect.radius / 2 + "px)",
          });
          layer.append(glass);
          continue;
        }
        if (
          effect.type === "DROP_SHADOW" &&
          !card &&
          !effect.showShadowBehindNode &&
          ["FRAME", "RECTANGLE", "INSTANCE", "ELLIPSE", "COMPONENT"].includes(
            kind,
          ) &&
          list(s.fills).some((p) => p.type !== "IMAGE") &&
          w > 0 &&
          h > 0
        ) {
          outlineShadow(g, n, effect);
          continue;
        }
        if (effect.type === "DROP_SHADOW" && effect.radius <= 40 && !card)
          filters.push(
            `drop-shadow(${effect.offset.x}px ${effect.offset.y}px ${effect.radius / 2}px ${color(effect.color)})`,
          );
        if (effect.type === "LAYER_BLUR" && !card)
          filters.push(`blur(${effect.radius / 2}px)`);
      }
      if (filters.length) g.style.filter = filters.join(" ");
      if (kind === "TEXT") {
        write(g, n);
        return;
      }
      if (!group) {
        if (s.regions) {
          const shapes = paths[s.pathsHash];
          s.regions.forEach((region, j) => {
            for (const f of list(region.fills))
              el(g, "path", {
                d: shapes[j].data,
                "fill-rule":
                  region.windingRule === "EVENODD" ? "evenodd" : "nonzero",
                fill: paint(f, w, h),
              });
          });
        } else
          for (const f of list(s.fills)) {
            if (
              f.type === "IMAGE" &&
              images[f.imageHash] &&
              !f.rotation &&
              ["FIT", "FILL"].includes(f.scaleMode)
            )
              bitmap(g, n, f);
            else shape(g, n, { fill: paint(f, w, h) });
          }
      }
      if (n.children.length && !s.outlineHash) {
        let layer = g;
        if (s.clipsContent && !group) {
          const key = id();
          shape(el(defs, "clipPath", { id: key }), n);
          layer = el(g, "g", { "clip-path": ref(key) });
        }
        let target = layer;
        for (const c of n.children) {
          if (c.off) continue;
          if (c.s.isMask) {
            const key = id();
            const mask = el(defs, "mask", {
              id: key,
              "mask-type": "alpha",
              maskUnits: "userSpaceOnUse",
              x: -w * 2,
              y: -h * 2,
              width: Math.max(500, w * 6),
              height: Math.max(500, h * 6),
            });
            render(mask, c);
            target = el(layer, "g", { mask: ref(key) });
          } else render(target, c);
        }
      }
      if (!group) for (const p of list(s.strokes)) stroke(g, n, p);
    }
    render(svg, root, true);
    return { svg, missing, seen };
  }
  window.drawSource = draw;
})();
