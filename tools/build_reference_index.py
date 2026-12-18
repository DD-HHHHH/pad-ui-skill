"""Build GitHub-readable Pad branch sheets and master references from scoped records."""

import argparse
from collections import Counter, defaultdict
import contextlib
import html
from pathlib import Path
import re
from knowledge import connect, edition, subtree
from pad_source import (
    ROOT,
    PAGES,
    EXCLUDED,
    spec,
    read,
    packed,
    digest,
    js,
    source_link,
    parent,
    role,
    master,
)
from publish_knowledge import color

BRANCHES = Path("pad/组件终极形态")
MASTERS = Path("pad/源组件库")
SCOPES = {"screen": "整屏", "icon": "小画板", "module": "模块", "standard": "规范"}


def safe(text):
    s = html.escape(" ".join(str(text or "").split()), quote=False)
    return re.sub(r"([\\|\[\]*`])", r"\\\1", s) or "—"


def link(i):
    return f"[{i}]({source_link(i)})"


def file(i):
    if not re.fullmatch(r"\d+:\d+", i):
        raise ValueError("invalid sheet identity")
    return i.replace(":", "-") + ".md"


def num(x):
    return f"{x:.3f}".rstrip("0").rstrip(".") if type(x) in (float, int) else "—"


def size(n):
    e = n["effective"]
    return num(e.get("width")) + " × " + num(e.get("height"))


def radii(n):
    e = n["effective"]
    if type(e.get("cornerRadius")) in (float, int):
        return num(e["cornerRadius"])
    corners = [
        e.get(k)
        for k in (
            "topLeftRadius",
            "topRightRadius",
            "bottomRightRadius",
            "bottomLeftRadius",
        )
    ]
    return " / ".join(map(num, corners)) if any(v is not None for v in corners) else "—"


def layout(n):
    e = n["effective"]
    mode = e.get("layoutMode")
    if mode not in ("HORIZONTAL", "VERTICAL"):
        return "—"
    pad = [num(e.get("padding" + edge)) for edge in ("Top", "Right", "Bottom", "Left")]
    return (
        ("横排" if mode == "HORIZONTAL" else "竖排")
        + " · "
        + " / ".join(pad)
        + " · "
        + num(e.get("itemSpacing"))
    )


def paint(n):
    e = n["effective"]
    vals = []
    for key in ("fills", "strokes"):
        data = e.get(key)
        if isinstance(data, list):
            for p in data:
                if not p.get("visible", True) or p.get("opacity", 1) == 0:
                    continue
                text = (
                    color(p["color"], p.get("opacity", 1))
                    if p["type"] == "SOLID"
                    else safe(p["type"])
                )
                vals.append(("描边 " if key == "strokes" else "") + text)
    return " · ".join(vals) or "—"


def variant(n):
    props = n["effective"].get("variants") or {}
    return (
        " · ".join(f"{safe(k)}={safe(v)}" for k, v in props.items())
        if props
        else safe(n["name"])
    )


def md(lines):
    return "\n".join(lines).rstrip() + "\n"


def table(lines, header, rows):
    rows = list(rows)
    if not rows:
        return
    lines.extend(["", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)])
    for row in rows:
        if len(row) != len(header):
            raise ValueError("reference column count")
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    lines.append("")


def shell(graph, board):
    items = []
    for ident in board["children"]:
        n = graph[ident]
        e = n["effective"]
        if e.get("visible") is False:
            continue
        title = n.get("name", "")
        if re.fullmatch("Header|Menu\\s*\\d*", title.strip(), re.I):
            items.append(f"{safe(title)} [{size(n)}]({source_link(ident)})")
    return " · ".join(items) or "—"


def layer_row(n, hidden):
    ident = n["id"]
    return (
        safe(n["name"]),
        link(ident),
        role(n),
        size(n),
        radii(n),
        layout(n),
        "隐藏" if ident in hidden else "可见",
    )


def make_master(graph, row, root, meta, hidden, uses):
    k = row["id"]
    n = graph[k]
    variants = (
        [graph[ch] for ch in n["children"] if role(graph[ch]) == "COMPONENT"]
        if role(n) == "COMPONENT_SET"
        else [n]
    )
    if not variants:
        raise ValueError("empty master family " + k)
    lines = [
        f"# {safe(n['name'])}",
        "",
        f"{link(k)} · {role(n)} · {PAGES[row['ns']][1]} · [所属原稿 {safe(root['title'])}](../组件终极形态/{file(root['node_id'])})",
        "",
        "按实际变体 ID 选择。以下数值来自当前可见字段。实例可能覆盖母版，请回到具体业务页面核对。",
    ]
    props = n.get("componentPropDefs", [])
    if props:
        lines += ["", "## 属性定义"]
        table(
            lines,
            ["属性", "类型", "定义 ID"],
            [
                (
                    safe(d.get("name")),
                    safe(d.get("type")),
                    f"{d['id']['sessionID']}:{d['id']['localID']}",
                )
                for d in props
            ],
        )
    lines += [
        "",
        "## 母版与具体变体",
        "",
        "内边距按上、右、下、左排列，末列间距为自动布局的项间距。",
    ]
    table(
        lines,
        [
            "取值",
            "源 ID",
            "宽 × 高",
            "圆角",
            "布局 · 内边距 · 间距",
            "填充与描边",
            "实例数",
            "状态",
        ],
        [
            (
                variant(ch),
                link(ch["id"]),
                size(ch),
                radii(ch),
                layout(ch),
                paint(ch),
                len(uses[ch["id"]]),
                "隐藏" if ch["id"] in hidden else "可见",
            )
            for ch in variants
        ],
    )
    for ch in variants:
        ident = ch["id"]
        lines += [
            f"## {safe(ch['name'])} · {ident}",
            "",
            f"记录 SHA-256 `{meta[ident]['sha']}`",
        ]
        table(
            lines,
            [
                "直属层",
                "源 ID",
                "类型",
                "宽 × 高",
                "圆角",
                "布局 · 内边距 · 间距",
                "状态",
            ],
            (layer_row(graph[c], hidden) for c in ch["children"]),
        )
        used = uses[ident]
        if not used:
            lines += ["", "当前范围内没有定位到该母版的实例。", ""]
            continue
        groups = defaultdict(list)
        for r in used:
            groups[r["root"]].append(r)
        table(
            lines,
            ["所在入口", "可见 / 全部", "首个可见实例或隐藏实例"],
            [
                (
                    f"[{safe(meta[branch]['title'])} · {branch}](../组件终极形态/{file(branch)})",
                    f"{sum(not i['hidden'] for i in seq)} / {len(seq)}",
                    link(next((i for i in seq if not i["hidden"]), seq[0])["id"]),
                )
                for branch, seq in groups.items()
            ],
        )
    lines += [
        "## 查询完整定义与全部实例",
        "",
        "```sh",
        f"python tools/knowledge.py show {row['ns']} {k} --tree",
        f"python tools/knowledge.py where-used {row['ns']} {k}",
        "```",
        "",
        "[返回源组件库](README.md)",
    ]
    return md(lines), len(variants), sum(len(uses[ch["id"]]) for ch in variants)


def make_branch(graph, t, meta, hidden, boards, families, stats):
    k = t["node_id"]
    ns = t["namespace"]
    root = graph[k]
    lines = [
        f"# {safe(t['title'])} · {k}",
        "",
        f"[返回分类目录](README.md) · {PAGES[ns][1]} · {role(root)} · [打开 Figma 原稿]({source_link(k)})",
        "",
        f"本入口含 {len(graph):,} 条记录，直属层 {len(root['children']):,} 个。可见性包含祖先图层的影响。"
        "尺寸和布局按原始设计单位展示，内边距按上、右、下、左排列。",
        "",
        f"有序树 SHA-256 `{t['treeSha256']}`",
        "",
        "## 覆盖情况",
    ]
    table(
        lines,
        [
            "可见记录",
            "隐藏记录",
            "画板",
            "组件集",
            "组件",
            "实例",
            "范围外母版实例",
            "矢量",
            "交互记录",
        ],
        [
            (
                stats["visible"],
                stats["hidden"],
                len(boards),
                stats["sets"],
                stats["components"],
                stats["instances"],
                stats["external"],
                stats["vectors"],
                stats["interactions"],
            )
        ],
    )
    if root["children"]:
        lines += ["## 原始直属顺序"]
        table(
            lines,
            [
                "图层",
                "源 ID",
                "类型",
                "宽 × 高",
                "圆角",
                "布局 · 内边距 · 间距",
                "状态",
            ],
            (layer_row(graph[i], hidden) for i in root["children"]),
        )
    if boards:
        lines += [
            "## 页面及模块",
            "",
            "保留完整原名。父级、画板 ID 和实例是区分同名稿件的依据。",
        ]
        table(
            lines,
            ["画板", "源 ID", "父级", "范围", "宽 × 高", "节点数", "直属导航与页头"],
            [
                (
                    safe(b["title"]),
                    link(b["id"]),
                    b["parent"],
                    SCOPES[b["scope"]],
                    size(graph[b["id"]]),
                    b["nodes"],
                    shell(graph, graph[b["id"]]),
                )
                for b in boards
            ],
        )
    if families:
        lines += ["## 组件定义"]
        table(
            lines,
            ["原始名称", "节点 ID", "母版数", "引用实例数"],
            [
                (
                    f"[{safe(r['title'])}](../源组件库/{file(r['id'])})",
                    r["id"],
                    r["count"],
                    r["uses"],
                )
                for r in families
            ],
        )
    group = defaultdict(list)
    for ident in graph:
        r = meta[ident]
        if r["kind"] == "INSTANCE":
            group[r["master"]].append(ident)
    if group:
        lines += [
            "## 实例来源",
            "",
            "按母版 ID 合并计数。实例层级和覆盖值以节点树为准。仅保留引用的母版无法在本库展开。",
        ]

        def row(m, ids):
            if m in meta and meta[m]["kind"] == "COMPONENT":
                r = meta[m]
                p = r["parent"]
                key = p if meta[p]["kind"] == "COMPONENT_SET" else m
                label = f"[{safe(r['title'])}](../源组件库/{file(key)})"
            else:
                label = "范围外引用"
            first = next((i for i in ids if i not in hidden), ids[0])
            return (
                label,
                m or "—",
                sum(i not in hidden for i in ids),
                len(ids),
                link(first),
            )

        table(
            lines,
            ["母版或范围", "母版 ID", "可见", "全部", "实例示例"],
            (row(m, ids) for m, ids in group.items()),
        )
    if ns == "components":
        labels = []
        for i, n in graph.items():
            e = n["effective"]
            value = e.get("characters", "").strip()
            if (
                role(n) == "TEXT"
                and i not in hidden
                and 2 <= len(value) <= 32
                and value not in labels
                and "〔已脱敏〕" not in value
                and not re.search(r"https?:|@|[0-9]{9}", value)
            ):
                labels.append(value)
        if labels:
            lines += [
                "## 原稿文字索引",
                "",
                "以下保留前 24 个不同的可见短标签，便于检索。完整文字以节点记录为准。",
                "",
                " · ".join(map(safe, labels[:24])),
                "",
            ]
    lines += [
        "## 查询完整子树",
        "",
        "```sh",
        f"python tools/knowledge.py show {ns} {k} --tree",
        f"python tools/knowledge.py find --ns {ns} --parent {k}",
        "```",
        "",
        "[离线查看器](../../knowledge/index.html) · [设计标准](../设计标准.md) · [字段与单位](../../standards/README.md)",
    ]
    return md(lines)


def generate(c):
    targets = spec()["targets"]
    meta = {
        r["id"]: dict(r)
        for r in c.execute(
            "SELECT id,ns,kind,title,parent,master,root,sha,hidden,hasInteraction FROM resource ORDER BY ns,ordinal"
        )
    }
    hidden = {i for i, r in meta.items() if r["hidden"]}
    uses = defaultdict(list)
    owners = set()
    for r in meta.values():
        if r["kind"] == "INSTANCE":
            uses[r["master"]].append(r)
        if r["kind"] == "COMPONENT_SET" or (
            r["kind"] == "COMPONENT" and meta[r["parent"]]["kind"] != "COMPONENT_SET"
        ):
            owners.add(r["id"])
    boards = defaultdict(list)
    for b in packed("knowledge/samples.json.gz"):
        boards[b["root"]].append(b)
    files = {}
    summary = []
    families = []
    visited = set()
    for t in targets:
        k = t["node_id"]
        if (
            k not in meta
            or meta[k]["parent"] != t["page_node_id"]
            or meta[k]["title"] != t["title"]
        ):
            raise ValueError("different root " + k)
        graph = {n["id"]: n for n in subtree(c, k)}
        seq = [[i, parent(n), role(n)] for i, n in graph.items()]
        if (
            len(graph) != t["rows"]
            or digest(js(seq).encode()) != t["treeSha256"]
            or visited.intersection(graph)
            or any(meta[i]["root"] != k or EXCLUDED in i.split(";") for i in graph)
        ):
            raise ValueError("wrong source tree " + k)
        visited.update(graph)
        branch_families = []
        for ident in graph:
            if ident not in owners:
                continue
            r = meta[ident]
            text, count, used = make_master(graph, r, t, meta, hidden, uses)
            files[MASTERS / file(ident)] = text
            f = dict(
                ns=r["ns"],
                id=ident,
                title=r["title"],
                root=k,
                count=count,
                uses=used,
                kind=r["kind"],
            )
            branch_families.append(f)
            families.append(f)
        roles = Counter(role(n) for n in graph.values())
        stats = dict(
            visible=len(graph) - len(hidden.intersection(graph)),
            hidden=len(hidden.intersection(graph)),
            sets=roles["COMPONENT_SET"],
            components=roles["COMPONENT"],
            instances=roles["INSTANCE"],
            vectors=roles["VECTOR"],
            interactions=sum(bool(meta[i]["hasInteraction"]) for i in graph),
            external=sum(
                meta[i]["kind"] == "INSTANCE" and meta[i]["master"] not in meta
                for i in graph
            ),
        )
        summary.append(
            dict(
                t,
                **stats,
                kind=role(graph[k]),
                direct=len(graph[k]["children"]),
                boards=len(boards[k]),
            )
        )
        files[BRANCHES / file(k)] = make_branch(
            graph, t, meta, hidden, boards[k], branch_families, stats
        )
    coverage = read("knowledge/coverage.json")
    if visited != {i for i, r in meta.items() if r["kind"] != "CANVAS"} or len(
        visited
    ) + 2 != sum(coverage["counts"].values()):
        raise ValueError("a scoped node is absent from the branch sheets")
    totals = Counter()
    for row in summary:
        totals.update({k: v for k, v in row.items() if type(v) == int})
    if (
        totals["boards"] != sum(coverage["boards"].values())
        or totals["sets"] != coverage["componentSets"]
        or totals["components"] != coverage["components"]
        or sum(f["count"] for f in families) != totals["components"]
        or totals["external"] != coverage["masters"]["instancesWithExternalMaster"]
        or sum(f["uses"] for f in families)
        != coverage["masters"]["instancesWithLocalMaster"]
    ):
        raise ValueError("variant, frame or master coverage mismatch")
    files.update(index_pages(summary, families, coverage))
    return files, totals


def index_pages(rows, families, coverage):
    index = [
        "# Pad 组件终极形态",
        "",
        "按原始页面顺序列出 48 个一级入口。每一行对应一份原稿拆解，包含直属层、页面和模块、实例来源及完整子树查询。入口和下级合计 88,064 条，另有两个页面节点。",
        "",
        "[源组件库](../源组件库/README.md) · [图标](../../standards/icons.md) · [原稿总目录](../../knowledge/directory.md) · [边界与记录数](../../knowledge/coverage.json)",
        "",
        "同名节点按父级和 ID 分开。UI Design 已排除指定分区及其全部后代。UI KIT 保留 11 个独立规范画板。外部母版仅列引用，隐藏层保留可见性信息。",
    ]
    library = [
        "# Pad 源组件库",
        "",
        "按原始定义列出 37 个组件集和 8 个独立组件。组件集内有 297 个具体变体，连同独立组件合计 305 个母版。选择具体变体后回到应用页面，核对实例覆盖和业务状态。",
        "",
        "当前范围内有 2,260 个实例可直接定位这里的母版。另有 6,207 个实例引用范围外的 185 个母版，仅保留引用和已解析的实例层级。",
        "",
        "[分区拆解](../组件终极形态/README.md) · [原稿字段](../../standards/README.md) · [原生组件复用](../../packages/figma/README.md)",
    ]
    catalog = [
        "# Figma 入口与分区范围",
        "",
        "[两个页面及原始顺序摘要](figma-link-input.json) · [48 份分区拆解](../pad/组件终极形态/README.md) · [范围复核](../core/full-decode-status.md)",
        "",
        "来源由页面 ID、父级、节点类型和顺序共同核实。所有记录数均含入口本身。两个顶层页面各计一条。图库版本 `"
        + edition()
        + "`。",
    ]
    for ns, (page, name) in PAGES.items():
        targets = [r for r in rows if r["namespace"] == ns]
        children = [r for r in families if r["ns"] == ns]
        head = f"## {name} · {page}"
        index += [
            "",
            head,
            "",
            f"{len(targets)} 个入口，共 {coverage['counts'][ns]:,} 条记录，含页面节点。",
        ]
        catalog += ["", head, "", f"[打开页面]({source_link(page)}) · 命名空间 `{ns}`"]
        table(
            index,
            [
                "原稿拆解",
                "原始入口",
                "类型",
                "直属层",
                "树内记录",
                "画板",
                "组件",
                "实例",
            ],
            [
                (
                    f"[{safe(r['title'])}]({file(r['node_id'])})",
                    link(r["node_id"]),
                    r["kind"],
                    r["direct"],
                    f"{r['rows']:,}",
                    r["boards"],
                    r["components"],
                    r["instances"],
                )
                for r in targets
            ],
        )
        table(
            catalog,
            [
                "原始顺序",
                "入口",
                "源 ID",
                "类型",
                "可见",
                "隐藏",
                "交互记录",
                "范围外母版实例",
            ],
            [
                (
                    j,
                    f"[{safe(r['title'])}](../pad/组件终极形态/{file(r['node_id'])})",
                    link(r["node_id"]),
                    r["kind"],
                    r["visible"],
                    r["hidden"],
                    r["interactions"],
                    r["external"],
                )
                for j, r in enumerate(targets, 1)
            ],
        )
        library += ["", head]
        table(
            library,
            ["名称", "原始节点", "类型", "母版数", "引用实例数", "所在入口"],
            [
                (
                    f"[{safe(r['title'])}]({file(r['id'])})",
                    link(r["id"]),
                    r["kind"],
                    r["count"],
                    r["uses"],
                    f"[{r['root']}](../组件终极形态/{file(r['root'])})",
                )
                for r in children
            ],
        )
    return {
        BRANCHES / "README.md": md(index),
        MASTERS / "README.md": md(library),
        Path("standards/figma-link-catalog.md"): md(catalog),
    }


def publish(c, verify=False):
    files, counts = generate(c)
    if verify:
        for folder in (BRANCHES, MASTERS):
            if {p.relative_to(ROOT) for p in (ROOT / folder).glob("*.md")} != {
                p for p in files if p.parent == folder
            }:
                raise ValueError("wrong reference file set for " + str(folder))
    for name, body in files.items():
        location = ROOT / name
        if verify:
            if location.read_text(encoding="utf-8") != body:
                raise ValueError("changed reference " + str(name))
        else:
            location.parent.mkdir(parents=True, exist_ok=True)
            location.write_text(body, encoding="utf-8", newline="\n")
        for linkpath in re.findall(r"\]\(([^)\s]+)\)", body):
            if linkpath.startswith("https://www.figma.com/design/"):
                continue
            target = (location.parent / linkpath).resolve()
            if ROOT not in target.parents or (
                not target.is_file() and target.relative_to(ROOT) not in files
            ):
                raise ValueError("bad reference link " + str(name) + " -> " + linkpath)
    return dict(files=len(files), **counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    with contextlib.closing(connect()) as c:
        print(js(publish(c, a.verify)))
