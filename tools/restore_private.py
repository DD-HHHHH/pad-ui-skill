"""Recover only reviewed, local-use picture references in an isolated viewer."""

import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile
from build_viewer import PREFIX
from import_fig import combine
from knowledge import edition
from pad_source import ROOT, FILE_KEY, digest, dump, file_hash, js, read, spec

# A reference in a different section duplicates the excluded design.
# Neither the desktop exporter nor this command may expose its bytes.
HELD_BACK = "8eafba1b24d36f1b72fdc22ac238ce231ca24471"


def permitted():
    index = read("pad/images.json")
    if (
        index.get(HELD_BACK, {}).get("nodes") != ["144472:26025"]
        or "path" in index[HELD_BACK]
    ):
        raise ValueError("review pending media and exclusion rules")
    approved = {
        h: x
        for h, x in index.items()
        if x["scope"] == "local-only"
        and h != HELD_BACK
        and x["nodes"]
        and "path" not in x
    }
    if len(approved) != 14:
        raise ValueError("changed local-only reference set")
    return approved


def verified(h, raw, allowed):
    if (
        h not in allowed
        or len(raw) != allowed[h]["bytes"]
        or digest(raw) != allowed[h]["sha256"]
        or hashlib.sha1(raw).hexdigest() != h
        or not raw.startswith(b"\x89PNG\r\n\x1a\n")
    ):
        raise ValueError("unexpected, excluded or altered image")
    return raw


def extract_media(file, allowed):
    if file.stat().st_size > sum(v["bytes"] for v in allowed.values()) * 1.4 + 10000:
        raise ValueError("media package too large")
    m = read(file.resolve())
    if (
        m.get("format") != "pad-local-images-1"
        or m.get("fileKey") != FILE_KEY
        or m.get("edition") != edition()
    ):
        raise ValueError("wrong media package")
    items = m.get("images")
    if not isinstance(items, dict) or set(items) != set(allowed):
        raise ValueError("missing, excluded or unexpected local image")
    return {
        h: verified(h, base64.b64decode(items[h], validate=True), allowed)
        for h in allowed
    }


def extract_fig(file, allowed, tmp):
    src = combine(file, tmp / "source.fig")
    if file_hash(src) != spec()["archiveSha256"]:
        raise ValueError("archive hash mismatch")
    with zipfile.ZipFile(src) as z:
        return {h: verified(h, z.read("images/" + h), allowed) for h in allowed}


def local_view(target, source=None, media=None):
    if bool(source) == bool(media):
        raise ValueError("supply a .fig/.001 or the local media JSON")
    base = ROOT / ".private"
    base.mkdir(exist_ok=True)
    out = target.resolve()
    if base.resolve() not in out.parents or out.exists() or base.is_symlink():
        raise ValueError("choose a new directory inside .private/")
    allowed = permitted()
    with tempfile.TemporaryDirectory(dir=base) as d:
        tmp = Path(d)
        images = (
            extract_fig(source, allowed, tmp)
            if source
            else extract_media(media, allowed)
        )
        viewer = tmp / "local-view"
        assets = viewer / "images"
        assets.mkdir(parents=True)
        original = ROOT / "knowledge"
        encoded = (original / "data.js").read_text("ascii").strip()
        if not encoded.startswith(PREFIX) or not encoded.endswith('";'):
            raise ValueError("invalid public view")
        data = json.loads(
            gzip.decompress(base64.b64decode(encoded[len(PREFIX) : -2], validate=True))
        )
        if data["revision"] != edition() or {
            h for h, v in data["images"].items() if not v
        } != set(images) | {HELD_BACK}:
            raise ValueError("unexpected library or asset version")
        index = read("pad/images.json")
        for h in data["images"]:
            if h in images:
                path = assets / (h + ".png")
                path.write_bytes(images[h])
                data["images"][h] = "images/" + path.name
            elif h != HELD_BACK:
                public = ROOT / index[h]["path"]
                if file_hash(public) != index[h]["sha256"]:
                    raise ValueError("changed public image")
                data["images"][h] = Path(os.path.relpath(public, out)).as_posix()
        data["localImages"] = sorted(images)
        for name in ("index.html", "render.js", "viewer.js", "viewer.css"):
            shutil.copyfile(original / name, viewer / name)
        value = base64.b64encode(
            gzip.compress(js(data).encode(), compresslevel=6, mtime=0)
        ).decode("ascii")
        (viewer / "data.js").write_text(PREFIX + value + '";\n', encoding="ascii")
        report = dict(
            edition=data["revision"],
            public=84,
            private=len(images),
            withheld=1,
            preview="index.html",
        )
        dump(viewer / "receipt.json", report, True)
        out.parent.mkdir(exist_ok=True, parents=True)
        viewer.rename(out)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--source", type=Path)
    choice.add_argument("--media", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / ".private/local-view")
    a = p.parse_args()
    print(js(local_view(a.out, a.source, a.media)))
