"""Generate a compact, search-friendly offline projection of all scoped layers."""

from pathlib import Path
import argparse
import base64
import gzip
import json
from pad_source import ROOT, NS, PAGES, js, master, packed, parent, read, role, stream
from knowledge import layer_file, edition
from viewer_geometry import Projection

FIELDS = set(
    """opacity isMask maskType clipsContent fills strokes strokeWeight strokeAlign dashPattern
strokeTopWeight strokeRightWeight strokeBottomWeight strokeLeftWeight effects cornerRadius
topLeftRadius topRightRadius bottomRightRadius bottomLeftRadius strokeCap strokeJoin
layoutMode itemSpacing paddingLeft paddingRight paddingTop paddingBottom
fontName fontSize fontWeight lineHeight letterSpacing textAlignHorizontal textAlignVertical
textAutoResize textTruncation maxLines textCase textDecoration paragraphSpacing segments
pathsHash regions outlineHash booleanOperation arcData transform variants layoutSizingHorizontal
layoutSizingVertical layoutWrap""".split()
)


def clean(v):
    if isinstance(v, dict):
        return {
            k: clean(w)
            for k, w in v.items()
            if k
            not in {
                "boundVariables",
                "blendMode",
                "filters",
                "textStyleId",
                "imageFilters",
            }
        }
    if isinstance(v, list):
        return [clean(w) for w in v]
    return v


def project():
    styles = {}
    geometry = Projection()
    rows = []
    relations = packed("knowledge/relations.json.gz")
    media = read("pad/images.json")
    urls = {h: "../" + v["path"] if v.get("path") else None for h, v in media.items()}
    meta = read("knowledge/catalog.json")
    if meta["edition"] != edition():
        raise ValueError("stale catalog")
    for ns in NS:
        page = PAGES[ns][0]
        for n, _ in stream(layer_file(ns)):
            i = n["id"]
            e = n.get("effective", {})
            style = clean(
                {k: v for k, v in e.items() if k in FIELDS and v not in ([], None, {})}
            )
            geometry.collect(n, style)
            hidden = (
                n.get("visible") is False
                or e.get("visible") is False
                or e.get("opacity") == 0
                or n.get("opacity") == 0
                or n.get("isSoftDeleted")
                or n.get("phase") == "REMOVED"
            )
            rows.append(
                [
                    i,
                    parent(n) if i != page else None,
                    n["name"],
                    role(n),
                    int(bool(hidden)),
                    e.get("x", 0),
                    e.get("y", 0),
                    e.get("width", 0),
                    e.get("height", 0),
                    style,
                    e.get("characters"),
                    master(n),
                ]
            )
    contours = geometry.finish()
    for row in rows:
        row[9] = styles.setdefault(js(row[9]), len(styles))
    if sum(meta["counts"].values()) != len(rows):
        raise ValueError("viewer index count")
    return dict(
        revision=meta["edition"],
        fileKey=meta["source"]["figma_file_key"],
        pages={ns: list(info) for ns, info in PAGES.items()},
        coverage=read("knowledge/coverage.json"),
        aliases=read("knowledge/aliases.json"),
        sources=read("knowledge/sources.json"),
        entries=packed("knowledge/entries.json.gz"),
        screens={b["id"]: b["scope"] for b in packed("knowledge/samples.json.gz")},
        masks=list(read("pad/snapshot.json")["masked"]),
        rows=rows,
        styles=list(map(json.loads, styles)),
        interactions=relations["interactions"],
        images=urls,
        paths=packed("pad/vectors.json.gz"),
        outlines=packed("pad/outlines.json.gz"),
        contours=contours,
    )


PREFIX = 'window.PAD_SNAPSHOT="'


def make(out):
    data = project()
    raw = js(data).encode()
    payload = base64.b64encode(gzip.compress(raw, compresslevel=7, mtime=0)).decode()
    out.write_text(PREFIX + payload + '";\n', encoding="ascii", newline="\n")
    return dict(
        rows=len(data["rows"]), styles=len(data["styles"]), bytes=out.stat().st_size
    )


def verify(file):
    payload = file.read_text("ascii").strip()
    if not payload.startswith(PREFIX) or not payload.endswith('";'):
        raise ValueError("invalid offline asset")
    data = json.loads(
        gzip.decompress(base64.b64decode(payload[len(PREFIX) : -2], validate=True))
    )
    if data != project():
        raise ValueError("offline preview differs from layers")
    return dict(rows=len(data["rows"]), edition=data["revision"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "knowledge/data.js")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    print(js(verify(a.out) if a.verify else make(a.out)))
