"""入口、备份和恢复只在临时数据目录中验证。"""
from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta

import pytest

import launcher
import main
from tracker.db import UsageDB, restore_backup
from tracker.lock import TrackingLock


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "project_root", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    data_dir = tmp_path / "data"
    (tmp_path / "config.json").write_text(json.dumps({"data_dir": str(data_dir)}), encoding="utf-8")
    path = data_dir / "usage.db"
    now = datetime(2026, 5, 1, 9)
    with UsageDB(path) as db:
        db.add_session(now, now + timedelta(seconds=90), "test.exe")
    return path


def test_cli_backup_restore_with_wal_and_capture_lock(store, tmp_path):
    backup = tmp_path / "备份 #1.db"
    with UsageDB(store) as db:
        now = datetime(2026, 5, 1, 10)
        db.add_session(now, now + timedelta(seconds=13), "new.exe")
        main.main(["backup", "--out", str(backup)])
        db.purge_all_sessions()
    assert backup.is_file()
    main.main(["restore", str(backup)])
    lock = TrackingLock(path=store.parent / "tracking.lock")
    assert lock.acquire()
    try:
        main.main(["restore", str(backup), "--force"])
        assert lock.holder_alive()
        with UsageDB(store) as db:
            assert db.count_sessions() == 0
    finally:
        lock.release()
    main.main(["restore", str(backup), "--force"])
    assert not lock.path.exists()
    with UsageDB(store) as db:
        assert db.count_sessions() == 2


@pytest.mark.parametrize("file_type", ["empty", "unrelated", "invalid", "same"])
def test_restore_rejects_bad_source_before_overwrite(store, tmp_path, file_type):
    backup = tmp_path / "bad.db"
    if file_type == "same":
        backup = store
    elif file_type == "unrelated":
        with closing(sqlite3.connect(backup)) as conn:
            conn.execute("CREATE TABLE sessions (id INTEGER PRIMARY KEY)")
    else:
        backup.write_bytes(b"" if file_type == "empty" else b"not a sqlite file")
    with pytest.raises((sqlite3.Error, ValueError)):
        restore_backup(backup, store)
    main.main(["restore", str(backup), "--force"])
    assert not (store.parent / "tracking.lock").exists()
    with UsageDB(store) as db:
        assert db.count_sessions() == 1
        with pytest.raises(ValueError):
            db.backup_to(store)


def test_demo_rejects_relative_alias_of_real_database(store):
    main.main(["demo", "--db", "data/usage.db"])
    with UsageDB(store) as db:
        assert db.count_sessions() == 1


@pytest.mark.parametrize("args,expected", [
    ([], ["dashboard"]),
    (["--minimized"], ["dashboard", "--minimized"]),
    (["start"], ["start"]),
    (["stop"], ["stop"]),
    (["report", "--days", "7"], ["report", "--days", "7"]),
])
def test_launcher_routes_to_shared_cli(monkeypatch, args, expected):
    calls = []
    monkeypatch.setattr(launcher, "run_cli", calls.append)
    monkeypatch.setattr(sys, "argv", ["launcher.py", *args])
    launcher.main()
    assert calls == [expected]
