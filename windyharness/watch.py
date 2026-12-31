"""watch [--once] 终端面板。每次重读项目进度，只从手选来源汇总用量，不落盘。"""
from collections import Counter
import os
from pathlib import Path
import sys
import time

from . import dashboard, usage
from .store import load, regular, require, signature


PRIORITY = {"wait", "verify_delivery", "check_receipt", "original_version"}
ACTIONS = {
    "wait": "等待写入", "verify_delivery": "核交付，勿重发", "check_receipt": "核本地回执",
    "original_version": "用原版恢复", "seal": "封存初判", "verify": "本地复核",
    "review_consent": "核许可", "exchange": "交换初判", "inspect_code": "只读审查提案",
    "local_fallback": "继续本地工作", "resume_local": "本地恢复", "audit": "审计",
}
PHASES = {
    "await_codex": "待初判", "local_review": "本地复核", "preview": "待预览", "held": "已暂缓",
    "ready_to_exchange": "双方已封存", "exchanged": "已交换", "joint_review": "共同复核",
    "proposal": "提案待审", "stalled": "已暂停", "budget_stop": "达到上限", "blocked": "受阻",
    "uncertain": "交付待核", "delivery_unknown": "交付不明", "unverified": "未采信", "closed": "已结",
}
KINDS = {"observed": "实录", "simulated": "模拟", "estimated": "估计"}
PROVIDERS = {"codex": "Codex", "neon": "Neon"}
READ_ERRORS = (OSError, ValueError, RuntimeError, TypeError, KeyError, IndexError, AttributeError, OverflowError)


def add_parser(subparsers):
    parser = subparsers.add_parser("watch", allow_abbrev=False,
                                  help="本机中文进度面板 · private terminal monitor")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--codex", type=Path, metavar="FILE", help="单会话 JSONL，逐字段首读后增量")
    choice.add_argument("--samples", type=Path, metavar="FILE", help="标明 kind 的 JSON 计数列表")
    choice.add_argument("--project-usage", action="store_true", help="仅看本项目导入的用量账本")
    choice.add_argument("--receipts", action="store_true", help="仅看本项目任务回执")
    parser.add_argument("--once", action="store_true", help="只输出一次")
    parser.add_argument("--interval", type=float, default=3, metavar="SECONDS", help="刷新间隔 0.5–3600 秒，默认 3")


def _samples(path):
    entries = load(path)
    require(isinstance(entries, list), "需要列表")
    unique = {}
    for entry in entries:
        row = usage.manual(entry)
        require(unique.setdefault(row["id"], row) == row, "同一事件的读数冲突")
    return list(unique.values())


def _priority(task):
    if task["action"] in ("verify_delivery", "check_receipt", "original_version"):
        return 0
    if task["phase"] in ("blocked", "stalled", "budget_stop", "unverified"):
        return 1
    if task["phase"] != "closed":
        return 2
    return 3 if task["unresolved"] else 4


def _progress(info):
    work, checks = info["tasks"], info["checkpoints"]
    jobs = Counter(job["state"] for job in info["jobs"])
    done = sum(t["phase"] == "closed" for t in work)
    pending = sum(t["unresolved"] or 0 for t in work)
    busy = sum(t["busy"] for t in work)
    yield f"任务    已结 {done}/{len(work)}   写入中 {busy}   裁定未决 {pending}"
    yield f"计算    待交回 {jobs['claimed']}   已记录 {jobs['recorded']}   失败 {jobs['failed']}"
    yield (f"检查点  共 {checks['count']} 版   最新记录中待答 {checks['open']}   "
           f"失败例 {checks['failures']}   在办 {checks['running']}")
    actions = Counter(ACTIONS.get(t["action"], "本地排查") for t in work)
    if actions:
        yield "下一步  " + "   ".join(f"{label} {n}" for label, n in actions.items())
    for task in sorted(work, key=_priority)[:3]:
        phase = PHASES.get(task["phase"], "待核")
        action = ACTIONS.get(task["action"], "本地排查")
        yield f"  {task['task'][:10]}    {phase}  →  {action}"
    if len(work) > 3:
        yield f"  另有 {len(work)-3} 项，完整任务编号见 overview"
    if info["issues"]:
        yield f"注意    {len(info['issues'])} 项账本无法核对，统计不完整，请查 overview"


def _tokens(group, field):
    count = group[field]
    if count is None:
        return "未知"
    n, total = group["coverage"][field], group["token_samples"]
    return f"{count:,}" + (f"（覆盖 {n}/{total}）" if n < total else "")


def _quota(group, window):
    data = group["account"].get(window)
    if not data:
        return "未知"
    delta = data["delta_pp"]
    change = "变化未知" if delta is None else f"{delta:+.2f} 个百分点"
    return f"{data['last'][1]:g}%（{change}）"


def _metrics(group):
    yield f"{PROVIDERS[group['provider']]} · {KINDS[group['kind']]}    {group['token_samples']} 条 Token 读数"
    yield (f"  Token   总计 {_tokens(group,'total')}   输入 {_tokens(group,'input')}   "
           f"输出 {_tokens(group,'output')}   其中推理 {_tokens(group,'reasoning')}")
    ratio = group["cache_ratio"]
    share = "未知" if ratio is None else f"{ratio:.1%}（配对 {group['paired_steps']} 条）"
    yield f"  输入中  已缓存 {_tokens(group,'cached')}   缓存占比 {share}"
    yield f"  额度    最近已用   5 小时 {_quota(group,'5h')}   周 {_quota(group,'weekly')}"


def _file_groups(args, cache):
    # 同一版本只缓存数值摘要。改动后重查完整前缀，避免将轮转或重置的日志拼到旧基线上。
    path = Path(os.path.abspath(args.codex or args.samples))
    stamp = signature(regular(path))
    # Windows 的 ctime 可能是创建时刻，原位改写可能与旧签名相同。
    if os.name == "nt" or stamp != cache.get("stamp"):
        if args.codex:
            rows = usage.codex(usage.complete_rows(path), after_first=True)
        else:
            rows = _samples(path)
        cache.update(stamp=stamp, groups=usage.summarize(rows))
    return cache["groups"]


def _frame(args, project, cache):
    mode = "单次快照" if args.once else f"每 {args.interval:g} 秒刷新   Ctrl+C 停止"
    lines = [f"WindyHarness   {time.strftime('%H:%M:%S')}   本机只读   {mode}", ""]
    receipts = [] if args.receipts else None
    try:
        info = dashboard.overview(project, counters=receipts)
        lines.extend(_progress(info))
    except READ_ERRORS:
        return lines + ["项目账本无法核对，请检查权限与完整性。"], 3

    lines.append("")
    try:
        if args.codex or args.samples:
            label = "Codex 单会话日志 · 各项首读后增量" if args.codex else "指定样本 · 按文件标注"
            groups = _file_groups(args, cache)
        elif args.project_usage:
            label, groups = "项目导入账本", usage.summarize(usage.samples(project))
        elif args.receipts:
            label, groups = "项目任务回执", usage.summarize(receipts)
        else:
            label, groups = "未选择 · 默认仅显示进度", []

        lines.append(f"用量来源   {label}")
        if not groups:
            lines.append("Token、缓存及额度未知")
        for group in groups:
            lines.extend(_metrics(group))
    except FileNotFoundError:
        return lines + ["用量未知，请检查所选文件是否存在。"], 2
    except PermissionError:
        return lines + ["用量未知，请检查所选文件的读取权限。"], 2
    except READ_ERRORS:
        # 原异常可能带本地路径、会话标识或正文，不能将它们带到屏幕或重定向输出。
        return lines + ["用量未知，请检查所选来源、权限、格式或累计读数倒退。"], 2
    lines.extend(["", "额度按账户观察，无法归因到任务。实际降幅未知。"])
    return lines, 3 if info["issues"] else 0


def _can_redraw():
    if not sys.stdout.isatty() or os.environ.get("TERM") == "dumb":
        return False
    if os.name == "nt":
        # 只查询 Windows 控制台的虚拟终端支持；传统控制台退回逐帧输出。
        import ctypes
        import msvcrt
        mode = ctypes.c_ulong()
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
        ok = ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        return bool(ok and mode.value & 4)
    return True


def run(args, project):
    if not 0.5 <= args.interval <= 3600:
        print("刷新间隔须为 0.5–3600 秒", file=sys.stderr)
        return 2
    redraw = not args.once and _can_redraw()
    cache = {}
    try:
        if redraw:
            print("\033[?1049h", end="")
        while True:
            lines, code = _frame(args, project, cache)
            if redraw and code == 2:
                # 错误提示留在原屏幕，不能随重绘缓冲区一起消失。
                print("\033[?1049l", end="")
                redraw = False
            print(("\033[H\033[2J" if redraw else "") + "\n".join(lines), flush=True)
            if args.once or code == 2:
                return code
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    finally:
        if redraw:
            print("\033[?1049l", end="", flush=True)
