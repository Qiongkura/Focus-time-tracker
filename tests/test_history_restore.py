"""在线恢复只导入会话，失败保留原数据，恢复前留存独立备份。"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest

from tracker import overrides
from tracker.db import UsageDB, inspect_backup

WHEN = datetime(2026, 5, 12, 13)


@pytest.fixture
def history(tmp_path, monkeypatch):
    monkeypatch.setattr(overrides, "project_root", lambda: tmp_path)
    monkeypatch.setattr(overrides, "_cache", None)
    monkeypatch.setattr(overrides, "_mtime", None)
    source = tmp_path / "源数据 #1.db"
    with UsageDB(source) as old:
        old.add_session(WHEN, WHEN + timedelta(minutes=1), "first.exe")
        old.add_session(WHEN, WHEN + timedelta(hours=1), "second.exe", title="第二条")
        old.conn.execute("CREATE TABLE unrelated (extra TEXT)")
    with UsageDB(tmp_path / "usage.db") as db:
        db.add_session(WHEN, WHEN + timedelta(seconds=10), "current.exe")
        yield db, source, tmp_path / "恢复前.db"


def test_replaces_sessions_only_and_keeps_a_snapshot(history):
    db, source, save = history
    assert inspect_backup(source) == (2, "2026-05-12", "2026-05-12")
    assert overrides.set_override("first.exe", "游戏")
    assert db.restore_history(source, save) == 2
    assert db.conn.execute("SELECT process, category FROM sessions ORDER BY id").fetchall() == [
        ("first.exe", "游戏"), ("second.exe", "应用")]
    assert not db.conn.execute("SELECT 1 FROM sqlite_master WHERE name='unrelated'").fetchone()
    assert db.conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert db.restore_history(save, save.with_name("next.db")) == 1
    assert db.conn.execute("SELECT process FROM sessions").fetchone() == ("current.exe",)


@pytest.mark.parametrize("damage", ["duration=-1", "start_time='broken'", "end_time='2001-01-01'"])
def test_restore_failure_mid_transaction_rolls_back(history, damage):
    db, source, save = history
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute(f"UPDATE sessions SET {damage} WHERE id=2")
    with pytest.raises(ValueError):
        db.restore_history(source, save)
    assert db.conn.execute("SELECT process FROM sessions").fetchall() == [("current.exe",)]
    assert inspect_backup(save)[0] == 1


def test_restore_keeps_existing_backup_and_database_on_failure(history):
    db, source, save = history
    save.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        db.restore_history(source, save)
    with pytest.raises(ValueError):
        db.restore_history(db.db_path, save)
    assert save.read_bytes() == b"original"
    assert db.count_sessions() == 1


def test_restore_legacy_sessions_without_category(history):
    db, source, save = history
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("ALTER TABLE sessions RENAME TO original")
        conn.execute("CREATE TABLE sessions AS SELECT id, process, exe_path, window_title, "
                     "start_time, end_time, duration FROM original")
    assert db.restore_history(source, save) == 2
    assert db.conn.execute("SELECT DISTINCT category, site, url FROM sessions").fetchall() == [
        ("应用", "", "")]
