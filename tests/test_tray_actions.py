"""以模拟的 Windows 消息 API 验证托盘动作，不注册托盘图标或弹出菜单。"""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tracker import tray


@pytest.mark.parametrize("running,label", [(True, "暂停记录"), (False, "恢复记录")])
def test_tray_toggle_uses_live_state(monkeypatch, running, label):
    menu = Mock()
    menu.CreatePopupMenu.return_value = 12
    menu.TrackPopupMenu.return_value = tray.ID_TOGGLE
    monkeypatch.setattr(tray, "user32", menu)
    toggle = Mock()
    monkeypatch.setitem(tray._state, "on_toggle", toggle)
    monkeypatch.setitem(tray._state, "is_tracking", lambda: running)
    tray._show_menu(45)
    menu.AppendMenuW.assert_any_call(12, tray.MF_STRING, tray.ID_TOGGLE, label)
    menu.DestroyMenu.assert_called_once_with(12)
    toggle.assert_called_once_with()


def test_silent_launch_does_not_wake_running_dashboard(monkeypatch):
    messages = SimpleNamespace(FindWindowExW=Mock(return_value=12), PostMessageW=Mock(return_value=1))
    monkeypatch.setattr(tray, "user32", messages)
    assert tray.wake_existing_instance(silent=True)
    messages.PostMessageW.assert_not_called()
    assert tray.wake_existing_instance()
    messages.PostMessageW.assert_called_once_with(12, tray.WM_TRAY, 1, tray.WM_LBUTTONUP)


def test_focus_notification_updates_existing_icon(monkeypatch):
    shell = Mock()
    monkeypatch.setattr(tray, "shell32", shell)
    monkeypatch.setitem(tray._state, "hwnd", None)
    assert not tray.notify("标题", "完成")
    shell.Shell_NotifyIconW.assert_not_called()
    monkeypatch.setitem(tray._state, "hwnd", 7)
    assert tray.notify("标题", "完成")
    action, ptr = shell.Shell_NotifyIconW.call_args.args
    data = ptr._obj
    assert action == tray.NIM_MODIFY
    assert data.hWnd == 7 and data.uID == 1 and data.uFlags == tray.NIF_INFO
    assert (data.szInfoTitle, data.szInfo) == ("标题", "完成")


def test_clicking_focus_notification_reopens_dashboard(monkeypatch):
    on_open = Mock()
    monkeypatch.setitem(tray._state, "on_open", on_open)
    monkeypatch.setattr(tray, "user32", Mock())
    assert tray._wnd_proc(7, tray.WM_TRAY, 1, 0x0405) == 0  # NIN_BALLOONUSERCLICK
    on_open.assert_called_once_with()
