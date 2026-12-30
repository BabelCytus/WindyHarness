"""Explicit Linux sandbox smoke tests. Set WH_TEST_SANDBOX=1 on a host with bwrap and libseccomp."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windyharness.sandbox import run


class Unsupported(unittest.TestCase):
    def test_no_host_fallback(self):
        for system in ("darwin", "win32", "linux"):
            with self.subTest(system=system), patch.object(sys, "platform", system), \
                    patch.object(Path, "is_file", return_value=False), \
                    patch("windyharness.sandbox.subprocess.run") as launch:
                with self.assertRaisesRegex(ValueError, "Bubblewrap" if system=="linux" else "Linux"):
                    run("print(1)", {})
                launch.assert_not_called()


@unittest.skipUnless(sys.platform == "linux" and os.environ.get("WH_TEST_SANDBOX") == "1",
                     "optional Linux system sandbox")
class Isolation(unittest.TestCase):
    def test_numerics(self):
        result = run("import csv\nprint(sum(int(v) for v, in csv.reader(open('a.csv'))))",
                     {"a.csv":"1\n2\n3\n"})
        self.assertEqual(result, {"ok":True, "stdout":"6\n"})

    def test_restrictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "mock-secret"
            secret.write_text("local only")
            code = """
import os, socket
assert 'HOME' not in os.environ
assert not os.path.exists(%r)
for call in (socket.socket, os.fork, lambda: open('a.csv','w'), lambda: open('/new','w')):
    try:
        call()
    except OSError:
        continue
    raise RuntimeError('unexpected capability')
print('isolated')
""" % str(secret)
            self.assertEqual(run(code, {"a.csv":"1\n"})["stdout"], "isolated\n")

    def test_oversize_and_bad_code(self):
        for source in ("print('z'*34000)", "raise Exception()"):
            self.assertFalse(run(source, {})["ok"])
