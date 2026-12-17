"""Offline decoder for self-describing Figma canvas.fig (Kiwi).
Format references: https://github.com/evanw/kiwi and
https://github.com/sketch-hq/fig2sketch . No network calls.
Keep original .fig for lossless binary preservation. Zstandard payloads require the zstd CLI or Node with zlib.zstdDecompressSync.
"""

import base64, collections, hashlib, json, struct, subprocess, zlib


class Reader:
    def __init__(self, b):
        self.b = b
        self.i = 0

    def u(self):
        b = self.b
        i = self.i
        v = b[i]
        i += 1
        if v < 128:
            self.i = i
            return v
        v &= 127
        s = 7
        while True:
            x = b[i]
            i += 1
            v |= (x & 127) << s
            if x < 128:
                self.i = i
                return v
            s += 7
            if s > 70:
                raise ValueError("varint overflow")

    def u64(self):
        v = 0
        for shift in range(0, 57, 7):
            b = self.byte()
            if b < 128 or shift == 56:
                return v | (b << shift)
            v |= (b & 127) << shift
        raise ValueError("uint64 overflow")

    def s64(self):
        v = self.u64()
        return (v >> 1) ^ -(v & 1)

    def s(self):
        u = self.u()
        return (u >> 1) ^ -(u & 1)

    def byte(self):
        x = self.b[self.i]
        self.i += 1
        return x

    def str(self):
        i = self.i
        j = self.b.index(0, i)
        self.i = j + 1
        return self.b[i:j].decode("utf-8")

    def f(self):
        i = self.i
        b = self.b
        if b[i] == 0:
            self.i = i + 1
            return 0.0
        v = struct.unpack_from("<I", b, i)[0]
        self.i = i + 4
        v = ((v << 23) | (v >> 9)) & 0xFFFFFFFF
        return struct.unpack("<f", struct.pack("<I", v))[0]

    def raw(self, n):
        i = self.i
        self.i += n
        if self.i > len(self.b):
            raise ValueError("truncated byte array")
        return self.b[i : self.i]


def schema(b):
    r = Reader(b)
    types = []
    for _ in range(r.u()):
        name = r.str()
        kind = r.byte()
        fields = []
        for _ in range(r.u()):
            fields.append((r.str(), r.s(), r.byte(), r.u()))
        types.append((name, kind, fields))
    if r.i != len(b):
        raise ValueError("schema trailing bytes")
    return types


def decoder(r, types):
    funcs = [None] * len(types)
    primitive = {
        -1: lambda: bool(r.byte()),
        -2: r.byte,
        -3: r.s,
        -4: r.u,
        -5: r.f,
        -6: r.str,
        -7: r.s64,
        -8: r.u64,
    }

    def get(t):
        return primitive[t] if t < 0 else lambda: funcs[t]()

    def arr(t):
        if t == -2:
            return lambda: {"$base64": base64.b64encode(r.raw(r.u())).decode("ascii")}
        f = get(t)
        return lambda: [f() for _ in range(r.u())]

    def message(fields):
        mapping = {fid: (name, arr(t) if a else get(t)) for name, t, a, fid in fields}

        def decode():
            result = {}
            while fid := r.u():
                name, fn = mapping[fid]
                result[name] = fn()
            return result

        return decode

    def struct_(fields):
        fs = [(name, arr(t) if a else get(t)) for name, t, a, _ in fields]
        return lambda: {n: f() for n, f in fs}

    def enum(fields):
        values = {fid: name for name, _, _, fid in fields}

        def decode_enum():
            v = r.u()
            return values[v] if v in values else {"$unknownEnum": v}

        return decode_enum

    for i, (name, kind, fields) in enumerate(types):
        funcs[i] = (enum, struct_, message)[kind](fields)
    return funcs, get, arr


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dumps(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=True)


def guid(g):
    return (
        str(g["sessionID"]) + ":" + str(g["localID"])
        if isinstance(g, dict) and "sessionID" in g and "localID" in g
        else None
    )


def inflate_payload(comp):
    if not comp.startswith(b"\x28\xb5\x2f\xfd"):
        return zlib.decompress(comp, -15)
    try:
        return subprocess.run(
            ["zstd", "-d", "-c"], input=comp, capture_output=True, check=True
        ).stdout
    except FileNotFoundError:
        # Node is already needed by the prototype engine. Never send design bytes to a service.
        script = "const z=require('node:zlib');if(!z.zstdDecompressSync)process.exit(42);process.stdout.write(z.zstdDecompressSync(require('node:fs').readFileSync(0)))"
        try:
            r = subprocess.run(["node", "-e", script], input=comp, capture_output=True)
        except FileNotFoundError as exc:
            raise RuntimeError(
                "zstd or a Node runtime with Zstandard support is required"
            ) from exc
        if r.returncode == 42:
            raise RuntimeError(
                "This Node runtime lacks Zstandard. Install zstd or use Node with Zstandard."
            )
        r.check_returncode()
        return r.stdout


# A .fig contains all pages in a single, variable-length binary message. In
# pass one, discover only the GUID, parent index and byte range for each node.
# Seek into the two allowed subtrees in pass two. Never export a whole file.
def skip_decoder(r, types):
    def skip_bytes():
        n = r.u()
        r.i += n
        if r.i > len(r.b):
            raise ValueError("truncated bytes")

    def skip_str():
        r.i = r.b.index(0, r.i) + 1

    def skip_float():
        r.i += 4 if r.b[r.i] else 1

    primitive = {
        -1: r.byte,
        -2: r.byte,
        -3: r.u,
        -4: r.u,
        -5: skip_float,
        -6: skip_str,
        -7: r.u64,
        -8: r.u64,
    }
    functions = [None] * len(types)

    def field(t, array=False):
        if array and t == -2:
            return skip_bytes
        fn = primitive[t] if t < 0 else lambda: functions[t]()
        if not array:
            return fn

        def repeat():
            for _ in range(r.u()):
                fn()

        return repeat

    def make(kind, fields):
        if kind == 0:
            return r.u
        if kind == 1:
            ops = [field(t, a) for _, t, a, _ in fields]

            def struct_skip():
                for fn in ops:
                    fn()

            return struct_skip
        table = {fid: field(t, a) for _, t, a, fid in fields}

        def message_skip():
            while fid := r.u():
                table[fid]()

        return message_skip

    for i, (_, kind, fields) in enumerate(types):
        functions[i] = make(kind, fields)
    return field


def parse_payload(raw):
    if raw[:8] != b"fig-kiwi":
        raise ValueError("expected a Figma Kiwi message")
    version, n = struct.unpack_from("<II", raw, 8)
    types = schema(zlib.decompress(raw[16 : 16 + n], -15))
    m = struct.unpack_from("<I", raw, 16 + n)[0]
    if 20 + n + m != len(raw):
        raise ValueError("unexpected payload length")
    r = Reader(inflate_payload(raw[20 + n :]))
    return version, types, r


def scoped_records(raw, spec):
    version, types, r = parse_payload(raw)
    decode, get, arr = decoder(r, types)
    skip = skip_decoder(r, types)
    fields = {
        fid: (name, t, a)
        for name, t, a, fid in next(x[2] for x in types if x[0] == "Message")
    }
    positions = {}
    children = collections.defaultdict(list)
    blobs = {}
    origin = None
    while field_id := r.u():
        name, t, array = fields[field_id]
        if name == "nodeChanges" and array:
            node_type = t
            table = {
                fid: (k, get(idx) if k in ("guid", "parentIndex") else skip(idx, a))
                for k, idx, a, fid in types[t][2]
            }
            for _ in range(r.u()):
                start = r.i
                ident = parent = None
                while fid := r.u():
                    k, op = table[fid]
                    value = op()
                    if k == "guid":
                        ident = guid(value)
                    elif k == "parentIndex":
                        parent = value
                if not ident or ident in positions:
                    raise ValueError("missing or duplicate GUID")
                positions[ident] = (start, r.i)
                if parent:
                    children[guid(parent["guid"])].append((parent["position"], ident))
        elif name == "blobs" and array:
            if (
                types[t][0] != "Blob"
                or len(types[t][2]) != 1
                or types[t][2][0][1:3] != (-2, 1)
            ):
                raise ValueError("unexpected Blob schema")
            for index in range(r.u()):
                length = r.u()
                blobs[index] = (r.i, r.i + length)
                r.i += length
        elif name == "originFileKey":
            origin = get(t)()
        else:
            skip(t, array)()
    if r.i != len(r.b):
        raise ValueError("truncated or trailing message bytes")
    # Local copies may carry an opaque origin token instead of the public file key.
    # Bind those to the independently verified canvas, never log the token.
    if origin != spec["source_file_key"] and sha(raw) != spec.get("canvasSha256"):
        raise ValueError(
            "unrecognised local copy. Verify both scoped pages against Figma."
        )

    excluded = {entry["node_id"] for entry in spec["excluded"]}
    seen, nodes = set(), {}

    def walk(ident):
        if ident in excluded:
            return
        if ident in seen:
            raise ValueError("duplicate or cyclic node " + ident)
        seen.add(ident)
        start, end = positions[ident]
        r.i = start
        record = decode[node_type]()
        if r.i != end or guid(record.get("guid")) != ident:
            raise ValueError("inconsistent Kiwi offsets")
        if (
            record.get("type") == "SECTION"
            and record.get("name", "").strip().casefold() == "section 3"
        ):
            raise ValueError("unexpected second excluded branch")
        ordered = [
            i
            for _, i in sorted(children[ident], key=lambda pair: pair[0])
            if i not in excluded
        ]
        nodes[ident] = dict(id=ident, **record, children=ordered)
        for child in ordered:
            walk(child)

    for ns, page in spec["pages"].items():
        root = page["id"]
        allowed = [row["node_id"] for row in spec["targets"] if row["namespace"] == ns]
        if root not in positions or {i for _, i in children[root]} - excluded != set(
            allowed
        ):
            raise ValueError(
                "page roots changed, review the new scope before importing " + ns
            )
        if not {
            e["node_id"] for e in spec["excluded"] if e["page_node_id"] == root
        }.issubset({i for _, i in children[root]}):
            raise ValueError("excluded boundary moved")
        walk(root)
        if (
            nodes[root].get("type") != "CANVAS"
            or nodes[root].get("name") != page["name"]
        ):
            raise ValueError("page identity mismatch")
        if nodes[root]["children"] != allowed:
            raise ValueError("unexpected root order")

    def blob(index):
        start, end = blobs[index]
        return r.b[start:end]

    return (
        nodes,
        blob,
        dict(
            kiwiVersion=version,
            verifiedFileKey=(origin == spec["source_file_key"]),
            canvasSha256=sha(raw),
        ),
    )
