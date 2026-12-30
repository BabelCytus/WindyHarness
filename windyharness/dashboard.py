"""面板与开机接续共用本地摘要。不给浏览器任务正文、文件路径、原始会话或审批票据。"""
from collections import Counter
import os
import re

from . import context, usage
from .duet import Run
from .store import Journal, digest, existing, require, writer_active


def _action(run, busy):
    if busy:
        return "wait"
    if run.log.items("uncertain"):
        return "verify_delivery"
    if not run.compatible:
        return "original_version"
    if run.phase == "delivery_unknown":
        receipt = run.folder/"receipts"/(run.last["request"]+".json")
        return "check_receipt" if receipt.is_file() else "verify_delivery"
    return {"await_codex":"seal", "local_review":"verify", "preview":"review_consent",
            "ready_to_exchange":"exchange", "exchanged":"verify", "joint_review":"verify",
            "proposal":"inspect_code", "blocked":"local_fallback", "held":"resume_local",
            "uncertain":"verify_delivery", "closed":"audit"}.get(run.phase,"investigate_locally")


def _task(run, busy):
    status = run.status()
    steps = run.log.items("attempt")
    return dict(task=run.key, phase=run.phase, round=run.round, busy=busy, action=_action(run,busy),
                mode=run.plan["mode"], calls=run.steps, transport=run.plan["transport"],
                remaining=status["remaining"], blocked=status["blocked"], receipts=len(status["receipts"]),
                unverified=len(run.log.items("unverified")), unresolved=run.last.get("pending"),
                bytes=sum(e["sent_bytes"] for e in steps))


def _usage(run):
    for event in run.log.events:
        if "receipt" in event:
            receipt = event["receipt"]
            quotas = {k: [(1-v)*100, None] for k,v in receipt.get("quota_before",{}).items()}
            yield usage.sample("neon", event["request"], event["at"]/1e9,
                               session=receipt.get("conversation") or run.key, total=receipt.get("total"), quotas=quotas,
                               kind="observed" if run.plan["transport"]=="agy" else "simulated")


def overview(project, *, counters=None):
    """只读核对账本索引，按项隔离破损状态。原件是否改变另由 audit 或 recall 检查。"""
    tasks, jobs, issues = [], [], []
    checkpoints = Counter(count=0,open=0,failures=0,running=0)
    summary = dict(tasks=tasks, jobs=jobs, issues=issues, checkpoints=checkpoints)
    base = existing(project)
    if base is None:
        return summary
    for area in ("runs","memory","experiments"):
        folder = base/area
        if not os.path.lexists(folder):
            continue
        if folder.resolve()!=folder or not folder.is_dir():
            issues.append(dict(area=area,reason="unavailable"))
            continue
        for path in sorted(folder.iterdir()):
            try:
                require(path.resolve()==path and path.is_dir() and (path/"audit").is_dir()
                        and (path/"head").is_file(),"账本不完整")
                if area!="memory":
                    require(re.fullmatch("[0-9a-f]{64}",path.name),"任务标识无效")
                if area=="runs":
                    run = Run(project,path)
                    run.check_receipts()
                    entry = _task(run,writer_active(path))
                    if counters is not None:
                        counters.extend(list(_usage(run)))
                    tasks.append(entry)
                    continue
                journal = Journal(path)
                if area=="experiments":
                    jobs.append(dict(key=path.name,state=journal.events[-1]["kind"]))
                else:
                    latest = journal.body(journal.events[-1])
                    sizes = {k:len(latest[k]) for k in ("open","failures","running")}
                    checkpoints.update(count=len(journal.events),**sizes)
            except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,OverflowError):
                issues.append(dict(area=area,ref=digest(path.name.encode())[:12],reason="check_journal"))
    return summary


def snapshot(project, weights=None, idle=None, *, source="receipts"):
    # 同一回执可以另从导入账本出现，两个来源的会话身份也可能不同。禁止直接合并。
    require(source in ("none", "project", "receipts"), "请选择一个计量来源")
    rows = usage.samples(project) if source == "project" else []
    info = overview(project, counters=rows if source == "receipts" else None)
    work, checkpoints = info["tasks"], info["checkpoints"]
    for entry in work:
        entry["task"] = entry["task"][:10]
    active = sum(job["state"]=="claimed" for job in info["jobs"])
    observations = usage.summarize(rows,weights,idle)
    reads = context.stats(project)
    advice = []
    if info["issues"]:
        advice.append("check_journal")
    if active or checkpoints["running"] or any(t["busy"] or t["action"] in (
            "check_receipt","verify_delivery") for t in work):
        advice.append("retain_session")
    if any(r["cold_hints"] for r in observations):
        advice.append("check_prefix")
    if reads["hits"]:
        advice.append("reuse_refs")
    if any(r["phase"]=="blocked" for r in work):
        advice.append("continue_local")
    if checkpoints["failures"] or checkpoints["open"]:
        advice.append("review_exceptions")
    return dict(schema="wh-observe-1",source=source,observations=observations,advice=advice,
                tasks=work,reads=reads,checkpoints=dict(checkpoints),claimed=active,issues=len(info["issues"]))
