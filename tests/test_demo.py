"""分别用命令行和独立的原始行核对演示结果、文件变化及拒绝覆盖。"""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Garden(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def cli(self, *args, cwd=None, code=0):
        proc = subprocess.run([sys.executable, "-IB", ROOT / "wh.py", *args],
                              encoding="utf-8", capture_output=True, cwd=cwd or self.root, timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def test_first_run_and_resume(self):
        self.assertIn("0.3.0-beta.2", self.cli("--version"))
        result = json.loads(self.cli("demo", "夜花园 一", "--json"))
        root = self.root / result["folder"]
        self.assertEqual((result["phase"], result["calls"]), ("closed", 0))
        with (root / "garden.csv").open(encoding="utf-8") as stream:
            raw = list(csv.reader(stream))
        self.assertEqual([row for row in raw[1:] if int(row[1]) > 8], [["ivy", "11"]])
        self.assertIn("Line 4", result["finding"])
        counts = json.loads((root / "check.json").read_bytes())["counts"]
        self.assertEqual((counts["at"], counts["above"]), (1, 1))
        summary = json.loads(self.cli("overview", cwd=root))
        self.assertEqual(summary["jobs"][0]["state"], "recorded")
        self.assertEqual(summary["checkpoints"]["count"], 1)
        snapshot = json.loads((root / "panel.json").read_bytes())
        self.assertEqual(snapshot["issues"], 0)
        sample, = snapshot["observations"]
        self.assertEqual((sample["kind"], sample["total"], sample["cached"]), ("simulated", 350, 90))
        key = result["task"]
        self.assertEqual(json.loads(self.cli("audit", key, cwd=root))["changed"], [])
        check = root / "check.json"
        check.write_bytes(b"changed")
        self.cli("demo", root.name, code=2)
        self.assertEqual(check.read_bytes(), b"changed")
        self.assertEqual(json.loads(self.cli("audit", key, cwd=root, code=3))["changed"], ["check.json"])
        self.assertEqual(json.loads(self.cli("recall", cwd=root))["items"][0]["stale"], ["check.json"])

    def test_duet_is_a_replay(self):
        output = json.loads(self.cli("demo","two","--duet","--json"))
        self.assertEqual((output["replay_calls"], output["model_calls"]),(2,0))
        root = self.root/"two"
        status = json.loads(self.cli("board","--receipts","--json",cwd=root))
        self.assertEqual(status["metrics"][0]["kind"],"simulated")
        self.assertEqual(status["access"]["used"],0)
        review, = [t for t in status["tasks"] if t["route"] == "engineering"]
        self.assertEqual((review["receipts"],review["reports"],review["seat"]),(2,1,"replay"))
        self.assertEqual(json.loads(self.cli("audit",output["task"],cwd=root))["changed"],[])

    def test_local_directory_only(self):
        for name in ("..", "a/b", "C:bad", str(self.root / "new")):
            self.cli("demo", name, code=2)
        self.assertFalse(list(self.root.iterdir()))
