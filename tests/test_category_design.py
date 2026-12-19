"""分类管理的搜索、时间范围、分页和手动分类联动。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tracker.ui.categories_page import PAGE_SIZE


@pytest.fixture
def categories(gui_app, monkeypatch):
    app = gui_app
    monkeypatch.setattr(app, "_exe_for_process", lambda process: "")
    day = datetime(2025, 4, 21, 10)
    for index in range(PAGE_SIZE + 1):
        at = day + timedelta(minutes=index)
        app.db.add_session(at, at + timedelta(minutes=1), f"tool{index:02d}.exe")
    # 记事本的应用时长排在第二页，它在同一期间还有一段游戏记录。
    at = day + timedelta(hours=1)
    app.db.add_session(at, at + timedelta(seconds=30), "notepad.exe")
    at += timedelta(minutes=1)
    app.db.add_session(at, at + timedelta(minutes=1), "notepad.exe", category="游戏")
    at += timedelta(minutes=1)
    app.db.add_session(at, at + timedelta(minutes=5), "browser.exe", category="网站",
                       site="example.org", title="设计图集")
    app.set_period(day.date().isoformat())
    app._open_categories("全部")
    return app


def _search(app, text):
    app._category_search.set(text)
    app._apply_category_search()


def test_category_search_includes_all_pages_and_keeps_category_shares(categories):
    app = categories
    banner = app._category_banner
    assert banner._metrics == (("使用应用", f"{PAGE_SIZE + 2} 个"), ("运行游戏", "1 款"), ("访问网站", "1 个"))
    group = app.cat_cards["应用"]
    assert len(group["card"].rows) == PAGE_SIZE
    _search(app, "记事 NOTEpad.exe")
    assert app._visible_categories == ("应用", "游戏")
    row, = group["card"].rows
    assert row["share"].cget("text") == "4%"
    assert row["bar"]._ratio == pytest.approx(30 / (60 * (PAGE_SIZE + 1) + 30))
    assert not group["more"].winfo_manager()
    assert len(app.app_card.rows) <= 5
    assert all("actions" not in row and "share" not in row for row in app.app_card.rows)


def test_category_site_search_empty_state_and_clear_keep_scope(categories):
    app = categories
    app.root.geometry(f"{round(760*app._dpi)}x{round(560*app._dpi)}")
    _search(app, "EXAMPLE 图集")
    assert app._visible_categories == ("网站",)
    site, = app.cat_cards["网站"]["card"].rows
    assert "actions" not in site
    app._category_tabs.select("应用")
    app.root.update()
    assert app._category_search.get() == "EXAMPLE 图集"
    assert app._category_no_hits.winfo_ismapped()
    assert app._category_clear.winfo_ismapped()
    for widget in (app._category_tabs, app._category_entry.master):
        assert widget.winfo_width() >= widget.winfo_reqwidth()
    app._category_clear.invoke()
    app.root.update()
    assert app._visible_categories == ("应用",)
    assert not app._category_no_hits.winfo_manager()
    assert not app._category_clear.winfo_manager()
    row = app.cat_cards["应用"]["card"].rows[0]
    assert row["actions"].winfo_ismapped()
    assert row["actions"].winfo_width() >= row["actions"].winfo_reqwidth()


def test_category_pagination_resets_with_date_and_entry_from_overview(categories):
    app = categories
    _search(app, "TOOL")
    group = app.cat_cards["应用"]
    group["more"].invoke()
    assert len(group["card"].rows) == PAGE_SIZE + 1
    app.set_period("2025-04-20")
    assert not app._visible_categories
    app.set_period("2025-04-21")
    assert len(group["card"].rows) == PAGE_SIZE
    assert app._category_search.get() == "TOOL"
    app.show_page("home")
    app._open_categories("游戏")
    assert app._category_search.get() == ""
    assert app._visible_categories == ("游戏",)


def test_category_buttons_follow_search_when_reclassifying(categories):
    app = categories
    _search(app, "tool00")
    assert app._visible_categories == ("应用",)
    row, = app.cat_cards["应用"]["card"].rows
    row["actions"].winfo_children()[0].invoke()
    assert app._visible_categories == ("游戏",)
    assert app._category_banner._metrics[1] == ("运行游戏", "2 款")
    row, = app.cat_cards["游戏"]["card"].rows
    move, restore = row["actions"].winfo_children()
    assert move._text == "移到应用"
    restore.invoke()
    assert app._category_banner._metrics[1] == ("运行游戏", "1 款")
    assert app._visible_categories == ("应用",)
    assert app._category_search.get() == "tool00"
