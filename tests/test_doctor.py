"""只在新建练习目录做诊断，缺少外部组件不妨碍本地使用。"""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import connect
from windyharness import demo, doctor


class Doctor(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_empty_is_read_only(self):
        report = doctor.diagnose(self.root, deep=True, bridge=self.root / "missing")
        self.assertEqual(report["issues"], [])
        self.assertFalse(list(self.root.iterdir()))
        self.assertNotIn(str(self.root), str(report))
        self.assertEqual(report["model_requests"], 0)

    def test_migrated_and_stale(self):
        demo.create(self.root, "plots")
        project = self.root / "plots"
        connect.connect("install", project)
        self.assertFalse(doctor.diagnose(project, deep=True)["issues"])
        (project / "garden.csv").write_text("test")
        self.assertIn("证据", doctor.diagnose(project, deep=True)["issues"])
        (project / connect.SKILL / "SKILL.md").write_text("name: windy-research")
        self.assertIn("Codex", doctor.diagnose(project)["issues"])

    def test_broken_install(self):
        connect.connect("install", self.root)
        (self.root / connect.SKILL / "bin/current.pyz").write_bytes(b"x")
        self.assertIn("Codex", doctor.diagnose(self.root)["issues"])
