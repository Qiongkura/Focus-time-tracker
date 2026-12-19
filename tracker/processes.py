"""Win32 进程路径查询。采集按 PID 实时读取，界面按名称共用短期快照。"""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_TH32CS_SNAPPROCESS = 0x00000002
_CACHE_SECONDS = 10


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


_kernel = ctypes.windll.kernel32 if os.name == "nt" else None
if _kernel:
    _kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for _fn in (_kernel.Process32FirstW, _kernel.Process32NextW):
        _fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
        _fn.restype = wintypes.BOOL


def process_path(pid: int) -> str:
    if not _kernel:
        return ""
    handle = _kernel.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if _kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        _kernel.CloseHandle(handle)


def _snapshot_pids() -> dict[str, int]:
    """枚举一次进程表，仅保存每个文件名第一次出现的 PID。"""
    if not _kernel:
        return {}
    snap = _kernel.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return {}
    try:
        entry = _ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        pids = {}
        ok = _kernel.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            pids.setdefault(entry.szExeFile.lower(), entry.th32ProcessID)
            ok = _kernel.Process32NextW(snap, ctypes.byref(entry))
        return pids
    finally:
        _kernel.CloseHandle(snap)


class ProcessPaths:
    """供 Tk 主线程查询，快照到期时连同未命中的缓存一起刷新。"""

    def __init__(self):
        self._expires = 0.0
        self._pids: dict[str, int] = {}
        self._paths: dict[str, str] = {}

    def resolve(self, process: str) -> str:
        if not process:
            return ""
        now = time.monotonic()
        if now >= self._expires:
            self._pids = _snapshot_pids()
            self._paths.clear()
            self._expires = now + _CACHE_SECONDS
        key = process.lower()
        if key not in self._paths:
            pid = self._pids.get(key)
            path = process_path(pid) if pid else ""
            # 快照中的进程可能已退出，避免把复用此 PID 的其他程序图标挂到旧行。
            self._paths[key] = path if os.path.basename(path).lower() == key else ""
        return self._paths[key]
