"""Create a reviewable HTML adaptation. Keep original data, DOM and scripts intact."""

import argparse, base64, contextlib, math, re
from pathlib import Path
from html.parser import HTMLParser
from knowledge import connect, record, edition
from pad_source import ROOT, read, digest, dump, file_hash, js
from publish_knowledge import css_value, color
from source_plan import make_plan, brief, ROLES, clean
from layer_bindings import layer_css
from figma_paths import data_url
from build_icons import NAV, RECORDER, INDEX, DEST, filename

ICONS = {**NAV, "标签数据": NAV["数据标签"], "任务列表": NAV["任务"]}
VARS = {
    "task-height": ("60120:96078", "height"),
    "menu-y": ("59971:25407", "paddingTop"),
    "menu-x": ("59971:25407", "paddingLeft"),
    "nav-radius": ("59971:16886", "cornerRadius"),
    "nav-w": ("59971:16886", "width"),
    "nav-h": ("59971:16886", "height"),
    "nav-pad": ("59971:16886", "paddingTop"),
    "button-x": ("60120:96076", "paddingLeft"),
    "button-w": ("60120:96076", "width"),
    "rec-line": ("60144:17805", "strokeWeight"),
    "rec-shadow": ("60144:17805", "effects"),
    "rec-height": ("60144:17805", "height"),
    "rec-size": ("60144:17691", "fontSize"),
    "rec-idle": ("60144:17805", "fills"),
    "rec-on": ("60144:17686", "fills"),
    "dialog-y": ("144411:32061", "paddingTop"),
    "kit-action": ("144411:33053", "fills"),
}


class SourceHTML(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=False)
        self.offsets = [0]
        self.close_head = None
        self.body = None
        self.original_scripts = []
        self.asset_refs = []
        self.offsets.extend(m.end() for m in re.finditer(r"\n", raw))
        self.feed(raw)
        self.close()

    def html_offset(self):
        line, col = self.getpos()
        return self.offsets[line - 1] + col

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "pad-skill-design" == a.get("id"):
            raise ValueError("input already contains the Pad design stylesheet")
        if tag == "body" and self.body is None:
            self.body = self.html_offset()
        if tag == "script":
            self.original_scripts.append(digest(self.get_starttag_text().encode()))
        if tag in {
            "img",
            "video",
            "source",
            "audio",
            "script",
            "embed",
            "iframe",
            "input",
            "link",
            "image",
            "object",
            "track",
        }:
            for key in ("src", "poster", "data", "href", "xlink:href", "srcset"):
                v = (a.get(key) or "").strip()
                if (
                    v
                    and not v.startswith(("data:", "#"))
                    and not (
                        tag == "link"
                        and a.get("rel")
                        not in ("stylesheet", "preload", "icon", "modulepreload")
                    )
                ):
                    self.asset_refs.append((tag, key))

    def handle_endtag(self, tag):
        if tag == "head" and self.close_head is None:
            self.close_head = self.html_offset()


def inject(raw, css):
    doc = SourceHTML(raw)
    if doc.asset_refs:
        raise ValueError(
            "embed external resources before offline delivery: "
            + str(sorted(set(doc.asset_refs)))
        )
    where = doc.close_head if doc.close_head is not None else doc.body
    if where is None:
        raise ValueError("missing a complete document head or body")
    if re.search(r"</style", css, re.I):
        raise ValueError("unsafe CSS terminator")
    insert = '<style id="pad-skill-design">\n' + css + "\n</style>\n"
    result = raw[:where] + insert + raw[where:]
    if raw != result[:where] + result[where + len(insert) :]:
        raise AssertionError("non-style content changed")
    return result, dict(
        offset=where,
        length=len(insert),
        sha256=digest(insert.encode()),
        sourceScripts=doc.original_scripts,
    )


def gradient(p, w, h):
    if p["type"] != "GRADIENT_LINEAR":
        raise ValueError("not a linear gradient")
    a, b, c = p["gradientTransform"][0]
    angle = math.degrees(math.atan2(a / w, -b / h)) % 360
    span = abs(a) + abs(b)
    origin = c + min(a, 0) + min(b, 0)
    stops = ", ".join(
        f"{color(z['color'], p.get('opacity', 1))} {(z['position'] - origin) * 100 / span:.5g}%"
        for z in p["gradientStops"]
    )
    return f"linear-gradient({angle:.5g}deg,{stops})"


def variables(c, names):
    index = read("standards/application-token-index.json")
    for name, (key, prop) in VARS.items():
        if key not in names:
            continue
        r = brief(c, key)
        e = record(c, key)["effective"]
        value = (
            gradient(e[prop][-1], e["width"], e["height"])
            if prop == "fills"
            else css_value(prop, e[prop])
        )
        index["ps-" + name] = dict(
            ns=r["ns"],
            nodeId=key,
            pageId=r["page"],
            property=prop,
            recordSha256=r["recordSha256"],
            css=value,
        )
    return index


def svg_url(c, ident, icons):
    item = icons[ident]
    if item.get("recordSha256") != brief(c, ident)["recordSha256"] or item.get(
        "category"
    ) not in ("navigation", "recorder"):
        raise ValueError("wrong icon source " + ident)
    raw = (DEST / filename(ident)).read_bytes()
    if digest(raw) != item["sha256"]:
        raise ValueError("icon data changed " + ident)
    return data_url(raw.decode()), item["width"], item["height"]


def vector_transform(e):
    m = e.get("transform")
    if not m:
        return f"translate({e['x']} {e['y']})"
    return (
        "matrix("
        + " ".join(str(m[row][col]) for col in range(3) for row in range(2))
        + ")"
    )


def recording_art(c, keys, urls):
    panel = record(c, "59971:25419")["effective"]
    group = record(c, "I59971:25419;60144:18177")["effective"]
    paths = []
    for key, url in zip(keys, urls):
        image = record(c, key)["effective"]
        instance = record(c, key.rsplit(";", 1)[0])["effective"]
        paths.append(
            f'<g opacity="{instance["opacity"]}" transform="{vector_transform(instance)}"><image width="{image["width"]}" height="{image["height"]}" transform="{vector_transform(image)}" preserveAspectRatio="xMidYMid slice" href="{url}"/></g>'
        )
    return data_url(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {panel["width"]} {panel["height"]}"><g transform="{vector_transform(group)}">{"".join(paths)}</g></svg>'
    )


def assets_for(c, plan):
    library = read(INDEX)
    if library["edition"] != edition():
        raise ValueError("stale source icon edition")
    icons = library["icons"]
    css = []
    images = []
    for rule in plan["rules"]:
        if rule.get("withIcon"):
            continue
        selector = "html :is(" + rule["selector"] + ")"
        if rule["role"] == "navitem":
            labels = {clean(name) for name in rule["labels"]}
            label = rule["iconHint"] or (
                next(iter(labels)) if len(labels) == 1 else None
            )
            ident = ICONS.get(label)
            if not ident:
                continue
            url, w, h = svg_url(c, ident, icons)
            if len(label) >= 4:
                line = record(c, "59971:16894")["effective"]["lineHeight"]
                if line["unit"] != "PERCENT":
                    raise ValueError("unexpected two-line label")
                css.append(
                    f"{selector}:not([hidden]){{line-height:{line['value'] / 100:.5g}}}"
                )
            css.append(
                f'{selector}::before{{content:"";display:block;margin:0 auto 4px;background:currentColor;mask:url("{url}") center/contain no-repeat;width:{w:.3f}px;height:{h:.3f}px}}'
            )
            images.append(
                dict(
                    brief(c, ident),
                    selector=rule["selector"],
                    usage="monochrome-mask",
                    layers=icons[ident]["layers"],
                    sha256=icons[ident]["sha256"],
                )
            )
        if rule["role"] == "recorder":
            ident = RECORDER
            url, w, h = svg_url(c, ident, icons)
            css.append(
                f'{selector}::before{{content:"";display:block;margin:0 auto 20px;width:{w:.3f}px;height:{h:.3f}px;background:url("{url}") center/contain no-repeat}}'
            )
            css.append(
                f"{selector}:is([aria-pressed=true],[data-recording=true],.recording)::before{{display:none}}"
            )
            images.append(
                dict(
                    brief(c, ident),
                    selector=rule["selector"],
                    usage="multi-colour-vector",
                    layers=icons[ident]["layers"],
                    sha256=icons[ident]["sha256"],
                )
            )
            if not any("录制" in label for label in rule["labels"]):
                continue
            # Only the two decorative vehicle silhouettes in the recording component.
            # Do not inline any of the demo account, photo, map or task data.
            urls = []
            media = read("pad/images.json")
            keys = (
                "I59971:25419;60144:17925;60120:96661",
                "I59971:25419;60144:17926;60120:96663",
            )
            for key in keys:
                f = record(c, key)["effective"]["fills"][-1]
                hsh = f["imageHash"]
                v = media[hsh]
                if (
                    v["scope"] != "bundled"
                    or not v["path"].endswith(".png")
                    or file_hash(ROOT / v["path"]) != v["sha256"]
                ):
                    raise ValueError("missing approved recording asset")
                urls.append(
                    "data:image/png;base64,"
                    + base64.b64encode((ROOT / v["path"]).read_bytes()).decode("ascii")
                )
                images.append(
                    dict(
                        brief(c, key),
                        selector=rule["selector"],
                        hash=hsh,
                        sha256=v["sha256"],
                        usage="decorative-image",
                    )
                )
            art = recording_art(c, keys, urls)
            css.append(
                f'{selector}::after{{content:"";pointer-events:none;position:absolute;inset:0;z-index:-1;background:url("{art}") center/cover no-repeat}}'
            )
    return "\n".join(css), images


def compose_css(plan, tokens, art):
    by_role = {key: [] for key in ROLES}
    for v in plan["rules"]:
        by_role[v["role"]].append(v["selector"])
    css = (ROOT / "core/prototype.css").read_text("utf-8")

    def selector(m):
        sources = by_role[m.group(1)]
        # :is() would assign the specificity of the deepest row to every
        # heading and button, masking the per-page layer styles below.
        if not sources:
            return ":not(*)"
        return ":where(" + ",".join(sources) + "):not([hidden]):not(#pad-skill-design)"

    css = re.sub(r":--pad\(([a-z]+)\)", selector, css)
    base_rules, breakpoint, smaller = css.partition("@media")
    css = base_rules + "\n" + layer_css(plan) + "\n" + breakpoint + smaller
    # Additional scoped properties come from the selected reference nodes.
    custom = [
        f"  --{name}: {item['css']};"
        for name, item in tokens.items()
        if name.startswith("ps-")
    ]
    base = (ROOT / "pad/assets/pad-tokens.css").read_text("utf-8")
    return base + "\n:root{\n" + "\n".join(custom) + "\n}\n" + css + "\n" + art


def compose(source, out, config=None):
    config = config or {}
    source = source.resolve()
    out = out.resolve()
    journeys = read(out / "source-journeys.json")
    if not journeys["pass"] or file_hash(source) != journeys["sha256"]:
        raise ValueError("source scan incomplete or belongs to another input")
    raw = source.read_bytes().decode("utf-8-sig")
    states = [read(out / ("source-" + x["id"] + ".json")) for x in journeys["screens"]]
    with contextlib.closing(connect()) as c:
        plan = make_plan(
            c, states, config.get("bindings", {}), config.get("layerBindings", {})
        )
        tokens = variables(c, set(plan["references"]))
        art, images = assets_for(c, plan)
        for title in ("retrieval", "instances", "masters", "evidence"):
            dump(out / (title + ".json"), plan.pop(title), True)
        layer_proof = out / "layer-evidence.json"
        dump(layer_proof, plan.pop("layerEvidence"), True)
        plan["layerEvidenceHash"] = file_hash(layer_proof)
        dump(out / "component-evidence.json", plan["references"], True)
        dump(out / "route-design-plan.json", plan["routes"], True)
        dump(out / "mapping.json", plan["rules"], True)
        dump(
            out / "design-plan.json",
            dict(
                approval="unreviewed",
                routes=plan["routes"],
                components=plan["rules"],
                reviewPending=plan["reviewPending"],
            ),
            True,
        )
        plan.update(
            sourceHash=journeys["sha256"],
            edition=edition(),
            tokens=tokens,
            assets=images,
        )
        dump(out / "sample-plan.json", plan, True)
        if any(p["reason"] == "only-shell-matched" for p in plan["reviewPending"]):
            raise ValueError("unmatched page body. Extend the role map and rescan")
        css = compose_css(plan, tokens, art)
    result, receipt = inject(raw, css)
    (out / "design.html").write_bytes(result.encode("utf-8"))
    receipt.update(
        sourceHash=journeys["sha256"],
        outputHash=file_hash(out / "design.html"),
        stylesheetHash=digest(css.encode()),
    )
    dump(out / "composition.json", receipt, True)
    print(
        js(
            dict(
                pages=len(plan["routes"]),
                mapped=len(plan["rules"]),
                reviewPending=len(plan["reviewPending"]),
                assets=len(images),
            )
        )
    )
    return plan


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--cases", type=Path)
    args = p.parse_args()
    compose(args.source, args.out, read(args.cases.resolve()) if args.cases else None)
