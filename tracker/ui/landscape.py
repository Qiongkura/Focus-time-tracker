"""概览与专注计时共用的本地风景画布。只在尺寸或场景改变时重新排版底图。"""
from __future__ import annotations

import tkinter as tk
from functools import lru_cache

from PIL import Image, ImageDraw, ImageOps, ImageTk

from .. import theme
from ..config import LANDSCAPES, resource_path
from ..icons import draw_icon
from ..widgets import RoundedButton

s = theme.scale


@lru_cache(maxsize=3)
def _source(name):
    if name not in LANDSCAPES:
        name = LANDSCAPES[0]
    try:
        with Image.open(resource_path("assets", name + ".png")) as source:
            return source.convert("RGB")
    except OSError:
        return Image.new("RGB", (300, 100), "#514D91")


def scene_surface(name, width, height, immersive=False):
    """按可见区域居中裁切，窄屏保留右侧的地标，宽屏保留地平线。"""
    source = _source(name)
    if immersive:
        image = ImageOps.fit(source, (width, height), Image.Resampling.BILINEAR, centering=(.88, .5))
        return Image.blend(image, Image.new("RGB", image.size, "#0E1034"), .48)

    image = ImageOps.fit(source, (width, height), Image.Resampling.BILINEAR, centering=(.67, .52))
    # 保持文字区域的明暗对比，不随主题或画面裁剪改变。
    shade = Image.new("L", (width, 1))
    edge = max(s(235), width * .31)
    shade.putdata([round(134 * max(0, min(1, (edge * 1.48 - x) / (.96 * edge)))) for x in range(width)])
    image.paste("#181746", mask=shade.resize(image.size))
    return rounded_surface(image, s(20))


def rounded_surface(image, radius):
    """按物理像素生成抗锯齿的圆角蒙版。"""
    width, height = image.size
    mask = Image.new("L", (width * 2, height * 2))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 2 - 1, height * 2 - 1),
                                            radius=2*radius, fill=255)
    image.putalpha(mask.resize(image.size, Image.Resampling.LANCZOS))
    return image


class SceneButton(RoundedButton):
    """利用父画布已有的底图，保留真实控件的焦点、Tab 顺序及按键反馈。"""

    def __init__(self, master, text, command, *, primary=False, **kw):
        self.primary = primary
        super().__init__(master, text=text, command=command, **kw)

    def _draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        bg = self.master.photo
        if w < 4 or h < 4 or bg is None:
            return
        self.create_image(-self.winfo_x(), -self.winfo_y(), image=bg, anchor="nw")
        active = self._hover or self._focused
        if self.primary:
            color, fg = ("#E7E4FF" if active else "#FFFFFF"), "#393069"
        else:
            color, fg = ((28, 30, 70, 214 if active else 150), "white")
        face = Image.new("RGBA", (w*2, h*2))
        border = "#FFFFFF" if self._focused else (255, 255, 255, 70)
        ImageDraw.Draw(face).rounded_rectangle((1, 1, w*2-2, h*2-2), radius=h,
                                              fill=color, outline=border, width=4 if self._focused else 2)
        self._button_image = ImageTk.PhotoImage(face.resize((w, h), Image.Resampling.LANCZOS), master=self)
        self.create_image(0, 0, anchor="nw", image=self._button_image)
        self._draw_content(w, h, fg)


class Landscape(tk.Canvas):
    def __init__(self, parent, scene, *, immersive=False, height=172):
        super().__init__(parent, bg="#23254C" if immersive else theme.BG,
                         width=1, height=s(height), highlightthickness=0, bd=0)
        self.scene = scene
        self.immersive = immersive
        self.photo = self._key = None
        self.bind("<Configure>", self.redraw)

    def redraw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50:
            return
        key = (self.scene(), w, h)
        if self._key != key:
            self.photo = ImageTk.PhotoImage(scene_surface(*key, self.immersive), master=self)
            self.delete("sky")
            self.create_image(0, 0, anchor="nw", image=self.photo, tags="sky")
            self.tag_lower("sky")
            self._key = key
            for child in self.winfo_children():
                if isinstance(child, SceneButton):
                    child._draw()


class Horizon(Landscape):
    def __init__(self, parent, scene, change_scene, open_focus):
        self._content = None
        super().__init__(parent, scene)
        self.switch = SceneButton(self, "换风景", change_scene, icon="landscape",
                                  font=theme.font(9), width=88, height=30)
        self.switch.place(relx=1, x=-s(17), rely=1, y=-s(15), anchor="se")
        self.focus_button = SceneButton(self, "进入专注", open_focus, icon="play", primary=True,
                                        font=theme.font(10, True), width=118, height=38)

    def set_content(self, caption, parts, detail, *, welcome=False):
        content = (caption, parts, detail, welcome)
        if self._content != content:
            self._content = content
            if welcome:
                self.focus_button.place(x=s(28), rely=.81, anchor="w")
            else:
                self.focus_button.place_forget()
            self.redraw()

    def redraw(self, _event=None):
        if not self._content or self.winfo_width() < 50:
            return
        caption, parts, detail, welcome = self._content
        width = self.winfo_width()
        if welcome:
            desired = max(s(242), min(s(366), round(width / 3)))
        else:
            desired = max(s(172), min(s(290), round(width / 6)))
        if self.winfo_reqheight() != desired:
            self.configure(height=desired)
        super().redraw()
        if not self.photo:
            return
        self.delete("info")
        h = self.winfo_height()
        middle = h * (.405 if welcome else .49)
        x = s(28)
        y = round(h * (.195 if welcome else .21))
        draw_icon(self, x+s(9), y, "clock", "#FFFFFF", 17, tags="info")
        self.create_text(x+s(25), y, text=caption, font=theme.font(11, True),
                         fill="white", anchor="w", tags="info")
        origin = x
        for number, unit in parts:
            label = self.create_text(x-s(2), middle, text=number, font=theme.number(42 if welcome else 38),
                                     anchor="w", fill="white", tags="info")
            x = self.bbox(label)[2]+s(4)
            suffix = self.create_text(x, middle+s(11), text=unit, font=theme.font(13),
                                      anchor="w", fill="white", tags="info")
            x = self.bbox(suffix)[2]+s(12)
        self.create_text(origin, h*(.605 if welcome else .81), text=detail, anchor="w", font=theme.font(10),
                         fill="#F3F2FF", tags="info")
