"""Compare two equal-size PNGs without automatic alignment, resizing or masking."""

import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageStat


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(reference, candidate, threshold=0, max_ratio=0.005, masks=None, diff=None):
    if type(threshold) is not int or not (
        0 <= threshold <= 255 and 0 <= max_ratio <= 1
    ):
        raise ValueError("Invalid thresholds")
    with (
        Image.open(reference, formats=["PNG"]) as first,
        Image.open(candidate, formats=["PNG"]) as second,
    ):
        if first.size != second.size:
            raise ValueError("Viewport size mismatch")
        delta = ImageChops.difference(first.convert("RGBA"), second.convert("RGBA"))
    w, h = delta.size
    mask = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(mask)
    if masks is None:
        masks = []
    if not isinstance(masks, list):
        raise ValueError("Expected a list of pixel rectangles")
    for box in masks:
        if (
            not isinstance(box, list)
            or len(box) != 4
            or any(type(x) is not int for x in box)
            or not (0 <= box[0] <= box[2] < w and 0 <= box[1] <= box[3] < h)
        ):
            raise ValueError("Invalid mask bounds")
        draw.rectangle(box, fill=0)
    total = mask.histogram()[255]
    if not total:
        raise ValueError("No unmasked pixels")
    r, g, b, a = delta.split()
    maximum = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
    changed_image = ImageChops.multiply(
        maximum.point(lambda val: 255 if val > threshold else 0), mask
    )
    count = changed_image.histogram()[255]
    stats = ImageStat.Stat(delta, mask)
    if diff:
        if diff.suffix.lower() != ".png":
            raise ValueError("Use a new PNG path for --diff")
        diff.parent.mkdir(parents=True, exist_ok=True)
        with diff.open("xb") as out:
            Image.merge(
                "RGB", (changed_image, Image.new("L", (w, h)), Image.new("L", (w, h)))
            ).save(out, "PNG")
    return {
        "referenceSha256": sha(reference),
        "candidateSha256": sha(candidate),
        "width": w,
        "height": h,
        "masked": w * h - total,
        "masks": masks,
        "changed": count,
        "compared": total,
        "ratio": count / total,
        "threshold": threshold,
        "maxRatio": max_ratio,
        "meanAbsoluteRGBA": sum(stats.mean) / 4,
        "maxChannelDelta": max(hi for _, hi in stats.extrema),
        "pass": count / total <= max_ratio,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--threshold", type=int, default=0)
    p.add_argument("--max-ratio", type=float, default=0.005)
    p.add_argument(
        "--mask-json", type=Path, help="Inclusive pixel rectangles [x1,y1,x2,y2]"
    )
    p.add_argument("--diff", type=Path, help="New PNG path for red changed pixels")
    a = p.parse_args()
    masks = (
        json.loads(a.mask_json.read_text(encoding="utf-8-sig")) if a.mask_json else None
    )
    result = compare(a.reference, a.candidate, a.threshold, a.max_ratio, masks, a.diff)
    print(json.dumps(result))
    return int(not result["pass"])


if __name__ == "__main__":
    raise SystemExit(main())
