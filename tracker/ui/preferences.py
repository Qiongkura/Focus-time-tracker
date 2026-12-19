"""偏好设置使用的开关、分区与输入校验。"""
from __future__ import annotations

import math
import tkinter as tk

from .. import theme
from ..config import MIN_CHECKPOINT_SECONDS, MIN_POLL_INTERVAL
from ..icons import draw_icon
from ..widgets import RoundedButton, RoundedCard, rounded_polygon

s = theme.scale

# 配置字段、中文名、单位、最小值、微调步幅、提示
NUMERIC_FIELDS = (
    ("poll_interval_seconds", "采样间隔", "秒", MIN_POLL_INTERVAL, .5, "检查前台窗口的频率"),
    ("min_session_seconds", "最短记录", "秒", 0, 1, "忽略短于该时长的片段"),
    ("checkpoint_seconds", "保存间隔", "秒", MIN_CHECKPOINT_SECONDS, 5, "持续使用同一应用时定期保存"),
    ("idle_timeout_seconds", "空闲暂停", "秒", 0, 60, "无键鼠操作时暂停，填 0 关闭"),
    ("retention_days", "历史保留", "天", 0, 30, "0 表示永久保留"),
)


def numeric_settings(inputs):
    result = {}
    for key, label, unit, low, _, _hint in NUMERIC_FIELDS:
        try:
            value = float(inputs[key])
        except (ValueError, OverflowError):
            raise ValueError(f"{label}需要填写数字") from None
        if not math.isfinite(value) or value < low:
            raise ValueError(f"{label}应为不小于 {low:g} {unit}的有效数字")
        if key in ("idle_timeout_seconds", "retention_days"):
            if not value.is_integer():
                raise ValueError(f"{label}需要填写整数")
            value = int(value)
        if key == "retention_days" and value > 365000:
            raise ValueError("历史保留天数过大。需要永久保留请填写 0")
        result[key] = value
    if result["checkpoint_seconds"] < result["min_session_seconds"]:
        raise ValueError("保存间隔不能短于最短记录时长")
    return result


class NumberField(RoundedCard):
    """可直接输入，或用加减按钮、上下方向键微调。滚轮留给页面。"""

    def __init__(self, parent, variable, low, high, step):
        super().__init__(parent, width=s(132), height=s(36), radius=11,
                         bg=theme.CARD_BG, fill=theme.SECONDARY_BG)
        self.variable = variable
        self.low, self.high, self.step = low, high, step
        style = dict(width=28, height=26, radius=7, font=theme.number(13), fg=theme.ACCENT,
                     bg=theme.SECONDARY_BG, fill=theme.SECONDARY_BG, hover=theme.ACCENT_LIGHT)
        self.minus = RoundedButton(self, "−", command=lambda: self.adjust(-1), **style)
        self.minus.place(x=s(5), rely=.5, anchor="w")
        self.entry = tk.Entry(self, textvariable=variable, justify="center", bd=0,
                              highlightthickness=0, font=theme.number(11), fg=theme.TEXT_TITLE,
                              bg=theme.SECONDARY_BG, selectbackground=theme.ACCENT,
                              selectforeground="white", insertbackground=theme.ACCENT)
        self.entry.place(relx=.5, rely=.5, width=s(64), anchor="center")
        self.plus = RoundedButton(self, "+", command=lambda: self.adjust(1), **style)
        self.plus.place(relx=1, x=-s(5), rely=.5, anchor="e")
        self.entry.bind("<FocusIn>", lambda e: self._border(theme.ACCENT))
        self.entry.bind("<FocusOut>", lambda e: self._border(theme.BORDER))
        self.entry.bind("<Up>", lambda e: self.adjust(1))
        self.entry.bind("<Down>", lambda e: self.adjust(-1))

    def _border(self, color):
        self._outline = color
        self.itemconfigure("shape", outline=color)

    def adjust(self, direction):
        try:
            value = float(self.variable.get())
            if not math.isfinite(value):
                raise ValueError
        except ValueError:
            self.entry.focus_set()
            self.entry.selection_range(0, "end")
            return "break"
        if (direction > 0 and value >= self.high) or (direction < 0 and value <= self.low):
            return "break"
        new = min(self.high, max(self.low, value + direction * self.step))
        if new != value:
            self.variable.set(f"{new:g}")
        return "break"


class ExcludeChip(RoundedButton):
    """只有点按右端的 × 才移除排除项，键盘仍可聚焦并确认。"""

    def __init__(self, parent, label, command):
        super().__init__(parent, label, height=28, font=theme.font(9), fg=theme.ACCENT,
                         fill=theme.ACCENT_LIGHTER, hover=theme.ACCENT_LIGHT, command=command)
        self.bind("<Enter>", self._motion)
        self.bind("<Motion>", self._motion)
        self.bind("<Button-1>", lambda e: self._state("_pressed", self._hit(e)))

    def _hit(self, event):
        return self.winfo_width() - s(28) <= event.x < self.winfo_width()

    def _motion(self, event):
        hit = self._hit(event)
        self.configure(cursor="hand2" if hit else "arrow")
        self._state("_hover", hit)

    def _release(self, event):
        if self._hit(event):
            super()._release(event)
        else:
            self._state("_pressed", False)


class Switch(RoundedButton):
    def __init__(self, parent, variable):
        self.variable = variable
        super().__init__(parent, text="", width=48, height=29, command=self.toggle)
        variable.trace_add("write", lambda *_: self._draw())

    def toggle(self):
        self.variable.set(not self.variable.get())

    def _draw(self, _event=None):
        self.delete("all")
        active = self.variable.get()
        color = theme.ACCENT if active else "#AAADBD"
        if self._disabled:
            color = "#D0CBED" if active else "#E3E4EC"
        elif self._hover or self._pressed:
            color = theme.ACCENT_HOVER if active else "#86899F"
        w, h = self.winfo_width(), self.winfo_height()
        if w <= s(10):
            return
        if self._focused and not self._disabled:
            self.create_polygon(rounded_polygon(1, 1, w-1, h-1, h/2), smooth=True,
                                fill="", outline=theme.ACCENT)
        p = s(3)
        self.create_polygon(rounded_polygon(p, p, w - p, h - p, h / 2), smooth=True,
                            fill=color, outline="")
        x = w - h / 2 if active else h / 2
        r = h / 2 - s(6)
        self.create_oval(x-r, h/2-r, x+r, h/2+r, fill="white", outline="")
        if active:
            draw_icon(self, h/2, h/2, "check", "white", 13)


class Section(RoundedCard):
    """跟随内部内容高度变化的圆角分区。"""

    def __init__(self, parent, title, icon, *, note=""):
        # 初始高度要覆盖嵌入内容的起点，否则 Canvas 不会映射 body，也收不到尺寸事件。
        super().__init__(parent, height=s(64))
        self.body = tk.Frame(self, bg=theme.CARD_BG)
        self._body_id = self.create_window(s(20), s(17), anchor="nw", window=self.body)
        heading = tk.Frame(self.body, bg=theme.CARD_BG)
        heading.pack(fill="x", pady=(0, s(12)))
        bg, fg = {"lock": theme.BADGES["网站"], "apps": theme.BADGES["系统"],
                  "folder": ("#E5F0FF", "#3475BB")}.get(icon, theme.BADGES["应用"])
        size = s(32)
        badge = tk.Canvas(heading, width=size, height=size, highlightthickness=0, bd=0,
                          bg=theme.CARD_BG)
        badge.pack(side="left", padx=(0, s(8)))
        badge.create_polygon(rounded_polygon(0, 0, size, size, s(10)), smooth=True, fill=bg)
        draw_icon(badge, size/2, size/2, icon, fg, 19)
        tk.Label(heading, text=title, font=theme.font(12, True), fg=theme.TEXT_TITLE,
                 bg=theme.CARD_BG).pack(side="left")
        if note:
            tk.Label(heading, text=note, font=theme.font(9), fg=theme.SUB,
                     bg=theme.CARD_BG).pack(side="right")
        self.bind("<Configure>", self._fit_width, add="+")
        self.body.bind("<Configure>", self._fit_height)

    def _fit_width(self, event):
        self.itemconfigure(self._body_id, width=max(1, event.width - s(40)))

    def _fit_height(self, event):
        if self.winfo_reqheight() != event.height + s(34):
            self.configure(height=event.height + s(34))

    def row(self, title, hint):
        tk.Frame(self.body, height=1, bg=theme.DIVIDER).pack(fill="x")
        row = tk.Frame(self.body, bg=theme.CARD_BG, height=s(65))
        row.pack(fill="x")
        row.pack_propagate(False)
        text = tk.Frame(row, bg=theme.CARD_BG)
        text.pack(side="left")
        tk.Label(text, text=title, font=theme.font(10, True), fg=theme.TEXT_TITLE,
                 anchor="w", bg=theme.CARD_BG).pack(anchor="w")
        tk.Label(text, text=hint, font=theme.font(9), fg=theme.SUB,
                 anchor="w", bg=theme.CARD_BG).pack(anchor="w", pady=(s(2), 0))
        return row

    def number(self, spec, variable):
        key, title, unit, low, step, hint = spec
        row = self.row(title, hint)
        tk.Label(row, text=unit, font=theme.font(9), fg=theme.SUB,
                 bg=theme.CARD_BG).pack(side="right", padx=(s(7), 0))
        field = NumberField(row, variable, low, 365000 if unit == "天" else 86400, step)
        field.pack(side="right")
        return field

    def switch(self, title, hint, variable):
        switch = Switch(self.row(title, hint), variable)
        switch.pack(side="right")
        return switch
