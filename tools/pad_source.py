"""Identity, scope and canonical encoding shared by all Pad tools."""

from pathlib import Path
import collections
import gzip
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / ".private/knowledge.sqlite"
NS = ("drafts", "components")
PAGES = {
    "drafts": ("59711:115883", "UI Design"),
    "components": ("144411:31425", "UI KIT"),
}
FILE_KEY = "lUJkb9uPihWaURQ6WTC9mk"
EXCLUDED = "142724:47123"
SCHEMA = 3


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def js(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def read(path):
    return json.loads((ROOT / path).read_text("utf-8-sig"))


def dump(path, data, pretty=False):
    path.parent.mkdir(exist_ok=True, parents=True)
    raw = (
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
        if pretty
        else js(data)
    )
    path.write_text(raw + "\n", encoding="utf-8", newline="\n")


def compressed(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with (
        path.open("wb") as f,
        gzip.GzipFile(filename="", mode="wb", fileobj=f, compresslevel=7, mtime=0) as z,
    ):
        if isinstance(data, (dict, list)):
            z.write(js(data).encode())
        else:
            for record in data:
                z.write((js(record) + "\n").encode())


def packed(path):
    with gzip.open(ROOT / path) as f:
        return json.load(f)


def stream(path):
    with gzip.open(ROOT / path, "rb") as z:
        for raw in z:
            yield json.loads(raw), digest(raw.rstrip(b"\r\n"))


def gid(g):
    if isinstance(g, dict) and "sessionID" in g and "localID" in g:
        return f"{g['sessionID']}:{g['localID']}"
    return None


def source_link(node):
    return f"https://www.figma.com/design/{FILE_KEY}/arena_pad?node-id={node.replace(':', '-')}"


def spec():
    s = read("standards/figma-link-input.json")
    if (
        s["source_file_key"] != FILE_KEY
        or {ns: (v["id"], v["name"]) for ns, v in s["pages"].items()} != PAGES
        or s["excluded"]
        != [
            dict(
                page_node_id=PAGES["drafts"][0],
                node_id=EXCLUDED,
                title="Section 3",
                policy="subtree",
            )
        ]
    ):
        raise ValueError("invalid Pad scope")
    roots = {}
    for row in s["targets"]:
        i = row["node_id"]
        if (
            i in roots
            or not re.fullmatch(r"\d+:\d+", i)
            or row["page_node_id"] != PAGES[row["namespace"]][0]
            or i == EXCLUDED
            or row["title"].strip().casefold() == "section 3"
        ):
            raise ValueError("unexpected root " + i)
        roots[i] = row
    for ns, p in s["pages"].items():
        if sum(row["rows"] for row in roots.values() if row["namespace"] == ns) != sum(
            p["types"].values()
        ):
            raise ValueError("inconsistent expected counts " + ns)
    return s


def parent(n):
    return n.get("parentId") or gid(n.get("parentIndex", {}).get("guid"))


def master(n):
    return gid((n.get("symbolData") or {}).get("symbolID")) or n.get(
        "effective", {}
    ).get("master")


def role(n):
    if n.get("isStateGroup"):
        return "COMPONENT_SET"
    return n.get("effective", {}).get("type") or {"SYMBOL": "COMPONENT"}.get(
        n["type"], n["type"]
    )


def collect(node, keys):
    """Walk nested instance overrides as well as primary values."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in keys:
                yield k, v
            if isinstance(v, (dict, list)):
                yield from collect(v, keys)
    elif isinstance(node, list):
        for v in node:
            yield from collect(v, keys)


def image_refs(n):
    hashes = set()
    for k, v in collect(n, {"image", "imageHash", "animatedImage"}):
        h = v.get("hash") if isinstance(v, dict) else v if k == "imageHash" else None
        if isinstance(h, str) and re.fullmatch("[0-9a-f]{40}", h):
            hashes.add(h)
    return sorted(hashes)


def style_refs(n):
    out = {}
    for k, v in n.items():
        if k.startswith("styleId") and isinstance(v, dict):
            out[k] = {"target": gid(v.get("guid", v)), "binding": v}
    for k, v in n.get("effective", {}).items():
        if k.endswith("StyleId") and v:
            out[k] = {"target": v, "basis": "effective"}
    return out


def transitions(n):
    return sorted(
        set(
            filter(
                None,
                (
                    gid(v) if k == "transitionNodeID" else v
                    for k, v in collect(n, {"transitionNodeID", "destinationId"})
                ),
            )
        )
    )


def tree(graph, ident):
    seen = set()
    todo = [ident]
    while todo:
        current = todo.pop()
        if current in seen or current not in graph:
            raise ValueError("missing, repeated or cyclic child " + current)
        seen.add(current)
        n = graph[current]
        yield n
        todo.extend(reversed(n["children"]))


def check_tree(graph, ns, s):
    page, name = PAGES[ns]
    targets = [t for t in s["targets"] if t["namespace"] == ns]
    root = graph.get(page)
    if (
        not root
        or root["name"] != name
        or root["type"] != "CANVAS"
        or root["children"] != [t["node_id"] for t in targets]
    ):
        raise ValueError("page identity, order or inclusion changed: " + ns)
    kinds = collections.Counter()
    total = 1
    for target in targets:
        i = target["node_id"]
        if graph[i]["name"] != target["title"] or parent(graph[i]) != page:
            raise ValueError("incorrect root " + i)
        count = 0
        ids = []
        for n in tree(graph, i):
            count += 1
            key = n["id"]
            if not re.fullmatch(r"(?:\d+:\d+|I\d+:\d+(?:;\d+:\d+)+)", key):
                raise ValueError("unexpected node ID " + key)
            if (
                EXCLUDED in key.split(";")
                or key.startswith("I" + EXCLUDED + ";")
                or role(n) == "SECTION"
                and n.get("name", "").strip().casefold() == "section 3"
            ):
                raise ValueError("excluded branch in output")
            if not key.startswith("I") and gid(n["guid"]) != key:
                raise ValueError("wrong source identity " + key)
            for child in n["children"]:
                if parent(graph[child]) != key:
                    raise ValueError("broken parent " + child)
            kinds[role(n)] += 1
            ids.append([key, parent(n), role(n)])
        if digest(js(ids).encode()) != target["treeSha256"]:
            raise ValueError("ordered child and parent digest mismatch " + i)
        if count != target["rows"]:
            raise ValueError(f"wrong subtree count {i}: {count} != {target['rows']}")
        total += count
    if total != len(graph) or kinds != s["pages"][ns]["types"]:
        raise ValueError("disconnected nodes or incomplete scope " + ns)
    return kinds
