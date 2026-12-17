"""Prepare or verify the complete Pad UI skill without loading Figma."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pad_source import ROOT, DB
from knowledge import connect, build
from verify_knowledge import verify


def run(args, **kwargs):
    return subprocess.run(
        args, cwd=ROOT, check=True, env={**os.environ, "PYTHONUTF8": "1"}, **kwargs
    )


def prepare(install=False, skip_browser=False):
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ required")
    if not skip_browser:
        node = shutil.which("node")
        if (
            not node
            or int(
                subprocess.check_output(
                    [node, "-p", "process.versions.node.split('.')[0]"]
                )
            )
            < 22
        ):
            raise SystemExit("Node.js 22+ and npm required for browser workflows")
        if install and not (ROOT / "node_modules").exists():
            npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
            if not npm:
                raise SystemExit("npm missing")
            run(
                [
                    npm,
                    "ci",
                    "--include=dev",
                    "--no-fund",
                    "--no-audit",
                    "--ignore-scripts",
                ]
            )
        if not (ROOT / "node_modules/playwright/cli.js").is_file():
            raise SystemExit(
                "Missing dependencies. Run npm ci --include=dev --ignore-scripts at the Skill root"
            )
        if (
            install
            and not os.environ.get("PAD_BROWSER")
            and subprocess.run(
                [node, "tools/browser.mjs", "--check"], cwd=ROOT, capture_output=True
            ).returncode
        ):
            run([node, "node_modules/playwright/cli.js", "install", "chromium"])
        run([node, "tools/check_viewer.mjs"])
    try:
        c = connect(DB)
        c.close()
    except (ValueError, sqlite3.Error, TypeError):
        if not install:
            raise SystemExit(
                "Index missing or stale. Run python tools/setup_skill.py --prepare"
            )
        build(DB)
    report = verify(quick=True)
    print(json.dumps(report, ensure_ascii=False))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--prepare",
        action="store_true",
        help="install missing dependencies and build the index",
    )
    p.add_argument(
        "--index-only",
        action="store_true",
        help="no Node, npm, browser or network required",
    )
    a = p.parse_args()
    prepare(a.prepare, a.index_only)
