"""把技能和独立程序放进指定项目，不修改用户级 Codex 设置。
从解压目录执行 python -IB connect.py demo，或 install/status/rollback/uninstall PROJECT。
"""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import install
from windyharness.demo import LIGHTS, simulated_usage
from windyharness.doctor import CHANGE, OLD_APP, OLD_DOC, inspect_skill
from windyharness.store import atomic, digest, encode, load, read, require, safe_dir

SKILL = Path(".agents/skills/windy-research")
IGNORE = b"*\n"


def folder_for(project):
    require(not project.drive or project.is_absolute(), "Use an absolute path with a drive letter")
    root = project.expanduser().absolute()
    require(root.resolve() == root and ".." not in root.parts, "Use a local path without links or ..")
    require(root.parent != root and root != Path.home().resolve(), "Select a project, not your home or drive")
    return root


def inspect_binary(folder):
    state = load(folder / install.STATE)
    require("action" not in state, "Unfinished operation. Repeat the interrupted command.")
    bodies = [read(folder / name) if os.path.lexists(folder / name) else None for name in install.NAMES]
    require(bodies[0] is not None and state == {"hashes": install.hashes(bodies)},
            "Installation changed. Keep a backup and check the project.")
    return "ready · rollback " + ("available" if bodies[1] else "unavailable")


def switch(runner, action, skill):
    """即使程序已落盘，说明和摘要未写完时也不能把重试当成第二次回滚。"""
    marker = runner/CHANGE
    pending = None
    if os.path.lexists(marker):
        pending = load(marker)
        require(type(pending) is dict, "Invalid interrupted skill record")
    def pair(hashes):
        record = dict(hashes=hashes, action=action, skill=digest(skill))
        if pending is None:
            atomic(marker,encode(record),new=True)
        else:
            require(pending == record, "Project skill recovery mismatch")

    if pending is not None:
        require(pending.get("action") == action and
                pending.get("skill") == digest(skill), "Repeat the interrupted command with the original kit")
        path = runner/install.STATE
        state = load(path) if os.path.lexists(path) else {}
        if "action" not in state:
            if action == "uninstall":
                require(not state and not any(os.path.lexists(runner/n) for n in install.NAMES),
                        "Unexpected installation after interrupted removal")
                pair([None,None])
            else:
                inspect_binary(runner)
                pair(state["hashes"])
            return f"recovered {action}, finishing project skill"
    return install.manage(runner, action, paired=pair)


def connect(action, project):
    project = folder_for(project)
    if action == "demo":
        # 只创建一个新目录，不把示例数据放进已有项目。
        project.mkdir(mode=0o700)
        atomic(project / "garden.csv", LIGHTS, new=True)
        atomic(project / "usage.json", encode(simulated_usage()) + b"\n", new=True)
        action = "install"
    require(project.is_dir(), "Project folder not found")
    folder = project / SKILL
    doc = folder / "SKILL.md"
    ignored = folder / ".gitignore"
    runner = folder / "bin"
    skill = read(ROOT / "skills/windy-research/SKILL.md").replace(b"\r\n", b"\n")
    if not os.path.lexists(folder):
        if action in ("status", "uninstall"):
            return "not installed · 未安装"
        require(action == "install", "No project skill installed")
        safe_dir(folder.parent)
        folder.mkdir(mode=0o700)
        atomic(ignored, IGNORE, new=True)
    # 不接管同名技能或旧工程的任意目录。安装器管理的二进制另有摘要校验。
    require(read(ignored) == IGNORE and set(p.name for p in folder.iterdir()) <=
            {"SKILL.md", ".gitignore", ".lock", "bin"}, "Unmanaged skill directory")
    with install.exclusive(folder):
        old = runner / "skill-021.md"
        stamp = runner / "skill.sha256"
        current = read(doc) if os.path.lexists(doc) else None
        if current is None:
            if action == "status" and inspect_skill(folder) == "absent":
                return "not installed · 未安装"
            require(action in ("install", "uninstall"), "Missing SKILL.md")
        else:
            require(current == skill or digest(current) == OLD_DOC, "SKILL.md differs. Keep your edits.")
        if not os.path.lexists(runner/CHANGE) and os.path.lexists(stamp):
            require(current and read(stamp) == digest(current).encode(), "Check skill digest. Keep your edits.")
        if action == "status":
            require(not os.path.lexists(runner/CHANGE), "Unfinished project skill change. Retry the original action.")
            message = inspect_binary(runner)
            legacy = digest(read(runner / install.NAMES[0])) == OLD_APP
            require((digest(current) == OLD_DOC) == legacy, "Check skill version and installation.")
            require(legacy or os.path.lexists(stamp), "Missing skill digest. Check the installation.")
            return message
        if os.path.lexists(old):
            require(digest(read(old)) == OLD_DOC, "Old skill backup changed. Keep your edits.")
        if current and digest(current) == OLD_DOC and not os.path.lexists(old) and action == "install":
            inspect_binary(runner)
            require(digest(read(runner / install.NAMES[0])) == OLD_APP, "Unknown legacy installation")
            atomic(old, current, new=True)
        if action == "rollback" and not os.path.lexists(old):
            previous = runner / install.NAMES[1]
            require(not previous.exists() or digest(read(previous)) != OLD_APP,
                    "Missing 0.2.1 skill backup. Keep current version.")
        result = switch(runner, action, skill)
        if action == "uninstall":
            doc.unlink(missing_ok=True)
            old.unlink(missing_ok=True)
            stamp.unlink(missing_ok=True)
            (runner/CHANGE).unlink(missing_ok=True)
            return "removed · project data retained"
        # 仅回退到已核对的原版时才恢复旧技能正文，不改研究账本。
        legacy = digest(read(runner / install.NAMES[0])) == OLD_APP
        target = read(old) if legacy else skill
        if current != target:
            atomic(doc, target, new=current is None)
        atomic(stamp, digest(target).encode())
        message = inspect_binary(runner)
        (runner/CHANGE).unlink(missing_ok=True)
        return result + "\n" + message


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["demo", "install", "status", "uninstall", "rollback"])
    parser.add_argument("project", nargs="?", type=Path)
    args = parser.parse_args()
    if not args.project and args.action != "demo":
        parser.error("Specify the project folder")
    project = args.project or Path.home() / "WH-Lab"
    try:
        print(connect(args.action, project))
        print("Project / 项目", project.absolute())
        if args.action in ("demo", "install"):
            print("Open this folder in Codex / 在 Codex 打开此目录，使用 $windy-research")
    except FileExistsError:
        sys.exit("Folder already exists / 目录已存在，请另选新目录，原文件保留")
    except (ValueError, OSError, TypeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
