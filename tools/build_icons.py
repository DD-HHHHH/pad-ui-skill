"""Export independently decodable SVGs from visible Pad source subtrees."""

import argparse
import contextlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET

from knowledge import connect, edition, search, subtree
from pad_source import ROOT, digest, file_hash, js, packed, read, dump

DEST = ROOT / "pad/assets/icons"
INDEX = ROOT / "standards/icon-index.json"
DIRECTORY = ROOT / "standards/icons.md"
NAV = {
    "工作台": "I59971:25407;59971:16884",
    "任务": "I59971:25407;59971:16887",
    "配置": "I59971:25407;59971:16890",
    "数据标签": "I59971:40872;59971:16939",
    "数据目录": "I59971:25407;59971:16896",
    "消息中心": "62075:145535",
    "设置": "I59971:43874;141634:32391",
}
RECORDER = "60144:17810"
SETS = {
    "59971:17575",
    "59971:17625",
    "59971:17763",
    "59971:17822",
    "59971:17855",
    "59971:17944",
}


def sources(c):
    items = {}

    def add(k, category, label=None):
        r = search(c, node=k, visible=True)
        if len(r) != 1 or r[0]["ns"] != "drafts":
            raise ValueError("not a visible application icon " + k)
        if k in items:
            raise ValueError("duplicate icon source " + k)
        items[k] = {
            s: r[0][s]
            for s in ("id", "ns", "page", "parent", "title", "recordSha256", "url")
        }
        items[k].update(category=category, label=label or r[0]["title"])

    for b in packed("knowledge/samples.json.gz"):
        if b["scope"] == "icon" and not b["hidden"]:
            add(b["id"], "frame")
    for b in packed("knowledge/entries.json.gz"):
        if b["parent"] in SETS and b["kind"] == "COMPONENT" and not b["hidden"]:
            add(b["id"], "variant")
    for label, k in NAV.items():
        add(k, "navigation", label)
    add(RECORDER, "recorder", "开始录制")
    return items


def check_svg(buf, k, allowed):
    svg = ET.fromstring(buf)
    if svg.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("invalid SVG " + k)
    ids = set()
    links = set()
    layers = []
    for n in svg.iter():
        tag = n.tag.split("}")[-1]
        if tag not in {
            "svg",
            "defs",
            "g",
            "path",
            "rect",
            "circle",
            "line",
            "ellipse",
            "clipPath",
            "mask",
            "linearGradient",
            "radialGradient",
            "stop",
            "polygon",
            "polyline",
            "filter",
            "feMorphology",
            "feGaussianBlur",
            "feOffset",
            "feComposite",
            "feFlood",
        }:
            raise ValueError("unexpected SVG element " + tag)
        if n.get("id"):
            if n.get("id") in ids:
                raise ValueError("duplicate SVG address")
            ids.add(n.get("id"))
        if n.get("data-layer"):
            layers.append(n.attrib["data-layer"])
        for prop, v in n.attrib.items():
            if (
                prop.lower().startswith("on")
                or "href" in prop.lower()
                or re.search(r"(?:javascript|https?|data):|NaN|Infinity", v, re.I)
            ):
                raise ValueError("external resource or invalid geometry " + k)
            if "url(" in v.lower():
                match = re.fullmatch(r"url\(#(icon-\d+)\)", v)
                if not match:
                    raise ValueError("unsupported reference")
                links.add(match[1])
    if not layers or layers[0] != k or not set(layers) <= allowed or not links <= ids:
        raise ValueError("cross-tree or missing reference " + k)
    return layers


def filename(k):
    return k.replace(":", "-").replace(";", "_") + ".svg"


def directory(icons):
    rows = [
        "# Pad 图标目录",
        "",
        "预览沿用源图层颜色。点击节点 ID 可打开 Figma。下载完整仓库后也可以在 [离线查看器](../knowledge/index.html) 粘贴 ID，检查父级和每个子图层。",
        "",
        "同名原稿按节点分别列出。需要背景模糊、文本或位图的条目保留在原稿库中。独立 SVG 的宽高、可见图层、文件和记录摘要见[机器索引](icon-index.json)。",
        "",
    ]
    reasons = {
        "media": "含媒体",
        "text": "含文字",
        "background-blur": "依赖背景模糊",
        "empty-visible-paint": "无可见绘制",
    }
    for group, title in (
        ("navigation", "导航"),
        ("recorder", "录制"),
        ("variant", "组件变体"),
        ("frame", "小画板"),
    ):
        rows.extend(["## " + title, "", "| 图形 | 名称 | 节点 ID |", "|---|---|---|"])
        for k, row in icons.items():
            if row["category"] != group:
                continue
            preview = (
                f'<img src="../{row["path"]}" alt="" height="32">'
                if "path" in row
                else reasons[row["viewerOnly"]]
            )
            label = row["label"].replace("|", r"\|").replace("\n", " ").strip()
            rows.append(f"| {preview} | {label} | [{k}]({row['url']}) |")
        rows.append("")
    return "\n".join(rows)


def verify_static(c):
    """Validate published assets without Chromium, including index-only installs."""
    index = read(INDEX)
    rows = sources(c)
    icons = index["icons"]
    if (
        index["edition"] != edition()
        or set(rows) != set(icons)
        or index["count"] != len(rows)
    ):
        raise ValueError("wrong scope for SVG pack")
    files = set()
    for k, row in rows.items():
        item = icons[k]
        if any(item.get(key) != value for key, value in row.items()):
            raise ValueError("stale icon source " + k)
        if "viewerOnly" in item:
            if (
                item["category"] in ("navigation", "recorder")
                or "path" in item
                or item["viewerOnly"]
                not in {"media", "text", "background-blur", "empty-visible-paint"}
            ):
                raise ValueError("missing required icon " + k)
            continue
        file = DEST / filename(k)
        if item["path"] != file.relative_to(ROOT).as_posix() or item[
            "sha256"
        ] != file_hash(file):
            raise ValueError("changed SVG " + k)
        layers = check_svg(file.read_bytes(), k, {n["id"] for n in subtree(c, k)})
        if layers != item["layers"]:
            raise ValueError("SVG layer mismatch " + k)
        files.add(file)
    if set(DEST.glob("*.svg")) != files or index["standalone"] != len(files):
        raise ValueError("incomplete SVG directory")
    if DIRECTORY.read_text("utf-8") != directory(icons):
        raise ValueError("stale icon directory")
    return len(files)


def build(c, verify=False):
    items = sources(c)
    result = subprocess.run(
        ["node", "tools/render_icons.mjs"],
        input=js(list(items)).encode("utf-8"),
        cwd=ROOT,
        stdout=subprocess.PIPE,
        check=True,
    )
    actual = json.loads(result.stdout)
    if set(items) != set(actual):
        raise ValueError("incomplete icon export")
    files = {}
    for k, item in items.items():
        render = actual[k]
        if render.get("reason"):
            if item["category"] in {"navigation", "recorder"}:
                raise ValueError("required SVG unavailable " + k)
            item.update(viewerOnly=render["reason"])
            continue
        raw = (render["svg"] + "\n").encode()
        allowed = {n["id"] for n in subtree(c, k)}
        layers = check_svg(raw, k, allowed)
        if layers != render["layers"]:
            raise ValueError("SVG provenance " + k)
        file = DEST / filename(k)
        files[file] = raw
        item.update(
            width=render["width"],
            height=render["height"],
            layers=layers,
            path=file.relative_to(ROOT).as_posix(),
            sha256=digest(raw),
        )
    index = dict(
        edition=edition(), count=len(items), standalone=len(files), icons=items
    )
    if verify:
        if read(INDEX) != index or set(DEST.glob("*.svg")) != set(files):
            raise ValueError("SVG catalog changed")
        for file, buf in files.items():
            if file_hash(file) != digest(buf):
                raise ValueError("SVG bytes changed " + str(file))
    else:
        DEST.mkdir(parents=True, exist_ok=True)
        for file, buf in files.items():
            file.write_bytes(buf)
        dump(INDEX, index, True)
        DIRECTORY.write_text(directory(items), encoding="utf-8", newline="\n")
    print(js({k: v for k, v in index.items() if k != "icons"}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    args = p.parse_args()
    with contextlib.closing(connect()) as db:
        build(db, args.verify)
