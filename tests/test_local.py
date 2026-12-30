"""Local-only context, audit and accounting tests."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windyharness import context, dashboard, usage
from windyharness.store import store


class Local(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.src = self.root / "input.csv"
        self.src.write_text("source,age\na,2\nb,4\nc,8\nd,nan\ne,\nf,6,5\n")

    def test_incremental_view(self):
        first = context.view(self.root, "run", "input.csv", first=2, last=3)
        self.assertEqual(first["content"], "a,2\nb,4")
        with patch.object(context, "opened", wraps=context.opened) as reader:
            second = context.view(self.root, "run", "input.csv", first=2, last=3)
        self.assertEqual(reader.call_count, int(os.name == "nt"))
        self.assertTrue(second["unchanged"])
        self.assertNotIn("content", second)
        other = context.view(self.root, "seat", "input.csv", first=2, last=3)
        self.assertEqual(other["content"], first["content"])
        self.assertFalse(context.view(self.root, "run", "input.csv", first=2, last=3, force=True)["unchanged"])
        mtime = self.src.stat().st_mtime_ns
        self.src.write_text(self.src.read_text().replace("b,4", "b,7"))
        os.utime(self.src, ns=(mtime, mtime))
        changed = context.view(self.root, "run", "input.csv", first=2, last=3)
        self.assertEqual(changed["previous"], first["sha256"])
        self.assertIn("b,7", changed["content"])
        self.assertEqual(context.stats(self.root)["hits"], 1)

    def test_tables_and_logs(self):
        summary = context.view(self.root, "r", "input.csv", field="age", threshold=4)["content"]
        self.assertEqual(summary["counts"], dict(rows=6, finite=3, below=1, at=1, above=1,
                                                  missing=1, invalid=1, width=1))
        self.assertEqual(summary["highest"][0], [4, 8])
        self.assertEqual(summary["errors"], [[5, "invalid"], [6, "missing"], [7, "width"]])
        self.assertAlmostEqual(summary["mean"], 14/3)
        log = context.view(self.root, "r", "input.csv", terms=["Nan", "error"])["content"]
        self.assertEqual(log["counts"], {"Nan":1, "error":0})
        self.assertEqual(log["examples"][0][0], 5)
        with self.assertRaises(ValueError):
            context.summarize(["x,x\n","0,1"], "x")

    def test_checkpoint_chain(self):
        r = dict(hypothesis="clock", criteria="never duplicate", evidence=["input.csv"], failures=["line 5"],
                 open=["origin"], resume="check row 4", scope="one device", invalidate="new clock", running=["job"])
        key = context.checkpoint(self.root, "first", r)
        self.assertEqual(key, context.checkpoint(self.root, "first", r))
        context.checkpoint(self.root, "first", dict(r, running=[], open=["timing"]))
        self.assertEqual(context.recall(self.root, ["clock"], history=True)["matches"], 2)
        record = context.recall(self.root, ["clock"])["items"][0]
        self.assertEqual(record["record"]["failures"], ["line 5"])
        self.assertEqual(record["stale"], [])
        self.src.unlink()
        self.assertEqual(context.recall(self.root)["items"][0]["stale"], ["input.csv"])
        self.assertEqual(dashboard.snapshot(self.root)["checkpoints"]["count"], 2)

    def test_privacy(self):
        try:
            (self.root / "private").symlink_to(self.root, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self.skipTest("Windows account cannot create symlinks")
        with self.assertRaises(ValueError):
            store(self.root)

    def test_codex_cumulative_idempotent(self):
        def event(at, a, b, c):
            return dict(type="event_msg", timestamp=at, payload=dict(type="token_count",
                rate_limits=dict(limit_id="codex", primary=dict(window_minutes=10080, used_percent=c, resets_at=900)),
                info=dict(total_token_usage=dict(input_tokens=a, cached_input_tokens=b, output_tokens=8,
                                                 reasoning_output_tokens=2, total_tokens=a+8))))
        stream = [dict(type="session_meta",payload={"id":"opaque"}), event(1,100,80,8),
                  event(2,100,80,8), dict(type="compacted",timestamp=3),
                  dict(type="event_msg",timestamp=4,payload=dict(type="collab_agent_spawn_end", new_thread_id="T")),
                  event(100,260,80,10)]
        rows = list(usage.codex(map(json.dumps, stream)))
        self.assertEqual(usage.record(self.root, rows), 5)
        self.assertEqual(usage.record(self.root, rows), 0)
        result = usage.summarize(usage.samples(self.root), [1,.5,2], 1)[0]
        self.assertEqual(result["cached"], 80)
        self.assertAlmostEqual(result["cache_ratio"], 80/260)
        self.assertEqual(result["estimated_units"], 236)
        self.assertEqual(result["compactions"], 1)
        self.assertEqual(result["agents"], 1)
        self.assertEqual(result["cold_hints"], 1)
        self.assertEqual(result["account"]["weekly"]["delta_pp"], 2)
        with self.assertRaises(ValueError):
            list(usage.codex(map(json.dumps, stream+[event(101,2,1,11)])))

    def test_read_only_window_skips_incomplete_rows_and_missing_pairs(self):
        from windyharness import cli

        source = self.root/"meter.jsonl"
        rows = [dict(type="session_meta", payload=dict(id="demo"))]
        for stamp, total, cached in [(1, 0, 0), (2, 20, None), (3, 60, 50), (4, 70, 59), (5, 0, 0)]:
            info = dict(total_token_usage=dict(input_tokens=total, cached_input_tokens=cached))
            rows.append(dict(timestamp=stamp, type="event_msg", payload=dict(type="token_count", info=info)))
        source.write_text("".join(json.dumps(row)+"\n" for row in rows)+'{"type":"token_count"')
        args = ["observe", "--codex", str(source), "--since", "1970-01-01T00:00:01Z",
                "--until", "1970-01-01T00:00:04Z"]
        result = cli.run(args)["observations"][0]
        self.assertEqual((result["input"], result["cached"], result["paired_input"]), (70, 9, 10))
        self.assertEqual(result["cache_ratio"], .9)
        self.assertEqual(result["paired_fresh"], 1)
        self.assertEqual(result["coverage"]["cached"], 1)
        self.assertNotIn("demo", json.dumps(result))
        self.assertEqual(list(self.root.iterdir()).count(source), 1)
        with self.assertRaises(ValueError):
            cli.run([*args, "--neon", str(source)])
        with self.assertRaises(ValueError):
            cli.run(args[:-1]+["1970-01-01T00:00:05Z"])

    def test_neon_unknowns_and_compaction(self):
        legacy = usage.neon_receipt(dict(round="toy", digest="id", started=123, delivery="answered", check="ready",
            requested_model="gemini-4-neon-high", result=dict(model="gemini-4-neon-high", permission="strict",
            turns=1, tokens=44, quota_before={"weekly":.65})))
        self.assertEqual(legacy["total"], 44)
        self.assertIsNone(legacy["input"])
        self.assertIsNone(usage.summarize([legacy])[0]["cache_ratio"])
        steps = [dict(timestamp=2, input_tokens=4, cache_read_tokens=16, output_tokens=3),
                 dict(timestamp=3, type="checkpoint", input_tokens=6, cache_read_tokens=0, output_tokens=5)]
        rows = list(usage.transcript(map(json.dumps, steps), "chat1"))
        summary = usage.summarize([legacy, *rows], [1,.2,2])[0]
        self.assertAlmostEqual(summary["cache_ratio"], 16/26)
        self.assertEqual(summary["compactions"], 1)
        self.assertIsNone(summary["estimated_units"])

    def test_calibration(self):
        def pair(n):
            sample = lambda e, t, **kwargs: usage.sample("codex", e+str(n), n*5+t, kind="simulated", **kwargs)
            return dict(isolated=True, window="weekly",
                        before=sample("a", 0, quotas={"weekly":[n,100]}),
                        after=sample("b", 3, quotas={"weekly":[n+1,100]}),
                        steps=[sample("c", 1, input=30, cached=20, output=5)])
        pairs = [pair(n) for n in range(3)]
        self.assertAlmostEqual(usage.calibrate(pairs, [1,.5,2])["estimate_pp_per_unit"], 1/30)
        with self.assertRaises(ValueError):
            usage.calibrate(pairs[:2], [1,1,1])
        pairs[2]["after"]["quotas"]["weekly"][1] = 300
        with self.assertRaises(ValueError):
            usage.calibrate(pairs, [1,1,1])
        pairs[2] = dict(pair(2), isolated=False)
        with self.assertRaises(ValueError):
            usage.calibrate(pairs, [1,1,1])

    def test_scoped_and_partial_samples(self):
        obs = usage.sample("codex", "real", 1, input=200, quotas={"weekly":[8,1000]})
        later = usage.sample("codex", "reset", 2, input=110, cached=100, quotas={"weekly":[10,2000]})
        demo = usage.sample("codex", "demo", 2, kind="simulated", input=10)
        real, mock = usage.summarize([obs,later,demo])
        self.assertEqual(mock["input"], 10)
        self.assertAlmostEqual(real["cache_ratio"], 100/110)
        self.assertIsNone(real["account"]["weekly"]["delta_pp"])
        self.assertIsNone(real["agents"])
        with self.assertRaises(ValueError):
            usage.sample("codex", "bad", 1, input=0, cached=1)
        with self.assertRaises(ValueError):
            usage.record(self.root, [obs,dict(obs, input=300)])
        self.assertFalse(usage.samples(self.root))


if __name__ == "__main__":
    unittest.main()
