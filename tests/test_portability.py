"""跨平台本地文件回归。所有写入及锁竞争均在一次性虚构项目中进行。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from windyharness import context, dashboard, duet, store, usage


class Files(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = tmp / "夜间 花园"
        self.project.mkdir()

    def test_paths(self):
        name = "花坛 一/夜间 观测.csv"
        path = self.project / store.relative(name)
        store.atomic(path, b"x\r\n3\r\n", new=True)
        with store.opened(self.project, name) as file:
            self.assertEqual(file.read(), b"x\r\n3\r\n")
        for invalid in ("../outside", "logs/./a", "/root", r"dir\a", "//host/sh", "D:sensor",
                        "a:data", "a//b", "a.", "b ", "a?b", "a\nb", "nul.txt", "cOn .tsx",
                        "aux", "COM9", "a/Lpt²", "NUL/a", "CONOUT$.txt"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                store.relative(invalid)
        with self.assertRaises(ValueError):
            store.identifier("PrN")

    def test_reject_ledger_aliases(self):
        key = duet.create(self.project, dict(mode="solo", revision="v1", goal="Garden",
                                            classification="synthetic"))["task"]
        with duet.task(self.project, key) as run:
            run.seal(dict(hypothesis="trial", assumptions=["one observer"], evidence=[], finding="trial",
                          failures=[], open=[], experiments=[]))
            evidence = f"PRIVATE/PsTack/windy-v1/runs/{key}/head"
            with self.assertRaisesRegex(ValueError, "独立证据"):
                run.decide(dict(method="experiment", finding="trial", evidence=[evidence], unresolved=[]))

    def test_read_only_queries(self):
        self.assertFalse(dashboard.snapshot(self.project)["tasks"])
        self.assertFalse(list(self.project.iterdir()))

    def test_path_and_handle_after_metadata_change(self):
        path = self.project / "reading.csv"
        path.write_bytes(b"lux\n11\n")
        os.utime(path, (1700000000, 1700000000))
        with store.opened(self.project, path.name) as stream:
            self.assertEqual(store.signature(path.lstat()), store.signature(os.fstat(stream.fileno())))
            self.assertEqual(stream.read(), b"lux\n11\n")
        # 同长度的变化也应拒绝，即便底层时间戳精度不满一秒。
        with self.assertRaisesRegex(ValueError, "读取期间文件变化"):
            with store.opened(self.project, path.name):
                path.write_bytes(b"lux\n10\n")
                os.utime(path, (1700000020, 1700000020))

    def test_probe_and_exit(self):
        # 子进程分别尝试进入已有写锁、持锁直接退出。仅结束此测试新建的解释器。
        code = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from windyharness.store import locked, writer_active
here = Path.cwd().resolve()
if writer_active(here):
    try:
        with locked(here, blocking=False):
            sys.exit(5)
    except ValueError:
        sys.exit(6)
with locked(here, blocking=False):
    os._exit(7)
"""
        def attempt():
            return subprocess.run([sys.executable, "-IB", "-c", code, str(BASE)],
                                  cwd=self.project, timeout=12).returncode

        with store.locked(self.project):
            self.assertTrue(store.writer_active(self.project))
            self.assertEqual(attempt(), 6)
        self.assertEqual(attempt(), 7)
        self.assertFalse(store.writer_active(self.project))
        with store.locked(self.project, blocking=False):
            self.assertEqual((self.project / ".lock").stat().st_size, 0)

    @unittest.skipIf(os.name == "nt", "POSIX mode bits")
    def test_permissions(self):
        path = store.store(self.project)
        self.assertFalse(path.stat().st_mode & 0o077)
        self.assertFalse((path / ".lock").stat().st_mode & 0o077)
        path.chmod(0o750)
        for check in (store.existing, store.store):
            with self.subTest(check=check.__name__), self.assertRaises(ValueError):
                check(self.project)

    def test_write_failure_preserves_old_data(self):
        path = self.project / "original.txt"
        store.atomic(path, b"keep", new=True)
        with self.assertRaises(ValueError):
            store.atomic(path, b"drop", new=True)
        for step in ("replace", "fsync"):
            with self.subTest(step=step), patch.object(os, step, side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    store.atomic(path, b"drop")
            self.assertEqual(path.read_bytes(), b"keep")
            self.assertEqual(list(self.project.iterdir()), [path])

    def test_windows_sharing_error_is_bounded(self):
        path = self.project / "head"
        path.write_bytes(b"a")
        replace = os.replace
        collision = PermissionError()
        collision.winerror = 32

        def retry(tmp, dest):
            if swap.call_count == 1:
                raise collision
            self.assertEqual(dest.read_bytes(), b"a")
            replace(tmp, dest)

        with patch.object(store.time, "sleep"), patch.object(os, "replace") as swap:
            # 模拟 Windows 读者拒绝共享删除权。临时冲突后成功，持续冲突保留旧头。
            swap.side_effect = collision
            with self.assertRaises(PermissionError):
                store.atomic(path, b"b")
            self.assertEqual(swap.call_count, 11)
            self.assertEqual(path.read_bytes(), b"a")
            swap.reset_mock()
            swap.side_effect = retry
            store.atomic(path, b"b")
            self.assertEqual(path.read_bytes(), b"b")

    def test_hard_links_cannot_be_used_as_locks(self):
        src = self.project / "input.txt"
        src.write_bytes(b"keep")
        os.link(src, self.project / ".lock")
        with self.assertRaises(ValueError), store.locked(self.project):
            self.fail("accepted linked lock")
        self.assertEqual(src.read_bytes(), b"keep")

    def test_recheck_if_timestamps_do_not_show_edits(self):
        path = self.project / "sensor.txt"
        path.write_bytes(b"x\n" * 40000)
        signature = store.signature(path.stat())
        # 模拟记录仅有创建时间、大小和可复原的最后写入时间。
        with patch.object(context, "RECHECK_CONTENT", True), \
                patch.object(context, "signature", return_value=signature):
            a = context.view(self.project, "reader", path.name, first=4, last=4)
            path.write_bytes(b"y\n" + b"x\n" * 39999)
            b = context.view(self.project, "reader", path.name, first=4, last=4)
            self.assertEqual(a["content"], b["content"])
            self.assertEqual(b["previous"], a["sha256"])
            self.assertEqual(b["sha256"], store.digest(path.read_bytes()))

    def test_live_log_bound_and_truncation(self):
        path = self.project / "events.jsonl"
        first = b'{"type":"session_meta"}\r\n'
        second = b'{"type":"token_count"}\r\n'
        path.write_bytes(first)
        rows = usage.complete_rows(path)
        self.assertEqual(next(rows), first)
        with path.open("ab") as f:
            f.write(second)
        self.assertEqual(list(rows), [])
        self.assertEqual(list(usage.complete_rows(path)), [first, second])
        rows = usage.complete_rows(path)
        next(rows)
        path.write_bytes(b"")
        with self.assertRaises(ValueError):
            list(rows)
