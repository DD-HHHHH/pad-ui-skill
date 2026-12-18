"""Check one or more Pad plugin streams and assemble the private import folder."""

import argparse
import json
from pathlib import Path
import tempfile
import re

from knowledge import edition
from pad_source import ROOT, FILE_KEY, EXCLUDED, digest, dump, js, spec


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def row_keys(row, vals):
    need(isinstance(row, list) and len(row) == 10, "invalid layer row")
    i, up, t, title, *_ = row
    need(
        isinstance(i, str) and re.fullmatch(r"(?:\d+:\d+|I\d+:\d+(?:;\d+:\d+)+)", i),
        "invalid layer ID",
    )
    need(
        EXCLUDED not in i.lstrip("I").split(";")
        and up != EXCLUDED
        and not (t == "SECTION" and title.strip().lower() == "section 3"),
        "excluded branch",
    )

    def at(idx):
        need(
            type(idx) is int and 0 <= idx < len(vals) and isinstance(vals[idx], dict),
            "invalid style reference",
        )
        return vals[idx]

    for idx in at(row[8]).values():
        at(idx)
    at(row[9])
    return [i, up, t]


def validate_chunk(chunk, prior):
    need(
        isinstance(chunk, dict)
        and type(chunk.get("from")) is int
        and chunk["from"] == len(prior),
        "missing or repeated chunk",
    )
    rows, vals = chunk.get("rows"), chunk.get("values")
    need(
        isinstance(rows, list)
        and 0 < len(rows) <= 180
        and isinstance(vals, list)
        and type(chunk.get("more")) is bool,
        "invalid chunk",
    )
    prior.extend(row_keys(row, vals) for row in rows)


def process(path, output, targets, completed, version):
    with path.open(encoding="utf-8-sig") as src:
        head = json.loads(next(src, ""))
        need(
            head.get("format") == "pad-layer-stream-1"
            and head.get("fileKey") == FILE_KEY
            and head.get("edition") == version,
            "wrong file or export version",
        )
        roots = head.get("roots")
        need(
            isinstance(roots, list)
            and roots
            and all(root in targets for root in roots)
            and len(set(roots)) == len(roots)
            and not set(roots) & completed,
            "unknown or repeated source root",
        )
        position = 0
        prior = []
        total = 0
        finished = False
        for line in src:
            need(not finished, "extra data after end")
            item = json.loads(line)
            if "end" in item:
                need(
                    not prior and position == len(roots) and total == item["end"],
                    "truncated stream",
                )
                finished = True
                continue
            need(
                position < len(roots) and item.get("root") == roots[position],
                "unexpected root order",
            )
            root = roots[position]
            record = targets[root]
            chunk = item.get("chunk")
            validate_chunk(chunk, prior)
            need(len(prior) <= record["rows"], "unexpected layer count")
            if chunk["from"] == 0:
                need(chunk["rows"][0][3] == record["title"], "changed root title")
            if not chunk["more"]:
                need(
                    len(prior) == record["rows"]
                    and digest(js(prior).encode()) == record["treeSha256"],
                    "changed hierarchy, order or type at " + root,
                )
                total += len(prior)
                completed.add(root)
                prior = []
                position += 1
            name = root.replace(":", "-") + "-" + str(chunk["from"]) + ".json"
            dump(output / name, chunk)
        need(finished, "incomplete stream, no end marker")
    return total


def split(inputs, folder, partial=False):
    folder = folder.resolve()
    need(
        (ROOT / ".private").resolve() in folder.parents
        and not folder.exists()
        and not (ROOT / ".private").is_symlink(),
        "choose a new directory in .private/",
    )
    folder.parent.mkdir(parents=True, exist_ok=True)
    targets = {r["node_id"]: r for r in spec()["targets"]}
    done = set()
    version = edition()
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        staging = Path(temp) / "chunks"
        staging.mkdir()
        count = sum(process(p, staging, targets, done, version) for p in inputs)
        missing = sorted(set(targets) - done)
        need(done and (partial or not missing), "missing roots: " + ",".join(missing))
        chunks = len(list(staging.glob("*.json")))
        staging.rename(folder)
    return dict(
        edition=version,
        complete=not missing,
        roots=len(done),
        rows=count,
        chunks=chunks,
        missing=missing,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("streams", type=Path, nargs="+")
    p.add_argument("--out", type=Path, default=ROOT / ".private/live")
    p.add_argument(
        "--partial",
        action="store_true",
        help="inspect a subset without claiming complete coverage",
    )
    args = p.parse_args()
    print(js(split(args.streams, args.out, args.partial)))
