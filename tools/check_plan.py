"""Validate a compiled design plan against Pad records without granting approval."""

import argparse
from contextlib import closing
import json
from pathlib import Path
from knowledge import connect, edition
from evidence import BAD_KEYS, find, key, need, nonempty, source
from pad_source import FILE_KEY, read


def check(c, plan):
    required = {"outputs", "layout", "components", "blockers", "edition", "fileKey"}
    need(isinstance(plan, dict) and set(plan) == required, "incorrect-plan-fields")
    need(
        plan["fileKey"] == FILE_KEY and plan["edition"] == edition(),
        "incorrect-source-edition",
    )
    need(plan["blockers"] == [], "unresolved-blockers")
    outputs = plan["outputs"]
    need(
        isinstance(outputs, list)
        and outputs
        and all(x in ("figma", "react", "vue", "html") for x in outputs)
        and len(set(outputs)) == len(outputs),
        "invalid-outputs",
    )

    def validate(s, kind):
        row = find(c, *key(s), kind)
        need(row["origin"] == "native", "not-native")
        info = source(row)
        fields = ("namespace", "nodeId", "page", "recordSha256", "evidence")
        need(
            s == {**{f: info[f] for f in fields}, "approval": "approved"},
            "changed-or-unapproved-source",
        )
        return info

    validate(plan["layout"], "FRAME")
    parts = plan["components"]
    need(isinstance(parts, list) and parts, "components-required")
    seen = set()
    for v in parts:
        need(
            isinstance(v, dict)
            and set(v) == {"id", "source", "state", "variant", "businessSlots"},
            "incorrect-component-fields",
        )
        need(
            nonempty(v["id"]) and v["id"] not in seen | BAD_KEYS | {"page"},
            "duplicate-or-invalid-id",
        )
        seen.add(v["id"])
        item = validate(v["source"], "COMPONENT")
        need(
            v["variant"] == item["variant"] and nonempty(v["state"]),
            "incorrect-variant-or-state",
        )
        need(
            isinstance(v["businessSlots"], dict)
            and not set(v["businessSlots"]) & BAD_KEYS,
            "invalid-business-slots",
        )
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    errors = []
    try:
        obj = read(args.plan.resolve())
        with closing(connect()) as c:
            check(
                c,
                obj["plan"]
                if isinstance(obj, dict) and obj.get("ready") is True
                else obj,
            )
    except (KeyError, TypeError, ValueError, OSError) as error:
        errors.append(str(error))
    print(
        json.dumps(
            {
                "structuralPass": not errors,
                "errors": errors,
                "note": "Use the compiler with the private review package to validate approvals and placements.",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
