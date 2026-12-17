"""End-to-end binding tests. All reviewer fields below are temporary test doubles."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import evidence as e
from knowledge import connect
from check_plan import check
from pad_source import DB, dump, read


@unittest.skipUnless(DB.is_file(), "build the SQLite index first")
class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = connect()
        cls.addClassCleanup(cls.db.close)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "review"
        # Deliberately exercise an explicit replacement where the old master
        # is external. This fixture is NOT a recommended visual mapping.
        e.scaffold(
            self.db,
            "drafts",
            "59971:25405",
            ["finish=60120:96076,144411:33053"],
            self.folder,
        )
        self.request, self.catalog, self.approvals, self.mappings = [
            read(self.folder / (p + ".json"))
            for p in ("request", "catalog", "approvals", "mappings")
        ]

    def fixture(self):
        self.request["outputs"] = ["html", "figma", "react", "vue"]
        self.request["components"][0]["businessSlots"] = {"caption": "测试操作"}
        self.catalog[0]["slots"] = ["caption"]
        self.approvals[1]["slots"] = ["caption"]
        self.mappings[0]["figmaPlacements"]["finish"]["allowSwap"] = True
        self.mappings[0]["webTree"] = {
            "kind": "layout",
            "id": "page",
            "children": [{"component": "finish"}],
        }
        self.mappings[1].update(
            kind="button", webSlots={"caption": "label"}, figmaSlots={"caption": "按钮"}
        )
        for a, m in zip(self.approvals, self.mappings):
            m.update(
                webReviewed=True,
                webEvidence="synthetic",
                figmaReviewed=True,
                figmaEvidence="synthetic",
            )
            a.update(
                reviewedBy="unit-test fixture",
                reviewEvidence="synthetic only",
                mappingSha256=e.binding(m),
            )

    def verify(self, success):
        r = e.verify(self.db, self.approvals, self.mappings, self.catalog, self.request)
        self.assertEqual(r["pass"], success, r["errors"])
        return r

    def test_init_is_not_approval(self):
        self.assertFalse(self.verify(False)["sources"])
        with self.assertRaises(ValueError):
            e.scaffold(self.db, "drafts", "59971:25405", ["a=59971:25406"], self.folder)
        with self.assertRaises(ValueError):
            e.scaffold(
                self.db,
                "drafts",
                "59971:25405",
                ["a=60120:96076"],
                self.folder / "external",
            )

    def test_hidden_wrong_page_and_excluded_ids_blocked(self):
        i = self.db.execute(
            "SELECT id FROM resource WHERE hidden AND ns='drafts' LIMIT 1"
        ).fetchone()[0]
        for ident in [i, "142724:47123", "144411:33053", "2422:1822"]:
            with self.subTest(ident=ident), self.assertRaises(ValueError):
                e.find(self.db, "drafts", ident)

    def test_explicit_scope_and_checked_text_slot(self):
        self.fixture()
        self.assertEqual(
            self.verify(True)["sources"][1]["textIds"], {"按钮": "144411:33054"}
        )
        self.mappings[1]["figmaSlots"]["caption"] = "不存在"
        self.approvals[1]["mappingSha256"] = e.binding(self.mappings[1])
        self.verify(False)

    def test_changed_record_variant_state_or_approval(self):
        self.fixture()
        for name, bad in [
            ("recordSha256", "0" * 64),
            ("mappingSha256", "1" * 64),
            ("edition", "2" * 64),
            ("reviewedBy", " "),
            ("reviewEvidence", ""),
            ("state", "unexpected"),
            ("variant", {}),
            ("slots", []),
        ]:
            with self.subTest(name=name):
                old = self.approvals[1][name]
                self.approvals[1][name] = bad
                self.verify(False)
                self.approvals[1][name] = old

    def test_inconsistent_audiences_and_changed_implementation(self):
        self.fixture()
        self.mappings[1]["kind"] = "link"
        self.verify(False)
        for k, v in [
            ("webReviewed", "true"),
            ("webEvidence", " "),
            ("figmaEvidence", False),
            ("componentKey", "external"),
            ("componentId", "59971:16768"),
            ("webSlots", {"style": "layout"}),
        ]:
            with self.subTest(k=k):
                original = dict(self.mappings[1])
                self.mappings[1][k] = v
                self.approvals[1]["mappingSha256"] = e.binding(self.mappings[1])
                self.verify(False)
                self.mappings[1] = original

    def test_wrong_layout_path_master_or_unapproved_swap(self):
        self.fixture()
        mapping = self.mappings[0]
        slot = mapping["figmaPlacements"]["finish"]
        for k, v in [
            ("targetId", "59971:18355"),
            ("allowSwap", False),
            ("targetRecordSha256", "0" * 64),
            ("targetPath", [1]),
            ("targetMasterId", "1:1"),
            ("sourceNamespace", "drafts"),
        ]:
            with self.subTest(k=k):
                old = slot[k]
                slot[k] = v
                self.approvals[0]["mappingSha256"] = e.binding(mapping)
                self.verify(False)
                slot[k] = old

    def test_no_unknown_or_duplicate_catalogue_items(self):
        self.fixture()
        self.catalog[0]["aliases"] = ["arbitrary"]
        self.verify(False)
        self.catalog[0].pop("aliases")
        for array in [self.approvals, self.mappings, self.catalog]:
            array.append(array[0])
            self.verify(False)
            array.pop()

    @unittest.skipUnless(shutil.which("node"), "Node is required for the CLI")
    def test_compiler_can_run_from_other_working_directory(self):
        self.fixture()
        paths = []
        for name, obj in zip(
            ("request", "catalog", "approvals", "mappings"),
            (self.request, self.catalog, self.approvals, self.mappings),
        ):
            path = self.folder / (name + ".json")
            dump(path, obj)
            paths.append(path)

        def compile_file(target, expected):
            result = subprocess.run(
                ["node", ROOT / "tools/compile.mjs", *paths, target],
                cwd=self.folder,
                env={**os.environ, "PYTHON": sys.executable},
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            return read(self.folder / target)

        good = compile_file("fixture.json", 0)
        self.assertTrue(check(self.db, good["plan"]))
        self.assertEqual(
            good["outputs"]["figma"]["items"][0]["textSlots"], {"按钮": "测试操作"}
        )
        self.assertIn("测试操作", good["outputs"]["html"])
        self.assertEqual(
            good["outputs"]["web"]["components"][0]["children"][0]["props"]["label"],
            "测试操作",
        )
        good["plan"]["components"][0]["source"]["namespace"] = "drafts"
        with self.assertRaises(ValueError):
            check(self.db, good["plan"])
        self.approvals[0]["edition"] = "obsolete"
        dump(paths[2], self.approvals)
        self.assertIsNone(compile_file("stale.json", 1)["outputs"])


if __name__ == "__main__":
    unittest.main()
