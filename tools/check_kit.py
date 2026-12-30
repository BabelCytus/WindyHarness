"""在临时目录复建试用包，从含空格和中文的路径运行安装、首跑、卸载。
python -IB tools/check_kit.py。需要 venv 和随 Python 提供的 pip，不激活环境。
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from package_trial import make
from windyharness.store import digest, require


def call(cwd, *args, code=0):
    # Windows 的 pip 可能按本地代码页输出。只对 pip 诊断容错，核心 CLI 仍须是 UTF-8。
    errors = "replace" if args[1:4] == ("-IB", "-m", "pip") else "strict"
    result = subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors=errors, timeout=90)
    require(result.returncode == code, f"{result.returncode} {result.stdout} {result.stderr}")
    return result.stdout


def exercise(root):
    archive = make(root / "dist")
    with ZipFile(archive) as kit:
        require(not kit.testzip(), "Damaged ZIP")
        kit.extractall(root)
    source = root / archive.stem
    for line in (source / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        require(digest((source / name).read_bytes()) == checksum, "File digest mismatch")
    py = [sys.executable, "-IB"]
    practice = root / "练习 project"
    skill = practice / ".agents/skills/windy-research"
    call(source, *py, "connect.py", "demo", practice)
    require((skill / "SKILL.md").is_file(), "Missing skill instructions")
    program = skill / "bin/current.pyz"
    print(digest(program.read_bytes()), " current.pyz")
    call(practice, *py, program, "panel", "--out", "progress.json")
    json.loads((practice / "progress.json").read_text(encoding="utf-8"))
    require("350" in call(practice, *py, program, "watch", "--samples", "usage.json", "--once"),
            "Missing practice samples")
    call(source, *py, "connect.py", "uninstall", practice)
    require(not program.exists() and (practice / "garden.csv").exists(), "Skill cleanup")
    prefix = root / "安装 dir"
    call(root, *py, source / "install.py", "install", "--prefix", prefix)
    result = json.loads(call(root, *py, prefix / "current.pyz", "demo", "夜花园 A", "--json"))
    require(result["phase"] == "closed" and result["calls"] == 0, "Unexpected demo state")
    project = root / result["folder"]
    call(root, *py, source / "install.py", "uninstall", "--prefix", prefix)
    require(not (prefix / "current.pyz").exists(), "Zipapp still present")

    env = root / "venv"
    venv.EnvBuilder(with_pip=True).create(env)
    scripts = env / ("Scripts" if os.name == "nt" else "bin")
    suffix = ".exe" if os.name == "nt" else ""
    python = scripts / ("python" + suffix)
    command = scripts / ("windyharness" + suffix)
    pip = [python, "-IB", "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir"]
    wheel, = (source / "wheels").glob("*.whl")
    print(digest(wheel.read_bytes()), "", wheel.name)
    for package in (wheel, source):
        call(root, *pip, "install", "--no-index", "--no-deps", package)
        version = call(project, command, "--version").strip()
        require(version == call(root, *py, source / "wh.py", "--version").strip(), "CLI version")
        output = call(project, python, "-IB", "-m", "windyharness", "watch", "--samples", "usage.json", "--once")
        require("模拟" in output and "350" in output, "Invalid counters")
        require("350" not in call(project, command, "watch", "--once").split("用量来源")[-1], "Automatic import")
        audit = json.loads(call(project, command, "audit", result["task"]))
        require(audit["changed"] == [] and audit["check"] == "integrity_only", "Changed evidence")
        call(root, *pip, "uninstall", "-y", "windyharness")
        require(not command.exists() and (project / "garden.csv").exists(), "Unexpected deletion")
    print(f"{version} - ZIP / project skill / zipapp / wheel / source / CLI / audit / uninstall OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve() / "本地 kit"
        work.mkdir()
        exercise(work)
