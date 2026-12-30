"""Reboot, file indexing and receipt accounting with local-only fixtures."""
from contextlib import contextmanager
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from windyharness import broker, context, dashboard, duet
from windyharness.store import store


def initial():
    return dict(hypothesis="local-unshared-assessment",finding="first", assumptions=["seconds"],
                failures=[], evidence=[], open=["confirm"], experiments=[])


class Wire:
    transport = "replay"

    def __init__(self, text, **metadata):
        self.text = text
        self.meta = dict(transport=self.transport,model=duet.MODEL,strict=True,total=190)
        self.meta.update(metadata)
        self.calls = 0

    def call(self, prompt):
        self.calls += 1
        return self.text, self.meta


class Project(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.plan = dict(mode="blind",goal="Independent clock check",revision="a",classification="synthetic")

    def create(self, revision="a"):
        key = duet.create(self.root,dict(self.plan,revision=revision))["task"]
        with duet.task(self.root,key) as run:
            run.seal(initial())
        return key

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable,"-IB",BASE/"wh.py",*args],cwd=self.root,
                                encoding="utf-8",capture_output=True,timeout=12)
        self.assertEqual(result.returncode==0,ok,result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def test_hold_across_processes(self):
        key = self.create()
        before = self.cli("preview",key)["request"]
        self.assertEqual(self.cli("hold",key)["phase"],"held")
        self.cli("preview",key,ok=False)
        item, = self.cli("overview")["tasks"]
        self.assertEqual((item["task"],item["phase"]),(key,"held"))
        self.cli("resume",key)
        self.assertNotEqual(before,self.cli("preview",key)["request"])
        with duet.task(self.root,key) as run:
            wire = Wire("unreachable")
            with self.assertRaises(ValueError):
                run.send(wire,before)
            self.assertEqual(wire.calls,0)

    def test_overview_no_history_leaks_and_no_new_store(self):
        self.assertEqual(self.cli("overview")["tasks"],[])
        self.assertFalse((self.root/"private").exists())
        key = self.create()
        bad = self.create("b")
        (store(self.root)/"runs"/bad/"head").write_text("corrupt")
        out = self.cli("overview",ok=False)
        self.assertEqual(len(out["issues"]),1)
        self.assertEqual(out["tasks"][0]["task"],key)
        self.assertNotIn("local-unshared",json.dumps(out))
        self.assertNotIn(str(self.root),json.dumps(out))
        self.assertNotIn("Independent clock",json.dumps(out))

    def test_writer_not_misreported_as_restart(self):
        key = self.create()
        with duet.task(self.root,key) as run:
            run.log.add("attempt",round=0,request="1"*64,sent_bytes=20)
            row, = self.cli("overview")["tasks"]
            self.assertTrue(row["busy"])
            self.assertEqual(row["action"],"wait")
        item, = self.cli("overview")["tasks"]
        self.assertEqual(item["action"],"verify_delivery")
        self.assertFalse(item["busy"])

    def test_one_task_can_use_two_ephemeral_sessions(self):
        key = self.create()
        report = json.dumps(dict(op="report", report=dict(initial(), hypothesis="independent")))
        with duet.task(self.root, key) as run:
            run.send(Wire(report, conversation="hidden_first"), run.preview()["request"])
            run.exchange()
            run.challenge(dict(dispute="domain", excerpt="part", test="try zero", new_evidence="zero is valid"))
            run.send(Wire(report, conversation="hidden_second"), run.preview()["request"])
        snapshot = dashboard.snapshot(self.root)
        group, = snapshot["observations"]
        self.assertEqual((len(snapshot["tasks"]), group["sessions"], group["total"]), (1, 2, 380))
        self.assertNotIn("hidden_", json.dumps(snapshot))

    def test_closed_unknown_still_requires_delivery_check(self):
        key = self.create()
        with duet.task(self.root, key) as run:
            wire = Wire("unused")
            with patch.object(wire, "call", side_effect=TimeoutError):
                run.send(wire, run.preview()["request"])
            run.decide(dict(method="unresolved", finding="local only", evidence=[], unresolved=["delivery"]))
        snapshot = dashboard.snapshot(self.root)
        item, = snapshot["tasks"]
        self.assertEqual((item["phase"], item["action"]), ("closed", "verify_delivery"))
        self.assertIn("retain_session", snapshot["advice"])
        self.assertEqual(snapshot["observations"], [])

    def test_bad_answer_still_costs_tokens(self):
        key = self.create()
        with duet.task(self.root,key) as run:
            run.send(Wire("unstructured"),run.preview()["request"])
            self.assertEqual(run.phase,"unverified")
            with self.assertRaises(ValueError):
                run.exchange()
            for _ in range(2):
                report, = dashboard.snapshot(self.root)["observations"]
                self.assertEqual((report["kind"],report["total"]),("simulated",190))
            path, = (run.folder/"receipts").glob("*.json")
            payload = json.loads(path.read_bytes())
            payload["response"] += " changed"
            path.write_text(json.dumps(payload))
            with self.assertRaises(ValueError):
                run.audit()

    def test_bad_identity_or_value_not_counted(self):
        for i, extras in enumerate([dict(model="other"),dict(strict=False),dict(total=-1),
                                    dict(quota_before={"weekly":2.0})]):
            key = self.create("item"+str(i))
            with duet.task(self.root,key) as run:
                run.send(Wire("unstructured",**extras),run.preview()["request"])
                self.assertEqual(run.phase,"unverified")
            self.assertEqual(dashboard.snapshot(self.root)["observations"],[])


class Precision(unittest.TestCase):
    def test_integer_neighbors(self):
        base = 10**18
        rows = ["n\n"]+[str(base+i)+"\n" for i in (-1,0,1)]
        result = context.summarize(rows,"n",threshold=base)
        self.assertEqual(result["counts"]["at"],1)
        self.assertEqual((result["min"],result["max"]),(base-1,base+1))
        self.assertAlmostEqual(result["std"],(2/3)**.5)

    def test_integer_cutoff_and_threshold_cli(self):
        for base in (2**53, -(2**53), 10**18 + 17):
            rows = ["timestamp\n",*(str(base+i)+"\n" for i in [-1,0,1])]
            result = context.summarize(rows,"timestamp",threshold=context.reading(str(base)))
            self.assertEqual(result["counts"],dict(rows=3,finite=3,below=1,at=1,above=1))
            self.assertAlmostEqual(result["std"],(2/3)**.5)
            self.assertEqual(result["mean"],base)
        pair = context.summarize(rows[:3],"timestamp")
        self.assertEqual(pair["mean_offset"],.5)
        self.assertEqual(pair["mean_origin"],base-1)

    def test_integer_sum_and_labels(self):
        self.assertEqual(broker.calculate("n\n1000000000000000000\n1\n",",","True","n")["total"],10**18+1)
        data="source,value\n007,5\n7,6\n"
        self.assertEqual(broker.calculate(data,",",'source == "007"',"value")["first_lines"],[2])
        self.assertEqual(broker.calculate(data,",","source == 7","value")["first_lines"],[3])


class FileIndex(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root/"audit.log"
        self.rows = [f"{i} {i%17} " + "量"*48 for i in range(1200)]
        self.source.write_bytes("\r\n".join(self.rows).encode())
        self.raw = self.source.read_bytes()

    def test_exact_sparse_windows(self):
        first = context.view(self.root,"one","audit.log",terms=["量"])
        for a,b in ((1,1),(124,132),(750,755),(1199,1207)):
            part = context.view(self.root,"one","audit.log",first=a,last=b)
            self.assertEqual(part["sha256"],sha256(self.raw).hexdigest())
            self.assertEqual(part["content"],"\n".join(self.rows[a-1:b]))
            self.assertFalse(part["unchanged"])
            self.assertTrue(context.view(self.root,"one","audit.log",first=a,last=b)["unchanged"])
        self.assertEqual(first["content"]["lines"],len(self.rows))
        self.assertIn("content",context.view(self.root,"two","audit.log",first=1,last=1))
        with self.assertRaises(ValueError):
            context.view(self.root,"one","audit.log",first=1201,last=1205)
        self.assertEqual(context.stats(self.root)["hits"],4)

    def test_first_read_hash_then_changed_source_and_force(self):
        v = context.view(self.root,"one","audit.log",first=2,last=2)
        self.assertEqual(v["sha256"],sha256(self.raw).hexdigest())
        new = b"new row\n"+self.raw
        self.source.write_bytes(new)
        later = context.view(self.root,"one","audit.log",first=2,last=2)
        self.assertEqual(later["content"],self.rows[0])
        self.assertEqual(later["previous"],v["sha256"])
        self.assertEqual(context.view(self.root,"one","audit.log",first=467,last=467)["content"],self.rows[465])
        self.assertIn("content",context.view(self.root,"one","audit.log",first=2,last=2,force=True))

    def test_tampered_offset_index_not_trusted(self):
        context.view(self.root,"one","audit.log",terms=["量"])
        index, = (store(self.root)/"views/one/offsets").glob("*.json")
        original = index.read_bytes()
        damaged = json.loads(original)
        damaged["offsets"][1] = 2
        index.write_text(json.dumps(damaged))
        part = context.view(self.root,"one","audit.log",first=130,last=130)
        self.assertEqual(part["content"],self.rows[129])
        self.assertEqual(index.read_bytes(),original)
        index.unlink()
        try:
            index.symlink_to(self.source)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self.skipTest("Windows account cannot create symlinks")
        with self.assertRaises((ValueError,OSError)):
            context.view(self.root,"one","audit.log",first=720,last=722)
        self.assertEqual(self.source.read_bytes(),self.raw)
