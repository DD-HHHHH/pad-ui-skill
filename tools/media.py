"""Discard non-rendering metadata without decoding or transcoding image data.

Only for the reviewed Pad assets. Their JPEG has identity EXIF orientation.
The approved source hash and published SHA are both retained in images.json.
"""

from pad_source import digest


def png(raw):
    out = bytearray(raw[:8])
    offset = 8
    while offset < len(raw):
        size = int.from_bytes(raw[offset : offset + 4], "big")
        name = raw[offset + 4 : offset + 8]
        end = offset + 12 + size
        if end > len(raw):
            raise ValueError("invalid PNG chunk")
        if name not in {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"}:
            out.extend(raw[offset:end])
        offset = end
    return bytes(out)


def jpeg(raw):
    out = bytearray(raw[:2])
    pos = 2
    while pos < len(raw):
        if raw[pos] != 255:
            raise ValueError("unexpected JPEG marker")
        marker = raw[pos + 1]
        if marker in (218, 217):
            out.extend(raw[pos:])
            return bytes(out)
        end = pos + 2 + int.from_bytes(raw[pos + 2 : pos + 4], "big")
        if not (pos + 4 <= end <= len(raw)):
            raise ValueError("invalid JPEG segment")
        if marker not in (225, 237, 254):
            out.extend(raw[pos:end])
        pos = end
    raise ValueError("missing JPEG data")


def gif(raw):
    def table_size(flags):
        return (3 << (1 + (flags & 7))) if flags & 128 else 0

    pos = 13 + table_size(raw[10])
    out = bytearray(raw[:pos])
    while pos < len(raw):
        mark = raw[pos]
        start = pos
        keep = True
        if mark == 59:
            out.append(59)
            return bytes(out)
        if mark == 33:
            keep = raw[pos + 1] != 254
            pos += 2
        elif mark == 44:
            pos += 11 + table_size(raw[pos + 9])
        else:
            raise ValueError("invalid GIF block")
        while raw[pos]:
            pos += raw[pos] + 1
        pos += 1
        if keep:
            out.extend(raw[start:pos])
    raise ValueError("missing GIF trailer")


def without_metadata(raw):
    if raw.startswith(b"\x89PNG"):
        return png(raw)
    if raw.startswith(b"\xff\xd8"):
        return jpeg(raw)
    if raw.startswith(b"GIF8"):
        return gif(raw)
    raise ValueError("unknown image type")


def strip_published(folder, media):
    for info in media.values():
        if "path" not in info:
            continue
        path = folder / info["path"].split("/")[-1]
        raw = path.read_bytes()
        if digest(raw) != info["sha256"]:
            raise ValueError("different input image")
        clean = without_metadata(raw)
        if raw == clean:
            continue
        info.update(
            sourceSha256=info["sha256"],
            sourceBytes=len(raw),
            bytes=len(clean),
            sha256=digest(clean),
            metadataRemoved=True,
        )
        path.write_bytes(clean)
    return media
