"""桌面端和导出报告共用的色彩、字号、间距。"""

BG = "#F5F6FA"
SIDEBAR_BG = "#FFFFFF"
SIDEBAR_HOVER = "#F6F5FC"
SIDEBAR_SUB = "#77788C"
SIDEBAR_TEXT = "#50526A"
SIDEBAR_WIDTH = 184
CARD_BG = "#FFFFFF"
BORDER = "#E6E7F0"
DIVIDER = "#EFEFF5"
ACCENT = "#6050D8"
ACCENT_HOVER = "#5040C2"
ACCENT_PRESSED = "#4434A6"
ACCENT_LIGHT = "#EDEAFF"
ACCENT_LIGHTER = "#F4F2FF"
TEXT_TITLE = "#20213D"
TEXT = "#393B55"
SUB = "#6D7088"
TRACK_BG = "#EFF0F6"
SECONDARY_BG = "#EDEEF5"
SECONDARY_HOVER = "#E1E2EF"
SECONDARY_PRESSED = "#D7D7E9"
POSITIVE = "#087D65"
DANGER = "#B22D46"
DANGER_BG = "#FFF0F3"
CARD_RADIUS = 18
CONTROL_RADIUS = 11
PAGE_MARGIN = 26
GAP = 14

CATEGORY_META = {
    "应用": ("apps", "#7762ED"),
    "网站": ("web", "#22B7A2"),
    "游戏": ("game", "#F47F8D"),
    "系统": ("system", "#F6B554"),
}
BADGES = {
    "应用": ("#EFECFF", "#5945C6"),
    "网站": ("#DFF7F2", "#0A7669"),
    "游戏": ("#FFEAEF", "#BD3E5A"),
    "系统": ("#FFF2DB", "#955312"),
}
MINI_CARDS = tuple(BADGES.values())
_FONT_FAMILY = "Microsoft YaHei UI"
_FONT_CANDIDATES = ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC")
_NUMBER_FAMILY = "Segoe UI"
_SCALE = 1.0


def font(size: int = 10, bold: bool = False):
    return (_FONT_FAMILY, size, "bold" if bold else "normal")


def number(size: int, bold: bool = True):
    return (_NUMBER_FAMILY, size, "bold" if bold else "normal")


def set_scale(factor: float):
    global _SCALE
    _SCALE = factor if factor and factor > 0 else 1.0


def scale(value) -> int:
    return round(value * _SCALE)


def factor() -> float:
    return _SCALE


def init_font(root=None):
    global _FONT_FAMILY, _NUMBER_FAMILY
    import tkinter as tk
    import tkinter.font as tkfont

    if root is None:
        root = tk._default_root
    if root is None:
        return
    try:
        installed = set(tkfont.families(root))
    except tk.TclError:
        return
    _FONT_FAMILY = next((name for name in _FONT_CANDIDATES if name in installed), "TkDefaultFont")
    _NUMBER_FAMILY = "Segoe UI" if "Segoe UI" in installed else _FONT_FAMILY
