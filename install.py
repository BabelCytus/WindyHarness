"""Install, roll back or remove the offline zipapp under a dedicated, user-owned prefix."""
import argparse
from base64 import b64decode, b64encode
from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from windyharness.store import atomic, digest, encode, load, read, require, safe_dir

MODULES = """__init__ __main__ store context usage dashboard cli duet broker jobs
sandbox benchmark parcel demo watch doctor workspace board bridge permit recovery memory comparison reports printout""".split()
RESOURCES = ["windyharness/workbench.html"]
STATE = ".windyharness.json"
NAMES = ("current.pyz", "previous.pyz")
ACTIONS = ("install", "rollback", "uninstall")


def write_member(archive, name, data):
    # 固定 ZIP 元数据并原样存储小文件，避免系统压缩库差异让同一构建产生两种摘要。
    item = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    item.create_system = 3
    item.external_attr = 0o100644 << 16
    archive.writestr(item, data, compress_type=ZIP_STORED)


def package():
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        # 直接运行归档内的包，避免把安装前缀加入模块搜索路径。
        write_member(archive, "__main__.py",
                     "from windyharness.cli import main\nraise SystemExit(main())\n")
        for module in MODULES:
            name = f"windyharness/{module}.py"
            write_member(archive, name, read(ROOT / name))
        for name in RESOURCES:
            write_member(archive, name, read(ROOT / name))
    return output.getvalue()


@contextmanager
def exclusive(prefix):
    safe_dir(prefix)
    if os.name == "nt":
        from windyharness.store import locked
        with locked(prefix):
            yield
        return

    # POSIX 与旧安装器共用目录锁，以免迁移期间两版同时改动入口。
    import fcntl
    info = prefix.stat()
    require(info.st_uid == os.getuid() and not info.st_mode & 0o022,
            "prefix must be owned by the caller and not writable by others")
    fd = os.open(prefix, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def binary(path, managed, legacy):
    if not os.path.lexists(path):
        return None
    if not managed or path.is_symlink():
        require(legacy and os.name == "posix" and path.is_symlink(), "refusing unmanaged installation")
        name = os.readlink(path)
        require(re.fullmatch(r"wh-[a-f0-9]{64}\.pyz", name), "invalid legacy target")
        body = read(path.parent / name)
        require(name == f"wh-{digest(body)}.pyz", "modified legacy target")
        return body
    return read(path)


def hashes(bodies):
    return [digest(body) if body is not None else None for body in bodies]


def publish(path, body):
    if body is None:
        path.unlink(missing_ok=True)
    elif path.is_symlink():
        # 只替换已核实的旧入口。保留旧版按摘要命名的归档以便查证。
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            tmp = Path(folder) / "entry"
            atomic(tmp, body)
            os.replace(tmp, path)
    else:
        atomic(path, body, new=not path.exists())


def complete(prefix, state, bodies, paired=None):
    """中断后只接受三个合法落点。先换备用，再换当前，最后写入稳定摘要。"""
    require(set(state) == {"hashes", "action", "legacy", "payload", "target"}
            and isinstance(state["payload"], str), "invalid transaction format")
    before = state["hashes"]
    action = state["action"]
    target = None if action == "uninstall" else b64decode(state["payload"], validate=True)
    require(action in ACTIONS and isinstance(before, list) and len(before) == 2,
            "invalid install transaction")
    active = digest(target) if target is not None else None
    require(active == state["target"] and (target or action == "uninstall"),
            "modified target in install transaction")
    require(action != "rollback" or (active and active == before[1]), "invalid fallback")
    fallback = before[0] if target is not None else None
    after = [active, fallback]
    actual = hashes(bodies)
    require(actual in (before, [before[0], fallback], after), "unexpected change during install")
    if actual != after:
        if actual[1] != fallback or (prefix / NAMES[1]).is_symlink():
            publish(prefix / NAMES[1], bodies[0] if fallback else None)
        publish(prefix / NAMES[0], target)
    if paired is not None:
        # 项目技能的说明文件在外层更新，先让外层记录最终版本，再提交程序摘要。
        paired(after)
    if target is None:
        (prefix / STATE).unlink()
        return "removed managed binaries, retained project records"
    atomic(prefix / STATE, encode({"hashes": after}))
    return f"{prefix / NAMES[0]} -> {active}"


def manage(prefix, action, *, paired=None):
    require(action in ACTIONS, "invalid action")
    require(not prefix.drive or prefix.is_absolute(), "drive-relative prefix")
    prefix = prefix.absolute()
    require(".." not in prefix.parts and prefix.resolve() == prefix,
            "use a dedicated prefix without links or traversal")
    if not prefix.exists() and action == "uninstall":
        return "nothing installed"
    with exclusive(prefix):
        path = prefix / STATE
        managed = os.path.lexists(path)
        state = load(path) if managed else {}
        require(isinstance(state, dict), "invalid install state")
        pending = "action" in state
        legacy = not managed or (pending and state.get("legacy") is True)
        bodies = [binary(prefix / name, managed, legacy) for name in NAMES]
        if pending:
            # 仅重试同一命令。异名操作不能代为卸载，重试回滚也不能切换两次。
            require(state["action"] in ACTIONS, "invalid pending action")
            require(action == state["action"], f"unfinished {state['action']}, retry that action first")
            result = complete(prefix, state, bodies, paired)
            return f"recovered {action}, {result}. Check version before another action."
        current, previous = bodies
        require(current is not None or previous is None, "missing current binary")
        observed = hashes(bodies)
        if managed:
            require(current is not None and state == {"hashes": observed}, "modified installation")
        if action == "uninstall":
            if current is None:
                return "nothing installed"
            target = None
        elif action == "rollback":
            require(previous and previous != current, "no distinct previous version")
            target = previous
        else:
            target = package()
            if target == current:
                return f"{prefix / NAMES[0]} -> {observed[0]}"

        # 事务期间暂存目标字节。即使回滚时备用刚被替换，仍能恢复目标版本。
        state = dict(hashes=observed, action=action, legacy=legacy,
                     target=digest(target) if target else None,
                     payload=b64encode(target or b"").decode("ascii"))
        atomic(path, encode(state), new=not managed)
        return complete(prefix, state, bodies, paired)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--prefix", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        print(manage(args.prefix, args.action))
    except (OSError, ValueError) as e:
        sys.exit(str(e))
