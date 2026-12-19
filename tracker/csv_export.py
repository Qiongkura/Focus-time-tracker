"""将本地记录写成 Excel 可直接打开的 CSV。"""
from __future__ import annotations

import csv
from pathlib import Path
from tempfile import NamedTemporaryFile


def _cell(value):
    # 窗口标题、网址等来自外部应用。让电子表格把可能的公式当成文本。
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path, header, rows) -> int:
    """逐行写入同目录临时文件，全部成功后才替换目标文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    temp = NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="",
                              dir=path.parent, suffix=".tmp", delete=False)
    try:
        with temp:
            writer = csv.writer(temp)
            writer.writerow(header)
            for row in rows:
                writer.writerow(map(_cell, row))
                count += 1
        Path(temp.name).replace(path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return count


def export_groups(path, groups) -> int:
    header = ("小时", "分类", "进程", "站点", "代表窗口标题", "时长(秒)", "片段数")
    rows = ((g["hour"].strftime("%Y-%m-%d %H:00"), g["category"], g["process"], g["site"],
             g["title"], round(g["seconds"], 3), g["count"]) for g in groups)
    return write_csv(path, header, rows)
