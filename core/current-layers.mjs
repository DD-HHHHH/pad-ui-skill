/* This function is serialized and run in the isolated browser.
 * Keep business content, geometry and interaction evidence separate so
 * changing a border cannot hide a changed field or a lost input. */
export function readDocument() {
  const norm = (s) =>
    String(s || "")
      .replace(/\s+/g, " ")
      .trim();
  const visible = (e) => {
    if (
      !e ||
      !e.getClientRects().length ||
      e.checkVisibility?.({
        opacityProperty: true,
        visibilityProperty: true,
      }) === false ||
      e.closest("[hidden],[inert],dialog:not([open])")
    )
      return false;
    const s = getComputedStyle(e),
      r = e.getBoundingClientRect();
    return (
      s.visibility !== "hidden" &&
      s.display !== "none" &&
      s.opacity !== "0" &&
      (r.width > 0 || r.height > 0)
    );
  };
  const label = (e) =>
    norm(
      e.getAttribute("aria-label") ||
        e.getAttribute("title") ||
        e.getAttribute("alt") ||
        e.getAttribute("placeholder") ||
        (e.matches("input")
          ? e.labels?.[0]?.innerText || e.name || e.type
          : e.innerText),
    ).slice(0, 140);
  const path = (e) => {
    if (e === document.body) return "body";
    const part = [];
    while (e && e !== document.body) {
      if (
        e.id &&
        document.querySelectorAll("#" + CSS.escape(e.id)).length === 1
      ) {
        part.unshift("#" + CSS.escape(e.id));
        break;
      }
      const siblings = Array.from(e.parentElement?.children || []).filter(
        (x) => x.localName === e.localName,
      );
      part.unshift(
        e.localName + ":nth-of-type(" + (siblings.indexOf(e) + 1) + ")",
      );
      e = e.parentElement;
    }
    if (e === document.body) part.unshift("body");
    return part.join(" > ");
  };
  const activeDialog = [
    ...document.querySelectorAll(
      "dialog[open],[role=dialog],[aria-modal=true],.modal,.drawer,.popup,[data-pad-role=dialog]",
    ),
  ]
    .filter(visible)
    .at(-1);
  const roleFor = (e) => {
    if (e.dataset.padRole) return e.dataset.padRole;
    if (e === document.body) return "page";
    const cls = Array.from(e.classList).join(" ").toLowerCase();
    const word = (re) => re.test(cls);
    if (e === activeDialog) return "dialog";
    if (activeDialog?.contains(e)) {
      if (
        e.matches("button,[role=button],input:is([type=button],[type=submit])")
      )
        return "dialogbutton";
      if (e.matches("p")) return "dialogbody";
      if (
        e.matches("form,div,footer") &&
        e.querySelector(
          ":scope > :is(button,[role=button],input[type=submit])",
        ) &&
        !e.querySelector(
          "input:not([type=submit],[type=button]),textarea,select,p,[role=heading],h1,h2,h3",
        )
      )
        return "dialogfooter";
      if (e.matches("header,footer")) return "";
    }
    if (
      e.matches("dialog,[role=dialog],[aria-modal=true]") ||
      word(/(^| )(dialog|modal|popup|drawer)( |$)/)
    )
      return "dialog";
    if (
      e.matches('[role="tablist"]') ||
      word(/(^| )(tabs|tab-bar|tabs-list)( |$)/)
    )
      return "tabs";
    if (
      e.closest("[role=tablist],.tabs,[data-pad-role=tabs]") &&
      e.matches("button,a,[role=tab]")
    )
      return "tab";
    if (e.matches("[role=tab]")) return "tab";
    if (
      e.matches("nav,aside,[role=navigation]") ||
      word(/(^| )(sidenav|side-?bar|rail|side-?menu)( |$)/)
    )
      return "rail";
    if (
      e.closest(
        "nav,aside,[role=navigation],.sidebar,.rail,[data-pad-role=rail]",
      ) &&
      e.matches("a,button,li,[role=button],[role=menuitem]") &&
      !(
        e.matches("li,[role=menuitem]") &&
        e.querySelector("a,button,[role=button],[role=menuitem]")
      )
    )
      return "navitem";
    if (
      e.matches("header,[role=banner]") ||
      word(/(^| )(top-?bar|header|page-header|app-header)( |$)/)
    )
      return "header";
    if (
      e.matches("main,[role=main]") ||
      word(/(^| )(page-content|workspace|main-content)( |$)/)
    )
      return "content";
    if (word(/(^| )(shell|app-shell|pad-layout|app-layout)( |$)/))
      return "shell";
    if (word(/(^| )(tag|badge|pill|chip)( |$)/)) return "tag";
    if (
      e.matches("[role=alert],[role=status]") ||
      word(/(^| )(toast|notice|alert|snackbar)( |$)/)
    )
      return "notice";
    if (
      e.matches("button,[role=button],input:is([type=button],[type=submit])")
    ) {
      if (
        /开始录制|停止录制|连续录制中/.test(label(e)) &&
        (word(/record/i) || e.clientWidth > 240)
      )
        return "recorder";
      if (e.closest("dialog,[role=dialog],[aria-modal=true],.modal"))
        return "dialogbutton";
      return word(/(^| )(ghost|quiet|secondary|outline|cancel|plain)( |$)/) ||
        e.hasAttribute("aria-expanded")
        ? "secondary"
        : "button";
    }
    if (
      e.matches(
        "input[type=checkbox],[role=switch],[role=checkbox],input[type=radio]",
      )
    )
      return "choice";
    if (
      e.matches("input[type=search],[role=searchbox]") ||
      (e.matches("input") && /搜索|查询|search/i.test(label(e)))
    )
      return "search";
    if (e.matches("input:not([type=hidden]),select,[role=combobox]"))
      return "input";
    if (e.matches("textarea")) return "textarea";
    if (e.matches("h1,h2,h3,[role=heading]")) return "title";
    if (
      e.matches("article") ||
      word(/(^| )(card|task-card|list-item|task-item|record-item)( |$)/)
    )
      return "card";
    if (
      word(/(^| )(panel|surface|card-list|task-list|list-panel)( |$)/) ||
      e.matches(
        "main section:has(> :is(h2,h3,[role=heading])):not(:has(section))",
      )
    )
      return "panel";
    if (
      e.matches("label,dt,small,time") ||
      word(/(^| )(muted|description|caption|meta)( |$)/)
    )
      return "caption";
    if (e.matches("table")) return "table";
    if (e.matches("th,td")) return "cell";
    if (e.matches("a[href]")) return "link";
    return "";
  };
  const interactive =
    "button,a[href],input:not([type=hidden]),select,textarea,[role=button],[role=tab],[role=link],[role=menuitem],[role=checkbox],[role=switch],summary,[onclick],[tabindex]:not([tabindex='-1']),[contenteditable=true],[data-action]";
  const data = [],
    controls = [],
    actions = [],
    fields = [],
    icons = [],
    tokens = [],
    media = [],
    pending = [],
    disabled = [],
    titles = [],
    overflow = [],
    text = [];
  const route = location.pathname + location.search + location.hash;
  const dimensions = (e) => {
    const r = e.getBoundingClientRect();
    return Object.fromEntries(
      ["x", "y", "width", "height"].map((k) => [
        k,
        Math.round(100 * r[k]) / 100,
      ]),
    );
  };
  const all = [document.body, ...document.body.querySelectorAll("*")].filter(
    (e) =>
      e instanceof HTMLElement &&
      !e.matches("script,style,link,template,noscript"),
  );
  const activeSource = all.find(
    (e) =>
      e.hasAttribute("data-pad-source") &&
      visible(e) &&
      (!activeDialog || e === activeDialog || activeDialog.contains(e)),
  );
  const activeTitle = all.find(
    (e) =>
      e.hasAttribute("data-pad-title") &&
      visible(e) &&
      (!activeDialog || e === activeDialog || activeDialog.contains(e)),
  );
  const activeParent = all.find(
    (e) =>
      e.hasAttribute("data-pad-parent") &&
      visible(e) &&
      (!activeDialog || activeDialog.contains(e)),
  );
  // Include the hidden tree here too. CSS :has() sees it, so a marker
  // there cannot safely distinguish two otherwise identical states.
  const markers = [];
  const flags = [
    '[aria-current="page"]',
    '[aria-current="true"]',
    '[aria-selected="true"]',
    '[aria-pressed="true"]',
    '[aria-pressed="false"]',
    '[aria-expanded="true"]',
    '[aria-expanded="false"]',
    "[open]",
    "[hidden]",
    ".active",
    ".is-active",
    ".recording",
    '[data-recording="true"]',
  ];
  const roles = new Map();
  for (const e of all) {
    for (const flag of flags)
      if (e.matches(flag)) markers.push({ selector: path(e), flag });
    if (visible(e)) roles.set(e, roleFor(e));
  }
  for (const e of all) {
    if (!roles.has(e)) continue;
    const name = roles.get(e),
      s = getComputedStyle(e),
      rect = dimensions(e);
    const id = path(e),
      tag = e.localName;
    const local = norm(
      Array.from(e.childNodes)
        .filter((n) => n.nodeType === 3)
        .map((n) => n.nodeValue)
        .join(" "),
    );
    if (local) text.push(local);
    if (e.matches("h1,h2,h3,h4,[role=heading],[data-page-title]"))
      titles.push(label(e));
    if (e.matches("img,video,audio,canvas")) {
      media.push({
        selector: id,
        kind: tag,
        alt: e.getAttribute("alt"),
        loaded: tag !== "img" || e.naturalWidth > 0,
        embedded: !e.currentSrc || /^(data|blob):/.test(e.currentSrc),
      });
    }
    if (e.querySelector(":scope>svg,:scope>img,:scope>i[class]"))
      icons.push({ selector: id, name: label(e) });
    const clickable = e.matches(interactive);
    const inside = !activeDialog || activeDialog.contains(e);
    if (name || clickable || local || e.hasAttribute("data-pad-layer")) {
      const ancestry = [];
      for (
        let p = e.parentElement;
        p && p !== document.documentElement;
        p = p.parentElement
      ) {
        if (roles.get(p))
          ancestry.push({ role: roles.get(p), selector: path(p) });
      }
      data.push({
        selector: id,
        role: name,
        tag,
        label: name || clickable ? label(e) : local.slice(0, 140),
        rect,
        layerId: e.getAttribute("data-pad-layer"),
        ancestry,
        inside,
        secondary:
          name === "dialogbutton" &&
          (e.matches(".cancel,.secondary,[value=cancel]") ||
            /^(取消|返回|关闭|稍后|cancel|back|close)$/i.test(label(e))),
        hint: e.getAttribute("data-pad-icon"),
        withIcon:
          !!e.querySelector("svg,img,i[class],.icon") ||
          !!getComputedStyle(e, "::before").backgroundImage.match(/^url/),
        style: {
          color: s.color,
          background: s.backgroundColor,
          radius: s.borderRadius,
          border: s.border,
          font: s.font,
          lineHeight: s.lineHeight,
          display: s.display,
          position: s.position,
          padding: s.padding,
          gap: s.gap,
          overflow: s.overflow,
          flexDirection: s.flexDirection,
        },
        parent: e.parentElement ? path(e.parentElement) : null,
        section:
          e.closest("section,article,main")?.getAttribute("aria-label") || null,
      });
    }
    if (
      name &&
      [
        "card",
        "panel",
        "dialog",
        "rail",
        "tabs",
        "header",
        "recorder",
      ].includes(name)
    ) {
      tokens.push({
        role: name,
        selector: id,
        title: label(e),
        area: rect.width * rect.height,
      });
    }
    if (
      name &&
      !["content", "shell", "rail", "tabs", "table"].includes(name) &&
      e.clientWidth &&
      e.scrollWidth - e.clientWidth > 2 &&
      !["auto", "scroll"].includes(s.overflowX) &&
      tag !== "input" &&
      tag !== "textarea" &&
      s.textOverflow !== "ellipsis"
    ) {
      overflow.push({ selector: id, amount: e.scrollWidth - e.clientWidth });
    }
    if (!clickable) continue;
    const value =
      e.type === "password"
        ? null
        : typeof e.value === "string"
          ? e.value
          : null;
    const state = {
      selector: id,
      tag,
      label: label(e),
      role: e.getAttribute("role"),
      disabled: e.matches(":disabled") || !!e.closest("[aria-disabled=true]"),
      readOnly: e.matches(
        "input[readonly],textarea[readonly],[aria-readonly=true]",
      ),
      checked: e.checked ?? null,
      selected: e.getAttribute("aria-selected"),
      current: e.getAttribute("aria-current"),
      pressed: e.getAttribute("aria-pressed"),
      expanded: e.getAttribute("aria-expanded"),
      value,
      options:
        tag === "select"
          ? Array.from(e.options, (o) => [
              o.value,
              o.text,
              o.selected,
              o.disabled,
            ])
          : null,
    };
    controls.push(state);
    if (e.matches("input,select,textarea,[contenteditable=true]"))
      fields.push(state);
    if (!inside) continue;
    if (state.disabled || state.readOnly) {
      disabled.push(state);
      continue;
    }
    const act = { selector: id, label: state.label };
    if (
      e.matches("a[href]") &&
      !/^(#|$)/.test(e.getAttribute("href")) &&
      !e.hasAttribute("download")
    ) {
      pending.push({ ...act, reason: "external-or-document-navigation" });
      continue;
    }
    if (e.matches("input[type=file]")) {
      pending.push({ ...act, reason: "file-input-needs-local-adaptation" });
    } else if (e.matches("select")) {
      for (const opt of e.options)
        if (!opt.disabled && !opt.selected)
          actions.push({ ...act, kind: "select", value: opt.value });
    } else if (
      e.matches(
        "input:not([type=submit],[type=button],[type=radio],[type=checkbox],[type=reset]),textarea,[contenteditable=true]",
      )
    ) {
      pending.push({ ...act, reason: "needs-input-case" });
    } else actions.push({ ...act, kind: "click" });
  }
  const heading = activeDialog
    ? [...activeDialog.querySelectorAll("h1,h2,h3,h4,[role=heading]")].find(
        visible,
      )
    : [
        ...document.querySelectorAll("h1,[role=heading],header h2,main h2"),
      ].find(visible);
  const labelledBy = norm(activeDialog?.getAttribute("aria-labelledby"))
    .split(/\s+/)
    .filter(Boolean)
    .map((id) => document.getElementById(id))
    .filter((e) => e && activeDialog.contains(e) && visible(e))
    .map((e) => e.innerText)
    .join(" ");
  const title = norm(
    activeTitle?.dataset.padTitle ||
      labelledBy ||
      activeDialog?.getAttribute("aria-label") ||
      heading?.innerText ||
      (activeDialog ? "" : titles[0] || document.title),
  );
  const business = {
    route,
    title,
    dialog: !!activeDialog,
    documentTitle: document.title,
    source: activeSource?.dataset.padSource || null,
    modes: markers.filter(({ flag }) => flag !== "[hidden]"),
    layerHints: data
      .filter((x) => x.layerId)
      .map(({ selector, layerId }) => ({ selector, layerId })),
    text,
    controls,
    media: media.map(({ selector, kind, alt }) => ({ selector, kind, alt })),
  };
  const css = [];
  for (const sheet of document.styleSheets) {
    try {
      for (const rule of sheet.cssRules)
        if (rule.type === CSSRule.MEDIA_RULE) css.push(rule.conditionText);
    } catch {
      css.push("unavailable-stylesheet");
    }
  }
  const header = all.find(
    (e) => visible(e) && e.matches("header,[data-pad-role=header]"),
  );
  return {
    business,
    route,
    title,
    titles,
    header: header ? label(header) : "",
    dialog: !!activeDialog,
    dialogSelector: activeDialog ? path(activeDialog) : null,
    markers,
    sourceId: activeSource?.dataset.padSource || null,
    sourceParent:
      activeSource?.dataset.padParent ||
      activeTitle?.dataset.padParent ||
      activeParent?.dataset.padParent ||
      null,
    actions,
    disabled,
    pending,
    fields,
    icons,
    modules: tokens,
    data,
    media,
    breakpoints: css,
    overflow,
    width: innerWidth,
    height: innerHeight,
    scrollWidth: document.documentElement.scrollWidth,
    domCount: all.length,
    hiddenCount: all.filter((e) => !visible(e)).length,
    uninspected: all
      .filter(
        (e) => visible(e) && (e.shadowRoot || e.matches("iframe,object,embed")),
      )
      .map(path),
  };
}
