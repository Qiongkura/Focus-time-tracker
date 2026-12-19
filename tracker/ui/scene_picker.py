"""偏好设置的本地风景选择器。只在卡片尺寸变化时重建缩略图。"""
from __future__ import annotations

import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageOps, ImageTk

from .. import theme
from ..config import LANDSCAPES
from ..icons import draw_icon
from ..widgets import RoundedButton, rounded_polygon
from .landscape import _source, rounded_surface
from .preferences import Section

s = theme.scale
SCENE_LABELS = {"lake": "湖畔", "coast": "海岸", "aurora": "极光"}


@lru_cache(maxsize=len(LANDSCAPES))
def _preview(name):
    image = _source(name).copy()
    image.thumbnail((960, 540), Image.Resampling.LANCZOS)
    return image


def _thumbnail(name, w, h):
    image = ImageOps.fit(_preview(name), (w, h), Image.Resampling.LANCZOS, centering=(.78, .5))
    shade = Image.new("L", (1, h))
    shade.putdata([round(190 * (y / h) ** 2.6) for y in range(h)])
    image.paste("#101138", mask=shade.resize((w, h)))
    return rounded_surface(image, s(12))


class SceneChoice(RoundedButton):
    def __init__(self, parent, name, command):
        self.name = name
        self.selected = False
        self._size = None
        super().__init__(parent, SCENE_LABELS[name], width=1, height=118, command=command)
        self.bind("<Map>", self._draw)

    def _draw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        # 切到其他页时可能只有外层页面被取消映射，选中标记也要同步。
        if w < s(48) or h < s(48) or (self._size is None and not self.winfo_viewable()):
            return
        p = s(4)
        if self._size != (w, h):
            image = _thumbnail(self.name, w-2*p, h-2*p)
            self._photo = ImageTk.PhotoImage(image, master=self)
            self._size = (w, h)
        self.delete("all")
        active = self._hover or self._focused
        if self.selected or active:
            color = theme.ACCENT if self.selected or self._focused else "#B5AAF8"
            edge = s(1)
            self.create_polygon(rounded_polygon(edge, edge, w-edge, h-edge, s(16)), smooth=True,
                                fill="", outline=color, width=s(2))
        self.create_image(p, p, image=self._photo, anchor="nw")
        self.create_text(s(17), h-s(22), anchor="w", text=self._text,
                         font=theme.font(12, True), fill="white")
        if self.selected or active:
            x, y, r = w-s(23), s(23), s(10)
            self.create_oval(x-r, y-r, x+r, y+r, fill="white" if self.selected else "",
                             outline="white", width=s(2) if active else 1)
            if self.selected:
                draw_icon(self, x, y, "check", theme.ACCENT, 16)
        if self._focused:
            self.create_polygon(rounded_polygon(p+2, p+2, w-p-2, h-p-2, s(11)),
                                smooth=True, fill="", outline="white", dash=(3, 3))


class ScenePicker(Section):
    """选择风景立即生效，只更新已保存配置中的风景，不提交其他设置草稿。"""

    def __init__(self, parent, app):
        super().__init__(parent, "界面风景", "landscape", note="立即应用到所有页面")
        self.app = app
        row = tk.Frame(self.body, bg=theme.CARD_BG)
        row.pack(fill="x")
        self.buttons = {}
        for index, name in enumerate(LANDSCAPES):
            row.grid_columnconfigure(index*2, weight=1, uniform="scene")
            if index:
                row.grid_columnconfigure(index*2-1, minsize=s(9))
            button = SceneChoice(row, name, lambda key=name: app._set_scene(key))
            button.grid(row=0, column=index*2, sticky="ew")
            button.bind("<Left>", lambda e, i=index: self._move(i-1))
            button.bind("<Right>", lambda e, i=index: self._move(i+1))
            self.buttons[name] = button
        self.refresh()

    def _move(self, index):
        self.buttons[LANDSCAPES[index % len(LANDSCAPES)]].focus_set()
        return "break"

    def refresh(self):
        current = self.app._scene()
        for name, button in self.buttons.items():
            button._state("selected", name == current)
