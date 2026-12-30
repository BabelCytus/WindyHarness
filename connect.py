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
from windyharness.store import atomic, encode, load, read, require, safe_dir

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
        if action == "uninstall":
            return "not installed"
        require(action == "install", "No project skill installed")
        safe_dir(folder.parent)
        folder.mkdir(mode=0o700)
        atomic(ignored, IGNORE, new=True)
    # 不接管同名技能或旧工程的任意目录。安装器管理的二进制另有摘要校验。
    require(read(ignored) == IGNORE and set(p.name for p in folder.iterdir()) <=
            {"SKILL.md", ".gitignore", ".lock", "bin"}, "Unmanaged skill directory")
    with install.exclusive(folder):
        if os.path.lexists(doc):
            require(read(doc) == skill, "SKILL.md differs. Keep your edits and use the matching kit.")
        else:
            require(action in ("install", "uninstall"), "Missing SKILL.md")
        if action == "status":
            return inspect_binary(runner)
        result = install.manage(runner, action)
        if action == "uninstall":
            doc.unlink(missing_ok=True)
            return "removed · project data retained"
        if not doc.exists():
            atomic(doc, skill, new=True)
        return result + "\n" + inspect_binary(runner)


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
