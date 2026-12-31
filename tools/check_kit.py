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


def preview_only(parent, command):
    """压缩程序也必须能识别自身版本和批准的材料。仅检查预览，不核准、不连接。"""
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        directory = Path(tmp)
        def run(*args):
            return json.loads(call(directory,*command,*args))
        def save(name, data):
            (directory/name).write_text(json.dumps(data),encoding="utf-8")
        (directory/"share").mkdir()
        sample = "plot,lux\nivy,11\n"
        (directory/"share/toy.csv").write_bytes(sample.encode())
        save("spec.json", dict(goal="Check one fictional reading",revision="v1",
                               classification="synthetic",files=["toy.csv"]))
        save("initial.json", dict(hypothesis="light",finding="local finding stays private",
             evidence=[["toy.csv",1,2]],assumptions=["lux"],failures=[],open=[],experiments=[]))
        task = run("plan","spec.json","--route","research","--external","--limit","2")["task"]
        run("seal",task,"initial.json")
        view = run("permit","preview",task,"--limit","2")
        require(view["files"] == {"toy.csv": sample} and "local finding stays private" not in str(view)
                and view["sent"] == 0, "Unexpected preview body")
        require(run("permit","status")["used"] == 0 and run("overview")["tasks"][0]["calls"] == 0,
                "Preview must stay local")


def beta_paths(directory, command):
    """跨安装入口执行同一份回放与原件检查。不使用浏览器、外部账号或任何网络。"""
    def run(*args):
        return call(directory,*command,*args)

    preview_only(directory.parent,command)
    result = json.loads(run("doctor","--json","--deep"))
    require(result["model_requests"] == 0 and not result["issues"], "Project diagnosis")
    review = next(t for t in json.loads(run("overview"))["tasks"] if t["mode"] == "engineering")
    key = review["task"]
    status = json.loads(run("handoff",key[:12],"--json"))["selected"]
    require(status["task"] == key and status["health"] == "current" and
            len(status["parents"]) == 1, "Pinned handoff")
    require(len(json.loads(run("impact","--file","garden.csv"))["tasks"]) == 2, "Impact")
    require(json.loads(run("memory","garden"))["matches"] == 2, "Memory")
    require(json.loads(run("permit","status"))["used"] == 0, "Unexpected model spend")
    run("board","--receipts","--deep")
    page = directory/"private/pstack/windy-v1/workbench/index.html"
    body = page.read_text(encoding="utf-8")
    require("<!--SNAPSHOT-->" not in body and "项目总览" in body and
            "garden.csv" not in body and '"reports":1' in body, "Private workbench")
    data = json.loads(run("report","--format","html","--day","today","--receipts"))
    report = Path(data["saved"])
    require(digest(report.read_bytes()) == data["sha256"] and "研究报告" in report.read_text(encoding="utf-8"),
            "Daily report")
    require(json.loads(run("compare","../weeks/pairs.json","--json"))["real_drop_fraction"] is None,
            "Simulated data reported as savings")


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
    call(practice,*py,program,"doctor","--deep")
    twin = json.loads(call(root,*py,program,"demo","双席 twin","--duet","--json"))
    require(twin["replay_calls"] == 2 and twin["model_calls"] == 0,"Replay sample")
    call(root,*py,program,"compare","--demo","weeks")
    review = root/twin["folder"]
    beta_paths(review,[*py,program])
    call(practice, *py, program, "panel", "--out", "progress.json")
    json.loads((practice / "progress.json").read_text(encoding="utf-8"))
    require("350" in call(practice, *py, program, "watch", "--samples", "usage.json", "--once"),
            "Missing practice samples")
    call(source, *py, "connect.py", "uninstall", practice)
    require("not installed" in call(source,*py,"connect.py","status",practice), "Removal status")
    require(not program.exists() and (practice / "garden.csv").exists(), "Skill cleanup")
    prefix = root / "安装 dir"
    call(root, *py, source / "install.py", "install", "--prefix", prefix)
    result = json.loads(call(root, *py, prefix / "current.pyz", "demo", "夜花园 A", "--json"))
    require(result["phase"] == "closed" and result["calls"] == 0, "Unexpected demo state")
    project = root / result["folder"]
    beta_paths(review,[*py,prefix/"current.pyz"])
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
        beta_paths(review,[command])
        output = call(project, python, "-IB", "-m", "windyharness", "watch", "--samples", "usage.json", "--once")
        require("模拟" in output and "350" in output, "Invalid counters")
        require("350" not in call(project, command, "watch", "--once").split("用量来源")[-1], "Automatic import")
        audit = json.loads(call(project, command, "audit", result["task"]))
        require(audit["changed"] == [] and audit["check"] == "integrity_only", "Changed evidence")
        call(root, *pip, "uninstall", "-y", "windyharness")
        require(not command.exists() and (project / "garden.csv").exists(), "Unexpected deletion")
    print(f"{version} - ZIP / project skill / zipapp / wheel / source / CLI / audit / handoff / offline preview / replay / board / report / uninstall OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve() / "本地 kit"
        work.mkdir()
        exercise(work)
