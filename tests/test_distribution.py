"""核对允许清单、嵌套 wheel、摘要和未批准文件。"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import package_trial as kit
import install


class Distribution(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_reproducible_with_approved_files_only(self):
        first = kit.make(self.root / "one")
        second = kit.make(self.root / "two")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with self.assertRaises(ValueError):
            kit.make(first.parent)
        approved = kit.sources()
        with ZipFile(first) as archive:
            prefix = first.stem + "/"
            wheel, = (p for p in archive.namelist() if p.endswith(".whl"))
            expected = [prefix + name for name in approved] + [wheel, prefix + "SHA256SUMS"]
            self.assertCountEqual(archive.namelist(), expected)
            for name, raw in approved.items():
                self.assertEqual(archive.read(prefix + name), raw)
            checks = archive.read(prefix + "SHA256SUMS").decode().splitlines()
            self.assertEqual(len(checks), len(expected) - 1)
            for row in checks:
                checksum, name = row.split("  ", 1)
                self.assertEqual(sha256(archive.read(prefix + name)).hexdigest(), checksum)
            with ZipFile(BytesIO(archive.read(wheel))) as package:
                sources = {p for p in approved if p.startswith("windyharness/")}
                self.assertCountEqual([p for p in package.namelist() if p.startswith("windyharness/")], sources)
                for name in sources:
                    self.assertEqual(package.read(name), approved[name])
                for name in package.namelist():
                    if ".dist-info/" in name:
                        short = name.split("/", 1)[1]
                        if short not in ("METADATA", "RECORD", "WHEEL", "entry_points.txt"):
                            self.assertEqual(package.read(name), approved[short])

    def test_archive_bytes_independent_of_host_compressor(self):
        bundle = kit.make(self.root / "dist")
        with ZipFile(bundle) as archive:
            wheel, = (n for n in archive.namelist() if n.endswith(".whl"))
            with ZipFile(BytesIO(archive.read(wheel))) as package, ZipFile(BytesIO(install.package())) as app:
                for artifact in (archive, package, app):
                    for info in artifact.infolist():
                        self.assertEqual(info.compress_type, ZIP_STORED)
                        self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                        self.assertEqual(info.create_system, 3)
                        self.assertEqual(info.external_attr, 0o100644 << 16)

    def test_missing_approval_also_blocks_nested_wheel(self):
        files = kit.sources()
        del files["windyharness/watch.py"]
        with patch.object(kit, "sources", return_value=files), self.assertRaisesRegex(ValueError, "watch.py"):
            kit.make(self.root / "incomplete")
        self.assertFalse(list(self.root.iterdir()))

    def test_unlisted_and_private(self):
        (self.root / "local.txt").write_text("keep out")
        (self.root / "RELEASE.txt").write_text("RELEASE.txt\n")
        with patch.object(kit, "ROOT", self.root):
            self.assertEqual(list(kit.sources()), ["RELEASE.txt"])
            for bad in ("private/readme.md", "../escape", "data.jsonl", "keys.env", "a\nA"):
                (self.root / "RELEASE.txt").write_text(bad + "\n")
                with self.subTest(path=bad), self.assertRaises(ValueError):
                    kit.sources()
