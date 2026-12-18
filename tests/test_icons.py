import collections
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_icons import NAV, INDEX, RECORDER, check_svg, verify_static
from knowledge import connect
from pad_source import DB, EXCLUDED, read


class Icons(unittest.TestCase):
    def test_exact_membership_and_composition(self):
        icons = read(INDEX)["icons"]
        self.assertEqual(len(icons), 137)
        self.assertNotIn(EXCLUDED, icons)
        self.assertEqual(
            collections.Counter(i.get("viewerOnly", "svg") for i in icons.values()),
            {"svg": 129, "background-blur": 5, "text": 2, "media": 1},
        )
        for name, k in NAV.items():
            self.assertEqual(icons[k]["label"], name)
            self.assertEqual(icons[k]["layers"][0], k)
        for name, token in (
            ("数据标签", "matrix("),
            ("数据目录", "stroke"),
            ("消息中心", "ellipse"),
            ("设置", "path"),
        ):
            self.assertIn(token, (ROOT / icons[NAV[name]]["path"]).read_text("utf8"))
        self.assertEqual(
            (ROOT / icons[RECORDER]["path"]).read_text("utf8").count("<path "), 3
        )

    def test_foreign_layers_unsupported_paint_and_links_fail(self):
        for body in [
            '<image href="data:,x"/>',
            "<script/>",
            '<g data-layer="other"/>',
            '<rect onclick="return true"/>',
            '<path fill="url(#icon-2)"/>',
            '<path d="M NaN"/>',
        ]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                check_svg(
                    f'<svg xmlns="http://www.w3.org/2000/svg"><g data-layer="x">{body}</g></svg>',
                    "x",
                    {"x"},
                )

    @unittest.skipUnless(DB.is_file(), "build the scoped index first")
    def test_cross_check_against_layers(self):
        db = connect()
        self.addCleanup(db.close)
        self.assertEqual(verify_static(db), 129)
