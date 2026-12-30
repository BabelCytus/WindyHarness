"""用自创的夜花园照度记录演示 solo。只在新目录中建立本地证据和检查点。"""
import csv
from pathlib import Path

from . import context, dashboard, duet, jobs, usage
from .store import atomic, encode, relative, require

LIGHTS = b"""plot,lux
fern,6
moss,8
ivy,11
reed,5
"""
# 虚构展览约定。8 lx 这一行用于区分 < 与 <=。
LIMIT = 8


def simulated_usage():
    return [dict(provider="codex", kind="simulated", session="garden", event=i, at=1000+i,
                    input=a, cached=b, output=c, total=a+c, quotas={"5h": [i, 20000]})
               for i, (a, b, c) in enumerate([(120, 0, 30), (180, 90, 20)], 1)]


def create(project, name):
    relative(name)
    require(len(Path(name).parts) == 1, "请选择当前目录中的新文件夹名 / Use a new folder name")
    root = project / name
    try:
        root.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError("目录已存在，请换一个名称 / Choose a new demo folder") from None

    def write(filename, data):
        atomic(root / filename, encode(data) + b"\n", new=True)

    plan = dict(goal="Test whether every night garden plot measures at most 8 lx.",
                revision="v1", classification="synthetic", mode="solo")
    write("plan.json", plan)
    atomic(root / "garden.csv", LIGHTS, new=True)
    key = duet.create(root, plan)["task"]
    initial = dict(hypothesis=plan["goal"], finding="Check the upper tail against the design limit.",
                   assumptions=["Four synthetic plots, inclusive limit, lux"],
                   evidence=[["garden.csv", 1, 5]], failures=[], open=["All plots compliant?"],
                   experiments=["Compare a column summary and a separate row scan."])
    write("initial.json", initial)
    with duet.task(root, key) as run:
        run.seal(initial)

    job = jobs.claim(root, "reader", dict(goal=plan["goal"], method="count and enumerate",
                                         revision="v1", role="verifier", inputs=["garden.csv", "plan.json"]))
    counts = context.view(root, "reader", "garden.csv", field="lux", threshold=LIMIT)["content"]["counts"]
    with (root / "garden.csv").open(encoding="utf-8", newline="") as stream:
        failures = [dict(line=n, plot=row["plot"], lux=int(row["lux"]))
                    for n, row in enumerate(csv.DictReader(stream), 2) if int(row["lux"]) > LIMIT]
    require(counts["above"] == len(failures) == 1 and counts["at"] == 1, "演示复核不一致")
    write("check.json", dict(limit_lux=LIMIT, counts=counts, failures=failures))
    jobs.finish(root, job["key"], "reader", ["check.json"])
    evidence = ["plan.json", "initial.json", "garden.csv", "check.json"]
    bad, = failures
    finding = f"Line {bad['line']} · {bad['plot']} · {bad['lux']} lx > {LIMIT} lx"
    decision = dict(method="experiment", finding=finding, evidence=evidence, unresolved=[])
    write("decision.json", decision)
    with duet.task(root, key) as run:
        run.decide(decision)
        audit = run.audit()
    require(not audit["changed"], "演示证据已变化")
    context.checkpoint(root, key, dict(hypothesis=plan["goal"], criteria="Every lux value <= 8",
                                      evidence=evidence, failures=[finding], open=[], running=[],
                                      resume="Compare the ivy and moss rows before revising the design.",
                                      scope="This synthetic garden only", invalidate="New readings or limit"))
    samples = simulated_usage()
    write("usage.json", samples)
    usage.record(root, [usage.sample(**row) for row in samples])
    write("panel.json", dashboard.snapshot(root, source="project"))
    return dict(task=key, phase=audit["phase"], check=audit["check"], calls=audit["calls"],
                folder=name, finding=finding, usage="simulated", next="watch --samples usage.json")
