"""概览与分类使用相同的排行组件。组件只持有当前展示的行。"""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..icons import draw_icon
from ..overrides import override_for
from ..widgets import IdentityIcon, ProgressBar, RoundedButton, RoundedCard, rounded_polygon
from .common import fit_text, short_duration

s = theme.scale
ROW_HEIGHT = 47
HEAD_HEIGHT = 51
CATEGORY_HEAD_HEIGHT = 65
CATEGORY_ROW_HEIGHT = 54
CATEGORY_STACKED_HEIGHT = 80


class RankingCard(RoundedCard):
    def __init__(self, parent, title, category, open_record, *, move=None, more=None):
        super().__init__(parent, height=s(HEAD_HEIGHT + 5 * ROW_HEIGHT + 12))
        self.category = category
        self._open_record = open_record
        self._move = move
        self._compact = more is not None
        self.rows = []
        self._keys = None
        self._last_width = 0
        self._head = tk.Frame(self, bg=theme.CARD_BG)
        self._header = self.create_window(s(18), s(28 if more else 32), anchor="w", window=self._head)
        icon, color = theme.CATEGORY_META[category]
        size = s(20 if more else 34)
        badge = tk.Canvas(self._head, width=size, height=size, bg=theme.CARD_BG,
                          highlightthickness=0, bd=0)
        badge.pack(side="left", padx=(0, s(6 if more else 9)))
        if not self._compact:
            tint, color = theme.BADGES[category]
            badge.create_polygon(rounded_polygon(0, 0, size, size, s(11)), smooth=True,
                                 fill=tint, outline="")
            self._divider = self.create_line(0, 0, 1, 0, fill=theme.DIVIDER)
        draw_icon(badge, size / 2, size / 2, icon, color, 19 if more else 21)
        tk.Label(self._head, text=title, font=theme.font(11 if more else 12, True), fg=theme.TEXT_TITLE,
                 bg=theme.CARD_BG).pack(side="left")
        if more:
            RoundedButton(self._head, text="查看全部", width=66, height=28, font=theme.font(9),
                          command=more, fill=theme.CARD_BG, hover=theme.ACCENT_LIGHTER,
                          fg=theme.ACCENT).pack(side="right")
        self._caption = tk.Label(self._head, font=theme.font(9), fg=theme.SUB,
                                 bg=theme.CARD_BG, anchor="e")
        self._caption.pack(side="left" if more else "right", padx=(s(7), 0))
        self.bind("<Configure>", self._layout, add="+")

    def sync(self, items, total, caption, empty):
        self._caption.configure(text=caption)
        keys = [(i["name"], i.get("process"), i["category"], i.get("site"),
                 bool(self._move and override_for(i["process"]))) for i in items]
        if keys != self._keys:
            self.delete("rowwin")
            for info in self.rows:
                info["row"].destroy()
            self.rows.clear()
            for item in items:
                self.rows.append(self._make_row(item))
            if not items:
                self.rows.append(self._make_empty())
            self._keys = keys
            self._last_width = 0
        if items:
            for info, item in zip(self.rows, items, strict=True):
                ratio = item["seconds"] / total if total else 0
                info["icon"].show(item["name"], item["icon"])
                info["bar"].set(ratio)
                info["time"].configure(text=short_duration(item["seconds"]))
                if "share" in info:
                    info["share"].configure(text="<1%" if 0 < ratio < .005 else f"{ratio:.0%}")
        else:
            self.rows[0]["name"].configure(text=empty[0])
            self.rows[0]["hint"].configure(text=empty[1])
        self._layout()

    def _layout(self, _event=None):
        width = self.winfo_width() - s(36)
        if width <= s(100):
            return
        if width != self._last_width:
            self.itemconfigure(self._header, width=width)
            if not self._compact:
                self.coords(self._divider, s(18), s(59), width + s(18), s(59))
            self._last_width = width
            for info in self.rows:
                if "actions" in info:
                    self._place_actions(info, width)
                self.itemconfigure(info["win"], width=width)
                if "hint" in info:
                    info["hint"].configure(wraplength=width - s(12))
        y = s(HEAD_HEIGHT if self._compact else CATEGORY_HEAD_HEIGHT)
        for info in self.rows:
            self.coords(info["win"], s(18), y)
            y += info["height"]
        if self.rows:
            height = y + s(12)
            if self.winfo_reqheight() != height:
                self.configure(height=height)

    def _place_actions(self, info, width):
        # 在单栏布局中将分类按钮移到时长右侧，让更多项目同时可见。
        inline = width >= s(440)
        if info.get("inline") == inline:
            return
        info["inline"] = inline
        if inline:
            info["actions"].grid(row=0, column=3, rowspan=2, columnspan=1,
                                 padx=(s(18), 0), sticky="e")
        else:
            info["actions"].grid(row=2, column=1, rowspan=1, columnspan=2,
                                 padx=0, sticky="w")
        info["height"] = s(CATEGORY_ROW_HEIGHT if inline else CATEGORY_STACKED_HEIGHT)
        self.itemconfigure(info["win"], height=info["height"])

    def _embed(self, row, height):
        win = self.create_window(s(18), 0, anchor="nw", window=row,
                                 height=s(height), tags="rowwin")
        return {"row": row, "win": win, "height": s(height)}

    def _make_empty(self):
        row = tk.Frame(self, bg=theme.CARD_BG)
        info = self._embed(row, 146)
        frame = tk.Frame(row, bg=theme.CARD_BG)
        frame.place(relx=.5, rely=.45, anchor="center")
        icon = tk.Canvas(frame, width=s(38), height=s(38), bg=theme.CARD_BG,
                         bd=0, highlightthickness=0)
        icon.pack()
        color = "#99AECD" if self._compact else theme.CATEGORY_META[self.category][1]
        draw_icon(icon, s(19), s(19), theme.CATEGORY_META[self.category][0], color, 28)
        info["name"] = tk.Label(frame, font=theme.font(10, True), bg=theme.CARD_BG, fg=theme.TEXT)
        info["name"].pack(pady=(s(4), s(3)))
        info["hint"] = tk.Label(frame, font=theme.font(9), bg=theme.CARD_BG, fg=theme.SUB)
        info["hint"].pack()
        return info

    def _open_item(self, item):
        # 概览中的桌面程序合计应用与游戏，分类页则只查看所在分类的时长。
        filters = {"process": item.get("process"), "site": item.get("site")}
        if not self._compact:
            filters["category"] = self.category
        self._open_record(**filters)
        return "break"

    def _make_row(self, item):
        row = tk.Frame(self, bg=theme.CARD_BG, cursor="hand2", takefocus=True)
        info = self._embed(row, ROW_HEIGHT if self._compact else CATEGORY_ROW_HEIGHT)
        color = theme.CATEGORY_META[item["category"]][1]
        icon = info["icon"] = IdentityIcon(row)
        icon.grid(row=0, column=0, rowspan=2, padx=(s(2), s(10)), pady=s(7))
        label = info["name"] = tk.Label(row, font=theme.font(10, True), fg=theme.TEXT,
                                        bg=theme.CARD_BG, anchor="w", bd=0, padx=0)
        label.grid(row=0, column=1, sticky="ew", pady=(s(5), 0))
        name = item["name"]

        def fit(event):
            label.configure(text=fit_text(label, name, theme.font(10, True), event.width - 2))

        label.bind("<Configure>", fit)
        time = info["time"] = tk.Label(row, font=theme.font(9), fg=theme.SUB, bg=theme.CARD_BG,
                                        anchor="e", bd=0, padx=0)
        time.grid(row=0, column=2, sticky="e", padx=(s(8), s(2)), pady=(s(5), 0))
        row.grid_columnconfigure(1, weight=1)
        targets = [row, icon, label, time]
        if self._compact:
            bar = ProgressBar(row, width=20, height=7, fill=color)
            bar.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(s(3), s(9)))
        else:
            meter = tk.Frame(row, bg=theme.CARD_BG)
            meter.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(0, s(4)))
            share = info["share"] = tk.Label(meter, font=theme.number(9),
                                             bg=theme.CARD_BG, fg=theme.BADGES[self.category][1],
                                             anchor="e", width=5, bd=0, padx=0)
            share.pack(side="right", padx=(s(4), s(2)))
            bar = ProgressBar(meter, width=20, height=7, fill=color)
            bar.pack(side="left", fill="x", expand=True)
            targets.extend((meter, share))
            if self._move:
                actions = info["actions"] = tk.Frame(row, bg=theme.CARD_BG, cursor="arrow")
                process = item["process"]
                target = "游戏" if item["category"] == "应用" else "应用"
                tint, ink = theme.BADGES[target]
                RoundedButton(actions, text=f"移到{target}", icon=theme.CATEGORY_META[target][0],
                              width=90, height=26, radius=9, fg=ink, fill=tint, font=theme.font(9),
                              command=lambda: self._move(process, target)).pack(side="left")
                if override_for(process):
                    RoundedButton(actions, text="恢复自动", width=90, height=26, icon="restart",
                                  radius=9, fg=theme.TEXT, fill=theme.TRACK_BG, font=theme.font(9),
                                  command=lambda: self._move(process, None)).pack(
                                      side="left", padx=(s(6), 0))
        info["bar"] = bar

        def open_item(_event):
            return self._open_item(item)

        for widget in (*targets, bar):
            widget.bind("<ButtonRelease-1>", open_item)
        for event in ("<Return>", "<space>"):
            row.bind(event, open_item)
        for event in ("<Enter>", "<FocusIn>", "<Leave>", "<FocusOut>"):
            hover = event in ("<Enter>", "<FocusIn>")
            row.bind(event, lambda e, hot=hover: label.configure(
                fg=theme.ACCENT if hot else theme.TEXT))
        return info
