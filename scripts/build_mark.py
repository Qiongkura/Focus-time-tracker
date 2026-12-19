"""绘制应用自带的晨光时钟图标，导出任务栏、托盘和界面用的多尺寸资源。"""
from __future__ import annotations

from math import cos, radians, sin
from pathlib import Path

from PIL import Image, ImageDraw


def mark(size=512):
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    k = size / 100

    def box(*values):
        return tuple(round(v * k) for v in values)

    for y in range(size):
        t = y / size
        draw.line((0, y, size, y), fill=(int(118-37*t), int(109-47*t), int(245-27*t)))
    draw.ellipse(box(59, 15, 79, 35), fill="#FFD18C")
    # 右上方留出日轮。圆弧两端单独绘制圆头。
    draw.arc(box(16, 16, 84, 84), 346, 270, fill="white", width=round(7*k))
    for a in (346, 270):
        x, y = 50+30.5*cos(radians(a)), 50+30.5*sin(radians(a))
        draw.ellipse(box(x-3.5, y-3.5, x+3.5, y+3.5), fill="white")
    draw.line(box(49, 35, 49, 51, 62, 58), fill="white", width=round(6*k), joint="curve")
    for x, y in ((49, 35), (49, 51), (62, 58)):
        draw.ellipse(box(x-3, y-3, x+3, y+3), fill="white")
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size-1, size-1), radius=round(k*27), fill=255)
    image.putalpha(mask)
    return image


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "assets"
    logo = mark()
    logo.save(out / "horizon.png")
    logo.save(out / "horizon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
