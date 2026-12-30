"""Quality, denominator and leakage checks for the public synthetic example."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windyharness import benchmark, parcel


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = benchmark.benchmark()

    def test_quality_and_scope(self):
        runs, scores = self.run_data["runs"], self.run_data["scores"]
        self.assertEqual(len(set(json.dumps(r["manifest"]) for r in runs.values())), 1)
        for group, s in scores.items():
            self.assertEqual(s["found"], 4)
            for name in ("false_positive","false_release","missing","untraced"):
                self.assertEqual(s[name], 0)
            if group in "cd":
                self.assertGreater(s["investigations"], 0)
                self.assertLess(len(runs[group]["reports"]["codex"]["failures"]), 4)
            else:
                self.assertEqual(s["investigations"], 0)
            if group != "a":
                self.assertLess(s["repeated"], scores["a"]["repeated"])
        self.assertLess(scores["b"]["bytes"], scores["a"]["bytes"])
        self.assertEqual(scores["d"]["challenge"], 1)
        self.assertEqual(scores["d"]["recalc"], 1)

    def test_score_reacts_to_forged_findings(self):
        result = deepcopy(self.run_data["runs"]["d"])
        result["findings"][0] = 2
        result["reports"]["neon"][0]["assumptions"] = []
        score = benchmark.grade(result, self.run_data["inputs"])
        self.assertEqual((score["found"], score["false_positive"], score["false_release"]), (3,1,1))
        self.assertEqual(score["untraced"], 1)
        self.assertEqual(score["missing"], 2)

    def test_reordered_fixture_and_grade_boundary(self):
        files = parcel.fixture()
        lines = files["scans.csv"].splitlines()
        files["scans.csv"] = "\n".join([lines[0]] + list(reversed(lines[1:]))) + "\n"
        with patch.object(parcel,"fixture",return_value=files):
            fresh = benchmark.benchmark()
        self.assertNotEqual(fresh["runs"]["d"]["findings"], self.run_data["runs"]["d"]["findings"])
        self.assertEqual(fresh["scores"]["d"]["found"], 4)
        checked = []
        original = benchmark.run_group
        def replay(*args):
            with patch.object(benchmark,"oracle",side_effect=AssertionError("early answer lookup")):
                result = original(*args)
                checked.append(result["group"])
                return result
        with patch.object(benchmark,"run_group",side_effect=replay):
            benchmark.benchmark()
        self.assertEqual(checked, list("abcd"))
