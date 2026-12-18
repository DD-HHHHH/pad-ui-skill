"""Join a scoped Kiwi snapshot to the Plugin API's effective instance layers.

The raw export retains Figma's true GUIDs, overrides, blob offsets and native
parent order. The resolved read supplies the rendered children of instances.
There is no traversal into referenced masters outside the two selected pages.
"""

import argparse
import collections
import hashlib
from pathlib import Path
import shutil
import zipfile

from import_fig import MASK, sanitize
from pad_source import (
    FILE_KEY,
    PAGES,
    ROOT,
    check_tree,
    compressed,
    digest,
    dump,
    file_hash,
    gid,
    image_refs,
    js,
    parent,
    read,
    role,
    spec,
    stream,
    tree,
)


def part_key(p):
    label, num = p.stem.rsplit("-", 1)
    return label, int(num)


def effective(folder, vectors):
    graph, order = {}, collections.defaultdict(list)
    next_offset, finished = {}, set()
    for f in sorted(folder.glob("*.json"), key=part_key):
        batch, offset = part_key(f)
        chunk = read(f)
        if (
            batch in finished
            or offset != next_offset.get(batch, 0)
            or offset != chunk["from"]
        ):
            raise ValueError("missing, repeated or out-of-order chunk " + f.name)
        values = chunk["values"]
        if not chunk["more"]:
            finished.add(batch)
        next_offset[batch] = offset + len(chunk["rows"])
        for i, p, t, name, x, y, w, h, s, k in chunk["rows"]:
            if i in graph:
                raise ValueError("duplicate projected ID " + i)
            style = {
                field: value
                for v in values[s].values()
                for field, value in values[v].items()
            }
            info = dict(type=t, x=x, y=y, width=w, height=h, **style, **values[k])
            paths = info.pop("vectorPaths", None)
            if paths == []:
                info["emptyVectorPaths"] = True
            if paths:
                key = digest(js(paths).encode())
                vectors[key] = paths
                info["pathsHash"] = key
            graph[i] = (p, name, info)
            order[p].append(i)
    if set(next_offset) != finished:
        raise ValueError("incomplete export: " + str(set(next_offset) - finished))
    return graph, order


def join(native, resolved, order, masks):
    merged = {}
    for i, n in native.items():
        if n["type"] == "CANVAS":
            merged[i] = n
            continue
        if i not in resolved:
            raise ValueError("native record missing in projected export " + i)
        if n["children"] != [j for j in order[i] if not j.startswith("I")]:
            raise ValueError("source children changed " + i)
    for i, (p, title, info) in resolved.items():
        redacted = set(masks.get(i, []))
        visible = sanitize(info, redacted)
        if i in native:
            n = native[i]
            if parent(n) != p:
                raise ValueError("parent mismatch " + i)
            if n["name"] not in (sanitize(title, redacted, "name"), MASK):
                # Trust the ZIP/UTF-8 string for the two private-use icon labels.
                if not (
                    n["type"] == "VECTOR"
                    and len(n["name"]) == 1
                    and ord(n["name"]) >= 0xF0000
                ):
                    raise ValueError("different source title " + i)
            dimensions = (
                (n["size"]["x"], info["width"]),
                (n["size"]["y"], info["height"]),
            )
            if any(raw is None for raw, _ in dimensions):
                # Figma exposes a zero extent for the non-finite vector fragments.
                # Preserve the original nulls and the resolved values separately.
                n["unresolvedNativeSize"] = True
            if any(
                (raw is None and shown != 0)
                or (raw is not None and abs(raw - shown) > 0.05)
                for raw, shown in dimensions
            ):
                raise ValueError("different source size " + i)
            if n.get("symbolData") and gid(n["symbolData"]["symbolID"]) != info.get(
                "master"
            ):
                raise ValueError("different master " + i)
            if "textData" in n and "characters" in visible:
                original = n["textData"].get("characters", "")
                if original == MASK:
                    visible["characters"] = MASK
                    visible.pop("segments", None)
                elif original != visible["characters"]:
                    if any(ord(c) > 65535 for c in original):
                        visible["characters"] = original
                    else:
                        raise ValueError("text differs from the original " + i)
        else:
            if not i.startswith("I") or i.split(";", 1)[0][1:] not in native:
                raise ValueError("unexpected non-native layer " + i)
            n = dict(
                id=i,
                parentId=p,
                name=sanitize(title, redacted, "name"),
                type=info["type"],
                visible=visible.get("visible", True),
                size=dict(x=info["width"], y=info["height"]),
                projection="instance-child",
            )
        if redacted:
            masks[i] = sorted(redacted)
            if "characters" in redacted:
                visible.pop("segments", None)
                visible["characters"] = MASK
        merged[i] = dict(n, children=order[i], effective=visible)
    return merged


def copy_images(merged, stage, source, out):
    media = read(stage / "images.json")
    usages = collections.defaultdict(list)
    for i, n in merged.items():
        for h in image_refs(n):
            usages[h].append(i)
    if not set(media).issubset(usages):
        raise ValueError("orphan image in staging area")
    extra = read("standards/instance-media.json")
    if set(usages) - set(media) != set(extra):
        raise ValueError("review the image references added by resolved instances")
    image_dir = out / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    if extra:
        if file_hash(source) != spec()["archiveSha256"]:
            raise ValueError("unrecognised .fig for projected images")
        with zipfile.ZipFile(source) as archive:
            for h, approval in extra.items():
                raw = archive.read("images/" + h)
                if (
                    digest(raw) != approval
                    or hashlib.sha1(raw).hexdigest() != h
                    or not raw.startswith(b"\x89PNG")
                ):
                    raise ValueError("reviewed instance image changed")
                (image_dir / (h + ".png")).write_bytes(raw)
                media[h] = dict(
                    sha256=approval,
                    bytes=len(raw),
                    path="pad/images/" + h + ".png",
                    scope="bundled",
                    effectiveOnly=True,
                )
    for h, v in media.items():
        v["nodes"] = sorted(usages[h])
        if "path" in v and not v.get("effectiveOnly"):
            filename = Path(v["path"]).name
            src = stage / "images" / filename
            if file_hash(src) != v["sha256"]:
                raise ValueError("changed image in staging area")
            shutil.copyfile(src, image_dir / filename)
    if {p.name for p in image_dir.iterdir()} != {
        Path(x["path"]).name for x in media.values() if x.get("path")
    }:
        raise ValueError("unexpected image left in target")
    from media import strip_published

    strip_published(image_dir, media)
    dump(out / "images.json", dict(sorted(media.items())))
    return media


def add_outlines(merged, folder):
    # Computed fill/stroke outlines are separate from the editable boolean
    # operands. Both matter: the former render holes, the latter remain editable.
    data = {}
    found = set()
    for i, n in merged.items():
        if role(n) != "BOOLEAN_OPERATION":
            continue
        o = n["effective"].pop("computedOutline", None)
        if o is None:
            continue
        h = digest(js(o).encode())
        data[h] = o
        found.add(i)
        n["effective"]["outlineHash"] = h
    for src in sorted(folder.glob("*.json")):
        for i, h, o in read(src):
            if (
                i in found
                or role(merged[i]) != "BOOLEAN_OPERATION"
                or digest(js(o).encode()) != h
            ):
                raise ValueError("unexpected boolean geometry " + i)
            data[h] = o
            found.add(i)
            merged[i]["effective"]["outlineHash"] = h
    if found != {i for i, n in merged.items() if role(n) == "BOOLEAN_OPERATION"}:
        raise ValueError("incomplete boolean outline set")
    return data


def apply_structure(s, folder, graph):
    if not folder.is_dir():
        # The standalone exporter writes all non-identity transforms into the
        # primary read. A separate structural file is optional in that format.
        return
    expected = {t["node_id"]: (t["rows"], t["treeSha256"]) for t in s["targets"]}
    seen = set()
    for f in sorted(folder.glob("*.json")):
        block = read(f)
        for i, count, h in block["summary"]:
            if expected.pop(i, None) != (count, h):
                raise ValueError("unexpected structural fingerprint " + i)
        for i, m in block["extra"]:
            if i in seen or i not in graph:
                raise ValueError("unexpected transform " + i)
            e = graph[i]["effective"]
            if "transform" in e and e["transform"] != m:
                raise ValueError("inconsistent transform " + i)
            e["transform"] = m
            seen.add(i)
    if expected:
        raise ValueError("incomplete structural fingerprint read")


def check_regions(graph, folder, vectors):
    # Figma returns a mixed fill for multi-region vectors. Use the actual paint
    # binding per region. SVG strings from a visual check are never embedded.
    for file in sorted(folder.glob("*.json")):
        for i, _, regions in read(file):
            e = graph[i]["effective"]
            if (
                "regions" in e
                or e.get("fills") != {"mixed": True}
                or e["type"] != "VECTOR"
            ):
                raise ValueError("unexpected region " + i)
            e["regions"] = regions
    for i, n in graph.items():
        e = n.get("effective", {})
        if e.get("type") == "VECTOR" and e.get("fills") == {"mixed": True}:
            paints = e.get("regions", [])
            if [r["windingRule"] for r in paints] != [
                r["windingRule"] for r in vectors[e["pathsHash"]]
            ]:
                raise ValueError("missing or inconsistent vector regions " + i)


def build(
    stage,
    folder,
    vectors_folder,
    source,
    out,
    inspection=False,
    outlines=None,
    structure=None,
    mixed=None,
):
    s = spec()
    native = {n["id"]: n for n, _ in stream(stage / "native.jsonl.gz")}
    receipt = read(stage / "receipt.json")
    if receipt["canvasSha256"] != s["canvasSha256"] or len(native) != receipt["native"]:
        raise ValueError("wrong staged edition")
    vectors = {}
    resolved, order = effective(folder, vectors)
    print("Online projection", len(resolved), flush=True)
    masks = receipt.pop("redacted")
    merged = join(native, resolved, order, masks)
    del resolved, native, order
    apply_structure(s, structure or folder.parent / "structure", merged)
    if vectors_folder:
        for f in sorted(vectors_folder.glob("*.json")):
            for i, h, paths in read(f):
                if (
                    digest(js(paths).encode()) != h
                    or merged[i]["effective"].get("pathsHash") != h
                ):
                    raise ValueError("different vector paths " + i)
                vectors[h] = paths
    expected = {
        n["effective"]["pathsHash"]
        for n in merged.values()
        if n.get("effective", {}).get("pathsHash")
    }
    missing = expected - set(vectors)
    print("Vectors", len(expected), "pending", len(missing), flush=True)
    layers = {}
    for ns, (page, name) in PAGES.items():
        records = {n["id"]: n for n in tree(merged, page)}
        types = check_tree(records, ns, s)
        print(ns, len(records), types, flush=True)
        layers[ns] = list(records)
    if sum(map(len, layers.values())) != len(merged):
        raise ValueError("unreachable records")
    if missing and not inspection:
        raise ValueError("missing vector fields. Complete the projection first.")
    if inspection:
        return
    out.mkdir(parents=True, exist_ok=True)
    check_regions(merged, mixed or folder.parent / "mixed", vectors)
    outlines = add_outlines(merged, outlines or folder.parent / "outline")
    compressed(out / "outlines.json.gz", dict(sorted(outlines.items())))
    copy_images(merged, stage, source, out)
    compressed(out / "vectors.json.gz", dict(sorted(vectors.items())))
    shutil.copyfile(stage / "blobs.json.gz", out / "blobs.json.gz")
    for ns, ids in layers.items():
        compressed(out / "layers" / (ns + ".jsonl.gz"), (merged[i] for i in ids))
    receipt.update(
        masked=masks,
        fileKey=FILE_KEY,
        onlineProjection=len(merged) - 2,
        expanded=len(merged) - receipt["native"],
        paths=len(vectors),
        outlines=len(outlines),
        export=s["exportedAt"],
    )
    receipt.pop("images")
    receipt.pop("bundled")
    dump(out / "snapshot.json", receipt)
    print("Merged", len(merged), "masked", len(masks))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", type=Path, default=ROOT / ".private/stage")
    p.add_argument("--live", type=Path, default=ROOT / ".private/live")
    p.add_argument("--vectors", type=Path)
    p.add_argument("--outlines", type=Path)
    p.add_argument("--structure", type=Path)
    p.add_argument("--mixed", type=Path)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, default=ROOT / "pad")
    p.add_argument("--inspect", action="store_true")
    a = p.parse_args()
    build(
        a.stage.resolve(),
        a.live.resolve(),
        a.vectors,
        a.source,
        a.out,
        a.inspect,
        a.outlines,
        a.structure,
        a.mixed,
    )
