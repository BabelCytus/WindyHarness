"""离线终端面板。只用临时账本、合成事件、模拟时钟，验证可见读数与不应出现的信息。"""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from windyharness import cli, context, duet, usage, watch


HEADER = dict(type="session_meta", payload={"id":"secret-session"})
PLAN = dict(mode="solo", goal="secret-hypothesis", revision="first", classification="synthetic")


def counter(at, incoming, cached, percent=6, reset=900):
    return dict(type="event_msg", timestamp=at, payload=dict(type="token_count",
        info=dict(total_token_usage=dict(input_tokens=incoming, cached_input_tokens=cached,
                                         total_tokens=incoming+4, output_tokens=4)),
        rate_limits=dict(limit_id="codex", primary=dict(window_minutes=300,
                         used_percent=percent, resets_at=reset))))


def lines(*rows):
    return "".join(json.dumps(row)+"\n" for row in rows)


class Watch(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.root / "secret-计数 日志.jsonl"

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-IB", ROOT/"wh.py", "watch", "--once", *args],
                              cwd=self.root, capture_output=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, code, proc.stderr+proc.stdout)
        self.assertNotIn("secret", proc.stdout+proc.stderr)
        self.assertNotIn(str(self.root), proc.stdout+proc.stderr)
        self.assertNotIn("\033", proc.stdout+proc.stderr)
        return proc.stdout + proc.stderr

    def test_empty_and_project_usage_are_read_only(self):
        self.assertIn("未选择", self.cli())
        self.assertIn("未知", self.cli("--project-usage"))
        self.assertIn("未知", self.cli("--receipts"))
        self.assertEqual(list(self.root.iterdir()), [])
        usage.record(self.root, [usage.sample("codex", "secret-event", 2, input=872)])
        self.assertNotIn("872", self.cli())
        self.assertNotIn("872", self.cli("--receipts"))
        self.assertIn("输入 872", self.cli("--project-usage"))
        (self.root/"private/pstack/windy-v1/usage/ledger.json").write_text("secret-bad")
        self.assertIn("未选择", self.cli())
        self.cli("--project-usage", code=2)

    def test_file_deltas_cache_and_quota_reset(self):
        self.file.write_text(lines(HEADER, counter(1, 200, 20)), encoding="utf-8")
        self.assertIn("输入 未知", self.cli("--codex", self.file))
        with self.file.open("a", encoding="utf-8") as f:
            f.write(lines(counter(1, 300, 70, 9))+'{"type":"token_count"')
        out = self.cli("--codex", self.file)
        for label in ("总计 100", "输入 100", "已缓存 50", "50.0%", "输出 0", "推理 未知",
                      "9%（+3.00 个百分点）", "实际降幅未知"):
            self.assertIn(label, out)
        self.file.write_text(lines(HEADER, counter(1, 100, 50), counter(2, 100, 50, 1, 2000)),
                             encoding="utf-8")
        out = self.cli("--codex", self.file)
        self.assertIn("总计 0", out)
        self.assertIn("1%（变化未知）", out)

    def test_baseline_per_field_and_gap(self):
        self.file.write_text(lines(HEADER, counter(1, 100, None), counter(2, 120, 30),
                                   counter(3, 170, 70), counter(4, 180, None), counter(5, 210, 90)),
                             encoding="utf-8")
        out = self.cli("--codex", self.file)
        self.assertIn("输入 110", out)
        self.assertIn("已缓存 40（覆盖 1/4）", out)
        self.assertIn("缓存占比 80.0%（配对 1 条）", out)

    def test_bad_source_stops_instead_of_guessing(self):
        for raw in (lines(HEADER, counter(1, 100, 20), counter(2, 10, 2)),
                    lines(HEADER, dict(type="session_meta", payload={"id":"secret-other"})),
                    lines(HEADER, dict(type="event_msg", payload={"type":"token_count"}, timestamp="secret"))):
            self.file.write_text(raw, encoding="utf-8")
            self.assertIn("用量未知", self.cli("--codex", self.file, code=2))
        self.file.unlink()
        self.cli("--codex", self.file, code=2)

    def test_sources_are_separate_and_labels_are_mandatory(self):
        row = dict(provider="codex", event="secret", session="secret", at=1, input=30)
        fake = dict(row, kind="simulated")
        self.file.write_text(json.dumps([fake, fake, dict(row, input=20, kind="estimated"),
                                         dict(row, input=10, kind="observed")]), encoding="utf-8")
        out = self.cli("--samples", self.file)
        for kind, count in (("模拟", 30), ("估计", 20), ("实录", 10)):
            self.assertIn(f"输入 {count}", out.split("Codex · "+kind)[1].split("Codex")[0])
        for bad in ([row], [fake, dict(fake, input=90)]):
            self.file.write_text(json.dumps(bad), encoding="utf-8")
            self.cli("--samples", self.file, code=2)
        self.cli("--codex", "a", "--samples", "b", code=2)
        self.cli("--interval", "nan", code=2)
        self.cli("--interval", "0", code=2)

    def test_live_append_progress_and_stop(self):
        self.file.write_text(lines(HEADER, counter(1, 100, 30)), encoding="utf-8")
        args = cli.parser().parse_args(["watch", "--codex", str(self.file), "--interval", "0.5"])
        stream = io.StringIO()
        calls = []

        def advance(delay):
            calls.append(delay)
            if len(calls) == 1:
                duet.create(self.root, PLAN)
                with self.file.open("a", encoding="utf-8") as f:
                    f.write(lines(counter(2, 400, 300)))
            else:
                raise KeyboardInterrupt

        with redirect_stdout(stream), patch.object(watch.time, "sleep", side_effect=advance):
            self.assertEqual(watch.run(args, self.root), 0)
        self.assertEqual(calls, [.5, .5])
        output = stream.getvalue()
        self.assertNotIn("secret", output)
        self.assertNotIn("\033", output)
        self.assertIn("已结 0/0", output)
        self.assertIn("已结 0/1", output)
        self.assertIn("封存初判 1", output)
        self.assertIn("输入 300", output)

    def test_redraw_restores_terminal_and_keeps_errors_visible(self):
        stream = io.StringIO()
        args = cli.parser().parse_args(["watch"])
        with (redirect_stdout(stream), patch.object(watch, "_can_redraw", return_value=True),
              patch.object(watch.time, "sleep", side_effect=KeyboardInterrupt)):
            self.assertEqual(watch.run(args, self.root), 0)
        self.assertTrue(stream.getvalue().startswith("\033[?1049h"))
        self.assertTrue(stream.getvalue().endswith("\033[?1049l"))
        args.codex = self.file
        with redirect_stdout(stream), patch.object(watch, "_can_redraw", return_value=True):
            self.assertEqual(watch.run(args, self.root), 2)
        self.assertIn("用量未知", stream.getvalue().rsplit("\033[?1049l", 1)[1])

    def test_unverified_reply_remains_simulated_usage(self):
        class Replay:
            transport = "replay"

            def call(self, prompt):
                return "secret", dict(transport="replay", model=duet.MODEL, strict=True, total=937)

        key = duet.create(self.root, dict(PLAN, mode="blind"))["task"]
        with duet.task(self.root, key) as run:
            run.seal(dict(hypothesis="secret", finding="initial", assumptions=["raw"],
                          evidence=[], failures=[], open=[], experiments=[]))
            run.send(Replay(), run.preview()["request"])
        for revision in range(5):
            duet.create(self.root, dict(PLAN, revision=str(revision)))
        out = self.cli("--receipts")
        self.assertIn("Neon · 模拟", out)
        self.assertIn("总计 937", out)
        self.assertIn("输入 未知", out)
        self.assertIn(key[:10], out)
        self.assertIn("另有 3 项", out)
        self.assertNotIn("总计 937", self.cli("--project-usage"))
        self.assertNotIn("总计 937", self.cli())

    def test_checkpoints_closed_and_broken_journal(self):
        key = duet.create(self.root, PLAN)["task"]
        with duet.task(self.root, key) as run:
            run.seal(dict(hypothesis="secret", finding="initial", assumptions=["raw"],
                          evidence=[], failures=[], open=[], experiments=[]))
            run.decide(dict(method="unresolved", evidence=[], finding="secret", unresolved=["secret"]))
        self.file.write_text("secret")
        context.checkpoint(self.root, key, dict(hypothesis="secret", criteria="start", evidence=[self.file.name],
                           failures=["secret"], open=["secret"], resume="more", scope="one",
                           invalidate="any", running=[]))
        out = self.cli()
        self.assertIn(key[:10], out)
        self.assertNotIn(key, out)
        for label in ("已结 1/1", "裁定未决 1", "待答 1", "失败例 1", "审计 1"):
            self.assertIn(label, out)
        (self.root/"private/pstack/windy-v1/runs"/key/"head").write_text("secret")
        self.assertIn("账本无法核对", self.cli(code=3))
