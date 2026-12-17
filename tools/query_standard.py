"""Inspect raw fields alongside resolved values, including instance-only nodes."""

import argparse
import contextlib
import json
from knowledge import GROUPS, NS, connect, detail
from pad_source import packed

RESOLVED = {
    "identity": "type visible locked",
    "geometry": "x y width height transform minWidth maxWidth minHeight maxHeight constraints",
    "layout": "layoutMode layoutWrap primaryAxisSizingMode counterAxisSizingMode primaryAxisAlignItems counterAxisAlignItems layoutSizingHorizontal layoutSizingVertical layoutAlign layoutGrow layoutPositioning paddingTop paddingRight paddingBottom paddingLeft itemSpacing counterAxisSpacing layoutGrids overflowDirection clipsContent",
    "paint": "opacity blendMode fills strokes strokeWeight strokeAlign dashPattern strokeTopWeight strokeRightWeight strokeBottomWeight strokeLeftWeight effects cornerRadius topLeftRadius topRightRadius bottomRightRadius bottomLeftRadius cornerSmoothing strokeCap strokeJoin",
    "typography": "characters fontName fontSize fontWeight lineHeight letterSpacing textAlignHorizontal textAlignVertical textAutoResize textTruncation maxLines textCase textDecoration paragraphSpacing paragraphIndent segments",
    "bindings": "boundVariables explicitVariableModes fillStyleId strokeStyleId textStyleId effectStyleId gridStyleId",
    "component": "master variants overrides unavailable",
    "interaction": "reactions",
    "vector": "pathsHash regions outlineHash emptyVectorPaths booleanOperation arcData isMask maskType exportSettings",
}


def query(c, ns, ident, group=None, geometry=False):
    d = detail(c, ns, ident)
    result = {
        k: d[k]
        for k in (
            "ns",
            "id",
            "kind",
            "page",
            "parent",
            "root",
            "title",
            "hidden",
            "origin",
            "recordSha256",
            "source",
            "url",
        )
    }
    for name in [group] if group else GROUPS:
        eff = {
            k: d["effective"][k] for k in RESOLVED[name].split() if k in d["effective"]
        }
        if name == "vector" and geometry and eff.get("pathsHash"):
            eff["vectorPaths"] = packed("pad/vectors.json.gz")[eff["pathsHash"]]
        if name == "vector" and geometry and eff.get("outlineHash"):
            eff["outlines"] = packed("pad/outlines.json.gz")[eff["outlineHash"]]
        result[name] = dict(native=d["fields"][name], effective=eff)
    if "component" in result:
        result["component"]["masterReferences"] = d["masterReferences"]
        result["component"]["missingMasters"] = d["missingMasters"]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("namespace", choices=NS)
    p.add_argument("id")
    p.add_argument("--group", choices=GROUPS)
    p.add_argument(
        "--paths", action="store_true", help="include SVG path data in the vector group"
    )
    a = p.parse_args()
    with contextlib.closing(connect()) as c:
        print(
            json.dumps(
                query(c, a.namespace, a.id, a.group, a.paths),
                ensure_ascii=False,
                indent=2,
            )
        )
