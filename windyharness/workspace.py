"""从旧版任务链提取各题的独立摘要。只在用户指定时加入短评或单个会话的用量。"""
import math
import re
from datetime import datetime
from pathlib import Path

from . import RELEASE, context, dashboard, usage, watch
from .duet import Run
from .store import Journal, existing, locked, nonempty, require, store


def choose(rows, key):
    require(isinstance(key, str) and re.fullmatch("[a-f0-9]{8,64}", key), "请提供至少 8 位的任务编号")
    matches = [row["task"] for row in rows if row["task"].startswith(key)]
    require(len(matches) == 1, "任务不存在或编号不唯一，请用 overview 核对")
    return matches[0]


def resolve(project, key):
    return choose(dashboard.overview(project)["tasks"], key)


def clock(at):
    return datetime.fromtimestamp(at).astimezone().isoformat(timespec="seconds")


def note(project, key, text):
    """只写用户明确提供的短评。HTML 默认不显示短评。"""
    key = resolve(project, key)
    require(isinstance(text, dict) and set(text) == {"title", "finding", "next", "milestones"},
            "短评需要 title、finding、next、milestones 四项")
    parts = text["milestones"]
    require(isinstance(parts, dict) and len(parts) <= 6, "分项最多 6 个")
    for s in (text["title"], text["finding"], text["next"], *parts, *parts.values()):
        require(nonempty(s) and len(s) <= 180 and s.isprintable(), "文字请用 180 字以内的单行")
    folder = store(project) / "notes" / key
    with locked(folder):
        journal = Journal(folder)
        if not journal.events or journal.body(journal.events[-1]) != text:
            journal.add("note", area="local", data=text)
    return dict(task=key, note=journal.head)


def latest(base, category, key):
    folder = base / category / key
    if not folder.exists():
        return None
    require((folder / "head").is_file() and (folder / "audit").is_dir(), "记录不完整")
    return Journal(folder)


def turns(run):
    """保留一次请求一行。只读查询、未采信回执、质询均不作为独立报告。"""
    labels = {"tools": "只读调查", "report": "独立报告", "proposal": "提案待审",
              "unverified": "格式待核", "stalled": "查询暂停", "blocked": "预检未通过",
              "uncertain": "交付待核"}
    rows = []
    for e in run.log.events:
        kind = e["kind"]
        if kind == "attempt":
            rows.append(dict(at=clock(e["at"]/1e9), state="预检或待核", tokens=None, report=False))
        elif kind in labels and rows:
            report = kind == "report" and e["round"] == 0
            label = "质询答复" if kind == "report" and not report else labels[kind]
            if "recovery" in e:
                label = "只读结果已复核"
            rows[-1].update(state=label, report=report)
            if "receipt" in e:
                rows[-1]["tokens"] = e["receipt"].get("total")
    return rows


def window(run, path, period=None):
    """按事件终点统计 (建立时刻, 裁定时刻]。窗口内其他工作仍计入会话增量。"""
    start = run.log.events[0]["at"] / 1e9
    end = run.last["at"] / 1e9 if run.phase == "closed" else None
    if period:
        # 自然日为 [零点, 次日零点)，任务仍使用 (建立, 裁定]。
        start = max(start, math.nextafter(period[0],-math.inf))
        stop = math.nextafter(period[1],-math.inf)
        end = min(end,stop) if end is not None else stop
        if start >= end:
            return []
    delta = usage.codex(usage.complete_rows(path), since=start, until=end)
    return usage.summarize(delta)


def task_card(base, row, *, details=False, receipts=False):
    key = row["task"]
    run = Run(base.parents[2], base / "runs" / key)
    run.check_receipts()
    require(row["phase"] == run.phase and row["calls"] == run.steps, "写入中，请稍后刷新")
    history = latest(base, "memory", key)
    last = history.body(history.events[-1]) if history else {}
    notes = latest(base, "notes", key) if details else None
    statuses = turns(run)
    if not receipts:
        for t in statuses:
            t["tokens"] = None
    item = dict(id=key[:12], mode=row["mode"], route=run.plan.get("route"), phase=run.phase,
                state=watch.PHASES.get(run.phase, "待核对"),
                action=watch.ACTIONS.get(row["action"], "本地排查"),
                seat="solo" if row["mode"] == "solo" else row["transport"],
                at=clock(run.log.events[0]["at"]/1e9), last=clock(run.last["at"]/1e9),
                sealed=bool(run.log.items("local")), exchanged=bool(run.log.items("exchanged")),
                checked=run.phase == "closed" and run.log.body(run.last)["method"] != "unresolved",
                closed=run.phase == "closed", pending=row["unresolved"], busy=row["busy"],
                priority=row["action"] in watch.PRIORITY,
                calls=run.steps, remaining=row["remaining"], attempts=statuses,
                reports=sum(t["report"] for t in statuses), receipts=row["receipts"],
                questions=run.round, checkpoints=len(history.events) if history else 0,
                failures=len(last.get("failures", [])), open=len(last.get("open", [])),
                note=notes.body(notes.events[-1]) if notes else None,
                history=[clock(e["at"]/1e9) for e in history.events[-8:]] if history else [])
    return item, run


def measurements(project, runs, task, *, period=None, samples=None, codex=None,
                 project_usage=False, receipts=False):
    require(sum(map(bool, [samples, codex, project_usage])) <= 1, "请选择一个用量来源")
    require(not receipts or not (samples or project_usage), "回执不能与样本或导入账本叠加")
    require(not codex or task, "单会话统计必须显式选择 --task")
    def selected(rows):
        return [r for r in rows if not period or period[0] <= r["at"] < period[1]]

    metrics = []
    for run in runs:
        if receipts and run.plan["mode"] != "solo":
            for m in usage.summarize(selected(dashboard._usage(run))):
                metrics.append(dict(m, scope=run.key[:12], source="任务回执"))
        if codex and task == run.key:
            for m in window(run, Path(codex).absolute(), period):
                metrics.append(dict(m, scope=run.key[:12], source="会话窗口"))
    if samples:
        groups = usage.summarize(selected(watch._samples(Path(samples).absolute())))
        metrics.extend(dict(m, scope=None, source="指定样本") for m in groups)
    if project_usage and existing(project):
        groups = usage.summarize(selected(usage.samples(project)))
        metrics.extend(dict(m, scope=None, source="项目导入") for m in groups)
    sources = [label for flag, label in [(samples, "指定样本"), (codex, "会话窗口"),
               (receipts, "任务回执"), (project_usage, "项目导入")] if flag]
    return sources, metrics


def snapshot(project, *, task=None, details=False, samples=None, codex=None, project_usage=False,
             receipts=False, deep=False):
    base = existing(project)
    info = dashboard.overview(project)
    rows = sorted(info["tasks"], key=watch._priority)
    focus = choose(rows, task) if task else None
    graph = review = None
    unreadable = len(info["issues"])
    if deep:
        from .memory import Index, PROBLEMS, review_action
        graph = Index(project,info)
        unreadable = len(graph.issues)
        review = dict(tasks=sum(n["health"] in PROBLEMS for n in graph.nodes.values()),
                      jobs=sum(bool(j["changed"]) for j in graph.jobs.values()))
    cards, runs = [], []
    for row in rows:
        card, run = task_card(base, row, details=details, receipts=receipts)
        if graph:
            node = graph.nodes[row["task"]]
            advice = review_action(node,row["action"])
            if advice:
                card.update(priority=True,action=advice)
            card.update(health=node["health"],parents=[k[:12] for k in node["parents"]],
                        conflicts=[k[:12] for k in node["conflicts"]],changes=len(node["changed"]),
                        blocked=[k[:12] for k in node["blocked_by"]])
        cards.append(card)
        runs.append(run)
    sources, metrics = measurements(project,runs,focus,samples=samples,codex=codex,
                                    project_usage=project_usage,receipts=receipts)
    require(len({c["id"] for c in cards}) == len(cards), "任务编号前缀冲突")
    jobs = [dict(id=j["key"][:12],state="stale" if graph and graph.jobs[j["key"]]["changed"]
                 else j["state"]) for j in info["jobs"]]
    from . import permit
    access = permit.status(project,info=info)
    return dict(release=RELEASE, access=access, tasks=cards, focus=focus[:12] if focus else None,
                jobs=jobs, sources=sources, metrics=metrics, checks=info["checkpoints"],
                reads=context.stats(project) if base else {}, unreadable=unreadable,
                review=review, issues=unreadable + (sum(review.values()) if review else 0),
                details=details, deep=deep, saving=None)


def sources(parser):
    parser.add_argument("--task", help="完整或至少 8 位唯一任务号")
    parser.add_argument("--details", action="store_true", help="包含本地手写短评")
    parser.add_argument("--deep", action="store_true", help="读取原件进行依赖核验")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--samples", type=Path, metavar="FILE")
    group.add_argument("--codex", type=Path, metavar="FILE")
    group.add_argument("--project-usage", action="store_true")
    parser.add_argument("--receipts", action="store_true", help="真实与回放分别标示")


def options(args):
    return {k:getattr(args,k) for k in ("task","details","deep","samples","codex","project_usage","receipts")}
