"""离线线框图标。按目标像素栅格化，每个 Tk 解释器只缓存一份。"""
from __future__ import annotations

import tkinter as tk

from . import theme

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    Image = ImageDraw = ImageTk = None

# 缺少 Pillow 时仍有按钮文字和可读的符号。
FALLBACK = {
    "landscape": "◇", "trend": "↗", "back": "‹", "restart": "↻", "focus": "◎",
    "home": "⌂", "stats": "▥", "records": "≡", "categories": "▦", "settings": "⚙",
    "apps": "▦", "web": "◎", "game": "◇", "system": "▣", "clock": "◷",
    "down": "⌄", "next": "›", "previous": "‹", "calendar": "▤", "export": "↓",
    "pause": "Ⅱ", "play": "▶", "search": "⌕", "close": "×", "check": "✓",
    "lock": "▢", "star": "☆", "pie": "◴", "folder": "□", "plus": "+",
}


def _raster(name, color, pixels):
    """源网格为 24 × 24。小尺寸先过采样，再缩至指定 DPI。"""
    s = pixels * 4 / 24
    image = Image.new("RGBA", (pixels * 4, pixels * 4))
    brush = ImageDraw.Draw(image)
    stroke = max(1, round(s * 1.9))

    def coords(points):
        return tuple(round(p * s) for p in points)

    def line(*points):
        brush.line(coords(points), color, width=stroke, joint="curve")
        for x, y in (points[:2], points[-2:]):
            brush.ellipse(coords((x - .8, y - .8, x + .8, y + .8)), fill=color)

    def rect(x, y, right, bottom, r=2):
        brush.rounded_rectangle(coords((x, y, right, bottom)), radius=round(s * r),
                                outline=color, width=stroke)

    def oval(x, y, right, bottom):
        brush.ellipse(coords((x, y, right, bottom)), outline=color, width=stroke)

    if name == "landscape":
        rect(2, 3, 22, 21, 4)
        line(3, 17, 8, 12, 12, 16, 17, 10, 22, 15)
        oval(7, 6, 10, 9)
    elif name == "trend":
        line(3, 18, 10, 11, 14, 15, 22, 7)
        line(15, 7, 22, 7, 22, 14)
    elif name == "back":
        line(11, 5, 4, 12, 11, 19)
        line(4, 12, 21, 12)
    elif name == "restart":
        brush.arc(coords((3, 3, 21, 21)), 215, 520, fill=color, width=stroke)
        line(4, 3, 4, 8, 9, 8)
    elif name == "focus":
        oval(2, 2, 22, 22)
        oval(7, 7, 17, 17)
        brush.ellipse(coords((10.5, 10.5, 13.5, 13.5)), fill=color)
    elif name == "home":
        line(3, 10, 12, 2.5, 21, 10, 21, 20, 15, 20, 15, 13, 9, 13, 9, 20, 3, 20, 3, 10)
    elif name == "stats":
        line(3, 3, 3, 21, 21, 21)
        for x, y in ((8, 12), (13, 5), (18, 9)):
            line(x, 16, x, y)
    elif name == "records":
        rect(4, 2, 20, 22, 3)
        line(8, 8, 16, 8)
        line(8, 12, 16, 12)
        line(8, 16, 12, 16)
    elif name in ("apps", "categories"):
        for x in (2, 13):
            for y in (2, 13):
                rect(x, y, x + 8.5, y + 8.5)
    elif name == "settings":
        oval(8.5, 8.5, 15.5, 15.5)
        line(10, 2, 14, 2, 15, 5, 17, 6, 20, 6, 22, 10, 20, 12, 20, 13, 22, 15,
             20, 19, 17, 18, 15, 19, 14, 22, 10, 22, 9, 19, 7, 18, 4, 19, 2, 15,
             4, 13, 4, 12, 2, 10, 4, 6, 7, 6, 9, 5, 10, 2)
    elif name == "web":
        oval(2, 2, 22, 22)
        oval(7.5, 2, 16.5, 22)
        line(3, 12, 21, 12)
    elif name == "game":
        line(4, 7, 8, 5, 16, 5, 20, 7, 22, 17, 20, 19, 18, 19, 15, 15, 9, 15,
             6, 19, 4, 19, 2, 17, 4, 7)
        line(6, 10.5, 10, 10.5)
        line(8, 8.5, 8, 12.5)
        line(15, 11.5, 15, 11.6)
        line(17.5, 9, 17.5, 9.1)
    elif name == "system":
        rect(2, 4, 22, 17)
        line(12, 17, 12, 21)
        line(8, 21, 16, 21)
    elif name == "clock":
        oval(2, 2, 22, 22)
        line(12, 7, 12, 12, 16, 14)
    elif name == "next":
        line(9, 5, 16, 12, 9, 19)
    elif name == "previous":
        line(15, 5, 8, 12, 15, 19)
    elif name == "down":
        line(6, 9, 12, 15, 18, 9)
    elif name == "calendar":
        rect(2, 4, 22, 22, 3)
        line(7, 2, 7, 7)
        line(17, 2, 17, 7)
        line(3, 10, 21, 10)
        line(7, 15, 9, 15)
    elif name == "export":
        line(3, 16, 3, 21, 21, 21, 21, 16)
        line(12, 2, 12, 15)
        line(7, 10, 12, 15, 17, 10)
    elif name == "pause":
        for x in (8, 16):
            brush.rounded_rectangle(coords((x - 1.7, 4, x + 1.7, 20)), radius=round(s), fill=color)
    elif name == "play":
        brush.polygon(coords((6, 3, 21, 12, 6, 21)), fill=color)
    elif name == "search":
        oval(2, 2, 17.5, 17.5)
        line(15, 15, 21, 21)
    elif name == "close":
        line(6, 6, 18, 18)
        line(6, 18, 18, 6)
    elif name == "check":
        line(4, 12, 10, 18, 20, 6)
    elif name == "lock":
        brush.arc(coords((6, 2, 18, 17)), 180, 360, fill=color, width=stroke)
        rect(3, 9, 21, 22, 3)
        line(12, 14, 12, 17)
    elif name == "star":
        line(12, 2, 15, 8, 22, 9, 17, 14, 18, 21, 12, 18, 6, 21, 7, 14, 2, 9, 9, 8, 12, 2)
    elif name == "pie":
        brush.arc(coords((2, 2, 22, 22)), 5, 265, fill=color, width=stroke)
        line(11, 3, 11, 13, 21, 13)
        brush.arc(coords((5, 2, 22, 19)), 270, 360, fill=color, width=stroke)
        line(14, 3, 14, 10, 21, 10)
    elif name == "folder":
        line(2, 5, 9, 5, 12, 8, 22, 8, 22, 20, 2, 20, 2, 5)
    elif name == "plus":
        line(12, 4, 12, 20)
        line(4, 12, 20, 12)
    else:
        raise ValueError(name)
    return image.resize((pixels, pixels), Image.Resampling.LANCZOS)


def glyph(widget: tk.Widget, name: str, color: str, size=18):
    if Image is None:
        return None
    root = widget.winfo_toplevel()
    if not hasattr(root, "_glyphs"):
        root._glyphs = {}
    key = (name, color, theme.scale(size))
    if key not in root._glyphs:
        root._glyphs[key] = ImageTk.PhotoImage(_raster(*key), master=root)
    return root._glyphs[key]


def draw_icon(canvas, x, y, name, color, size=18, **kw):
    photo = glyph(canvas, name, color, size)
    if photo:
        return canvas.create_image(x, y, image=photo, **kw)
    return canvas.create_text(x, y, text=FALLBACK.get(name, "•"), fill=color,
                              font=theme.font(round(size * .75)), **kw)
