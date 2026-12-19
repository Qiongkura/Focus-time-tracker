"""按所选日期绘制分时及多日分类趋势，首次访问时加载 Matplotlib。"""
from __future__ import annotations

import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from importlib import import_module
from tkinter import messagebox

from .. import theme
from ..utils import chart_unit, short_duration
from ..widgets import RoundedCard
from .filters import ExportButton
from .page_banner import PageBanner

_ROUNDTOP_REGISTERED = False


def _ensure_roundtop_style():
    """注册自定义 boxstyle：矩形 + 仅顶部两角圆角（二次贝塞尔，按像素圆滑）。"""
    global _ROUNDTOP_REGISTERED
    if _ROUNDTOP_REGISTERED:
        return
    from matplotlib.patches import BoxStyle
    from matplotlib.path import Path

    class _RoundTop:
        def __init__(self, pad=0.0, rounding_size=10.0):
            self.pad = pad
            self.rounding_size = rounding_size

        def __call__(self, x0, y0, width, height, mutation_size):
            pad = mutation_size * self.pad
            dr = mutation_size * self.rounding_size
            width, height = width + 2 * pad, height + 2 * pad
            x0, y0 = x0 - pad, y0 - pad
            x1, y1 = x0 + width, y0 + height
            dr = max(0.0, min(dr, width / 2.0, height))
            cp = [
                (x0, y0), (x1, y0),
                (x1, y1 - dr), (x1, y1), (x1 - dr, y1),
                (x0 + dr, y1), (x0, y1), (x0, y1 - dr),
                (x0, y0),
            ]
            codes = [
                Path.MOVETO, Path.LINETO,
                Path.LINETO, Path.CURVE3, Path.CURVE3,
                Path.LINETO, Path.CURVE3, Path.CURVE3,
                Path.CLOSEPOLY,
            ]
            return Path(cp, codes)

    BoxStyle._style_list["roundtop"] = _RoundTop

    class _RoundBottom:
        """矩形 + 仅底部两角圆角。"""

        def __init__(self, pad=0.0, rounding_size=5.0):
            self.pad = pad
            self.rounding_size = rounding_size

        def __call__(self, x0, y0, width, height, mutation_size):
            pad = mutation_size * self.pad
            dr = mutation_size * self.rounding_size
            width, height = width + 2 * pad, height + 2 * pad
            x0, y0 = x0 - pad, y0 - pad
            x1, y1 = x0 + width, y0 + height
            dr = max(0.0, min(dr, width / 2.0, height))
            cp = [
                (x0, y0 + dr), (x0, y0), (x0 + dr, y0),
                (x1 - dr, y0), (x1, y0), (x1, y0 + dr),
                (x1, y1), (x0, y1), (x0, y0 + dr),
            ]
            com = [
                Path.MOVETO, Path.CURVE3, Path.CURVE3,
                Path.LINETO, Path.CURVE3, Path.CURVE3,
                Path.LINETO, Path.LINETO, Path.CLOSEPOLY,
            ]
            return Path(cp, com)

    BoxStyle._style_list["roundbottom"] = _RoundBottom
    _ROUNDTOP_REGISTERED = True


class ChartTip(RoundedCard):
    """按图例顺序绘制分类时长。提示框只在指向的时段变化时重排。"""

    def __init__(self, frame):
        super().__init__(frame, radius=11, bg=theme.CARD_BG, fill="#282844", outline="")

    def show(self, label, buckets, index, axis, plot_width):
        s = theme.scale
        bucket = buckets[index]
        step = axis.bbox.width / len(buckets)
        cx = axis.transData.transform((index, 0))[0]
        self.delete("entry")
        rows = [(name, color) for name, (_, color) in theme.CATEGORY_META.items() if bucket.get(name)]
        w = s(192)
        self.configure(width=w, height=s(45 + 21 * len(rows)))
        self.create_text(s(13), s(18), text=label, anchor="w", font=theme.font(9),
                         fill="#E4E4FA", tags="entry")
        self.create_text(w-s(13), s(18), text=short_duration(sum(bucket.values())), anchor="e",
                         font=theme.font(9, True), fill="white", tags=("entry", "total"))
        self.create_line(s(13), s(34), w-s(13), s(34), fill="#45456A", tags="entry")
        for i, (name, color) in enumerate(rows):
            y = s(48 + 21*i)
            self.create_oval(s(14), y-s(4), s(22), y+s(4), fill=color, outline="", tags="entry")
            self.create_text(s(30), y, text=name, font=theme.font(9), anchor="w",
                             fill="#E4E4FA", tags="entry")
            self.create_text(w-s(13), y, text=short_duration(bucket[name]), anchor="e",
                             font=theme.font(9), fill="white", tags="entry")
        # 横向避开整列的点击区域。小窗口尽量靠上，留出底部时间刻度。
        gap = step * .5 + s(7)
        x = cx - gap - w if cx > plot_width / 2 else cx + gap
        # 有大片空白时，优先放在那里，保留相邻时段的柱形供比较。
        active = [i for i, values in enumerate(buckets) if values]
        first = axis.transData.transform((active[0], 0))[0]
        last = axis.transData.transform((active[-1], 0))[0]
        if first - gap - w >= axis.bbox.x0:
            x = first - gap - w
        elif last + gap + w <= axis.bbox.x1:
            x = last + gap
        self.place(x=round(x+s(14)), rely=.48, anchor="w")
        tk.Misc.tkraise(self)


class StatsPageMixin:
    """统计页的构建、重绘调度、图片报告导出与两张图表绘制。"""

    def _build_stats(self):
        page = self.pages["stats"]
        s = theme.scale
        header = self._page_header(page, "趋势统计", periods=True)
        self._stats_export = ExportButton(header, "导出报告", self._export_stats_report)
        self._stats_export.pack(side="right", padx=(0, s(8)))
        self._stats_hint = tk.Label(header, text="悬停查看时长，点击柱形查看明细",
                                    font=theme.font(9), fg=theme.SUB, bg=theme.BG)
        header.bind("<Configure>", self._fit_stats_header, add="+")
        self._stats_banner = PageBanner(page, self._scene, ("clock", "trend", "calendar"))
        self._stats_banner.pack(fill="x", padx=s(theme.PAGE_MARGIN), pady=(0, s(theme.GAP)))
        self._stats_banner.set_metrics((("屏幕时间", "—"), ("高峰时段", "—"), ("活跃日均", "—")))
        self.stats_container = tk.Frame(page, bg=theme.BG)
        self.stats_container.pack(fill="both", expand=True, padx=s(theme.PAGE_MARGIN),
                                  pady=(0, s(20)))
        self._stats_loading = tk.Label(self.stats_container, text="正在生成图表…", bg=theme.BG,
                                       fg=theme.SUB, font=theme.font(10))
        self._stats_loading.place(relx=.5, rely=.4, anchor="center")
        self._stats_revision = None
        self._stats_data = {}
        self._stats_tips = {}
        self._stats_hover = {}
        self._stats_import = None
        self._stats_figs = None
        self._stats_canvases = []
        self._stats_frames = []
        self._stats_fixed_size = None
        self._stats_drawing = False
        self._stats_redraw_timer = None
        self.stats_container.bind("<Configure>", self._stats_on_configure)

    def _fit_stats_header(self, event):
        if event.width >= theme.scale(838):
            self._stats_hint.pack(side="left", padx=theme.scale(12))
        else:
            self._stats_hint.pack_forget()

    def _export_stats_report(self):
        self._stats_export.set_disabled(True)
        self.root.update_idletasks()
        try:
            from ..report import generate_today_chart, generate_week_chart

            now = datetime.now()
            start, end = self._period_bounds(now)
            out_dir = self.report_dir
            out_dir.mkdir(parents=True, exist_ok=True)
            stamp = f"{now:%Y%m%d_%H%M%S_%f}"
            if self.period == "本周":
                days = (now.date() - start.date()).days + 1
                paths = [generate_week_chart(self.db, out_dir / f"本周使用_{stamp}.png",
                                             days=days, now=now)]
            else:
                cutoff = now if self.period == "今日" else end - timedelta(microseconds=1)
                label = "今日" if self.period == "今日" else f"{start:%Y%m%d}"
                paths = [
                    generate_today_chart(self.db, out_dir / f"{label}使用_{stamp}.png", now=cutoff),
                    generate_week_chart(self.db, out_dir / f"近7天使用_{stamp}.png", now=cutoff),
                ]
            messagebox.showinfo("报告已导出", "\n".join(str(path) for path in paths), parent=self.root)
        except Exception as exc:  # noqa: BLE001
            self._log_error("export_report", exc)
            messagebox.showerror("导出失败", f"未能生成完整报告。\n{exc}")
        finally:
            self._stats_export.set_disabled(False)

    def _stats_on_configure(self, event):
        if event.width > 50 and event.height > 50:
            self._schedule_stats_draw(delay_ms=80)

    def _schedule_stats_draw(self, delay_ms=0):
        if self._closing or self._hidden_to_tray or self._stats_drawing or self.current_page != "stats":
            return
        if self._stats_redraw_timer:
            self.root.after_cancel(self._stats_redraw_timer)
            self._stats_redraw_timer = None
        if delay_ms:
            self._stats_redraw_timer = self.root.after(delay_ms, self._draw_stats)
        else:
            self._draw_stats()

    def _stats_key(self, now):
        start, end = self._period_bounds(now)
        first_day = start if self.period == "本周" else start - timedelta(days=6)
        return self.period, self.db.period_revision(first_day, end)

    def _refresh_stats_if_changed(self, now):
        if self._stats_redraw_timer or self._stats_drawing:
            return
        if self._stats_revision != self._stats_key(now):
            self._schedule_stats_draw(delay_ms=60)

    def _ensure_stats_canvases(self):
        if self._stats_figs is None:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure

            from ..report import setup_cjk_font

            setup_cjk_font()
            figs = [Figure(facecolor="white", dpi=theme.scale(100)) for _ in range(2)]
            for i, fig in enumerate(figs):
                frame = RoundedCard(self.stats_container, height=1)
                margin = theme.scale(theme.GAP // 2)
                frame.place(relwidth=1, rely=i / 2, relheight=.5, y=margin * i, height=-margin)
                canvas = FigureCanvasTkAgg(fig, master=frame)
                widget = canvas.get_tk_widget()
                widget.config(highlightthickness=0, bd=0, background=theme.CARD_BG)
                widget.place(x=theme.scale(14), y=theme.scale(12))
                widget.bind("<Map>", self._on_stats_canvas_map)
                widget.bind("<Motion>", lambda e, f=fig: self._stats_point(e, f))
                for event in ("<Leave>", "<Unmap>"):
                    widget.bind(event, lambda e, f=fig: self._hide_chart_tip(f, e.widget))
                widget.bind("<ButtonRelease-1>", lambda e, f=fig: self._stats_point(e, f, True))
                self._stats_tips[fig] = ChartTip(frame)
                self._stats_canvases.append(canvas)
                self._stats_frames.append(frame)
            self._stats_figs = figs
        return self._stats_figs, self._stats_canvases

    def _hide_chart_tip(self, fig, widget):
        if self._stats_hover.pop(fig, None) is not None:
            self._stats_tips[fig].place_forget()
            widget.delete("peak")
            widget.config(cursor="")

    def _stats_point(self, event, fig, open_record=False):
        if self._stats_drawing or fig not in self._stats_data or not fig.axes:
            return
        buckets, dates = self._stats_data[fig]
        ax = fig.axes[0]
        tip = self._stats_tips[fig]
        point = (event.x, event.widget.winfo_height() - event.y)
        x = ax.transData.inverted().transform(point)[0]
        index = round(x)
        if not (ax.bbox.contains(*point) and 0 <= index < len(buckets) and buckets[index]):
            self._hide_chart_tip(fig, event.widget)
            return
        if open_record:
            self._hide_chart_tip(fig, event.widget)
            if dates:
                self._open_records(day=dates[index])
            else:
                self._open_records(hour=index)
            return
        if self._stats_hover.get(fig) == index:
            return
        self._stats_hover[fig] = index
        event.widget.config(cursor="hand2")
        # TkAgg 画布上只移动一个刻度，不为每次鼠标移动重新绘制整个图。
        cx = ax.transData.transform((index, 0))[0]
        baseline = event.widget.winfo_height() - ax.bbox.y0
        event.widget.delete("peak")
        event.widget.create_line(cx-theme.scale(9), baseline, cx+theme.scale(9), baseline,
                                 fill=theme.ACCENT, width=theme.scale(3), capstyle="round", tags="peak")
        label = dates[index].strftime("%m 月 %d 日") if dates else f"{index:02}:00 – {index+1:02}:00"
        tip.show(label, buckets, index, ax, event.widget.winfo_width())

    def _on_stats_canvas_map(self, _event=None):
        """画布重新显示时（切页/重排），重新套用最近一次绘制的固定尺寸。"""
        if not self._stats_fixed_size:
            return
        fig_w, heights = self._stats_fixed_size
        factor = theme.factor()
        for i, canvas in enumerate(self._stats_canvases):
            fig_h = max(int(120 * factor), heights[i])
            try:
                canvas.get_tk_widget().config(width=fig_w, height=fig_h)
            except tk.TclError:
                pass

    def _chart_library_ready(self):
        """只在首次访问时预加载绘图库。工作线程不接触 Tk、图表对象或数据库。"""
        if self._stats_import is None:
            if "matplotlib.figure" in sys.modules:
                return True
            worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chart-import")
            self._stats_import = worker.submit(import_module, "matplotlib.figure")
            worker.shutdown(wait=False)
        if not self._stats_import.done():
            self._stats_redraw_timer = self.root.after(35, self._draw_stats)
            return False
        self._stats_import.result()
        self._stats_import = None
        return True

    def _draw_stats(self):
        self._stats_redraw_timer = None
        if self._closing or self._hidden_to_tray or self._stats_drawing or self.current_page != "stats":
            return
        if self.focus_view.visible:
            return
        self._stats_drawing = True
        try:
            if not self._chart_library_ready():
                return
            self._stats_export.set_disabled(False)
            self._draw_stats_impl()
        except Exception as exc:  # noqa: BLE001
            self._log_error("statistics", exc)
            self._stats_loading.config(text="无法生成图表，请检查数据目录中的日志")
            self._stats_loading.place(relx=.5, rely=.5, anchor="center")
            self._stats_loading.lift()
        finally:
            self._stats_drawing = False

    def _draw_stats_impl(self):
        figs, canvases = self._ensure_stats_canvases()
        # 尺寸直接来自可用空间。嵌套的 TkAgg 画布可能尚未映射，不以其初始 1×1 作依据。
        fig_w = self.stats_container.winfo_width() - theme.scale(28)
        total_h = self.stats_container.winfo_height()
        margin = theme.scale(theme.GAP // 2) + theme.scale(24)
        heights = ((total_h + 1) // 2 - margin, total_h // 2 - margin)
        if fig_w < theme.scale(300) or min(heights) < theme.scale(100):
            return
        now = datetime.now()
        revision = self._stats_key(now)
        size = (fig_w, heights)
        if size == self._stats_fixed_size and self._stats_revision == revision:
            return
        self._stats_loading.place_forget()
        self._stats_fixed_size = size
        for fig, canvas, height in zip(figs, canvases, heights, strict=True):
            self._hide_chart_tip(fig, canvas.get_tk_widget())
            fig.set_size_inches(fig_w / fig.dpi, height / fig.dpi, forward=False)
            canvas.get_tk_widget().config(width=fig_w, height=height)
        self._draw_hourly(figs[0], now)
        self._draw_week(figs[1], now)
        self._update_stat_metrics(self._stats_data[figs[0]][0], self._stats_data[figs[1]][0])
        for canvas in canvases:
            canvas.draw_idle()
        self._stats_revision = revision

    def _update_stat_metrics(self, hours, days):
        usage = [sum(bucket.values()) for bucket in hours]
        total = sum(usage)
        peak = usage.index(max(usage))
        label = f"{peak:02}:00–{peak + 1:02}:00" if total else "—"
        active = [seconds for bucket in days if (seconds := sum(bucket.values())) > 0]
        average = short_duration(sum(active) / len(active)) if active else "—"
        period = self.period if self.period in ("今日", "昨日", "本周") else "当日"
        window = "本周" if self.period == "本周" else "近 7 天"
        self._stats_banner.set_metrics(((f"{period}使用", short_duration(total)),
                                        ("高峰时段", label), (f"{window}活跃日均", average)))

    def _hourly_usage(self, start, end):
        return self.db.hourly_usage_between(start, end)

    def _draw_hourly(self, fig, now=None):
        start, end = self._period_bounds(now or datetime.now())
        self._draw_stacks(fig, self._hourly_usage(start, end))

    def _draw_week(self, fig, now=None):
        start, end = self._period_bounds(now or datetime.now())
        first = start if self.period == "本周" else start - timedelta(days=6)
        dates = [first.date() + timedelta(days=i) for i in range(7)]
        daily = self.db.daily_categories_between(first, end)
        buckets = [daily.get(day.isoformat(), {}) for day in dates]
        self._draw_stacks(fig, buckets, dates)

    def _draw_stacks(self, fig, buckets, dates=None):
        """共用柱段、数值标注和平均线。标题与图例放在绘图区外，窄窗分两行。"""
        from matplotlib.lines import Line2D
        from matplotlib.patches import Rectangle
        from matplotlib.ticker import MaxNLocator

        if hasattr(self, "_stats_data"):
            self._stats_data[fig] = (buckets, dates)
        fig.clear()
        ax = fig.add_subplot(111)
        categories = ("应用", "网站", "游戏", "系统")
        hourly = dates is None
        unit, unit_name = chart_unit(buckets, hourly)
        totals = [sum(bucket.get(cat, 0) for cat in categories) / unit for bucket in buckets]
        maximum = max(totals)
        active = sum(v > 0 for v in totals)

        period = getattr(self, "period", "今日")
        if hourly:
            name = period if period in ("今日", "昨日", "本周") else "当日"
            title = f"{name}分时"
            ax.set_xticks(range(0, 24, 3))
            ax.set_xticklabels([f"{h:02}:00" for h in range(0, 24, 3)])
        else:
            title = "本周分布" if period == "本周" else "近 7 天"
            ax.set_xticks(range(len(dates)))
            ax.set_xticklabels([day.strftime("%m/%d") for day in dates])

        width, height = fig.get_size_inches()
        narrow = width < 7.5
        top_margin = .68 if narrow else .5
        fig.subplots_adjust(left=min(.12, .46 / width), right=.982,
                            top=1 - min(.45, top_margin / height),
                            bottom=min(.26, .32 / height))
        # 单位放入横排标题，避免在纵轴旁竖排中文。
        fig.add_artist(Rectangle((.008, 1-.227/height), .04/width, .166/height,
                                 transform=fig.transFigure, fc=theme.ACCENT, ec="none"))
        fig.suptitle(title, x=.008+.14/width, y=1-.034/height, ha="left",
                     fontsize=11.5, color=theme.TEXT_TITLE, fontweight="bold")
        subtitle = f"（{unit_name}）"
        if not hourly and period != "本周" and active:
            subtitle += f"    合计 {short_duration(sum(totals)*unit)}"
        fig.text(.008+(.74 if title == "近 7 天" else .82)/width, 1-.065/height, subtitle, ha="left", va="top",
                 fontsize=9, color=theme.SUB)
        ax.set_xlim(-0.55, len(buckets) - 0.45)
        ax.set_ylim(0, maximum * (1.32 if height < 2 else 1.21) if maximum > 0 else 1)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=3 if height < 2.6 else 4,
                                               integer=maximum > 3, steps=(1, 2, 2.5, 5, 10)))
        ax.tick_params(colors=theme.SUB, labelsize=8.5, length=0, pad=6)
        ax.grid(axis="y", linestyle=(0, (3, 4)), color=theme.BORDER, linewidth=.7)
        ax.set_axisbelow(True)
        for side, spine in ax.spines.items():
            spine.set_visible(side == "bottom")
            spine.set_color(theme.BORDER)
        if dates:
            for i, tick in enumerate(ax.get_xticklabels()):
                if not buckets[i]:
                    tick.set_color("#A3A5B7")
                elif period != "本周" and i == len(dates)-1:
                    tick.set_color(theme.ACCENT)
                    tick.set_weight("bold")

        # 柱段圆角按像素换算，必须先设置坐标范围。
        for x, bucket in enumerate(buckets):
            values = [(cat, bucket[cat] / unit) for cat in categories if bucket.get(cat, 0) > 0]
            bottom = 0.0
            for i, (category, value) in enumerate(values):
                self._add_bar_segment(ax, x, bottom, .57 if hourly else .44, value,
                                      theme.CATEGORY_META[category][1],
                                      top=i == len(values) - 1, bottom=i == 0, radius_px=fig.dpi * .06)
                bottom += value
            if totals[x] > 0 and not (narrow and hourly):
                label = f"{totals[x]:.0f}" if hourly else f"{totals[x]:.1f}"
                if float(label) == 0:
                    label = "<1" if hourly else "<0.1"
                ax.text(x, totals[x] + maximum * 0.02, label, ha="center", va="bottom",
                        fontsize=8, color=theme.TEXT, bbox={"fc": "white", "ec": "none", "pad": 0.4})

        handles = [Line2D([], [], marker="o", markersize=6.5, linestyle="none",
                          color=theme.CATEGORY_META[c][1], label=c) for c in categories]
        if active:
            avg = sum(totals) / active
            value = f"{avg:.1f}" if avg >= .05 else "<0.1"
            label = f"{'时段' if hourly else '活跃日'}平均 {value} {unit_name}"
            ax.axhline(avg, color="#877DBE", linestyle=(0, (4, 3)), linewidth=1.05)
            handles.append(Line2D([], [], color="#877DBE", linestyle="--", label=label))
        else:
            ax.grid(False)
            ax.set_yticks([])
            hint = "该时段还没有使用记录" if hourly else "这几天还没有使用记录"
            ax.text(.5, .5, hint, ha="center", va="center", fontsize=10,
                    transform=ax.transAxes, color=theme.SUB,
                    bbox={"boxstyle": "round,pad=.6", "fc": theme.BG, "ec": "none"})
        legend_y = 1 - (.31 if narrow else .024) / height
        fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.98, legend_y),
                   ncol=len(handles), fontsize=9, labelcolor=theme.TEXT, frameon=False,
                   borderaxespad=0, borderpad=.2, handletextpad=.45, handlelength=1, columnspacing=1.3)

    def _add_bar_segment(self, ax, x, y0, width, height, color,
                         top=False, bottom=False, radius_px=5):
        """柱段：整柱外轮廓做小的四分之一圆倒角；内部交界保持直角。"""
        if height <= 0.01:
            return
        from matplotlib.patches import FancyBboxPatch

        _ensure_roundtop_style()
        try:
            xlim = ax.get_xlim()
            ylim = ax.get_ylim()
            fig = ax.figure
            fig_w, fig_h = fig.get_size_inches()
            dpi = fig.dpi
            sp = fig.subplotpars
            axes_w = fig_w * dpi * (sp.right - sp.left)
            axes_h = fig_h * dpi * (sp.top - sp.bottom)
            px_x = axes_w / max(1e-6, xlim[1] - xlim[0])
            px_y = axes_h / max(1e-6, ylim[1] - ylim[0])
            mutation_aspect = px_x / px_y
            r_data = min(radius_px / max(1e-6, px_x), width / 2, height / (2 * mutation_aspect))
        except Exception:  # noqa: BLE001
            mutation_aspect = 1.0
            r_data = radius_px
        if top and bottom:
            boxstyle = f"round,pad=0,rounding_size={r_data}"
        elif top:
            boxstyle = f"roundtop,pad=0,rounding_size={r_data}"
        elif bottom:
            boxstyle = f"roundbottom,pad=0,rounding_size={r_data}"
        else:
            boxstyle = "square,pad=0"
        box = FancyBboxPatch(
            (x - width / 2.0, y0), width, height,
            boxstyle=boxstyle,
            mutation_aspect=mutation_aspect,
            facecolor=color, edgecolor="none",
        )
        ax.add_patch(box)
