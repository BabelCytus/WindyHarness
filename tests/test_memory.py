"""按夜花园种子库存的原件、独立计算与多级引用做判别。仅写测试目录。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from windyharness import context, doctor, duet, jobs, memory, workspace
from windyharness.store import existing


class Ledger(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        for name in ("f","g","b","c","e"):
            (self.root/name).write_bytes(b"2\n")
        self.note = dict(hypothesis="Check the inventory",criteria="At most three seed packets.",
                         evidence=["f"],failures=["former count four"],open=[],running=[],
                         resume="Confirm the second lot.",scope="seed packets",invalidate="new count")

    def start(self, name):
        key = duet.create(self.root,dict(mode="solo",goal=f"Check seed lot {name[0]}",
                         revision=name,classification="synthetic"))["task"]
        with duet.task(self.root,key) as run:
            run.seal(dict(hypothesis="count",assumptions=["units"],finding="local-only",
                          evidence=[],failures=[],open=[],experiments=[]))
        return key

    def decide(self, key, src, parents=(), **options):
        decision = dict(method="experiment",finding="Pass",evidence=[src],unresolved=[])
        if parents:
            decision["depends_on"] = list(parents)
        with duet.task(self.root,key) as run:
            run.decide(dict(decision,**options))
        return key

    def task(self, name, *args, **kwargs):
        return self.decide(self.start(name), *args, **kwargs)

    def direct(self, key):
        return duet.Run(self.root,existing(self.root)/"runs"/key)

    def chain(self):
        a = self.task("A1","f")
        b = self.task("B1","b",[a])
        d = self.task("D1","g")
        c = self.task("C1","c",[b,d])
        return a,b,c,d

    def state(self, *keys):
        db = memory.Index(self.root)
        return [db.nodes[k]["health"] for k in keys]

    def test_revision_does_not_substitute_and_reversion(self):
        a,b,c,d = self.chain()
        self.assertEqual(self.state(a,b,c,d), ["current"]*4)
        (self.root/"f").write_bytes(b"3\n")
        self.assertEqual(self.state(a,b,c,d),["stale","upstream","upstream","current"])
        self.assertEqual(self.direct(c).audit()["blocked_by"],[b])
        self.assertEqual(self.direct(c).phase,"closed")
        self.assertIn("证据",doctor.diagnose(self.root,deep=True)["issues"])
        db = memory.Index(self.root)
        result = db.impact(file="f")
        self.assertEqual(set(result["issues"]),{a,b,c})
        self.assertEqual(set(r["task"] for r in db.impact(b[:12])["tasks"]),{b,c})
        self.assertEqual(memory.handoff(db,c)["selected"]["blocked_by"],[b])
        card = next(t for t in workspace.snapshot(self.root,deep=True)["tasks"] if t["id"] == c[:12])
        self.assertEqual(card["blocked"],[b[:12]])
        a2 = self.task("A2","f")
        self.assertEqual(self.state(a2,a,b,c,d),["current","stale","upstream","upstream","current"])
        self.assertEqual(set(self.direct(b).last["parents"]),{a})
        self.assertRaises(ValueError,self.task,"E1","e",[b])
        (self.root/"f").write_bytes(b"2\n")
        self.assertEqual(self.state(a,b,c,d,a2),["current"]*4+["stale"])
        (self.root/"g").write_bytes(b"4\n")
        self.assertEqual(self.state(a,b,c,d),["current","current","upstream","stale"])
        (self.root/"g").unlink()
        self.assertEqual(self.state(a,b,c,d),["current","current","upstream","stale"])

    def test_missing_upstream_record(self):
        a,b,c,d = self.chain()
        target = existing(self.root)/"runs"/a
        target.rename(self.root/"elsewhere")
        self.assertEqual(self.state(b,c,d),["missing","upstream","current"])
        self.assertEqual(self.direct(c).audit()["check"],"needs_review")

    def test_cycle_and_pinned_revision(self):
        def item(*parents):
            return dict(head="old",parents=dict.fromkeys(parents,"old"),direct="current")
        nodes = dict(A=item("B"),B=item("A"),C=item("B"),D=item(),E=item("D"))
        nodes["D"]["head"]="new"
        memory.classify(nodes)
        self.assertEqual([v["health"] for v in nodes.values()],["cycle","cycle","upstream","current","version"])
        deep = {str(i):item(str(i+1)) for i in range(1500)}
        deep["1500"]=item()
        memory.classify(deep)
        self.assertEqual(deep["0"]["health"],"current")

    def test_reject_unavailable_self_duplicate_or_partial(self):
        k = self.start("A1")
        active = self.start("X1")
        already = self.task("B1","b")
        open_task = self.task("C1","c",method="unresolved",unresolved=["sampling"])
        for parents in ([k],[active],[already,already],[already[:12]],["4"*64],[open_task]):
            self.assertRaises(ValueError,self.decide,k,"f",parents)
        self.assertEqual(self.direct(k).phase,"local_review")
        self.assertRaises(ValueError,self.decide,k,"f",claim=dict(topic="ok"))
        self.decide(k,"f",[already])

    def test_conflict_only_on_shared_scope(self):
        claim = dict(topic="  每区  8 lx ",scope="garden",position="supports")
        opposite = dict(topic="每区 ８ LX",scope="GARDEN",position="refutes")
        a = self.task("A1","f",claim=claim)
        c = self.task("C1","c",[a])
        d = self.task("D1","g",claim=dict(opposite,scope="hall"))
        self.assertEqual(self.state(a,c,d),["current"]*3)
        b = self.task("B1","b",claim=opposite)
        self.assertEqual(self.state(a,b,c,d),["conflict","conflict","upstream","current"])
        self.assertEqual(self.direct(a).audit()["conflicts"],[b])
        self.assertEqual(memory.Index(self.root).search(["每区","lx"])["matches"],3)
        self.assertRaises(ValueError,self.task,"E1","e",[a])

    def test_pinned_job_and_failure(self):
        spec = dict(goal="count",method="tally",role="verifier",revision="v1",inputs=["f"])
        job = jobs.claim(self.root,"lot",spec)["key"]
        k = self.start("A1")
        self.assertRaises(ValueError,self.decide,k,"b",jobs=[job])
        jobs.finish(self.root,job,"lot",["e"])
        self.decide(k,"b",jobs=[job])
        c = self.task("C1","c",[k])
        (self.root/"f").write_bytes(b"9\n")
        self.assertEqual(self.state(k,c),["stale","upstream"])
        self.assertEqual(self.direct(k).audit()["changed"],["f"])
        self.assertEqual(set(memory.Index(self.root).impact(file="f")["issues"]),{k,c})
        bad = jobs.claim(self.root,"lot",dict(spec,revision="v2"))["key"]
        jobs.finish(self.root,bad,"lot",["e"],failed=True)
        self.assertRaises(ValueError,self.task,"E1","e",jobs=[bad])

    def test_search_checkpoints_without_exposing_sealed_answer(self):
        a = self.start("A1")
        self.assertEqual(memory.Index(self.root).search(["local-only"])["matches"],0)
        head = context.checkpoint(self.root,a,self.note)
        context.checkpoint(self.root,a,dict(self.note,failures=[],resume="new evidence",evidence=["g"]))
        db = memory.Index(self.root)
        self.assertFalse(db.search(["former"])["items"])
        old, = db.search(["former"],history=True)["items"]
        self.assertTrue(old["historical"])
        self.assertEqual(old["checkpoint"],head)
        self.assertEqual(memory.handoff(db)["selected"]["resume"],"new evidence")
        self.task("C1","c")
        self.assertIsNone(memory.handoff(memory.Index(self.root))["selected"])
        (self.root/"g").write_bytes(b"9\n")
        self.assertEqual(self.state(a),["stale"])

    def test_missing_task_and_independent_checkpoint(self):
        context.checkpoint(self.root,"localReview",self.note)
        context.checkpoint(self.root,"a"*64,self.note)
        self.assertEqual(self.state("localReview","a"*64),["detached","missing"])
        self.assertEqual(memory.Index(self.root).search(["inventory"])["matches"],2)

    def test_fresh_project_queries_are_read_only(self):
        db = memory.Index(self.root)
        self.assertFalse(db.search()["items"])
        self.assertFalse(db.impact()["tasks"])
        self.assertIsNone(memory.handoff(db)["selected"])
        self.assertFalse((self.root/"private").exists())

    def test_one_read_per_source_per_build(self):
        self.task("A1","f")
        self.task("A2","f")
        with patch.object(context,"sha_file",wraps=context.sha_file) as reads:
            db = memory.Index(self.root)
            db.impact(file="f")
            db.search()
        self.assertEqual(reads.call_count,1)
