"""本地存储。按项目隔离，原子替换，写操作用文件锁串行化。"""
from contextlib import contextmanager
import errno
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time


def require(condition, message):
    if not condition:
        raise ValueError(message)


# 对所有平台使用同一组可移植记录名，跨机解包不能出现设备、数据流或尾点别名。
_DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:LPT|COM)[1-9¹²³]", re.I)


def _component(name):
    return (bool(name) and not name.endswith((" ", ".")) and
            not re.search(r'[\x00-\x1f<>:"/\\|?*]', name) and
            not _DEVICE.fullmatch(name.partition(".")[0].rstrip(" ")))


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][\w-]{0,79}", value)
            and _component(value),
            "需要短标识，首字符限英数")
    return value


def nonempty(value):
    return isinstance(value, str) and value.strip() and "\x00" not in value


def digest(raw):
    return sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode()


def parse(raw):
    def unique(items):
        obj = dict(items)
        require(len(items) == len(obj), "JSON 重复字段")
        return obj

    def invalid(_):
        raise ValueError("非有限数字")

    def finite(value):
        number = float(value)
        require(math.isfinite(number), "非有限数字")
        return number

    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid, parse_float=finite)


def relative(name):
    require(nonempty(name) and all(_component(part) for part in name.split("/")),
            "需可移植的项目相对路径，子目录用 / 分隔")
    return name


def _local(path):
    if os.name == "nt":
        require(path.is_absolute() and re.fullmatch(r"[A-Za-z]:", path.drive) and
                all(_component(p) for p in path.parts[1:]), "需受信的本地 Windows 文件路径")
        # resolve 可识别符号链接与目录联接，另拒绝其余已有重解析点。
        for part in (path, *path.parents):
            try:
                attrs = part.lstat().st_file_attributes
            except FileNotFoundError:
                continue
            require(not attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT, "禁止使用重解析点")
    require(path.resolve() == path, "路径含链接或别名")


def safe_dir(path):
    _local(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    _local(path)
    require(path.is_dir(), "目录无效")
    return path


def regular(path):
    _local(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "仅接受无链接的常规文件")
    return info


def signature(info):
    # Windows 上 Python 3.12 起路径和句柄的 ctime 可能分别表示创建与变更时间。
    # 比较同一语义的创建时间。内容是否改变仍由写入时间、大小和独立重读检查。
    if os.name == "nt" and hasattr(info, "st_birthtime_ns"):
        stamp = info.st_birthtime_ns
    else:
        stamp = info.st_ctime_ns
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, stamp]


def _open_read(root, name):
    path = root / name
    if os.name == "nt":
        return os.open(path, os.O_RDONLY | os.O_BINARY)
    # POSIX 逐级 openat 禁止跟随链接。目录句柄可在取得文件句柄后释放。
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in name.split("/")[:-1]:
            sub = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = sub
        return os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    finally:
        os.close(fd)


@contextmanager
def opened(root, name, *, growing=False):
    """检查实际打开的文件，默认拒绝变动。仅活动日志允许追加，读取上限由调用方固定。"""
    path = root / relative(name)
    before = regular(path)
    with os.fdopen(_open_read(root, name), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(os.path.samestat(info, before) and info.st_nlink == 1, "打开期间文件被替换")
        if not growing:
            require(signature(info) == signature(before), "打开期间文件变化")
        yield stream
        after = regular(path)
        if growing:
            require(os.path.samestat(info, after) and after.st_size >= info.st_size >= before.st_size,
                    "源日志被替换或截断")
        else:
            require(signature(after) == signature(before), "读取期间文件变化")
            if os.name == "nt":
                # 同一个句柄内仍可比较变更时间，避免忽略打开后的元数据变化。
                require(os.fstat(stream.fileno()).st_ctime_ns == info.st_ctime_ns, "读取期间文件变化")


def read(path, limit=None):
    with opened(path.parent, path.name) as f:
        if limit is None:
            return f.read()
        data = f.read(limit + 1)
        require(len(data) <= limit, "文件过大，请先就地汇总")
        return data


def load(path):
    return parse(read(path))


def _replace(tmp, path):
    # Windows 读者短暂持有旧 head 时可能不共享删除权。最多等 250 ms，持久拒绝仍报错。
    for attempt in range(11):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32) or attempt == 10:
                raise
            time.sleep(0.025)


def atomic(path, raw, *, new=False):
    require(_component(path.name), "目标文件名不可移植")
    directory = safe_dir(path.parent)
    if os.path.lexists(path):
        regular(path)
        require(not new, "拒绝覆盖已有文件")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        try:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            if new and os.name == "nt":
                os.rename(tmp.name, path)  # Windows rename 遇到已存在目标必定失败。
            elif new:
                os.link(tmp.name, path)
                os.unlink(tmp.name)
            else:
                _replace(tmp.name, path)
            if os.name != "nt":
                fd = os.open(directory, os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        finally:
            # Windows 未关闭临时文件时不能删除，写盘失败也须先关句柄。
            tmp.close()
            Path(tmp.name).unlink(missing_ok=True)


def _private(path):
    require(path.is_dir(), "工作目录无效")
    # Windows 继承个人目录 ACL，st_mode 与 getuid 不能证明访问权限。
    if os.name != "nt":
        info = path.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077,
                "请检查本项目工作目录的属主和权限")


def existing(project):
    """只读查询不创建工作区、锁或忽略文件。"""
    path = project.resolve() / "private/pstack/windy-v1"
    _local(path)
    if not path.exists():
        return None
    _private(path)
    require(read(path / ".gitignore") == b"*\n", "请恢复私有目录的忽略设置")
    return path


@contextmanager
def _lease(path, *, writer, blocking):
    flags = os.O_RDWR | os.O_CREAT if writer else os.O_RDONLY
    if not writer or os.path.lexists(path):
        regular(path)
    if os.name == "nt":
        import msvcrt
        flags |= os.O_BINARY
    else:
        import fcntl
        flags |= os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags, 0o600)
    try:
        require(os.path.samestat(regular(path), os.fstat(fd)), "锁文件被替换")
        if os.name == "nt":
            # 锁定第一个字节，允许超过 EOF，无需为探测写入数据。
            mode = msvcrt.LK_NBLCK if writer else msvcrt.LK_NBRLCK
            while True:
                try:
                    msvcrt.locking(fd, mode, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    if not blocking:
                        yield False
                        return
                    time.sleep(0.025)
            try:
                yield True
            finally:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            mode = fcntl.LOCK_EX if writer else fcntl.LOCK_SH
            try:
                fcntl.flock(fd, mode | (0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError:
                yield False
                return
            yield True
    finally:
        os.close(fd)


def writer_active(folder):
    """单次非阻塞探测。锁仅说明存在写者，不说明远端是否已收件。"""
    with _lease(folder / ".lock", writer=False, blocking=False) as acquired:
        return not acquired


def store(project):
    path = project.resolve()
    for part in ("private", "pstack", "windy-v1"):
        path = safe_dir(path / part)
    _private(path)
    ignore = path / ".gitignore"
    # 首次并发创建时其他读者不能看到原子提交中的临时硬链接。
    with locked(path):
        if not os.path.lexists(ignore):
            atomic(ignore, b"*\n", new=True)
        require(read(ignore) == b"*\n", "请恢复私有目录的忽略设置")
    return path


@contextmanager
def locked(folder, blocking=True):
    path = safe_dir(folder) / ".lock"
    with _lease(path, writer=True, blocking=blocking) as acquired:
        require(acquired, "工作已被领取，请核对状态")
        yield


class Journal:
    """按序校验每个事件和附件。检测无意修改，不提供抵抗同用户重写整库的认证。"""
    def __init__(self, folder):
        self.folder = safe_dir(folder)
        self.events = []
        self.head = None
        self.log = safe_dir(folder / "audit")
        head = folder / "head"
        if os.path.lexists(head):
            self.head = read(head).decode()
        else:
            require(not any(self.log.glob("*.json")), "缺少审计链头，禁止重发")
        cursor = self.head
        while cursor is not None:
            require(isinstance(cursor, str) and re.fullmatch(r"[a-f0-9]{64}", cursor), "审计索引无效")
            raw = read(self.log / (cursor + ".json"))
            event = parse(raw)
            require(digest(raw) == cursor, "审计链已损坏")
            if "path" in event:
                require(digest(read(folder / relative(event["path"]))) == event["sha256"],
                        "已封存附件变化")
            self.events.append(event)
            cursor = event["previous"]
        self.events.reverse()

    def add(self, kind, *, area=None, data=None, **meta):
        event = dict(kind=kind, previous=self.head, at=time.time_ns(), **meta)
        if area:
            body = encode(data)
            name = f"{identifier(area)}/{digest(body)}.json"
            path = self.folder / name
            if not path.exists():
                atomic(path, body, new=True)
            require(read(path) == body, "附件内容冲突")
            event.update(path=name, sha256=digest(body))
        raw = encode(event)
        self.head = digest(raw)
        atomic(self.log / (self.head + ".json"), raw, new=True)
        atomic(self.folder / "head", self.head.encode())
        self.events.append(event)
        return event

    def items(self, kind):
        return [e for e in self.events if e["kind"] == kind]

    def body(self, event):
        data = read(self.folder / relative(event["path"]))
        require(digest(data) == event["sha256"], "附件摘要不匹配")
        return parse(data)
