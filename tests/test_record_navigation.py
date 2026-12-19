"""明细快捷搜索、分类排行与跨分类合计之间的联动。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tracker.ui.records_page import CATEGORIES, ORDERS


@pytest.fixture
def history(gui_app, monkeypatch):
    app = gui_app
    monkeypatch.setattr(app, "_exe_for_process", lambda process: "")
    day = datetime(2025, 2, 3, 10)
    for offset, process, category, title, minutes in (
        (0, "sample.exe", "应用", "文档", 5),
        (10, "sample.exe", "游戏", "关卡", 10),
        (30, "browser.exe", "网站", "教程", 3),
    ):
        start = day + timedelta(minutes=offset)
        app.db.add_session(start, start + timedelta(minutes=minutes), process,
                           category=category, title=title, site="example.org" if category == "网站" else "")
    app.set_period(day.date().isoformat())
    return app


def test_ctrl_f_keeps_current_filters_but_starts_fresh_from_another_page(history):
    app = history
    app._open_records(process="sample.exe", category="应用")
    app._order.set(ORDERS[1])
    app._search.set("文档")
    app._apply_record_filters()
    assert app._focus_search() == "break"
    assert app._records_focus == ("process", "sample.exe")
    assert (app._search.get(), app._category.get(), app._order.get()) == ("文档", "应用", ORDERS[1])
    assert len(app._records_groups) == 1

    app.show_page("home")
    app._focus_search()
    assert app.current_page == "records" and app.period == "2025-02-03"
    assert app._records_focus is None
    assert (app._search.get(), app._category.get(), app._order.get()) == ("", CATEGORIES[0], ORDERS[0])
    assert len(app._records_groups) == 3
    app._search.set("教程")
    app._apply_record_filters()
    assert [group["identity"] for group in app._records_groups] == ["example.org"]


def test_ranking_drill_down_respects_each_cards_scope(history):
    app = history
    for category, seconds in (("应用", 300), ("游戏", 600)):
        app._open_categories(category)
        item, = app._period_cache["by_category"][category]
        app.cat_cards[category]["card"]._open_item(item)
        assert app._category.get() == category
        assert [group["seconds"] for group in app._records_groups] == [seconds]

    app.show_page("home")
    item, = app._period_cache["apps"]
    app.app_card._open_item(item)
    assert app._category.get() == CATEGORIES[0]
    assert sum(group["seconds"] for group in app._records_groups) == item["seconds"] == 900


def test_search_includes_cached_executable_display_name(history, monkeypatch):
    from tracker import widgets

    app = history
    app.show_page("records")
    app._db_exe_cache["sample.exe"] = "sample-path"
    monkeypatch.setattr(widgets, "get_exe_friendly_name",
                        lambda path: "一款工具" if path == "sample-path" else None)
    app._search.set("工具 文档")
    app._apply_record_filters()
    assert [group["title"] for group in app._records_groups] == ["文档"]


def test_clear_query_keeps_scope_and_order(history):
    app = history
    app._open_records(process="sample.exe", category="应用")
    app._order.set(ORDERS[1])
    app._search.set("无匹配")
    app._apply_record_filters()
    app.root.update()
    assert app._clear_query.winfo_ismapped() and not app._records_groups
    app._clear_query.invoke()
    app.root.update()
    assert not app._clear_query.winfo_ismapped()
    assert (app._search.get(), app._category.get(), app._order.get()) == ("", "应用", ORDERS[1])
    assert app._records_focus == ("process", "sample.exe")
    assert [g["seconds"] for g in app._records_groups] == [300]


def test_expand_near_bottom_reveals_details_and_keeps_header(history):
    app = history
    start = datetime(2025, 2, 3, 11)
    for index in range(19):
        t = start + timedelta(minutes=index * 3)
        app.db.add_session(t, t + timedelta(minutes=2), f"part-{index}.exe", title="表格")
    app.root.geometry(f"{round(760*app._dpi)}x{round(560*app._dpi)}")
    app.show_page("records")
    app.root.update()
    app._records_scroll.refresh_scroll()
    app.root.update()
    canvas = app._records_scroll.canvas
    header_y = app._record_header.winfo_rooty()
    bottom = canvas.winfo_rooty() + canvas.winfo_height()
    row = next(w["row"] for w in app._records_rows
               if w["row"].winfo_rooty() + w["row"].winfo_height() >= bottom)
    row.toggle()
    app.root.update()
    assert canvas.yview()[0] > 0
    assert row.winfo_rooty() + row.winfo_height() <= bottom
    assert app._record_header.winfo_rooty() == header_y
    assert app._record_header.winfo_ismapped()
    assert any("2 分钟" in row.itemcget(item, "text") for item in row.find_all()
               if row.type(item) == "text" and "个片段" in row.itemcget(item, "text"))


def test_record_metrics_track_filtered_results_and_reset(history):
    app = history
    app.show_page("records")
    app.root.update()
    assert app._records_banner._metrics == (
        ("累计时长", "18 分钟"), ("使用片段", "3 个"), ("使用项目", "2 个"))
    app._order_tabs.select("最长")
    assert [group["seconds"] for group in app._records_groups] == [600, 300, 180]
    app._record_tabs.select("网站")
    assert app._records_banner._metrics == (
        ("筛选时长", "3 分钟"), ("使用片段", "1 个"), ("使用项目", "1 个"))
    # 输入后立即点导出也不能在无匹配时弹出原始会话选项。
    app._search.set("无匹配")
    app._records_export.invoke()
    app.root.update()
    assert app._records_export._disabled and not hasattr(app, "_csv_menu")
    assert app._empty_reset.winfo_ismapped()
    app._empty_reset.invoke()
    assert not app._records_export._disabled
    assert app._record_tabs.get() == "全部" and app._order_tabs.get() == "最近"
    assert app._records_banner._metrics[0] == ("累计时长", "18 分钟")


def test_record_navigation_keeps_manual_date_and_updates_scenery(history):
    app = history
    app._open_records(day=datetime(2025, 2, 1).date())
    app.root.update()
    app.focus_view.open()
    app._change_scene()
    app.focus_view.hide()
    app.root.update()
    assert app._records_banner._key[0] == app._scene() == "coast"
    app.set_period("2025-02-02")
    app._back_button.invoke()
    assert app.current_page == "home" and app.period == "2025-02-02"
    app.show_page("categories")
    app.root.update()
    assert app._category_banner._key[0] == "coast"


def test_single_fragment_details_show_interval_without_filling_gaps(history):
    from tracker.ui.record_row import record_details

    history.show_page("records")
    group = history._records_groups[0]
    assert "10:30:00 – 10:33:00" in record_details(group)
    part, = group["parts"]
    assert "10:30:00" not in record_details({**group, "parts": [{**part, "count": 2}]})
