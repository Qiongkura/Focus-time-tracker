"""用真实 SQLite 连接验证跨进程刷新、分组和时间边界。"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tracker.db import UsageDB
from tracker.ui.home_page import HomePageMixin

START = datetime(2026, 5, 4)
END = START + timedelta(days=7)


def test_period_summary_matches_individual_queries(tmp_path):
    with UsageDB(tmp_path / "usage.db") as db:
        for offset, duration, cat in [(0, 60, "游戏"), (60, 80, "应用"), (140, 10, "系统")]:
            t = START + timedelta(seconds=offset)
            db.add_session(t, t + timedelta(seconds=duration), "mixed.exe", category=cat)
        for i, (site, title) in enumerate([
            ("www.example.com", "Old"), ("example.com", "New - Google Chrome"),
            ("www.example.com", ""), ("other.net", "Other"),
        ]):
            t = START + timedelta(minutes=10 + i)
            db.add_session(t, t + timedelta(seconds=10), "chrome.exe", category="网站",
                           site=site, title=title, url=f"https://{site}/{i}?private")
        db.add_session(END, END + timedelta(seconds=1), "future.exe")

        snap = db.period_summary_between(START, END)
        assert snap["apps"] == db.desktop_summary_between(START, END)
        assert snap["sites"] == db.sites_summary_between(START, END)
        assert snap["cats"] == db.category_summary_between(START, END)
        assert snap["apps"] == [{"process": "mixed.exe", "category": "应用", "seconds": 140}]
        assert snap["by_category"]["应用"][0]["seconds"] == 80
        assert snap["by_category"]["游戏"][0]["seconds"] == 60
        assert snap["sites"][0] == {
            "site": "example.com", "count": 3, "seconds": 30,
            "title": "New", "url": "https://example.com/1",
        }


def test_snapshot_reuse_and_invalidation(tmp_path, monkeypatch):
    path = tmp_path / "usage.db"
    page = HomePageMixin()
    with UsageDB(path) as reader, UsageDB(path) as writer:
        page.db = reader
        calls = []
        query = reader.period_summary_between

        def count_query(start, end):
            calls.append((start, end))
            return query(start, end)

        monkeypatch.setattr(reader, "period_summary_between", count_query)
        assert page._period_snapshot(START, END)["apps"] == []
        writer.add_session(START, START + timedelta(seconds=45), "code.exe")
        snap = page._period_snapshot(START, END)
        assert snap["apps"][0]["seconds"] == 45
        assert page._period_snapshot(START, END + timedelta(seconds=2)) is snap
        assert len(calls) == 2

        # 分类变化不会改变记录数、最大 ID 或总时长，同连接和后台连接都需要刷新。
        with writer.conn:
            writer.conn.execute("UPDATE sessions SET category='游戏'")
        assert page._period_snapshot(START, END)["apps"][0]["category"] == "游戏"
        with reader.conn:
            reader.conn.execute("UPDATE sessions SET category='应用'")
        assert page._period_snapshot(START, END)["apps"][0]["category"] == "应用"
        reader.purge_all_sessions()
        assert not page._period_snapshot(START, END)["apps"]
        assert len(calls) == 5


def test_moving_end_includes_same_second_write_and_handles_clock_rollback(tmp_path):
    with UsageDB(tmp_path / "usage.db") as db:
        page = HomePageMixin()
        page.db = db
        db.add_session(END, END + timedelta(milliseconds=350), "quick.exe")
        assert not page._period_snapshot(START, END)["apps"]
        later = END + timedelta(seconds=1)
        assert page._period_snapshot(START, later)["apps"][0]["seconds"] == 0.35
        assert not page._period_snapshot(START, END)["apps"]
        assert not page._period_snapshot(later, later)["apps"]


def test_records_and_chart_preserve_fractional_duration_across_hours(tmp_path):
    with UsageDB(tmp_path / "usage.db") as db:
        start = START.replace(hour=9, minute=59, second=50)
        db.add_session(start, start + timedelta(seconds=3612.125), "code.exe")
        groups = db.grouped_sessions_between(START, END)
        buckets = db.hourly_usage_between(START, END)
        assert [g["hour"].hour for g in groups] == [11, 10, 9]
        assert [g["seconds"] for g in groups] == [2.125, 3600, 10]
        assert [buckets[h]["应用"] for h in (9, 10, 11)] == [10, 3600, 2.125]
        assert sum(g["seconds"] for g in groups) == pytest.approx(db.total_seconds_between(START, END))


def test_records_aggregate_all_rows_before_paging(tmp_path):
    with UsageDB(tmp_path / "usage.db") as db:
        with db.conn:
            db.conn.executemany(
                "INSERT INTO sessions(process, category, site, start_time, end_time, duration) "
                "VALUES ('chrome.exe', '网站', ?, ?, ?, 1)",
                ((("www." if i % 2 else "") + "example.com",
                  (START + timedelta(seconds=i)).isoformat(),
                  (START + timedelta(seconds=i + 1)).isoformat()) for i in range(2500)),
            )
        groups = db.grouped_sessions_between(START, END)
        assert len(groups) == 1
        assert groups[0]["count"] == groups[0]["seconds"] == 2500
        assert groups[0]["identity"] == "example.com"
