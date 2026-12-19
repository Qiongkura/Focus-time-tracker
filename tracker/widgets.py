"""桌面界面共用控件与 Windows 应用图标、名称读取。"""
from __future__ import annotations

import os
import time
import tkinter as tk
import weakref
from tkinter import ttk

from . import theme
from .config import resource_path
from .icons import draw_icon
from .processes import ProcessPaths

try:  # Pillow（图标处理）
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = ImageTk = None


def rounded_polygon(x1: float, y1: float, x2: float, y2: float, r: float) -> list:
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def _darken(hex_color: str, factor: float) -> str:
    hex_color = (hex_color or "").lstrip("#")
    if len(hex_color) != 6:
        return hex_color
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (max(0, min(255, int(c * (1 - factor)))) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


# --------------------------------------------------------------------------
# 进程友好名称 + 图标读取（优先 pywin32，缺失时纯 ctypes 兜底）
# --------------------------------------------------------------------------
_NAME_CACHE: dict = {}
_ICON_CACHE: dict = {}
_PROCESS_PATHS = ProcessPaths()
_ICON_ROOT = None
_LOGO_PATH = resource_path("assets", "horizon.png")
_BRAND_LOGO_CACHE: dict = {}

# 常见软件友好名称兜底（ProductName 缺失或与文件名相同时使用）
_ALIASES = {
    "taskmgr.exe": "任务管理器",
    "systemsettings.exe": "Windows 设置",
    "winword.exe": "Microsoft Word",
    "powerpnt.exe": "Microsoft PowerPoint",
    "excel.exe": "Microsoft Excel",
    "outlook.exe": "Microsoft Outlook",
    "ms-teams.exe": "Microsoft Teams",
    "figma.exe": "Figma",
    "notion.exe": "Notion",
    "douyin.exe": "抖音",
    "weixin.exe": "微信",
    "wechat.exe": "微信",
    "dingtalk.exe": "钉钉",
    "qq.exe": "QQ",
    "cloudmusic.exe": "网易云音乐",
    "wemeetapp.exe": "腾讯会议",
    "code.exe": "Visual Studio Code",
    "chrome.exe": "谷歌浏览器",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox",
    "explorer.exe": "文件资源管理器",
    "pycharm64.exe": "PyCharm",
    "doubao.exe": "豆包",
    "chatgpt.exe": "ChatGPT",
    "python.exe": "Python",
    "pythonw.exe": "Python",
    "cs2.exe": "Counter-Strike 2",
    "steam.exe": "Steam",
    "notepad.exe": "记事本",
    "cmd.exe": "命令提示符",
    "powershell.exe": "PowerShell",
    "windowsterminal.exe": "Windows Terminal",
}


def _icon_tk():
    """返回可用的 Tk 根窗口（GUI 启动后绑定到主窗口）。"""
    global _ICON_ROOT
    for cand in (_ICON_ROOT, tk._default_root):
        try:
            if cand is not None and cand.winfo_exists():
                return cand
        except Exception:
            continue
    try:
        _ICON_ROOT = tk.Tk()
        _ICON_ROOT.withdraw()
    except Exception:
        _ICON_ROOT = None
    return _ICON_ROOT


def get_exe_friendly_name(exe_path: str):
    """读取 exe 资源里的产品名称；失败返回 None（调用方回退）。"""
    if not exe_path:
        return None
    if exe_path in _NAME_CACHE:
        return _NAME_CACHE[exe_path]
    name = None
    try:
        import win32api  # pywin32 优先
        info = win32api.GetFileVersionInfo(exe_path, "\\")
        if isinstance(info, dict):
            for key in ("ProductName", "FileDescription"):
                if info.get(key):
                    name = info[key]
                    break
    except Exception:
        pass
    if not name:
        name = _friendly_name_ctypes(exe_path)
    name = (name or "").strip() or None
    if name is not None and len(name) < 4 and not any(
            "\u4e00" <= ch <= "\u9fff" for ch in name):
        name = None  # 过短的英文名通常是资源截断的脏数据
    _NAME_CACHE[exe_path] = name
    return name


def _friendly_name_ctypes(exe_path: str):
    try:
        import ctypes
        from ctypes import wintypes
        version = ctypes.windll.version
        version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
        version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                                wintypes.DWORD, wintypes.LPVOID]
        version.GetFileVersionInfoW.restype = wintypes.BOOL
        version.VerQueryValueW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR,
                                           ctypes.POINTER(wintypes.LPVOID),
                                           ctypes.POINTER(wintypes.UINT)]
        version.VerQueryValueW.restype = wintypes.BOOL
        size = version.GetFileVersionInfoSizeW(exe_path, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(exe_path, 0, size, buf):
            return None

        def query_ptr(sub: str):
            ptr = ctypes.c_void_p()
            plen = wintypes.UINT()
            if not version.VerQueryValueW(buf, sub, ctypes.byref(ptr), ctypes.byref(plen)):
                return None, 0
            return ptr.value, plen.value

        def query_str(sub: str):
            ptr, plen = query_ptr(sub)
            if not ptr:
                return ""
            # 只读取版本资源中属于该字段的字符，避免读取缓冲区末尾之外。
            return ctypes.wstring_at(ptr, plen).partition("\x00")[0].strip()

        ptr, plen = query_ptr("\\VarFileInfo\\Translation")
        if ptr:
            trans = ctypes.string_at(ptr, plen)
            candidates = []
            for i in range(0, len(trans) - 3, 4):
                lang = trans[i] | (trans[i + 1] << 8)
                cp = trans[i + 2] | (trans[i + 3] << 8)
                for field in ("ProductName", "FileDescription"):
                    val = query_str(f"\\StringFileInfo\\{lang:04X}{cp:04X}\\{field}")
                    if val:
                        candidates.append(val)
            if candidates:
                return max(candidates, key=len)
    except Exception:
        pass
    return None


def _extract_icon_ctypes(exe_path: str, size: int):
    """用 32 位 DIB 保留透明通道。所有 GDI 句柄按指针宽度声明并配对释放。"""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as wt

    user = ctypes.WinDLL("user32")
    gdi = ctypes.WinDLL("gdi32")
    shell = ctypes.WinDLL("shell32")

    class BitmapInfo(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG),
                    ("planes", wt.WORD), ("bits", wt.WORD), ("rest", wt.DWORD * 6),
                    ("color", wt.DWORD)]

    shell.ExtractIconExW.argtypes = [wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.HICON),
                                     ctypes.POINTER(wt.HICON), wt.UINT]
    user.DestroyIcon.argtypes = [wt.HICON]
    user.DrawIconEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.HICON,
                                ctypes.c_int, ctypes.c_int, wt.UINT, wt.HBRUSH, wt.UINT]
    gdi.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi.CreateCompatibleDC.restype = wt.HDC
    gdi.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BitmapInfo), wt.UINT,
                                     ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
    gdi.CreateDIBSection.restype = wt.HBITMAP
    gdi.SelectObject.argtypes = [wt.HDC, wt.HANDLE]
    gdi.SelectObject.restype = wt.HANDLE
    gdi.DeleteDC.argtypes = [wt.HDC]
    gdi.DeleteObject.argtypes = [wt.HANDLE]

    icon = wt.HICON()
    if shell.ExtractIconExW(exe_path, 0, ctypes.byref(icon), None, 1) != 1 or not icon:
        return None
    dc = bmp = old = None
    try:
        side = max(32, size)
        info = BitmapInfo(40, side, -side, 1, 32)
        data = ctypes.c_void_p()
        dc = gdi.CreateCompatibleDC(None)
        if not dc:
            return None
        bmp = gdi.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(data), None, 0)
        if not bmp or not data.value:
            return None
        old = gdi.SelectObject(dc, bmp)
        if not old or not user.DrawIconEx(dc, 0, 0, icon, side, side, 0, None, 3):
            return None
        gdi.GdiFlush()
        pixels = ctypes.string_at(data, side * side * 4)
        img = Image.frombytes("RGBA", (side, side), pixels, "raw", "BGRA")
        if img.getbbox():
            return img.resize((size, size), Image.LANCZOS)
        return None
    finally:
        if old:
            gdi.SelectObject(dc, old)
        if bmp:
            gdi.DeleteObject(bmp)
        if dc:
            gdi.DeleteDC(dc)
        user.DestroyIcon(icon)


def get_brand_logo(size: int = 38):
    """加载项目自带的品牌 logo（透明背景 PNG），失败返回 None 由调用方兜底。"""
    if Image is None or not _LOGO_PATH.exists():
        return None
    size = int(size)
    if size in _BRAND_LOGO_CACHE:
        return _BRAND_LOGO_CACHE[size]
    try:
        img = Image.open(_LOGO_PATH).convert("RGBA")
        if img.width != size or img.height != size:
            img = img.resize((size, size), Image.LANCZOS)
        photo = ImageTk.PhotoImage(img, master=_icon_tk())
        _BRAND_LOGO_CACHE[size] = photo
        return photo
    except Exception:
        return None


def get_exe_icon(exe_path: str, size: int = 24):
    """按实际像素缓存，缺少图标时由 IdentityIcon 显示名称缩写。"""
    if not exe_path or Image is None:
        return None
    key = (exe_path, size)
    if key not in _ICON_CACHE:
        try:
            img = _extract_icon_ctypes(exe_path, size)
            photo = ImageTk.PhotoImage(img, master=_icon_tk()) if img else None
        except (OSError, ValueError, tk.TclError):
            photo = None
        _ICON_CACHE[key] = photo
    return _ICON_CACHE[key]


def clear_icon_caches():
    _ICON_CACHE.clear()
    # 品牌 logo 也是 PhotoImage，同样绑在某个 Tk 解释器上。漏清这一项时，
    # 换一个 root（重建窗口 / 测试里反复建窗口）后会拿着上一个解释器的图片名
    # 去 create_image，直接抛 "image pyimageN doesn't exist"。
    _BRAND_LOGO_CACHE.clear()


def set_icon_root(root):
    global _ICON_ROOT
    _ICON_ROOT = root
    clear_icon_caches()
    # 窗口标题栏/任务栏图标使用项目 logo
    try:
        photo = get_brand_logo(64)
        if photo is not None:
            root.iconphoto(True, photo)
    except Exception:
        pass


def get_display_name(process: str, exe_path: str) -> str:
    """内置名称优先，避免多个 Windows 组件显示相同的系统产品名。"""
    alias = _ALIASES.get((process or "").lower())
    if alias:
        return alias
    name = get_exe_friendly_name(exe_path) if exe_path else None
    if name and "windows operating system" not in name.lower().replace("®", ""):
        return name
    stem, extension = os.path.splitext(process or "")
    return stem if stem and extension.lower() == ".exe" else process or "未知进程"


def resolve_exe_path(process_name: str) -> str:
    return _PROCESS_PATHS.resolve(process_name)


# --------------------------------------------------------------------------
# 基础控件
# --------------------------------------------------------------------------
class RoundedCard(tk.Canvas):
    """静态卡片的底色与细描边。嵌入的内容不受背景重绘影响。"""

    def __init__(self, master, radius=theme.CARD_RADIUS, fill=theme.CARD_BG,
                 outline=theme.BORDER, bg=theme.BG, **kw):
        kw.setdefault("width", 1)
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, **kw)
        self._radius = theme.scale(radius)
        self._fill = fill
        self._outline = outline
        self.bind("<Configure>", self._redraw)

    def _redraw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 4 or h <= 4:
            return
        self.delete("shape")
        pts = rounded_polygon(1, 1, w - 2, h - 2, self._radius)
        self.create_polygon(pts, smooth=True, fill=self._fill, outline=self._outline, tags="shape")
        self.tag_lower("shape")


class RoundedButton(tk.Canvas):
    """图文按钮，鼠标与键盘共用同一个触发路径。"""

    def __init__(self, master, text: str, command=None, width=110, height=34,
                 radius=theme.CONTROL_RADIUS, fill=theme.ACCENT, fg="#FFFFFF", bg=None,
                 font=None, hover=None, pressed=None, icon=None, outline="", **kw):
        super().__init__(master, bg=bg or master.cget("bg"), highlightthickness=0, bd=0,
                         width=theme.scale(width), height=theme.scale(height),
                         takefocus=True, cursor="hand2", **kw)
        self._text = text
        self._command = command
        self._radius = theme.scale(radius)
        self._fill = fill
        self._fg = fg
        self._font = font or theme.font(10)
        self._hover_color = hover or _darken(fill, 0.04)
        self._pressed_color = pressed or _darken(fill, 0.09)
        self._outline = outline
        self._icon = icon
        self._hover = self._pressed = self._focused = False
        self._disabled = False
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", lambda e: self._state("_pressed", True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", lambda e: self._state("_hover", True))
        self.bind("<Leave>", lambda e: self._state("_hover", False))
        self.bind("<FocusIn>", lambda e: self._state("_focused", True))
        self.bind("<FocusOut>", lambda e: self._state("_focused", False))
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self.invoke())

    def _state(self, name, value):
        if getattr(self, name) != value:
            setattr(self, name, value)
            self._draw()

    def _release(self, event):
        pressed = self._pressed
        self._state("_pressed", False)
        if pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def invoke(self):
        if not self._disabled and self._command:
            self._command()
        return "break"

    def set_disabled(self, disabled):
        if self._disabled != disabled:
            self.configure(takefocus=not disabled, cursor="arrow" if disabled else "hand2")
            self._state("_disabled", disabled)

    def set_text(self, text):
        self._state("_text", text)

    def set_icon(self, icon):
        self._state("_icon", icon)

    def _colors(self):
        if self._disabled:
            return theme.SECONDARY_BG, theme.SUB
        if self._pressed and self._hover:
            return self._pressed_color, self._fg
        return (self._hover_color if self._hover else self._fill), self._fg

    def _draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        fill, fg = self._colors()
        pts = rounded_polygon(1, 1, w - 2, h - 2, self._radius)
        self.create_polygon(pts, smooth=True, fill=fill, outline=self._outline)
        self._draw_content(w, h, fg)
        if self._focused:
            pts = rounded_polygon(3, 3, w - 4, h - 4, self._radius)
            self.create_polygon(pts, smooth=True, fill="", outline=fg, dash=(3, 2))

    def _draw_content(self, w, h, fg):
        if not self._icon:
            self.create_text(w / 2, h / 2, text=self._text, font=self._font, fill=fg)
            return
        if not self._text:
            draw_icon(self, w / 2, h / 2, self._icon, fg, 16)
            return
        text = self.create_text(w / 2 + theme.scale(11), h / 2,
                                text=self._text, font=self._font, fill=fg)
        draw_icon(self, self.bbox(text)[0] - theme.scale(13), h / 2, self._icon, fg, 16)


class NavButton(RoundedButton):
    def __init__(self, master, text, icon, command):
        super().__init__(master, text, command=command, height=44, icon=icon,
                         fill=theme.SIDEBAR_BG, fg=theme.SIDEBAR_TEXT, hover=theme.SIDEBAR_HOVER)
        self._selected = False

    def set_selected(self, selected):
        self._state("_selected", selected)

    def _colors(self):
        return (theme.ACCENT_LIGHT, theme.ACCENT) if self._selected else super()._colors()

    def _draw_content(self, w, h, fg):
        draw_icon(self, theme.scale(25), h / 2, self._icon, fg, 20)
        self.create_text(theme.scale(46), h / 2, text=self._text, anchor="w",
                         font=theme.font(11, self._selected), fill=fg)


class SegmentedControl(tk.Canvas):
    """单选分段控件。方向键移动并选中，set 只同步状态，不重复触发回调。"""

    def __init__(self, master, values, selected, command, item_width=58, height=34):
        self.values = tuple(values)
        self._value = selected
        self._command = command
        self._focused = False
        self._hover = None
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, bd=0,
                         width=theme.scale(len(values) * item_width + 6),
                         height=theme.scale(height), cursor="hand2", takefocus=True)
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", lambda e: self.select(self._hit(e.x)))
        self.bind("<Motion>", lambda e: self._on_hover(self._hit(e.x)))
        self.bind("<Leave>", lambda e: self._on_hover(None))
        self.bind("<FocusIn>", lambda e: self._focus(True))
        self.bind("<FocusOut>", lambda e: self._focus(False))
        self.bind("<Left>", lambda e: self._move(-1))
        self.bind("<Right>", lambda e: self._move(1))

    def get(self):
        return self._value

    def set(self, value):
        if self._value != value:
            self._value = value
            self._draw()

    def select(self, value):
        if self._value != value:
            self.set(value)
            self._command(value)

    def _move(self, step):
        index = self.values.index(self._value) if self._value in self.values else -step
        self.select(self.values[(index + step) % len(self.values)])
        return "break"

    def _hit(self, x):
        index = int(x * len(self.values) / max(1, self.winfo_width()))
        return self.values[max(0, min(len(self.values) - 1, index))]

    def _on_hover(self, value):
        if value != self._hover:
            self._hover = value
            self._draw()

    def _focus(self, focused):
        self._focused = focused
        self._draw()

    def _draw(self, _event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        self.delete("all")
        s = theme.scale
        self.create_polygon(rounded_polygon(1, 1, w-2, h-2, s(10)), smooth=True,
                            fill=theme.SECONDARY_BG, outline=theme.ACCENT if self._focused else "")
        step = (w - 2 * s(4)) / len(self.values)
        for i, value in enumerate(self.values):
            selected = value == self._value
            x = s(4) + i * step
            if selected or value == self._hover:
                self.create_polygon(rounded_polygon(x, s(4), x + step, h - s(4), s(7)),
                                    smooth=True, fill=theme.ACCENT if selected else theme.BG, outline="")
            self.create_text(x + step / 2, h / 2, text=value,
                             font=theme.font(10, selected), fill="#FFFFFF" if selected else theme.TEXT)


_SWATCHES = (*theme.MINI_CARDS, ("#FFE9EF", "#BB3F68"), ("#E2F2FD", "#1971A6"),
             ("#E8ECF3", "#455675"), ("#E8F7E6", "#357A32"))


def draw_identity(canvas, x, y, size, name, image=None, **kw):
    """优先显示本机应用图标。网站和已卸载的应用按名称生成本地缩写。"""
    if image:
        canvas.create_image(x, y, image=image, **kw)
        return
    label = name.strip().removeprefix("www.")
    index = sum((i + 1) * ord(c) for i, c in enumerate(label.casefold()))
    bg, fg = _SWATCHES[index % len(_SWATCHES)]
    side = theme.scale(size)
    r = side / 2
    canvas.create_polygon(rounded_polygon(x-r, y-r, x+r, y+r, side * .3), smooth=True,
                          fill=bg, outline="", **kw)
    initial = next((c.upper()[:1] for c in label if c.isalnum()), "•")
    canvas.create_text(x, y, text=initial, fill=fg, font=theme.font(round(size * .34), True), **kw)


class IdentityIcon(tk.Canvas):
    def __init__(self, master, size=32):
        super().__init__(master, width=theme.scale(size), height=theme.scale(size),
                         bg=master.cget("bg"), highlightthickness=0, bd=0)
        self.size = size
        self._key = None

    def show(self, name, image=None):
        if self._key == (name, image):
            return
        self._key = (name, image)
        self.delete("all")
        center = theme.scale(self.size) / 2
        draw_identity(self, center, center, self.size, name, image)


class ProgressBar(tk.Canvas):
    def __init__(self, master, width: int = 180, height: int = 9,
                 radius: int = theme.CONTROL_RADIUS,
                 track: str = theme.TRACK_BG, fill: str = theme.ACCENT, **kw):
        super().__init__(master, bg=master.cget("bg") if isinstance(master, tk.Widget) else theme.BG,
                         highlightthickness=0, bd=0,
                         width=theme.scale(width), height=theme.scale(height), **kw)
        self._track = track
        self._fill = fill
        self._radius = theme.scale(radius)
        self._ratio = 0.0
        self.bind("<Configure>", lambda _e: self._draw())

    def set(self, ratio: float):
        ratio = max(0.0, min(1.0, ratio))
        if self._ratio == ratio:
            return
        self._ratio = ratio
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 2 or h <= 2:
            return
        r = min(self._radius, h / 2)
        pts = rounded_polygon(1, 1, w - 1, h - 1, r)
        self.create_polygon(pts, smooth=True, fill=self._track, outline="")
        if self._ratio > 0:
            fw = max(3.0, (w - 2) * self._ratio)
            fpts = rounded_polygon(1, 1, 1 + fw, h - 1, r)
            self.create_polygon(fpts, smooth=True, fill=self._fill, outline="")


class ScrollArea(tk.Frame):
    """横向 + 纵向双滚动容器：内容宽度 = max(画布可视宽度, 内容最小宽度)。

    内容宽度一变，整块内容区都要重排并重绘（首页约 85 个控件）。实测这条
    路径在本机要 60~90ms，比拖动窗口时事件到达的间隔还长——如果每帧都付
    一次，事件循环就会被撑满，表现就是「缩放时时间条适配太慢」。

    所以把「跟随窗口宽度」拆成两条路径：

    * 拖动过程中：宽度变化不足 ``CONTENT_STEP`` 就不动；两次重排之间至少隔
      ``CONTENT_INTERVAL_MS``，避免每帧都付全量重排的代价；
    * 停手之后：由 ``force_resize_content()`` 按最终宽度精确重排一次。

    这样窗口本身持续跟手，内容以固定节奏跟到新宽度，落点仍然精确。
    """

    # 内容重排的宽度量化步长（逻辑像素）：变化不足一步就不值得重排
    CONTENT_STEP = 24
    # 两次内容重排之间的最小间隔（毫秒）：重排会重绘整个内容区，必须限流
    CONTENT_INTERVAL_MS = 160

    def __init__(self, master, bg: str = theme.BG, min_width: int = 620,
                 respect_req: bool = True, **kw):
        super().__init__(master, bg=bg, **kw)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._min_width = theme.scale(min_width)
        self._respect_req = respect_req
        self.vsb = vsb
        self.hsb = hsb
        self._syncing = False
        self._v_on = True
        self._h_on = True
        self._sync_pending = False
        # 内容宽度节流状态（见类文档）
        self._applied_content_width = None   # 上一次真正排布的宽度
        self._wanted_content_width = None    # 最近一次期望的宽度
        self._last_content_apply = 0.0
        self._content_apply_timer = None
        self._debounce_timer = None          # _schedule_sync 的 80ms 防抖
        self.inner.bind("<Configure>", lambda _e: self._schedule_sync())
        self.canvas.bind("<Configure>", lambda e: self._resize_content(e.width))
        # Tk 的鼠标事件不会从嵌套标签冒泡到父 Frame。每个窗口只注册一次，
        # 从事件来源向上找到所属滚动区，避免切页时误滚动其他页面。
        root = self.winfo_toplevel()
        if not getattr(root, "_has_scroll_dispatch", False):
            root.bind("<MouseWheel>", ScrollArea._dispatch_wheel, add="+")
            root.bind("<FocusIn>", ScrollArea._reveal_focus, add="+")
            root._has_scroll_dispatch = True
        # 重新映射（切页/取消最小化）时解除节流并同步一次滚动条，无需永久 400ms 空转轮询
        self.bind("<Map>", lambda _e: (self._reset_content_throttle(), self._schedule_sync()),
                  add="+")
        self._sync_timer = None
        self.refresh_scroll()
        _ALL_SCROLL_AREAS.add(self)

    def _schedule_sync(self):
        """防抖滚动同步：批量创建子控件时避免每个 Configure 都重算 bbox。"""
        if self._sync_pending:
            return
        self._sync_pending = True
        try:
            self._debounce_timer = self.after(80, self._run_sync)
        except tk.TclError:
            self._sync_pending = False

    def _run_sync(self):
        self._debounce_timer = None
        self._sync_pending = False
        try:
            self.refresh_scroll()
        except tk.TclError:
            pass

    def _periodic_sync(self):
        try:
            if not self.winfo_exists():
                return
            self.refresh_scroll()
        except tk.TclError:
            return
        self._sync_timer = self.after(400, self._periodic_sync)

    def stop_timers(self):
        """取消本容器所有排队中的 after。

        ``root.destroy()`` 会删掉控件注册的 Tcl 命令，但**不会**取消已经排队的
        定时器；到点后 Tk 就会往 stderr 刷
        ``invalid command name "..." (after script)``。关窗前统一取消掉。
        """
        for attr in ("_sync_timer", "_debounce_timer", "_content_apply_timer"):
            tid = getattr(self, attr, None)
            if tid:
                try:
                    self.after_cancel(tid)
                except (tk.TclError, ValueError):
                    pass
                setattr(self, attr, None)
        self._sync_pending = False

    def refresh_scroll(self):
        """刷新滚动区域并决定滚动条显隐。"""
        if self._syncing:
            return
        self._syncing = True
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            y0, y1 = self.canvas.yview()
            x0, x1 = self.canvas.xview()
            need_v = not (y0 <= 0.0 and y1 >= 1.0)
            need_h = not (x0 <= 0.0 and x1 >= 1.0)
            # 只有状态真正变化才切换滚动条，避免无限重排级联
            if need_v != self._v_on:
                self._v_on = need_v
                if need_v:
                    self.vsb.grid()
                else:
                    self.vsb.grid_remove()
            if need_h != self._h_on:
                self._h_on = need_h
                if need_h:
                    self.hsb.grid()
                else:
                    self.hsb.grid_remove()
        finally:
            self._syncing = False

    def _target_content_width(self, canvas_width: int):
        """按当前画布宽度算内容应该多宽；算不出来返回 None。"""
        try:
            if self._respect_req:
                req = self.inner.winfo_reqwidth()
                return max(int(canvas_width), int(req), int(self._min_width))
            return max(int(canvas_width), int(self._min_width))
        except tk.TclError:
            return None

    def _resize_content(self, canvas_width: int):
        """画布尺寸变化 -> 按节流规则决定要不要重排内容。

        这个方法在拖窗口时每帧都会被调用，所以先做两道短路（量化 + 限流），
        把「重排整个内容区」这种昂贵动作压到固定节奏上。
        """
        width = self._target_content_width(canvas_width)
        if width is None:
            return
        self._wanted_content_width = width
        applied = self._applied_content_width
        if applied is None:
            # 首次布局：直接落位，不必等节流
            self._apply_content_width(width)
            return
        step = max(1, int(theme.scale(self.CONTENT_STEP)))
        if abs(width - applied) < step:
            # 只差几像素，重排一次要重绘整块内容区，不划算
            return
        elapsed_ms = (time.monotonic() - self._last_content_apply) * 1000.0
        if elapsed_ms < self.CONTENT_INTERVAL_MS:
            # 距上次重排太近：记下期望宽度，等节流窗口结束再落位
            self._schedule_content_apply(self.CONTENT_INTERVAL_MS - elapsed_ms)
            return
        self._apply_content_width(width)

    def _reset_content_throttle(self):
        """解除限流，让下一次布局立刻生效（切页 / 重新映射时用）。"""
        self._last_content_apply = 0.0

    def _schedule_content_apply(self, delay_ms: float):
        if self._content_apply_timer is not None:
            return
        try:
            self._content_apply_timer = self.after(max(1, int(delay_ms)),
                                                   self._run_content_apply)
        except tk.TclError:
            self._content_apply_timer = None

    def _run_content_apply(self):
        self._content_apply_timer = None
        width = self._wanted_content_width
        if width is None:
            return
        step = max(1, int(theme.scale(self.CONTENT_STEP)))
        if self._applied_content_width is not None and \
                abs(width - self._applied_content_width) < step:
            return
        self._apply_content_width(width)

    def _apply_content_width(self, width: int):
        try:
            self.canvas.itemconfig(self._win, width=width)
        except tk.TclError:
            return
        self._applied_content_width = width
        self._last_content_apply = time.monotonic()
        self._schedule_sync()

    def force_resize_content(self):
        """按当前画布宽度精确重排一次（跳过量化与限流）。

        窗口缩放停手后调用，保证最终宽度不留量化误差。
        """
        if self._content_apply_timer is not None:
            try:
                self.after_cancel(self._content_apply_timer)
            except tk.TclError:
                pass
            self._content_apply_timer = None
        try:
            canvas_width = self.canvas.winfo_width()
        except tk.TclError:
            return
        if canvas_width <= 10:
            return
        width = self._target_content_width(canvas_width)
        if width is None:
            return
        self._wanted_content_width = width
        if width != self._applied_content_width:
            self._apply_content_width(width)
        # 解开限流：内容宽度刚变过，滚动条显隐会紧接着再改一次画布宽度，
        # 那一次必须立刻生效，否则要等下一个节流窗口（表现为「松手后要等
        # 好几百毫秒才落位」）。下一次真正重排后限流会自然重新生效。
        self._last_content_apply = 0.0

    @staticmethod
    def _owner(widget):
        while isinstance(widget, tk.Misc):
            if isinstance(widget, ScrollArea):
                return widget
            widget = widget.master
        return None

    @staticmethod
    def _dispatch_wheel(event):
        if isinstance(event.widget, (ttk.Combobox, ttk.Spinbox, ttk.Scrollbar)):
            return
        area = ScrollArea._owner(event.widget)
        if area is None or not event.delta:
            return
        steps = -round(event.delta / 120) or (-1 if event.delta > 0 else 1)
        if event.state & 1:
            area.canvas.xview_scroll(steps, "units")
        elif area._v_on:
            area.canvas.yview_scroll(steps, "units")
        return "break"

    @staticmethod
    def _reveal_focus(event):
        ScrollArea.reveal(event.widget)

    @staticmethod
    def reveal(widget, *, resized=False):
        """最少量滚动以显示目标控件，内容超出一屏时先显示开头。"""
        area = ScrollArea._owner(widget)
        if area is None or not widget.winfo_ismapped():
            return
        if resized:
            area.refresh_scroll()
        if not area._v_on:
            return
        height = area.inner.winfo_height()
        y = widget.winfo_rooty() - area.inner.winfo_rooty()
        h = widget.winfo_height()
        top = area.canvas.canvasy(0)
        visible = area.canvas.winfo_height()
        if y < top or (resized and h >= visible):
            area.canvas.yview_moveto(max(0, y - theme.scale(8)) / height)
        elif h < visible and y + h > top + visible:
            area.canvas.yview_moveto((y + h + theme.scale(8) - visible) / height)


# 所有滚动容器的弱引用集合：窗口缩放停手后统一做一次精确重排
_ALL_SCROLL_AREAS: weakref.WeakSet[ScrollArea] = weakref.WeakSet()


def force_all_content_resize():
    """把所有可见滚动容器的内容宽度刷到最终值。

    窗口缩放停手后调用：拖动过程中的重排是节流 + 量化的，这里补一次精确落位，
    保证最终不留像素误差（否则「缩到最小」时右侧可能差几个像素）。
    """
    for area in list(_ALL_SCROLL_AREAS):
        try:
            if not area.winfo_exists() or not area.winfo_ismapped():
                continue
        except tk.TclError:
            continue
        try:
            area.force_resize_content()
        except tk.TclError:
            pass


def stop_all_scroll_area_timers():
    """取消所有滚动容器的排队定时器（关窗前调用，避免 after 打到已销毁的控件）。"""
    for area in list(_ALL_SCROLL_AREAS):
        try:
            area.stop_timers()
        except tk.TclError:
            pass


class FlowFrame(tk.Frame):
    """按可用宽度均分卡片，四项时从四列直接收为两列。"""

    def __init__(self, master, bg=theme.BG, item_width=210, item_height=90, gap=12, **kw):
        super().__init__(master, bg=bg, **kw)
        self._item_width = theme.scale(item_width)
        self._item_height = theme.scale(item_height)
        self._gap = theme.scale(gap)
        self._children = []
        self._columns = 0
        self.bind("<Configure>", self._relayout)

    def add(self, widget):
        self._children.append(widget)
        widget.configure(width=1, height=self._item_height)
        self._relayout()

    def _relayout(self, _event=None):
        count = len(self._children)
        fit = (self.winfo_width() + self._gap) // (self._item_width + self._gap)
        columns = min(count, max(1, fit))
        if count == 4 and columns == 3:
            columns = 2
        if columns == self._columns and all(w.winfo_manager() for w in self._children):
            return
        for col in range(max(self._columns, columns)):
            self.grid_columnconfigure(col, weight=int(col < columns),
                                      uniform="flow" if col < columns else "")
        self._columns = columns
        for i, child in enumerate(self._children):
            row, col = divmod(i, columns)
            child.grid(row=row, column=col, padx=self._gap // 2,
                       pady=(self._gap if row else 0, 0), sticky="nsew")
