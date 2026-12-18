"""Verify the two pages by ID, order, type, record hash and resource closure.

Default verification rebuilds derivative tables in an isolated location and
compares their CONTENT. gzip headers and deflate implementations can vary.
"""

import argparse
import collections
import contextlib
import gzip
import hashlib
import tempfile
from pathlib import Path
from build_icons import verify_static
from import_fig import PLATE
from knowledge import (
    connect,
    edition,
    hidden,
    layer_file,
    search,
    where_used,
    detail,
    GROUPS,
)
from pad_source import (
    EXCLUDED,
    FILE_KEY,
    ROOT,
    NS,
    DB,
    PAGES,
    check_tree,
    collect,
    digest,
    file_hash,
    image_refs,
    js,
    master,
    packed,
    parent,
    read,
    role,
    spec,
    stream,
    style_refs,
    transitions,
)
from publish_knowledge import publish
from query_standard import RESOLVED

MANIFEST = "standards/resource-digests.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def files():
    paths = [ROOT / layer_file(ns) for ns in NS]
    paths += [
        ROOT / "pad" / f
        for f in (
            "snapshot.json",
            "images.json",
            "vectors.json.gz",
            "outlines.json.gz",
            "blobs.json.gz",
        )
    ]
    paths += [
        ROOT / "standards" / f
        for f in (
            "figma-link-input.json",
            "media-allowlist.json",
            "instance-media.json",
            "field-groups.json",
        )
    ]
    return {str(p.relative_to(ROOT).as_posix()): file_hash(p) for p in paths}


def manifest():
    check(read(MANIFEST) == files(), "resource digest mismatch")
    s = spec()
    meta = read("knowledge/catalog.json")
    snapshot = read("pad/snapshot.json")
    check(meta["edition"] == edition(), "stale knowledge bundle")
    check(
        meta["source"]["figma_file_key"] == snapshot["fileKey"] == FILE_KEY,
        "file identity",
    )
    check(s["canvasSha256"] == snapshot["canvasSha256"], "canvas revision")
    check(
        snapshot["export"] == s["exportedAt"] == meta["exportedAt"], "source timestamp"
    )
    check(set(GROUPS) == set(RESOLVED) and len(GROUPS) == 9, "field groups")
    for ns, (i, name) in PAGES.items():
        original = s["pages"][ns]
        items = meta[ns]
        check(
            len(items) == 1 and (items[0]["page"], items[0]["title"]) == (i, name),
            "wrong source page",
        )
        check(
            items[0]["file"] == layer_file(ns)
            and file_hash(ROOT / layer_file(ns)) == items[0]["sha256"],
            "changed partition " + ns,
        )
        check(
            items[0]["rows"]
            == meta["counts"][ns]
            == sum(original["types"].values()) + 1,
            "namespace counts",
        )
    check(
        set(meta["packed"])
        == {"samples", "definitions", "observations", "relations", "entries", "assets"},
        "missing knowledge module",
    )
    for name, h in meta["packed"].items():
        check(
            file_hash(ROOT / "knowledge" / (name + ".json.gz")) == h,
            "stale derived asset " + name,
        )
    return s, meta, snapshot


def media_check():
    images = read("pad/images.json")
    allowed = {
        **read("standards/media-allowlist.json"),
        **read("standards/instance-media.json"),
    }
    check(
        set(allowed) == {h for h in images if "path" in images[h]},
        "public media allowlist",
    )
    check(
        {p.name for p in (ROOT / "pad/images").iterdir()}
        == {Path(v["path"]).name for v in images.values() if "path" in v},
        "missing or orphaned public image",
    )
    for h, v in images.items():
        if h not in allowed:
            check(
                v["scope"] == "local-only" and "path" not in v,
                "restricted image exposed",
            )
            continue
        p = ROOT / v["path"]
        check(
            v["scope"] == "bundled"
            and p.parent == ROOT / "pad/images"
            and not p.is_symlink()
            and p.stem == h,
            "image path",
        )
        check(
            v.get("sourceSha256", v["sha256"]) == allowed[h], "unverified source " + h
        )
        check(
            v["sha256"] == file_hash(p) and p.stat().st_size == v["bytes"],
            "image bytes " + h,
        )
        if not v.get("metadataRemoved"):
            check(
                hashlib.sha1(p.read_bytes()).hexdigest() == h,
                "Figma image identity " + h,
            )
        else:
            check(v["sourceBytes"] > v["bytes"], "invalid metadata record")
    return images


def smoke(c, meta):
    counts = {
        row[0]: row[1]
        for row in c.execute("SELECT ns,count(*) FROM resource GROUP BY ns")
    }
    check(counts == meta["counts"], "index count")
    check(
        not search(c, node=EXCLUDED)
        and not search(c, title="Section 3", kind="SECTION"),
        "excluded section",
    )
    check(
        {r["id"] for r in search(c, ns="drafts", kind="SECTION", title="配置")}
        == {"59971:36219", "141010:79536"},
        "duplicate configuration sections collapsed",
    )
    button = detail(c, "components", "144411:33053")
    check(button["variantParent"] == "144411:33052", "UI KIT button grouping")
    frame = detail(c, "drafts", "59971:25405", True, True)
    check(
        frame["layout"] == dict(x=768, y=1150)
        and frame["instances"]
        and frame["expandedMasters"],
        "UI Design sample",
    )
    check(
        any(
            i["instance"] == "59971:25407"
            for i in where_used(c, "drafts", "59971:16824")["instances"]
        ),
        "menu reverse lookup",
    )
    return counts


def verify_records(c, s, meta, snap, images):
    seen = set()
    mixed = {}
    path_refs = set()
    outline_refs = set()
    empty = set()
    blobs = set()
    image_users = collections.defaultdict(set)
    refs = collections.defaultdict(list)
    counts = collections.Counter()
    edge_total = 0
    for ns in NS:
        graph = {}
        visibility = {}
        roots = {}
        page = PAGES[ns][0]
        rows = iter(
            c.execute(
                """SELECT r.*,p.record FROM resource r JOIN payload p USING(id)
                               WHERE ns=? ORDER BY ordinal""",
                (ns,),
            )
        )
        for j, (n, h) in enumerate(stream(layer_file(ns))):
            row = next(rows, None)
            i = n["id"]
            check(
                i not in seen
                and row is not None
                and row["id"] == i
                and row["ordinal"] == j,
                "missing, duplicate or reordered node " + i,
            )
            seen.add(i)
            graph[i] = n
            visibility[i] = hidden(n, visibility)
            up = parent(n) if i != page else None
            root = roots[i] = i if up in (None, page) else roots[up]
            target = master(n)
            check(
                (
                    row["title"],
                    row["kind"],
                    row["parent"],
                    row["page"],
                    row["hidden"],
                    row["master"],
                    row["root"],
                )
                == (n["name"], role(n), up, page, visibility[i], target, root),
                "index identity " + i,
            )
            check(row["sha"] == h == digest(row["record"].encode()), "record SHA " + i)
            check(not PLATE.search(row["record"]), "vehicle identifier in public record " + i)
            check(
                bool(n.get("projection")) == i.startswith("I"),
                "invalid projection " + i,
            )
            counts["expanded" if i.startswith("I") else "native"] += 1
            if i != page:
                e = n["effective"]
                check(e["type"] == role(n), "type conflict " + i)
                if e["type"] == "VECTOR" and e.get("fills") == {"mixed": True}:
                    mixed[i] = (e["pathsHash"], e["regions"])
                if e.get("emptyVectorPaths"):
                    empty.add(i)
                if e["type"] == "VECTOR":
                    check(
                        e.get("pathsHash") or e.get("emptyVectorPaths"),
                        "missing vector " + i,
                    )
                if e["type"] == "BOOLEAN_OPERATION":
                    outline_refs.add(e["outlineHash"])
                if e.get("pathsHash"):
                    path_refs.add(e["pathsHash"])
            for k, v in collect(n, {"commandsBlob", "vectorNetworkBlob"}):
                if type(v) is int:
                    blobs.add(str(v))
            edges = set()
            if target:
                refs[target].append(i)
                edges.add(("master", target))
            for value in image_refs(n):
                image_users[value].add(i)
                edges.add(("image", value))
            for value in transitions(n):
                edges.add(("transition", value))
            for item in style_refs(n).values():
                if item["target"]:
                    edges.add(("style", item["target"]))
            indexed = set(
                map(
                    tuple,
                    c.execute(
                        "SELECT relation,target FROM edge WHERE ns=? AND id=?", (ns, i)
                    ),
                )
            )
            check(indexed == edges, "different relationship " + i)
            edge_total += len(indexed)
        check(next(rows, None) is None, "extra index rows")
        check_tree(graph, ns, s)
        del graph
    check(
        counts["native"] == snap["native"]
        and counts["expanded"] == snap["expanded"]
        and len(seen) - len(PAGES) == snap["onlineProjection"],
        "offline and projected totals disagree",
    )
    check(set(snap["masked"]) <= seen, "redaction references unknown layer")
    check(
        set(image_users) == set(images)
        and all(
            sorted(users) == images[h]["nodes"] for h, users in image_users.items()
        ),
        "image usage",
    )
    vectors = packed("pad/vectors.json.gz")
    check(
        path_refs == set(vectors) and len(vectors) == snap["paths"],
        "missing or unused vectors",
    )
    for h, paths in vectors.items():
        check(digest(js(paths).encode()) == h, "vector path digest " + h)
    check(len(mixed) == 65, "multi-colour icon count")
    for i, (h, regions) in mixed.items():
        check(
            [p["windingRule"] for p in vectors[h]]
            == [p["windingRule"] for p in regions]
            and all(p["fills"] for p in regions),
            "vector colour regions " + i,
        )
    outlines = packed("pad/outlines.json.gz")
    check(
        set(outlines) == outline_refs and len(outlines) == snap["outlines"],
        "boolean outlines",
    )
    for h, o in outlines.items():
        check(digest(js(o).encode()) == h, "computed outline digest " + h)
    check(
        empty == {"I144411:33499;1793:49309", "I144411:33517;1793:49309"},
        "unexpected empty vectors",
    )
    raw = packed("pad/blobs.json.gz")
    check(
        blobs == set(raw) and len(raw) == snap["blobs"],
        "missing or unused geometry blob",
    )
    for b in raw.values():
        bytes.fromhex(b)
    relations = packed("knowledge/relations.json.gz")
    check(
        {m: v["instances"] for m, v in relations["masters"].items()} == refs,
        "master usage",
    )
    check(c.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity")
    return dict(
        records=len(seen),
        pages=len(PAGES),
        roots=len(s["targets"]),
        edges=edge_total,
        images=len(images),
        paths=len(vectors),
        outlines=len(outlines),
        mixed=len(mixed),
        blobs=len(blobs),
        excluded=0,
    )


def compare_derived():
    with tempfile.TemporaryDirectory(dir=DB.parent) as temp:
        root = Path(temp)
        publish(root)
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(root)
            other = ROOT / rel
            if p.suffix == ".gz":
                with gzip.open(p) as a, gzip.open(other) as b:
                    check(a.read() == b.read(), "different derived records " + str(rel))
            elif p.name == "catalog.json":
                a = read(p)
                b = read(other)
                a.pop("packed")
                b.pop("packed")
                check(a == b, "stale catalog")
            else:
                check(
                    p.read_text("utf-8") == other.read_text("utf-8"),
                    "stale " + str(rel),
                )


def verify(quick=False):
    s, meta, snapshot = manifest()
    images = media_check()
    with contextlib.closing(connect()) as c:
        counts = smoke(c, meta)
        icons = verify_static(c)
        if quick:
            return dict(index=counts, icons=icons, edition=meta["edition"])
        result = verify_records(c, s, meta, snapshot, images)
    compare_derived()
    return dict(
        result,
        icons=icons,
        edition=meta["edition"],
        derivatives="verified",
        review="pending",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--quick",
        action="store_true",
        help="check receipts, media and real query examples only",
    )
    a = p.parse_args()
    print(js(verify(a.quick)))
