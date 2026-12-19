"""偏好设置的即时选择、草稿和窄屏排版。"""
import json

from tracker import theme
from tracker.config import LANDSCAPES, MIN_POLL_INTERVAL


def test_scene_selection_keeps_settings_as_draft(gui_app, tmp_path):
    app = gui_app
    app.show_page("settings")
    app.root.update()
    picker = app._scene_picker
    assert tuple(picker.buttons) == LANDSCAPES
    app._flags["store_window_titles"].set(False)
    app._numbers["checkpoint_seconds"].set("123")
    picker.buttons["coast"].invoke()
    assert [key for key, button in picker.buttons.items() if button.selected] == ["coast"]
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["landscape"] == "coast"
    assert saved["store_window_titles"] and saved["checkpoint_seconds"] != 123
    assert not app._flags["store_window_titles"].get() and app._settings_dirty()
    app._revert_button.invoke()
    assert app._scene() == "coast" and not app._settings_dirty()
    app.show_page("home")
    app.horizon.switch.invoke()
    assert picker.buttons["aurora"].selected and not picker.buttons["coast"].selected


def test_settings_stepper_and_exclusions(gui_app):
    app = gui_app
    app.show_page("settings")
    app.root.update()
    poll = app._number_fields["poll_interval_seconds"]
    poll.minus.invoke()
    assert poll.entry.get() == "0.5"
    poll.minus.invoke()
    assert float(poll.entry.get()) == MIN_POLL_INTERVAL
    poll.entry.delete(0, "end")
    poll.entry.insert(0, "1.25")
    poll.plus.invoke()
    assert app._numbers["poll_interval_seconds"].get() == "1.75"
    poll.entry.event_generate("<MouseWheel>", delta=120)
    assert poll.entry.get() == "1.75"
    poll.variable.set("abc")
    poll.plus.invoke()
    assert poll.entry.get() == "abc"
    app._revert_button.invoke()
    assert not app._settings_dirty()
    assert app._add_exclude_button._disabled
    app.var_exclude.set("demo.exe")
    app._add_exclude_button.invoke()
    assert app.cfg["exclude_processes"] == ["demo.exe"]
    assert app._add_exclude_button._disabled and not app._settings_dirty()
    app.root.update()
    chip = app._chips[0][0]
    for event in ("<Button-1>", "<ButtonRelease-1>"):
        chip.event_generate(event, x=theme.scale(12), y=theme.scale(14))
    assert app.cfg["exclude_processes"] == ["demo.exe"]
    for event in ("<Button-1>", "<ButtonRelease-1>"):
        chip.event_generate(event, x=chip.winfo_width()-theme.scale(14), y=theme.scale(14))
    assert app.cfg["exclude_processes"] == []


def test_narrow_settings_keep_three_visible_previews(gui_app):
    app = gui_app
    app.root.geometry(f"{theme.scale(760)}x{theme.scale(560)}")
    app.show_page("settings")
    app.root.update()
    app._settings_scroll.force_resize_content()
    app.root.update()
    buttons = list(app._scene_picker.buttons.values())
    assert all(button.winfo_ismapped() and button._size for button in buttons)
    assert len({button.winfo_y() for button in buttons}) == 1
    assert buttons[-1].winfo_x() + buttons[-1].winfo_width() <= buttons[-1].master.winfo_width()
    assert not app._settings_side
    assert app._general.winfo_y() + app._general.winfo_height() <= app._privacy.winfo_y()
    assert all(editor.plus.winfo_ismapped() for editor in app._number_fields.values())
