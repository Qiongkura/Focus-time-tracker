"""GUI 测试只使用临时数据。不接触采集进程、真实窗口信息、托盘或注册表。"""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def gui_app(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    pytest.importorskip("matplotlib")
    from tracker import overrides
    from tracker.app import ScreenTimeApp
    from tracker.config import DEFAULTS
    from tracker.db import UsageDB
    from tracker.ui import settings_page

    for name in ("_spawn_background", "_setup_tray", "_preview_window"):
        monkeypatch.setattr(ScreenTimeApp, name, lambda self: None)
    monkeypatch.setattr(ScreenTimeApp, "_is_autostart_enabled", staticmethod(lambda: False))
    monkeypatch.setattr(ScreenTimeApp, "_set_autostart", staticmethod(lambda value: None))
    monkeypatch.setattr(settings_page, "project_root", lambda: tmp_path)
    monkeypatch.setattr(overrides, "project_root", lambda: tmp_path)
    monkeypatch.setattr(overrides, "_cache", None)
    monkeypatch.setattr(overrides, "_mtime", None)

    # Windows 上反复创建 Tcl 解释器可能瞬时加载失败。仅重试根窗口自身，
    # 后续控件的初始化错误必须报告为失败。
    original_init = tk.Tk.__init__

    def init_tk(root, *args, **kwargs):
        for attempt in range(3):
            try:
                return original_init(root, *args, **kwargs)
            except tk.TclError as exc:
                if "display" in str(exc).lower():
                    pytest.skip(f"没有可用显示设备：{exc}")
                if attempt == 2:
                    raise
                time.sleep(.2)

    monkeypatch.setattr(tk.Tk, "__init__", init_tk)
    cfg = dict(DEFAULTS, data_dir=str(tmp_path / "data"), exclude_processes=[])
    with UsageDB(tmp_path / "usage.db") as db:
        app = ScreenTimeApp(db, cfg, tmp_path / "reports")
        errors = []
        app.root.report_callback_exception = lambda kind, exc, trace: errors.append(exc)
        try:
            yield app
        finally:
            app.shutdown()
        assert not errors, errors
