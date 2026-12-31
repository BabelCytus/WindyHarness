"""虚构工作台。检查阶段、读数覆盖、手工标注边界和前台停止路径。"""
from pathlib import Path
import io
import json
import sys
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from windyharness import board, demo, duet, workspace
from windyharness.store import atomic, encode, existing


class Workbench(unittest.TestCase):
    def setUp(self):
        parent = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.key = demo.create(parent, "plots")["task"]
        self.root = parent/"plots"
        self.page = existing(self.root)/"workbench/index.html"

    def cli(self, *args):
        return [sys.executable, "-IB", str(ROOT/"wh.py"), *args]

    def sample(self, **opts):
        return workspace.snapshot(self.root, **opts)

    def test_private_default(self):
        workspace.note(self.root, self.key, dict(demo.NOTE, title="SECRET </script><p>"))
        data = self.sample()
        self.assertFalse(data["metrics"])
        doc = board.render(data).decode()
        for private in ("SECRET",self.key,"garden.csv","ivy",str(self.root),"usage.json"):
            self.assertNotIn(private,doc)
        self.assertIn("connect-src 'none'",doc)
        marked = self.sample(details=True,samples=self.root/"usage.json")
        self.assertEqual(marked["metrics"][0]["total"],350)
        doc = board.render(marked).decode()
        self.assertNotIn("SECRET </script>",doc)
        self.assertEqual(doc.count("</script>"),2)
        self.assertIn("SECRET",doc)
        self.assertEqual(marked["tasks"][0]["failures"],1)
        self.assertRaises(ValueError, self.sample, samples=self.root/"usage.json",receipts=True)

    def test_deep_review_warns_even_when_another_task_is_selected(self):
        demo.replay(self.root.parent,dict(folder="plots",task=self.key,finding="local"))
        other = duet.create(self.root,dict(mode="solo",goal="other",revision="v1",
                                          classification="synthetic"))["task"]
        self.assertFalse(self.sample(deep=True)["issues"])
        (self.root/"plan.json").write_text("changed",encoding="utf-8")
        self.assertFalse(self.sample()["issues"])  # 普通快照不检查原件。
        data = self.sample(task=other,deep=True)
        self.assertEqual(data["review"],dict(tasks=2,jobs=1))
        self.assertTrue(data["issues"])
        self.assertEqual(data["focus"],other[:12])
        affected = [t for t in data["tasks"] if t["health"] in ("stale","upstream")]
        self.assertEqual(len(affected),2)
        for card in affected:
            self.assertIn("复核",card["action"])
        status = subprocess.run(self.cli("board","--deep"),cwd=self.root,capture_output=True,timeout=10)
        self.assertEqual(status.returncode,3,status.stderr)
        self.assertTrue(self.page.is_file())

    def test_time_slice_and_revision(self):
        path = self.root/"events.jsonl"
        def write(observations):
            lines = [dict(type="session_meta",payload={"id":"private"})]
            for at, count in observations:
                lines.append(dict(type="event_msg",timestamp=at,payload=dict(type="token_count",
                    info=dict(total_token_usage=dict(input_tokens=count,cached_input_tokens=0)),
                    rate_limits=dict(limit_id="codex",primary=dict(window_minutes=300,
                                      resets_at=8 if at<8 else 120,used_percent=10)))))
            path.write_text("".join(json.dumps(r)+"\n" for r in lines),encoding="utf-8")
        self.assertRaises(ValueError,self.sample,codex=path)
        run = duet.Run(self.root,existing(self.root)/"runs"/self.key)
        run.log.events[0]["at"] = 2_000_000_000
        run.last["at"] = 8_000_000_000
        for obs,expected in [
            ([(1,20),(3,31),(5,40),(8,55),(10,75)],35),
            ([(0,5),(1,20),(3,31),(5,40),(8,55),(10,500)],35),
            ([(1,20),(2,25),(3,31),(5,40),(8,55),(10,75)],30)]:
            write(obs)
            group, = workspace.window(run,path)
            self.assertEqual(group["input"],expected)
            self.assertIsNone(group["account"]["5h"]["delta_pp"])
        write([(1,5),(3,7),(5,20),(8,0)])
        self.assertRaises(ValueError,workspace.window,run,path)
        write([(4,5),(5,8)])
        self.assertIsNone(workspace.window(run,path)[0]["input"])

    def test_no_cross_task_note(self):
        workspace.note(self.root,self.key,demo.NOTE)
        key = duet.create(self.root,dict(mode="solo",goal="independent",revision="v2",
                                         classification="synthetic"))["task"]
        data = self.sample(task=key[:10],details=True)
        self.assertEqual(data["focus"],key[:12])
        self.assertIsNone(next(t for t in data["tasks"] if t["id"]==key[:12])["note"])
        self.assertRaises(ValueError,self.sample,task="../test")
        self.assertRaises(ValueError,workspace.note,self.root,self.key,dict(demo.NOTE, title="hello\nhi"))

    def test_start_stop_and_no_retarget(self):
        proc = subprocess.Popen(self.cli("board","--watch","--interval","0.5"),cwd=self.root,
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for _ in range(150):
                if self.page.exists() or proc.poll() is not None:
                    break
                time.sleep(.04)
            self.assertIn(b'"interval":500.0',self.page.read_bytes())
            result = subprocess.run(self.cli("board"),cwd=self.root,capture_output=True,timeout=12)
            self.assertEqual(result.returncode,2)
            stop = subprocess.check_output(self.cli("board","--stop"),cwd=self.root,timeout=12)
            self.assertEqual(json.loads(stop)["stop"],"requested")
            stdout,err=proc.communicate(timeout=10)
            self.assertEqual(proc.returncode,0,err)
            self.assertIn(b'"interval":0',self.page.read_bytes())
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.communicate(timeout=10)

    def test_refresh_and_missing_source(self):
        source = self.root / "usage.json"
        proc = subprocess.Popen(self.cli("board","--watch","--interval","0.5","--samples","usage.json"),
                                cwd=self.root, stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        def wait_for(value):
            for _ in range(160):
                if self.page.exists() and value in self.page.read_bytes():
                    return
                if proc.poll() is not None:
                    break
                time.sleep(.04)
            self.fail("未收到预期帧")
        try:
            wait_for(b'"total":350')
            atomic(source, encode(demo.simulated_usage()[:1]))
            wait_for(b'"total":150')
            source.unlink()
            _,err = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode,3,err)
            self.assertIn(b'"interval":0',self.page.read_bytes())
            self.assertIn(b'"error":true',self.page.read_bytes())
            self.assertIn(b'"total":150',self.page.read_bytes())
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.communicate(timeout=10)

    def test_creates_one_demo(self):
        from windyharness import cli
        # Windows 重定向可能从旧代码页开始。用正式入口核对中文输出和重复建目录的错误。
        def redirected():
            return self.enterContext(io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))

        page = self.root / "sample/private/pstack/windy-v1/workbench/index.html"
        with (patch("webbrowser.open") as show, patch("pathlib.Path.cwd", return_value=self.root),
              patch("sys.argv", ["wh.py", "demo", "sample", "--board"]), patch("os.umask"),
              patch("sys.stdout", redirected()) as out, patch("sys.stderr", redirected()) as err):
            self.assertEqual(cli.main(), 0)
            out.flush()
            self.assertIn("夜花园", out.buffer.getvalue().decode("utf-8"))
            self.assertTrue(page.is_file())
            self.assertEqual(cli.main(), 2)
            err.flush()
            self.assertIn("目录已存在", err.buffer.getvalue().decode("utf-8"))
            show.assert_called_once_with(page.as_uri())
        self.assertEqual(self.sample()["tasks"][0]["reports"],0)
