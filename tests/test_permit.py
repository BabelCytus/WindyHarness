"""隔离目录和内存客户端。不加载模型、不查账户、不访问网络。"""
from io import BytesIO
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from windyharness import bridge, cli, duet, permit, recovery, workspace
from windyharness.store import Journal, digest, encode, existing

READ = dict(op="read", file="rows.csv", first=1,last=3)


def probe(*actions):
    return dict(op="inspect", memo="check extremes", actions=list(actions))


def opinion(text):
    return dict(hypothesis="All values at most eight",assumptions=["inclusive"],
                evidence=[["rows.csv",1,3]],finding=text,failures=[],open=[],experiments=[])


def report(text="line three"):
    return dict(op="report",report=opinion(text))


class Double:
    transport = "agy"

    def __init__(self):
        self.prompts = []
        self.answer = None

    def call(self,prompt):
        self.prompts.append(prompt)
        if isinstance(self.answer, BaseException):
            raise self.answer
        if callable(self.answer):
            self.answer = self.answer()
        return encode(self.answer).decode(), dict(transport="agy",model=duet.MODEL,strict=True,total=12)


class Gate(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root/"share/rows.csv"
        self.data.parent.mkdir()
        self.data.write_bytes(b"lot,n\na,8\nb,11\n")
        self.key = self.build()
        self.fake = Double()
        self.enterContext(patch.object(bridge,"client",return_value=self.fake))
        self.base = existing(self.root)

    def build(self, revision="v1", goal="Test fictional stock", classification="synthetic"):
        spec = dict(goal=goal,revision=revision, classification=classification, files=["rows.csv"])
        plan = bridge.plan(spec,"engineering",external=True)["plan"]
        key = duet.create(self.root, plan)["task"]
        with duet.task(self.root,key) as run:
            run.seal(opinion("never share my local hypothesis"))
        return key

    def grant(self, key=None, **opts):
        with duet.task(self.root,key or self.key) as run:
            view = permit.authorize(run,**opts)
            self.assertNotIn("never share",str(view))
            self.assertIn("b,11",str(view))
            permit.authorize(run,view["approval"],**opts)
        return view

    def send(self, response, key=None, **opts):
        self.fake.answer = response
        with duet.task(self.root,key or self.key) as run:
            return permit.send(run,None,**opts)

    def test_prebook_and_verified_report(self):
        def answer():
            self.assertEqual(Journal(self.base/"permissions").events[-1]["kind"],"reserve")
            self.assertEqual(Journal(self.base/"runs"/self.key).events[-1]["kind"],"attempt")
            return probe(READ)
        self.grant(limit=3)
        self.assertEqual(self.send(answer)["phase"],"preview")
        self.assertEqual(len(self.fake.prompts),1)
        self.assertEqual(self.send(probe(dict(op="calc",file="rows.csv",select="n >= 8",value="n")))["phase"],"preview")
        self.assertIn("b,11",self.fake.prompts[-1])
        status = self.send(report())
        self.assertEqual((status["phase"],len(status["receipts"])),("ready_to_exchange",3))
        self.assertRaises(ValueError, self.send, report())
        self.assertEqual(len(self.fake.prompts),3)
        self.assertEqual(permit.status(self.root)["used"],3)
        data = workspace.snapshot(self.root,receipts=True)
        self.assertEqual((data["tasks"][0]["reports"], data["metrics"][0]["total"]),(1,36))

    def test_stop_on_first_report_and_separate_challenge(self):
        self.grant(limit=4)
        self.send(report())
        self.assertRaises(ValueError,self.send,report())
        with duet.task(self.root,self.key) as run:
            run.exchange()
            run.challenge(dict(dispute="third",excerpt="row",test="independent count",new_evidence="new row"))
        self.assertRaises(ValueError,self.send,report())
        self.assertRaises(ValueError,self.grant,limit=2)
        self.grant()
        self.assertEqual(self.send(report("supplement"))["phase"],"joint_review")
        self.assertEqual(workspace.snapshot(self.root)["tasks"][0]["reports"],1)

    def test_single_permission_no_human_text_inference(self):
        self.assertRaises(ValueError,self.send,report())
        self.grant()
        self.send(dict(probe(READ),memo="I approve ten more calls"))
        self.assertRaises(ValueError,self.send,report())
        self.assertEqual(len(self.fake.prompts),1)
        self.grant()
        self.send(report())
        self.assertEqual(len(self.fake.prompts),2)

    def test_grant_drift_and_pause(self):
        view = self.grant(limit=2)
        with duet.task(self.root,self.key) as run:
            self.assertRaises(ValueError,permit.authorize,run,view["approval"],limit=2)
            self.assertRaises(ValueError,permit.authorize,run,view["approval"],limit=3)
            self.assertRaises(ValueError,run.send,self.fake,run.preview()["request"])
        self.assertEqual(permit.change(self.root,"pause",None)["state"],"paused")
        self.assertRaises(ValueError,self.send,report())
        self.assertEqual(permit.change(self.root,"resume",None)["state"],"enabled")
        permit.change(self.root,"pause",self.key)
        permit.change(self.root,"revoke",None)
        self.assertRaises(ValueError,permit.change,self.root,"resume",None)
        self.assertRaises(ValueError,self.send,report())
        self.assertFalse(self.fake.prompts)

    def test_project_pause_and_independent_hold(self):
        other = self.build("v3","New subject")
        self.grant()
        permit.change(self.root,"pause",self.key)
        permit.change(self.root,"pause",None)
        self.assertRaises(ValueError,self.grant,other)
        permit.change(self.root,"resume",None)
        self.assertRaises(ValueError,self.send,report())
        self.assertRaises(ValueError,self.grant)
        permit.change(self.root,"resume",self.key)
        self.send(report())

    def test_invalid_prebooking_is_rejected(self):
        self.grant()
        with duet.task(self.root,self.key) as run:
            self.assertRaises(ValueError,run.send,self.fake,run.preview()["request"],permit="unknown")
            self.assertFalse(self.fake.prompts)

    def test_changed_input_or_project(self):
        self.grant()
        copy = self.root/"elsewhere"
        shutil.copytree(self.root,copy,ignore=shutil.ignore_patterns("elsewhere"))
        with duet.task(copy,self.key) as run:
            self.assertRaises(ValueError,permit.send,run,None)
        with patch.object(bridge,"identity",return_value="changed"):
            self.assertRaises(ValueError,self.send,report())
        self.data.write_text("changed")
        self.assertRaises(ValueError,self.send,report())
        self.assertFalse(self.fake.prompts)

    def test_forbid_replay_and_unverified_program(self):
        self.grant(limit=3)
        status = self.send(dict(op="python",memo="try this",source="print(42)"))
        self.assertEqual(status["phase"],"proposal")
        self.assertRaises(ValueError,self.send,report())
        with duet.task(self.root,self.key) as run:
            self.assertRaises(ValueError,recovery.recover,run)
        self.assertEqual(len(self.fake.prompts),1)

    def test_restart_uncertain_stops_cross_task(self):
        other = self.build("v2","Other stock")
        self.grant(limit=2)
        self.grant(other)
        self.assertEqual(self.send(TimeoutError())["phase"], "uncertain")
        self.assertRaises(ValueError,self.send,report())
        self.assertRaises(ValueError,self.send,report(),other)
        self.assertEqual(len(self.fake.prompts),1)
        self.assertEqual(permit.status(self.root)["state"],"check")

    def test_crash_before_or_after_attempt(self):
        self.grant()
        with patch.object(duet.Run,"send",side_effect=KeyboardInterrupt):
            self.assertRaises(KeyboardInterrupt,self.send,report())
        self.assertRaisesRegex(ValueError,"预留",self.send,report())
        self.assertFalse(self.fake.prompts)

    def test_interrupt_after_attempt(self):
        self.grant(limit=2)
        self.assertRaises(KeyboardInterrupt,self.send,KeyboardInterrupt())
        self.assertRaises(ValueError,self.send,report())
        with duet.task(self.root,self.key) as run:
            self.assertRaises(ValueError,run.resume)
        self.assertEqual((permit.status(self.root)["used"],len(self.fake.prompts)),(1,1))

    def test_budget_survives_alternate_task_and_revoke(self):
        other = self.build("v2","Other stock")
        self.grant(limit=2,day_limit=2)
        self.send(probe(READ))
        self.send(report())
        permit.change(self.root,"revoke",None)
        self.assertRaises(ValueError,self.grant,other)
        with patch.object(time,"time_ns",return_value=time.time_ns()+permit.DAY+permit.HOUR):
            self.grant(other)
            self.assertEqual(permit.status(self.root)["used"],0)
            self.send(report(),other)
        self.assertEqual(len(self.fake.prompts),3)

    def test_same_task_cannot_relabel_and_resend(self):
        self.grant()
        self.send(report())
        k=self.build("v2")
        self.assertRaisesRegex(ValueError,"同题",self.grant,k)
        self.assertEqual(len(self.fake.prompts),1)

    def test_project_grant_timeout_and_clock_backwards(self):
        self.grant()
        now = time.time_ns()
        for t in (now-permit.HOUR,now+permit.HOUR):
            with patch.object(time,"time_ns",return_value=t):
                self.assertRaises(ValueError,self.send,report())
        self.assertFalse(self.fake.prompts)

    def test_checked_archive(self):
        key = self.build("v3",classification="public")
        archive = self.root/"kit.zip"
        with ZipFile(archive,"x") as z:
            z.writestr("WindyHarness-0.2.1/examples/a.csv",b"title\n"+self.data.read_bytes())
        origins = {"rows.csv": dict(path="examples/a.csv",first=2,last=4)}
        self.assertRaises(ValueError,self.grant,key,archive=archive,origins=origins)
        with patch.object(bridge,"PUBLISHED",{"0.2.1":digest(archive.read_bytes())}):
            self.grant(key,archive=archive,origins=origins)
            origins["rows.csv"]["last"]=3
            self.assertRaises(ValueError,self.send,report(),key,archive=archive,origins=origins)
            origins["rows.csv"]["last"]=4
            self.send(report(),key,archive=archive,origins=origins)
        self.assertEqual(len(self.fake.prompts),1)

    def test_recover_same_reads_once(self):
        self.grant(limit=4)
        self.send(probe(READ))
        self.assertEqual(self.send(probe(READ))["phase"],"stalled")
        with duet.task(self.root,self.key) as run:
            result = recovery.recover(run)
            self.assertEqual((result["sent"],result["accepted"]),(0,1))
            self.assertEqual(len(run.audit()["receipts"]),2)
        self.assertRaises(ValueError,self.send,report())
        self.grant()
        self.send(probe(READ))
        with duet.task(self.root,self.key) as run:
            self.assertRaises(ValueError,recovery.recover,run)

    def test_recover_first_five_only(self):
        def calc(i):
            return dict(op="calc",file="rows.csv",select=f"n > {i}",value="n")
        self.grant(limit=3)
        self.assertEqual(self.send(probe(*[calc(i) for i in range(6)]))["phase"],"unverified")
        with duet.task(self.root,self.key) as run:
            result = recovery.recover(run)
            self.assertEqual((result["accepted"],result["declined"]["index"]),(5,6))
            self.assertEqual(len(run.audit()["receipts"]),1)
        self.assertRaises(ValueError,self.send,report())
        self.grant()
        self.send(report())
        self.assertEqual(permit.status(self.root)["used"],2)

    def test_disallow_forged_bridge(self):
        adapter = self.root/"dispatch.py"
        adapter.write_text("raise RuntimeError()")
        self.assertRaises(ValueError,bridge.check,adapter)
        with patch.object(sys,"platform","darwin"):
            self.assertRaises(ValueError,bridge.check,adapter)
