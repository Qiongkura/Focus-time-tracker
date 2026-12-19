"""分类管理：可按类型筛选，修改后同步更新历史记录。"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from .. import theme
from ..icons import draw_icon
from ..overrides import remove_override, set_override
from ..widgets import RoundedButton, RoundedCard, ScrollArea, SegmentedControl, get_display_name
from .common import short_duration
from .filters import SearchField
from .page_banner import PageBanner
from .rankings import RankingCard

s = theme.scale
PAGE_SIZE = 12


class CategoriesPageMixin:
    """分类页的三栏布局与进程改判。"""

    def _build_categories(self):
        page = self.pages["categories"]
        self._page_header(page, "分类管理", periods=True)
        self._category_banner = PageBanner(page, self._scene, ("apps", "game", "web"))
        self._category_banner.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(14)))
        controls = tk.Frame(page, bg=theme.BG)
        controls.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(14)))
        self._category_tabs = SegmentedControl(
            controls, ("全部", "应用", "游戏", "网站"), "全部", self._select_category,
            item_width=54, height=36)
        self._category_tabs.pack(side="left")
        self._build_category_search(controls)
        hint = tk.Label(controls, text="点击查看明细  ·  调整分类会同步更新历史记录",
                        fg=theme.SUB, bg=theme.BG, font=theme.font(9))
        controls.bind("<Configure>", lambda e: hint.pack(side="left", padx=s(16))
                      if e.width >= s(800) else hint.pack_forget())
        area = self._category_scroll = ScrollArea(page, min_width=380, respect_req=False)
        area.pack(fill="both", expand=True)
        self.cat_grid = tk.Frame(area.inner, bg=theme.BG)
        self.cat_grid.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(20)))
        self.cat_cards = {}
        self._category_limits = {}
        self._category_scope = None
        for cat in ("应用", "游戏", "网站"):
            group = tk.Frame(self.cat_grid, bg=theme.BG)
            card = RankingCard(group, cat, cat, self._open_records,
                               move=self._move_process if cat != "网站" else None)
            card.pack(fill="x")
            more = RoundedButton(group, text="", icon="down", fill=theme.CARD_BG,
                                 outline=theme.BORDER, fg=theme.BADGES[cat][1], font=theme.font(9),
                                 command=lambda c=cat: self._more_categories(c))
            self.cat_cards[cat] = {"card": card, "group": group, "more": more}
            self._category_limits[cat] = PAGE_SIZE
        self._visible_categories = tuple(self.cat_cards)
        empty = self._category_no_hits = RoundedCard(self.cat_grid, height=s(150))
        draw_icon(empty, s(40), s(40), "search", theme.ACCENT, 22)
        empty.create_text(s(62), s(40), text="没有找到匹配的项目", anchor="w",
                          fill=theme.TEXT_TITLE, font=theme.font(11, True))
        empty.create_text(s(28), s(70), text="试试其他名称、进程名或域名，也可以切换分类或日期。",
                          anchor="w", fill=theme.SUB, font=theme.font(9))
        RoundedButton(empty, text="清空搜索", width=90, height=30, bg=theme.CARD_BG,
                      fill=theme.ACCENT_LIGHT, fg=theme.ACCENT, font=theme.font(9),
                      command=self._clear_category_search).place(x=s(28), y=s(94))
        self.cat_grid.bind("<Configure>", lambda e: self._relayout_categories())
        self._relayout_categories()

    def _build_category_search(self, controls):
        box = SearchField(controls, "搜索名称、进程或网站", self._clear_category_search)
        box.pack(side="right")
        self._category_search = box.value
        self._category_clear = box.clear
        entry = self._category_entry = box.entry
        self._category_search_timer = None

        def changed(*_args):
            self._cancel_category_search()
            self._category_search_timer = entry.after(120, self._apply_category_search)

        entry.bind("<Return>", lambda e: self._apply_category_search())
        entry.bind("<Escape>", lambda e: self._clear_category_search()
                   if self._category_search.get() else None)
        entry.bind("<Destroy>", lambda e: self._cancel_category_search())
        self._category_search.trace_add("write", changed)

    def _cancel_category_search(self):
        if self._category_search_timer is not None:
            self._category_entry.after_cancel(self._category_search_timer)
            self._category_search_timer = None

    def _clear_category_search(self):
        self._category_search.set("")
        self._category_entry.focus_set()
        return self._apply_category_search()

    def _apply_category_search(self):
        self._cancel_category_search()
        self._rendered_summary = None
        if self.current_page == "categories":
            self.refresh()
        return "break"

    def _open_categories(self, category):
        self._category_search.set("")
        self._category_tabs.set(category)
        self._select_category(category)
        self.show_page("categories")

    def _select_category(self, _category):
        self._category_scope = None
        self._apply_category_search()

    def _more_categories(self, category):
        self._category_limits[category] += PAGE_SIZE
        self._rendered_summary = None
        self.refresh()

    def _relayout_categories(self):
        if self._closing:
            return
        visible = self._visible_categories
        count = len(visible)
        side = count > 1 and self.cat_grid.winfo_width() >= s(280 * count)
        mode = (visible, side)
        if self._cat_card_mode == mode:
            return
        self._cat_card_mode = mode
        gap = s(theme.GAP)
        for index, (cat, group) in enumerate(self.cat_cards.items()):
            active = side and index < count
            self.cat_grid.grid_columnconfigure(index, weight=int(active or index == 0),
                                               uniform="cat" if active else "")
            if cat not in visible:
                group["group"].grid_forget()
        if not visible:
            self._category_no_hits.grid(row=0, column=0, sticky="ew")
            return
        self._category_no_hits.grid_forget()
        for index, cat in enumerate(visible):
            pad = (round(index * gap / count), round((count - 1 - index) * gap / count))
            row = 0 if side else index
            self.cat_cards[cat]["group"].grid(row=row, column=index if side else 0, sticky="new",
                                              padx=pad if side else 0, pady=(gap if row else 0, 0))

    def _category_matches(self, item, words):
        if "site" in item:
            text = f"{item['site']} {item['title']}"
        else:
            process = item["process"]
            exe = self._db_exe_cache.get(process)
            if exe is None:
                exe = self._exe_for_process(process)
            text = f"{process} {get_display_name(process, exe)}"
        text = text.casefold()
        return all(word in text for word in words)

    def _refresh_categories(self, snap):
        selected = self._category_tabs.get()
        sources = {**snap["by_category"], "网站": snap["sites"]}
        self._category_banner.set_metrics((
            ("使用应用", f"{len(sources['应用'])} 个"), ("运行游戏", f"{len(sources['游戏'])} 款"),
            ("访问网站", f"{len(sources['网站'])} 个")))
        words = tuple(self._category_search.get().casefold().split())
        scope = (self.period, snap["start"], selected, words)
        if self._category_scope != scope:
            self._category_scope = scope
            self._category_scroll.canvas.yview_moveto(0)
            self._category_limits = dict.fromkeys(self.cat_cards, PAGE_SIZE)
        visible = []
        total = sum(c["seconds"] for c in snap["cats"].values()) or 1
        for cat, widgets in self.cat_cards.items():
            if selected not in ("全部", cat):
                continue
            seconds = snap["cats"].get(cat, {}).get("seconds", 0)
            caption = f"{short_duration(seconds)}  ·  {seconds/total:.0%}"
            source = sources[cat]
            if words:
                source = [item for item in source if self._category_matches(item, words)]
                if not source:
                    continue
                matched = sum(item["seconds"] for item in source)
                caption = f"匹配 {len(source)} 项  ·  {short_duration(matched)}"
            visible.append(cat)
            build = self._site_item if cat == "网站" else self._process_item
            limit = self._category_limits[cat]
            items = [build(item) for item in source[:limit]]
            widgets["card"].sync(items, seconds, caption, self._empty_guide(snap, cat))
            more = widgets["more"]
            if len(source) > limit:
                more.set_text(f"显示更多  ·  还有 {len(source)-limit} 项")
                more.pack(fill="x", pady=(s(8), 0))
            else:
                more.pack_forget()
        self._visible_categories = tuple(visible)
        self._relayout_categories()

    def _move_process(self, process: str, target: str | None):
        """手动把进程归到 应用/游戏，并同步重分类历史记录。"""
        try:
            if target in ("应用", "游戏"):
                if not set_override(process, target):
                    raise OSError("无法保存手动分类")
                self.db.apply_overrides()
            else:
                if not remove_override(process):
                    raise OSError("无法移除手动分类")
                self.db.reclassify_process(process)
        except Exception as exc:  # noqa: BLE001
            self._log_error("move_process", exc)
            messagebox.showerror("调整分类失败", str(exc))
            return
        self._rendered_summary = None
        self.refresh()
        self._notify(f"{process} 已移至{target}" if target else f"{process} 已恢复自动分类")
