"""手动专注倒计时。界面按需读取剩余时间，无需依赖固定的刷新频率。"""
from __future__ import annotations

import math
import time
from collections.abc import Callable


class FocusTimer:
    """单调时钟负责计时，只有 tick() 会触发完成事件。"""

    def __init__(self, minutes: int = 25, *, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._state = "idle"
        self.select(minutes)

    @property
    def minutes(self) -> int:
        return self._minutes

    @property
    def state(self) -> str:
        return self._state

    def select(self, minutes: int) -> bool:
        """一轮进行中（含暂停）保留原时长。"""
        if self._state not in ("idle", "done"):
            return False
        if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes < 1:
            raise ValueError("专注时长须为正整数分钟")
        self._minutes = minutes
        self.reset()
        return True

    def reset(self) -> None:
        self._state = "idle"
        self._seconds = self._minutes * 60

    def start(self) -> None:
        if self._state == "running":
            return
        if self._state == "done":
            self.reset()
        self._deadline = self._clock() + self._seconds
        self._state = "running"

    def _left(self) -> float:
        if self._state != "running":
            return self._seconds
        return max(0.0, min(self._seconds, self._deadline - self._clock()))

    def pause(self) -> None:
        if self._state == "running":
            left = self._left()
            # 到点后交给 tick 通知，避免卡在暂停的 00:00。
            if left > 0:
                self._seconds = left
                self._state = "paused"

    def tick(self) -> bool:
        if self._state != "running" or self._left() > 0:
            return False
        self._seconds = 0
        self._state = "done"
        return True

    @property
    def remaining(self) -> int:
        return math.ceil(self._left())

    @property
    def progress(self) -> float:
        return 1 - self._left() / (self._minutes * 60)

    @property
    def display(self) -> str:
        minutes, seconds = divmod(self.remaining, 60)
        return f"{minutes:02d}:{seconds:02d}"
