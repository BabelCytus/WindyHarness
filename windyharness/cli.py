"""WindyHarness · local context, evidence and two-researcher protocol"""
import argparse
import csv
import os
from pathlib import Path
import sys

from . import RELEASE, __version__, context, dashboard, duet, jobs, usage
from .store import atomic, encode, identifier, load, read, relative, require, store


class Replay:
    transport = "replay"

    def __init__(self, file):
        self.file = file

    def call(self, prompt):
        return read(self.file, 48000).decode(), dict(model=duet.MODEL, transport="replay", strict=True)


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--version", action="version", version=f"WindyHarness {RELEASE} ({__version__})")
    subs = p.add_subparsers(dest="cmd", required=True)

    def add(name, *fields, help=None):
        sub = subs.add_parser(name, help=help, allow_abbrev=False)
        for field in fields:
            sub.add_argument(field)
        return sub

    from . import watch
    watch.add_parser(subs)
    from . import board, comparison, memory, permit, reports
    reports.parser(add)
    comparison.parser(add)
    memory.parser(add)
    board.parser(add)
    permit.parser(add)
    sub = add("doctor", help="只读环境与接续检查 / local preflight")
    sub.add_argument("--deep", action="store_true", help="核对原件内容")
    sub.add_argument("--json", action="store_true")
    sub.add_argument("--pstack", type=Path, metavar="DISPATCH")
    sub = add("demo", help="create an offline night garden project / 首次演示")
    sub.add_argument("directory", nargs="?", default="night-garden")
    sub.add_argument("--duet", action="store_true", help="附加模拟双席审查，使用两份本地回复")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="emit a machine-readable result")
    mode.add_argument("--board", action="store_true", help="生成并打开本地虚构练习看板")
    mode.add_argument("--watch", action="store_true", help="open the simulated monitor / 启动模拟面板")
    add("start", "plan", help="create a versioned work split from a JSON plan")
    add("seal", "task", "report", help="freeze the local initial assessment")
    add("status", "task")
    add("brief", "task", help="compact primary handoff, no private response")
    add("audit", "task")
    add("preview", "task").add_argument("--full", action="store_true")
    add("reply", "task", "file", help="import a synthetic response; replay tasks only")
    sub = add("send", "task", help="旧入口保留，外部通道请用 permit send")
    choice = sub.add_mutually_exclusive_group(required=True)
    choice.add_argument("--approve")
    choice.add_argument("--approve-scope")
    add("overview", help="read-only recovery inventory; no prompt bodies or outbound action")
    add("hold", "task", help="pause an unsent preview and revoke its ticket")
    add("resume", "task", help="local receipt recovery; never resends")
    add("proposal", "task")
    add("compute", "task").add_argument("--approve-program", required=True)
    add("exchange", "task", help="open both sealed assessments locally")
    add("challenge", "task", "file")
    add("decide", "task", "file")
    add("claim", "owner", "file")
    sub = add("finish", "owner", "key")
    sub.add_argument("outputs", nargs="+")
    sub.add_argument("--failed", action="store_true")
    sub = add("view", "scope", "file", help="scoped line, table or log view")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--field")
    mode.add_argument("--terms", nargs="+")
    mode.add_argument("--lines", nargs=2, type=int, metavar=("FROM", "TO"))
    sub.add_argument("--threshold", type=context.reading)
    sub.add_argument("--force", action="store_true")
    add("save", "task", "file", help="append a research checkpoint")
    sub = add("recall")
    sub.add_argument("words", nargs="*")
    sub.add_argument("--task")
    sub.add_argument("--history", action="store_true")
    sub.add_argument("--limit", type=int, default=5)
    sub = add("observe", help="summarize an explicit time window without writing a ledger")
    sub.add_argument("--codex", type=Path, action="append", default=[])
    sub.add_argument("--neon", type=Path, action="append", default=[])
    sub.add_argument("--since", type=usage.timestamp)
    sub.add_argument("--until", type=usage.timestamp, required=True)
    sub = add("import-usage", help="local counters from one explicitly chosen file")
    sub.add_argument("format", choices=("codex", "neon", "transcript", "samples"))
    sub.add_argument("file")
    sub.add_argument("--session")
    sub = add("panel", help="print a metadata-only snapshot")
    sub.add_argument("--out", metavar="NAME.json", help="write a new UTF-8 snapshot in the project root")
    sub.add_argument("--source", choices=("none", "project", "receipts"), default="none",
                     help="one usage source, default progress only")
    sub.add_argument("--weights", type=float, nargs=3, metavar=("FRESH", "CACHE", "OUT"))
    sub.add_argument("--idle", type=float, help="idle minutes before checking a possible cold miss")
    add("calibrate", "file").add_argument("--weights", type=float, nargs=3, required=True)
    mode = add("benchmark",help="offline A–D comparison or file read benchmark").add_mutually_exclusive_group()
    mode.add_argument("--detail",action="store_true")
    mode.add_argument("--reads",action="store_true",help="measure bytes read from a synthetic 8 MiB log")
    return p


def import_usage(project, args):
    source = Path(args.file).absolute()
    if args.format == "neon":
        rows = [usage.neon_receipt(load(source))]
    elif args.format == "samples":
        rows = [usage.manual(entry) for entry in load(source)]
    else:
        require(args.format == "codex" or args.session, "需稳定的会话别名")
        from .store import opened
        with opened(source.parent, source.name) as stream:
            rows = list(usage.codex(stream) if args.format == "codex" else
                        usage.transcript(stream, args.session))
    require(rows, "无可观测记录")
    return dict(added=usage.record(project, rows), rows=len(rows))


def run(argv, client=None):
    args = parser().parse_args(argv)
    cmd = args.cmd
    project = Path.cwd().resolve()

    def data(name):
        return load(Path(name).absolute())

    if cmd == "report":
        from . import reports
        return reports.run(project,args)
    if cmd == "compare":
        from . import comparison
        return comparison.run(args)
    if cmd in ("memory","impact","handoff"):
        from . import memory
        return memory.execute(project,args)
    if cmd in ("permit","plan"):
        from . import permit
        return permit.execute(project, args)
    if cmd == "board":
        from . import board
        return board.run(project, args)
    if cmd == "note":
        from . import workspace
        return workspace.note(project, args.task, data(args.file))
    if cmd == "doctor":
        from . import doctor
        return doctor.run(project, args)
    if cmd == "demo":
        from . import demo
        result = demo.create(project, args.directory)
        if args.duet:
            result = demo.replay(project,result)
            if not args.json:
                print("双席回放 · 本地查询 1 次，模拟报告 1 份 / Local replay, no outbound requests")
        if args.json:
            return result
        print("WindyHarness · 夜花园 / Night garden")
        print("离线演示已完成 / Offline demo complete")
        print(result["finding"])
        print("目录 / Folder   ", args.directory)
        print("任务 / Task     ", result["task"])
        print("查看 / Inspect   check.json · panel.json")
        print("模拟用量 / Simulated usage    0 model calls", flush=True)
        if args.board:
            from . import board, workspace
            root = project / args.directory
            if not args.duet:
                workspace.note(root, result["task"], demo.NOTE)
            source = ["--receipts"] if args.duet else ["--samples", str(root/"usage.json")]
            return board.run(root, parser().parse_args(["board", "--open", "--details",
                "--task",result["task"],*source]))
        if args.watch:
            from . import watch
            root = project / args.directory
            source = ["--receipts"] if args.duet else ["--samples", str(root/"usage.json")]
            monitor = parser().parse_args(["watch", *source])
            return watch.run(monitor, root)
        print("打开包内 panel.html，选择演示目录里的 panel.json。")
        print("Open panel.html from the kit and select the demo's panel.json.")
        return 0
    if cmd == "watch":
        from . import watch
        return watch.run(args, project)
    if cmd == "overview":
        return dashboard.overview(project)
    if cmd == "start":
        return duet.create(project, data(args.plan))
    if cmd == "claim":
        return jobs.claim(project, args.owner, data(args.file))
    if cmd == "finish":
        return jobs.finish(project, args.key, args.owner, args.outputs, args.failed)
    if cmd == "view":
        require(args.field or args.threshold is None, "阈值需要指定列")
        opts = {}
        if args.field:
            opts.update(field=args.field, threshold=args.threshold)
        if args.terms:
            opts.update(terms=args.terms)
        if args.lines:
            opts.update(first=args.lines[0], last=args.lines[1])
        return context.view(project, args.scope, args.file, force=args.force, **opts)
    if cmd == "save":
        return dict(checkpoint=context.checkpoint(project, args.task, data(args.file)))
    if cmd == "recall":
        require(args.limit > 0, "条数须大于零")
        return context.recall(project, args.words, args.task, history=args.history, limit=args.limit)
    if cmd == "observe":
        return usage.observe(args.codex, args.neon, args.until, args.since)
    if cmd == "import-usage":
        return import_usage(project, args)
    if cmd == "panel":
        snapshot = dashboard.snapshot(project, args.weights, args.idle, source=args.source)
        if args.out is None:
            return snapshot
        # 直接写 UTF-8，避开旧版 PowerShell 的重定向编码，禁止覆盖原件。
        name = relative(args.out)
        require("/" not in name and name.lower().endswith(".json"), "请指定项目根目录下的新 .json 文件名")
        atomic(project / name, encode(snapshot) + b"\n", new=True)
        return dict(saved=name, issues=snapshot.get("issues", []))
    if cmd == "calibrate":
        pairs = data(args.file)
        return usage.calibrate([{k: usage.manual(v) if k in ("before", "after") else
                                 [usage.manual(s) for s in v] if k == "steps" else v
                                 for k, v in p.items()} for p in pairs], args.weights)
    if cmd == "benchmark":
        if args.reads:
            from .benchmark import access
            return access()
        from .benchmark import benchmark
        result = benchmark()
        return result if args.detail else result["scores"]
    if cmd in ("status", "brief", "audit"):
        folder = store(project) / "runs" / identifier(args.task)
        require(folder.is_dir(), "任务不存在")
        # 查看已落盘的快照，无需等正在调用的客户端释放写锁。
        session = duet.Run(project, folder)
        return {"status":session.status,"brief":session.brief,"audit":session.audit}[cmd]()
    with duet.task(project, args.task) as session:
        if cmd == "recover":
            from . import recovery
            return recovery.recover(session)
        if cmd == "preview":
            return session.preview(args.full)
        if cmd == "reply":
            return session.send(Replay(Path(args.file).absolute()), session.preview()["request"])
        if cmd == "send":
            require(client is not None, "未配置 pstack 严格适配器，不会发出请求")
            return session.send(client, args.approve or args.approve_scope,
                                scoped=args.approve_scope is not None)
        if cmd == "proposal":
            return session.proposal()
        if cmd == "exchange":
            return session.exchange()
        if cmd == "challenge":
            session.challenge(data(args.file))
        elif cmd == "decide":
            session.decide(data(args.file))
        elif cmd == "seal":
            session.seal(data(args.report))
        elif cmd == "compute":
            session.compute(args.approve_program)
        elif cmd == "resume":
            session.resume()
        elif cmd == "hold":
            session.hold()
        return session.status()


def main():
    # Windows 重定向也按 UTF-8 输出，避免中文在旧代码页丢失。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    os.umask(0o077)
    return entry(sys.argv[1:])


def entry(argv):
    try:
        result = run(argv)
        if type(result) is int:
            return result
        print(encode(result).decode())
        return exit_code(result)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, csv.Error, AttributeError, OverflowError) as exc:
        print(str(exc)[:250], file=sys.stderr)
        return 2


def exit_code(result):
    if isinstance(result, dict) and (result.get("pending_local") or result.get("changed") or result.get("issues") or result.get("state") == "pending"):
        return 3
    return 0
