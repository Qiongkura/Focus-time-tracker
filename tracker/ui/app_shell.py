"""窗口外壳：DPI、样式、侧边栏、页面容器、日志与生命周期。

从 ``tracker/app.py`` 拆出。``rotate_log`` 也搬到这里（原本只被
``_log_error`` 使用），并由 ``tracker.app`` 重新导出，保证
``from tracker.app import rotate_log`` 仍然可用。
"""
from __future__ import annotations

import ctypes
import tkinter as tk
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from .. import theme, tray
from ..config import LANDSCAPES, project_root
from ..widgets import (
    NavButton,
    RoundedButton,
    get_brand_logo,
    stop_all_scroll_area_timers,
)
from .focus_view import FocusView

NAV_PAGES = [
    ("home", "home", "使用概览"),
    ("stats", "stats", "趋势统计"),
    ("records", "records", "使用明细"),
    ("categories", "categories", "分类管理"),
]


def rotate_log(path: Path, max_bytes: int = 1_000_000, keep: int = 3) -> None:
    """日志超过 ``max_bytes`` 时轮转：``x.log`` → ``x.log.1`` → ``x.log.2`` …

    长期运行的桌面程序如果只追加不轮转，日志会一直膨胀——用户机器上的
    ``data/ui_errors.log`` 实测已经涨到 500KB 以上。这里保留最近 ``keep`` 份。
    """
    try:
        if path.stat().st_size < max_bytes:
            return
    except OSError:
        return

    try:
        path.with_name(f"{path.name}.{keep}").unlink(missing_ok=True)
    except OSError:
        pass
    for index in range(keep - 1, 0, -1):
        src = path.with_name(f"{path.name}.{index}")
        dst = path.with_name(f"{path.name}.{index + 1}")
        try:
            if src.exists():
                src.replace(dst)
        except OSError:
            pass
    try:
        path.replace(path.with_name(f"{path.name}.1"))
    except OSError:
        pass


def _work_area(root):
    """获取主屏可用区域，避开任务栏，也支持任务栏位于左边或上方。"""
    bounds = wintypes.RECT()
    try:
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(bounds), 0):
            return bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top
    except (AttributeError, OSError):
        pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def initial_window(area, system_scale):
    """在可用区域中居中，仅当最小窗口无法容纳时收紧应用内部的缩放。"""
    left, top, width, height = area
    # Tk 的 geometry 指定客户区尺寸，边框和标题栏始终跟随系统缩放。
    available_w = max(1, width - round(28 * system_scale))
    available_h = max(1, height - round(54 * system_scale))
    factor = min(system_scale, available_w / 760, available_h / 560)
    w = min(round(1200 * factor), available_w)
    h = min(round(780 * factor), available_h)
    x, y = left + (width - w) // 2, top + (available_h - h) // 2
    return factor, w, h, x, y


class ShellMixin:
    """主窗口的骨架与生命周期。"""

    # ---------- DPI ----------
    def _setup_dpi(self) -> float:
        try:
            dpi = int(ctypes.windll.user32.GetDpiForSystem())
            if dpi <= 0:
                dpi = 96
        except Exception:
            dpi = 96
        factor, width, height, x, y = initial_window(_work_area(self.root), dpi / 96.0)
        theme.set_scale(factor)
        self.root.minsize(theme.scale(760), theme.scale(560))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        try:
            self.root.tk.call("tk", "scaling", factor * 96 / 72)
        except tk.TclError:
            pass
        return factor

    # ---------- 基础 ----------
    def _setup_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        s = theme.scale
        self.root.option_add("*Font", theme.font(10))
        self.root.option_add("*TCombobox*Listbox.font", theme.font(10))
        self.root.option_add("*TCombobox*Listbox.background", theme.CARD_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", theme.TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", theme.ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        for name in ("TCombobox", "TSpinbox", "TEntry"):
            style.configure(name, fieldbackground=theme.CARD_BG, background=theme.CARD_BG,
                            foreground=theme.TEXT, font=theme.font(10),
                            arrowsize=s(14), arrowcolor=theme.SUB,
                            padding=(s(9), s(6)), bordercolor=theme.BORDER,
                            lightcolor=theme.CARD_BG, darkcolor=theme.CARD_BG)
            style.map(name, bordercolor=[("focus", theme.ACCENT), ("invalid", theme.DANGER)],
                      fieldbackground=[("readonly", theme.CARD_BG)],
                      foreground=[("readonly", theme.TEXT)],
                      selectbackground=[("readonly", theme.ACCENT)],
                      selectforeground=[("readonly", "#FFFFFF")])
        style.configure("TButton", font=theme.font(9), background=theme.CARD_BG,
                        foreground=theme.TEXT, bordercolor=theme.BORDER, padding=(s(10), s(5)))
        style.map("TButton", foreground=[("disabled", theme.SUB)],
                  background=[("active", theme.ACCENT_LIGHTER)])
        for axis, side in (("Vertical", "top"), ("Horizontal", "left")):
            name = f"{axis}.TScrollbar"
            style.layout(name, [(f"{axis}.Scrollbar.trough", {"sticky": "nswe", "children": [
                (f"{axis}.Scrollbar.thumb", {"expand": True, "sticky": "nswe", "side": side})
            ]})])
            style.configure(name, background="#C4CFE0", troughcolor=theme.BG,
                            arrowsize=s(9), gripcount=0, borderwidth=0,
                            lightcolor="#C4CFE0", darkcolor="#C4CFE0", bordercolor=theme.BG)
            style.map(name, background=[("active", "#A5B4CC")])

    def _build_sidebar(self):
        s = theme.scale
        bg = theme.SIDEBAR_BG
        self.sidebar = tk.Frame(self.root, bg=bg, width=s(theme.SIDEBAR_WIDTH))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        tk.Frame(self.sidebar, bg=theme.BORDER, width=1).pack(side="right", fill="y")
        brand = tk.Frame(self.sidebar, bg=bg)
        brand.pack(fill="x", padx=s(18), pady=(s(23), s(27)))
        self._brand_photo = get_brand_logo(s(40))
        if self._brand_photo:
            tk.Label(brand, image=self._brand_photo, bg=bg, bd=0).pack(side="left", padx=(0, s(10)))
        tk.Label(brand, text="屏幕时间", font=theme.font(14, True),
                 fg=theme.TEXT_TITLE, bg=bg, bd=0, padx=0).pack(anchor="w")
        tk.Label(brand, text="F O C U S   T I M E", font=theme.number(8),
                 fg=theme.SIDEBAR_SUB, bg=bg, bd=0).pack(anchor="w")

        self.nav_buttons = {}
        for key, icon, text in (*NAV_PAGES, ("settings", "settings", "偏好设置")):
            button = NavButton(self.sidebar, text=text, icon=icon,
                               command=lambda k=key: self.show_page(k))
            self.nav_buttons[key] = button
            button.pack(side="bottom" if key == "settings" else "top", fill="x",
                        padx=s(13), pady=(s(4), s(18) if key == "settings" else s(2)))

        tk.Frame(self.sidebar, bg=theme.BORDER, height=1).pack(side="bottom", fill="x",
                                                              padx=s(18), pady=s(6))
        status = tk.Frame(self.sidebar, bg=bg)
        status.pack(side="bottom", fill="x", padx=s(16), pady=(0, s(10)))
        line = tk.Frame(status, bg=bg)
        line.pack(pady=(0, s(8)))
        self.status_dot = tk.Label(line, text="●", font=theme.number(9),
                                   fg=theme.SIDEBAR_SUB, bg=bg)
        self.status_dot.pack(side="left", padx=(0, s(4)))
        self.status_text = tk.Label(line, text="正在启动", font=theme.font(10),
                                    fg=theme.SIDEBAR_TEXT, bg=bg)
        self.status_text.pack(side="left")
        self.tracking_toggle_btn = RoundedButton(
            status, text="暂停记录", icon="pause", height=36, fill=theme.CARD_BG, fg=theme.TEXT,
            command=self._toggle_tracking, hover=theme.SIDEBAR_HOVER, outline="#D7D7E7")
        self.tracking_toggle_btn.pack(fill="x")
        self.focus_view = FocusView(self)
        self.focus_view.tile.pack(side="bottom", fill="x", padx=s(15), pady=(0, s(20)))

    def _scene(self):
        return self.cfg.get("landscape", LANDSCAPES[0])

    def _change_scene(self):
        index = LANDSCAPES.index(self._scene())
        self._set_scene(LANDSCAPES[(index + 1) % len(LANDSCAPES)])

    def _set_scene(self, name):
        if name not in LANDSCAPES or name == self._scene():
            return
        self.cfg["landscape"] = name
        if hasattr(self, "_scene_picker"):
            self._scene_picker.refresh()
        self.horizon.redraw()
        self.focus_view.redraw()
        for attr in ("_stats_banner", "_records_banner", "_category_banner"):
            banner = getattr(self, attr, None)
            if banner is not None:
                banner.redraw()
        try:
            self._write_settings(self.cfg)
        except OSError as exc:
            self._log_error("save_scene", exc)
            self._notify("风景已切换，未能保存到配置文件")

    def _focus_complete(self, minutes):
        message = f"已完成 {minutes} 分钟专注，起来活动一下吧"
        if self._tray_enabled and (self._hidden_to_tray or self.root.focus_displayof() is None):
            tray.notify("专注完成", message)
        if not self.focus_view.visible and not self._hidden_to_tray:
            self._notify(message)

    def _show_tracking_state(self, running):
        process = getattr(self, "_bg_proc", None)
        starting = not running and process is not None and process.poll() is None
        if running:
            state, text, action = "running", "正在记录", "暂停记录"
        elif starting:
            state, text, action = "starting", "正在启动", "启动中"
        elif process is not None or getattr(self, "_bg_spawn_error", False):
            state, text, action = "error", "记录已中断", "重试启动"
        else:
            state, text, action = "paused", "已暂停", "恢复记录"
        if self._status == state:
            return
        self._status = state
        self.status_dot.config(fg="#14B787" if running else "#E49B42")
        self.status_text.config(text=text)
        self.tracking_toggle_btn.set_disabled(starting)
        self.tracking_toggle_btn.set_icon("pause" if running or starting else "play")
        self.tracking_toggle_btn.set_text(action)
        if state == "error":
            self._notify("后台未能持续运行，请重试或检查数据目录是否可写")

    def _page_header(self, page, title, *, periods=False):
        """固定在滚动内容上方，保持日期和页面操作始终可用。"""
        s = theme.scale
        header = tk.Frame(page, bg=theme.BG, height=s(76))
        header.pack(fill="x", padx=s(theme.PAGE_MARGIN))
        header.pack_propagate(False)
        tk.Label(header, text=title, font=theme.font(18, True), fg=theme.TEXT_TITLE,
                 bg=theme.BG, bd=0, padx=0).pack(side="left")
        if periods:
            self._make_period_tabs(header)
        return header

    def _bind_shortcuts(self):
        for number, key in enumerate(self.nav_buttons, 1):
            self.root.bind(f"<Control-Key-{number}>", lambda e, page=key: self.show_page(page))
        self.root.bind("<Control-l>", lambda e: self._change_scene())
        self.root.bind("<Control-f>", lambda e: self._focus_search())
        self.root.bind("<Control-s>", lambda e: self._save_settings()
                       if self.current_page == "settings" and not self.focus_view.visible else None)
        self.root.bind("<Alt-Left>", lambda e: self._back_from_records())
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<ButtonPress-1>", self._dismiss_calendar, add="+")

    def _on_escape(self, _event):
        if self.focus_view.visible:
            self.focus_view.hide()
        elif self._calendar:
            self._close_calendar()
        elif self.current_page == "records":
            if self._reset_button.winfo_manager() or self._search.get():
                self._reset_record_filters()
            else:
                self._back_from_records()

    def _build_pages(self):
        self.main = tk.Frame(self.root, bg=theme.BG)
        self.main.pack(side="left", fill="both", expand=True)
        self.pages = {key: tk.Frame(self.main, bg=theme.BG) for key, _, _ in NAV_PAGES}
        self.pages["settings"] = tk.Frame(self.main, bg=theme.BG)
        self._build_home()
        self._build_stats()
        self._build_records()
        self._build_categories()
        self._build_settings()

    def show_page(self, key: str):
        if self.focus_view.visible:
            self.focus_view.hide(restore=False)
        self._close_calendar()
        if self.current_page != key:
            # 切页快捷键也要移走旧页面中的键盘焦点，避免继续往隐藏的输入框打字。
            self.nav_buttons[key].focus_set()
            self.pages[self.current_page].pack_forget()
            if self.current_page == "records":
                self._leave_records(key)
        self.current_page = key
        self.pages[key].pack(fill="both", expand=True)
        for nk, btn in self.nav_buttons.items():
            btn.set_selected(nk == key)

        # 前台窗口预览仅在设置页可见时运行，其余页面零采样开销
        if hasattr(self, "_preview") and hasattr(self._preview, "set_active"):
            self._preview.set_active(
                key == "settings" and not getattr(self, "_hidden_to_tray", False)
            )

        if key == "stats":
            self._schedule_stats_draw(delay_ms=1)
        else:
            try:
                self.refresh()
            except Exception as exc:  # noqa: BLE001
                self._log_error("show_page", exc)

    def _notify(self, text):
        """短暂展示操作结果，不打断下一次输入。"""
        if getattr(self, "_feedback_timer", None):
            self.root.after_cancel(self._feedback_timer)
        if not hasattr(self, "_feedback"):
            self._feedback = tk.Label(self.root, font=theme.font(10), bg=theme.TEXT_TITLE,
                                      fg="white", padx=theme.scale(18), pady=theme.scale(10))
        self._feedback.configure(text=text, wraplength=theme.scale(400))
        # 专注画布覆盖了整个主页面，提示需与画布同级并按当前可见区域定位。
        area = self.focus_view if self.focus_view.visible else self.main
        self._feedback.place(in_=area, relx=.5, rely=1, y=-theme.scale(22), anchor="s")
        self._feedback.lift()
        self._feedback_timer = self.root.after(2800, self._hide_feedback)

    def _hide_feedback(self):
        self._feedback_timer = None
        self._feedback.place_forget()

    def _log_error(self, where: str, exc: Exception):
        """把界面异常写入 data/ui_errors.log，便于排查 pythonw 下的静默错误。

        文件超过 1MB 时自动轮转（保留最近 3 份），避免长期运行无限增长。
        """
        try:
            import traceback as _tb
            log_dir = project_root() / self.cfg.get("data_dir", "data")
            log_dir.mkdir(parents=True, exist_ok=True)
            path = log_dir / "ui_errors.log"
            rotate_log(path)
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}: {exc}\n")
                f.write(_tb.format_exc() + "\n")
        except Exception:  # noqa: BLE001
            # 日志本身失败时静默，绝不能反过来影响界面
            pass

    # ---------- 生命周期 ----------
    def _on_close(self):
        """点右上角 × ：隐藏到系统托盘（后台采集不受影响）。"""
        if self._tray_enabled:
            self._hide_to_tray()
        else:
            self._quit_app()

    def _hide_to_tray(self, *, silent: bool = False):
        self._hidden_to_tray = True
        self.focus_view.refresh()
        if hasattr(self, "_preview") and hasattr(self._preview, "set_active"):
            self._preview.set_active(False)
        # 隐藏到托盘期间暂停 2 秒 UI 刷新循环，恢复窗口时再唤醒
        for attr in ("_refresh_timer", "_boot_refresh_timer"):
            tid = getattr(self, attr, None)
            if tid:
                try:
                    self.root.after_cancel(tid)
                except (tk.TclError, ValueError):
                    pass
                setattr(self, attr, None)
        self.root.withdraw()
        self.root.title("屏幕使用时间 · 已隐藏到托盘")
        if silent:
            self._minimize_hint_shown = True
        elif not self._minimize_hint_shown:
            self._minimize_hint_shown = True
            self._dialog_timer = self.root.after(600, lambda: messagebox.showinfo(
                "已隐藏到系统托盘",
                "窗口已隐藏到任务栏右下角，当前记录状态保持不变。\n"
                "点击托盘图标恢复窗口，右键可暂停、恢复记录或退出。"))

    def _on_map(self):
        try:
            if self.root.state() == "normal" and self._minimized:
                self._minimized = False
                self.root.title("屏幕使用时间")
        except tk.TclError:
            pass

    def _quit_app(self):
        if self._closing:
            return
        if self.focus_view.timer.state in ("running", "paused"):
            if self._hidden_to_tray:
                self._restore_from_tray()
            if not messagebox.askyesno("结束专注并退出？", "这轮专注还没有完成，退出会结束计时。",
                                      default=messagebox.NO, parent=self.root):
                return
        if self._settings_dirty():
            if self._hidden_to_tray:
                self._restore_from_tray()
            self.show_page("settings")
            save = messagebox.askyesnocancel(
                "设置尚未保存", "退出之前要保存偏好设置吗？\n选择“否”会放弃未保存的更改。",
                default=messagebox.CANCEL, parent=self.root)
            if save is None:
                return
            if save:
                self._save_settings()
                if self._settings_dirty():
                    return
        self.shutdown()

    def shutdown(self):
        if self._closing:
            return
        self._closing = True
        self._cancel_timers()
        self.focus_view.cancel_alarm()
        self._preview.stop()
        self._stop_background_process()
        if self._tray_enabled:
            try:
                tray.disable_tray()
            except Exception:  # noqa: BLE001
                pass
            self._tray_enabled = False
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _cancel_timers(self):
        """取消所有排队中的 after，然后才能安全 destroy。"""
        for attr in ("_refresh_timer", "_boot_refresh_timer",
                     "_hourly_timer", "_stats_redraw_timer", "_resize_timer",
                     "_content_timer", "_banner_timer", "_dialog_timer",
                     "_records_chunk_timer", "_search_timer", "_feedback_timer"):
            tid = getattr(self, attr, None)
            if tid:
                try:
                    self.root.after_cancel(tid)
                except (tk.TclError, ValueError):
                    pass
                setattr(self, attr, None)
        try:
            stop_all_scroll_area_timers()
        except Exception:  # noqa: BLE001
            pass

    def run(self):
        self.root.mainloop()
