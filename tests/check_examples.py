"""Check both offline journeys against Pad-specific, measured expectations."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from one_shot import check_delivery, require
from pad_source import read, js


def check(folder, operations=False):
    folder = folder.resolve()
    source = (
        ROOT / "examples" / ("operations.html" if operations else "pad-prototype.html")
    )
    report = check_delivery(folder, source)
    require(
        report == read(folder / "delivery.json"),
        "delivery receipt differs from a fresh audit",
    )
    run = read(folder / "source-journeys.json")
    plan = read(folder / "sample-plan.json")
    proof = read(folder / "layer-evidence.json")
    routes = {r["state"]: r for r in report["routes"]}
    expected = (22, 5, 10) if operations else (71, 12, 24)
    require(
        tuple(report[k] for k in ("scenarios", "states", "layouts")) == expected,
        "journey regression",
    )
    require(
        report["productionReady"] is False and report["approval"] == "unreviewed",
        "unaudited sample",
    )
    require(not report["remainingControlLabels"], "uncovered controls")
    selected = set()
    dimensions = {
        "59971:25405": 40,
        "59971:26258": 40,
        "59971:17970": 70,
        "59971:43758": 40,
        "62075:145402": 48,
        "59971:40870": 40,
    }
    for s in run["screens"]:
        key = s["fingerprint"]
        route = routes[key]
        state = read(folder / ("design-" + s["id"] + ".json"))
        rows = {r["selector"]: r for r in state["data"]}
        if route["selected"]:
            board = route["selected"]["id"]
            selected.add(board)
            header = next(n for n in rows.values() if n["role"] == "header")
            require(
                header["rect"]["height"] == dimensions[board]
                and header["rect"]["width"] == 698,
                "wrong actual header dimensions " + board,
            )
            require(
                proof["states"][key][header["selector"]]["sources"][0]["tree"] == board,
                "wrong header provenance",
            )
            if board in ("59971:25405", "59971:26258"):
                source_id = "59971:25419" if board == "59971:25405" else "59971:26272"
                require(
                    proof["states"][key]["#record"]["sources"][0]["nodeIds"]
                    == [source_id],
                    "wrong recorder instance",
                )
                require(
                    rows["#record"]["rect"]["height"] == 265, "wrong recorder height"
                )
        elif route["dialog"]:
            require(
                route["layerEvidence"]["trees"] == ["144411:32061"],
                "wrong dialog variant",
            )
            box = rows["#confirm"]["rect"]
            require(
                (box["width"], box["height"]) == (303, 156),
                "wrong native dialog bounds",
            )
            require(
                rows["#cancel"]["style"]["color"] == "rgb(140, 140, 142)"
                and rows["#accept"]["style"]["color"] == "rgb(36, 41, 66)",
                "dialog action colours",
            )
        else:
            require(
                route["title"] == "配置" and route["reason"] == "ambiguous",
                "unexpected unbound route",
            )
            require(
                set(route["layerEvidence"]["trees"]) == {"59971:36220", "61499:91898"},
                "missing tied candidate",
            )
    if operations:
        require(
            "data-pad-" not in source.read_text("utf-8"), "unannotated example changed"
        )
        require(
            selected == {"59971:43758", "62075:145402", "59971:40870"},
            "wrong operation screens",
        )
        require(
            run["downloads"] == ["tags.csv", "tags.csv"], "download coverage changed"
        )
    else:
        require(
            selected == {"59971:25405", "59971:26258", "59971:17970"},
            "wrong task screens",
        )
        require(
            sum(r["dialog"] for r in report["routes"]) == 2, "modal coverage changed"
        )
        require(
            sum(a["usage"] == "decorative-image" for a in plan["assets"]) == 2,
            "missing vehicle decorations",
        )
    require(
        sum(a["usage"] == "monochrome-mask" for a in plan["assets"]) == 3,
        "missing navigation assets",
    )
    print(
        js(
            dict(
                example=source.name,
                boards=sorted(selected),
                **{
                    k: report[k]
                    for k in (
                        "scenarios",
                        "states",
                        "sourceLayers",
                        "layouts",
                        "browserChecks",
                    )
                },
            )
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tasks", type=Path)
    p.add_argument("operations", type=Path)
    args = p.parse_args()
    check(args.tasks)
    check(args.operations, True)
