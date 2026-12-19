"""覆盖跨页跳转、筛选、设置事务与后台维护的完整路径。"""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 19, 20, 38, 24, tzinfo=tz)


TODAY = Clock(2026, 12, 19)


@pytest.fixture
def dashboard(gui_app, monkeypatch):
    from tkinter import messagebox

    from tracker.ui import home_page, records_page, refresh_controller, stats_page

    for module in (home_page, records_page, refresh_controller, stats_page):
        monkeypatch.setattr(module, "datetime", Clock)

    def unexpected(title, text, **kwargs):
        pytest.fail(f"意外弹窗 {title} {text}")

    for name in ("showerror", "showwarning", "showinfo", "askyesno"):
        monkeypatch.setattr(messagebox, name, unexpected)
    app = gui_app
    app._last_refresh_date = None
    app._period_cache = None
    app._sync_period_controls(Clock.now())
    monkeypatch.setattr(app, "_exe_for_process", lambda name: "")
    app.refresh()
    app.root.update()
    return app


def _add_data(db):
    def add(at, seconds, process, **kwargs):
        db.add_session(at, at + timedelta(seconds=seconds), process, **kwargs)

    add(TODAY - timedelta(seconds=1), 1, "midnight.exe")
    add(TODAY + timedelta(hours=9, minutes=58), 240, "Code.exe", title="产品调研" * 50)
    add(TODAY + timedelta(hours=10, minutes=7), 60, "Code.exe", title="第二次使用")
    add(TODAY + timedelta(hours=10, minutes=20), 480, "chrome.exe",
        title="开发文档", site="github.com", category="网站")
    add(TODAY + timedelta(hours=11), 9, "game.exe", category="游戏")


def test_calendar_chart_and_hourly_details(dashboard):
    app = dashboard
    _add_data(app.db)
    app.set_period("本周")
    app.root.update()
    assert app.overview._values[4:6] == [1, 789]
    app._open_bucket(4)
    assert app.period == "昨日"
    assert app.overview._values[23] == 1
    app._toggle_calendar(app._period_controls[0][1])
    calendar = app._calendar
    assert calendar._next._disabled
    calendar._prev.invoke()
    assert calendar._month.month == 11
    calendar._days[2].invoke()
    assert app.period == "2026-11-03"
    assert app._calendar is None
    assert all("11 月 3 日" in button._text for _, button in app._period_controls)
    app._choose_date((TODAY + timedelta(days=1)).date())
    assert app.period == "2026-11-03"
    app.set_period("今日")
    app.root.update()
    chart = app.overview
    left, top, right, bottom = chart._bounds
    point = SimpleNamespace(x=left + (right-left) * 10.5 / 24, y=(top + bottom) / 2)
    chart._motion(point)
    assert chart._hover == 10
    chart._open(point)
    app.root.update()
    assert app.current_page == "records"
    assert app._records_focus == ("hour", 10)
    assert len(app._records_groups) == 2
    assert sum(g["seconds"] for g in app._records_groups) == 660
    app._drop_record_focus()
    assert len(app._records_groups) == 4


def test_records_search_expand_and_both_export_modes(dashboard, tmp_path, monkeypatch):
    from tkinter import filedialog

    from tracker.ui.records_page import ORDERS

    app = dashboard
    _add_data(app.db)
    app._open_records(site="www.github.com")
    assert len(app._records_groups) == 1
    assert app._records_groups[0]["title"] == "开发文档"
    app._open_records(process="Code.exe")
    assert len(app._records_groups) == 2
    for text in ("a", "b", "CoDE 产品"):
        app._search.set(text)
    app._order.set(ORDERS[1])
    app._apply_record_filters()
    app.root.update()
    assert app._search_timer is None
    assert [g["seconds"] for g in app._records_groups] == [120, 120]
    row = app._records_rows[0]["row"]
    height = row.winfo_reqheight()
    row.toggle()
    assert row.winfo_reqheight() > height
    row.toggle()
    assert row.winfo_reqheight() == height
    for grouped, count in ((True, 2), (False, 4)):
        path = tmp_path / f"result-{grouped}.csv"
        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda target=path, **kw: str(target))
        app._export_records_csv(grouped)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        assert len(rows) == 1 + count
    app._on_escape(None)
    assert not app._search.get()
    assert len(app._records_groups) == 4


def test_category_pagination_change_and_reset(dashboard, tmp_path):
    app = dashboard
    _add_data(app.db)
    for i in range(13):
        at = TODAY + timedelta(minutes=i)
        app.db.add_session(at, at + timedelta(seconds=5), f"new{i}.exe")
    app._open_categories("应用")
    group = app.cat_cards["应用"]
    assert len(group["card"].rows) == 12
    group["more"].invoke()
    assert len(group["card"].rows) == 14
    app._move_process("Code.exe", "游戏")
    path = tmp_path / "category_overrides.json"
    assert json.loads(path.read_text(encoding="utf-8")) == {"code.exe": "游戏"}
    assert app._period_cache["cats"]["游戏"]["seconds"] == 309
    app._move_process("Code.exe", None)
    assert json.loads(path.read_text(encoding="utf-8")) == {}
    assert app._period_cache["cats"]["游戏"]["seconds"] == 9
    app._open_records(process="Code.exe")
    assert {row["category"] for row in app._records_groups} == {"应用"}


def _wait_for_chart(app):
    app._schedule_stats_draw()
    until = time.monotonic() + 15
    while app._stats_import is not None and time.monotonic() < until:
        app.root.update()
        time.sleep(.01)
    app.root.update()
    assert app._stats_import is None and app._stats_figs


def test_statistics_redraw_and_drill_down(dashboard):
    app = dashboard
    _add_data(app.db)
    for page in ("stats", "records", "home", "stats"):
        app.show_page(page)
        app.root.update_idletasks()
    _wait_for_chart(app)
    assert all(c.get_tk_widget().winfo_ismapped() for c in app._stats_canvases)
    assert app._stats_fixed_size and app._stats_revision
    fig = app._stats_figs[0]
    assert sum(app._stats_data[fig][0][10].values()) == 660
    ax = fig.axes[0]
    x, y = ax.transData.transform((10, 1))
    widget = app._stats_canvases[0].get_tk_widget()
    point = SimpleNamespace(x=x, y=widget.winfo_height()-y, widget=widget)
    app._stats_point(point, fig)
    tip = app._stats_tips[fig]
    assert tip.itemcget("total", "text") == "11 分钟"
    assert tip.winfo_manager() == "place"
    assert app._stats_banner._metrics[1] == ("高峰时段", "10:00–11:00")
    assert len(widget.find_withtag("peak")) == 1
    app._hide_chart_tip(fig, widget)
    assert not widget.find_withtag("peak") and not app._stats_tips[fig].winfo_manager()
    app._stats_point(point, fig, open_record=True)
    assert app.current_page == "records" and app._records_focus == ("hour", 10)


def test_settings_save_revert_exclusions_and_privacy(dashboard, monkeypatch, tmp_path):
    app = dashboard
    app.show_page("settings")
    app.root.update()
    assert all(section.winfo_ismapped() for section in (app._general, app._privacy))
    assert app._save_button._disabled
    app._flags["browser_site_tracking"].set(False)
    assert app._path_switch._disabled and app._query_switch._disabled
    assert not app._save_button._disabled
    app._revert_button.invoke()
    assert not app._path_switch._disabled
    assert app._save_button._disabled
    app._flags["store_window_titles"].set(False)
    app._numbers["poll_interval_seconds"].set(".5")
    app._save_button.invoke()
    path = tmp_path / "config.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    assert config["poll_interval_seconds"] == .5
    assert not config["store_window_titles"]
    assert app._save_button._disabled
    info = {"process": "code.exe", "title": "private", "category": "应用"}
    monkeypatch.setattr(app._preview, "latest", lambda: (True, info))
    app.refresh()
    assert "已隐藏窗口标题" in app.settings_now_label.cget("text")
    app.var_exclude.set(r'"C:\demo\Code.exe"，CODE.EXE, chrome.exe')
    app._add_exclude()
    app.root.update()
    assert app.cfg["exclude_processes"] == ["code.exe", "chrome.exe"]
    assert app._chips[0][0].winfo_ismapped()
    app.refresh()
    assert "当前进程已排除" in app.settings_now_label.cget("text")
    app._chips[0][0].invoke()
    assert json.loads(path.read_text(encoding="utf-8"))["exclude_processes"] == ["chrome.exe"]


def test_settings_failed_save_rolls_back_startup(dashboard, tmp_path, monkeypatch):
    from tkinter import messagebox

    app = dashboard
    app.show_page("settings")
    startup, errors = [], []
    monkeypatch.setattr(app, "_set_autostart", startup.append)
    monkeypatch.setattr(messagebox, "showerror", lambda *a, **kw: errors.append(a))

    def bad_write(_):
        raise PermissionError("test")

    monkeypatch.setattr(app, "_write_settings", bad_write)
    app._numbers["poll_interval_seconds"].set("2")
    app.var_autostart.set(True)
    app._save_settings()
    assert errors and startup == [True, False]
    assert not (tmp_path / "config.json").exists()
    assert not app._autostart_saved and not app._save_button._disabled
    assert app.cfg["poll_interval_seconds"] == 1


def test_short_retention_requires_confirmation(dashboard, tmp_path, monkeypatch):
    from tkinter import messagebox

    app = dashboard
    _add_data(app.db)
    app.show_page("settings")
    app._numbers["retention_days"].set("30")
    replies = []
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: replies.append(kw) or False)
    app._save_settings()
    assert replies[0]["default"] == messagebox.NO
    assert not (tmp_path / "config.json").exists()
    assert app.cfg["retention_days"] == 0
    assert app.db.total_seconds_between(TODAY - timedelta(days=1), Clock.now()) == 790


@pytest.mark.parametrize("active", [True, False])
def test_purge_drains_collector_and_preserves_pause(dashboard, tmp_path, monkeypatch, active):
    from tkinter import messagebox

    app = dashboard
    _add_data(app.db)
    app._open_records(process="Code.exe")
    app.show_page("settings")
    steps = []
    lock = tmp_path / "data" / "tracking.lock"
    purge = app.db.purge_all_sessions

    def stop():
        steps.append("stop")
        app.db.add_session(TODAY, TODAY + timedelta(seconds=5), "last.exe")

    def clear():
        steps.append("purge")
        assert lock.exists()
        return purge()

    monkeypatch.setattr(app, "_tracking_active", lambda: active)
    monkeypatch.setattr(app, "_stop_background_process", stop)
    monkeypatch.setattr(app, "_spawn_background", lambda: steps.append("resume"))
    monkeypatch.setattr(app.db, "purge_all_sessions", clear)
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **kw: steps.append("done"))
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: False)
    app._purge_all_ui()
    assert not steps
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: True)
    app._purge_all_ui()
    assert steps == (["stop", "purge", "resume", "done"] if active else ["purge", "done"])
    assert not lock.exists()
    assert not app._records_all and not app._records_pending and app._records_focus is None
    assert app.db.total_seconds_between(TODAY - timedelta(days=1), Clock.now()) == 0


@pytest.mark.parametrize("failure", ["purge_all_sessions", "vacuum"])
def test_maintenance_errors_report_committed_state(dashboard, monkeypatch, failure):
    from tkinter import messagebox

    app = dashboard
    _add_data(app.db)
    app.show_page("settings")
    messages = []

    def fail():
        raise OSError("test")

    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: True)
    monkeypatch.setattr(messagebox, "showerror", lambda *a, **kw: messages.append("error"))
    monkeypatch.setattr(messagebox, "showwarning", lambda *a, **kw: messages.append("warning"))
    monkeypatch.setattr(app.db, failure, fail)
    app._purge_all_ui()
    committed = failure == "vacuum"
    assert messages == (["warning"] if committed else ["error"])
    assert app.db.total_seconds_between(TODAY, Clock.now()) == (0 if committed else 789)


def test_confirmed_restore_preserves_original_and_updates_views(dashboard, tmp_path, monkeypatch):
    from tkinter import filedialog, messagebox

    from tracker.db import UsageDB, inspect_backup

    app = dashboard
    _add_data(app.db)
    app._open_records(process="Code.exe")
    app.show_page("settings")
    source = tmp_path / "test.db"
    with UsageDB(source) as old:
        old.add_session(TODAY, TODAY + timedelta(minutes=3), "archive.exe")
    monkeypatch.setattr(filedialog, "askopenfilename", lambda **kwargs: str(source))
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: False)
    app._restore_db_ui()
    assert app.db.count_sessions() == 5
    assert not list(tmp_path.glob("usage.db.bak-*"))
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: True)
    monkeypatch.setattr(messagebox, "showinfo", lambda *a, **kw: None)
    app._restore_db_ui()
    snapshot, = tmp_path.glob("usage.db.bak-*")
    assert inspect_backup(snapshot)[0] == 5
    app.show_page("records")
    assert [g["process"] for g in app._records_groups] == ["archive.exe"]
    app.show_page("home")
    assert app.overview._totals == {"应用": 180}


def test_quit_with_pending_changes_cancel_then_save(dashboard, tmp_path, monkeypatch):
    from tkinter import messagebox

    app = dashboard
    app._flags["store_window_titles"].set(False)
    monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **kw: None)
    app._quit_app()
    assert not app._closing and app.current_page == "settings"
    assert not (tmp_path / "config.json").exists()
    monkeypatch.setattr(messagebox, "askyesnocancel", lambda *a, **kw: True)
    app._quit_app()
    assert app._closing
    assert not json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["store_window_titles"]


def test_home_guide_legend_and_period_filter(dashboard):
    app = dashboard
    assert app.horizon.focus_button.winfo_ismapped()
    assert not app._home_details.winfo_ismapped()
    _add_data(app.db)
    app.refresh()
    app.root.update()
    assert app._home_details.winfo_ismapped()
    assert not app.horizon.focus_button.winfo_ismapped()
    chart = app.overview
    left, top, right, bottom = chart._entries["网站"]
    event = SimpleNamespace(x=(left + right) / 2, y=(top + bottom) / 2)
    chart._motion(event)
    assert chart._category == "网站"
    chart._open(event)
    assert app.current_page == "records"
    assert app._category.get() == "网站"
    assert [g["seconds"] for g in app._records_groups] == [480]
    app._open_records(hour=10)
    app.show_page("home")
    app.set_period("昨日")
    app.set_period("今日")
    app.show_page("records")
    assert app._records_focus is None
    assert len(app._records_groups) == 4
    app._open_records(process="Code.exe")
    app.set_period("昨日")
    assert app._records_focus == ("process", "Code.exe")
    app.show_page("home")
    app.set_period("2026-09-05")
    app.root.update()
    assert not app._home_details.winfo_ismapped()
    assert not app.horizon.focus_button.winfo_ismapped()
    assert chart._bounds is None
    chart._empty_action.invoke()
    assert app.period == "今日"


def test_monday_comparisons_share_snapshot_only(dashboard, monkeypatch):
    from tracker.ui import home_page, refresh_controller

    class Monday(Clock):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 21, 12, tzinfo=tz)

    for module in (home_page, refresh_controller):
        monkeypatch.setattr(module, "datetime", Monday)
    app = dashboard
    for days, minutes in ((0, 10), (1, 30), (7, 5)):
        start = Monday.now() - timedelta(days=days, hours=1)
        app.db.add_session(start, start + timedelta(minutes=minutes), "test.exe")
    app.refresh()
    cached = app._period_cache
    assert app.horizon._content[2] == "较昨日同期少 20 分钟"
    app.set_period("本周")
    assert app._period_cache is cached
    assert app.horizon._content[2] == "较上周同期多 5 分钟"
    app.set_period("今日")
    assert app.horizon._content[2] == "较昨日同期少 20 分钟"


def test_scenery_persists_without_saving_settings_draft(dashboard, tmp_path):
    from tracker.config import LANDSCAPES, normalize_config

    app = dashboard
    assert normalize_config({"landscape": "../bad"})[0]["landscape"] == LANDSCAPES[0]
    for name in (*LANDSCAPES[1:], LANDSCAPES[0]):
        app.horizon.switch.invoke()
        app.root.update()
        assert app.horizon._key[0] == name
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["landscape"] == name
    app.show_page("settings")
    flag = app._flags["store_window_titles"]
    flag.set(False)
    view = app.focus_view
    view.tile.invoke()
    app.root.update()
    assert view.visible and not app._preview._active.is_set()
    view.switch.invoke()
    app.root.update()
    assert view._key[0] == app._scene() == LANDSCAPES[1]
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["store_window_titles"]
    app._on_escape(None)
    assert not view.visible and app._settings_dirty()
    assert app._preview._active.is_set()


def test_focus_buttons_completion_and_confirmation(dashboard, monkeypatch):
    from tkinter import messagebox

    app = dashboard
    view = app.focus_view
    now = 1.0
    monkeypatch.setattr(view.timer, "_clock", lambda: now)
    result = []
    monkeypatch.setattr(app, "_focus_complete", result.append)
    app.horizon.focus_button.invoke()
    app.root.update()
    assert view.visible and view.options[25].primary
    view.options[15].invoke()
    assert view.timer.display == "15:00"
    view.action.invoke()
    app.root.update()
    assert view.stop.winfo_ismapped() and not view.options[15].winfo_ismapped()
    assert view._tab(SimpleNamespace(widget=view.stop), 1) == "break"
    now += 50
    view.action.invoke()
    assert view.timer.state == "paused"
    now += 10
    assert view.timer.display == "14:10"
    view.action.invoke()
    app._on_escape(None)
    app.root.update()
    assert not view.visible and view._alarm is not None
    assert view.tile._display == "14:10"
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: False)
    app._quit_app()
    assert not app._closing
    now += 851
    view.refresh()
    view.refresh()
    assert result == [15] and view._alarm is None
    view.open()
    app.root.update()
    assert view.action._text == "再来一轮"
    view.action.invoke()
    app.root.update()
    view.stop.invoke()
    app.root.update()
    assert view.timer.state == "idle" and view.options[15].winfo_ismapped()
    assert not view.stop.winfo_ismapped()
    app._focus_search()
    assert app.current_page == "records" and not view.visible
    assert not app._records_groups


def test_drill_into_day_and_return_to_previous_chart(dashboard):
    app = dashboard
    _add_data(app.db)
    app.set_period("本周")
    app.show_page("stats")
    app.root.update_idletasks()
    _wait_for_chart(app)
    fig = app._stats_figs[1]
    x, y = fig.axes[0].transData.transform((4, .001))
    widget = app._stats_canvases[1].get_tk_widget()
    event = SimpleNamespace(x=x, y=widget.winfo_height()-y, widget=widget)
    app._stats_point(event, fig, open_record=True)
    app.root.update()
    assert app.period == "昨日" and app.current_page == "records"
    assert app._back_button.winfo_ismapped() and app._back_button._text == "返回趋势"
    assert [g["seconds"] for g in app._records_groups] == [1]
    app._back_button.invoke()
    assert app.current_page == "stats" and app.period == "本周"
    assert app._record_origin is None
    # 侧栏与专用返回按钮的语义一致，主动切换日期后则保留新选择。
    app._open_records(day=(TODAY - timedelta(days=1)).date())
    app.nav_buttons["stats"].invoke()
    assert app.period == "本周"
    app._open_records(day=TODAY.date())
    app.set_period("昨日")
    app.nav_buttons["stats"].invoke()
    assert app.period == "昨日"
    app.show_page("records")
    app.root.update()
    assert not app._back_button.winfo_ismapped()


def test_narrow_record_navigation_and_overlay(dashboard):
    app = dashboard
    _add_data(app.db)
    app.root.geometry(f"{round(760*app._dpi)}x{round(560*app._dpi)}")
    app._open_categories("应用")
    app._open_records(process="Code.exe", category="应用")
    app.root.update()
    assert app._back_button._text == "返回分类"
    for button in (app._back_button, app._record_count, app._focus_badge, app._reset_button):
        assert button.winfo_ismapped()
        assert button.winfo_width() >= button.winfo_reqwidth()
    app.focus_view.open()
    assert app._back_from_records() is None
    app._on_escape(None)
    app._on_escape(None)
    assert app.current_page == "records" and not app._records_focus
    app._on_escape(None)
    assert app.current_page == "categories"
    assert app._category_tabs.get() == "应用"
    app.show_page("home")
    app._open_records(hour=10)
    assert app._back_button._text == "返回概览"
    assert app._back_from_records() == "break"
    assert app.current_page == "home"
    app.show_page("records")
    assert len(app._records_groups) == 4


def test_slow_chart_import_can_be_interrupted_and_resumes_with_current_period(dashboard):
    from concurrent.futures import Future

    app = dashboard
    _add_data(app.db)
    pending = app._stats_import = Future()
    app.show_page("stats")
    app.root.update_idletasks()
    app._schedule_stats_draw()
    assert app._stats_redraw_timer and app._stats_export._disabled
    assert app._stats_figs is None
    app.nav_buttons["home"].invoke()
    app.set_period("本周")
    pending.set_result(None)
    app.root.update()
    assert app.current_page == "home" and app._stats_figs is None
    app.nav_buttons["stats"].invoke()
    app.root.update_idletasks()
    _wait_for_chart(app)
    assert not app._stats_export._disabled
    assert app._stats_revision[0] == "本周"
