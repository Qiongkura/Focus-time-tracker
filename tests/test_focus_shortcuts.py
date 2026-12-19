"""直接触发绑定的回调，不创建窗口或写入配置。"""
from unittest.mock import Mock

import pytest

from tracker.ui.app_shell import ShellMixin
from tracker.ui.focus_view import FocusView


@pytest.mark.parametrize("page,focused,can_save", [
    ("home", False, False),
    ("records", False, False),
    ("categories", False, False),
    ("stats", False, False),
    ("settings", False, True),
    ("settings", True, False),
])
def test_all_pages_switch_scenery_but_only_visible_settings_can_save(page, focused, can_save):
    app = ShellMixin()
    app.root = Mock()
    app.nav_buttons = {}
    app._dismiss_calendar = Mock()
    app._save_settings = Mock()
    app._change_scene = Mock()
    app.focus_view = Mock(visible=focused)
    app.current_page = page
    app._bind_shortcuts()
    callbacks = {call.args[0]: call.args[1] for call in app.root.bind.call_args_list}
    callbacks["<Control-s>"](None)
    callbacks["<Control-l>"](None)
    assert app._save_settings.called == can_save
    app._change_scene.assert_called_once_with()


def test_scene_save_failure_moves_existing_feedback_above_focus(monkeypatch):
    label = Mock()
    monkeypatch.setattr("tracker.ui.app_shell.tk.Label", label)
    app = ShellMixin()
    app.root = Mock()
    app.main = Mock()
    app.horizon = Mock()
    app.focus_view = Mock(visible=False)
    app.cfg = {}
    app._log_error = Mock()
    app._write_settings = Mock(side_effect=PermissionError())
    app._notify("设置已保存")
    feedback = label.return_value
    assert label.call_args.args[0] is app.root
    assert feedback.place.call_args.kwargs["in_"] is app.main
    app.focus_view.visible = True
    app._change_scene()
    assert "未能保存" in feedback.configure.call_args.kwargs["text"]
    assert feedback.place.call_args.kwargs["in_"] is app.focus_view
    assert feedback.lift.call_count == 2


@pytest.mark.parametrize("still_visible", [True, False])
def test_focus_returns_to_launcher_or_sidebar_after_refresh(still_visible):
    view = Mock(visible=False)
    view.app._hidden_to_tray = False
    launcher = view.focus_get.return_value

    def refresh_page(_page):
        launcher.winfo_viewable.return_value = still_visible

    view.app.show_page.side_effect = refresh_page
    FocusView.open(view)
    FocusView.hide(view)
    assert launcher.focus_set.called == still_visible
    assert view.tile.focus_set.called != still_visible
