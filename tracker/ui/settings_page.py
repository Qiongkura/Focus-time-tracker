"""设置页：采样参数、排除进程、隐私保留、开机自启与数据维护。

从 ``tracker/app.py`` 拆出。这一页依赖宿主的 ``cfg`` / ``db`` / ``pages`` /
``_preview``（后台采样线程）以及 ``_quit_app()``。
"""
from __future__ import annotations

import json
import ntpath
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import theme
from ..config import DEFAULTS, normalize_config, project_root
from ..db import inspect_backup
from ..privacy import UrlPolicy, apply_retention
from ..widgets import RoundedButton, ScrollArea
from .common import fit_text, wrap_to_area
from .preferences import NUMERIC_FIELDS, ExcludeChip, Section, numeric_settings
from .scene_picker import ScenePicker

s = theme.scale

_AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_AUTOSTART_REG_NAME = "FocusTimeTracker"


def _autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe_path = Path(sys.executable)
    pythonw = exe_path.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe_path
    main_py = project_root() / "main.py"
    return f'"{runner}" "{main_py}" dashboard --minimized'


class SettingsPageMixin:
    """设置页的构建、保存、排除进程、开机自启与数据维护。"""

    # ---------- 开机自启注册表助手 ----------
    @staticmethod
    def _is_autostart_enabled() -> bool:
        if os.name != "nt":
            return False
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _AUTOSTART_REG_PATH, 0,
                                winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, _AUTOSTART_REG_NAME)
                return bool(val)
        except OSError:
            return False

    @staticmethod
    def _set_autostart(enabled: bool) -> None:
        if os.name != "nt":
            raise OSError("仅 Windows 支持注册表开机自启动")
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _AUTOSTART_REG_PATH, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _AUTOSTART_REG_NAME, 0, winreg.REG_SZ,
                                  _autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, _AUTOSTART_REG_NAME)
                except FileNotFoundError:
                    pass

    # ---------- 设置页 ----------
    def _build_settings(self):
        page = self.pages["settings"]
        header = self._page_header(page, "偏好设置")
        self._save_button = RoundedButton(header, text="保存设置", icon="check", width=114,
                                          height=36, command=self._save_settings)
        self._save_button.pack(side="right")
        self._revert_button = RoundedButton(header, text="撤销更改", width=86, height=36,
                                            fill=theme.SECONDARY_BG, fg=theme.TEXT,
                                            command=self._load_settings)
        self._dirty_label = tk.Label(header, font=theme.font(9), fg=theme.ACCENT, bg=theme.BG)
        self._dirty_label.pack(side="right", padx=s(10))

        area = self._settings_scroll = ScrollArea(page, min_width=380, respect_req=False)
        area.pack(fill="both", expand=True)
        inner = area.inner
        self._scene_picker = ScenePicker(inner, self)
        self._scene_picker.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(theme.GAP)))
        grid = tk.Frame(inner, bg=theme.BG)
        grid.pack(fill="x", padx=s(theme.PAGE_MARGIN))
        self._general = Section(grid, "计时与启动", "clock")
        self._privacy = Section(grid, "隐私与保留", "lock")
        self._settings_side = None
        grid.bind("<Configure>", lambda e: self._layout_settings(e.width))
        self._layout_settings(0)

        self._numbers = {spec[0]: tk.StringVar() for spec in NUMERIC_FIELDS}
        self._number_fields = {}
        for spec in NUMERIC_FIELDS:
            key = spec[0]
            section = self._privacy if key == "retention_days" else self._general
            self._number_fields[key] = section.number(spec, self._numbers[key])
        self.var_autostart = tk.BooleanVar()
        self._general.switch("登录时启动", "登录 Windows 后自动在托盘运行", self.var_autostart)
        self._flags = {key: tk.BooleanVar() for key in (
            "store_window_titles", "browser_site_tracking", "store_full_url", "strip_url_query")}
        self._privacy.switch("保存窗口标题", "关闭后仅影响新记录，旧标题会保留",
                             self._flags["store_window_titles"])
        self._privacy.switch("识别网站", "通过本机浏览器历史匹配当前页面",
                             self._flags["browser_site_tracking"])
        self._path_switch = self._privacy.switch("保存页面路径", "关闭后网址仅保留协议和域名",
                                                self._flags["store_full_url"])
        self._query_switch = self._privacy.switch("移除网址参数", "去掉查询参数和页面锚点",
                                                 self._flags["strip_url_query"])

        self._settings_vars = (*self._numbers.values(), *self._flags.values(), self.var_autostart)
        self._autostart_saved = self._is_autostart_enabled()
        self._load_settings()
        for var in self._settings_vars:
            var.trace_add("write", self._settings_changed)

        excludes = Section(inner, "排除进程", "apps", note="添加或移除后立即生效")
        excludes.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(s(theme.GAP), 0))
        tk.Label(excludes.body, text="这些进程将不再计时。输入进程名，例如 notepad.exe，多个名称用逗号隔开。",
                 bg=theme.CARD_BG, font=theme.font(9), fg=theme.SUB, anchor="w",
                 justify="left", wraplength=s(450)).pack(fill="x")
        inputs = tk.Frame(excludes.body, bg=theme.CARD_BG)
        inputs.pack(fill="x", pady=s(10))
        self.var_exclude = tk.StringVar()
        self._add_exclude_button = RoundedButton(
            inputs, text="添加", icon="plus", command=self._add_exclude, width=88,
            fill=theme.ACCENT_LIGHTER, fg=theme.ACCENT)
        self._add_exclude_button.pack(side="right", padx=(s(10), 0))
        self._add_exclude_button.set_disabled(True)
        self.var_exclude.trace_add(
            "write", lambda *_: self._add_exclude_button.set_disabled(not self.var_exclude.get().strip()))
        self._exclude_input = ttk.Entry(inputs, textvariable=self.var_exclude, font=theme.font(10))
        self._exclude_input.pack(side="left", fill="x", expand=True)
        self._exclude_input.bind("<Return>", lambda e: self._add_exclude())
        self.chips_frame = tk.Frame(excludes.body, bg=theme.CARD_BG)
        self.chips_frame.pack(fill="x")
        self.chips_frame.bind("<Configure>", self._layout_chips)
        self._rebuild_chips()
        tk.Frame(excludes.body, height=1, bg=theme.DIVIDER).pack(fill="x", pady=s(14))
        tk.Label(excludes.body, text="前台窗口预览", bg=theme.CARD_BG, fg=theme.TEXT_TITLE,
                 font=theme.font(10, True)).pack(anchor="w", pady=(0, s(4)))
        self.settings_now_label = tk.Label(excludes.body, font=theme.font(9), fg=theme.SUB,
                                           bg=theme.CARD_BG, justify="left")
        self.settings_now_label.pack(anchor="w")
        wrap_to_area(self.settings_now_label, area, reserve=108)

        data = Section(inner, "本地数据", "folder")
        data.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(s(theme.GAP), s(20)))
        self.db_path_label = tk.Label(data.body, text=str(self.db.db_path), font=theme.font(9),
                                      fg=theme.SUB, bg=theme.CARD_BG, justify="left")
        self.db_path_label.pack(anchor="w")
        wrap_to_area(self.db_path_label, area, reserve=108)
        actions = tk.Frame(data.body, bg=theme.CARD_BG)
        actions.pack(fill="x", pady=(s(12), s(16)))
        for label, icon, command, width in (
            ("打开目录", "folder", self._open_data_dir, 106),
            ("备份数据库", "export", self._backup_db_ui, 116),
            ("恢复备份", "restart", self._restore_db_ui, 106),
        ):
            RoundedButton(actions, text=label, icon=icon, width=width, font=theme.font(9),
                          fill=theme.ACCENT_LIGHTER, fg=theme.ACCENT, command=command).pack(
                side="left", padx=(0, s(8)))
        purge = data.row("删除使用记录", "清空后无法撤销，建议先备份数据库")
        RoundedButton(purge, text="清空全部历史", width=118, font=theme.font(9),
                      fill=theme.DANGER_BG, fg=theme.DANGER, command=self._purge_all_ui).pack(side="right")
        quit_row = data.row("结束运行", "退出后会停止后台记录和专注计时")
        RoundedButton(quit_row, text="退出程序", width=118, fill=theme.TRACK_BG, fg=theme.TEXT,
                      command=self._quit_app).pack(side="right")

    def _layout_settings(self, width):
        side = width >= s(844)
        if side == self._settings_side:
            return
        self._settings_side = side
        grid = self._general.master
        grid.grid_columnconfigure(0, weight=1, uniform="settings" if side else "")
        grid.grid_columnconfigure(1, weight=int(side), uniform="settings" if side else "")
        gap = s(theme.GAP)
        self._general.grid(row=0, column=0, sticky="new", padx=(0, gap // 2 if side else 0))
        self._privacy.grid(row=0 if side else 1, column=int(side), sticky="new",
                           padx=(gap // 2 if side else 0, 0), pady=(0 if side else gap, 0))

    def _load_settings(self):
        self._loading_settings = True
        for key, var in self._numbers.items():
            var.set(f"{self.cfg.get(key, DEFAULTS[key]):g}")
        for key, var in self._flags.items():
            var.set(bool(self.cfg.get(key, DEFAULTS[key])))
        self.var_autostart.set(self._autostart_saved)
        self._loading_settings = False
        self._saved_values = tuple(v.get() for v in self._settings_vars)
        self._settings_changed()

    def _settings_dirty(self):
        return self._saved_values != tuple(v.get() for v in self._settings_vars)

    def _settings_changed(self, *_args):
        if self._loading_settings:
            return
        sites = self._flags["browser_site_tracking"].get()
        self._path_switch.set_disabled(not sites)
        self._query_switch.set_disabled(not sites or not self._flags["store_full_url"].get())
        dirty = self._settings_dirty()
        self._save_button.set_disabled(not dirty)
        self._dirty_label.configure(text="尚未保存" if dirty else "")
        if dirty:
            self._revert_button.pack(side="right", before=self._dirty_label, padx=(0, s(10)))
        else:
            self._revert_button.pack_forget()

    def _save_settings(self):
        if not self._settings_dirty():
            return
        try:
            numbers = numeric_settings({k: var.get() for k, var in self._numbers.items()})
        except ValueError as exc:
            messagebox.showwarning("请检查设置", str(exc), parent=self.root)
            return
        updated, _ = normalize_config({
            **self.cfg, **numbers, **{key: var.get() for key, var in self._flags.items()}})
        days = updated["retention_days"]
        previous = self.cfg.get("retention_days", 0)
        shorten = days > 0 and (not previous or previous > days)
        if shorten and not messagebox.askyesno(
                "缩短历史保留时间",
                f"保存后将清除 {days} 天前的记录。建议先备份数据库。\n确定要继续吗？",
                parent=self.root, default=messagebox.NO):
            return
        want = self.var_autostart.get()
        change_startup = want != self._autostart_saved
        changed_registry = False
        try:
            if change_startup:
                self._set_autostart(want)
                changed_registry = True
            if self.cfg != updated:
                self._write_settings(updated)
        except OSError as exc:
            self._log_error("save_settings", exc)
            if changed_registry:
                try:
                    self._set_autostart(self._autostart_saved)
                except OSError as rollback:
                    self._log_error("autostart_rollback", rollback)
                    self._autostart_saved = self._is_autostart_enabled()
            messagebox.showerror("未能保存设置", f"请检查文件或启动项的写入权限。\n{exc}")
            return

        restart = self.cfg != updated and self._tracking_active()
        self._autostart_saved = want
        self.cfg.update(updated)
        self.db.url_policy = UrlPolicy.from_config(updated)
        self._load_settings()
        self._rendered_summary = None
        if shorten:
            try:
                with self._exclusive_history_change():
                    apply_retention(self.db, days)
                self._invalidate_history_views()
            except Exception as exc:  # noqa: BLE001
                self._log_error("retention", exc)
                messagebox.showwarning("已保存设置", f"未能完成历史清理。\n{exc}")
                return
        elif restart:
            self._restart_background()
        self._notify("设置已保存")

    def _add_exclude(self):
        raw = self.var_exclude.get().replace("，", ",")
        names = list(self.cfg.get("exclude_processes", []))
        seen = {name.lower() for name in names}
        for value in raw.split(","):
            name = ntpath.basename(value.strip().strip('"')).strip().lower()
            if name and name not in seen:
                names.append(name)
                seen.add(name)
        if names == self.cfg.get("exclude_processes", []):
            self._notify("请填写进程名，例如 notepad.exe" if not raw.strip() else "进程已在排除列表中")
        elif self._save_excludes(names):
            self.var_exclude.set("")

    def _remove_exclude(self, name):
        self._save_excludes([x for x in self.cfg.get("exclude_processes", []) if x != name])

    def _save_excludes(self, names):
        try:
            self._write_settings({**self.cfg, "exclude_processes": names})
        except OSError as exc:
            self._log_error("exclude", exc)
            messagebox.showerror("未能更新排除列表", str(exc))
            return False
        self.cfg["exclude_processes"] = names
        self._rebuild_chips()
        if self._tracking_active():
            self._restart_background()
        self._notify("排除列表已更新")
        return True

    def _rebuild_chips(self):
        for widget in self.chips_frame.winfo_children():
            widget.destroy()
        self._chips = []
        excludes = self.cfg.get("exclude_processes", [])
        if not excludes:
            tk.Label(self.chips_frame, text="暂无排除项", font=theme.font(9),
                     fg=theme.SUB, bg=theme.CARD_BG).pack(side="left")
            return
        chip_font = tkfont.Font(font=theme.font(9))
        for name in excludes:
            label = name + "  ×"
            chip = ExcludeChip(self.chips_frame, label, lambda value=name: self._remove_exclude(value))
            self._chips.append((chip, name, chip_font.measure(label) + s(24)))
        self._layout_chips()

    def _layout_chips(self, _event=None):
        width = self.chips_frame.winfo_width()
        if not self._chips or width <= 1:
            return
        x = y = 0
        for chip, name, natural in self._chips:
            length = min(width, natural)
            if x and x + length > width:
                x = 0
                y += s(34)
            text = name if natural <= width else fit_text(chip, name, theme.font(9), length - s(40))
            chip.set_text(text + "  ×")
            chip.place(x=x, y=y, width=length)
            x += length + s(6)
        self.chips_frame.configure(height=y + s(28))

    def _persist_exclude(self):
        self._write_settings(self.cfg)

    @staticmethod
    def _write_settings(cfg):
        path = project_root() / "config.json"
        temp = path.with_suffix(".json.tmp")
        try:
            temp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    def _clear_tracking_lock(self):
        self._stop_background_process()
        if self._background_running():
            messagebox.showerror("未能暂停", "后台仍在运行，请稍后重试。")

    def _toggle_tracking(self):
        if self._tracking_active():
            self._clear_tracking_lock()
        else:
            self._spawn_background()
        self.refresh()

    def _open_data_dir(self):
        try:
            os.startfile(str(self.db.db_path.parent))
        except OSError as exc:
            self._log_error("open_data", exc)
            messagebox.showerror("未能打开数据目录", str(exc))

    def _backup_path(self):
        return self.db.db_path.with_name(
            f"{self.db.db_path.name}.bak-{datetime.now():%Y%m%d_%H%M%S_%f}")

    def _backup_db_ui(self):
        try:
            target = self._backup_path()
            self.db.backup_to(target)
            size_mb = target.stat().st_size / 1024 / 1024
            messagebox.showinfo("备份数据库", f"备份完成（{size_mb:.2f} MB）：\n{target}")
        except Exception as exc:  # noqa: BLE001
            self._log_error("backup_db", exc)
            messagebox.showerror("备份失败", f"备份数据库失败：{exc}")

    def _restore_db_ui(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="选择屏幕使用时间备份",
            initialdir=str(self.db.db_path.parent),
            filetypes=[("使用记录备份", "*.bak-* *.db *.sqlite *.sqlite3"), ("所有文件", "*.*")])
        if not path:
            return
        source = Path(path)
        try:
            if source.samefile(self.db.db_path):
                raise ValueError("请选择备份文件，不能使用当前数据库。")
            count, first, last = inspect_backup(source)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法读取备份", f"请检查是否选择了正确的数据库备份。\n{exc}",
                                 parent=self.root)
            return
        days = self.cfg.get("retention_days")
        notice = f"\n当前仅保留 {days} 天的记录，超期部分仍会被清理。" if days else ""
        summary = f"{first} 至 {last}，共 {count} 条记录" if count else "该备份没有记录"
        if not messagebox.askyesno(
            "确认恢复备份",
            f"{source.name}\n{summary}\n\n恢复将替换全部使用记录，保留当前设置和分类规则。"
            f"程序会先自动备份现有记录。{notice}\n\n确定恢复吗？",
            parent=self.root, default=messagebox.NO,
        ):
            return
        safety = self._backup_path()
        restored = None
        try:
            with self._exclusive_history_change():
                restored = self.db.restore_history(source, safety)
        except Exception as exc:  # noqa: BLE001
            self._log_error("restore_history", exc)
            if restored is None:
                messagebox.showerror("恢复失败", f"未能替换当前使用记录。\n{exc}", parent=self.root)
            else:
                messagebox.showwarning("已恢复使用记录", f"后续维护未完成。\n{exc}", parent=self.root)
        else:
            messagebox.showinfo("已恢复使用记录", f"已恢复 {restored} 条记录。\n"
                                f"恢复前的记录已自动备份到\n{safety}", parent=self.root)
        finally:
            if restored is not None:
                self._invalidate_history_views()

    def _purge_all_ui(self):
        if not messagebox.askyesno(
            "确认清空历史",
            "确定要永久清空全部屏幕使用时间历史记录吗？\n建议清空前先点击「备份数据库」。",
            default=messagebox.NO, parent=self.root,
        ):
            return
        removed = None
        try:
            with self._exclusive_history_change():
                removed = self.db.purge_all_sessions()
                self.db.vacuum()
        except Exception as exc:  # noqa: BLE001
            self._log_error("purge_all", exc)
            if removed is None:
                messagebox.showerror("清空失败", f"清空历史记录失败：{exc}", parent=self.root)
            else:
                messagebox.showwarning("历史记录已清空", f"已清空 {removed} 条记录，后续维护未完成。\n{exc}",
                                       parent=self.root)
        else:
            messagebox.showinfo("清空完成", f"已清空 {removed} 条历史记录并压缩数据库空间。",
                                parent=self.root)
        finally:
            if removed is not None:
                self._invalidate_history_views()

    def _invalidate_history_views(self):
        self._rendered_summary = self._period_cache = self._records_sig = None
        self._db_exe_cache.clear()
        self._stats_revision = None
        self._stats_data.clear()
        self._records_all = []
        self._reset_record_filters()
        self.refresh()

    def _refresh_settings_live(self, now: datetime):
        ready, info = self._preview.latest()
        if not ready:
            text = "正在获取前台窗口…"
        elif info and info["process"].lower() in self.cfg.get("exclude_processes", []):
            text = "当前进程已排除"
        elif info and not self.cfg.get("store_window_titles", True):
            text = info["process"] + "  ·  已隐藏窗口标题"
        elif info:
            text = f"{info['process']} · {info['title'] or '（无标题）'}"
            if info["category"] == "网站" and info.get("site"):
                text += f"  →  {info['site']}"
        else:
            text = "暂无可预览窗口"
        self.settings_now_label.config(text=f"{text}    [{now:%H:%M:%S}]")
