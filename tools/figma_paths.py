"""Small offline SVG exporter for Figma's already outlined monochrome vectors and union groups."""

import base64
import math
import struct


def num(x):
    if not math.isfinite(x):
        raise ValueError("non-finite path")
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


def commands(data):
    raw = bytes.fromhex(data)
    output = []
    pos = 0
    while pos < len(raw):
        opcode = raw[pos]
        pos += 1
        if opcode > 4:
            raise ValueError("unknown vector command")
        count = (0, 2, 2, 4, 6)[opcode]
        values = struct.unpack_from("<" + "f" * count, raw, pos)
        output.append("ZMLQC"[opcode] + " ".join(num(x) for x in values))
        pos += count * 4
    return "".join(output)


def color(c):
    return "#" + "".join(f"{round(255 * c[k]):02x}" for k in ("r", "g", "b"))


def export(graph, root, mask=False, box=None, image=None):
    gradients = []

    def paint(value, fallback):
        if not value:
            return fallback
        if value["type"] == "SOLID":
            return color(value["color"])
        if value["type"] not in ("GRADIENT_LINEAR", "GRADIENT_RADIAL"):
            raise ValueError("unsupported paint")
        name = "f" + str(len(gradients))
        matrix = value.get("transform", {})
        a = matrix.get("m00", 1)
        b = matrix.get("m01", 0)
        x = matrix.get("m02", 0)
        length = a * a + b * b
        if not length:
            raise ValueError("degenerate gradient")
        x1, y1 = -a * x / length, -b * x / length
        x2, y2 = x1 + a / length, y1 + b / length
        coords = " ".join(
            f'{key}="{num(v)}"'
            for key, v in (("x1", x1), ("y1", y1), ("x2", x2), ("y2", y2))
        )
        stops = "".join(
            f'<stop offset="{num(s["position"])}" stop-color="{color(s["color"])}" '
            f'stop-opacity="{num(s["color"].get("a", 1))}"/>'
            for s in value["stops"]
        )
        if value["type"] == "GRADIENT_RADIAL":
            d, e, y = (matrix[k] for k in ("m10", "m11", "m12"))
            det = a * e - b * d
            if not det:
                raise ValueError("singular radial")
            inv = " ".join(
                num(v / det) for v in (e, -d, -b, a, b * y - e * x, d * x - a * y)
            )
            gradients.append(
                f'<radialGradient id="{name}" cx="0.5" cy="0.5" r="0.5" gradientTransform="matrix({inv})">{stops}</radialGradient>'
            )
        else:
            gradients.append(
                f'<linearGradient id="{name}" {coords}>{stops}</linearGradient>'
            )
        return "url(#" + name + ")"

    def node(i, union=None):
        r = graph[i]
        if not r.get("visible", True) or r.get("opacity") == 0:
            return ""
        if r.get("booleanOperation") not in (None, "UNION"):
            raise ValueError("unsupported boolean")
        matrix = r["transform"]
        transform = (
            ""
            if i == root
            else ' transform="matrix('
            + " ".join(
                num(matrix["m" + x]) for x in ("00", "10", "01", "11", "02", "12")
            )
            + ')"'
        )
        chunks = []
        if r.get("booleanOperation") == "UNION":
            fills = [v for v in r.get("fillPaints", []) if v.get("visible", True)]
            if fills:
                union = fills[-1]
        if image:
            for fill in r.get("fillPaints", []):
                if fill.get("visible", True) and fill.get("type") == "IMAGE":
                    if fill.get("imageScaleMode") != "STRETCH":
                        raise ValueError("unsupported image scale")
                    src = image(fill["image"]["hash"])
                    if not src.startswith(
                        ("data:image/png;base64,", "data:image/jpeg;base64,")
                    ):
                        raise ValueError("image encoding")
                    size = r["size"]
                    chunks.append(
                        f'<image href="{src}" width="{num(size["x"])}" height="{num(size["y"])}" preserveAspectRatio="none"/>'
                    )
        for kind, paths in r.get("paths", {}).items():
            if not paths:
                continue
            fills = [v for v in r.get(kind + "Paints", []) if v.get("visible", True)]
            if not fills and union is None:
                continue
            for fill in [union] if union else fills:
                ink = "black" if mask else paint(fill, "black")
                alpha = 1 if mask else fill.get("opacity", 1)
                for path in paths:
                    d = commands(path["commandsBlob"])
                    rule = "evenodd" if path.get("windingRule") == "ODD" else "nonzero"
                    chunks.append(
                        f'<path d="{d}" fill="{ink}" opacity="{num(alpha)}" fill-rule="{rule}"/>'
                    )
        clip = None
        for child in r.get("children", []):
            part = node(child, union)
            if graph[child].get("mask") and part and image:
                clip = "clip" + str(len(gradients))
                gradients.append(
                    f'<mask id="{clip}" style="mask-type:alpha">{part}</mask>'
                )
            elif clip:
                chunks.append(f'<g mask="url(#{clip})">{part}</g>')
            else:
                chunks.append(part)
        for effect in r.get("effects", []):
            if effect.get("type") == "FOREGROUND_BLUR" and effect.get("visible", True):
                f = "blur" + str(len(gradients))
                gradients.append(
                    f'<filter id="{f}" x="-150%" y="-250%" width="400%" height="600%"><feGaussianBlur stdDeviation="{num(effect["radius"] / 2)}"/></filter>'
                )
                transform += f' filter="url(#{f})"'
        return (
            f'<g{transform} opacity="{num(r.get("opacity", 1))}">'
            + "".join(chunks)
            + "</g>"
        )

    shape = node(root)
    if "<path " not in shape:
        raise ValueError("no renderable Figma paths " + root)
    size = graph[root]["size"]
    view = " ".join(map(num, box or [0, 0, size["x"], size["y"]]))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'
        + view
        + '"><defs>'
        + "".join(gradients)
        + "</defs>"
        + shape
        + "</svg>"
    )


def data_url(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
