"""Windows 便携版入口。默认打开仪表盘，后台采集和离线报告共用命令行实现。"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

from main import main as run_cli


def _report_failure(exc, dashboard):
    """无控制台时保留最近一次致命错误。后台进程不弹出系统对话框。"""
    log = Path(sys.executable).resolve().parent / "启动错误.log"
    hint = ""
    try:
        log.write_text("".join(traceback.format_exception(exc)), encoding="utf-8")
        hint = f"\n\n详细信息已写入\n{log}"
    except OSError:
        pass
    if dashboard:
        import ctypes

        text = ("请将完整的程序文件夹解压到可写入的位置，检查数据目录和配置文件后重试。"
                f"\n\n{exc}{hint}")
        ctypes.windll.user32.MessageBoxW(None, text, "屏幕使用时间未能启动", 0x10)


def main():
    args = sys.argv[1:]
    dashboard = not args or args[0] not in ("start", "stop", "report")
    if dashboard:
        args = ["dashboard", "--minimized"] if "--minimized" in args else ["dashboard"]
    try:
        run_cli(args)
    except Exception as exc:
        if not getattr(sys, "frozen", False):
            raise
        _report_failure(exc, dashboard)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
