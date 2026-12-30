"""Exercise the offline zipapp in temporary, user-owned prefixes."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install


class Install(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.prefix = self.tmp / "试用 bin"
        self.current = self.prefix / "current.pyz"
        self.previous = self.prefix / "previous.pyz"

    def manage(self, action="install"):
        return install.manage(self.prefix, action)

    def test_upgrade(self):
        source = self.tmp / "试用 copy"
        shutil.copytree(ROOT / "windyharness", source / "windyharness")
        shutil.copy(ROOT / "install.py", source / "install.py")

        def run(action="install", ok=True):
            result = subprocess.run([sys.executable, "-IB", source / "install.py", action,
                                     "--prefix", self.prefix], cwd=self.tmp,
                                    encoding="utf-8", capture_output=True, timeout=15)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            self.assertNotIn("Traceback", result.stderr)

        run()
        old = self.current.read_bytes()
        subprocess.run([sys.executable, "-IB", self.current, "benchmark"], cwd=self.tmp,
                       capture_output=True, check=True, timeout=30)
        run()
        self.assertFalse(self.previous.exists())
        run("rollback", ok=False)
        with (source / "windyharness/__init__.py").open("a", encoding="utf-8") as f:
            f.write("\nBUILD = 2\n")
        run()
        new = self.current.read_bytes()
        self.assertNotEqual(old, new)
        self.assertEqual(old, self.previous.read_bytes())
        self.assertFalse(self.current.is_symlink() or self.previous.is_symlink())
        run("rollback")
        self.assertEqual((old, new), (self.current.read_bytes(), self.previous.read_bytes()))
        run("rollback")
        self.assertEqual(new, self.current.read_bytes())
        keep = self.prefix / "keep"
        keep.write_bytes(b"user")
        run("uninstall")
        expected = {keep, self.prefix / ".lock"} if os.name == "nt" else {keep}
        self.assertEqual(set(self.prefix.iterdir()), expected)
        run("uninstall")
        self.current.write_bytes(b"unmanaged")
        for action in install.ACTIONS:
            run(action, ok=False)
        self.assertEqual(self.current.read_bytes(), b"unmanaged")

    def two_versions(self):
        with patch.object(install, "package", side_effect=[b"first", b"second"]):
            self.manage()
            self.manage()

    def test_modified_fallback_blocks_changes(self):
        self.two_versions()
        self.previous.write_bytes(b"mine")
        for action in install.ACTIONS:
            with self.assertRaises(ValueError):
                self.manage(action)
        self.assertEqual(self.previous.read_bytes(), b"mine")
        self.assertEqual(self.current.read_bytes(), b"second")

    def interrupt(self, action, stop_at):
        publish = install.publish

        def interrupted(path, body):
            publish(path, body)
            if path == stop_at:
                raise OSError("interrupted")

        with patch.object(install, "publish", interrupted), self.assertRaisesRegex(OSError, "interrupted"):
            self.manage(action)

    def test_resume_each_swap_without_double_rollback(self):
        self.two_versions()
        for file in (self.previous, self.current):
            self.interrupt("rollback", file)
            self.assertIn("recovered", self.manage("rollback"))
            self.assertEqual((b"first", b"second"), (self.current.read_bytes(), self.previous.read_bytes()))
            self.manage("rollback")
        self.interrupt("uninstall", self.previous)
        with self.assertRaisesRegex(ValueError, "unfinished uninstall"):
            self.manage("install")
        self.assertEqual(self.current.read_bytes(), b"second")
        self.manage("uninstall")
        self.assertFalse(self.current.exists() or self.previous.exists())

    def test_pending_install_damage(self):
        self.two_versions()
        with patch.object(install, "package", return_value=b"third"):
            self.interrupt("install", self.previous)
        self.check_damaged_payload("install")

    def test_pending_rollback_damage(self):
        self.two_versions()
        self.interrupt("rollback", self.previous)
        self.check_damaged_payload("rollback")

    def check_damaged_payload(self, action):
        path = self.prefix / install.STATE
        record = json.loads(path.read_bytes())
        record["payload"] = "dGFtcGVyZWQ="
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "modified target"):
            self.manage(action)
        self.assertEqual(self.current.read_bytes(), b"second")

    def test_traversal(self):
        with self.assertRaises(ValueError):
            install.manage(self.tmp / "dir" / ".." / "other", "install")
        self.assertFalse((self.tmp / "other").exists())

    @unittest.skipUnless(os.name == "posix", "legacy links were POSIX-only")
    def test_migrate_verified_link_and_rollback(self):
        self.prefix.mkdir(mode=0o700)
        original = b"legacy"
        old = self.prefix / f"wh-{sha256(original).hexdigest()}.pyz"
        self.current.symlink_to(old.name)
        old.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.manage()
        self.assertTrue(self.current.is_symlink())
        old.write_bytes(original)
        self.manage()
        self.assertFalse(self.previous.is_symlink() or self.current.is_symlink())
        self.manage("rollback")
        self.assertEqual(self.current.read_bytes(), original)
        self.manage("uninstall")
        self.assertEqual(old.read_bytes(), original)

    @unittest.skipUnless(os.name == "posix", "POSIX mode and link checks")
    def test_writable_or_linked_prefix(self):
        self.prefix.mkdir(mode=0o700)
        self.prefix.chmod(0o777)
        with self.assertRaises(ValueError):
            self.manage()
        self.prefix.chmod(0o700)
        link = self.tmp / "redirect"
        link.symlink_to(self.prefix, target_is_directory=True)
        with self.assertRaises(ValueError):
            install.manage(link, "install")
        self.assertEqual(list(self.prefix.iterdir()), [])
