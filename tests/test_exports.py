"""导出使用临时数据库，覆盖筛选、最后一秒、失败回滚和空图。"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta

import pytest
from PIL import Image

from tracker.csv_export import export_groups, write_csv
from tracker.db import UsageDB
from tracker.report import generate_today_chart, generate_week_chart
from tracker.ui.records_page import filter_groups

DAY = datetime(2026, 6, 1)
END = DAY + timedelta(days=1)


def test_raw_and_grouped_csv_protect_spreadsheet_cells(tmp_path):
    raw, filtered = tmp_path / "all.csv", tmp_path / "filtered.csv"
    with UsageDB(tmp_path / "usage.db") as db:
        db.add_session(DAY, DAY + timedelta(seconds=18), "Code.exe", title="  =1+1")
        db.add_session(DAY + timedelta(hours=2), DAY + timedelta(hours=2, seconds=60),
                       "Game.exe", category="游戏", title="@title")
        assert db.export_sessions_csv(DAY, END, raw) == 2
        groups = filter_groups(db.grouped_sessions_between(DAY, END), category="游戏")
        assert export_groups(filtered, groups) == 1
        assert db.recent_sessions_between(DAY, END)[0]["title"] == "@title"
    assert raw.read_bytes().startswith(b"\xef\xbb\xbf")
    with raw.open(encoding="utf-8-sig", newline="") as src:
        rows = list(csv.reader(src))
        assert rows[1][6] == "'@title" and rows[2][6] == "'  =1+1"
    with filtered.open(encoding="utf-8-sig", newline="") as src:
        rows = list(csv.reader(src))
        assert len(rows) == 2
        assert rows[1][1:5] == ["游戏", "Game.exe", "", "'@title"]
        assert float(rows[1][5]) == 60


def test_csv_error_keeps_destination_and_cleans_temp(tmp_path):
    path = tmp_path / "existing.csv"
    path.write_text("previous", encoding="utf-8")

    def bad_source():
        yield ["a"]
        raise OSError("simulated failure")

    with pytest.raises(OSError):
        write_csv(path, ["header"], bad_source())
    assert path.read_text(encoding="utf-8") == "previous"
    assert list(tmp_path.iterdir()) == [path]


def test_export_cannot_replace_live_db(tmp_path):
    path = tmp_path / "usage.db"
    with UsageDB(path) as db, pytest.raises(ValueError):
        db.export_sessions_csv(DAY, END, path)
    with UsageDB(path) as db:
        assert db.count_sessions() == 0


def test_report_sums_both_views_and_never_queries_titles(tmp_path):
    with UsageDB(tmp_path / "test.db") as db:
        db.add_session(DAY + timedelta(minutes=59), DAY + timedelta(minutes=62),
                       "chrome.exe", title="sensitive", category="网站", site="example.org")
        db.add_session(END - timedelta(seconds=1), END + timedelta(seconds=2), "Code.exe")
        queries = []
        db.conn.set_trace_callback(queries.append)
        cutoff = END - timedelta(microseconds=1)
        hours, programs = db.report_breakdown(DAY, cutoff, hourly=True)
        assert hours[0]["网站"] == 60 and programs[1]["chrome.exe"] == 120
        assert programs[23]["Code.exe"] == 1
        days, programs = db.report_breakdown(DAY - timedelta(days=6), cutoff, hourly=False)
        assert len(days) == 7 and days[-1] == {"应用": 1, "网站": 180}
        assert programs[-1] == {"chrome.exe": 180, "Code.exe": 1}
        assert len(queries) == 2
        assert all("window_title" not in q and "url" not in q for q in queries)


@pytest.mark.parametrize("generate", [generate_today_chart, generate_week_chart])
@pytest.mark.parametrize("empty", [False, True])
def test_reports_can_render_to_png(tmp_path, generate, empty):
    with UsageDB(tmp_path / "test.db") as db:
        if not empty:
            for i in range(14):
                start = DAY + timedelta(minutes=i)
                db.add_session(start, start + timedelta(seconds=4 + i),
                               f"{i} 很长的应用名称很长的应用名称 $$$.exe", title="PRIVATE_TITLE")
        path = tmp_path / "reports" / "test.png"
        assert generate(db, path, now=END - timedelta(microseconds=1)) == path
    assert b"PRIVATE_TITLE" not in path.read_bytes()
    with Image.open(path) as image:
        assert image.format == "PNG"
        assert image.size == (1920, 1216)
        image.verify()
