"""GUI 冒烟测试：真的建一次窗口，逐页切过去。

拆分 app.py 时，静态检查能挡住「名字没导入」，但挡不住「运行到某个页面才炸」
的错误（例如某个 mixin 依赖了别处才初始化的属性）。这个测试直接把
``ScreenTimeApp`` 构造出来、逐页切换并刷新一次。

两点注意：

* 必须屏蔽 ``_spawn_background`` / ``_setup_tray``——否则测试会真的拉起一个
  采集子进程、还会往真实数据目录里写锁文件。
* 没有可用显示环境时直接跳过（例如无头容器）。
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

PAGES = ["home", "stats", "records", "categories", "settings"]


def test_window_constructs(gui_app):
    assert gui_app.root.winfo_exists()
    assert gui_app.current_page == "home"
    assert gui_app._stats_figs is None
    gui_app.root.after_cancel(gui_app._hourly_timer)
    gui_app._on_hourly_stats()
    assert gui_app._stats_figs is None


def test_idle_refresh_and_card_replacement(gui_app, monkeypatch):
    app = gui_app
    calls = []
    original = app._refresh_home

    def refresh_home(snapshot):
        calls.append(1)
        original(snapshot)

    monkeypatch.setattr(app, "_refresh_home", refresh_home)
    app.refresh()
    assert not calls
    initial_row = app._card_rows["应用"][0]["row"]
    now = datetime.now()
    start = now - timedelta(days=1)
    monkeypatch.setattr(app, "_period_start", lambda now: start)
    app.db.add_session(start, start + timedelta(seconds=10), process="sample.exe")
    app.refresh()
    assert not initial_row.winfo_exists()
    assert len(app._card_rows["应用"]) == 1
    app.refresh()
    assert len(calls) == 1
    app.filter = "全部"
    app.refresh()
    assert len(calls) == 2
    assert app.mini_cards[0][2].cget("text") == "今日总时长"


def test_records_pagination_and_reclassification(gui_app, monkeypatch):
    from tracker.ui.records_page import RECORDS_PER_PAGE

    app = gui_app
    start = datetime.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=1)
    monkeypatch.setattr(app, "_period_start", lambda now: start)
    for i in range(RECORDS_PER_PAGE + 1):
        t = start + timedelta(seconds=i * 10)
        app.db.add_session(t, t + timedelta(seconds=8), process=f"p{i}.exe")

    app.show_page("records")
    app.root.update()
    assert app._records_nav.winfo_ismapped()
    assert len(app.records_inner.winfo_children()) == RECORDS_PER_PAGE
    assert app._records_next.winfo_ismapped() and app._records_prev.winfo_ismapped()
    assert app._records_prev._disabled and not app._records_next._disabled
    first = app.records_inner.winfo_children()[0]
    app._records_next.invoke()
    assert app._records_page == 1
    assert app._records_pending[0]["process"] == "p0.exe"
    assert app._records_next._disabled and not app._records_prev._disabled
    assert app.records_inner.winfo_children() == [first]
    assert app._records_rows[0]["chip"].cget("text") == "应用"
    with app.db.conn:
        app.db.conn.execute("UPDATE sessions SET category='游戏' WHERE process='p0.exe'")
    app.refresh()
    assert app._records_pending[0]["category"] == "游戏"
    assert app._records_rows[0]["chip"].cget("text") == "游戏"
    app.set_period("本周")
    assert app._records_page == 0
    app.db.purge_all_sessions()
    app.refresh()
    assert not app._records_nav.winfo_manager()
    assert app._records_pending == []
    assert app.records_inner.winfo_children()[0].cget("text") == "暂无记录"


@pytest.mark.parametrize("page", PAGES)
def test_each_page_renders_and_refreshes(gui_app, page):
    gui_app.show_page(page)
    gui_app.root.update_idletasks()
    gui_app.refresh()
    assert gui_app.current_page == page


def test_switching_back_and_forth_is_stable(gui_app):
    for _ in range(2):
        for page in PAGES:
            gui_app.show_page(page)
            gui_app.root.update_idletasks()


def test_all_pages_are_registered(gui_app):
    assert set(PAGES) <= set(gui_app.pages)


def test_shutdown_is_idempotent(gui_app):
    gui_app.shutdown()
    gui_app.shutdown()


def test_shutdown_cancels_pending_timers(gui_app):
    """关窗前必须取消所有排队的 after。

    ``root.destroy()`` 会删掉控件注册的 Tcl 命令，但不会取消已经排队的定时器；
    到点后 Tk 会往 stderr 刷 ``invalid command name "..." (after script)``，
    如果那会儿正好有 refresh 在跑，还会顺着 `_log_error` 写进 data/ui_errors.log。
    """
    from tracker.widgets import _ALL_SCROLL_AREAS

    app = gui_app
    app.show_page("home")
    for _ in range(8):
        app.root.update()
    app._on_root_resize()  # 排一个缩放防抖，确保确实有东西可取消
    assert app._resize_timer is not None

    app.shutdown()

    for name in ("_resize_timer", "_content_timer", "_refresh_timer",
                 "_boot_refresh_timer", "_hourly_timer", "_stats_redraw_timer",
                 "_records_chunk_timer", "_banner_timer", "_dialog_timer"):
        assert getattr(app, name, None) is None, f"{name} 没有取消"
    for area in list(_ALL_SCROLL_AREAS):
        assert area._sync_timer is None, "ScrollArea 的周期同步定时器没取消"
        assert area._content_apply_timer is None
        assert area._debounce_timer is None


def test_refresh_loop_stops_after_shutdown(gui_app, monkeypatch):
    app = gui_app
    calls = []
    monkeypatch.setattr(app, "refresh", lambda: calls.append(1))
    app.shutdown()
    app._refresh_loop()  # 即使被调用到也不该再刷新
    assert calls == []
