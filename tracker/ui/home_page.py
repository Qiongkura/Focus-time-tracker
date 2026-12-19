"""概览、跨页时段选择与汇总缓存。"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime, timedelta

from .. import theme
from ..icons import draw_icon
from ..widgets import (
    FlowFrame,
    RoundedButton,
    RoundedCard,
    ScrollArea,
    SegmentedControl,
    get_display_name,
    get_exe_icon,
    resolve_exe_path,
)
from .common import fit_text, short_duration, site_display
from .comparison import compare_usage
from .landscape import Horizon
from .overview import UsageOverview, duration_parts
from .periods import PERIODS, CalendarPanel, period_caption, period_start
from .rankings import RankingCard

MAX_ROWS = 5
s = theme.scale


class HomePageMixin:
    """首页概览卡片与时段切换。"""

    def _make_period_tabs(self, parent):
        tabs = SegmentedControl(parent, PERIODS, self.period, self.set_period, height=36)
        tabs.pack(side="right")
        date_button = RoundedButton(
            parent, text=period_caption(self.period, datetime.now()), width=176,
            height=36, icon="calendar", command=lambda: self._toggle_calendar(date_button),
            font=theme.font(9), fill=theme.CARD_BG, fg=theme.TEXT, outline=theme.BORDER)
        date_button.pack(side="right", padx=(0, s(12)))
        self._period_controls.append((tabs, date_button))

    def _toggle_calendar(self, button):
        if self._calendar:
            self._close_calendar()
            return
        now = datetime.now()
        self._calendar = CalendarPanel(self.main, self._period_start(now).date(),
                                       now.date(), self._choose_date)
        self._calendar_anchor = button
        x = button.winfo_rootx() - self.main.winfo_rootx() + button.winfo_width()
        y = button.winfo_rooty() - self.main.winfo_rooty() + button.winfo_height() + s(6)
        self._calendar.place(x=max(s(300), x), y=y, anchor="ne")
        self._calendar.lift()

    def _dismiss_calendar(self, event):
        if not self._calendar:
            return
        widget = event.widget
        while isinstance(widget, tk.Misc):
            if widget in (self._calendar, self._calendar_anchor):
                return
            widget = widget.master
        self._close_calendar()

    def _close_calendar(self):
        if self._calendar:
            self._calendar.destroy()
            self._calendar = None

    @staticmethod
    def _period_for_date(day):
        days = (datetime.now().date() - day).days
        if days < 0:
            return None
        return PERIODS[days] if days in (0, 1) else day.isoformat()

    def _choose_date(self, day):
        if period := self._period_for_date(day):
            self.set_period(period)

    def _sync_period_controls(self, now):
        caption = period_caption(self.period, now)
        for tabs, date_button in self._period_controls:
            tabs.set(self.period)
            date_button.set_text(caption)

    def set_period(self, period: str):
        self._select_period(period)
        self.refresh()

    def _select_period(self, period: str):
        """先同步日期，跳转时只刷新目标页，避免在原图上重新绘制中间状态。"""
        self._close_calendar()
        if period != self.period:
            if self._records_focus and self._records_focus[0] == "hour":
                self._records_focus = None
                self._records_sig = None
            self._home_scroll.canvas.yview_moveto(0)
        self.period = period
        self._sync_period_controls(datetime.now())

    def _period_start(self, now: datetime | None = None) -> datetime:
        return period_start(self.period, now or datetime.now())

    def _period_bounds(self, now):
        start = self._period_start(now)
        end = now if self.period in ("今日", "本周") else start + timedelta(days=1)
        return start, end

    def _open_bucket(self, index):
        if self.period == "本周":
            self._choose_date(self._period_start().date() + timedelta(days=index))
        else:
            self._open_records(hour=index)

    def _build_home(self):
        page = self.pages["home"]
        self._page_header(page, "使用概览", periods=True)
        area = self._home_scroll = ScrollArea(page, min_width=380, respect_req=False)
        area.pack(fill="both", expand=True)
        inner = area.inner
        padx = s(theme.PAGE_MARGIN)
        self.day_banner = tk.Label(inner, text="", font=theme.font(9), fg=theme.ACCENT,
                                   bg=theme.ACCENT_LIGHT, anchor="w", justify="left",
                                   padx=s(12), pady=s(7))
        self._banner_timer = None
        self.horizon = Horizon(inner, self._scene, self._change_scene, self.focus_view.open)
        self.horizon.pack(fill="x", padx=padx)
        self.overview = UsageOverview(inner, self._open_bucket, self._open_records)
        self.overview.pack(fill="x", padx=padx, pady=(s(theme.GAP), 0))

        inner = self._home_details = tk.Frame(inner, bg=theme.BG)
        cards = tk.Frame(inner, bg=theme.BG)
        cards.pack(fill="x", padx=padx, pady=(s(theme.GAP), 0))
        self.app_card = RankingCard(cards, "桌面程序", "应用", self._open_records,
                                    more=lambda: self._open_categories("全部"))
        self.site_card = RankingCard(cards, "常访网站", "网站", self._open_records,
                                     more=lambda: self._open_categories("网站"))
        for card in (self.app_card, self.site_card):
            self._card_widgets[card.category] = card
            self._card_rows[card.category] = card.rows
        cards.bind("<Configure>", lambda e: self._relayout_home_cards())
        # 未布局时先给出两列的自然高度，避免空容器初次映射时闪烁。
        self._position_home_cards("side")

        filter_row = tk.Frame(inner, bg=theme.BG)
        filter_row.pack(fill="x", padx=padx, pady=(s(18), s(10)))
        tk.Label(filter_row, text="分类摘要", font=theme.font(12, True), fg=theme.TEXT_TITLE,
                 bg=theme.BG, padx=0).pack(side="left")
        self.filter_combo = SegmentedControl(filter_row, ("全部", "应用", "网站", "游戏"),
                                              self.filter, lambda v: self._apply_filter(),
                                              item_width=54, height=32)
        self.filter_combo.pack(side="right")

        mini_row = self.mini_row = FlowFrame(inner, item_width=210, item_height=88, gap=12)
        mini_row.pack(fill="x", padx=padx - s(12) // 2, pady=(0, s(20)))
        self.mini_cards = []
        for icon, (_, fg) in zip(("clock", "star", "apps", "pie"), theme.MINI_CARDS, strict=True):
            card = RoundedCard(mini_row)
            mini_row.add(card)
            draw_icon(card, s(24), s(24), icon, fg, 17)
            caption = tk.Label(card, text="", font=theme.font(9), fg=theme.SUB,
                               bg=theme.CARD_BG, bd=0, padx=0)
            value = tk.Label(card, text="—", fg=theme.TEXT_TITLE, bg=theme.CARD_BG,
                             font=theme.font(13, True), bd=0, padx=0)
            card.create_window(s(40), s(24), window=caption, anchor="w")
            card.create_window(s(16), s(56), window=value, anchor="w")
            card.bind("<Configure>", lambda e, v=value: self._fit_metric(v), add="+")
            self.mini_cards.append((card, value, caption))

    @staticmethod
    def _fit_metric(label):
        width = label.master.winfo_width() - s(32)
        if width <= 0:
            return
        value = getattr(label, "value", "—")
        for size in (13, 12, 11):
            font = theme.font(size, True)
            display = fit_text(label, value, font, width)
            if display == value:
                break
        label.configure(text=display, font=font)

    def _relayout_home_cards(self):
        w = self.app_card.master.winfo_width()
        if w > 10:
            self._position_home_cards("side" if w >= s(690) else "stack")

    def _position_home_cards(self, mode):
        if mode == self._home_card_mode:
            return
        self._home_card_mode = mode
        cards = self.app_card.master
        side = mode == "side"
        gap = s(theme.GAP)
        cards.grid_columnconfigure(0, weight=1, uniform="cards" if side else "")
        cards.grid_columnconfigure(1, weight=int(side), uniform="cards" if side else "")
        self.app_card.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2 if side else 0))
        self.site_card.grid(row=0 if side else 1, column=int(side), sticky="nsew",
                            padx=(gap // 2 if side else 0, 0), pady=(0 if side else gap, 0))

    def _apply_filter(self):
        self.filter = self.filter_combo.get()
        self.refresh()

    def _exe_for_process(self, process: str) -> str:
        exe = resolve_exe_path(process)
        if exe:
            self._db_exe_cache[process] = exe
            return exe
        if process not in self._db_exe_cache:
            try:
                self._db_exe_cache[process] = self.db.latest_exe_path(process)
            except Exception as exc:  # noqa: BLE001
                self._log_error("exe_lookup", exc)
                return ""
        return self._db_exe_cache[process]

    def _process_item(self, a):
        exe = self._exe_for_process(a["process"])
        return {**a, "name": get_display_name(a["process"], exe),
                "icon": get_exe_icon(exe, s(32))}

    @staticmethod
    def _site_item(site):
        return {"name": site_display(site), "site": site["site"], "icon": None,
                "category": "网站", "seconds": site["seconds"]}

    def _period_snapshot(self, start, end):
        """缓存最近一个时间窗，切页、筛选和无写入的定时刷新复用汇总。"""
        revision = self.db.period_revision(start, end)
        cached = getattr(self, "_period_cache", None)
        if cached is None or cached["revision"] != revision:
            cached = {"revision": revision, "start": start, **self.db.period_summary_between(start, end)}
            if not cached["cats"] and start.date() == end.date():
                cached["yesterday"] = self.db.total_seconds_between(start - timedelta(days=1), start)
            self._period_cache = cached
        return cached

    def _empty_guide(self, snap, category):
        name = f"暂无{category}记录"
        if category == "网站" and not self.cfg.get("browser_site_tracking", True):
            return name, "网站识别已关闭，可在偏好设置中开启"
        if category == "游戏":
            return name, "可以将应用手动归为游戏"
        if self.period == "今日" and not snap["cats"]:
            if snap.get("yesterday"):
                return name, f"昨日共 {short_duration(snap['yesterday'])}，可切换到昨日查看"
            if self._status == "paused":
                return name, "点击左下角的「恢复记录」开始计时"
            if category == "应用":
                return name, "切换应用或到达保存间隔后，记录会出现在这里"
            return name, "访问网页后，这里会按网站汇总使用时间"
        return name, "试试其他日期或切换到本周"

    def _empty_overview(self):
        if self.period not in ("今日", "本周"):
            return ("这个日期没有记录", "可以从日历选择其他日期，或返回今日查看当前进度。",
                    "返回今日", lambda: self.set_period("今日"), "calendar")
        if self._status in ("paused", "error"):
            return ("当前未在记录", "重新开始后，新产生的记录会自动显示在这里。",
                    "恢复记录", self._toggle_tracking, "play")
        details = ["应用时长"]
        if self.cfg.get("browser_site_tracking", True):
            details.append("网站")
        if self.cfg.get("store_window_titles", True):
            details.append("窗口标题")
        return ("记录只保存在这台电脑上", "当前记录" + "、".join(details) + "。你可以随时暂停或调整隐私设置。",
                "查看偏好设置", lambda: self.show_page("settings"), "lock")

    def _update_horizon(self, snap, start, end):
        weekly = self.period == "本周"
        key = (self.period, snap["revision"], end.replace(second=0, microsecond=0), self._status)
        if key == getattr(self, "_comparison_key", None):
            return
        total = sum(item["seconds"] for item in snap["cats"].values())
        detail = compare_usage(self.db, start, end, weekly=weekly, total=total)
        if not detail:
            if total:
                if weekly:
                    detail = f"本周已有 {len(snap['days'])} 天使用记录"
                else:
                    count = sum(bool(bucket) for bucket in snap["hours"])
                    detail = f"已记录 {count} 个活跃时段"
            elif self.period not in ("今日", "本周"):
                detail = "这一天没有使用记录"
            elif self._status in ("paused", "error"):
                detail = "记录已暂停" if self._status == "paused" else "记录已中断"
            else:
                delay = short_duration(self.cfg["checkpoint_seconds"])
                detail = f"切换窗口或使用约 {delay} 后，第一条记录就会出现"
        caption = self.period if self.period in PERIODS else "当日"
        welcome = not total and self.period in ("今日", "本周")
        self.horizon.set_content(f"{caption}屏幕时间", duration_parts(total), detail, welcome=welcome)
        self._comparison_key = key

    def _refresh_home(self, snap):
        self.overview.update_data(snap, self.period == "本周", self._empty_overview())
        if snap["cats"]:
            if not self._home_details.winfo_manager():
                self._home_details.pack(fill="x")
        else:
            self._home_details.pack_forget()
        apps, sites = snap["apps"], snap["sites"]
        app_total = sum(a["seconds"] for a in apps)
        site_total = sum(site["seconds"] for site in sites)
        suffix = " · 含游戏" if snap["by_category"]["游戏"] else ""
        self.app_card.sync([self._process_item(a) for a in apps[:MAX_ROWS]], app_total,
                           short_duration(app_total) + suffix if apps else "",
                           self._empty_guide(snap, "应用"))
        self.site_card.sync([self._site_item(site) for site in sites[:MAX_ROWS]], site_total,
                            short_duration(site_total) if sites else "",
                            self._empty_guide(snap, "网站"))
        self._update_mini_cards(snap)

    def _update_mini_cards(self, snap):
        cats = snap["cats"]
        apps = snap["apps"]
        sites = snap["sites"]
        total_all = sum(c["seconds"] for c in cats.values())
        total_app = cats.get("应用", {}).get("seconds", 0)
        total_game = cats.get("游戏", {}).get("seconds", 0)
        total_site = cats.get("网站", {}).get("seconds", 0)

        pure_apps = snap["by_category"]["应用"]
        game_apps = snap["by_category"]["游戏"]

        def friendly(proc: str) -> str:
            return get_display_name(proc, self._exe_for_process(proc)) or proc

        top_any_desktop = friendly(apps[0]["process"]) if apps else "--"
        top_pure_app = friendly(pure_apps[0]["process"]) if pure_apps else "--"
        top_game = friendly(game_apps[0]["process"]) if game_apps else "--"
        top_site = site_display(sites[0]) if sites else "--"
        prefix = self.period if self.period in PERIODS else "当日"
        ratio_label = f"占{prefix}比例"

        if self.filter == "全部":
            values = [
                (short_duration(total_all), f"{prefix}总时长"),
                (top_any_desktop, "最常用桌面程序"),
                (top_site, "最常访问网站"),
                (short_duration(total_game), "游戏时长"),
            ]
        elif self.filter == "网站":
            pct = f"{total_site / total_all * 100:.0f}%" if total_all > 0 else "--"
            values = [
                (short_duration(total_site), f"{prefix}网站时长"),
                (top_site, "最常访问网站"),
                (f"{len(sites)} 个", "访问站点（去重）"),
                (pct, ratio_label),
            ]
        elif self.filter == "游戏":
            pct = f"{total_game / total_all * 100:.0f}%" if total_all > 0 else "--"
            values = [
                (short_duration(total_game), f"{prefix}游戏时长"),
                (top_game, "最常玩游戏"),
                (f"{len(game_apps)} 个", "游戏数量（去重）"),
                (pct, ratio_label),
            ]
        else:
            pct = f"{total_app / total_all * 100:.0f}%" if total_all > 0 else "--"
            values = [
                (short_duration(total_app), f"{prefix}应用时长"),
                (top_pure_app, "最常用软件"),
                (f"{len(pure_apps)} 个", "软件数量（去重）"),
                (pct, ratio_label),
            ]
        for (_, value_lbl, caption_lbl), (value, caption) in zip(self.mini_cards, values, strict=True):
            value_lbl.value = str(value) if value != "--" else "—"
            value_lbl.configure(text=value_lbl.value)
            caption_lbl.configure(text=caption)
            self._fit_metric(value_lbl)
