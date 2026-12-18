"""Match a prototype state against Pad screen, module and component evidence."""

import collections
import functools
import re
from knowledge import detail, record, search
from layer_bindings import acceptable_selector, bind_layers
from pad_source import packed, read, role, master

# These are references for a *role*, not a substitute for selecting a screen.
# Each key is validated against the local source at use time.
ROLES = {
    "page": (),
    "shell": ("59971:25407", "59971:25406", "59971:25408"),
    "rail": ("59971:16824", "59971:25407"),
    "navitem": ("59971:16886", "59971:16888", "59971:16892", "59971:16894"),
    "header": ("59971:16754", "59971:25406"),
    "title": ("59971:16756",),
    "content": ("59971:25408",),
    "panel": ("60120:95996", "59971:18122"),
    "card": ("60120:96078", "60120:96023"),
    "caption": ("59971:17979",),
    "tabs": ("60131:17000",),
    "tab": ("60131:17001",),
    "button": ("60120:96076", "144411:33052"),
    "secondary": ("60120:96076", "144411:33052"),
    "dialog": ("144411:32040", "144411:32041", "144411:32061"),
    "dialogbody": ("144411:32045", "144411:32064"),
    "dialogfooter": ("144411:32046", "144411:32065"),
    "dialogbutton": ("144411:33052", "144411:33053"),
    "tag": ("59971:17716", "144411:33662"),
    "notice": ("144411:32855", "144411:32862"),
    "choice": ("144411:33621", "144411:33605"),
    "search": ("60120:96015", "144411:33483"),
    "input": ("60120:96015",),
    "textarea": ("60120:96015",),
    "link": ("59971:25417",),
    "table": ("144411:33302",),
    "cell": ("144411:33533",),
    "recorder": (
        "59971:17194",
        "60144:17805",
        "60144:17686",
        "60144:17810",
        "60144:17691",
        "59971:25409",
    ),
}
CONTEXT = {
    "工作台": ("工作台", "工作台修改"),
    "任务": ("任务列表", "任务列表修改"),
    "任务列表": ("任务列表", "任务列表修改"),
    "标签数据": ("标签数据",),
    "配置": ("配置",),
    "设置": ("设置",),
    "消息中心": ("消息中心",),
    "数据目录": ("数据目录",),
    "出车": ("工作台-出车-出车收车配置",),
}
MODULE_ONLY = {"table", "cell", "textarea", "input"}


def clean(s):
    return re.sub(r"[\s_.·/\\—–\-【】\[\]（）()]", "", str(s or "")).casefold()


def match_screen(state, boards, override=None):
    """Prefer source ID or exact title. Ties stay unresolved unless context distinguishes them."""
    explicit = override or state.get("sourceId")
    parent = state.get("sourceParent")
    title = clean(state.get("title"))
    labels = {clean(t) for t in state["business"]["text"] if 2 <= len(t) <= 38}
    if not isinstance(explicit, (str, type(None))):
        raise ValueError("expected an exact board ID")
    scores = []
    for b in boards:
        if b["ns"] != "drafts" or b["hidden"] or b["scope"] == "icon":
            continue
        if explicit and b["id"] != explicit:
            continue
        if parent and parent not in (b["parent"], b["root"], b["parentTitle"]):
            continue
        name = clean(b["title"])
        alias = clean(read_aliases().get(state.get("title"), ""))
        section = b["parentTitle"]
        exact = bool(title and title == name)
        in_name = bool(len(title) >= 2 and title in name)
        contextual = section in CONTEXT.get(state["title"], ())
        fields = sorted(labels.intersection({clean(t) for t in b["texts"]}))
        if not (
            explicit
            or in_name
            or contextual
            or (alias and len(alias) > 1 and alias == name)
        ):
            continue
        if state.get("dialog") and not explicit and not (exact or in_name):
            continue
        if not explicit and len(title) < 2:
            continue
        score = 120 if exact else 62 if in_name else 42
        if parent:
            score += 25
        if contextual:
            score += 10
        if b["scope"] == "screen" and not state.get("dialog"):
            score += 8
        if abs((b["size"].get("x") or 0) - state["width"]) < 2:
            score += 3
        score += min(32, 4 * len(fields))
        row = {
            k: b[k]
            for k in (
                "id",
                "ns",
                "page",
                "root",
                "parent",
                "title",
                "parentTitle",
                "source",
                "sha",
                "scope",
                "size",
                "instances",
                "nodes",
            )
        }
        row.update(score=score, exact=exact, overlap=fields, explicit=bool(explicit))
        scores.append(row)
    scores.sort(key=lambda b: -b["score"])
    if explicit and not scores:
        raise ValueError(
            "hidden, excluded, unknown or contradictory source " + str(explicit)
        )
    selected = None
    reason = "no-evidence"
    if scores:
        top = scores[0]
        gap = top["score"] - scores[1]["score"] if len(scores) > 1 else 1000
        if explicit:
            selected = top
            reason = "explicit-id"
        elif top["exact"] and gap >= 8:
            selected = top
            reason = "title-and-context"
        elif (
            not top["exact"]
            and gap >= 12
            and len(top["overlap"]) >= 3
            and top["score"] >= 87
        ):
            selected = top
            reason = "module-reference"
        else:
            reason = "ambiguous" if gap < 8 else "partial"
    return dict(
        selected=selected,
        candidates=scores,
        reason=reason,
        scope=(
            "screen"
            if selected["scope"] == "screen" and reason != "module-reference"
            else "module"
        )
        if selected
        else "component-only",
    )


@functools.lru_cache(maxsize=1)
def read_aliases():
    return read("knowledge/aliases.json")


def brief(c, ident):
    rows = search(c, node=ident)
    if not rows or rows[0]["hidden"]:
        raise ValueError("missing or hidden source " + ident)
    r = rows[0]
    return {
        k: r[k]
        for k in (
            "ns",
            "page",
            "root",
            "id",
            "parent",
            "title",
            "kind",
            "recordSha256",
            "source",
            "url",
            "approval",
        )
    }


def component(c, ident):
    r = brief(c, ident)
    n = record(c, ident)
    eff = n["effective"]
    r.update(
        variantValues=eff.get("variants"),
        master=master(n),
        props=n.get("componentPropDefs", []),
        size=n.get("size"),
        states=n.get("variantPropSpecs", []),
        overrides=eff.get("overrides", []),
        interaction=eff.get("reactions", []),
    )
    if role(n) == "COMPONENT_SET":
        r["variants"] = [
            dict(
                nodeId=t["id"],
                title=t["title"],
                recordSha256=t["sha"],
                hidden=bool(t["hidden"]),
                values=record(c, t["id"]).get("effective", {}).get("variants"),
            )
            for t in search(c, ns=r["ns"], parent=ident, kind="COMPONENT", limit=-1)
        ]
    return r


def make_plan(c, states, bindings, layer_bindings=None):
    boards = packed("knowledge/samples.json.gz")
    all_ids = {state["fingerprint"] for state in states}
    if len(all_ids) != len(states):
        raise ValueError("duplicate state fingerprints")
    if not isinstance(bindings, dict) or any(
        not isinstance(v, str) or not v for v in bindings.values()
    ):
        raise ValueError("bindings must map state fingerprints to exact IDs")
    if layer_bindings is not None and not isinstance(layer_bindings, dict):
        raise ValueError("layerBindings must map state fingerprints to selector maps")
    if set(bindings) - all_ids:
        raise ValueError("bindings must be keyed by current state fingerprint")
    refs = {}
    routes = []
    lookup = {}
    pending = []
    masters = {}
    instances = {}
    evidence = {}
    selected_nodes = {}
    grouped = collections.defaultdict(list)
    for index, state in enumerate(states):
        key = state["fingerprint"]
        chosen = match_screen(state, boards, bindings.get(key))
        s = chosen["selected"]
        title = state["title"]
        if chosen["scope"] != "screen":
            pending.append(
                dict(
                    state=key,
                    title=title,
                    reason=chosen["reason"],
                    scope=chosen["scope"],
                )
            )
        if s and s["id"] not in evidence:
            d = detail(c, s["ns"], s["id"], True)
            selected_nodes[s["id"]] = d["nodes"]
            if d["recordSha256"] != s["sha"] or len(d["nodes"]) != s["nodes"]:
                raise ValueError("stale sample " + s["id"])
            evidence[s["id"]] = {
                k: d[k]
                for k in (
                    "recordSha256",
                    "sourceLinks",
                    "missingMasters",
                    "relatedStyles",
                    "subtreeAssets",
                    "interactions",
                    "childIDs",
                )
            }
            instances[s["id"]] = [
                dict(
                    id=n["id"],
                    master=master(n),
                    variants=n["effective"].get("variants"),
                    overrides=n["effective"].get("overrides", []),
                )
                for n in d["nodes"]
                if role(n) == "INSTANCE"
            ]
            masters.update({r["id"]: r for r in d["masterReferences"]})
        lookup[key] = chosen
        role_count = collections.Counter()
        for node in state["data"]:
            name = node["role"]
            if not name:
                continue
            if name not in ROLES:
                pending.append(
                    dict(
                        state=key,
                        selector=node["selector"],
                        reason="unmapped-role",
                        role=name,
                    )
                )
                continue
            role_count[name] += 1
            for ident in ROLES[name]:
                if ident not in refs:
                    refs[ident] = component(c, ident)
            grouped[node["selector"]].append(
                dict(
                    state=key,
                    role=name,
                    label=node["label"],
                    rect=node["rect"],
                    hint=node.get("hint"),
                    withIcon=node.get("withIcon", False),
                )
            )
        modules = []
        for m in state["modules"]:
            possible = []
            if s:
                for u in instances[s["id"]]:
                    if u["master"] in ROLES.get(m["role"], ()) or masters.get(
                        u["master"], {}
                    ).get("parent") in ROLES.get(m["role"], ()):
                        possible.append(u["id"])
            modules.append(
                dict(m, references=ROLES.get(m["role"], ()), sourceInstances=possible)
            )
        routes.append(
            dict(
                state=key,
                title=title,
                route=state["route"],
                dialog=state["dialog"],
                scope=chosen["scope"],
                reason=chosen["reason"],
                selected=s,
                roles=role_count,
                modules=modules,
                candidateCount=len(chosen["candidates"]),
            )
        )
    rules = []
    for selector, items in grouped.items():
        names = {n["role"] for n in items}
        if len(names) != 1 or not acceptable_selector(selector):
            pending.append(
                dict(selector=selector, reason="ambiguous-or-unsupported-selector")
            )
            continue
        name = items[0]["role"]
        if name in MODULE_ONLY:
            pending.append(
                dict(selector=selector, reason="reference-only-web-adaptation")
            )
        labels = list(dict.fromkeys(n["label"] for n in items))
        hints = set(n["hint"] for n in items if n["hint"])
        rules.append(
            dict(
                selector=selector,
                role=name,
                states=[x["state"] for x in items],
                labels=labels,
                references=ROLES[name],
                iconHint=next(iter(hints)) if len(hints) == 1 else None,
                withIcon=any(n["withIcon"] for n in items),
            )
        )
    if not rules or not any(r["role"] != "page" for r in rules):
        raise ValueError(
            "no supported Pad layout or controls. Adapt this prototype first"
        )
    for r in routes:
        if not any(
            row["role"]
            not in {
                "page",
                "shell",
                "header",
                "rail",
                "navitem",
                "title",
                "caption",
                "content",
            }
            and r["state"] in row["states"]
            for row in rules
        ):
            pending.append(dict(state=r["state"], reason="only-shell-matched"))
    plan = dict(
        routes=routes,
        rules=rules,
        reviewPending=pending,
        retrieval=lookup,
        instances=instances,
        masters=masters,
        evidence=evidence,
        references=refs,
        approval="unreviewed",
    )
    bind_layers(c, states, plan, selected_nodes, layer_bindings or {})
    for rule in rules:
        if rule.get("withheld"):
            pending.append(
                dict(
                    selector=rule["selector"],
                    reason="inconsistent-layer-values",
                    properties=sorted({w["property"] for w in rule["withheld"]}),
                )
            )
    return plan
