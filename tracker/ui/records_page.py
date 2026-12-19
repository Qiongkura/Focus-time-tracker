"""可搜索、筛选和分页的小时明细。所有筛选均在当前周期的分组上进行。"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

from .. import theme
from ..csv_export import export_groups
from ..icons import glyph
from ..summaries import combine_parts
from ..summaries import group_sessions as group_sessions
from ..utils import normalize_site_key
from ..widgets import (
    RoundedButton,
    RoundedCard,
    ScrollArea,
    SegmentedControl,
    get_display_name,
    get_exe_icon,
)
from .common import fit_text, short_duration, site_display
from .filters import ExportButton, SearchField
from .page_banner import PageBanner
from .record_row import BADGE_WIDTH, DURATION_WIDTH, RANGE_WIDTH, RecordRow

s = theme.scale
RECORDS_CHUNK = 12
RECORDS_PER_PAGE = 60
CATEGORIES = ("全部分类", *theme.CATEGORY_META)
ORDERS = ("最近优先", "时长优先")
FILTER_TABS = ("全部", *theme.CATEGORY_META)
ORDER_TABS = ("最近", "最长")


def filter_groups(groups, *, query="", category="全部分类", focus=None, longest=False,
                  exe_paths=None):
    """单次筛选不重读数据库。排行跳转采用精确键，避免短名称命中无关项。"""
    terms = query.casefold().split()
    paths = exe_paths or {}
    names = {}
    result = []
    for group in groups:
        if category != CATEGORIES[0] and category != group["category"]:
            continue
        if focus:
            field, value = focus
            if field == "hour" and group["hour"].hour != value:
                continue
            if field == "site" and (group["category"] != "网站" or group["identity"] != value):
                continue
            if field == "process" and (group["category"] not in ("应用", "游戏")
                                       or group["process"] != value):
                continue
        if terms:
            common = f"{group['identity']} {group['category']}".casefold()
            needed = [term for term in terms if term not in common]
            if needed:
                parts = group.get("parts") or (group,)
                matches = []
                for part in parts:
                    # 复用排行榜和明细展示过的程序路径，每次搜索只解析一次同名进程。
                    process = part["process"]
                    if process not in names:
                        names[process] = get_display_name(process, paths.get(process, ""))
                    text = " ".join((process, part["site"], part["title"], names[process])).casefold()
                    if all(term in text for term in needed):
                        matches.append(part)
                if not matches:
                    continue
                if len(matches) < len(parts):
                    group = combine_parts(group, tuple(matches))
        result.append(group)
    if longest:
        result.sort(key=lambda item: item["seconds"], reverse=True)
    elif terms:
        result.sort(key=lambda item: item.get("start", ""), reverse=True)
    return result


class RecordsPageMixin:
    """明细页。刷新时只重建已变化的行，并在翻页时复用控件。"""

    def _build_records(self):
        page = self.pages["records"]
        header = self._page_header(page, "使用明细", periods=True)
        self._records_export = ExportButton(header, "导出 CSV", self._record_export_menu)
        self._records_export.pack(side="right", padx=(0, s(8)))
        self._records_banner = PageBanner(page, self._scene, ("clock", "records", "apps"))
        self._records_banner.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(theme.GAP)))
        self._records_sig = None
        self._records_page = 0
        self._records_all = []
        self._records_groups = []
        self._records_pending = []
        self._records_rows = []
        self._records_spares = []
        self._records_empty = None
        self._records_focus = None
        self._record_origin = None
        self._search_timer = None
        self._build_record_tools(page)

        card = RoundedCard(page)
        card.pack(fill="both", expand=True, padx=s(theme.PAGE_MARGIN), pady=(0, s(16)))
        content = tk.Frame(card, bg=theme.CARD_BG)
        content.place(x=s(8), y=s(9), relwidth=1, relheight=1, width=-s(16), height=-s(18))
        self._records_nav = tk.Frame(content, bg=theme.CARD_BG)
        nav_style = dict(width=94, height=31, font=theme.font(9), fill=theme.ACCENT_LIGHTER,
                         hover=theme.ACCENT_LIGHT, fg=theme.ACCENT)
        self._records_prev = RoundedButton(
            self._records_nav, text="上一页", icon="previous", command=lambda: self._show_records_page(-1),
            **nav_style)
        self._records_prev.pack(side="left")
        self._records_info = tk.Label(self._records_nav, font=theme.font(9),
                                      fg=theme.SUB, bg=theme.CARD_BG)
        self._records_info.pack(side="left", padx=s(14))
        self._records_next = RoundedButton(
            self._records_nav, text="下一页", icon="next", command=lambda: self._show_records_page(1),
            **nav_style)
        self._records_next.pack(side="left")
        table = self._record_header = tk.Frame(content, bg=theme.CARD_BG, height=s(32))
        table.pack(fill="x")
        tk.Frame(content, bg=theme.DIVIDER, height=1).pack(fill="x")
        sc = self._records_scroll = ScrollArea(content, bg=theme.CARD_BG, min_width=300,
                                               respect_req=False, highlightthickness=0)
        sc.pack(fill="both", expand=True)
        # 固定列头，滚动条出现时为右侧留出与表体相同的宽度。
        sc.canvas.bind("<Configure>", lambda e: table.grid_columnconfigure(
            4, minsize=max(0, sc.winfo_width() - e.width)), add="+")
        table.grid_propagate(False)
        self._record_columns(table)
        for col, title in enumerate(("时段", "应用或网站", "分类", "使用时长")):
            anchor = ("w", "w", "center", "e")[col]
            tk.Label(table, text=title, font=theme.font(9, True), bg=theme.CARD_BG,
                     fg=theme.SUB, anchor=anchor).grid(
                row=0, column=col, sticky="ew", padx=(s(29), 0) if col == 0 else s(16) if col == 3 else 0)
        self.records_inner = tk.Frame(sc.inner, bg=theme.DIVIDER)
        self.records_inner.pack(fill="x")

    @staticmethod
    def _record_columns(row):
        row.grid_rowconfigure(0, weight=1)
        row.grid_columnconfigure(0, minsize=s(RANGE_WIDTH))
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(2, minsize=s(BADGE_WIDTH))
        row.grid_columnconfigure(3, minsize=s(DURATION_WIDTH))

    def _build_record_tools(self, page):
        tools = tk.Frame(page, bg=theme.BG)
        tools.pack(fill="x", padx=s(theme.PAGE_MARGIN))
        self._order = tk.StringVar(master=tools, value=ORDERS[0])
        self._category = tk.StringVar(master=tools, value=CATEGORIES[0])
        self._record_tabs = SegmentedControl(
            tools, FILTER_TABS, FILTER_TABS[0], self._select_record_category, item_width=47, height=36)
        self._record_tabs.pack(side="left")
        self._order_tabs = SegmentedControl(
            tools, ORDER_TABS, ORDER_TABS[0], self._select_record_order, item_width=51, height=36)
        self._order_tabs.pack(side="right")
        find = SearchField(tools, "搜索应用、网站或标题   Ctrl + F", self._clear_record_query,
                           compact="搜索应用或网站")
        find.pack(fill="x", expand=True, padx=s(12))
        self._search = find.value
        self._search_entry = find.entry
        self._clear_query = find.clear
        self._search_entry.bind("<Return>", lambda e: self._apply_record_filters())
        self._search.trace_add("write", self._schedule_filter)

        summary = tk.Frame(page, bg=theme.BG, height=s(46))
        summary.pack(fill="x", padx=s(theme.PAGE_MARGIN))
        summary.pack_propagate(False)
        self._back_button = RoundedButton(
            summary, text="", icon="back", width=98, height=29, font=theme.font(9),
            fill=theme.ACCENT_LIGHT, fg=theme.ACCENT, command=self._back_from_records)
        self._record_count = tk.Label(summary, fg=theme.SUB, bg=theme.BG, font=theme.font(9))
        self._record_count.pack(side="left")
        self._record_hint = tk.Label(summary, text="点击展开详情   ·   色条表示该小时内的使用占比", fg=theme.SUB,
                                     bg=theme.BG, font=theme.font(9))
        summary.bind("<Configure>", lambda e: self._fit_record_hint(e.width))
        self._reset_button = RoundedButton(summary, text="重置", width=52, height=28,
                                            font=theme.font(9), fill=theme.BG, fg=theme.ACCENT,
                                            command=self._reset_record_filters)
        self._focus_badge = RoundedButton(summary, text="", width=148, height=28,
                                          font=theme.font(9), fill=theme.ACCENT_LIGHT,
                                          fg=theme.ACCENT, command=self._drop_record_focus)

    def _fit_record_hint(self, width):
        count = getattr(self, "_record_summary", "")
        if width < s(715):
            self._record_count.configure(text=count)
        else:
            self._record_count.configure(text=f"按小时合并   ·   {count}")
        if self._records_groups and width >= s(790):
            self._record_hint.pack(side="left", padx=s(18))
        else:
            self._record_hint.pack_forget()

    def _select_record_category(self, value):
        self._category.set(CATEGORIES[FILTER_TABS.index(value)])
        self._apply_record_filters()

    def _select_record_order(self, value):
        self._order.set(ORDERS[ORDER_TABS.index(value)])
        self._apply_record_filters()

    def _clear_record_query(self):
        self._search.set("")
        self._search_entry.focus_set()
        self._apply_record_filters()

    def _focus_search(self):
        if self.current_page != "records" or self.focus_view.visible:
            self.show_page("records")
            self._reset_record_filters()
        self._search_entry.focus_set()
        self._search_entry.selection_range(0, "end")
        return "break"

    def _schedule_filter(self, *_args):
        if self._search_timer:
            self.root.after_cancel(self._search_timer)
        self._search_timer = self.root.after(135, self._apply_record_filters)

    def _drop_record_focus(self):
        self._records_focus = None
        self._apply_record_filters()

    def _reset_record_filters(self):
        self._search.set("")
        self._category.set(CATEGORIES[0])
        self._order.set(ORDERS[0])
        self._drop_record_focus()

    def _back_from_records(self):
        if self.current_page != "records" or self.focus_view.visible or not self._record_origin:
            return
        self.show_page(self._record_origin[0])
        return "break"

    def _leave_records(self, destination):
        if not self._record_origin:
            return
        source, period, opened_period = self._record_origin
        self._record_origin = None
        self._back_button.pack_forget()
        # 从侧栏直接回到来源页也恢复区间，除非用户已经主动更改了日期。
        if destination == source and self.period == opened_period and self.period != period:
            self._select_period(period)
        # 只清除跳转带来的临时筛选，不在隐藏的明细页重建整张表。
        self._records_focus = None
        self._category.set(CATEGORIES[0])
        self._records_sig = None

    def _open_records(self, *, process=None, site=None, hour=None, category=CATEGORIES[0], day=None):
        source, period = self.current_page, self.period
        if day is not None:
            selected = self._period_for_date(day)
            if selected is None:
                return
            self._select_period(selected)
        labels = {"home": "返回概览", "stats": "返回趋势", "categories": "返回分类"}
        if source in labels:
            self._record_origin = (source, period, self.period)
            self._back_button.set_text(labels[source])
            self._back_button.pack(side="left", before=self._record_count, padx=(0, s(10)))
        self._search.set("")
        self._category.set(category)
        self._order.set(ORDERS[0])
        if hour is not None:
            self._records_focus = ("hour", hour)
        elif site:
            self._records_focus = ("site", normalize_site_key(site) or site)
        elif process:
            self._records_focus = ("process", process)
        else:
            self._records_focus = None
        self.show_page("records")
        self._apply_record_filters()

    def _record_export_menu(self):
        if self._search_timer:
            self._apply_record_filters()
        if not self._records_groups:
            return
        if hasattr(self, "_csv_menu"):
            self._csv_menu.destroy()
        menu = self._csv_menu = tk.Menu(self.root, tearoff=False, font=theme.font(10))
        menu.add_command(label=f"导出当前筛选结果（{len(self._records_groups)} 项）",
                         command=lambda: self._export_records_csv(grouped=True))
        menu.add_command(label="导出时段内全部原始会话（忽略筛选，含标题和网址）",
                         command=self._export_records_csv)
        button = self._records_export
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def _export_records_csv(self, grouped=False):
        try:
            now = datetime.now()
            start, end = self._period_bounds(now)
            kind = "小时明细" if grouped else "原始会话"
            self.report_dir.mkdir(parents=True, exist_ok=True)
            path = filedialog.asksaveasfilename(
                parent=self.root, title=f"导出{kind}", initialdir=str(self.report_dir),
                initialfile=f"{kind}_{start:%Y%m%d}_{now:%H%M%S}.csv",
                defaultextension=".csv", filetypes=[("CSV 表格", "*.csv")])
            if not path:
                return
            if Path(path).suffix.lower() != ".csv":
                raise ValueError("文件名请以 .csv 结尾")
            if grouped:
                count = export_groups(path, self._records_groups)
            else:
                count = self.db.export_sessions_csv(start, end, Path(path))
            self._notify(f"已导出 {count} 条{kind}")
        except Exception as exc:  # noqa: BLE001
            self._log_error("export_csv", exc)
            messagebox.showerror("导出失败", f"未能导出 CSV。\n{exc}")

    def _refresh_records(self):
        if self._closing:
            return
        start, end = self._period_bounds(datetime.now())
        sig = (self.period, self.db.period_revision(start, end))
        if sig == self._records_sig:
            return
        groups = self.db.grouped_sessions_between(start, end)
        reset = self._records_sig is None or self._records_sig[0] != self.period
        self._records_all = groups
        self._apply_record_filters(reset=reset)
        self._records_sig = sig

    def _apply_record_filters(self, *, reset=True):
        if self._search_timer:
            self.root.after_cancel(self._search_timer)
            self._search_timer = None
        if reset:
            self._records_page = 0
            self._records_scroll.canvas.yview_moveto(0)
        category = self._category.get()
        longest = self._order.get() == ORDERS[1]
        query = self._search.get().strip()
        groups = filter_groups(self._records_all, query=query, category=category,
                               focus=self._records_focus, longest=longest, exe_paths=self._db_exe_cache)
        self._records_groups = groups
        self._record_tabs.set(FILTER_TABS[CATEGORIES.index(category)])
        self._order_tabs.set(ORDER_TABS[int(longest)])
        self._records_export.set_disabled(not groups)
        seconds = sum(group["seconds"] for group in groups)
        segments = sum(group["count"] for group in groups)
        items = {(g["category"] == "网站", g["identity"]) for g in groups}
        filtered = self._records_focus or query or category != CATEGORIES[0]
        self._records_banner.set_metrics((
            ("筛选时长" if filtered else "累计时长", short_duration(seconds)),
            ("使用片段", f"{segments} 个"), ("使用项目", f"{len(items)} 个")))
        self._record_summary = f"共 {len(groups)} 条记录"
        self._fit_record_hint(self._record_hint.master.winfo_width())
        if filtered or longest:
            self._reset_button.pack(side="right")
        else:
            self._reset_button.pack_forget()
        if self._records_focus:
            field, value = self._records_focus
            if field == "hour":
                label = f"{value:02}:00 – {value+1:02}:00"
            elif field == "process":
                label = get_display_name(value, self._db_exe_cache.get(value, ""))
            else:
                label = value
            self._focus_badge.set_text(fit_text(self.root, label, theme.font(9), s(116)) + "  ×")
            self._focus_badge.pack(side="right")
        else:
            self._focus_badge.pack_forget()
        self._show_records_page()

    def _show_records_page(self, step=0):
        count = len(self._records_groups)
        last = max(0, (count - 1) // RECORDS_PER_PAGE)
        page = self._records_page = min(last, max(0, self._records_page + step))
        if last:
            nav = self._records_nav
            if not nav.winfo_manager():
                nav.pack(side="bottom", pady=theme.scale(8), before=self._records_scroll)
            self._records_info.config(text=f"第 {page + 1} / {last + 1} 页  ·  共 {count} 项")
            self._records_prev.set_disabled(page == 0)
            self._records_next.set_disabled(page == last)
        else:
            self._records_nav.pack_forget()
        if step:
            self._records_scroll.canvas.yview_moveto(0)
        offset = page * RECORDS_PER_PAGE
        pending = self._records_groups[offset:offset + RECORDS_PER_PAGE]
        if pending and pending == self._records_pending and self._records_sig and self._records_sig[0] == self.period:
            return
        self._records_build_id = getattr(self, "_records_build_id", 0) + 1
        tid = getattr(self, "_records_chunk_timer", None)
        if tid:
            try:
                self.root.after_cancel(tid)
            except tk.TclError:
                pass
            self._records_chunk_timer = None
        # 连续输入筛选词时，暂存可复用的行。清空历史或换日期时释放旧数据。
        spares = self._records_spares
        filtering = len(self._records_groups) < len(self._records_all)
        if not self._records_all or (self._records_sig and self._records_sig[0] != self.period):
            for unused in spares:
                unused["row"].destroy()
            spares.clear()
        while len(self._records_rows) > len(pending):
            widgets = self._records_rows.pop()
            if filtering:
                widgets["row"].pack_forget()
                spares.append(widgets)
            else:
                widgets["row"].destroy()
        self._records_pending = pending
        self._records_chunk_i = 0
        if not pending:
            self._show_empty_records()
            return
        if self._records_empty is not None:
            self._records_empty.destroy()
            self._records_empty = None
        self._build_records_chunk(self._records_build_id)

    def _show_empty_records(self):
        if self._records_empty is None:
            empty = self._records_empty = tk.Label(
                self.records_inner, font=theme.font(11, True), fg=theme.TEXT, bg=theme.CARD_BG,
                pady=0)
            empty.pack(fill="x", ipady=s(91))
            self._empty_icon = tk.Label(empty, bg=theme.CARD_BG, bd=0)
            self._empty_icon.place(relx=.5, rely=.5, y=-s(36), anchor="center")
            self._empty_hint = tk.Label(empty, font=theme.font(9), fg=theme.SUB, bg=theme.CARD_BG)
            self._empty_hint.place(relx=.5, rely=.5, y=s(26), anchor="center")
            self._empty_reset = RoundedButton(
                empty, text="清除筛选", width=90, height=30, font=theme.font(9),
                fill=theme.ACCENT_LIGHT, fg=theme.ACCENT, command=self._reset_record_filters)
        filtered = bool(self._records_all)
        icon = glyph(self._records_empty, "search" if filtered else "records", theme.ACCENT, 30)
        self._records_empty.configure(text="没有匹配的记录" if filtered else "暂无记录")
        self._empty_icon.configure(image=icon or "")
        if filtered:
            self._empty_hint.configure(text="换个关键词，或清除筛选查看这个时段的所有记录")
            self._empty_reset.place(relx=.5, rely=.5, y=s(65), anchor="center")
        else:
            self._empty_hint.configure(text="切换日期查看历史，或等下一段使用记录保存后再来看看")
            self._empty_reset.place_forget()

    def _update_record_row(self, index, g):
        if index == len(self._records_rows):
            if self._records_spares:
                widgets = self._records_spares.pop()
                widgets["row"].pack(fill="x", pady=(0, 1))
            else:
                widgets = self._build_record_row(self.records_inner)
            self._records_rows.append(widgets)
        widgets = self._records_rows[index]
        if widgets.get("group") == g and widgets.get("period") == self.period:
            return
        if g["category"] == "网站":
            image, name = None, site_display(g)
        else:
            exe = self._exe_for_process(g["process"])
            image = get_exe_icon(exe, s(28))
            name = get_display_name(g["process"], exe)
        widgets["row"].set_record(g, self.period == "本周", name, image)
        widgets["group"] = g
        widgets["period"] = self.period

    @staticmethod
    def _build_record_row(inner):
        row = RecordRow(inner)
        row.pack(fill="x", pady=(0, 1))
        return {"row": row, "chip": row.chip}

    def _build_records_chunk(self, build_id):
        """分批构建记录行（每批 12 行），页面即时响应、内容流式出现。"""
        if getattr(self, "_closing", False):
            return
        if build_id != getattr(self, "_records_build_id", -1):
            return  # 已被新一次重建取代
        self._records_chunk_timer = None
        pending = getattr(self, "_records_pending", [])
        chunk = RECORDS_CHUNK
        i = getattr(self, "_records_chunk_i", 0)
        for index in range(i, min(i + chunk, len(pending))):
            try:
                self._update_record_row(index, pending[index])
            except Exception as exc:  # noqa: BLE001
                self._log_error("records_row", exc)
        self._records_chunk_i = i + chunk
        if self._records_chunk_i < len(pending):
            try:
                self._records_chunk_timer = self.root.after(
                    0, lambda: self._build_records_chunk(build_id)
                )
            except tk.TclError:
                self._records_chunk_timer = None
