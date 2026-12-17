"""Run the complete trusted-HTML workflow. Keep the input and prior runs intact."""

import argparse, os, subprocess
from pathlib import Path
from compose_sample import compose
from knowledge import edition
from pad_source import ROOT, digest, dump, file_hash, read
from setup_skill import prepare


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_delivery(out, source):
    def get(name):
        return read(out / (name + ".json"))

    design = out / "design.html"
    sha = file_hash(design)
    original = file_hash(source)
    manifest = get("manifest")
    run, replay, layouts, qa, plan, composition = [
        get(key)
        for key in (
            "source-journeys",
            "design-journeys",
            "viewports",
            "design-qa",
            "sample-plan",
            "composition",
        )
    ]
    require(
        all(v["pass"] for v in (run, replay, layouts, qa)), "incomplete browser checks"
    )
    require(
        original
        == run["sha256"]
        == manifest["sha256"]
        == plan["sourceHash"]
        == composition["sourceHash"],
        "input changed",
    )
    require(
        all(v["sha256"] == sha for v in (replay, layouts, qa))
        and sha == composition["outputHash"],
        "output changed",
    )
    require(plan["edition"] == edition(), "source library changed")
    body = design.read_bytes().decode("utf-8")
    offset = composition["offset"]
    finish = offset + composition["length"]
    require(
        digest(body[offset:finish].encode()) == composition["sha256"],
        "stylesheet changed",
    )
    require(
        body[:offset] + body[finish:] == source.read_bytes().decode("utf-8-sig"),
        "non-style data or scripts changed",
    )
    require(
        run["steps"] and run["screens"] and plan["routes"] and qa["checks"],
        "missing states",
    )
    require(run["steps"] == replay["steps"], "changed business state or path")
    require(
        run["downloads"] == replay["downloads"] and run["popups"] == replay["popups"],
        "download or popup behavior changed",
    )
    require(len(run["scenarios"]) == len(replay["scenarios"]), "missing replays")
    for a, b in zip(run["scenarios"], replay["scenarios"]):
        require(
            all(a[k] == b[k] for k in ("key", "trace", "effects")) and not b["issues"],
            "changed precondition or effect",
        )
    states = {s["id"] for s in run["screens"]}
    require(
        {s["state"] for s in plan["routes"]}
        == {s["fingerprint"] for s in run["screens"]},
        "a state was not mapped",
    )
    require(
        states
        == {s["id"] for s in replay["screens"]}
        == {s["id"] for s in qa["checks"]},
        "missing state proof",
    )
    views = {tuple(sorted(s["viewport"].items())) for s in layouts["screens"]}
    require(
        views
        and {
            (s["id"], tuple(sorted(s["viewport"].items()))) for s in layouts["screens"]
        }
        == {(sid, v) for sid in states for v in views},
        "missing viewport checks",
    )
    require(
        all(o["pass"] for o in qa["checks"] + layouts["screens"]),
        "failed layout inspection",
    )
    for screen in run["screens"] + replay["screens"] + layouts["screens"]:
        img = screen["image"]
        loc = (out / img["file"]).resolve()
        require(
            out in loc.parents and loc.is_file() and file_hash(loc) == img["sha256"],
            "screenshot missing or changed",
        )
    return dict(
        source=original,
        sha256=sha,
        sourceEdition=plan["edition"],
        scenarios=len(run["scenarios"]),
        states=len(states),
        layouts=len(layouts["screens"]),
        screens=len(replay["screens"]),
        routes=plan["routes"],
        approval=plan["approval"],
        pending=plan["reviewPending"],
        inactive=run["inactive"],
        remainingControlLabels=run["coverage"]["unvisited"],
        noObservableChange=run["coverage"]["unchanged"],
        browserChecks=True,
        visualReview="pending",
        productionReady=False,
        note="Review every screenshot, unmapped control and variant before handoff. This report does not approve design fidelity.",
    )


def execute(source, out, cases=None):
    source = source.resolve(strict=True)
    out = out.resolve()
    if source.suffix.lower() not in (".html", ".htm") or not source.is_file():
        raise ValueError("expected a trusted local HTML file")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("choose a new output directory")
    config = read(cases.resolve()) if cases else {}
    out.mkdir(parents=True, exist_ok=True)
    if cases:
        dump(out / "run-config.json", config, True)

    def run(phase):
        args = ["node", "tools/prototype.mjs", source, out, phase]
        if cases:
            args.append(out / "run-config.json")
        subprocess.run(
            args, cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}, check=True
        )

    try:
        prepare(False)
        run("scan")
        compose(source, out, config)
        run("replay")
        report = check_delivery(out, source)
    except Exception as e:
        dump(
            out / "delivery.json",
            dict(browserChecks=False, reason=str(e), productionReady=False),
            True,
        )
        raise
    dump(out / "delivery.json", report, True)
    print("Verified HTML ready for visual review:", out / "design.html")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prototype", type=Path)
    p.add_argument("output", type=Path, help="new private output directory")
    p.add_argument(
        "--cases",
        type=Path,
        help="optional trusted JSON with journeys, limits, viewports and bindings",
    )
    a = p.parse_args()
    execute(a.prototype, a.output, a.cases)
