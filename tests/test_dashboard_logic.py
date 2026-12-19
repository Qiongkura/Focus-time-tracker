"""时段、筛选和偏好设置，无需启动 Tk。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tracker.db import UsageDB
from tracker.ui.home_page import HomePageMixin
from tracker.ui.overview import duration_parts
from tracker.ui.periods import period_caption
from tracker.ui.preferences import numeric_settings
from tracker.ui.records_page import filter_groups
from tracker.utils import chart_unit, short_duration
from tracker.widgets import get_display_name

NOW = datetime(2027, 1, 1, 14, 17, 18)


@pytest.mark.parametrize("period,start,end", [
    ("今日", datetime(2027, 1, 1), NOW),
    ("昨日", datetime(2026, 12, 31), datetime(2027, 1, 1)),
    ("本周", datetime(2026, 12, 28), NOW),
    ("2024-02-29", datetime(2024, 2, 29), datetime(2024, 3, 1)),
])
def test_periods_across_year_and_leap_day(period, start, end):
    app = HomePageMixin()
    app.period = period
    assert app._period_bounds(NOW) == (start, end)
    if period == "昨日":
        assert "2026 年" in period_caption(period, NOW)


def test_daily_weekly_and_records_share_bounds(tmp_path):
    start = NOW.replace(hour=0, minute=0, second=0)
    yesterday = start - timedelta(days=1)
    with UsageDB(tmp_path / "usage.db") as db:
        db.add_session(yesterday + timedelta(minutes=50), yesterday + timedelta(minutes=75),
                       "Code.exe")
        db.add_session(start - timedelta(seconds=1), start + timedelta(seconds=1), "Game.exe",
                       category="游戏")
        day = db.period_summary_between(yesterday, start)
        assert day["hours"] == db.hourly_usage_between(yesterday, start)
        assert day["hours"][0] == {"应用": 600}
        assert day["hours"][1] == {"应用": 900}
        assert day["hours"][23] == {"游戏": 1}
        assert sum(g["seconds"] for g in db.grouped_sessions_between(yesterday, start)) == 1501
        week = db.period_summary_between(yesterday, NOW)
        assert week["days"] == db.daily_categories_between(yesterday, NOW)
        assert week["days"]["2026-12-31"] == {"应用": 1500, "游戏": 1}
        assert week["days"]["2027-01-01"] == {"游戏": 1}


def test_record_search_exact_focus_and_sort_do_not_change_source(tmp_path):
    with UsageDB(tmp_path / "usage.db") as db:
        for offset, proc, category, site, title, seconds in (
            (0, "Code.exe", "应用", "", "修改周报", 120),
            (20, "code-helper.exe", "应用", "", "修改周报", 240),
            (40, "chrome.exe", "网站", "www.example.org", "主页", 90),
            (60, "chrome.exe", "网站", "sub.example.org", "主页", 50),
            (80, "chrome.exe", "应用", "", "空白页", 10),
        ):
            begin = NOW + timedelta(minutes=offset)
            db.add_session(begin, begin + timedelta(seconds=seconds), proc, category=category,
                           site=site, title=title)
        groups = db.grouped_sessions_between(NOW, NOW + timedelta(hours=2))
    assert [g["seconds"] for g in filter_groups(groups, query="STUDIO 周报")] == [120]
    assert [g["seconds"] for g in filter_groups(groups, query="code", longest=True)] == [240, 120]
    assert [g["seconds"] for g in filter_groups(groups, focus=("process", "chrome.exe"))] == [10]
    sites = filter_groups(groups, query="example", category="网站", focus=("hour", 14))
    assert len(sites) == 1 and sites[0]["seconds"] == 90
    assert filter_groups(groups, focus=("site", "example.org")) == sites
    assert groups[0]["seconds"] == 10


@pytest.mark.parametrize("seconds,expected_unit", [(36, 1), (84, 60), (7200, 3600)])
def test_chart_uses_readable_units(seconds, expected_unit):
    assert chart_unit([{"网站": seconds}])[0] == expected_unit


def test_durations_and_local_application_names():
    assert short_duration(5 * 3600 + 84) == "5 小时 1 分"
    assert short_duration(.2) == "<1 秒"
    assert duration_parts(3660) == (("1", "小时"), ("1", "分钟"))
    assert duration_parts(11) == (("11", "秒"),)
    assert get_display_name("NOTEPAD.EXE", "notepad.exe") == "记事本"
    assert get_display_name("explorer.exe", "explorer.exe") == "文件资源管理器"
    assert get_display_name("中文应用.exe", "") == "中文应用"


VALID = {"poll_interval_seconds": ".5", "min_session_seconds": "1.25", "checkpoint_seconds": "45",
         "retention_days": "0", "idle_timeout_seconds": "300"}


@pytest.mark.parametrize("key,value", [
    ("poll_interval_seconds", "NaN"), ("idle_timeout_seconds", "inf"),
    ("retention_days", "1.25"), ("min_session_seconds", "-1"),
    ("checkpoint_seconds", "1"), ("checkpoint_seconds", "not-a-number"),
    ("poll_interval_seconds", ".01"), ("retention_days", "1e99"),
])
def test_preference_validation_rejects_unsafe_values(key, value):
    with pytest.raises(ValueError):
        numeric_settings({**VALID, key: value})


def test_preference_validation_retains_fractional_sessions():
    result = numeric_settings(VALID)
    assert result["min_session_seconds"] == 1.25
    assert type(result["retention_days"]) is int
    assert type(result["idle_timeout_seconds"]) is int


def test_search_returns_matching_titles_and_browser_fragments_only(tmp_path):
    from tracker.ui.record_row import record_details

    with UsageDB(tmp_path / "usage.db") as db:
        for i, (process, title, seconds) in enumerate((
            ("chrome.exe", "开发文档", 100), ("msedge.exe", "产品调研", 35),
            ("msedge.exe", "产品调研", 23), ("chrome.exe", "产品设计", 8),
        )):
            at = NOW + timedelta(minutes=i * 2)
            db.add_session(at, at + timedelta(seconds=seconds), process, title=title,
                           site="example.com", category="网站")
        groups = db.grouped_sessions_between(NOW, NOW + timedelta(minutes=20))
    assert len(groups) == 1 and len(groups[0]["parts"]) == 3
    assert groups[0]["title"] == "开发文档"
    shortlisted = filter_groups(groups, query="产品 example")
    assert len(shortlisted) == 1 and shortlisted[0]["seconds"] == 66
    assert shortlisted[0]["count"] == 3
    assert "产品设计" in record_details(shortlisted[0])
    assert "开发文档" not in record_details(shortlisted[0])
    only_edge = filter_groups(groups, query="msedge 产品")
    assert only_edge[0]["seconds"] == 58
    assert only_edge[0]["process"] == "msedge.exe"
    assert only_edge[0]["title"] == "产品调研"
    assert not filter_groups(groups, query="chrome 调研")
    assert groups[0]["seconds"] == 166
