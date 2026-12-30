"""Linux 上按摘要单独批准的短程序。禁止网络、派生进程、主目录挂载和扩大权限。"""
from pathlib import Path
import subprocess
import sys
import tempfile

from .store import relative, require

# 在隔离后的解释器内装载过滤器。只保留标准库导入与纯数值计算所需系统调用。
BOOT = r"""
import ctypes as c, errno, os, resource, sys
for name, value in (("CPU", 3), ("AS", 192*1024*1024), ("NOFILE", 32),
                    ("FSIZE", 32768), ("CORE", 0), ("NPROC", 0)):
    resource.setrlimit(getattr(resource, "RLIMIT_"+name), (value, value))
os.nice(15)
lib = c.CDLL("libseccomp.so.2")
lib.seccomp_init.restype = c.c_void_p
ctx = c.c_void_p(lib.seccomp_init(0x00050000 | errno.EPERM))
if not ctx: sys.exit(121)
names = '''read write close fstat newfstatat fstatfs statx stat lstat lseek
getdents64 getcwd readlink readlinkat openat access faccessat fcntl ioctl pread64
brk mmap munmap mprotect mremap madvise exit exit_group futex getrandom
rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack getpid gettid
getuid geteuid getgid getegid clock_gettime clock_getres gettimeofday
getrusage sched_getaffinity'''
for name in names.split():
    nr = lib.seccomp_syscall_resolve_name(name.encode())
    if nr >= 0 and lib.seccomp_rule_add(ctx, 0x7fff0000, nr, 0): sys.exit(122)
if lib.seccomp_load(ctx): sys.exit(123)
exec(compile(sys.stdin.buffer.read(), "<proposal>", "exec"), {"__name__":"__main__"})
"""


def run(program, data):
    require(sys.platform == "linux", "仅支持 Linux 上的隔离执行，未运行程序")
    require(Path("/usr/bin/bwrap").is_file(), "缺少系统 Bubblewrap，未运行程序")
    python = Path("/usr/bin/python3").resolve(strict=True)
    require(python.parent == Path("/usr/bin") and python.name.startswith("python3."), "需 Linux 系统 Python 3")
    stdlib = "/usr/lib/" + python.name
    lib = next(Path("/usr/lib").glob("*-linux-gnu/libseccomp.so.2"), None)
    require(lib, "未找到系统 libseccomp")
    libs = str(lib.parent)
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as out:
        for name, text in data.items():
            path = Path(tmp) / relative(name)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        args = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-all", "--new-session",
                "--cap-drop", "ALL", "--clearenv", "--ro-bind", str(python), "/bin/python",
                "--ro-bind", stdlib, stdlib, "--ro-bind", libs, libs, "--symlink", "usr/lib", "/lib",
                "--ro-bind", tmp, "/data", "--chdir", "/data"]
        if Path("/usr/lib64").exists():
            args += ["--ro-bind", "/usr/lib64", "/usr/lib64", "--symlink", "usr/lib64", "/lib64"]
        args += ["--remount-ro", "/", "--", "/bin/python", "-ISB", "-c", BOOT]
        try:
            result = subprocess.run(args, env={}, cwd=tmp, input=program.encode(), stdout=out,
                                    stderr=subprocess.DEVNULL, timeout=7)
        except subprocess.TimeoutExpired:
            return dict(ok=False, reason="timeout")
        out.seek(0)
        raw = out.read(32769)
        if result.returncode or len(raw) >= 32768 or not raw.strip():
            return dict(ok=False, reason="isolation_or_execution_failed", code=result.returncode)
        return dict(ok=True, stdout=raw.decode())
