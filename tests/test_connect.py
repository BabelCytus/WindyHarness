"""以两个独立终端过程模拟新对话接续。只在临时目录内准备项目级技能。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import connect


class ProjectSkill(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.tmp / "夜花园 Lab"
        self.skill = self.project / connect.SKILL
        self.app = self.skill / "bin/current.pyz"

    def command(self, *args, code=0, kit=False):
        cmd = ROOT / "connect.py" if kit else self.app
        result = subprocess.run([sys.executable, "-IB", cmd, *args],
                                cwd=self.tmp if kit else self.project, capture_output=True,
                                encoding="utf-8", timeout=25)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def manage(self, action, code=0):
        return self.command(action, self.project, kit=True, code=code)

    def write(self, name, fields):
        (self.project / name).write_text(json.dumps(fields), encoding="utf-8")
        return name

    def read(self, *args, code=0):
        return json.loads(self.command(*args, code=code))

    def test_status_distinguishes_clean_removal_from_damage(self):
        from windyharness import doctor
        self.project.mkdir()
        self.assertIn("not installed", self.manage("status"))
        self.assertFalse(self.skill.exists())
        self.manage("install")
        doc = self.skill/"SKILL.md"
        before = doc.read_bytes()
        doc.unlink()
        self.manage("status",code=1)
        self.assertEqual(doctor.inspect_skill(self.skill),"damaged")
        doc.write_bytes(before)
        self.manage("uninstall")
        self.assertIn("not installed", self.manage("status"))
        self.assertEqual(doctor.inspect_skill(self.skill),"absent")
        for name in ("skill.sha256", "skill-021.md", connect.CHANGE):
            marker = self.app.parent/name
            marker.write_bytes(b"keep")
            self.manage("status",code=1)
            self.assertNotEqual(doctor.inspect_skill(self.skill),"absent")
            self.assertEqual(marker.read_bytes(),b"keep")
            marker.unlink()
        self.manage("install")
        self.assertIn("ready", self.manage("status"))

    def test_two_sessions(self):
        self.assertIn("ready", self.manage("demo"))
        self.assertIn("name: windy-research", (self.skill / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("rollback unavailable", self.manage("status"))
        self.assertIn("0.3.0-beta.2", self.command("--version"))
        self.assertEqual(self.read("overview")["tasks"], [])
        self.assertIn("模拟", self.command("watch", "--samples", "usage.json", "--once"))
        self.assertFalse((self.project / "private").exists())
        plan = dict(goal="Check all plots at 8 lx", mode="solo", classification="synthetic", revision="v1")
        task = self.read("start", self.write("plan.json", plan))["task"]
        initial = dict(hypothesis="All pass", assumptions=["lux"], evidence=[["garden.csv", 1, 5]],
                       experiments=["scan rows"], failures=[], open=["any excess?"], finding="Check all rows")
        self.read("seal", task, self.write("initial.json", initial))
        counts = self.read("view", "reader", "garden.csv", "--field", "lux", "--threshold", "8")["content"]["counts"]
        self.assertEqual([counts[k] for k in ("below", "at", "above")], [2, 1, 1])
        check = self.write("findings.json", counts)
        note = dict(hypothesis="All pass", criteria="<= 8 lx", evidence=["garden.csv", check],
                    failures=["ivy"], open=["verify"], resume="audit", scope="garden", invalidate="new CSV", running=[])
        self.read("save", task, self.write("checkpoint.json", note))
        self.assertIn("本地复核", self.command("watch", "--once"))
        self.manage("demo", code=1)
        self.manage("uninstall")
        self.assertFalse((self.skill / "SKILL.md").exists() or self.app.exists())
        self.assertTrue((self.project / "garden.csv").is_file())
        self.manage("uninstall")
        self.manage("install")
        row, = self.read("overview")["tasks"]
        self.assertEqual((row["task"], row["phase"]), (task, "local_review"))
        self.assertEqual(self.read("brief", task)["phase"], "local_review")
        self.assertFalse(self.read("recall", "--task", task)["items"][0]["stale"])
        self.assertFalse(self.read("audit", task)["changed"])
        independent = self.read("view", "other", "garden.csv", "--lines", "3", "4")["content"]
        self.assertEqual(independent, "moss,8\nivy,11")
        decision = dict(method="experiment", finding="Ivy exceeds 8 lx", evidence=[check], unresolved=[])
        self.read("decide", task, self.write("decision.json", decision))
        self.read("save", task, self.write("final.json", dict(note, open=[], resume="done")))
        self.assertEqual(self.read("audit", task)["phase"], "closed")
        self.assertEqual(self.read("recall", "--history")["matches"], 2)
        self.assertNotIn("garden.csv", self.command("watch", "--once"))
        (self.project / "garden.csv").write_bytes(b"plot,lux\nivy,7\n")
        self.assertIn("garden.csv", self.read("audit", task, code=3)["changed"])
        self.assertIn("garden.csv", self.read("recall", "--task", task)["items"][0]["stale"])

    def test_utf8_snapshot(self):
        self.manage("demo")
        self.assertEqual(self.read("panel", "--out", "进度.json")["saved"], "进度.json")
        target = self.project / "进度.json"
        first = target.read_bytes()
        self.assertEqual(json.loads(first.decode("utf-8")).keys(), self.read("panel").keys())
        for name in ("进度.json", "../escape.json", "garden.csv", "nested/test.json", "AUX.json"):
            self.command("panel", "--out", name, code=2)
        self.assertEqual(target.read_bytes(), first)
        self.assertFalse((self.tmp / "escape.json").exists())

    def test_existing_project_only_installs_skill(self):
        self.project.mkdir()
        other = self.project / "AGENTS.md"
        other.write_bytes(b"preserve")
        self.manage("install")
        self.manage("install")
        self.manage("rollback", code=1)
        self.assertFalse((self.project / "garden.csv").exists())
        self.assertFalse((self.project / "usage.json").exists())
        self.assertEqual(other.read_bytes(), b"preserve")
        previous = self.app.read_bytes()
        with patch.object(connect.install, "package", return_value=b"fictional update"):
            connect.connect("install", self.project)
        self.assertIn("rollback available", self.manage("status"))
        self.manage("rollback")
        self.assertEqual(self.app.read_bytes(), previous)
        self.assertIn("WindyHarness", self.command("--version"))
        self.manage("uninstall")
        self.assertEqual(other.read_bytes(), b"preserve")

    def test_interrupted_skill_update_does_not_rollback_twice(self):
        self.project.mkdir()
        for value in (b"first",b"second"):
            with patch.object(connect.install,"package",return_value=value):
                connect.connect("install",self.project)
        save = connect.atomic
        def fail_stamp(path,*args,**kwargs):
            if path.name == "skill.sha256":
                raise OSError("test stop after switching runner")
            return save(path,*args,**kwargs)
        with patch.object(connect,"atomic",fail_stamp), self.assertRaises(OSError):
            connect.connect("rollback",self.project)
        self.assertEqual(self.app.read_bytes(),b"first")
        with self.assertRaises(ValueError):
            connect.connect("status",self.project)
        with self.assertRaises(ValueError):
            connect.connect("uninstall",self.project)
        self.assertIn("recovered",connect.connect("rollback",self.project))
        self.assertEqual(self.app.read_bytes(),b"first")
        self.assertIn("ready",connect.connect("status",self.project))
        connect.connect("rollback",self.project)
        self.assertEqual(self.app.read_bytes(),b"second")

    def test_skill_marker_before_stable_state(self):
        self.project.mkdir()
        save = connect.atomic
        def interrupt(path,*args,**kwargs):
            save(path,*args,**kwargs)
            if path.name == connect.CHANGE:
                raise OSError("stopped before binary commit")
        for action in ("install","uninstall"):
            with patch.object(connect,"atomic",interrupt), self.assertRaises(OSError):
                connect.connect(action,self.project)
            from windyharness import doctor
            self.assertEqual(doctor.inspect_skill(self.skill),"interrupted")
            connect.connect(action,self.project)
            self.assertFalse((self.app.parent/connect.CHANGE).exists())
            self.assertEqual(self.app.exists(),action=="install")
            self.assertEqual((self.skill/"SKILL.md").exists(),action=="install")

    def test_do_not_overwrite_foreign_skill_stamp(self):
        self.manage("demo")
        stamp = self.app.parent/"skill.sha256"
        stamp.write_bytes(b"manual")
        for action in ("status","install","uninstall"):
            self.assertRaises(ValueError,connect.connect,action,self.project)
        self.assertEqual(stamp.read_bytes(),b"manual")

    def test_no_foreign_overwrite(self):
        self.skill.mkdir(parents=True)
        foreign = self.skill / "SKILL.md"
        foreign.write_bytes(b"other")
        for action in ("install", "rollback", "uninstall", "status"):
            self.manage(action, code=1)
        self.assertEqual(foreign.read_bytes(), b"other")
        self.assertEqual(list(self.skill.iterdir()), [foreign])

    def test_modified_skill_or_binary_is_retained(self):
        self.manage("demo")
        doc = self.skill / "SKILL.md"
        text = doc.read_bytes()
        for target in (doc, self.app):
            target.write_bytes(b"edited")
            for action in ("install", "uninstall", "status"):
                self.manage(action, code=1)
            self.assertEqual(target.read_bytes(), b"edited")
            doc.write_bytes(text)

    @unittest.skipUnless(os.name == "posix", "POSIX symbolic link fixture")
    def test_agents_redirect(self):
        self.project.mkdir()
        alt = self.tmp / "other"
        alt.mkdir()
        (self.project / ".agents").symlink_to(alt, target_is_directory=True)
        self.manage("install", code=1)
        self.assertFalse(list(alt.iterdir()))
