"""Resolve measured DOM roles inside their actual Pad source trees.

A matched frame authorizes looking inside that frame, not assigning its
identity to every control. Keep collisions as multiple independent witnesses.
Only allowlisted numeric and paint properties reach the generated CSS.
"""

import collections
import math
import re
from knowledge import detail, ids_info
from pad_source import parent, role, master
from publish_knowledge import color, css_value


def norm(s):
    return re.sub(r"[\s·]+", "", str(s or "")).casefold()


def unique(xs):
    keys = list(dict.fromkeys(xs))
    return keys[0] if len(keys) == 1 else None


def common(mappings):
    if not mappings:
        return {}
    return {
        k: v for k, v in mappings[0].items() if all(m.get(k) == v for m in mappings)
    }


def px(x, lo=0, hi=2000):
    if type(x) in (int, float) and math.isfinite(x) and lo <= x <= hi:
        return f"{x:.6g}px"


def solid(e, key="fills"):
    visible = (
        [p for p in (e.get(key) or []) if p.get("visible", True)]
        if isinstance(e.get(key), list)
        else []
    )
    if len(visible) == 1 and visible[0].get("type") == "SOLID":
        p = visible[0]
        if p.get("blendMode", "NORMAL") == "NORMAL" and p.get("opacity", 1) > 0:
            return color(p["color"], p.get("opacity", 1))


def text_properties(e, tint=True, weight=True):
    style = {"font-size": px(e.get("fontSize"), 8, 72)}
    if tint:
        style["color"] = solid(e)
    w = e.get("fontWeight")
    if weight and type(w) in (int, float) and 1 <= w <= 1000:
        style["font-weight"] = str(w)
    line = e.get("lineHeight") or {}
    if isinstance(line, dict) and line.get("unit") == "PIXELS":
        style["line-height"] = px(line.get("value"), 8, 120)
    elif isinstance(line, dict) and line.get("unit") == "PERCENT":
        if px(line.get("value"), 90, 250):
            style["line-height"] = f"{line['value'] / 100:.5g}"
    return style


def box_properties(e, name):
    style = {}
    if name in {
        "page",
        "shell",
        "rail",
        "panel",
        "card",
        "search",
        "header",
        "tag",
        "dialog",
        "button",
        "secondary",
    }:
        style["background-color"] = solid(e)
    if name in {
        "navitem",
        "panel",
        "card",
        "search",
        "recorder",
        "button",
        "secondary",
        "tag",
        "dialog",
    }:
        style["border-radius"] = px(e.get("cornerRadius"), 0, 1000)
    if name in {
        "navitem",
        "header",
        "tabs",
        "tab",
        "search",
        "recorder",
        "button",
        "secondary",
        "tag",
        "dialog",
    }:
        hi = {"header": 100, "recorder": 440, "dialog": 380}.get(name, 96)
        style["min-height"] = px(e.get("height"), 16, hi)
    if name in {
        "content",
        "panel",
        "card",
        "rail",
        "button",
        "secondary",
        "navitem",
        "dialog",
    } and e.get("layoutMode") in ("HORIZONTAL", "VERTICAL"):
        for edge in ("Top", "Right", "Bottom", "Left"):
            style["padding-" + edge.lower()] = px(e.get("padding" + edge), 0, 80)
        if name in {"content", "panel", "card"}:
            style["gap"] = px(e.get("itemSpacing"), 0, 64)
    if name in {"button", "secondary", "search", "card"}:
        style["border-color"] = solid(e, "strokes")
    if name in {"header", "panel", "recorder", "card"}:
        effects = [v for v in e.get("effects", []) if v.get("visible", True)]
        if len(effects) == 1 and effects[0]["type"] == "DROP_SHADOW":
            style["box-shadow"] = css_value("effects", effects)
    return style


class SourceTree:
    def __init__(self, c, key, nodes, records):
        self.key = key
        self.records = records
        info = {r["id"]: r for r in ids_info(c, (n["id"] for n in nodes))}
        self.meta = info
        self.nodes = {n["id"]: n for n in nodes if not info[n["id"]]["hidden"]}
        if key not in self.nodes:
            raise ValueError("hidden or missing design tree " + key)
        self.anc = {}
        self.text = collections.defaultdict(list)
        self.named = collections.defaultdict(list)
        for k, n in self.nodes.items():
            p = parent(n)
            self.anc[k] = [p] + self.anc[p] if p in self.anc else []
            e = n["effective"]
            if role(n) == "TEXT":
                t = norm(e.get("characters"))
                if t and "〔已脱敏〕" not in t:
                    self.text[t].append(k)
            else:
                self.named[n.get("name", "").strip().casefold()].append(k)
        direct = [i for i in self.nodes[key]["children"] if i in self.nodes]
        self.header = unique(i for i in direct if self.name(i) == "header")
        self.rail = unique(
            i for i in direct if re.fullmatch(r"menu\s*\d*|侧边栏", self.name(i))
        )
        self.content = [
            i
            for i in direct
            if i not in (self.header, self.rail)
            and self.kind(i) == "FRAME"
            and self.rail
            and self.e(i).get("x") == self.e(self.rail).get("width")
            and self.e(i)["width"] + self.e(self.rail)["width"] == self.e(key)["width"]
            and self.e(i)["height"] > self.e(key)["height"] * 0.4
        ]

    def e(self, k):
        return self.nodes[k]["effective"]

    def name(self, k):
        return self.nodes[k].get("name", "").strip().casefold()

    def kind(self, k):
        return role(self.nodes[k])

    def retain(self, k):
        if k not in self.nodes:
            raise ValueError(
                "missing, hidden or outside selected source tree " + str(k)
            )
        if k not in self.records:
            r = self.meta[k]
            self.records[k] = dict(
                ns=r["ns"],
                page=r["page"],
                parent=r["parent"],
                id=k,
                kind=r["kind"],
                recordSha256=r["sha"],
                source=r["source"],
                master=master(self.nodes[k]),
                variants=self.e(k).get("variants"),
            )

    def witness(self, ids, style, reason):
        ids = list(dict.fromkeys(i for i in ids if i))
        if not ids:
            return None
        for k in [self.key] + ids:
            self.retain(k)
        return dict(
            tree=self.key,
            nodeIds=ids,
            reason=reason,
            css={k: v for k, v in style.items() if v is not None},
        )

    def box(self, name, ids, reason):
        ids = [k for k in ids if k]
        return self.witness(
            ids, common([box_properties(self.e(k), name) for k in ids]), reason
        )

    def explicit(self, name, ident):
        self.retain(ident)
        if name == "page" and ident != self.key:
            raise ValueError("a page needs the selected frame itself")
        if name in {"title", "caption", "dialogbody", "link"}:
            if self.kind(ident) != "TEXT":
                raise ValueError("a text role needs a visible text layer")
            return self.witness(
                [ident], text_properties(self.e(ident)), "explicit-layer"
            )
        if self.kind(ident) not in {"FRAME", "COMPONENT", "INSTANCE", "GROUP"}:
            raise ValueError("a container role needs a visible container")
        return self.box(name, [ident], "explicit-layer")

    def select(self, item, data):
        name = item["role"]
        if name == "page":
            return self.box(name, [self.key], "selected-board")
        if name == "shell":
            style = box_properties(self.e(self.key), name)
            if self.header:
                style["--pad-header"] = px(self.e(self.header)["height"], 24, 100)
            if self.rail:
                style["--pad-rail"] = px(self.e(self.rail)["width"], 40, 160)
            return self.witness(
                [self.key, self.header, self.rail], style, "direct-layout"
            )
        if name == "header" and self.header:
            style = box_properties(self.e(self.header), name)
            bar = unique(
                k
                for k in self.nodes[self.header]["children"]
                if k in self.nodes and self.name(k) == "header"
            )
            if bar:
                e = self.e(bar)
                style["background-color"] = solid(e) or style.get("background-color")
                if e.get("layoutMode") == "HORIZONTAL":
                    style.update(
                        {
                            "padding-left": px(e.get("paddingLeft"), 0, 48),
                            "padding-right": px(e.get("paddingRight"), 0, 48),
                        }
                    )
            return self.witness([self.header, bar], style, "direct-header")
        if name in {"rail", "content"}:
            return self.box(
                name, [self.rail] if name == "rail" else self.content, "direct-layout"
            )
        if name in {"recorder", "tabs", "search"}:
            return self.module(name)
        if name in {"panel", "card"}:
            return self.container(item, data)
        if name in {
            "navitem",
            "title",
            "caption",
            "tag",
            "button",
            "secondary",
            "tab",
            "link",
        }:
            return self.labelled(item, data)
        return None

    def module(self, name):
        key = {"recorder": "录制", "tabs": "tab", "search": "mixed-input"}[name]
        k = unique(i for i in self.named[key] if self.kind(i) in ("INSTANCE", "FRAME"))
        if not k:
            return None
        if name == "recorder" and self.kind(k) != "INSTANCE":
            return None
        return self.box(name, [k], "unique-module")

    def anchors(self, item):
        name = item["role"]
        if name in {"recorder", "tabs", "search"}:
            m = self.module(name)
            return m["nodeIds"] if m else []
        label = norm(item["label"])
        hits = self.text.get(label, [])
        if name == "navitem":
            return [k for k in hits if self.rail in self.anc[k]]
        if name == "title" and any(
            a["role"] == "header" for a in item.get("ancestry", [])
        ):
            within = [k for k in hits if self.header in self.anc[k]]
            if within:
                return within
            # A route title may also include a state suffix. It still has to
            # start with the actual displayed header text in the selected tree.
            return [
                k
                for t, ids in self.text.items()
                if len(t) >= 2 and label.startswith(t)
                for k in ids
                if self.header in self.anc[k]
            ]
        hits = [
            k
            for k in hits
            if self.header not in self.anc[k] and self.rail not in self.anc[k]
        ]
        if name in {"button", "secondary", "tag", "tab"}:
            names = {
                "button": {"button", "按钮"},
                "secondary": {"button", "按钮"},
                "tag": {"tag", "标签"},
                "tab": {"tab", "tabs", "页签"},
            }
            return [
                k for k in hits if any(self.name(p) in names[name] for p in self.anc[k])
            ]
        return hits

    def container(self, item, data):
        """Find a painted surface supported by a labelled child or a module."""
        anchors = []
        for child in data:
            if child["role"] not in {
                "recorder",
                "tabs",
                "search",
                "button",
                "secondary",
                "title",
                "caption",
                "tag",
            }:
                continue
            near = next(
                (
                    a["selector"]
                    for a in child.get("ancestry", [])
                    if a["role"] in {"card", "panel"}
                ),
                None,
            )
            if near != item["selector"]:
                continue
            hits = self.anchors(child)
            if hits:
                anchors.append(hits)
        if not anchors:
            return None
        surfaces = None
        for group in anchors:
            options = set()
            for hit in group:
                for ancestor in self.anc[hit]:
                    if ancestor == self.key or ancestor in self.content:
                        break
                    e = self.e(ancestor)
                    if (
                        self.kind(ancestor) == "FRAME"
                        and e.get("width", 0) >= 160
                        and e.get("height", 0) >= 64
                        and px(e.get("cornerRadius"), 1, 64)
                        and solid(e)
                    ):
                        options.add(ancestor)
                        break
            if options:
                surfaces = options if surfaces is None else surfaces & options
        if not surfaces:
            return None
        return self.box(
            item["role"],
            sorted(surfaces),
            "nested-surface" if len(surfaces) == 1 else "shared-surface-values",
        )

    def labelled(self, item, data):
        name = item["role"]
        hits = self.anchors(item)
        if name == "tag" and len(hits) > 1:
            near = next(
                (a for a in item.get("ancestry", []) if a["role"] in {"panel", "card"}),
                None,
            )
            if near:
                surface = self.container(near, data)
                if surface:
                    hits = [
                        k
                        for k in hits
                        if any(p in self.anc[k] for p in surface["nodeIds"])
                    ]
        if not hits:
            return None
        if name in {"title", "caption", "link"}:
            if len(hits) != 1:
                return None
            return self.witness(
                hits, text_properties(self.e(hits[0])), "exact-visible-text"
            )
        styles = []
        nodes = []
        for k in hits:
            p = next(
                (i for i in self.anc[k] if self.kind(i) in ("FRAME", "INSTANCE")), None
            )
            if not p:
                return None
            if name in {"button", "secondary", "tag"}:
                p = next(
                    (
                        i
                        for i in self.anc[k]
                        if self.name(i) in {"button", "按钮", "tag", "标签"}
                    ),
                    None,
                )
                if not p:
                    return None
            # Tab and navigation states belong to the live DOM. A sample's
            # selected colour must never freeze another route or selected tab.
            dynamic = name in {"navitem", "tab"}
            style = box_properties(self.e(p), name)
            style.update(
                text_properties(self.e(k), tint=not dynamic, weight=not dynamic)
            )
            if dynamic and name == "navitem":
                style["width"] = px(self.e(p).get("width"), 32, 120)
            styles.append(style)
            nodes.extend([p, k])
        return self.witness(
            nodes,
            common(styles),
            "label-and-ancestry" if len(hits) == 1 else "shared-label-values",
        )


# The light and dark variants have different child IDs and divider geometry.
# Use a structural fallback only for the corresponding, plain confirmation.
DIALOGS = {
    (1, False): (
        "144411:32041",
        "144411:32043",
        "144411:32044",
        "144411:32045",
        "144411:32046",
        "144411:32048",
        "144411:32050",
    ),
    (1, True): (
        "144411:32051",
        "144411:32053",
        "144411:32054",
        "144411:32055",
        "144411:32056",
        "144411:32058",
        "144411:32060",
    ),
    (2, False): (
        "144411:32061",
        "144411:32062",
        "144411:32063",
        "144411:32064",
        "144411:32065",
        "144411:32066",
        "144411:32070",
        "144411:32068",
        "144411:32069",
    ),
    (2, True): (
        "144411:32071",
        "144411:32072",
        "144411:32073",
        "144411:32074",
        "144411:32075",
        "144411:32076",
        "144411:32080",
        "144411:32078",
        "144411:32079",
    ),
}


def kit_dialog(data):
    by_role = collections.defaultdict(list)
    for x in data:
        by_role[x["role"]].append(x)
    buttons = by_role["dialogbutton"]
    count = len(buttons)
    if (
        count not in (1, 2)
        or any(
            len(by_role[r]) != 1
            for r in ("dialog", "title", "dialogbody", "dialogfooter")
        )
        or any(
            x["role"]
            not in {"dialog", "title", "dialogbody", "dialogbutton", "dialogfooter"}
            or x.get("withIcon")
            for x in data
        )
        or any(
            x.get("parent") != by_role["dialogfooter"][0]["selector"] for x in buttons
        )
    ):
        return None
    if count == 2 and sum(bool(b.get("secondary")) for b in buttons) != 1:
        return None
    modal = by_role["dialog"][0]
    bg = modal.get("style", {}).get("background", "")
    m = re.fullmatch(r"rgb\((\d+),\s*(\d+),\s*(\d+)\)", bg)
    if not m:
        return None
    dark = sum(map(int, m.groups())) < 3 * 128
    return DIALOGS[count, dark]


def dialog_witness(tree, item, ids):
    root, content, heading, body, actions, divider, primary, *pair = ids
    props = tree.e(root)
    name = item["role"]
    if name == "dialog":
        style = box_properties(props, name)
        style.update(
            width=px(props["width"]),
            gap="0",
            **{"box-shadow": "none" if not props.get("effects") else None},
        )
        refs = [root]
    elif name in {"title", "dialogbody"}:
        k = heading if name == "title" else body
        style = text_properties(tree.e(k))
        style["text-align"] = "center"
        style["margin"] = "0"
        style["margin-inline"] = px(tree.e(content)["x"])
        style["margin-bottom"] = px(
            tree.e(content if k == heading else root)["itemSpacing"]
        )
        refs = [k, content, root]
    elif name == "dialogfooter":
        size = tree.e(actions)
        line = tree.e(divider)
        style = {
            "display": "flex",
            "align-items": "stretch",
            "box-sizing": "border-box",
            "margin": "0",
            "padding": "0",
            "gap": "0",
            "min-height": px(size["height"]),
            "border-top": f"{px(line['height'])} solid {solid(line)}",
        }
        if not pair:
            style["padding-top"] = px(size["itemSpacing"])
        refs = [actions, divider]
    elif name == "dialogbutton":
        k = pair[0] if pair and item.get("secondary") else primary
        style = text_properties(tree.e(k))
        style.update(
            {
                "background": "transparent",
                "border": "0",
                "border-radius": "0",
                "flex": "1 1 0",
                "min-width": "0",
                "min-height": px(tree.e(k)["height"]),
                "padding": "0",
                "text-align": "center",
            }
        )
        refs = [k]
        if pair and item.get("secondary"):
            line = tree.e(pair[1])
            ink = solid(line) or solid(line, "strokes")
            width = px(
                line["width"] if tree.kind(pair[1]) != "LINE" else line["strokeWeight"],
                0.1,
                3,
            )
            if ink and width:
                style["border-inline-end"] = f"{width} solid {ink}"
                refs.append(pair[1])
    else:
        return None
    return tree.witness(refs, style, "kit-dialog-structure")


def acceptable_selector(selector):
    # A selector comes from path() in current-layers.mjs, never a CSS snippet.
    return (
        isinstance(selector, str)
        and bool(selector.strip())
        and not re.search(r"[<{};\r\n]|/[*]", selector)
    )


def markers(state):
    result = set()
    for item in state.get("markers", []):
        selector = item["selector"]
        flag = item["flag"]
        if acceptable_selector(selector) and re.fullmatch(
            r'\[(?:(?:aria-(?:current|selected|pressed|expanded)|data-recording)="(?:true|false|page)"|open|hidden)\]|\.(?:active|is-active|recording)',
            flag,
        ):
            result.add(selector + flag)
    return result


def isolate(target, others, flags):
    """Choose sufficient positive markers or withhold the conflicting CSS.

    Never use a state fingerprint in the HTML. The page runs unmodified, so
    these conditions must be true in the real DOM behind every relevant state.
    """
    current = set(others)
    choices = set.intersection(*(flags[s] for s in target))
    result = []
    while current:
        rank = lambda m: (
            sum(m in flags[s] for s in current),
            m.endswith("[hidden]"),
            len(m),
            m,
        )
        if not choices:
            return None
        best = min(choices, key=rank)
        kept = {s for s in current if best in flags[s]}
        if kept == current or len(result) >= 4:
            return None
        result.append(best)
        current = kept
        choices.remove(best)
    return tuple(result)


def scoped_styles(rule, seen, flags):
    rows = {
        s: seen[s][rule["selector"]]
        for s in rule["states"]
        if rule["selector"] in seen[s]
    }
    values = collections.defaultdict(dict)
    for key, row in rows.items():
        for prop, val in row["css"].items():
            values[prop].setdefault(val, set()).add(key)
    style = collections.defaultdict(dict)
    withheld = []
    for prop, groups in values.items():
        for val, targets in groups.items():
            rest = set(rows) - targets
            guard = isolate(targets, rest, flags)
            if guard is None:
                withheld.append(
                    dict(
                        property=prop,
                        states=sorted(targets),
                        reason="no-distinct-dom-marker",
                    )
                )
                continue
            key = (guard, tuple(sorted(targets)))
            style[key][prop] = val
    rule["layerStyles"] = [
        dict(when=list(guard), states=list(keys), css=css)
        for (guard, keys), css in style.items()
    ]
    rule["layerSources"] = {
        k: [v["nodeIds"] for v in row["sources"]]
        for k, row in rows.items()
        if row["sources"]
    }
    if withheld:
        rule["withheld"] = withheld


def bind_layers(c, states, plan, selected_nodes, bindings):
    records = {}
    trees = {}
    flags = {}
    seen = {}
    extra_state_keys = set(bindings) - {s["fingerprint"] for s in states}
    if extra_state_keys:
        raise ValueError("layerBindings must use current state fingerprints")
    by_rule = {r["selector"]: r for r in plan["rules"]}

    def get(key, ns):
        if key not in trees:
            nodes = selected_nodes.get(key)
            if nodes is None:
                nodes = detail(c, ns, key, True)["nodes"]
            trees[key] = SourceTree(c, key, nodes, records)
        return trees[key]

    for state, route in zip(states, plan["routes"], strict=True):
        key = state["fingerprint"]
        flags[key] = markers(state)
        chosen = plan["retrieval"][key]
        selected = chosen["selected"]
        trees_for_state = []
        dialog = None
        basis = "role-only"
        data = [i for i in state["data"] if i.get("inside", True)]
        overrides = bindings.get(key, {})
        if not isinstance(overrides, dict) or set(overrides) - {
            x["selector"] for x in data
        }:
            raise ValueError(
                "layerBindings needs visible selectors in the active surface"
            )
        if selected and chosen["scope"] == "screen":
            trees_for_state = [get(selected["id"], "drafts")]
            basis = "selected-board"
        elif state.get("dialog"):
            dialog = kit_dialog(data)
            if dialog:
                trees_for_state = [get(dialog[0], "components")]
                basis = "kit-dialog-structure"
        elif chosen["reason"] == "ambiguous":
            candidates = chosen["candidates"]
            near = [v for v in candidates if candidates[0]["score"] - v["score"] < 8]
            if (
                len(near) >= 2
                and all(v["exact"] and v["scope"] == "screen" for v in near)
                and unique(v["parent"] for v in near)
            ):
                trees_for_state = [get(v["id"], "drafts") for v in near]
                basis = "shared-candidate-values"
        active = {}
        for item in data:
            selector = item["selector"]
            explicit = overrides.get(selector, item.get("layerId"))
            if (
                explicit is not None
                and item.get("layerId")
                and item["layerId"] != explicit
            ):
                raise ValueError("conflicting layer hints for " + selector)
            if explicit is not None and (
                not isinstance(explicit, str)
                or len(trees_for_state) != 1
                or selector not in by_rule
                or not explicit
            ):
                raise ValueError(
                    "layer hint needs one selected source tree and a supported role"
                )
            if selector not in by_rule:
                continue
            sources = []
            for tree in trees_for_state:
                if explicit is not None:
                    witness = tree.explicit(item["role"], explicit)
                elif dialog:
                    witness = dialog_witness(tree, item, dialog)
                else:
                    witness = tree.select(item, data)
                if witness:
                    sources.append(witness)
            # If one tied source has no match, neither source may supply CSS.
            complete = len(sources) == len(trees_for_state) and bool(sources)
            css = common([w["css"] for w in sources]) if complete else {}
            active[selector] = dict(
                role=item["role"], sources=sources, css=css, complete=complete
            )
        seen[key] = active
        route["layerEvidence"] = dict(
            basis=basis,
            trees=[t.key for t in trees_for_state],
            resolved=sum(bool(r["css"]) for r in active.values()),
            total=len(active),
        )
    for rule in plan["rules"]:
        scoped_styles(rule, seen, flags)
    plan["layerEvidence"] = {"records": records, "states": seen}


def layer_css(plan):
    lines = []
    for rule in plan["rules"]:
        for binding in rule.get("layerStyles", ()):
            guard = "".join(f":has({s})" for s in binding["when"])
            # Emit before the narrow-screen overrides. Preserve their original
            # specificity for padding and spacing adaptations on smaller screens.
            target = (
                ":where(html"
                + guard
                + ") :where("
                + rule["selector"]
                + "):not([hidden]):not(#pad-skill-design)"
            )
            body = ";".join(f"{p}:{v}" for p, v in binding["css"].items())
            lines.append(target + "{" + body + "}")
    return "\n".join(lines)
