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
NOTE = dict(title="夜花园 · 四块样地的照度核验", finding="第 4 行的常春藤区为 11 lx，超出上限 3 lx。苔藓区恰好 8 lx，符合要求。",
            next="调整常春藤区照明后保存新一轮读数，保留原始记录。",
            milestones={"上限":"8 lx","合格":"3 / 4","超标":"1 块"})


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


def replay(project, result):
    """让新用户看到一条调查回执和一份独立报告的区别，两个响应均来自本地样本。"""
    from . import bridge, workspace
    from .cli import Replay
    from .store import load

    root = project / result["folder"]
    spec = dict(goal="Review an inclusive 8 lx threshold in a fictional garden.",
                revision="v1", classification="synthetic", files=["plots.csv"])
    atomic(root / "share/plots.csv", LIGHTS, new=True)
    key = duet.create(root, bridge.plan(spec,"engineering")["plan"])["task"]
    initial = load(root/"initial.json")
    request = dict(op="inspect",memo="Compare the rows at and above the limit.",
                   actions=[dict(op="table",file="plots.csv",field="lux",threshold=8)])
    response = dict(op="report", report=dict(initial, evidence=[["plots.csv",3,4]],
                    finding="Line 3 equals the limit. Line 4 is the only violation.",
                    failures=["ivy"],open=[]))
    with duet.task(root,key) as run:
        run.seal(initial)
        for i, item in enumerate((request,response),1):
            path = root/f"reply-{i}.json"
            atomic(path,encode(item),new=True)
            run.send(Replay(path),run.preview()["request"])
        exchanged = run.exchange()
        result_row, = load(root/"check.json")["failures"]
        require(result_row["line"] == exchanged["neon"][0]["evidence"][0][2] and
                result_row["lux"] > LIMIT, "独立检查与原件不一致")
        run.decide(dict(method="experiment",finding=result["finding"],unresolved=[],
                        depends_on=[result["task"]], evidence=["garden.csv","share/plots.csv","check.json"]))
        require(not run.audit()["changed"], "演示回执或原件不一致")
    workspace.note(root,result["task"],NOTE)
    workspace.note(root,key,dict(NOTE,title="夜花园 · 双席回放",
                   next="比较两条回执和原始行号。回放不调用模型。"))
    context.checkpoint(root,key,dict(hypothesis=spec["goal"],criteria="Lux <= 8",
                       evidence=["garden.csv","share/plots.csv","check.json"],
                       failures=[result["finding"]],open=[],running=[],
                       resume="Read the saved audit. This is a replay.",
                       scope="Synthetic only",invalidate="Updated table or rule"))
    atomic(root/"panel.json",encode(dashboard.snapshot(root,source="receipts"))+b"\n")
    return dict(result, task=key, original=result["task"], replay_calls=2, model_calls=0, reports=1,
                next="board --details --receipts --open")
