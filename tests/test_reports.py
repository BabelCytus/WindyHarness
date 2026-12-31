"""本地报告的日期归属、按需明细、失效证据和格式一致性。"""
from datetime import date,timedelta
from pathlib import Path
import json
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from windyharness import comparison, context, demo, duet, jobs, printout, reports, workspace
from windyharness.store import digest, encode, existing


class Reports(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(tmp).resolve()
        self.key = demo.create(self.root,"plots")["task"]
        self.project = self.root/"plots"

    def cli(self,*args,code=0):
        proc = subprocess.run([sys.executable,"-IB",ROOT/"wh.py","report",*args],cwd=self.project,
                              capture_output=True,encoding="utf-8",timeout=20)
        self.assertEqual(proc.returncode,code,proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else None

    def test_sources_and_formats_same_result(self):
        source = self.project/"usage.json"
        data = reports.collect(self.project,samples=source)
        self.assertEqual(data["metrics"],workspace.snapshot(self.project,samples=source)["metrics"])
        self.assertEqual(data["snapshot"],digest(encode({k:v for k,v in data.items() if k!="snapshot"})))
        for s in (reports.html(data),reports.markdown(data)):
            for v in ("350","30.00%","210","2/2",data["snapshot"],"真实周额度相对降幅","未知","模拟"):
                self.assertIn(v,s)
            for v in (self.key,str(self.root),"garden.csv","ivy","usage.json"):
                self.assertNotIn(v,s)
        self.assertIsNone(data["real_drop_fraction"])
        self.assertRaises(ValueError,reports.collect,self.project,receipts=True,samples=source)

    def test_local_only_and_escaped(self):
        bad = "</dd><script>window.x=1</script> ![image](https://example.invalid)"
        workspace.note(self.project,self.key,dict(demo.NOTE,title=bad))
        quiet = self.cli("--json")
        self.assertFalse(quiet["metrics"])
        self.assertNotIn("window.x",str(quiet))
        out = reports.collect(self.project,details=True)
        self.assertNotIn("<script>",reports.html(out))
        self.assertIn("default-src 'none'",reports.html(out))
        self.assertNotIn("![image]",reports.markdown(out))
        self.assertIn("garden.csv",reports.html(out))
        self.assertIn("window.x",reports.html(out))

    def test_project_file_names_and_protection(self):
        path = Path(self.cli("--format","html","--out","日报.html")["saved"])
        self.assertEqual(path.parent,existing(self.project)/"reports")
        old = path.read_bytes()
        self.cli("--format","html","--out",path.name,code=2)
        self.assertEqual(path.read_bytes(),old)
        for name in ("../m.md","AUX.md","records.txt","x.json","a/b.md"):
            self.cli("--out",name,code=2)
        self.assertEqual([path],list(path.parent.iterdir()))
        result = self.cli("--format","json","--task",self.key[:10])
        file = Path(result["saved"])
        self.assertEqual(digest(file.read_bytes()),result["sha256"])
        self.assertEqual(json.loads(file.read_bytes())["snapshot"],result["snapshot"])

    def test_include_registered_inputs_and_outputs_and_flag_stale_job(self):
        job = jobs.claim(self.project, "verifier", dict(goal="check",method="count",
                         inputs=["garden.csv"],revision="v2",role="tester"))["key"]
        jobs.finish(self.project,job,"verifier",["check.json"])
        key = duet.create(self.project,dict(mode="solo",goal="check",revision="v2",
                          classification="synthetic"))["task"]
        with duet.task(self.project,key) as run:
            run.seal(dict(assumptions=["synthetic garden"],evidence=[["plan.json",1,1]],hypothesis="check",
                          finding="review",experiments=[],failures=[],open=[]))
            run.decide(dict(method="experiment",finding="ok",evidence=["plan.json"],
                            jobs=[job],unresolved=[]))
        row, = reports.collect(self.project,task=key,details=True)["tasks"]
        self.assertEqual(set(row["evidence"]),{"garden.csv","plan.json","check.json"})
        self.assertEqual(row["references"],len(row["evidence"]))
        (self.project/"check.json").write_text("updated",encoding="utf-8")
        data = reports.collect(self.project,task=key,details=True)
        self.assertIn("复核",data["tasks"][0]["next"])
        self.assertIn("原件有变",reports.markdown(data))
        self.assertIn("check.json",reports.markdown(data))
        self.assertNotIn("check.json",str(reports.collect(self.project,task=key)))

    def test_format_and_stdout_are_distinct(self):
        for fmt in ("pdf","md","html","json"):
            self.cli("--format",fmt,"--json",code=2)
        self.assertFalse((existing(self.project)/"reports").exists())

    def test_report_current_vs_historical(self):
        day = (date.today()-timedelta(days=2)).isoformat()
        earlier = reports.collect(self.project,day=day)
        self.assertFalse(earlier["tasks"])
        self.assertFalse(any(earlier["activities"].values()))
        (self.project/"garden.csv").write_text("changed")
        current = self.cli("--json","--details","--day","today",code=3)
        self.assertEqual(current["tasks"][0]["health"],"stale")
        self.assertEqual(current["current_jobs"]["stale"],1)
        self.assertEqual(current["tasks"][0]["changed"],["garden.csv"])
        self.assertEqual(current["activities"]["closed"],1)
        self.assertRaises(ValueError,reports.period,"20261219")
        self.assertRaises(ValueError,reports.period,"2019-02-29")

    def test_midnight_inclusive_next_midnight_excluded(self):
        day="2026-06-01"
        _,(a,b) = reports.period(day)
        rows = [dict(provider="codex",event=i+1,kind="simulated",at=at,input=2**i)
                for i,at in enumerate([a-1,a,b-.5,b])]
        source = self.root/"fake.json"
        source.write_bytes(encode(rows))
        data = reports.collect(self.project,day=day,samples=source)
        self.assertEqual(data["metrics"][0]["input"],6)

    def test_window_intersection(self):
        class Run:
            class log:
                events=[{"at":int(1e9)}]
            phase="closed"
            last=dict(at=int(12e9))
        run = Run()
        header = dict(type="session_meta",payload={"id":"sample"})
        records = [header]+[dict(type="event_msg",timestamp=k,payload=dict(
            type="token_count",info=dict(total_token_usage=dict(input_tokens=v))))
            for k,v in ((1,10),(2,13),(5,15),(8,22),(9,44),(12,45))]
        path=self.root/"events.jsonl"
        path.write_bytes(b"".join(encode(r)+b"\n" for r in records))
        self.assertEqual(workspace.window(run,path,(2,8))[0]["input"],5)
        self.assertEqual(workspace.window(run,path,(8,15))[0]["input"],30)
        self.assertFalse(workspace.window(run,path,(13,17)))
        self.assertRaises(ValueError,reports.collect,self.project,codex=path)

    def test_daily_replay_and_missing_token(self):
        result = demo.replay(self.root,dict(folder="plots",task=self.key,finding="line four"))
        data = reports.collect(self.project,day="today",task=result["task"],receipts=True)
        totals = data["activities"]
        self.assertEqual((totals["external_attempts"],totals["replay_attempts"]),(0,2))
        self.assertEqual((totals["tools"],totals["receipt"],totals["report"]),(1,2,1))
        self.assertEqual(data["metrics"][0]["kind"],"simulated")
        self.assertIsNone(data["metrics"][0]["total"])
        self.assertEqual(len(data["tasks"]),1)
        self.assertEqual(data["tasks"][0]["parents"],[self.key[:12]])

    def test_negative_efficiency_and_pending_pairs(self):
        for _ in range(2):
            context.view(self.project,"test","garden.csv",first=1,last=1)
        data = reports.collect(self.project,compare=self.project/"plan.json")
        self.assertEqual(data["comparison"]["state"],"pending")
        self.assertIsNone(data["real_drop_fraction"])
        self.assertLess(data["reads"]["payload_difference"],0)
        self.assertEqual(data["reads"]["hits"],1)
        # 演示创建时已做一次整列统计，以下两次读同一行才计一次复用。
        self.assertEqual(data["reads"]["reads"],3)
        self.assertEqual(data["reads"]["reuse_ratio"],1/3)
        with patch("pathlib.Path.cwd",return_value=self.root):
            sample = comparison.example("test")
        result = reports.collect(self.project,compare=sample)
        self.assertIsNone(result["real_drop_fraction"])
        self.assertIn("仅演练",reports.markdown(result))

    def test_optional_pdf(self):
        data = reports.collect(self.project)
        with patch.dict(sys.modules,{"reportlab":None,"reportlab.lib.colors":None}):
            self.assertRaisesRegex(ValueError,"html",printout.render,data)
        try:
            import reportlab
        except ImportError:
            return
        self.assertTrue(printout.render(data).startswith(b"%PDF-"))
