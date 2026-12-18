import sys
from pathlib import Path
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tools"))
import knowledge as kb
from pad_source import DB, ROOT, EXCLUDED, PAGES, read, packed, spec
from source_plan import match_screen, make_plan
from compose_sample import inject, compose_css
from import_fig import sanitize, combine, MASK
from media import without_metadata
from query_standard import query
from one_shot import execute


class Privacy(unittest.TestCase):
    def test_plate_only_preserves_message_and_text_run_offsets(self):
        tags = set()
        example = "您的车辆（沪A·12345）已结束采集"
        row = sanitize({"name": example, "textData": {"characters": example}}, tags)
        self.assertEqual(row["name"], "您的车辆（〔车牌〕••••）已结束采集")
        self.assertEqual(len(row["name"]), len(example))
        self.assertEqual(row["textData"]["characters"], row["name"])
        self.assertEqual(tags, {"characters.vehicle", "name.vehicle"})
        self.assertEqual(sanitize(row, set()), row)

    def test_mask_and_preserve_labels(self):
        tags = set()
        row = sanitize(
            {
                "name": "按任务名称查询",
                "textData": {"characters": "Host IP192.0.2.1"},
                "editInfo": "private",
                "url": "https://example.org",
            },
            tags,
        )
        self.assertEqual(
            row, {"name": "按任务名称查询", "textData": {"characters": MASK}}
        )
        self.assertEqual(tags, {"characters"})

    def test_split_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i in (3, 1):
                (d / f"source.fig.{i:03}").write_bytes(bytes([i]))
            first = d / "source.fig.001"
            with self.assertRaises(ValueError):
                combine(first, d / "out.fig")
            (d / "source.fig.002").write_bytes(b"\x02")
            (d / "source.fig(1).002").write_bytes(b"\x04")
            self.assertEqual(
                combine(first, d / "out.fig").read_bytes(), b"\x01\x02\x03"
            )

    def test_images_metadata_and_labels(self):
        media = read("pad/images.json")
        self.assertEqual(len(media), 99)
        self.assertEqual(sum(bool(x.get("path")) for x in media.values()), 84)
        for k, v in media.items():
            if v.get("metadataRemoved"):
                raw = (ROOT / v["path"]).read_bytes()
                self.assertEqual(raw, without_metadata(raw))
                self.assertNotEqual(v["sourceSha256"], v["sha256"])
            if "144472:26025" in v["nodes"]:
                self.assertNotIn("path", v)


class Adaptation(unittest.TestCase):
    def test_comments_and_embedded_close_head_are_not_replacement_targets(self):
        original = '<!doctype html>\r\n<html><head><!-- </head> --><script>let s="</head>"</script></head><body>中文</body></html>'
        after, proof = inject(original, "body{color:orange}")
        self.assertEqual(proof["offset"], original.rindex("</head>"))
        i = proof["offset"]
        self.assertEqual(after[:i] + after[i + proof["length"] :], original)
        with self.assertRaises(ValueError):
            inject(after, "")

    def test_reject_incomplete_documents_and_external_assets(self):
        for raw in [
            "no body",
            '<body><img src="http://example.org/card.jpg"></body>',
            '<head><link rel="stylesheet" href="theme.css"></head>',
        ]:
            with self.assertRaises(ValueError):
                inject(raw, "body{}")
        with self.assertRaises(ValueError):
            inject("<body><main></main></body>", "</style>")

    def test_prior_runs_are_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            evidence = out / "results"
            evidence.write_text("old", encoding="utf-8")
            with self.assertRaises(ValueError):
                execute(ROOT / "examples/pad-prototype.html", out)
            self.assertEqual(evidence.read_text(), "old")


@unittest.skipUnless(
    DB.is_file(),
    "run python tools/setup_skill.py --prepare before the integration tests",
)
class PadSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = kb.connect()
        cls.boards = packed("knowledge/samples.json.gz")

    @classmethod
    def tearDownClass(cls):
        cls.c.close()

    def state(self, title, parent=None, node=None):
        return dict(
            title=title,
            business={"text": [title]},
            width=768,
            dialog=False,
            sourceId=node,
            sourceParent=parent,
            modules=[],
            route="/",
            fingerprint="fixture",
        )

    def test_scope(self):
        s = spec()
        self.assertEqual(
            [len([r for r in s["targets"] if r["namespace"] == ns]) for ns in PAGES],
            [37, 11],
        )
        self.assertEqual(kb.search(self.c, node=EXCLUDED), [])
        self.assertEqual(kb.search(self.c, title="Section 3"), [])
        with self.assertRaises(ValueError):
            kb.detail(self.c, "drafts", "144411:33052")
        with self.assertRaises(ValueError):
            match_screen(self.state("配置", node=EXCLUDED), self.boards)
        with self.assertRaises(ValueError):
            match_screen(self.state("配置", "59971:36219", "59971:25405"), self.boards)

    def test_same_parent_still_ambiguous(self):
        d = match_screen(self.state("配置", "59971:36219"), self.boards)
        self.assertIsNone(d["selected"])
        self.assertEqual(d["reason"], "ambiguous")
        self.assertEqual(
            {b["id"] for b in d["candidates"] if b["exact"]},
            {"59971:36220", "61499:91898"},
        )
        self.assertEqual(
            match_screen(self.state("配置", "59971:36219", "61499:91898"), self.boards)[
                "selected"
            ]["id"],
            "61499:91898",
        )

    def test_current_tree(self):
        d = kb.detail(self.c, "drafts", "59971:25405", True, True)
        self.assertEqual(d["childIDs"], ["59971:25406", "59971:25407", "59971:25408"])
        self.assertTrue(any(x["id"] == "59971:16871" for x in d["expandedMasters"]))
        self.assertTrue(d["missingMasters"])
        self.assertTrue(all(x["id"] != EXCLUDED for x in d["nodes"]))
        self.assertEqual(kb.where_used(self.c, "drafts", "59971:16824")["count"], 141)
        self.assertEqual(
            kb.detail(self.c, "drafts", "I59971:25407;59971:16888")["effective"][
                "characters"
            ],
            "任务",
        )
        self.assertEqual(
            kb.detail(self.c, "components", "144411:33053")["variantParent"],
            "144411:33052",
        )

    def test_ordinary_css_combinators_survive(self):
        s = self.state("任务-有执行任务-开始录制")
        selector = "body > div:nth-of-type(1) > main:nth-of-type(1)"
        s["data"] = [dict(selector=selector, role="content", label="任务", rect={})]
        p = make_plan(self.c, [s], {})
        self.assertEqual(p["routes"][0]["selected"]["id"], "59971:25405")
        self.assertEqual(p["rules"][0]["selector"], selector)
        self.assertIn(selector, compose_css(p, {}, ""))
        s["data"][0]["selector"] = "#n</style>"
        with self.assertRaises(ValueError):
            make_plan(self.c, [s], {})

    def test_vector_and_state(self):
        row = query(self.c, "drafts", "60144:17810", "vector", True)["vector"][
            "effective"
        ]
        self.assertEqual(len(row["regions"]), len(row["vectorPaths"]))
        self.assertEqual(len(row["vectorPaths"]), 3)
        self.assertTrue(kb.search(self.c, node="I59971:34845;59971:17946")[0]["hidden"])
        self.assertEqual(
            kb.search(self.c, node="I59971:34845;59971:17946", visible=True), []
        )

    def test_public_styles_do_not_merge_app_and_kit(self):
        d = read("standards/application-token-index.json")
        self.assertEqual(d["primary"]["css"], "#F98514")
        self.assertEqual(d["kit-primary"]["css"], "#FD8E50")
        for key, v in d.items():
            r = kb.search(self.c, ns=v["ns"], node=v["nodeId"])[0]
            self.assertEqual(v["recordSha256"], r["sha"], key)


if __name__ == "__main__":
    unittest.main()
