"""列表页的搜索框与可收窄的导出按钮。"""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..icons import draw_icon
from ..widgets import RoundedButton, RoundedCard

s = theme.scale


class SearchField(RoundedCard):
    """提示文字不进入输入内容，清空按钮不抢走键盘焦点。"""

    def __init__(self, parent, prompt, clear, *, compact=None):
        super().__init__(parent, width=s(244), height=s(36), radius=theme.CONTROL_RADIUS,
                         cursor="xterm")
        draw_icon(self, s(19), s(18), "search", theme.SUB, 16)
        self.value = tk.StringVar(master=self)
        self.entry = tk.Entry(self, textvariable=self.value, font=theme.font(10), bd=0,
                              highlightthickness=0, fg=theme.TEXT, bg=theme.CARD_BG,
                              insertbackground=theme.ACCENT)
        self.entry.place(x=s(34), rely=.5, anchor="w", relwidth=1, width=-s(70))
        self.prompt = tk.Label(self.entry, text=prompt, bg=theme.CARD_BG, anchor="w",
                               fg=theme.SUB, font=theme.font(9), bd=0, cursor="xterm")
        self.clear = RoundedButton(
            self, text="", icon="close", width=26, height=26, fill=theme.CARD_BG,
            fg=theme.SUB, bg=theme.CARD_BG, hover=theme.ACCENT_LIGHTER, command=clear)
        for widget in (self, self.prompt):
            widget.bind("<Button-1>", lambda e: self.entry.focus_set())
        if compact:
            self.entry.bind("<Configure>", lambda e: self.prompt.configure(
                text=prompt if e.width >= s(192) else compact if e.width >= s(92) else "搜索"))
        self.entry.bind("<FocusIn>", lambda e: self._style(True))
        self.entry.bind("<FocusOut>", lambda e: self._style(False))
        self.value.trace_add("write", lambda *_: self._style(self.focus_get() == self.entry))
        self._style(False)

    def _style(self, focused):
        self._outline = theme.ACCENT if focused else theme.BORDER
        self.itemconfigure("shape", outline=self._outline)
        if self.value.get():
            self.clear.place(relx=1, x=-s(5), rely=.5, anchor="e")
        else:
            self.clear.place_forget()
        if focused or self.value.get():
            self.prompt.place_forget()
        else:
            self.prompt.place(relwidth=1, rely=.5, anchor="w")


class ExportButton(RoundedButton):
    """与页标题和日期控件共享一行，最小窗口下保留文字。"""

    def __init__(self, header, text, command):
        super().__init__(header, text=text, icon="export", width=108, height=36, command=command)
        self._label = text
        self._compact = False
        self.set_disabled(True)
        header.bind("<Configure>", self._fit, add="+")

    def _fit(self, event):
        compact = event.width < s(610)
        if compact != self._compact:
            self._compact = compact
            self.configure(width=s(48 if compact else 108))
            self.set_text("导出" if compact else self._label)
            self.set_icon(None if compact else "export")
