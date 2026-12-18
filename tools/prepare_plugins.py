"""Build offline Figma development plugins with the owner's assigned plugin IDs."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
from knowledge import connect, edition
from pad_source import ROOT, FILE_KEY, EXCLUDED, PAGES, dump, js, spec
from restore_private import permitted

PLUGIN = {
    "native": ("packages/figma", "Pad · 原生实例复用"),
    "export": ("tools/figma-exporter", "Pad · 只读分批导出"),
}


def scope(c, kind):
    cfg = spec()
    data = dict(
        fileKey=FILE_KEY,
        edition=edition(),
        pages={k: list(v) for k, v in PAGES.items()},
        excluded=EXCLUDED,
        roots=[
            dict(
                id=t["node_id"],
                namespace=t["namespace"],
                name=t["title"],
                rows=t["rows"],
            )
            for t in cfg["targets"]
        ],
    )
    if kind == "native":
        data["sources"] = {
            r["id"]: [r["kind"], r["ns"], r["root"], r["sha"]]
            for r in c.execute(
                "SELECT * FROM resource WHERE hidden=0 AND origin='native' AND kind IN ('FRAME','INSTANCE','COMPONENT') ORDER BY id"
            )
        }
    elif kind == "export":
        media = {}
        for h, index in permitted().items():
            node = index["nodes"][0]
            res = c.execute(
                "SELECT ns,root FROM resource WHERE id=?", (node,)
            ).fetchone()
            if not res:
                raise ValueError("missing local image source")
            media[h] = dict(
                node=node, namespace=res["ns"], root=res["root"], bytes=index["bytes"]
            )
        data["media"] = media
    else:
        raise ValueError("unknown plugin")
    return data


def bundle(c, kind):
    location, _ = PLUGIN[kind]
    main = ROOT / location
    files = [ROOT / "tools/figma-scope.js"]
    if kind == "export":
        files.append(main / "read.js")
    files.append(main / "code.js")
    header = (
        "const PAD = "
        + js(scope(c, kind)).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        + ";"
    )
    return "\n".join([header] + [f.read_text("utf-8") for f in files])


def prepare(folder, plugins):
    if (
        not plugins
        or len(set(plugins.values())) != len(plugins)
        or any(not re.fullmatch(r"[1-9][0-9]+", v) for v in plugins.values())
    ):
        raise ValueError("provide distinct numeric IDs assigned by Figma")
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError("choose a new plugin folder")
    with closing(connect()) as db:
        for kind, ident in plugins.items():
            location, title = PLUGIN[kind]
            out = folder / kind
            manifest = dict(
                name=title,
                id=ident,
                api="1.0.0",
                main="code.js",
                ui="ui.html",
                editorType=["figma"],
                documentAccess="dynamic-page",
                networkAccess=dict(allowedDomains=["none"]),
            )
            code = bundle(db, kind)
            out.mkdir(exist_ok=False, parents=True)
            (out / "code.js").write_text(code, encoding="utf-8", newline="\n")
            shutil.copyfile(ROOT / location / "ui.html", out / "ui.html")
            dump(out / "manifest.json", manifest, True)
    return [str(folder / k / "manifest.json") for k in plugins]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / ".private/plugins")
    p.add_argument("--native-id", help="ID of the local Figma layout plugin")
    p.add_argument("--export-id", help="ID of the local read-only plugin")
    a = p.parse_args()
    print(
        json.dumps(
            prepare(
                a.out.resolve(),
                {
                    k: v
                    for k, v in (("native", a.native_id), ("export", a.export_id))
                    if v is not None
                },
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
