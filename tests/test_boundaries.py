"""对照 CRLF 原字节、手动样本来源、跨会话额度和双源快照。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from windyharness import broker, dashboard, usage


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def cli(self, *args):
        return subprocess.run([sys.executable, "-IB", ROOT / "wh.py", *args],
                              cwd=self.root, capture_output=True, encoding="utf-8", timeout=20)

    def test_crlf_is_preserved(self):
        (self.root / "share").mkdir()
        raw = b"plot,lux\r\nivy,11\r\n"
        (self.root / "share/a.csv").write_bytes(raw)
        data = broker.snapshot(self.root, ["a.csv"])
        self.assertEqual(data["a.csv"].encode(), raw)
        self.assertEqual(broker.inventory(data)["a.csv"]["sha256"], sha256(raw).hexdigest())
        with self.assertRaises(ValueError):
            broker.clean("ivy\rmoss")

    def test_missing_kind_is_not_observed(self):
        (self.root / "rows.json").write_text('[{"event":1,"provider":"codex","at":1,"input":18}]')
        result = self.cli("import-usage", "samples", "rows.json")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertEqual(usage.samples(self.root), [])

    def test_session_boundary_prevents_quota_delta(self):
        rows = [usage.sample("codex", n, n, session=str(n), quotas={"5h":[10+n, 100]})
                for n in (1, 2)]
        group, = usage.summarize(rows)
        self.assertIsNone(group["account"]["5h"]["delta_pp"])

    def test_panel_never_sums_two_sources(self):
        demo = self.cli_demo()
        rows = []
        dashboard.overview(demo, counters=rows)
        self.assertTrue(rows)
        usage.record(demo, rows)
        for source in ("project", "receipts"):
            picked = dashboard.snapshot(demo, source=source)
            self.assertEqual(picked["observations"], usage.summarize(rows))
        self.assertEqual(dashboard.snapshot(demo, source="none")["observations"], [])

    def cli_demo(self):
        subprocess.run([sys.executable, "-IB", ROOT / "examples/demo.py", "trial"],
                       cwd=self.root, capture_output=True, check=True, timeout=30)
        return self.root / "trial"
