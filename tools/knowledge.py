"""Offline Pad design queries. Rebuildable from the two checked-in partitions."""

import argparse
import collections
import contextlib
import functools
import gzip
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile
from pad_source import (
    DB,
    NS,
    PAGES,
    ROOT,
    SCHEMA,
    digest,
    file_hash,
    image_refs,
    js,
    master,
    parent,
    read,
    role,
    source_link,
    style_refs,
    transitions,
)

DEFAULT = DB
SOURCES = dict(PAGES)
GROUPS = read("standards/field-groups.json")
COLUMNS = "ns,id,title,kind,parent,page,master,source,sha,hidden,variant,hasInteraction,category,root,ordinal,origin"
SCHEMA_SQL = """
CREATE TABLE identity(sha TEXT NOT NULL);
CREATE TABLE resource(ns,id PRIMARY KEY,title,kind,parent,page,master,source,sha,hidden,variant,
 hasInteraction,category,root,ordinal,origin);
CREATE TABLE payload(id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE edge(ns,id,relation,target);
CREATE VIEW nodes AS SELECT ns namespace,r.id,title name,kind,source,record
 FROM resource r JOIN payload p ON r.id=p.id;
CREATE VIEW conflicts AS SELECT * FROM nodes WHERE 0;
"""
INDEX_SQL = """
CREATE INDEX parents ON resource(ns,parent);
CREATE INDEX masters ON resource(master);
CREATE INDEX titles ON resource(title COLLATE NOCASE);
CREATE INDEX kinds ON resource(ns,kind);
CREATE INDEX scope ON resource(ns,root);
CREATE INDEX edges ON edge(relation,target);
CREATE INDEX refs ON edge(ns,id);
"""


def layer_file(ns):
    if ns not in NS:
        raise ValueError("unknown namespace")
    return "pad/layers/" + ns + ".jsonl.gz"


def edition():
    return digest(
        js({layer_file(ns): file_hash(ROOT / layer_file(ns)) for ns in NS}).encode()
    )


def hidden(n, ancestors):
    e = n.get("effective", {})
    return bool(
        ancestors.get(parent(n), False)
        or n.get("visible") is False
        or e.get("visible") is False
        or e.get("opacity") == 0
        or n.get("opacity") == 0
        or n.get("isSoftDeleted")
        or n.get("phase") == "REMOVED"
    )


def index_rows(c, ns):
    file = layer_file(ns)
    page, name = PAGES[ns]
    visibility, roots, names = {}, {}, {}
    counts = collections.Counter()
    with gzip.open(ROOT / file, "rb") as f:
        for ordinal, line in enumerate(f):
            text = line.rstrip(b"\r\n")
            n = json.loads(text)
            ident = n["id"]
            up = parent(n)
            if not ordinal:
                if (ident, n["name"], n["type"]) != (page, name, "CANVAS"):
                    raise ValueError("incorrect partition " + ns)
                up = None
            elif up not in roots:
                raise ValueError("missing ancestor: " + ident)
            root = ident if up in (None, page) else roots[up]
            if root == ident:
                names[root] = n.get("name", "")
            visibility[ident] = hidden(n, visibility)
            roots[ident] = root
            kind = role(n)
            counts[kind] += 1
            effective = n.get("effective", {})
            events = n.get("prototypeInteractions") or effective.get("reactions")
            variant = n.get("variantPropSpecs") or effective.get("variants")
            c.execute(
                "INSERT INTO resource VALUES (" + ",".join(["?"] * 16) + ")",
                (
                    ns,
                    ident,
                    n.get("name", ""),
                    kind,
                    up,
                    page,
                    master(n),
                    file,
                    digest(text),
                    int(visibility[ident]),
                    int(bool(variant)),
                    int(bool(events)),
                    names[root],
                    root,
                    ordinal,
                    "expanded" if n.get("projection") else "native",
                ),
            )
            c.execute("INSERT INTO payload VALUES (?,?)", (ident, text.decode()))
            edges = [(ns, ident, "image", i) for i in image_refs(n)]
            edges.extend((ns, ident, "transition", i) for i in transitions(n))
            edges.extend(
                (ns, ident, "style", v["target"])
                for v in style_refs(n).values()
                if v.get("target")
            )
            if master(n):
                edges.append((ns, ident, "master", master(n)))
            c.executemany("INSERT INTO edge VALUES (?,?,?,?)", edges)
    return dict(counts)


def build(db=DB):
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    rev = edition()
    s = read("standards/figma-link-input.json")
    with tempfile.TemporaryDirectory(dir=db.parent) as temp:
        path = Path(temp) / "index.sqlite"
        with contextlib.closing(sqlite3.connect(path)) as c:
            c.executescript(
                f"PRAGMA page_size=16384;PRAGMA journal_mode=OFF;PRAGMA user_version={SCHEMA};"
                + SCHEMA_SQL
            )
            c.execute("INSERT INTO identity VALUES (?)", (rev,))
            counts = {ns: index_rows(c, ns) for ns in NS}
            for ns in NS:
                if counts[ns] != {**s["pages"][ns]["types"], "CANVAS": 1}:
                    raise ValueError("incomplete partition " + ns)
            c.executescript(INDEX_SQL)
            if (
                c.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or edition() != rev
            ):
                raise ValueError("index failed integrity check")
            c.commit()
        os.replace(path, db)
    return dict(revision=rev, counts={ns: sum(v.values()) for ns, v in counts.items()})


def connect(db=DB):
    if not db.is_file():
        raise ValueError("Run python tools/knowledge.py build first")
    c = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        if (
            c.execute("PRAGMA user_version").fetchone()[0] != SCHEMA
            or c.execute("SELECT sha FROM identity").fetchone()[0] != edition()
        ):
            raise ValueError("stale index, run python tools/knowledge.py build")
    except Exception:
        c.close()
        raise
    return c


@functools.lru_cache(maxsize=1)
def aliases():
    return read("knowledge/aliases.json")


@functools.lru_cache(maxsize=1)
def assets():
    return read("pad/images.json")


@functools.lru_cache(maxsize=1)
def masks():
    return read("pad/snapshot.json")["masked"]


def image_info(h):
    meta = assets()[h]
    return dict(hash=h, **{k: v for k, v in meta.items() if k != "nodes"})


def summary(r):
    d = dict(r)
    d["recordSha256"] = d["sha"]
    d["original"] = PAGES[d["ns"]][1]
    d["target"] = d["root"]
    d["url"] = source_link(d["id"])
    d["approval"] = "unreviewed"
    d["implementation"] = "unverified"
    d["states"] = [
        s.strip()
        for s in d["title"].split(",")
        if re.search(
            "状态|禁用|选中|disabled|loading|clicked|展开|收起|录制=|light|dark|default",
            s,
            re.I,
        )
    ]
    if d["id"] in masks():
        d["redacted"] = masks()[d["id"]]
    return d


def search(
    c,
    ns=None,
    node=None,
    title=None,
    keyword=None,
    category=None,
    parent=None,
    page=None,
    kind=None,
    used_by=None,
    limit=40,
    root=None,
    visible=False,
    origin=None,
):
    clauses = []
    params = []
    for name, value in [
        ("ns", ns),
        ("id", node),
        ("category", category),
        ("parent", parent),
        ("page", page),
        ("kind", kind),
        ("master", used_by),
        ("root", root),
        ("origin", origin),
    ]:
        if value is not None:
            clauses.append(name + "=?")
            params.append(value)
    if title is not None:
        clauses.append("trim(title)=trim(?)")
        params.append(title)
    if keyword:
        terms = list(dict.fromkeys([keyword, aliases().get(keyword, keyword)]))
        clauses.append(
            "("
            + " OR ".join(
                ["instr(lower(title||' '||category),lower(?))>0"] * len(terms)
            )
            + ")"
        )
        params += terms
    if visible:
        clauses.append("hidden=0")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rank = "hidden,kind NOT IN ('SECTION','COMPONENT_SET','COMPONENT','CANVAS'), origin!='native', ns, ordinal"
    if keyword:
        rank = (
            "hidden,CASE WHEN title=? THEN 0 WHEN instr(lower(title),lower(?)) THEN 1 WHEN instr(lower(title),lower(?)) THEN 2 ELSE 3 END,"
            + rank
        )
        params.extend([keyword, keyword, terms[-1]])
    q = "SELECT * FROM resource" + where + " ORDER BY " + rank + " LIMIT ?"
    return [summary(row) for row in c.execute(q, params + [limit])]


def record(c, ident):
    row = c.execute(
        "SELECT record,sha FROM payload JOIN resource USING(id) WHERE id=?", (ident,)
    ).fetchone()
    if not row or digest(row[0].encode()) != row[1]:
        raise ValueError("missing or changed record " + ident)
    return json.loads(row[0])


def subtree(c, ident):
    # Use the projected order stored in each source record, not numerical ID order.
    seen = set()
    pending = [ident]
    while pending:
        key = pending.pop()
        if key in seen:
            raise ValueError("cycle in tree " + key)
        seen.add(key)
        n = record(c, key)
        yield n
        pending.extend(reversed(n["children"]))


def ids_info(c, ids):
    q = "SELECT ns,id,kind,title,page,parent,source,sha,hidden FROM resource WHERE id IN (SELECT value FROM json_each(?)) ORDER BY ns, ordinal"
    return [dict(row) for row in c.execute(q, (js(sorted(set(ids))),))]


def where_used(c, ns, i):
    found = search(c, ns=ns, node=i)
    if not found or found[0]["kind"] not in ("COMPONENT", "COMPONENT_SET"):
        raise ValueError("select a component or component set by namespace + ID")
    wanted = (
        [i]
        if found[0]["kind"] == "COMPONENT"
        else [x["id"] for x in search(c, ns=ns, parent=i, kind="COMPONENT", limit=-1)]
    )
    rows = c.execute(
        """SELECT ns,page,id instance,title,parent,master,source,hidden,origin FROM resource
                      WHERE master IN (SELECT value FROM json_each(?)) ORDER BY ns,ordinal""",
        (js(wanted),),
    )
    items = [dict(r) for r in rows]
    return dict(source=found[0], count=len(items), instances=items)


def detail(c, ns, i, full=False, with_masters=False):
    rows = search(c, ns=ns, node=i)
    if not rows:
        raise ValueError("node unavailable in this scope: " + ns + "/" + i)
    row = rows[0]
    r = record(c, i)
    p = parent(r)
    anc = c.execute("SELECT kind FROM resource WHERE id=?", (p,)).fetchone()
    e = r.get("effective", {})
    props = r.get("componentPropDefs", [])
    res = dict(
        row,
        childIDs=r["children"],
        properties=props,
        variantValues=e.get("variants") or r.get("variantPropSpecs", []),
        variants=r["children"] if row["kind"] == "COMPONENT_SET" else [],
        variantParent=p if anc and anc[0] == "COMPONENT_SET" else None,
        fields={g: {k: r[k] for k in keys if k in r} for g, keys in GROUPS.items()},
        layout=r.get("size"),
        styleEvidence=style_refs(r),
        assets=[image_info(x) for x in image_refs(r)],
        transitions=transitions(r),
        interaction=r.get("prototypeInteractions") or e.get("reactions", []),
        effective=e,
        record=r,
    )
    nodes = list(subtree(c, i)) if full or with_masters else [r]
    instances = [[n["id"], master(n)] for n in nodes if role(n) == "INSTANCE"]
    ids = {k for _, k in instances if k}
    refs = ids_info(c, ids)
    known = {v["id"] for v in refs if v["kind"] == "COMPONENT"}
    res.update(
        instances=instances,
        masterReferences=refs,
        missingMasters=[[key, m] for key, m in instances if m not in known],
        sourceLinks={
            d["id"]: dict(
                id=d["id"], namespace=d["ns"], basis="same-file-id", sha=d["sha"]
            )
            for d in refs
        },
        subtreeAssets=[
            image_info(h) for h in sorted({h for n in nodes for h in image_refs(n)})
        ],
        interactions=[
            [
                n["id"],
                n.get("prototypeInteractions")
                or n.get("effective", {}).get("reactions"),
            ]
            for n in nodes
            if n.get("prototypeInteractions") or n.get("effective", {}).get("reactions")
        ],
    )
    if full or with_masters:
        res["nodes"] = nodes
        res["relatedStyles"] = sorted(
            {
                v["target"]
                for n in nodes
                for v in style_refs(n).values()
                if v.get("target")
            }
        )
    if with_masters:
        res["expandedMasters"] = [
            dict(d, nodes=list(subtree(c, d["id"]))) for d in refs if d["id"] in known
        ]
    return res


def export(c, out):
    with zipfile.ZipFile(out, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for row in c.execute("""SELECT r.ns,r.id,r.title,r.kind,r.sha FROM resource r LEFT JOIN resource p ON r.parent=p.id
          WHERE r.kind IN ('CANVAS','COMPONENT_SET','COMPONENT','SECTION') OR
          (r.kind='FRAME' AND p.kind IN ('SECTION','CANVAS')) ORDER BY r.ns,r.ordinal"""):
            ns, i = row[0], row[1]
            path = ns + "/" + i.replace(":", "-")
            z.writestr(path + ".json", js(detail(c, ns, i)))
            z.writestr(
                path + ".md",
                f"# {row['title']}\n\n{row['kind']} · {ns} · {i}\n\nSHA-256 `{row['sha']}`\n\n    python tools/knowledge.py show {ns} {i} --with-masters\n",
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    cmd = parser.add_subparsers(dest="action", required=True)
    build_cmd = cmd.add_parser("build")
    build_cmd.add_argument("--report", type=Path)
    find = cmd.add_parser("find")
    find.add_argument("--ns", choices=NS)
    for k in [
        "node",
        "title",
        "keyword",
        "category",
        "parent",
        "page",
        "kind",
        "root",
        "used_by",
    ]:
        find.add_argument(
            *dict.fromkeys(["--" + k, "--" + k.replace("_", "-")]), dest=k
        )
    find.add_argument("--origin", choices=["native", "expanded"])
    find.add_argument("--visible", action="store_true")
    find.add_argument("--limit", type=int, default=40)
    detail_cmd = cmd.add_parser("show")
    used = cmd.add_parser("where-used")
    for q in [detail_cmd, used]:
        q.add_argument("ns", choices=NS)
        q.add_argument("id")
    detail_cmd.add_argument("--tree", action="store_true")
    detail_cmd.add_argument("--with-masters", action="store_true")
    cmd.add_parser("export").add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "build":
            data = build(args.db)
            if args.report:
                args.report.write_text(js(data), encoding="utf8")
            print(js(data))
            return
        with contextlib.closing(connect(args.db)) as c:
            if args.action == "show":
                data = detail(c, args.ns, args.id, args.tree, args.with_masters)
            elif args.action == "where-used":
                data = where_used(c, args.ns, args.id)
            elif args.action == "export":
                export(c, args.output)
                return
            else:
                data = search(
                    c,
                    **{
                        k: v for k, v in vars(args).items() if k not in {"db", "action"}
                    },
                )
            print(js(data))
    except (ValueError, sqlite3.Error) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
