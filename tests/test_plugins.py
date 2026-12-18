import copy
import contextlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pad_source import DB, FILE_KEY, EXCLUDED, js, spec, read
from knowledge import connect, edition
from prepare_plugins import prepare, scope
from split_export import process
from restore_private import permitted, verified, HELD_BACK
from validation.release_gate import coverage_sets, check, REQUIRED


class ImportChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.raw = self.out / "in.jsonl"
        self.root = "144411:32011"
        self.targets = {t["node_id"]: t for t in spec()["targets"]}
        self.head = {
            "format": "pad-layer-stream-1",
            "fileKey": FILE_KEY,
            "edition": edition(),
            "roots": [self.root],
        }
        rows = [[self.root, "144411:31425", "FRAME", "7圆角规范", 0, 0, 1, 1, 0, 0]]
        for num, kind in [(32012, "RECTANGLE"), (32013, "TEXT"), (32014, "TEXT")]:
            rows.append(
                ["144411:" + str(num), self.root, kind, "sample", 0, 0, 1, 1, 0, 0]
            )
        self.parts = [
            self.head,
            {
                "root": self.root,
                "chunk": {"from": 0, "more": True, "values": [{}], "rows": rows[:2]},
            },
            {
                "root": self.root,
                "chunk": {"from": 2, "more": False, "values": [{}], "rows": rows[2:]},
            },
            {"end": 4},
        ]

    def run_case(self, parts, done=None):
        self.raw.write_text("\n".join(map(js, parts)), encoding="utf8")
        return process(
            self.raw, self.out, self.targets, done or set(), self.head["edition"]
        )

    def test_two_chunks_using_actual_parent_digest(self):
        self.assertEqual(self.run_case(self.parts), 4)
        self.assertEqual(len(list(self.out.glob("*.json"))), 2)

    def test_incomplete_repeated_wrong_scope_and_reordered_exports_fail(self):
        p = self.parts
        for doc in [
            p[:-1],
            p[:2] + p[3:],
            p[:2] + p[1:],
            p[:1] + p[2:],
            p + [p[-1]],
            [{**p[0], "fileKey": "unrelated"}] + p[1:],
            [{**p[0], "roots": [EXCLUDED]}] + p[1:],
        ]:
            with self.assertRaises(ValueError):
                self.run_case(doc)
        with self.assertRaises(ValueError):
            self.run_case(p, {self.root})
        bad = copy.deepcopy(p)
        bad[2]["chunk"]["rows"].reverse()
        with self.assertRaises(ValueError):
            self.run_case(bad)
        for index, val in [
            (0, EXCLUDED),
            (1, "888:99"),
            (2, "INSTANCE"),
            (8, -1),
            (9, 2),
        ]:
            bad = copy.deepcopy(p)
            bad[2]["chunk"]["rows"][0][index] = val
            with self.assertRaises(ValueError):
                self.run_case(bad)

    def test_private_media_has_no_withheld_bytes(self):
        allowed = permitted()
        self.assertEqual(len(allowed), 14)
        self.assertNotIn(HELD_BACK, allowed)
        for h in [HELD_BACK, next(iter(allowed))]:
            with self.assertRaises(ValueError):
                verified(h, b"not the expected image", allowed)

    def test_all_boards_gate_requires_actual_sets(self):
        r = read("core/release-report.example.json")
        self.assertFalse(check(r)["releaseReady"])
        r.update({k: True for k in REQUIRED})
        r["reviewedBy"] = "test fixture only"
        r["evidence"] = {k: "test" for k in REQUIRED}
        for name, ids in coverage_sets().items():
            r[name].update(ids=sorted(ids), verified=len(ids), evidence="test")
        self.assertTrue(check(r)["releaseReady"])
        r["pageTemplates"]["ids"][-1] = r["pageTemplates"]["ids"][0]
        self.assertFalse(check(r)["releaseReady"])


@unittest.skipUnless(DB.is_file(), "build the SQLite index first")
class Packaging(unittest.TestCase):
    def test_registries_exclude_everything_outside_sources(self):
        with contextlib.closing(connect()) as c:
            native = scope(c, "native")
            export = scope(c, "export")
        self.assertNotIn(EXCLUDED, native["sources"])
        self.assertNotIn(HELD_BACK, export["media"])
        self.assertEqual(len(export["media"]), 14)
        self.assertNotIn("2422:1822", native["sources"])
        self.assertEqual(
            native["sources"]["144411:33053"][:3],
            ["COMPONENT", "components", "144411:32918"],
        )
        self.assertEqual(len(export["roots"]), 48)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_manifests_and_offline_bundles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output"
            with self.assertRaises(ValueError):
                prepare(path, {"export": "placeholder"})
            with self.assertRaises(ValueError):
                prepare(path, {"export": "1234", "native": "1234"})
            manifests = prepare(
                path, {"export": "10000000000000001", "native": "10000000000000002"}
            )
            for name in manifests:
                config = json.loads(Path(name).read_text())
                self.assertEqual(config["networkAccess"]["allowedDomains"], ["none"])
                code = Path(name).parent / config["main"]
                self.assertNotIn(
                    "importComponentByKey", code.read_text(encoding="utf8")
                )
                subprocess.run(["node", "--check", code], check=True)
                self.assertTrue((Path(name).parent / config["ui"]).is_file())


if __name__ == "__main__":
    unittest.main()
