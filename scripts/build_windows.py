"""在临时目录中构建带中文说明和许可证的 Windows 便携包。"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from importlib.metadata import distribution
from pathlib import Path

from tracker.config import DEFAULTS, LANDSCAPES

ROOT = Path(__file__).resolve().parents[1]
APP = "屏幕使用时间"
PROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
VERSION = re.search(r'^version\s*=\s*"([\d.]+)"', PROJECT, flags=re.M)[1]
FOLDER = f"{APP}-风景版-{VERSION}"
ICON = "horizon.ico"
ASSETS = (ICON, "horizon.png", *(f"{name}.png" for name in LANDSCAPES))
PACKAGES = (
    "matplotlib", "numpy", "pillow", "contourpy", "cycler", "fonttools", "kiwisolver",
    "packaging", "pyparsing", "python-dateutil", "six", "setuptools", "pyinstaller",
)


def version_info():
    """保持资源管理器中显示的版本与 pyproject.toml 一致，兼容 Python 3.10。"""
    version = VERSION
    parts = (*map(int, version.split(".")), 0)
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('080404B0', [
    StringStruct('FileDescription', '{APP} · Focus Time'),
    StringStruct('FileVersion', '{version}'),
    StringStruct('InternalName', 'focus-time-tracker'),
    StringStruct('OriginalFilename', '{APP}.exe'),
    StringStruct('ProductName', '{APP}'),
    StringStruct('ProductVersion', '{version}')
  ])]), VarFileInfo([VarStruct('Translation', [2052, 1200])])])"""


def freeze(work: Path):
    version = work / "version.txt"
    version.write_text(version_info(), encoding="utf-8")
    args = [
        sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx",
        "--log-level", "WARN", "--name", APP, "--version-file", str(version),
        "--specpath", str(work), "--distpath", str(work / "dist"),
        "--workpath", str(work / "build"), "--icon", str(ROOT / "assets" / ICON),
        "--hidden-import", "matplotlib.backends.backend_tkagg",
    ]
    for asset in ASSETS:
        args.extend(["--add-data", f"{ROOT / 'assets' / asset}{os.pathsep}assets"])
    subprocess.run([*args, str(ROOT / "launcher.py")], check=True, cwd=ROOT)
    return work / "dist" / APP


def notices():
    """只带入当前构建环境中对应依赖的许可文本和版本。"""
    yield Path(sys.base_prefix) / "LICENSE.txt", "Python-LICENSE.txt"
    for name in PACKAGES:
        pkg = distribution(name)
        for file in pkg.files or ():
            if (file.parts[0].endswith(".dist-info")
                    and file.name.lower().startswith(("license", "copying", "notice"))):
                yield pkg.locate_file(file), f"{name}-{pkg.version}/{file.name}"


def write_archive(bundle: Path, target: Path):
    """仅使用全新构建的 exe 和运行库。排除工作目录中的设置、数据库和个人规则。"""
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.write(bundle / f"{APP}.exe", f"{FOLDER}/{APP}.exe")
        for file in sorted((bundle / "_internal").rglob("*")):
            if file.is_file():
                archive.write(file, Path(FOLDER) / file.relative_to(bundle))
        for name in ("game_rules.json", "LICENSE"):
            archive.write(ROOT / name, f"{FOLDER}/{name}")
        guide = (ROOT / "docs/使用说明.txt").read_text(encoding="utf-8")
        archive.writestr(f"{FOLDER}/使用说明.txt", guide.replace("\n", "\r\n").encode("utf-8-sig"))
        archive.writestr(f"{FOLDER}/config.json", json.dumps(DEFAULTS, ensure_ascii=False, indent=2))
        for file, name in notices():
            archive.write(file, f"{FOLDER}/licenses/{name}")

    with zipfile.ZipFile(target) as archive:
        archive.getinfo(f"{FOLDER}/{APP}.exe")
        for asset in ASSETS:
            info = archive.getinfo(f"{FOLDER}/_internal/assets/{asset}")
            if not info.file_size:
                raise ValueError(f"程序资源为空 {asset}")
        if any(n.lower().endswith((".db", ".db-wal", ".db-shm", ".lock", ".guard", ".log",
                                   "category_overrides.json")) for n in archive.namelist()):
            raise ValueError("构建目录包含用户数据文件，未发布便携包")
        if bad := archive.testzip():
            raise ValueError(f"ZIP 校验失败 {bad}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / f"{FOLDER}.zip")
    output = parser.parse_args().output.resolve()
    if sys.platform != "win32":
        parser.error("请在 Windows 上构建")
    if output.suffix.lower() != ".zip" or output.exists():
        parser.error("请通过 --output 指定一个未占用的 .zip 路径")
    output.parent.mkdir(parents=True, exist_ok=True)
    # 将临时产物留在同一卷，最终的 rename 在 Windows 上不会覆盖其他文件。
    with tempfile.TemporaryDirectory(prefix="focus-build-", dir=output.parent) as temp:
        work = Path(temp)
        bundle = freeze(work)
        archive = work / "release.zip"
        write_archive(bundle, archive)
        archive.rename(output)
    print(f"已生成并校验 {output} ({output.stat().st_size / 2**20:.1f} MiB)")


if __name__ == "__main__":
    main()
