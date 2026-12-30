"""Offline protocol tests. No credentials or CLI sessions."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windyharness import broker, dashboard, duet, jobs, sandbox


def opinion(text="An earlier print is possible"):
    return dict(hypothesis="clock readings are quantized", finding=text,
                assumptions=["monotone clocks"], evidence=[["meter.csv", 2, 3]],
                failures=["2"], open=["calibration?"], experiments=["repeat at boundary"])


def report(text="Independent conclusion"):
    return dict(op="report", report=opinion(text))


def probe(**action):
    return dict(op="inspect", memo="check the boundary", actions=[action])


class Client:
    transport = "replay"

    def __init__(self, *answers):
        self.answers = iter(answers)
        self.prompts = []

    def call(self, prompt):
        self.prompts.append(prompt)
        answer = next(self.answers)
        if isinstance(answer, BaseException):
            raise answer
        response = json.dumps(answer) if not isinstance(answer, str) else answer
        return response, dict(model=duet.MODEL, transport="replay", strict=True, total=100)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.src = self.root / "share"
        self.src.mkdir()
        self.csv = self.src / "meter.csv"
        self.csv.write_text("seq,ms\n1,10\n2,19\n")
        self.plan = dict(goal="Audit a fictional meter", mode="research", revision="v1",
                         files=["meter.csv"], classification="synthetic")
        self.key = duet.create(self.root, self.plan)["task"]
        self.run = self.enterContext(duet.task(self.root, self.key))

    def ready(self):
        self.run.seal(opinion("PRIVATE-LOCAL-INITIAL"))
        return self.run.preview()["request"]

    def respond(self, *answers):
        client = Client(*answers)
        self.run.send(client, self.run.preview(full=True)["scope_ticket"], scoped=True)
        return client

    def test_independent_exchange_then_challenge(self):
        with self.assertRaises(ValueError):
            self.run.exchange()
        with self.assertRaises(ValueError):
            self.run.preview()
        self.ready()
        client = self.respond(probe(op="search", text="ms"),
                              probe(op="read", file="meter.csv", first=2, last=3),
                              probe(op="calc", file="meter.csv", select="ms>10", value="ms-10"),
                              report())
        self.assertEqual(len(client.prompts), 4)
        self.assertTrue(all(p.startswith(broker.PREFIX) and "PRIVATE-LOCAL" not in p for p in client.prompts))
        self.assertNotIn("2,19", client.prompts[0])
        self.assertIn("2,19", client.prompts[2])
        self.assertIn('"total":9.0', client.prompts[3])
        self.assertEqual(self.run.phase, "ready_to_exchange")
        self.assertEqual(self.run.exchange()["neon"][0], opinion("Independent conclusion"))
        with self.assertRaises(ValueError):
            self.run.seal(opinion())
        for n in range(2):
            q = dict(dispute="resolution", excerpt="approved portion", test=f"vary {n}", new_evidence=f"phase {n}")
            self.run.challenge(q)
            preview = self.run.preview(full=True)
            self.assertNotIn("scope_ticket", preview)
            self.assertNotIn("PRIVATE-LOCAL", preview["prompt"])
            self.assertIn("approved portion", preview["prompt"])
            self.run.send(Client(report(f"revised finding {n}")), preview["request"])
            self.assertEqual(self.run.phase, "joint_review")
            with self.assertRaises(ValueError):
                self.run.challenge(q)
        self.assertEqual(len(self.run.exchange()["neon"]), 3)
        decision = dict(method="derivation", finding="bounded", evidence=[], unresolved=["repeat"])
        with self.assertRaises(ValueError):
            self.run.decide(decision)
        (self.root / "proof.md").write_text("19 - 10 = 9 ms")
        self.run.decide(dict(decision, evidence=["proof.md"]))
        self.assertEqual(self.run.audit()["pending"], 1)
        (self.root / "proof.md").write_text("different proof")
        self.assertEqual(self.run.audit()["changed"], ["proof.md"])
        view = dashboard.snapshot(self.root)
        self.assertEqual(view["tasks"][0]["receipts"], 6)
        for text in ("PRIVATE-LOCAL", "meter.csv", "approved portion", "proof.md"):
            self.assertNotIn(text, str(view))

    def test_share_is_explicit_and_frozen(self):
        self.ready()
        self.csv.write_text("seq,ms\n1,10\n2,20\n")
        with self.assertRaises(ValueError):
            self.run.preview()
        self.assertNotEqual(duet.create(self.root, self.plan)["task"], self.key)
        self.csv.unlink()
        secret = self.root / "elsewhere.txt"
        secret.write_text("hidden")
        for name in ("../elsewhere", str(secret), ".env", "private/a.txt", "data.bin", "answers/r.md"):
            with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                duet.create(self.root, dict(self.plan, files=[name]))
        with self.subTest("file symlink"):
            self.link(self.csv, secret)
            with self.assertRaises(ValueError):
                duet.create(self.root, self.plan)
            self.csv.unlink()
        os.link(secret, self.csv)
        with self.assertRaises(ValueError):
            duet.create(self.root, self.plan)
        self.csv.unlink()
        self.csv.write_text("password" + "=fictional")
        with self.assertRaises(ValueError):
            duet.create(self.root, self.plan)
        self.csv.unlink()
        with self.subTest("directory symlink"):
            self.link(self.src / "link", self.root)
            with self.assertRaises((OSError, ValueError)):
                broker.snapshot(self.root, ["link/elsewhere.txt"])

    def link(self, path, target):
        try:
            path.symlink_to(target, target_is_directory=target.is_dir())
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self.skipTest("Windows account cannot create symlinks")

    def test_local_evidence_is_not_shared(self):
        proof = self.root / "local-proof.txt"
        proof.write_text("private proof")
        local = dict(opinion("not shared"), evidence=[["local-proof.txt",1,1]])
        self.run.seal(local)
        preview = str(self.run.preview(full=True))
        self.assertNotIn("local-proof", preview)
        self.assertNotIn("not shared", preview)
        self.assertNotIn("not shared", str(self.run.brief()))
        self.respond(report())
        self.run.exchange()
        proof.unlink()
        self.assertEqual(self.run.audit()["changed"],["local-proof.txt"])
        with self.assertRaises(ValueError):
            self.run.decide(dict(method="experiment",finding="ok",unresolved=[],evidence=["share/meter.csv"]))

    def test_public_inputs_are_per_request(self):
        key = duet.create(self.root,dict(self.plan,classification="public"))["task"]
        with duet.task(self.root,key) as run:
            run.seal(opinion())
            preview = run.preview(full=True)
            self.assertNotIn("scope_ticket", preview)
            with self.assertRaises(ValueError):
                run.send(Client(report()),preview["request"],scoped=True)

    def test_process_exit_inside_transport(self):
        key = duet.create(self.root,dict(self.plan,revision="crash"))["task"]
        with duet.task(self.root,key) as run:
            run.seal(opinion())
        program = """
from pathlib import Path
import os,sys
sys.path.insert(0,sys.argv[1])
from windyharness.duet import task
class Fake:
    transport = 'replay'
    def call(self,prompt):
        os._exit(17)
with task(Path.cwd(),sys.argv[2]) as run:
    run.send(Fake(),run.preview()['request'])
"""
        child = subprocess.run([sys.executable,"-IB","-c",program,str(Path(__file__).resolve().parents[1]),key],
                               cwd=self.root,timeout=8)
        self.assertEqual(child.returncode,17)
        with duet.task(self.root,key) as restored:
            self.assertEqual(restored.phase,"delivery_unknown")
            with self.assertRaises(ValueError):
                restored.resume()
            with self.assertRaises(ValueError):
                restored.preview()

    def test_reject_extra_probe_fields(self):
        self.ready()
        self.respond(probe(op="search", text="ms", unused=42))
        self.assertEqual(self.run.phase,"unverified")

    def test_concurrent_first_start(self):
        fresh = self.root / "project"
        fresh.mkdir()
        barrier = threading.Barrier(3)
        spec = dict(self.plan, mode="blind", files=[])
        def create(_):
            barrier.wait(timeout=5)
            return duet.create(fresh,spec)
        with concurrent.futures.ThreadPoolExecutor(3) as executor:
            runs = list(executor.map(create, range(3)))
        self.assertEqual(len({r["task"] for r in runs}),1)
        self.assertEqual(sum(r["reused"] for r in runs),2)

    def test_reuse_and_versioning(self):
        self.assertTrue(duet.create(self.root, self.plan)["reused"])
        self.assertNotEqual(duet.create(self.root, dict(self.plan, revision="new"))["task"], self.key)
        with self.assertRaises(ValueError):
            duet.create(self.root, dict(self.plan, step_limit=12))
        with self.assertRaises(ValueError):
            duet.create(self.root, dict(self.plan, mode="blind"))

    def test_no_approval_no_transport(self):
        ticket = self.ready()
        client = Client(report())
        for value in (None, "wrong"):
            with self.assertRaises(ValueError):
                self.run.send(client, value)
        with self.assertRaises(ValueError):
            self.run.send(client, ticket, scoped=True)
        client.transport = "agy"
        with self.assertRaises(ValueError):
            self.run.send(client, ticket)
        self.assertEqual(client.prompts, [])
        self.assertEqual(self.run.steps, 0)

    def test_timeout_cannot_resend(self):
        ticket = self.ready()
        client = Client(TimeoutError())
        self.run.send(client, ticket)
        restored = duet.Run(self.root, self.run.folder)
        self.assertEqual(restored.phase, "uncertain")
        with self.assertRaises(ValueError):
            restored.resume()
        with self.assertRaises(ValueError):
            restored.send(client, ticket)
        self.assertEqual(len(client.prompts), 1)
        with self.assertRaises(ValueError):
            restored.decide(dict(method="unresolved", evidence=[], finding="wait", unresolved=[]))

    def test_interrupt_before_receipt(self):
        ticket = self.ready()
        with self.assertRaises(KeyboardInterrupt):
            self.run.send(Client(KeyboardInterrupt()), ticket)
        restored = duet.Run(self.root, self.run.folder)
        self.assertEqual(restored.phase, "delivery_unknown")
        with self.assertRaises(ValueError):
            restored.resume()
        with self.assertRaises(ValueError):
            restored.preview()

    def test_recover_only_durable_receipt(self):
        ticket = self.ready()
        client = Client(report())
        with patch.object(self.run, "_accept", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run.send(client, ticket)
        restored = duet.Run(self.root, self.run.folder)
        restored.resume()
        self.assertEqual(restored.phase, "ready_to_exchange")
        self.assertEqual(len(client.prompts), 1)
        with self.assertRaises(ValueError):
            restored.resume()
        path = next((self.run.folder / "receipts").glob("*.json"))
        path.write_text("{}")
        with self.assertRaises((ValueError, KeyError)):
            restored.audit()

    def test_quota_preflight_invalidates_approval(self):
        ticket = self.ready()
        client = Client(duet.NotSent("quota"), report())
        self.run.send(client, ticket)
        self.assertTrue(self.run.status()["pending_local"])
        self.assertEqual(self.run.last["reason"], "quota")
        self.run.resume()
        with self.assertRaises(ValueError):
            self.run.send(client, ticket)
        self.run.send(client, self.run.preview()["request"])
        self.assertEqual(self.run.phase, "ready_to_exchange")

    def test_malformed_or_wrong_model(self):
        self.ready()
        self.respond('{"op":"report","op":"report"}')
        self.assertEqual(self.run.phase, "unverified")
        key = duet.create(self.root, dict(self.plan, revision="v2"))["task"]
        with duet.task(self.root, key) as run:
            run.seal(opinion())
            client = Client()
            client.call = lambda _: (json.dumps(report()), {"model": "unrequested"})
            run.send(client, run.preview()["request"])
            self.assertEqual(run.phase, "unverified")

    def test_no_repeated_probe(self):
        self.ready()
        action = probe(op="search", text="ms")
        client = self.respond(action, action, report())
        self.assertEqual(len(client.prompts), 2)
        self.assertEqual(self.run.phase, "stalled")

    def test_bound_and_invalid_evidence(self):
        key = duet.create(self.root, dict(self.plan, revision="short", step_limit=1))["task"]
        with duet.task(self.root, key) as run:
            run.seal(opinion())
            run.send(Client(probe(op="search", text="x")), run.preview()["request"])
            self.assertEqual(run.phase, "budget_stop")
            with self.assertRaises(ValueError):
                run.preview()
        self.ready()
        wrong = report()
        wrong["report"]["evidence"] = [["meter.csv", 2, 99]]
        self.respond(wrong)
        self.assertEqual(self.run.phase, "unverified")

    def test_commit_and_audit_tamper(self):
        self.ready()
        entry = self.run.folder / self.run.last["path"]
        entry.write_text("{}")
        with self.assertRaises(ValueError):
            duet.Run(self.root, self.run.folder)

    def test_separate_program_approval(self):
        self.ready()
        self.respond(dict(op="python", source="print(2)", memo="check"))
        self.assertEqual(self.run.phase, "proposal")
        with patch.object(sandbox, "run", return_value={"ok": True, "stdout": "2"}) as run:
            with self.assertRaises(ValueError):
                self.run.compute("wrong")
            run.assert_not_called()
            self.run.compute(self.run.proposal()["ticket"])
            run.assert_called_once()
        self.assertIn("stdout", self.run.preview()["prompt"])

    def test_blind_and_solo(self):
        for mode in ("blind", "solo"):
            key = duet.create(self.root, dict(self.plan, mode=mode, files=[]))["task"]
            with duet.task(self.root, key) as run:
                run.seal(dict(opinion(), evidence=[]))
                if mode == "solo":
                    self.assertEqual(run.phase, "local_review")
                    with self.assertRaises(ValueError):
                        run.preview()
                else:
                    self.assertNotIn("meter.csv", run.preview()["prompt"])
                    run.send(Client(probe(op="search", text="ms")), run.preview()["request"])
                    self.assertEqual(run.phase, "unverified")

    def test_lock_blocks_concurrent_entry(self):
        with self.assertRaises(ValueError):
            with duet.task(self.root, self.key):
                self.fail("second owner")

    def test_experiment_claim_and_failure_retention(self):
        spec = dict(goal="count", method="sum", revision="v1", role="candidate", inputs=["share/meter.csv"])
        gate = threading.Barrier(3)
        def attempt(n):
            gate.wait(timeout=5)
            return jobs.claim(self.root, str(n), spec)
        with concurrent.futures.ThreadPoolExecutor(3) as executor:
            results = list(executor.map(attempt, range(3)))
        first, = (r for r in results if r["state"] == "claimed")
        self.assertEqual(len({r["key"] for r in results}), 1)
        path = self.root / "data.txt"
        path.write_text("failed on row 2")
        with self.assertRaises(ValueError):
            jobs.finish(self.root, first["key"], "other", ["data.txt"])
        jobs.finish(self.root, first["key"], first["owner"], ["data.txt"], failed=True)
        self.assertEqual(jobs.claim(self.root, "next", spec)["state"], "failed")
        path.write_text("revised")
        self.assertEqual(jobs.claim(self.root, "next", spec)["state"], "stale")
        independent = jobs.claim(self.root, "next", dict(spec, role="independent"))
        self.assertEqual(independent["state"], "claimed")
        self.csv.write_text("changed")
        with self.assertRaises(ValueError):
            jobs.finish(self.root, independent["key"], "next", ["data.txt"])


class Tools(unittest.TestCase):
    def test_language(self):
        data = "id,x,y\nA,1,3\nB,4,0\nC,-1,0"
        result = broker.calculate(data, ",", 'id != "A" and 0 <= x <= 8', 'abs(x-y)')
        self.assertEqual(result["max"], (4, 3))
        for code in ("__import__('os')", "x.real", "a[x]", "x ** 30", "float(x)", "1e300 * x"):
            with self.assertRaises(ValueError):
                broker.calculate(data, ",", "True", code)
        with self.assertRaises(ValueError):
            broker.execute({"a.csv": data}, dict(op="read", file="../other", first=1, last=4))

    def test_no_host_paths_in_result(self):
        output = broker.investigate({}, [{"op":"read", "file":"forbidden", "first":1,"last":10}])[0]
        self.assertIn("error", output["result"])


if __name__ == "__main__":
    unittest.main()
