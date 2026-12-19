"""首页分时柱图和分类环图。交互时使用同一份快照，不再查询数据库。"""
from __future__ import annotations

import math
import tkinter as tk
from datetime import timedelta

from PIL import Image, ImageDraw, ImageTk

from .. import theme
from ..icons import draw_icon
from ..utils import chart_unit, fmt_date
from ..widgets import RoundedButton, rounded_polygon
from .common import short_duration
from .periods import WEEKDAYS

s = theme.scale
WIDE_HEIGHT = 190
NARROW_HEIGHT = 244


def duration_parts(seconds):
    hours, rem = divmod(round(seconds), 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return ((str(hours), "小时"), (str(minutes), "分钟"))
    if minutes:
        return ((str(minutes), "分钟"), (str(secs), "秒"))
    return (("<1" if seconds and not secs else str(secs), "秒" if seconds else "分钟"),)


def _percent(fraction):
    return "<1%" if 0 < fraction < .005 else f"{fraction:.0%}"


def _ring_image(entries, size):
    """以 4 倍分辨率画圆环，极小的扇区也能保留颜色。"""
    span = size * 4
    image = Image.new("RGBA", (span, span))
    draw = ImageDraw.Draw(image)
    box = (0, 0, span - 1, span - 1)
    total = sum(entries.values())
    start = -90
    for category, value in entries.items():
        angle = 360 * value / total
        gap = min(2.6, angle * .16) if len(entries) > 1 else 0
        color = theme.CATEGORY_META[category][1]
        draw.arc(box, start + gap / 2, start + angle - gap / 2, color, width=round(span * .132))
        start += angle
    return image.resize((size, size), Image.Resampling.LANCZOS)


class UsageOverview(tk.Canvas):
    """同一张画布分两栏，窄窗口在柱图下方平铺分类。"""

    def __init__(self, parent, open_bucket, open_records):
        super().__init__(parent, height=s(WIDE_HEIGHT), width=1,
                         bg=theme.BG, highlightthickness=0, bd=0)
        self._on_open = open_bucket
        self._open_records = open_records
        self._buckets = []
        self._hover = self._category = None
        self._bounds = None
        self._entries = {}
        self._ring_key = None
        self._empty_action = RoundedButton(self, text="", width=128, height=36,
                                           fill=theme.ACCENT_LIGHTER, fg=theme.ACCENT,
                                           bg=theme.CARD_BG, command=lambda: self._empty[3]())
        self.bind("<Configure>", self._layout)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._highlight(None))
        self.bind("<ButtonRelease-1>", self._open)

    def update_data(self, snapshot, weekly, empty):
        self._empty = empty
        self._weekly = weekly
        self._start = snapshot["start"]
        self._totals = {cat: item["seconds"] for cat, item in snapshot["cats"].items()}
        if weekly:
            self._buckets = [
                snapshot["days"].get((self._start + timedelta(days=i)).date().isoformat(), {})
                for i in range(7)
            ]
        else:
            self._buckets = snapshot["hours"]
        self._values = [sum(bucket.values()) for bucket in self._buckets]
        self._peak = self._values.index(max(self._values)) if any(self._values) else None
        self._layout()

    def _panel(self, x1, x2, height):
        self.create_polygon(rounded_polygon(x1, 0, x2, height, s(theme.CARD_RADIUS)),
                            smooth=True, fill=theme.CARD_BG, outline=theme.BORDER, tags="panel")

    def _heading(self, x, icon, title):
        draw_icon(self, x + s(28), s(28), icon, theme.ACCENT, 19, tags="plot")
        self.create_text(x + s(45), s(28), text=title, fill=theme.TEXT_TITLE,
                         font=theme.font(11, True), anchor="w", tags="plot")

    def _layout(self, _event=None):
        w = self.winfo_width()
        if w < 80 or not self._buckets:
            return
        self._wide = w >= s(740)
        h = s(WIDE_HEIGHT if self._wide or not self._totals else NARROW_HEIGHT)
        if self.winfo_reqheight() != h:
            self.configure(height=h)
        self.delete("all")
        self._entries.clear()
        self._hover = self._category = self._bounds = None
        self.configure(cursor="")
        if not self._totals:
            self._panel(1, w-1, h-1)
            self._draw_empty(w)
            return
        self._empty_action.place_forget()
        self._split = min(round(w * .578), w - s(334)) if self._wide else w
        end = self._split - s(theme.GAP) if self._wide else w - 1
        self._panel(1, end, h-1)
        self._heading(0, "stats", "每日使用" if self._weekly else "分时使用")
        if self._wide:
            self._panel(self._split, w-1, h-1)
            self._heading(self._split, "pie", "分类占比")
        else:
            self.create_line(s(20), s(176), w-s(20), s(176), fill=theme.DIVIDER)
        self._bounds = (s(56), s(51), end - s(20), s(166))
        self._draw_bars()
        self._draw_details()

    def _draw_empty(self, w):
        title, detail, action, _command, icon = self._empty
        center = w // 2
        width = s(18)
        self.create_oval(center-width, s(17), center+width, s(53), fill=theme.ACCENT_LIGHTER, outline="")
        draw_icon(self, center, s(35), icon, theme.ACCENT, 18)
        self.create_text(center, s(75), text=title, font=theme.font(14, True), fill=theme.TEXT_TITLE)
        self.create_text(center, s(106), text=detail, font=theme.font(10),
                         fill=theme.SUB, width=w-s(60), justify="center")
        self._empty_action.set_text(action)
        self._empty_action.place(x=center, y=s(153), anchor="center")

    def _draw_bars(self):
        left, top, right, _ = self._bounds
        step = (right - left) / len(self._values)
        baseline = s(147)
        divisor, unit = chart_unit(self._buckets, hourly=not self._weekly)
        peak = max(self._values) / divisor
        tick = next((n for n in (1, 2, 3, 5, 10, 15, 20) if n*3 >= peak), math.ceil(peak/3))
        maximum = divisor * tick * 3
        half = min(s(23), step * .31)
        for i in range(4):
            y = baseline - (baseline - top) * i / 3
            self.create_line(left, y, right, y, fill=theme.DIVIDER, dash=(3, 4), tags="plot")
            self.create_text(left-s(6), y, text=str(tick*i) + (unit if i == 3 else ""),
                             font=theme.font(8), fill=theme.SUB, anchor="e", tags="plot")
        for i, bucket in enumerate(self._buckets):
            x = left + (i + .5) * step
            if not self._values[i]:
                self.create_line(x-half, baseline-1, x+half, baseline-1, fill=theme.BORDER,
                                 width=s(2), capstyle="round", tags="plot")
            y = baseline
            cats = [cat for cat in theme.CATEGORY_META if bucket.get(cat, 0) > 0]
            for j, cat in enumerate(cats):
                y1 = y - max(1, bucket[cat] / maximum * (baseline - top))
                radius = min(s(4), half, (y-y1)/2) if j == len(cats) - 1 else 0
                color = theme.CATEGORY_META[cat][1]
                if radius:
                    bar = rounded_polygon(x - half, y1, x + half, y, radius)
                    self.create_polygon(bar, smooth=True, fill=color, outline="", tags="plot")
                self.create_rectangle(x-half, y1+radius, x+half, y, fill=color, outline="", tags="plot")
                y = y1
            if self._weekly or i in (0, 4, 8, 12, 16, 20, 23):
                label = f"周{WEEKDAYS[i]}" if self._weekly else f"{i:02}"
                self.create_text(x, s(164), text=label, font=theme.font(9),
                                 fill=theme.SUB, tags="plot")

    def _draw_details(self):
        self.delete("details")
        hover = self._hover
        focus = self._totals if hover is None else self._buckets[hover]
        left, top, right, bottom = self._bounds
        if hover is None:
            hint = "高峰  " + self._range(self._peak) if self._peak is not None else ""
        else:
            hint = f"{self._range(hover)}    {short_duration(self._values[hover])}"
            step = (right - left) / len(self._values)
            x = left + hover * step
            stripe = self.create_polygon(
                rounded_polygon(x, top-s(6), x + step, bottom+s(10), s(5)), smooth=True,
                fill=theme.ACCENT_LIGHTER, outline="", tags="details")
            self.tag_lower(stripe, "plot")
        self.create_text(right, s(28), text=hint, anchor="e", font=theme.font(9),
                         fill=theme.ACCENT if hover is not None else theme.SUB, tags="details")
        w = self.winfo_width()
        if self._wide:
            diameter = min(s(118), w - self._split - s(240))
            center = self._split + s(22) + diameter // 2
            self._draw_ring(focus, center, s(111), diameter)
        total = sum(focus.values())
        for i, (category, (_, color)) in enumerate(theme.CATEGORY_META.items()):
            if self._wide:
                x = self._split + diameter + s(39)
                y, end = s(65 + i * 30), w - s(22)
            else:
                x = s(24) + (i % 2) * w / 2
                y, end = s(194 + i // 2 * 28), x + w / 2 - s(50)
            seconds = focus.get(category, 0)
            box = (x-s(8), y-s(14), end+s(8), y+s(14))
            if self._totals.get(category, 0):
                self._entries[category] = box
            if category == self._category:
                self.create_polygon(rounded_polygon(*box, s(7)), smooth=True,
                                    fill=theme.BADGES[category][0], outline="", tags="details")
            self.create_oval(x, y-s(4), x+s(8), y+s(4), fill=color, outline="", tags="details")
            self.create_text(x+s(16), y, text=category, anchor="w", font=theme.font(10),
                             fill=theme.TEXT, tags="details")
            self.create_text(end-s(42), y, text=short_duration(seconds) if seconds else "—", anchor="e",
                             font=theme.font(9), fill=theme.TEXT_TITLE, tags="details")
            pct = _percent(seconds / total) if total and seconds else "—"
            self.create_text(end, y, text=pct, anchor="e", font=theme.number(10, False),
                             fill=theme.SUB, tags="details")

    def _draw_ring(self, focus, x, y, diameter):
        entries = {cat: focus[cat] for cat in theme.CATEGORY_META if focus.get(cat, 0) > 0}
        if not entries:
            return
        key = (diameter, entries)
        if key != self._ring_key:
            self._ring = ImageTk.PhotoImage(_ring_image(entries, diameter), master=self)
            self._ring_key = key
        self.create_image(x, y, image=self._ring, tags="details")
        group = self._category or max(entries, key=entries.get)
        percent = _percent(entries[group] / sum(entries.values()))
        self.create_text(x, y-s(9), text=percent, font=theme.number(15), fill=theme.TEXT_TITLE, tags="details")
        self.create_text(x, y+s(13), text=group, font=theme.font(9), fill=theme.SUB, tags="details")

    def _range(self, index):
        if self._weekly:
            return f"周{WEEKDAYS[index]}  {fmt_date(self._start + timedelta(days=index))}"
        return f"{index:02}:00 – {index + 1:02}:00"

    def _hit(self, event):
        if not self._bounds:
            return None
        left, top, right, bottom = self._bounds
        if left <= event.x < right and top <= event.y < bottom:
            i = int((event.x - left) * len(self._values) / (right - left))
            if self._values[i]:
                return i
        return None

    def _legend_hit(self, event):
        for cat, (x1, y1, x2, y2) in self._entries.items():
            if x1 <= event.x < x2 and y1 <= event.y < y2:
                return cat
        return None

    def _motion(self, event):
        self._highlight(self._hit(event), self._legend_hit(event))

    def _highlight(self, value, category=None):
        if (value, category) != (self._hover, self._category):
            self._hover, self._category = value, category
            self.configure(cursor="hand2" if value is not None or category else "")
            self._draw_details()

    def _open(self, event):
        index = self._hit(event)
        category = self._legend_hit(event)
        if index is not None:
            self._on_open(index)
        elif category:
            self._open_records(category=category)
