"""概览、明细与分类共用的日期选择。区间均为左闭右开。"""
from __future__ import annotations

import calendar
import tkinter as tk
from datetime import date, datetime, timedelta

from .. import theme
from ..widgets import RoundedButton

PERIODS = ("今日", "昨日", "本周")
WEEKDAYS = "一二三四五六日"


def period_start(period: str, now: datetime) -> datetime:
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "本周":
        return day - timedelta(days=day.weekday())
    if period == "昨日":
        return day - timedelta(days=1)
    if period == "今日":
        return day
    return datetime.combine(date.fromisoformat(period), datetime.min.time())


def period_caption(period: str, now: datetime) -> str:
    start = period_start(period, now)
    if period == "本周":
        return f"{start:%m.%d} — {now:%m.%d}"
    year = f"{start.year} 年 " if start.year != now.year else ""
    return f"{year}{start.month} 月 {start.day} 日  周{WEEKDAYS[start.weekday()]}"


class CalendarPanel(tk.Frame):
    """嵌在应用窗口内的日历，避免多屏定位和系统级弹窗。"""

    def __init__(self, parent, selected, today, choose):
        super().__init__(parent, bg=theme.CARD_BG, highlightbackground=theme.BORDER,
                         highlightthickness=1, bd=0, padx=theme.scale(10), pady=theme.scale(10))
        self._today = today
        self._selected = selected
        self._choose = choose
        self._month = selected.replace(day=1)
        self._title = tk.Label(self, bg=theme.CARD_BG, fg=theme.TEXT_TITLE, font=theme.font(11, True))
        self._title.grid(row=0, column=1, columnspan=5)
        self._prev = self._arrow("previous", -1, 0)
        self._next = self._arrow("next", 1, 6)
        for col, name in enumerate(WEEKDAYS):
            tk.Label(self, text=name, bg=theme.CARD_BG, fg=theme.SUB,
                     font=theme.font(9)).grid(row=1, column=col, pady=theme.scale(6))
        self._days = []
        self._draw()

    def _arrow(self, icon, days, col):
        button = RoundedButton(self, text="", icon=icon, width=34, height=30, fg=theme.TEXT,
                               fill=theme.CARD_BG, command=lambda: self._change_month(days))
        button.grid(row=0, column=col)
        return button

    def _change_month(self, direction):
        step = -1 if direction < 0 else 32
        self._month = (self._month + timedelta(days=step)).replace(day=1)
        self._draw()

    def _draw(self):
        for widget in self._days:
            widget.destroy()
        self._days.clear()
        self._prev.set_disabled(self._month == date.min)
        self._next.set_disabled(self._month >= self._today.replace(day=1))
        self._title.config(text=f"{self._month.year} 年 {self._month.month} 月")
        month = calendar.Calendar().monthdayscalendar(self._month.year, self._month.month)
        for row, week in enumerate(month, 2):
            for col, day in enumerate(week):
                if not day:
                    continue
                value = self._month.replace(day=day)
                current = value == self._selected
                fg = theme.ACCENT if value == self._today else theme.TEXT
                btn = RoundedButton(self, text=str(day), width=36, height=32,
                                    fill=theme.ACCENT if current else theme.CARD_BG,
                                    fg="#FFFFFF" if current else fg, font=theme.number(10, current),
                                    command=lambda d=value: self._choose(d))
                btn.set_disabled(value > self._today)
                btn.grid(row=row, column=col)
                self._days.append(btn)
