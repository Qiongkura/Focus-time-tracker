"""测试发布清单，无需安装 PyInstaller 或启动打包程序。"""
from __future__ import annotations

import json
import os
import zipfile
from unittest.mock import Mock

import pytest

from scripts import build_windows as build
from tracker.config import DEFAULTS, LANDSCAPES

REQUIRED_ASSETS = ("horizon.ico", "horizon.png", *(f"{name}.png" for name in LANDSCAPES))


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "notices", lambda: [])
    root = tmp_path / "bundle"
    assets = root / "_internal" / "assets"
    assets.mkdir(parents=True)
    for name in REQUIRED_ASSETS:
        (assets / name).write_bytes(b"test icon")
    (root / f"{build.APP}.exe").write_bytes(b"dummy")
    return root


def test_freeze_passes_new_icon_and_all_landscapes(tmp_path, monkeypatch):
    run = Mock()
    monkeypatch.setattr(build.subprocess, "run", run)
    build.freeze(tmp_path)
    args = run.call_args.args[0]
    assert args[args.index("--icon") + 1] == str(build.ROOT / "assets/horizon.ico")
    files = {args[i + 1] for i, option in enumerate(args) if option == "--add-data"}
    assert files == {f"{build.ROOT / 'assets' / name}{os.pathsep}assets" for name in REQUIRED_ASSETS}
    assert build.FOLDER == f"{build.APP}-风景版-{build.VERSION}"
    assert build.VERSION in build.version_info()


def test_zip_only_includes_defaults_and_allowed_files(tmp_path, bundle):
    for name in ("config.json", "category_overrides.json", "usage.db", "secret.csv"):
        (bundle / name).write_text("private", encoding="utf-8")
    target = tmp_path / "test.zip"
    build.write_archive(bundle, target)
    with zipfile.ZipFile(target) as archive:
        assert json.loads(archive.read(f"{build.FOLDER}/config.json")) == DEFAULTS
        for name in REQUIRED_ASSETS:
            assert archive.getinfo(f"{build.FOLDER}/_internal/assets/{name}").file_size
        assert not any(n.endswith(("usage.db", "category_overrides.json", "secret.csv"))
                       for n in archive.namelist())
        assert "恢复备份" in archive.read(f"{build.FOLDER}/使用说明.txt").decode("utf-8-sig")
    with pytest.raises(FileExistsError):
        build.write_archive(bundle, target)


def test_archive_rejects_database_inside_runtime(tmp_path, bundle):
    (bundle / "_internal/usage.db").write_bytes(b"secret")
    with pytest.raises(ValueError, match="用户数据"):
        build.write_archive(bundle, tmp_path / "test.zip")


@pytest.mark.parametrize("asset", REQUIRED_ASSETS)
def test_archive_checks_each_required_resource(tmp_path, bundle, asset):
    (bundle / "_internal" / "assets" / asset).write_bytes(b"")
    with pytest.raises(ValueError, match=asset):
        build.write_archive(bundle, tmp_path / "test.zip")
