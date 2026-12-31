"""可选的 pstack 只读调查入口。离线核对不加载适配器，不访问账户。"""
from importlib.resources import files
from io import BytesIO
from pathlib import Path
import sys
import types
from zipfile import ZipFile

from . import broker, duet
from .store import digest, encode, identifier, read, relative, require

# 仅接受已审查的同一对脚本。适配器自身还核对其本机依赖、隔离、账号和传输回执。
DISPATCH = "f9cd1df19a58fdf02329c21e69899f898c849a392ade87f9e98f5f60fd9d9fc3"
ADAPTER = "313702048936857c7d7211c14b4249810ee0da3b2407553634769040c018bb89"
# 独立发布包内的确切字节，用于没有 Git 的环境。没有自动下载。
PUBLISHED = {"0.2.1": "c62e4b2dfb1f7ab5ff145d55e0a33aec2b3480e9885eb03750bedf336db94f8e"}


def identity(project):
    """绑定本机工作区、调用协议和发行文件，复制的账本只能查看。"""
    info = project.stat()
    modules = files("windyharness").iterdir()
    code = {m.name: digest(m.read_bytes()) for m in modules if m.name.endswith(".py")}
    require("duet.py" in code and "permit.py" in code, "缺少协作模块")
    return digest(encode([str(project), info.st_dev, info.st_ino, code, DISPATCH, ADAPTER]))


def check(path):
    require(path is not None and path.is_absolute() and path.name == "dispatch.py",
            "请指定已核对的 pstack dispatch.py 绝对路径")
    require(sys.platform == "linux" and Path("/usr/bin/bwrap").is_file(),
            "此主机未满足隔离要求，继续使用单席或回放")
    require(digest(read(path, 500000)) == DISPATCH, "pstack 版本不符")
    adapter = path.with_name("gemini.py")
    source = read(adapter, 500000)
    require(digest(source) == ADAPTER, "pstack 适配器摘要不符")
    return source


def client(project, path):
    require(sys.flags.isolated, "请使用 python -IB 启动受信版本")
    source = check(path)
    adapter = types.ModuleType("_wh_verified_pstack")
    adapter.__file__ = str(path.with_name("gemini.py"))
    # 只载入刚刚固定的宿主代码。任何模型答复均走 JSON 协议。
    exec(compile(source, adapter.__file__, "exec"), adapter.__dict__)
    return adapter.ResearchClient(project)


def verify_sources(run, archive, origins):
    if run.plan["classification"] == "synthetic":
        require(archive is None and origins is None, "虚构材料不混用公开出处")
        return {}
    require(run.data and type(origins) is dict and set(origins) == set(run.data) and archive,
            "公开材料须逐项指定已核对的发布包与出处")
    raw = read(Path(archive).absolute(), 8_000_000)
    checksum = digest(raw)
    version = next((v for v,h in PUBLISHED.items() if h == checksum), None)
    require(version, "公开发布包不在已核对的清单中")
    with ZipFile(BytesIO(raw)) as bundle:
        for alias, content in run.data.items():
            origin = origins[alias]
            require(type(origin) is dict and set(origin) == {"path","first","last"}, "出处字段无效")
            name = relative(origin["path"])
            require(Path(name).suffix in (".md",".py",".csv",".txt",".toml",".json") and
                    (name.startswith(("windyharness/","examples/","tests/","docs/")) or
                     name in {"README.md","README.zh-CN.md","PROTOCOL.md","wh.py","install.py"}),
                    "文件不在公开片段允许范围")
            member = f"WindyHarness-{version}/{name}"
            require(member in bundle.namelist(), "出处不存在")
            lines = bundle.read(member).decode().splitlines(keepends=True)
            a,b = origin["first"],origin["last"]
            require(type(a) is int and type(b) is int and 1 <= a <= b <= len(lines)
                    and "".join(lines[a-1:b]) == content, "片段与指定版本逐字不符")
    return dict(release=version, sha256=checksum, origins=origins)


# 分工提示只补充到新计划，保留已有任务的协议摘要。
GUIDE = (" Each call starts fresh. Retain citations, readings, counterexamples and remaining tests in memo."
         " Use 1 to 5 distinct read-only actions. Do not submit programs or repeat requests."
         " Report when ready. Return a report immediately on the final call or a challenge."
         " Mark any missing evidence explicitly.")
ROUTES = {
    "solo": ("solo", "主线程独立实作与复算，保存判据和反例。"),
    "poteto": ("solo", "按检查点推进到可验收结果，遇阻记录失败并继续独立步骤。"),
    "swarm": ("solo", "按独立文件与验证方法拆分，先 claim 再 finish，主线程整合。"),
    "arena": ("blind", "双方独立封存，交换后用本地判别试验处理分歧。"),
    "interrogate": ("blind", "先检查前提、缺失条件和反例，再提出可证伪的质询。"),
    "engineering": ("engineering", "主线程实现，第二席从可观察结果反向核对，主线程复验。"),
    "research": ("research", "独立调查证据与反例，按原始判据裁定并保留未决。"),
}


def plan(spec, route, *, external=False, limit=4):
    require(type(spec) is dict and set(spec) == {"goal","revision","classification","files"},
            "计划需要 goal、revision、classification 和 files")
    mode, primary = ROUTES[route]
    require(spec["classification"] in ("synthetic","public") and type(spec["files"]) is list,
            "请核对材料类型与清单")
    require(bool(spec["files"]) == (mode in ("engineering","research")), "该分工与材料范围不符")
    require(not external or mode != "solo", "单席只在本地进行")
    require(type(limit) is int and 1 <= limit <= 4, "每题限 1 至 4 次")
    identifier(spec["revision"])
    broker.clean(spec["goal"])
    config = dict(spec, route=route, mode=mode, transport="agy" if external else "replay")
    if mode != "solo":
        assignment = duet.ROLES[mode][1]
        if route == "interrogate":
            assignment += " Focus on hidden assumptions and a test that can refute each one."
        if mode != "blind":
            assignment += GUIDE
        config.update(second_task=assignment, step_limit=limit, challenge_limit=1)
    return dict(plan=config, primary=primary, route=route, sent=0)
