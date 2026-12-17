"""Project native, pre-rounded outlines without changing editable vector paths.

A native path network omits per-vertex corner rounding. Figma stores the
filled curves and the expanded stroke as separate command streams. Reuse only
the logical master's own commands for a projected child whose shape matches.
"""

from figma_paths import commands
from pad_source import digest, js, packed, role


def shape_key(e):
    return [
        e.get(k)
        for k in (
            "width",
            "height",
            "pathsHash",
            "cornerRadius",
            "strokeWeight",
            "strokeAlign",
            "strokeCap",
            "strokeJoin",
            "dashPattern",
            "arcData",
        )
    ]


class Projection:
    def __init__(self):
        self.blobs = packed("pad/blobs.json.gz")
        self.by_id = {}
        self.contours = {}
        self.pending = []

    def collect(self, node, style):
        kind = role(node)
        if kind not in ("VECTOR", "LINE", "ELLIPSE"):
            return
        e = node["effective"]
        if e.get("regions") or e.get("outlineHash"):
            return
        if kind == "ELLIPSE":
            arc = e.get("arcData", {})
            if (
                not arc.get("innerRadius")
                and abs(arc.get("endingAngle", 0) - arc.get("startingAngle", 0))
                >= 6.28318
            ):
                return
        if kind == "VECTOR" and not (e.get("cornerRadius") or e.get("strokes")):
            return
        i = node["id"]
        if i.startswith("I"):
            self.pending.append((i.rsplit(";", 1)[-1], kind, shape_key(e), style))
            return
        result = {}
        for key in ("fill", "stroke"):
            paths = []
            for f in node.get(key + "Geometry", []):
                if f.get("commandsBlob") is None:
                    continue
                d = commands(self.blobs[str(f["commandsBlob"])])
                if d:
                    paths.append(
                        {
                            "data": d,
                            "windingRule": "EVENODD"
                            if f["windingRule"] in ("ODD", "EVENODD")
                            else "NONZERO",
                        }
                    )
            if paths:
                result[key] = paths
        if not result:
            return
        hashed = digest(js(result).encode())
        self.contours[hashed] = result
        style["contour"] = hashed
        self.by_id[i] = (kind, shape_key(e), hashed)

    def finish(self):
        for master, kind, key, style in self.pending:
            found = self.by_id.get(master)
            if found and (kind, key) == found[:2]:
                style["contour"] = found[2]
        return self.contours
