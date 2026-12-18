"""Check an unpacked, read-only plugin export against every public effective layer.

Reports IDs and field names only. No raw business values or image content.
"""

import argparse
from collections import Counter
from pathlib import Path
from build_resources import effective
from import_fig import sanitize, MASK
from pad_source import NS, digest, js, packed, parent, read, stream
from knowledge import edition, layer_file


def compare(folder):
    vectors = {}
    resolved, order = effective(folder.resolve(), vectors)
    masked = read("pad/snapshot.json")["masked"]
    mismatches = Counter()
    examples = []
    outlines = {}
    count = 0

    def mismatch(i, k):
        mismatches[k] += 1
        if len(examples) < 25:
            examples.append([i, k])

    for ns in NS:
        for n, _ in stream(layer_file(ns)):
            if n["type"] == "CANVAS":
                continue
            count += 1
            i = n["id"]
            row = resolved.pop(i, None)
            if row is None:
                mismatch(i, "missing")
                continue
            p, title, raw = row
            if p != parent(n):
                mismatch(i, "parent")
            if n["children"] != order[i]:
                mismatch(i, "children")
            redacted = set(masked.get(i, []))
            if sanitize(title, redacted, "name") != n["name"] and n["name"] != MASK:
                mismatch(i, "name")
            found = sanitize(raw, redacted)
            if "characters" in redacted:
                found["characters"] = MASK
                found.pop("segments", None)
            if "computedOutline" in found:
                shape = found.pop("computedOutline")
                key = digest(js(shape).encode())
                found["outlineHash"] = key
                outlines[key] = shape
            expected = n["effective"]
            if found != expected:
                for k in sorted(set(found) | set(expected)):
                    if k not in expected or k not in found or found[k] != expected[k]:
                        mismatch(i, "effective." + k)
    for i in resolved:
        mismatch(i, "outside-or-added")
    for file, table in [("vectors", vectors), ("outlines", outlines)]:
        if table != packed("pad/" + file + ".json.gz"):
            mismatch("pad", file)
    return {
        "pass": not mismatches,
        "edition": edition(),
        "compared": count,
        "vectorPaths": len(vectors),
        "booleanOutlines": len(outlines),
        "changed": dict(mismatches),
        "examples": examples,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("live", type=Path)
    report = compare(p.parse_args().live)
    print(js(report))
    raise SystemExit(int(not report["pass"]))
