"""数据页共用的短幅风景。只在风景或窗口尺寸改变时重采样。"""
from __future__ import annotations

import re
import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageDraw, ImageOps, ImageTk

from .. import theme
from ..icons import draw_icon
from .landscape import _source, rounded_surface

s = theme.scale


@lru_cache(maxsize=3)
def _panorama(name, width, height, radius):
    # 右侧保留地标，左侧从同一幅画的山影取色并延伸，宽窗口也能看到地平线。
    source = _source(name)
    span = min(width, max(round(width * .63), height * 4))
    photo = ImageOps.fit(source, (span, height), Image.Resampling.BILINEAR, centering=(.82, .53))
    edge = photo.crop((0, 0, int(span * .17), height))
    image = edge.resize((width, height), Image.Resampling.BILINEAR)
    mask = Image.new("L", (span, 1))
    mask.putdata([min(255, round(x / span * 1250)) for x in range(span)])
    image.paste(photo, (width - span, 0), mask.resize(photo.size))
    tint = {"lake": "#28225C", "coast": "#092E52", "aurora": "#111946"}.get(name, "#28225C")
    # 文字面板的三个分隔区域与风景自然衔接。
    reach = min(.84, max(.55, height * 4.45 / width))
    shade = Image.new("L", (width, 1))
    opacity = 194 if name == "coast" else 155
    shade.putdata([round(opacity * max(0, min(1, (reach + .18 - x / width) / .18))) for x in range(width)])
    image.paste(tint, mask=shade.resize(image.size))
    draw = ImageDraw.Draw(image, "RGBA")
    for i in (1, 2):
        x = round(width * reach * i / 3)
        draw.line((x, height * .24, x, height * .76), (255, 255, 255, 62))
    return rounded_surface(image, radius), reach


class PageBanner(tk.Canvas):
    """三个与当前视图同口径的指标。窄屏下优先显示数据。"""

    def __init__(self, parent, scene, icons):
        super().__init__(parent, height=s(104), width=1, bg=theme.BG, highlightthickness=0, bd=0)
        self.scene = scene
        self.icons = icons
        self._metrics = ()
        self._key = self.photo = None
        self.bind("<Configure>", self.redraw)
        self.bind("<Map>", self.redraw)
        parent.bind("<Configure>", self._fit, add="+")

    def _fit(self, event):
        h = s(78 if event.height < s(660) else 104)
        if self.winfo_reqheight() != h:
            self.configure(height=h)

    def set_metrics(self, metrics):
        metrics = tuple(metrics)
        if self._metrics != metrics:
            self._metrics = metrics
            self.redraw()

    def redraw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if not self.winfo_ismapped() or w < 80 or h < 32:
            return
        key = (self.scene(), w, h, s(theme.CARD_RADIUS))
        if key != self._key:
            surface, reach = _panorama(*key)
            self.photo = ImageTk.PhotoImage(surface, master=self)
            self.delete("view")
            self.create_image(0, 0, image=self.photo, anchor="nw", tags="view")
            self._column = w * reach / 3
            self._key = key
        self.delete("metric")
        pad = min(s(25), self._column * .13)
        for index, (label, value) in enumerate(self._metrics):
            x = index * self._column + pad
            draw_icon(self, x+s(8), h*.31, self.icons[index], "#E2E5FF", 16, tags="metric")
            self.create_text(x+s(21), h*.31, text=label, anchor="w", font=theme.font(10),
                             fill="#F0F2FF", tags="metric")
            self._draw_value(x, h*.67, str(value), self._column-pad-s(8))

    def _draw_value(self, left, y, value, available):
        # 数字与汉字单位分开排版，长时间范围则作为一个整体缩放。
        chunks = re.findall(r"[\d:–.]+|[^\d:–.\s]+", value)
        base_size = 21 if self.winfo_height() >= s(95) else 17
        for size in range(base_size, 10, -1):
            x = left
            items = []
            for chunk in chunks:
                number = chunk[0].isdigit()
                font = theme.number(size) if number else theme.font(max(9, size//2), True)
                item = self.create_text(x, y if number else y+s(3), text=chunk, anchor="w",
                                        fill="white", font=font, tags="metric")
                items.append(item)
                x = self.bbox(item)[2] + s(3)
            if x - left <= available or size == 11:
                return
            for item in items:
                self.delete(item)
