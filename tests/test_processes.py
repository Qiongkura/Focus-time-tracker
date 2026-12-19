from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tracker import processes


def test_process_paths_reuse_one_snapshot_and_refresh_misses(monkeypatch):
    now = [100.0]
    snapshots = []
    queries = []

    def snapshot():
        snapshots.append(now[0])
        return {"code.exe": 1, "changed.exe": 2} if len(snapshots) == 1 else {"new.exe": 3}

    def query(pid):
        queries.append(pid)
        return {1: "Code.exe", 2: "other.exe", 3: "New.exe"}[pid]

    monkeypatch.setattr(processes, "_snapshot_pids", snapshot)
    monkeypatch.setattr(processes, "process_path", query)
    monkeypatch.setattr(processes.time, "monotonic", lambda: now[0])
    paths = processes.ProcessPaths()
    assert paths.resolve("CODE.EXE") == "Code.exe"
    assert paths.resolve("code.exe") == "Code.exe"
    assert not paths.resolve("changed.exe")  # PID 复用
    assert not paths.resolve("new.exe")
    for i in range(100):
        assert not paths.resolve(f"missing{i}.exe")
    assert queries == [1, 2]
    assert snapshots == [100.0]
    now[0] += 11
    assert paths.resolve("new.exe") == "New.exe"
    assert not paths.resolve("Code.exe")
    assert len(snapshots) == 2


@pytest.mark.skipif(os.name != "nt", reason="需要 Win32")
def test_process_path_of_current_interpreter():
    path = Path(processes.process_path(os.getpid()))
    # Windows 的虚拟环境可通过重定向器启动基础解释器，内核返回后者的路径。
    assert path.samefile(sys.executable) or path.samefile(sys._base_executable)
    assert path.name.lower() in processes._snapshot_pids()
