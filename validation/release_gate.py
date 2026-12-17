"""Validate declarations for a whole-library release. This does not grant approval."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pad_source import read, packed
from knowledge import edition

REQUIRED = (
    "padAllBoardsVerified",
    "padComponentsVerified",
    "nativeFigmaRuntimeVerified",
    "authorizedDistribution",
    "allRequiredFontsAvailable",
    "originalVisualRegressionPassed",
    "originalInteractionTestsPassed",
    "crossProjectReusePassed",
)


def coverage_sets():
    data = packed("knowledge/entries.json.gz")
    variants = {node for row in read("knowledge/sets.json") for node in row["children"]}
    return {
        "artboards": {r["id"] for r in data if r["kind"] == "FRAME"},
        "components": {r["id"] for r in data if r["kind"] == "COMPONENT"},
        "variants": variants,
        "pageTemplates": {
            r["id"]
            for r in packed("knowledge/samples.json.gz")
            if r["scope"] == "screen"
        },
    }


def present(value):
    return isinstance(value, str) and bool(value.strip())


def check(report):
    need = []
    if report.get("edition") != edition():
        need.append("edition")
    if not present(report.get("reviewedBy")):
        need.append("reviewedBy")
    claims = report.get("evidence")
    for flag in REQUIRED:
        if report.get(flag) is not True:
            need.append(flag)
        elif not isinstance(claims, dict) or not present(claims.get(flag)):
            need.append(flag + "-evidence-missing")
    counts = {}
    for name, ids in coverage_sets().items():
        counts[name] = len(ids)
        group = report.get(name)
        if not isinstance(group, dict):
            need.append(name + "-missing")
            continue
        if not present(group.get("evidence")):
            need.append(name + "-evidence-missing")
        done = group.get("ids")
        if (
            type(group.get("required")) is not int
            or type(group.get("verified")) is not int
            or group["required"] != len(ids)
            or group["verified"] != len(ids)
            or not isinstance(done, list)
            or not all(present(i) for i in done)
            or len(done) != len(ids)
            or set(done) != ids
        ):
            need.append(name + "-incomplete")
    return dict(
        releaseReady=not need,
        blockers=need,
        requiredCounts=counts,
        note="Review declarations only. Verify the cited artifacts, sign-off, licensing and visual measurements independently.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    result = check(read(args.report.resolve()))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(int(not result["releaseReady"]))
