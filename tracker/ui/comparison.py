"""概览页的同期对比。日期由调用方决定，复用当前快照中的总时长。"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..db import UsageDB
from ..utils import short_duration


def compare_usage(db: UsageDB, start: datetime, end: datetime, *, weekly: bool, total: float) -> str:
    """按截至同一时刻的已记录时长对比，两边任意一边缺少记录时不作推断。"""
    offset = timedelta(days=7 if weekly else 1)
    elapsed = end - start
    if total <= 0 or not timedelta(0) < elapsed <= offset or start.toordinal() <= offset.days:
        return ""
    previous = db.elapsed_seconds_between(start - offset, end - offset)
    if previous <= 0:
        return ""
    reference = "上周同期" if weekly else "昨日同期"
    if elapsed == offset:
        reference = "上周" if weekly else "前一天"
    # 先做差再舍入，避免两个接近的分段总时长因浮点误差出现“多 0 秒”。
    difference = round(total - previous, 3)
    if abs(difference) < 1:
        return f"与{reference}持平"
    direction = "多" if difference > 0 else "少"
    seconds = abs(difference)
    if seconds >= 60:
        seconds = 60 * int(seconds / 60 + .5)
    return f"较{reference}{direction} {short_duration(seconds)}"
