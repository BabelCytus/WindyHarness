"""前台刷新本地网页，不启动服务器。停止或退出后保留离线快照。"""
from importlib.resources import files
import os
import time
import webbrowser

from . import watch, workspace
from .store import atomic, encode, existing, locked, require, store, writer_active


def parser(add):
    sub = add("board", help="本地研究工作台 / private live page")
    workspace.sources(sub)
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true")
    mode.add_argument("--watch", action="store_true", help="前台刷新，Ctrl+C 停止")
    mode.add_argument("--stop", action="store_true", help="停止本项目的前台刷新")
    sub.add_argument("--interval", type=float, default=4, metavar="SECONDS")
    sub.add_argument("--open", action="store_true", help="打开默认浏览器")
    add("note", "task", "file", help="登记本地任务短评，不会发送")


def render(data, interval=0, *, error=False):
    page = files("windyharness").joinpath("workbench.html").read_text(encoding="utf-8")
    content = dict(data, updated=int(time.time()*1000), interval=interval*1000, error=error)
    raw = encode(content).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return page.replace("<!--SNAPSHOT-->", raw).encode()


def run(project, args):
    require(0.5 <= args.interval <= 3600, "刷新间隔请设在 0.5 到 3600 秒之间")
    if args.stop:
        base = existing(project)
        if base and (base / "workbench/.lock").exists() and writer_active(base / "workbench"):
            atomic(base / "workbench/stop", b"stop")
            return dict(stop="requested")
        return dict(stop="inactive")
    opts = workspace.options(args)
    if args.json:
        return workspace.snapshot(project, **opts)
    folder = store(project) / "workbench"
    output, stop = folder / "index.html", folder / "stop"
    with locked(folder, blocking=False):
        stop.unlink(missing_ok=True)
        data = workspace.snapshot(project, **opts)
        interval = args.interval if args.watch else 0
        atomic(output, render(data, interval))
        print("WindyHarness · 本地工作台", output, flush=True)
        if args.open:
            webbrowser.open(output.as_uri())
        if not interval:
            return 3 if data["issues"] else 0
        print("前台刷新中，按 Ctrl+C 停止。关闭网页不会停止此进程。", flush=True)
        if hasattr(os, "nice"):
            os.nice(6)
        failed = False
        try:
            while not stop.exists():
                deadline = time.monotonic() + interval
                while not stop.exists() and time.monotonic() < deadline:
                    time.sleep(max(0, min(.25, deadline-time.monotonic())))
                if stop.exists():
                    break
                try:
                    data = workspace.snapshot(project, **opts)
                except watch.READ_ERRORS:
                    print("来源变化或账本暂时无法核验，已标记最后一帧并停止。", flush=True)
                    failed = True
                    break
                atomic(output, render(data, interval))
        except KeyboardInterrupt:
            pass
        finally:
            atomic(output, render(data, error=failed))
            stop.unlink(missing_ok=True)
        return 3 if failed or data["issues"] else 0
