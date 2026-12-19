"""同期对比仅使用隔离的临时数据库。"""
from datetime import datetime, timedelta

import pytest

from tracker import db as db_module
from tracker import overrides
from tracker.db import UsageDB
from tracker.ui.comparison import compare_usage

DAY = timedelta(days=1)
MONDAY = datetime(2026, 1, 5)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(db_module, "project_root", lambda: tmp_path)
    monkeypatch.setattr(overrides, "project_root", lambda: tmp_path)
    monkeypatch.setattr(overrides, "_cache", None)
    monkeypatch.setattr(overrides, "_mtime", None)
    with UsageDB(tmp_path / "comparison.db") as database:
        yield database


def test_daily_only_counts_elapsed_part_of_previous_day(db):
    previous = MONDAY - DAY
    db.add_session(previous, previous + timedelta(minutes=30), "a.exe")
    db.add_session(previous.replace(hour=10), previous.replace(hour=11), "b.exe")
    db.add_session(previous.replace(hour=14), previous.replace(hour=15), "c.exe")
    sql = []
    db.conn.set_trace_callback(sql.append)
    end = MONDAY.replace(hour=10, minute=15)
    assert compare_usage(db, MONDAY, end, weekly=False, total=21 * 60) == "较昨日同期少 24 分钟"
    assert len(sql) == 1
    assert "window_title" not in sql[0] and "url" not in sql[0]


def test_weekly_cutoff_in_previous_year(db):
    previous = MONDAY - 7 * DAY
    tuesday = previous + DAY
    db.add_session(previous, previous + timedelta(hours=2), "a.exe")
    db.add_session(tuesday.replace(hour=11), tuesday.replace(hour=13), "b.exe")
    db.add_session(tuesday + DAY, tuesday + 2 * DAY, "c.exe")
    end = MONDAY + timedelta(days=1, hours=12)
    result = compare_usage(db, MONDAY, end, weekly=True, total=4 * 3600 + 12 * 60)
    assert result == "较上周同期多 1 小时 12 分"


def test_entire_day_uses_previous_calendar_date_and_splits_midnight(db):
    start = datetime(2024, 3, 1)
    db.add_session(start - timedelta(seconds=1), start + timedelta(seconds=30), "a.exe")
    assert compare_usage(db, start, start + DAY, weekly=False, total=1) == "与前一天持平"
    assert compare_usage(db, start, start + DAY, weekly=False, total=30) == "较前一天多 29 秒"


def test_no_baseline_or_no_current_record_hides_comparison(db):
    end = MONDAY.replace(hour=11)
    db.add_session(end - DAY, end - DAY + timedelta(minutes=30), "later.exe")
    assert compare_usage(db, MONDAY, end, weekly=False, total=180) == ""
    sql = []
    db.conn.set_trace_callback(sql.append)
    assert not compare_usage(db, MONDAY, end, weekly=False, total=0)
    assert not compare_usage(db, MONDAY, MONDAY, weekly=False, total=10)
    assert not sql


def test_fractional_boundaries_and_duration_rounding(db):
    previous = MONDAY - DAY
    db.add_session(previous, previous + timedelta(seconds=1.375), "a.exe")
    db.add_session(previous + timedelta(seconds=2), previous + timedelta(seconds=4.5), "b.exe")
    start = previous + timedelta(milliseconds=250)
    end = previous + timedelta(seconds=4.125)
    assert db.elapsed_seconds_between(start, end) == 3.25
    assert db.elapsed_seconds_between(start, start) == 0
    assert db.elapsed_seconds_between(previous, previous + DAY) == 3.875
    assert compare_usage(db, MONDAY, end + DAY, weekly=False, total=3.8) == "与昨日同期持平"
