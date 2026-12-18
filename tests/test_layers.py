"""Use actual Pad records and small local DOM descriptions to check bindings."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from knowledge import connect, search
from pad_source import DB, EXCLUDED
from source_plan import make_plan
from layer_bindings import kit_dialog, layer_css
from compose_sample import compose_css


def node(role, selector, label="", **kw):
    return dict(role=role, selector=selector, label=label, rect={}, **kw)


def state(key, title, *data, source=None):
    return dict(
        fingerprint=key,
        title=title,
        business={"text": [title]},
        width=768,
        dialog=False,
        sourceId=source,
        data=list(data),
        modules=[],
        route="/",
        markers=[],
    )


def simple(k, title, ident):
    return state(
        k,
        title,
        node("shell", ".shell"),
        node("header", "#bar"),
        node("content", "main"),
        node("panel", "article"),
        source=ident,
    )


def modal(two, dark=False):
    data = [
        node(
            "dialog",
            "#confirm",
            style={"background": "rgb(21, 21, 21)" if dark else "rgb(255, 255, 255)"},
        ),
        node("title", "#title", "结束任务"),
        node("dialogbody", "#copy", "示例文案"),
        node("dialogfooter", "#actions"),
    ]
    if two:
        data.append(
            node("dialogbutton", "#cancel", "取消", secondary=True, parent="#actions")
        )
    data.append(node("dialogbutton", "#ok", "确定", parent="#actions"))
    s = state("modal", "结束任务", *data)
    s["dialog"] = True
    return s


@unittest.skipUnless(DB.is_file(), "prepare the scoped index first")
class LayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = connect()
        cls.addClassCleanup(cls.c.close)

    def test_each_shell_uses_its_own_header(self):
        states = [
            simple("tasks", "任务", "59971:25405"),
            simple("home", "工作台", "59971:17970"),
            simple("inbox", "消息中心", "62075:145402"),
        ]
        for s in states:
            s["markers"] = [
                {"flag": '[aria-current="page"]', "selector": "#" + s["fingerprint"]}
            ]
        p = make_plan(self.c, states, {})
        expected = {
            "tasks": ("59971:25406", "40px"),
            "home": ("59971:18355", "70px"),
            "inbox": ("62075:145503", "48px"),
        }
        proof = p["layerEvidence"]
        for key, (ident, height) in expected.items():
            match = proof["states"][key]["#bar"]
            self.assertIn(ident, match["sources"][0]["nodeIds"])
            self.assertEqual(match["css"]["min-height"], height)
            self.assertEqual(
                proof["states"][key][".shell"]["css"]["--pad-header"], height
            )
            self.assertEqual(
                proof["records"][ident]["recordSha256"],
                search(self.c, node=ident)[0]["sha"],
            )
            self.assertIn(f':has(#{key}[aria-current="page"])', layer_css(p))
        css = compose_css(p, {}, "")
        self.assertNotIn(":--pad(", css)
        self.assertNotIn("示例文案", css)

    def test_conflict_cannot_leak_between_routes(self):
        s = [simple("a", "任务", "59971:25405"), simple("b", "工作台", "59971:17970")]
        p = make_plan(self.c, s, {})
        self.assertNotIn("--pad-header:", layer_css(p))
        self.assertNotIn("min-height:70px", layer_css(p))
        self.assertTrue(
            any(x["reason"] == "inconsistent-layer-values" for x in p["reviewPending"])
        )

    def test_multiple_boards_can_only_supply_shared_evidence(self):
        s = state(
            "a",
            "配置",
            node("title", "#heading", "录制配置"),
            node("header", "#bar"),
            node("panel", "#p"),
        )
        s["sourceParent"] = "59971:36219"
        p = make_plan(self.c, [s], {})
        self.assertIsNone(p["routes"][0]["selected"])
        self.assertEqual(
            p["routes"][0]["layerEvidence"]["basis"], "shared-candidate-values"
        )
        shared = p["layerEvidence"]["states"]["a"]["#heading"]
        self.assertEqual(
            {r["tree"] for r in shared["sources"]}, {"59971:36220", "61499:91898"}
        )
        self.assertEqual(shared["css"]["font-size"], "14px")
        for w in shared["sources"]:
            self.assertTrue(shared["css"].items() <= w["css"].items())

    def test_manual_hint_is_scoped_visible_and_typed(self):
        s = simple("t", "任务", "59971:25405")
        for wrong in (
            "59971:25414",
            "59971:18355",
            "144411:32061",
            EXCLUDED,
            "I59971:25406;60117:94098",
            "",
        ):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                make_plan(self.c, [s], {}, {"t": {"#bar": wrong}})
        for invalid in (
            {"unknown": {"#bar": "59971:25406"}},
            {"t": {"#wrong": "59971:25406"}},
            [],
        ):
            with self.assertRaises(ValueError):
                make_plan(self.c, [s], {}, invalid)
        p = make_plan(self.c, [s], {}, {"t": {"#bar": "59971:25406"}})
        self.assertEqual(
            p["layerEvidence"]["states"]["t"]["#bar"]["sources"][0]["reason"],
            "explicit-layer",
        )
        s["data"][1]["layerId"] = "59971:25408"
        with self.assertRaises(ValueError):
            make_plan(self.c, [s], {}, {"t": {"#bar": "59971:25406"}})

    def test_single_double_light_and_dark_dialog_evidence(self):
        for two, dark, kit in [
            (False, False, "144411:32041"),
            (False, True, "144411:32051"),
            (True, False, "144411:32061"),
            (True, True, "144411:32071"),
        ]:
            with self.subTest(kit=kit):
                s = modal(two, dark)
                p = make_plan(self.c, [s], {})
                r = p["routes"][0]
                self.assertIsNone(r["selected"])
                self.assertEqual(r["layerEvidence"]["trees"], [kit])
                self.assertEqual(r["layerEvidence"]["resolved"], len(s["data"]))
                self.assertEqual(p["layerEvidence"]["records"][kit]["ns"], "components")
                self.assertNotIn("示例文案", layer_css(p))

    def test_uncertain_dialog_cannot_use_plain_confirmation(self):
        s = modal(True)
        s["data"][-2]["secondary"] = False
        self.assertIsNone(kit_dialog(s["data"]))
        s = modal(True)
        s["data"].append(node("input", "#email"))
        self.assertIsNone(kit_dialog(s["data"]))
        s = modal(False)
        s["data"][0]["withIcon"] = True
        self.assertIsNone(kit_dialog(s["data"]))

    def test_only_chrome_stays_blocked(self):
        s = state(
            "a",
            "首页",
            node("shell", "#shell"),
            node("title", "h1"),
            node("content", "main"),
        )
        p = make_plan(self.c, [s], {})
        self.assertTrue(
            any(x["reason"] == "only-shell-matched" for x in p["reviewPending"])
        )
