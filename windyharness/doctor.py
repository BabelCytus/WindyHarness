"""只读诊断。项目目录不写探针，不启动 Codex、适配器或模型。"""
import os
from pathlib import Path
import platform
import sys

from . import __version__, dashboard
from .store import digest, existing, load, read, require

SKILL = Path(".agents/skills/windy-research")
CHANGE = "skill-change.json"
OLD_APP = "cf2a21645904b425ce13565bf34a12360175c7dc161bfe7f5b44d658b5b3e114"
OLD_DOC = "5f3eb64328575fb28c99f9f6e0a204c02a80f3597ced1e8f0589a3c8bfa8257f"
ERRORS = (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, IndexError)


def inspect_skill(folder):
    if not os.path.lexists(folder):
        return "absent"
    root = folder / "bin"
    doc = folder / "SKILL.md"
    if os.path.lexists(root/CHANGE):
        return "interrupted"
    if not os.path.lexists(doc) and not any(os.path.lexists(root / name) for name in
            ("current.pyz", "previous.pyz", ".windyharness.json", "skill.sha256", "skill-021.md")):
        return "absent"
    try:
        text = read(doc)
        require(b"name: windy-research" in text and read(folder / ".gitignore") == b"*\n", "skill")
        files = [root / name for name in ("current.pyz", "previous.pyz")]
        hashes = [digest(read(path)) if os.path.lexists(path) else None for path in files]
        require(hashes[0] and load(root / ".windyharness.json") == {"hashes": hashes}, "runner")
        stamp = root / "skill.sha256"
        if os.path.lexists(stamp):
            require(read(stamp) == digest(text).encode(), "edited")
        if hashes[0] == OLD_APP:
            require(digest(text) == OLD_DOC, "legacy")
            return "legacy"
        require(os.path.lexists(stamp), "missing skill digest")
        return "ok"
    except ERRORS:
        return "damaged"


def diagnose(project, *, deep=False, bridge=None):
    checks = []

    def add(name, state, note):
        checks.append(dict(name=name, state=state, note=note))

    add("Python", "ok" if sys.version_info >= (3, 11) else "error", platform.python_version())
    writable = os.access(project, os.W_OK | os.X_OK)
    add("目录", "ok" if writable else "error", "当前目录可写，未创建探针" if writable else "请选本人的可写本机目录")
    if os.name == "nt" and len(str(project)) > 70:
        add("路径", "warn", "深层记录可能超出系统限制，建议缩短路径")
    skill = inspect_skill(project / SKILL)
    state, note = {
        "absent": ("info", "可直接用 CLI。项目技能可用 connect.py install 安装"),
        "interrupted": ("error", "项目技能切换中断。用同一版本 connect.py 重试原操作"),
        "damaged": ("error", "项目技能或程序不完整，保留修改并用匹配的安装包核对"),
        "legacy": ("warn", "检测到 0.2.1，可用新版 connect.py install 升级"),
        "ok": ("ok", "项目技能与程序文件已就绪，仍需在 Codex 内确认可见"),
    }[skill]
    add("Codex", state, note)
    if bridge is None:
        add("pstack", "info", "未选择外部适配器。单席和演练可用")
    else:
        try:
            from .bridge import check
            check(bridge)
            add("pstack", "info", "桥接脚本摘要一致。账号、本机依赖、隔离运行与授权需另核")
        except ERRORS:
            add("pstack", "warn", "未满足受信桥接的路径、版本或平台条件。可继续本地工作")
    try:
        base = existing(project)
        info = dashboard.overview(project)
        n = len(info["issues"])
        add("账本", "error" if n else "ok", f"{len(info['tasks'])} 个任务，{n} 项无法核验" if base else "尚无记录")
        from .permit import status
        gate = status(project,info=info)
        add("外发", "warn" if gate["state"] == "check" else "info", gate["label"])
        busy = sum(t["busy"] for t in info["tasks"])
        add("写入", "warn" if busy else "ok", f"{busy} 个任务持锁。锁状态不代表发送结果")
        pending = sum(t["action"] in ("verify_delivery", "check_receipt") for t in info["tasks"])
        if pending:
            add("交付", "warn", f"{pending} 项需先查回执，勿重发")
        if deep and base:
            from . import memory
            index = memory.Index(project,info)
            stale = [node for node in index.nodes.values() if node["health"] in memory.PROBLEMS]
            jobs = [job for job in index.jobs.values() if job["changed"]]
            add("证据", "error" if stale or jobs else "ok",
                f"需复核 {len(stale)} 个任务或检查点、{len(jobs)} 个计算登记。用 impact 定位")
            pending = sum(v["health"] == "unresolved" for v in index.nodes.values())
            if pending:
                add("未决", "warn", f"已结但保留未决 {pending} 项，请用 handoff 核对")
        elif base:
            add("证据", "info", "本次未读取原件。用 doctor --deep 核验")
    except ERRORS:
        add("账本", "error", "请核对目录权限、忽略规则和审计链，从已知副本恢复")
    return dict(version=__version__, model_requests=0, checks=checks,
                issues=[row["name"] for row in checks if row["state"] == "error"])


def run(project, args):
    report = diagnose(project, deep=args.deep, bridge=args.pstack)
    if args.json:
        return report
    labels = dict(ok="正常", warn="注意", error="异常", info="提示")
    print("WindyHarness", __version__, " · 本地诊断")
    for row in report["checks"]:
        print(f"[{labels[row['state']]}] {row['name']}   {row['note']}")
    return 3 if report["issues"] else 0
