"""Read an owner-provided .fig or split .fig.001 and stage only the scoped material."""

import argparse
import base64
import collections
import json
import math
import re
import shutil
import zipfile
from pathlib import Path

from decode_kiwi import scoped_records
from pad_source import (
    ROOT,
    EXCLUDED,
    compressed,
    digest,
    dump,
    file_hash,
    gid,
    js,
    read,
    spec,
    collect,
)

OMIT = {
    "editInfo",
    "derivedTextData",
    "pluginData",
    "pluginRelaunchData",
    "annotations",
    "measurements",
    "codeSourceInfo",
    "ancestorPathBeforeDeletion",
    "userId",
    "userID",
    "thumbHash",
    "imageThumbnail",
    "handoffStatusMap",
    "sectionStatusInfo",
    "pluginDataBlob",
    "accessibilityInfo",
    "fontDigest",
    "hyperlink",
    "sourceBlobRef",
    "url",
    "exportSettingsPrivate",
    "fileKey",
}
# The Skill is shared publicly. Keep semantic labels and geometry, never sample
# operator identities, environment details, console logs or unredacted credentials.
PRIVATE = re.compile(
    r"[\w.+-]+@[\w.-]+\.\w+|(?<!\d)1[3-9]\d{9}(?!\d)|(?<![a-zA-Z])[A-Z][a-z]{2,}\.[A-Z][a-z]+(?![a-zA-Z])"
    r"|(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)|(?:https?|ssh|sftp|ftp)://|\b[\w-]{8}-(?:[\w-]{4}-){3}[\w-]{12}\b"
    r"|(?i:esme starting|/rb-pmt/|\broot@|\b(?:passwd|password|bearer|access_key|secret_key|private_key)\b|"
    r"\bssh +|\btoken\s*[:=]|\b(?:scp|rsync|sshpass) +|\.(?:exp|sh)\b|cos\.[a-z]+\.myqcloud|"
    r"\b(?:j\dm|j\de)[_-](?:eu|pf|mcu)[-_]|\b[a-z]+[-_](?:task|rask)\d+|\b\w{2,8}_\d{15,}\b|"
    r"[A-Z]{2,}-\d{4}-\d{3,}\b|(?:^|\s)/[A-Za-z0-9_.-]+/[\w./-]+|/mnt/data/\S+|\btagging\d+|\b\d{10,}[-_]\w+|\.zip\b|\b\d{10,}_asw|\d{20,})"
)
VALUE_KEYS = {
    "name",
    "characters",
    "description",
    "symbolDescription",
    "altText",
    "textValue",
    "text",
    "suffix",
    "stringValue",
    "label",
    "title",
    "value",
    "message",
    "string",
}
MASK = "〔已脱敏〕"
# Sample notifications may retain a vehicle identifier in the layer name
# even after the displayed text changed. Keep the message and text-run offsets.
PLATE = re.compile(
    r"[沪京津渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼]"
    r"[A-Z][·. -]?[0-9A-Z]{5,6}(?![0-9A-Za-z])"
)


def sanitize(value, redacted, field=""):
    if isinstance(value, dict):
        if "$base64" in value:
            if field != "hash":
                raise ValueError("unexpected embedded data at " + field)
            return base64.b64decode(value["$base64"], validate=True).hex()
        return {k: sanitize(v, redacted, k) for k, v in value.items() if k not in OMIT}
    if isinstance(value, list):
        return [sanitize(v, redacted, field) for v in value]
    if isinstance(value, str) and field in VALUE_KEYS and PRIVATE.search(value):
        redacted.add(field)
        return MASK
    if isinstance(value, str) and field in VALUE_KEYS and PLATE.search(value):
        redacted.add(field + ".vehicle")
        return PLATE.sub(lambda m: "〔车牌〕" + "•" * (len(m.group()) - 4), value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def combine(first, output):
    if first.suffix != ".001":
        return first
    pieces = sorted(
        p
        for p in first.parent.iterdir()
        if p.name.startswith(first.stem + ".")
        and p.stem == first.stem
        and re.fullmatch(r"\.\d{3}", p.suffix)
    )
    if not pieces or any(int(p.suffix[1:]) != i for i, p in enumerate(pieces, 1)):
        raise ValueError("missing or misnumbered .fig parts")
    with output.open("xb") as writer:
        for piece in pieces:
            with piece.open("rb") as reader:
                shutil.copyfileobj(reader, writer)
    return output


def import_source(source, out):
    s = spec()
    if out.exists() and any(out.iterdir()):
        raise ValueError("use a new private staging directory")
    out.mkdir(parents=True, exist_ok=True)
    archive = combine(source, out / "source.fig")
    if file_hash(archive) != s["archiveSha256"]:
        raise ValueError(
            "archive hash mismatch. Check all parts or review a new Figma revision."
        )
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("CRC failure in archive")
        raw = z.read("canvas.fig")
        if digest(raw) != s["canvasSha256"]:
            raise ValueError("wrong canvas revision")
        if json.loads(z.read("meta.json"))["exported_at"] != s["exportedAt"]:
            raise ValueError("wrong export timestamp")
        nodes, blob, receipt = scoped_records(raw, s)
        print("Scoped native records", len(nodes), flush=True)
        vector = {}
        masks = {}
        media = collections.defaultdict(set)

        def cleaned():
            for i, n in nodes.items():
                redacted = set()
                record = sanitize(n, redacted)
                if redacted:
                    masks[i] = sorted(redacted)
                for key, v in collect(
                    record,
                    {
                        "commandsBlob",
                        "vectorNetworkBlob",
                        "image",
                        "animatedImage",
                        "transitionNodeID",
                    },
                ):
                    if key.endswith("Blob") and type(v) is int:
                        if str(v) not in vector:
                            vector[str(v)] = blob(v).hex()
                    elif key in {"image", "animatedImage"} and v.get("hash"):
                        media[v["hash"]].add(i)
                    elif key == "transitionNodeID" and gid(v) == EXCLUDED:
                        raise ValueError("review cross-boundary reaction")
                yield record

        compressed(out / "native.jsonl.gz", cleaned())
        compressed(
            out / "blobs.json.gz",
            dict(sorted(vector.items(), key=lambda pair: int(pair[0]))),
        )
        allow = read("standards/media-allowlist.json")
        if not set(allow).issubset(media):
            raise ValueError("media allow-list references an out-of-scope asset")
        index = {}
        (out / "images").mkdir()
        for h, ids in sorted(media.items()):
            if not re.fullmatch(r"[0-9a-f]{40}", h):
                raise ValueError("invalid image identity")
            b = z.read("images/" + h)
            import hashlib

            if hashlib.sha1(b).hexdigest() != h:
                raise ValueError("source image identity changed")
            info = dict(
                sha256=digest(b), bytes=len(b), nodes=sorted(ids), scope="local-only"
            )
            if h in allow:
                if allow[h] != info["sha256"]:
                    raise ValueError("changed approved asset " + h)
                ext = next(
                    (
                        ext
                        for sig, ext in [
                            (b"\x89PNG\r\n\x1a\n", "png"),
                            (b"\xff\xd8\xff", "jpg"),
                            (b"GIF8", "gif"),
                        ]
                        if b.startswith(sig)
                    ),
                    None,
                )
                if not ext:
                    raise ValueError("unsupported image type")
                path = h + "." + ext
                (out / "images" / path).write_bytes(b)
                info.update(path="pad/images/" + path, scope="bundled")
            index[h] = info
    dump(out / "images.json", index)
    receipt.update(
        native=len(nodes),
        redacted=masks,
        blobs=len(vector),
        images=len(media),
        bundled=len(allow),
    )
    dump(out / "receipt.json", receipt)
    print(
        js({k: v for k, v in receipt.items() if k != "redacted"}),
        "masked records",
        len(masks),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / ".private/stage")
    a = p.parse_args()
    import_source(a.source, a.out)
