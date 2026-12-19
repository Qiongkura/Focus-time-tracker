"""小时记录的单行绘制。翻页复用画布，展开时才排版长标题。"""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..icons import draw_icon
from ..utils import fmt_date
from ..widgets import ScrollArea, draw_identity, rounded_polygon
from .common import fit_text, short_duration

s = theme.scale
RANGE_WIDTH = 117
BADGE_WIDTH = 68
DURATION_WIDTH = 116
ROW_HEIGHT = 58


class RecordRow(tk.Canvas):
    """用一个画布排版图文，避免一页创建数百个独立的 Windows 窗口。"""

    def __init__(self, parent):
        super().__init__(parent, width=1, height=s(ROW_HEIGHT), highlightthickness=0,
                         bd=0, bg=theme.CARD_BG, cursor="hand2", takefocus=True)
        self.chip = tk.Label(self, font=theme.font(9), bd=0, padx=0, pady=0)
        self._badge = self.create_window(0, 0, window=self.chip)
        self._group = None
        self._expanded = False
        self._reveal_on_resize = False
        self._width = 0
        self.bind("<Configure>", self._resize)
        self.bind("<Enter>", lambda e: self.configure(bg="#F8F7FF"))
        self.bind("<Leave>", lambda e: self.configure(bg=theme.CARD_BG))
        self.bind("<FocusIn>", lambda e: self.configure(bg=theme.ACCENT_LIGHTER))
        self.bind("<FocusOut>", lambda e: self.configure(bg=theme.CARD_BG))
        for event in ("<ButtonRelease-1>", "<Return>", "<space>"):
            self.bind(event, self.toggle)
        self.chip.bind("<ButtonRelease-1>", self.toggle)

    def set_record(self, group, week, name, image):
        if not self._group or any(self._group[k] != group[k] for k in ("identity", "hour", "category")):
            self._expanded = False
            self._reveal_on_resize = False
        self._group = group
        self._week = week
        self._name = name
        self._image = image
        bg, fg = theme.BADGES.get(group["category"], theme.BADGES["系统"])
        self.chip.configure(text=group["category"], bg=bg, fg=fg)
        self._draw()

    def toggle(self, _event=None):
        self._expanded = not self._expanded
        self._reveal_on_resize = self._expanded
        self._draw()
        return "break"

    def _resize(self, event):
        if self._width != event.width:
            self._width = event.width
            self._draw()
        if self._reveal_on_resize and event.height > s(ROW_HEIGHT):
            self._reveal_on_resize = False
            ScrollArea.reveal(self, resized=True)

    def _draw(self):
        w = self._width
        g = self._group
        if w <= s(320) or g is None:
            return
        self.delete("ink")
        hour = g["hour"]
        x = s(RANGE_WIDTH)
        center = s(ROW_HEIGHT / 2)
        badge_x = w - s(DURATION_WIDTH + BADGE_WIDTH / 2)
        draw_identity(self, x+s(14), center, 28, self._name, self._image, tags="ink")
        name_x = x + s(39)
        limit = badge_x - s(BADGE_WIDTH / 2 + 10) - name_x
        count = f"{g['count']} 个片段"
        secondary = g["title"] or g["process"]
        if secondary == self._name:
            secondary = g["process"]
        if self._week:
            secondary = count + "  ·  " + secondary
        secondary = " ".join(secondary.split())
        draw_icon(self, s(15), center, "down" if self._expanded else "next",
                  theme.ACCENT if self._expanded else theme.SUB, size=14, tags="ink")
        self.create_text(s(29), s(18), text=f"{hour:%H}:00 – {hour.hour + 1:02}:00", anchor="w",
                         font=theme.number(9, False), fill=theme.TEXT, tags="ink")
        self.create_text(s(29), s(39), text=fmt_date(hour) if self._week else count,
                         anchor="w", font=theme.font(8), fill=theme.SUB, tags="ink")
        self.create_text(name_x, s(18), text=fit_text(self, self._name, theme.font(10, True), limit),
                         anchor="w", font=theme.font(10, True), fill=theme.TEXT, tags="ink")
        self.create_text(name_x, s(39), text=fit_text(self, secondary, theme.font(9), limit),
                         anchor="w", font=theme.font(9), fill=theme.SUB, tags="ink")
        self.create_text(w-s(16), s(20), text=short_duration(g["seconds"]), anchor="e",
                         font=theme.font(10, True), fill=theme.TEXT, tags="ink")
        self._draw_duration(w-s(16), g)
        self.coords(self._badge, badge_x, center)
        self.create_polygon(rounded_polygon(badge_x-s(23), center-s(12), badge_x+s(23),
                                            center+s(12), s(7)), smooth=True,
                            fill=self.chip.cget("bg"), outline="", tags="ink")
        height = s(ROW_HEIGHT)
        if self._expanded:
            detail = self.create_text(
                s(44), height+s(10), text=record_details(g), anchor="nw", fill=theme.TEXT,
                font=theme.font(9), width=w-s(68), tags="ink")
            bottom = self.bbox(detail)[3] + s(16)
            shade = self.create_polygon(
                rounded_polygon(s(14), height, w-s(14), bottom-s(5), s(10)),
                smooth=True, outline="", fill=theme.ACCENT_LIGHTER, tags="ink")
            self.tag_lower(shade, detail)
            self.create_line(s(30), height+s(13), s(30), bottom-s(18), width=s(3),
                             fill=theme.ACCENT, capstyle="round", tags="ink")
            height = bottom
        if height != self.winfo_reqheight():
            self.configure(height=height)

    def _draw_duration(self, right, group):
        color = theme.CATEGORY_META.get(group["category"], theme.CATEGORY_META["系统"])[1]
        span, y, width = s(80), s(39), s(5)
        start = right - span
        self.create_line(start, y, right, y, fill=theme.TRACK_BG, width=width,
                         capstyle="round", tags="ink")
        if group["seconds"] > 0:
            length = min(span, max(1, round(span * group["seconds"] / 3600)))
            self.create_line(start, y, start+length, y, fill=color, width=width,
                             capstyle="round", tags="ink")


def record_details(group):
    """展开时展示同小时内不同标题、浏览器的时长，限制极端数据的布局高度。"""
    parts = sorted(group.get("parts") or (group,), key=lambda p: p["seconds"], reverse=True)
    lines = []
    for part in parts[:6]:
        title = " ".join(part["title"].split()) or "无窗口标题"
        label = part["process"]
        if part["site"]:
            label += "  ·  " + part["site"]
        # 仅单段显示实际起止时刻，避免将多段之间的空闲时间误读为连续使用。
        if part["count"] == 1 and part.get("start") and part.get("end"):
            label = f"{part['start'][11:19]} – {part['end'][11:19]}    {label}"
        lines.append(f"{label}  ·  {part['count']} 个片段  ·  {short_duration(part['seconds'])}\n{title}")
    if len(parts) > 6:
        lines.append(f"还有 {len(parts) - 6} 项。可搜索标题或导出原始会话查看。")
    return "\n\n".join(lines)
