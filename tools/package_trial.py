"""从审过的 RELEASE.txt 逐一读取源文件，附本地 wheel 和 SHA-256 清单。
python -IB tools/package_trial.py EMPTY_DIRECTORY。拒绝覆盖，构建前仍需人工审查。
"""
import argparse
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build_wheel import assemble
from windyharness import __version__
from windyharness.store import digest, read, relative, require


def sources():
    names = read(ROOT / "RELEASE.txt").decode().splitlines()
    require(names == sorted(names) and len(set(n.casefold() for n in names)) == len(names),
            "Check duplicate or unordered members")
    files = {}
    for name in names:
        parts = relative(name).casefold().split("/")
        require(not set(parts) & {"private", ".git", ".venv", "__pycache__", "wheels"}
                and not parts[-1].endswith((".pyc", ".env", ".log", ".jsonl")), "Private file")
        data = read(ROOT / name)
        require("\x00" not in data.decode("utf-8"), "Expected text")
        files[name] = data
    return files


def make(dest):
    files = sources()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            wheel = assemble(tmp, files.__getitem__)
        except KeyError as exc:
            raise ValueError(f"Missing wheel input in approved sources: {exc}") from None
        files["wheels/" + wheel] = (Path(tmp) / wheel).read_bytes()
    files["SHA256SUMS"] = "".join(f"{digest(data)}  {path}\n" for path, data in sorted(files.items())).encode()
    folder = f"WindyHarness-{__version__}"
    dest.mkdir(parents=True, exist_ok=True)
    require(not any(dest.iterdir()), "Choose an empty output directory")
    path = dest / (folder + ".zip")
    with ZipFile(path, "x") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(folder + "/" + name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
    checksum = f"{digest(path.read_bytes())}  {path.name}\n"
    with (dest / "SHA256SUMS").open("x", encoding="ascii", newline="\n") as f:
        f.write(checksum)
    print(checksum, end="")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    try:
        make(parser.parse_args().output)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
