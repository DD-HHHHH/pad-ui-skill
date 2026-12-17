"""Bind private review records and implementation maps to actual Pad sources.

Only identity, method, scope and presence of evidence are machine-checkable.
Approvals are never created by the verification or scaffolding commands.
"""

import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import re
import sys

from knowledge import connect, edition
from pad_source import DB, FILE_KEY, PAGES, dump, js, read, source_link

BAD_KEYS = {"__proto__", "prototype", "constructor"}
LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,79}$")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(obj):
    if isinstance(obj, float) and obj.is_integer():
        return int(obj)
    if isinstance(obj, dict):
        return {k: canonical(obj[k]) for k in sorted(obj)}
    if isinstance(obj, list):
        return [canonical(v) for v in obj]
    return obj


def binding(mapping):
    return digest(js(canonical(mapping)))


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def key(row):
    need(isinstance(row, dict), "expected-object")
    ns, i = row.get("namespace"), row.get("nodeId")
    need(nonempty(ns) and nonempty(i), "invalid-source-identity")
    return ns, i


def unique(records, label, allow_empty=False):
    need(
        isinstance(records, list) and (allow_empty or records),
        "invalid-or-empty-" + label,
    )
    result = {}
    for item in records:
        k = key(item)
        need(k not in result, "duplicate-" + label + ":" + str(k))
        result[k] = item
    return result


def find(c, ns, i, kind=None):
    row = c.execute(
        """
    SELECT r.*,p.record FROM resource r JOIN payload p ON r.id=p.id
    WHERE r.ns=? AND r.id=?""",
        (ns, i),
    ).fetchone()
    need(
        row is not None and ns in PAGES and row["page"] == PAGES[ns][0],
        "source-not-found:" + str(i),
    )
    need(
        not row["hidden"] and row["sha"] == digest(row["record"]),
        "hidden-or-outdated-source:" + i,
    )
    need(
        not c.execute(
            "SELECT 1 FROM conflicts WHERE namespace=? AND id=? LIMIT 1", (ns, i)
        ).fetchone(),
        "conflicting-source:" + i,
    )
    if kind:
        need(row["kind"] == kind, "expected-" + kind + ":" + i)
    return row


def source(row):
    node = json.loads(row["record"])
    effective = node.get("effective", {})
    return dict(
        namespace=row["ns"],
        nodeId=row["id"],
        recordSha256=row["sha"],
        page=row["page"],
        root=row["root"],
        name=row["title"],
        kind=row["kind"],
        size=[effective.get("width"), effective.get("height")],
        variant=effective.get("variants") or {},
        source=row["source"],
        evidence=source_link(row["id"]),
    )


def permits(slots):
    return (
        isinstance(slots, list)
        and all(nonempty(s) and s not in BAD_KEYS for s in slots)
        and len(set(slots)) == len(slots)
    )


def ancestors(c, row, layout):
    """Return the exact child index path from a frame to an original instance."""
    cur = row
    visited = set()
    path = []
    while cur["id"] != layout["id"]:
        need(
            cur["id"] not in visited and cur["parent"],
            "target-outside-layout:" + row["id"],
        )
        visited.add(cur["id"])
        p = find(c, layout["ns"], cur["parent"])
        need(
            p["kind"]
            not in ("CANVAS", "SECTION", "INSTANCE", "COMPONENT", "COMPONENT_SET"),
            "target-outside-editable-layout:" + row["id"],
        )
        siblings = json.loads(p["record"]).get("children", [])
        need(cur["id"] in siblings, "inconsistent-parent-chain")
        path.append(siblings.index(cur["id"]))
        cur = p
    return list(reversed(path))


def target_facts(c, layout, target_id):
    r = find(c, layout["ns"], target_id, "INSTANCE")
    need(r["origin"] == "native", "expected-native-target")
    return dict(
        targetId=r["id"],
        targetRecordSha256=r["sha"],
        targetMasterId=r["master"],
        targetPath=ancestors(c, r, layout),
    )


def slot_node(c, row, label):
    need(nonempty(label) and label not in BAD_KEYS, "invalid-native-text-slot")
    hits = c.execute(
        """
        WITH RECURSIVE tree(id) AS (SELECT ? UNION ALL
           SELECT r.id FROM resource r JOIN tree t ON r.parent=t.id WHERE r.ns=?)
        SELECT r.id FROM tree t JOIN resource r USING(id)
        WHERE r.kind='TEXT' AND r.title=? AND r.hidden=0""",
        (row["id"], row["ns"], label),
    ).fetchall()
    need(
        len(hits) == 1 and "〔已脱敏〕" not in label,
        "ambiguous-or-missing-text-slot:" + label,
    )
    return hits[0][0]


def verify(c, approvals, mappings, catalog=None, request=None):
    errors = []
    proofs = []
    try:
        reviewed = unique(approvals, "approval")
        implementations = unique(mappings, "mapping")
        need(set(reviewed) == set(implementations), "approval-mapping-mismatch")
        cards = unique(catalog, "catalog") if catalog is not None else {}
        if request is not None:
            need(isinstance(request, dict), "invalid-request")
            need(request.get("blockers", []) == [], "unresolved-request-blockers")
            layout_key = key(request.get("layout"))
            need(
                layout_key in reviewed and set(cards) == set(reviewed) - {layout_key},
                "catalog-layout-mismatch",
            )
        else:
            layout_key = None
        revision = c.execute("SELECT sha FROM identity").fetchone()[0]
        for k, a in reviewed.items():
            ns, i = k
            m = implementations[k]
            r = find(c, *k)
            src = source(r)
            need(
                r["kind"] in ("FRAME", "COMPONENT") and r["origin"] == "native",
                "not-a-native-frame-or-component:" + i,
            )
            if layout_key:
                need(
                    r["kind"] == ("FRAME" if k == layout_key else "COMPONENT"),
                    "incorrect-role:" + i,
                )
            need(a.get("edition") == revision, "stale-edition:" + i)
            need(
                a.get("recordSha256") == m.get("recordSha256") == r["sha"],
                "source-hash-mismatch:" + i,
            )
            need(
                nonempty(a.get("reviewedBy")) and nonempty(a.get("reviewEvidence")),
                "review-evidence-missing:" + i,
            )
            need(
                nonempty(a.get("state")) and a["state"] == m.get("state"),
                "state-mismatch:" + i,
            )
            need(
                a.get("variant") == m.get("variant") == src["variant"],
                "variant-mismatch:" + i,
            )
            need(permits(a.get("slots")), "invalid-approved-slots:" + i)
            need(a.get("mappingSha256") == binding(m), "implementation-changed:" + i)
            if "componentKey" in m:
                raise ValueError("outside-component-import-disallowed")
            for audience in ("web", "figma"):
                checked = m.get(audience + "Reviewed", False)
                need(type(checked) is bool, "invalid-review-flag:" + i)
                if checked:
                    need(
                        nonempty(m.get(audience + "Evidence")),
                        audience + "-review-evidence-missing:" + i,
                    )
            need(
                m.get("webReviewed") or m.get("figmaReviewed"),
                "no-reviewed-output:" + i,
            )
            info = {**src, "edition": revision, "fileKey": FILE_KEY}
            if r["kind"] == "COMPONENT":
                if cards:
                    item = cards[k]
                    need(
                        item.get("name") == src["name"]
                        and item.get("evidence") == src["evidence"],
                        "catalog-source-mismatch:" + i,
                    )
                    need(
                        item.get("variant") == src["variant"]
                        and item.get("state") == a["state"],
                        "catalog-variant-mismatch:" + i,
                    )
                    need(
                        item.get("recordSha256") == r["sha"],
                        "catalog-hash-mismatch:" + i,
                    )
                    need(item.get("slots") == a["slots"], "catalog-slots-mismatch:" + i)
                    need(
                        item.get("aliases", []) == a.get("aliases", [])
                        and permits(item.get("aliases", [])),
                        "unreviewed-alias:" + i,
                    )
                for name in ("figmaSlots", "webSlots"):
                    slots = m.get(name, {})
                    need(
                        isinstance(slots, dict)
                        and set(slots) <= set(a["slots"])
                        and permits(list(slots.values())),
                        "slot-not-approved:" + i,
                    )
                if m.get("figmaReviewed"):
                    need(m.get("componentId") == i, "different-master:" + i)
                    info["textIds"] = {
                        label: slot_node(c, r, label)
                        for label in m.get("figmaSlots", {}).values()
                    }
            elif m.get("figmaReviewed"):
                placements = m.get("figmaPlacements")
                need(
                    isinstance(placements, dict) and placements,
                    "missing-native-placements",
                )
                seen = set()
                for label, d in placements.items():
                    need(
                        isinstance(d, dict)
                        and nonempty(label)
                        and label not in BAD_KEYS,
                        "invalid-placement",
                    )
                    target = target_facts(c, r, d.get("targetId"))
                    need(
                        all(name in d and d[name] == v for name, v in target.items()),
                        "stale-placement:" + label,
                    )
                    need(target["targetId"] not in seen, "duplicate-target")
                    seen.add(target["targetId"])
                    expected = (d.get("sourceNamespace"), d.get("componentId"))
                    need(
                        expected in reviewed and expected != k,
                        "unreviewed-placement-source",
                    )
                    need(
                        target["targetMasterId"] == expected[1]
                        or d.get("allowSwap") is True,
                        "unreviewed-swap:" + label,
                    )
            proofs.append(info)
    except (ValueError, TypeError, KeyError, IndexError) as error:
        errors.append({"reason": str(error)})
    return {
        "pass": not errors,
        "verifiedApprovals": len(proofs),
        "sources": proofs if not errors else [],
        "errors": errors,
        "note": "Checks source identity and evidence fields. Human authority, live Figma changes and visual accuracy still require review.",
    }


def scaffold(c, ns, layout_id, targets, out):
    need(
        not out.exists() or (out.is_dir() and not any(out.iterdir())),
        "use-a-new-private-folder",
    )
    layout = find(c, ns, layout_id, "FRAME")
    need(layout["origin"] == "native", "layout-must-be-native")
    request = {
        "name": "Pad · " + layout["title"],
        "outputs": ["figma"],
        "layout": {"namespace": ns, "nodeId": layout_id},
        "components": [],
    }
    catalog = []
    mappings = []
    approvals = []
    revision = edition()

    def add(row, is_layout=False):
        s = source(row)
        primary = {
            "namespace": row["ns"],
            "nodeId": row["id"],
            "state": s["name"] or row["id"],
            "variant": s["variant"],
            "recordSha256": s["recordSha256"],
        }
        if not is_layout:
            catalog.append(
                {**primary, "name": s["name"], "slots": [], "evidence": s["evidence"]}
            )
        approvals.append(
            {
                **primary,
                "edition": revision,
                "reviewedBy": "",
                "reviewEvidence": "",
                "mappingSha256": "",
                "slots": [],
            }
        )
        mapping = {
            **primary,
            "figmaReviewed": False,
            "figmaEvidence": "",
            "webReviewed": False,
            "webEvidence": "",
        }
        mapping.update(
            {"figmaPlacements": {}}
            if is_layout
            else {"componentId": s["nodeId"], "figmaSlots": {}, "webSlots": {}}
        )
        mappings.append(mapping)
        return mapping

    mapping = add(layout, True)
    masters = set()
    instance_ids = set()
    for name in targets:
        label, sep, query = name.partition("=")
        target, _, change = query.partition(",")
        need(
            sep
            and LABEL.fullmatch(label)
            and label != "page"
            and label not in mapping["figmaPlacements"],
            "malformed-or-duplicate-id",
        )
        d = target_facts(c, layout, target)
        need(target not in instance_ids, "duplicate-native-target")
        instance_ids.add(target)
        ident = change or d["targetMasterId"]
        row = c.execute("SELECT ns FROM resource WHERE id=?", (ident,)).fetchone()
        need(row is not None, "outside-scope-master-needs-explicit-local-selection")
        chosen = find(c, row["ns"], ident, "COMPONENT")
        if ident not in masters:
            add(chosen)
            masters.add(ident)
        mapping["figmaPlacements"][label] = {
            **d,
            "sourceNamespace": chosen["ns"],
            "componentId": ident,
            "allowSwap": False,
        }
        request["components"].append(
            dict(
                id=label,
                namespace=chosen["ns"],
                nodeId=ident,
                state=chosen["title"] or ident,
                variant=source(chosen)["variant"],
                businessSlots={},
            )
        )
    for f, data in (
        ("request", request),
        ("catalog", catalog),
        ("approvals", approvals),
        ("mappings", mappings),
    ):
        dump(out / (f + ".json"), data, True)
    return dict(
        folder=str(out),
        reviewed=False,
        selected=len(targets),
        distinctMasters=len(masters),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DB)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("show", "init"):
        arg = sub.add_parser(name)
        arg.add_argument("namespace", choices=list(PAGES))
        arg.add_argument("node_id")
        if name == "init":
            arg.add_argument("output", type=Path)
            arg.add_argument(
                "--target",
                action="append",
                required=True,
                metavar="id=instance[,master]",
            )
    sub.add_parser("bundle", help="verify an entire JSON request on stdin")
    sub.add_parser("digest").add_argument("mappings", type=Path)
    arg = sub.add_parser("verify")
    arg.add_argument("approvals", type=Path)
    arg.add_argument("mappings", type=Path)
    arg.add_argument("--catalog", type=Path)
    arg.add_argument("--request", type=Path)
    a = p.parse_args()
    if a.cmd == "digest":
        result = [
            dict(namespace=k[0], nodeId=k[1], mappingSha256=binding(m))
            for k, m in unique(read(a.mappings.resolve()), "mapping").items()
        ]
    else:
        with contextlib.closing(connect(a.db)) as c:
            if a.cmd == "show":
                result = {
                    **source(find(c, a.namespace, a.node_id)),
                    "edition": edition(),
                    "fileKey": FILE_KEY,
                }
            elif a.cmd == "init":
                result = scaffold(
                    c, a.namespace, a.node_id, a.target, a.output.resolve()
                )
            elif a.cmd == "bundle":
                r = json.load(sys.stdin)
                result = verify(
                    c, r["approvals"], r["mappings"], r["catalog"], r["request"]
                )
            else:
                result = verify(
                    c,
                    read(a.approvals.resolve()),
                    read(a.mappings.resolve()),
                    read(a.catalog.resolve()) if a.catalog else None,
                    read(a.request.resolve()) if a.request else None,
                )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(isinstance(result, dict) and result.get("pass") is False)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, TypeError) as e:
        print(
            json.dumps(
                {"pass": False, "errors": [{"reason": str(e)}]}, ensure_ascii=False
            )
        )
        raise SystemExit(1)
