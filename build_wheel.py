"""只用标准库实现本项目的 PEP 517 wheel 钩子。用 pip wheel --no-index . 构建。
成员固定，按路径排序，时间固定。即使项目旁已有本地研究账本也不会打包。
"""
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from install import MODULES
from windyharness import __version__
from windyharness.store import read

ROOT = Path(__file__).resolve().parent


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    return assemble(wheel_directory, lambda name: read(ROOT / name))


def assemble(wheel_directory, source):
    # 试用包传入允许清单的内存快照，构建期间不得再次从磁盘取模块。
    meta = tomllib.loads(source("pyproject.toml").decode())["project"]
    if meta["version"] != __version__ or meta["name"] != "windyharness":
        raise ValueError("Distribution and package versions must agree")
    base = f"windyharness-{__version__}"
    info = base + ".dist-info"
    files = {f"windyharness/{m}.py": source(f"windyharness/{m}.py") for m in MODULES}
    for name in ("LICENSE", "NOTICE.md", "notices/agy-auto-context-MIT.txt", "notices/pstack-MIT.txt"):
        files[f"{info}/{name}"] = source(name)
    files[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.4\nName: {meta['name']}\nVersion: {__version__}\n"
        f"License-Expression: {meta['license']}\n"
        f"Summary: {meta['description']}\nRequires-Python: {meta['requires-python']}\n\n"
    ).encode()
    files[f"{info}/WHEEL"] = (
        b"Wheel-Version: 1.0\nGenerator: WindyHarness\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    entry = meta["scripts"]["windyharness"]
    files[f"{info}/entry_points.txt"] = f"[console_scripts]\nwindyharness = {entry}\n".encode()
    records = []
    for path, data in sorted(files.items()):
        checksum = urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
        records.append(f"{path},sha256={checksum},{len(data)}\n")
    records.append(f"{info}/RECORD,,\n")
    files[f"{info}/RECORD"] = "".join(records).encode()
    name = f"{base}-py3-none-any.whl"
    with ZipFile(Path(wheel_directory) / name, "w") as wheel:
        for path, data in sorted(files.items()):
            item = ZipInfo(path)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            wheel.writestr(item, data, compress_type=ZIP_DEFLATED)
    return name
