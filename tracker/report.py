"""生成纯本地的 PNG 日报与多日趋势报告。无窗口依赖，不展示网页或窗口标题。"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import matplotlib
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Ellipse, FancyBboxPatch
from matplotlib.ticker import MaxNLocator

from . import theme
from .db import UsageDB
from .utils import chart_unit, ellipsize, fmt_date, short_duration

_CJK_FONTS = ("Microsoft YaHei", "SimHei", "PingFang SC", "Noto Sans CJK SC",
              "Source Han Sans SC", "WenQuanYi Micro Hei")
_PROCESS_COLORS = ("#385ACE", "#15A29C", "#8356D5", "#E59645", "#D66187", "#509DD4")
_WIDTH, _HEIGHT = 1200, 760


def setup_cjk_font():
    """设置中文字体，返回实际使用的字体名。"""
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in _CJK_FONTS:
        if name in installed:
            matplotlib.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            matplotlib.rcParams["axes.unicode_minus"] = False
            return name
    return None


def _totals(buckets):
    totals = Counter()
    for bucket in buckets:
        totals.update(bucket)
    return totals


def _box(x, y, w, h):
    """设计坐标左上为原点，转换为 Matplotlib 使用的图形比例。"""
    return x / _WIDTH, 1 - (y + h) / _HEIGHT, w / _WIDTH, h / _HEIGHT


class _Report:
    def __init__(self, start, end, hourly):
        setup_cjk_font()
        self.fig = Figure(figsize=(_WIDTH / 100, _HEIGHT / 100), facecolor=theme.BG, dpi=160)
        self.canvas = FigureCanvasAgg(self.fig)
        self.start = start
        self.end = end
        self.hourly = hourly
        date = fmt_date(end, include_year=True)
        if not hourly:
            date = f"{fmt_date(start, include_year=True)}  –  {date}"
        self.text(38, 30, "FOCUS TIME     /     屏幕时间", 9, theme.ACCENT, bold=True)
        self.text(36, 68, "每日使用报告" if hourly else "使用趋势报告", 20, bold=True)
        self.text(1164, 62, date, 11, theme.TEXT, align="right")
        self.panel(36, 106, 478, 272)
        self.panel(530, 106, 634, 272)
        self.panel(36, 394, 1128, 316)
        self.text(38, 734, "总时长包含系统记录。网站时长计入对应浏览器进程。", 9, theme.SUB)
        self.text(1162, 734, f"截至  {end:%Y-%m-%d  %H:%M}", 9, theme.SUB, align="right")

    def text(self, x, y, label, size=10, color=theme.TEXT_TITLE, *, bold=False, align="left"):
        return self.fig.text(x / _WIDTH, 1 - y / _HEIGHT, label, fontsize=size, color=color,
                             fontweight="bold" if bold else "normal", va="center", ha=align,
                             parse_math=False)

    def panel(self, x, y, w, h):
        x0, y0, width, height = _box(x, y, w, h)
        patch = FancyBboxPatch((x0, y0), width, height, transform=self.fig.transFigure,
                               boxstyle="round,pad=0,rounding_size=0.014",
                               mutation_aspect=_WIDTH / _HEIGHT, zorder=-2,
                               fc="white", ec=theme.BORDER, linewidth=.7)
        self.fig.add_artist(patch)

    def dot(self, x, y, color, diameter=9):
        self.fig.add_artist(Ellipse((x / _WIDTH, 1-y / _HEIGHT), diameter / _WIDTH,
                                    diameter / _HEIGHT, facecolor=color, edgecolor="none"))

    def summary(self, buckets):
        usage = _totals(buckets)
        total = sum(usage.values())
        self.text(62, 141, "分类占比", 12, bold=True)
        colors = [info[1] for info in theme.CATEGORY_META.values()]
        values = [usage[category] for category in theme.CATEGORY_META]
        ax = self.fig.add_axes(_box(42, 151, 207, 207))
        ax.pie(values if sum(values) else [1], colors=colors if sum(values) else [theme.TRACK_BG],
               startangle=90, counterclock=False,
               wedgeprops={"width": .18, "edgecolor": "white", "linewidth": 1.6})
        self.text(145, 239, "总时长", 9, theme.SUB, align="center")
        self.text(145, 265, short_duration(total), 10 if total >= 360000 else 11,
                  bold=True, align="center")
        for i, (category, (_, color)) in enumerate(theme.CATEGORY_META.items()):
            y = 190 + i * 42
            self.dot(270, y, color, 10)
            self.text(285, y, category, 10, theme.TEXT)
            self.text(427, y, short_duration(usage[category]), align="right")
            pct = usage[category] / total if total else 0.0
            self.text(487, y, "<1%" if 0 < pct < .005 else f"{pct:.0%}",
                      9, theme.SUB, align="right")

    def stacks(self, box, buckets, keys, colors, hourly=False):
        ax = self.fig.add_axes(_box(*box))
        ax.set_axisbelow(True)
        count = len(buckets)
        xs = list(range(count))
        unit, _ = chart_unit(buckets, hourly)
        totals = [sum(bucket.values()) / unit for bucket in buckets]
        peak = max(totals, default=0)
        if peak <= 0:
            ax.axis("off")
            ax.text(.5, .55, "所选时段暂无记录", transform=ax.transAxes,
                    ha="center", va="center", fontsize=11, color=theme.SUB)
            return
        base = [0.0] * count
        for key, color in zip(keys, colors, strict=True):
            heights = [bucket.get(key, 0.0) / unit for bucket in buckets]
            ax.bar(xs, heights, bottom=base, width=.65 if hourly else .51, color=color)
            base = [v + b for v, b in zip(heights, base, strict=True)]
        ticks = list(range(0, count, 3 if hourly else max(1, (count + 7) // 8)))
        if hourly:
            labels = [f"{i:02}:00" for i in ticks]
        else:
            labels = [(self.start + timedelta(days=i)).strftime("%m-%d") for i in ticks]
        ax.set_xticks(ticks, labels)
        ax.set_xlim(-.7, count-.3)
        ax.set_ylim(0, peak * 1.25)
        ax.yaxis.set_major_locator(MaxNLocator(4, min_n_ticks=2))
        ax.tick_params(colors=theme.SUB, labelsize=8, length=0, pad=6)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.grid(axis="y", color=theme.BORDER, linestyle="--", linewidth=.6)
        if count <= 24:
            for i, value in enumerate(totals):
                if value > 0:
                    text = f"{value:.0f}" if hourly else f"{value:.1f}"
                    if float(text) == 0:
                        text = "<1" if hourly else "<0.1"
                    ax.text(i, value + peak * .035, text, ha="center", va="bottom",
                            color=theme.TEXT, fontsize=8)

    def timeline(self, buckets):
        _, unit = chart_unit(buckets, self.hourly)
        suffix = ("每小时使用" if self.hourly else "每日使用") + f"  /  {unit}"
        self.text(556, 141, suffix, 12, bold=True)
        values = [sum(bucket.values()) for bucket in buckets]
        if any(values):
            peak = values.index(max(values))
            slot = (f"{peak:02}:00 – {peak+1:02}:00" if self.hourly else
                    fmt_date(self.start + timedelta(days=peak)))
            self.text(1138, 141, f"高峰   {slot}", 9, theme.SUB, align="right")
        self.stacks((591, 173, 544, 156), buckets, list(theme.CATEGORY_META),
                    [info[1] for info in theme.CATEGORY_META.values()], self.hourly)

    def _label(self, value, size, max_width):
        """限制长进程名在本列宽度内。"""
        font = font_manager.FontProperties(size=size)
        renderer = self.canvas.get_renderer()
        pixels = max_width * self.fig.dpi / 100
        label = " ".join(value.split()) or "未知进程"
        return ellipsize(label, pixels, lambda t: renderer.get_text_width_height_descent(t, font, False)[0])

    def ranking(self, processes, top_n):
        totals = _totals(processes)
        ranking = totals.most_common(top_n)
        self.text(62, 432, "进程使用排行", 12, bold=True)
        if not ranking:
            self.text(600, 553, "记录应用使用时间后，这里会显示进程排行", 11, theme.SUB, align="center")
            return
        self.text(1137, 432, f"前 {len(ranking)} 项   /   共 {len(totals)} 个进程", 9,
                  theme.SUB, align="right")
        total = sum(totals.values())
        peak = ranking[0][1]
        rows = max(5, (len(ranking) + 1) // 2)
        for i, (process, seconds) in enumerate(ranking):
            column, row = divmod(i, rows)
            x, y = 62 + column * 555, 480 + row * (210 / rows)
            self.text(x, y, f"{i+1:02}", 9, theme.SUB)
            self.text(x+35, y, self._label(process, 10, 160), 10, theme.TEXT)
            self.text(x+457, y, short_duration(seconds), 9, align="right")
            pct = seconds / total if total else 0.0
            self.text(x+515, y, "<1%" if 0 < pct < .005 else f"{pct:.0%}",
                      9, theme.SUB, align="right")
            for width, color in ((1.0, theme.TRACK_BG), (seconds/peak if peak else 0, theme.ACCENT)):
                if width:
                    self.fig.add_artist(FancyBboxPatch(
                        ((x+208) / _WIDTH, 1-(y+3) / _HEIGHT), max(6, 146*width) / _WIDTH, 6 / _HEIGHT,
                        transform=self.fig.transFigure, boxstyle="round,pad=0,rounding_size=.0025",
                        mutation_aspect=_WIDTH/_HEIGHT, fc=color, ec="none"))

    def process_trend(self, processes, top_n):
        _, unit = chart_unit(processes)
        self.text(62, 428, f"进程使用趋势  /  {unit}", 12, bold=True)
        totals = _totals(processes)
        names = [proc for proc, _ in totals.most_common(top_n)]
        colors = [_PROCESS_COLORS[i % len(_PROCESS_COLORS)] for i in range(len(names))]
        if len(names) < len(totals):
            names.append(None)
            colors.append("#C4CFDF")
            for bucket in processes:
                bucket[None] = sum(sec for name, sec in bucket.items() if name not in names)
                for name in list(bucket):
                    if name not in names:
                        del bucket[name]
        step = 1060 / max(1, len(names))
        for i, (key, color) in enumerate(zip(names, colors, strict=True)):
            self.dot(68 + i*step, 465, color)
            self.text(81 + i*step, 465, self._label(key or "其他", 9, step - 25), 9, theme.TEXT)
        self.stacks((100, 491, 1033, 172), processes, names, colors)

    def save(self, output_path):
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = NamedTemporaryFile(dir=path.parent, suffix=".png", delete=False)
        try:
            with temp:
                self.canvas.print_png(temp, metadata={"Software": "Focus Time"})
            Path(temp.name).replace(path)
        finally:
            self.fig.clear()
            Path(temp.name).unlink(missing_ok=True)
        return output_path


def generate_today_chart(db: UsageDB, output_path, top_n: int = 10, *, now=None):
    """生成含分类、小时分布和进程排行的日报。"""
    end = now or datetime.now()
    start = end.replace(hour=0, minute=0, second=0, microsecond=0)
    categories, processes = db.report_breakdown(start, end, hourly=True)
    report = _Report(start, end, hourly=True)
    report.summary(categories)
    report.timeline(categories)
    report.ranking(processes, top_n)
    return report.save(output_path)


def generate_week_chart(db: UsageDB, output_path, days: int = 7, top_n: int = 6, *, now=None):
    """生成含分类、每日分布和主要进程趋势的多日报告。"""
    if days < 1:
        raise ValueError("统计天数必须大于零")
    end = now or datetime.now()
    start = end.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    categories, processes = db.report_breakdown(start, end, hourly=False)
    report = _Report(start, end, hourly=False)
    report.summary(categories)
    report.timeline(categories)
    report.process_trend(processes, top_n)
    return report.save(output_path)
