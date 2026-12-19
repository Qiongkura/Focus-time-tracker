"""站点清洗、日期与时长格式化。"""
from __future__ import annotations

import re
from datetime import date

_ZERO_WIDTH = "".join(chr(c) for c in (0x200B, 0x200C, 0x200D, 0xFEFF))
# 多标签窗口标题：从“和另外 N 个页面”开始全部去掉（N 不同不应算不同网站）
_TAB_SUFFIX_RE = re.compile(r"\s*和另外\s*\d+\s*个页面.*$")
# 尾部浏览器名 / 个人 后缀（容忍中间有零宽空格）
_BROWSER_SUFFIX_RE = re.compile(
    r"\s*[-—|·]\s*(?:个人\s*)?(?:谷歌 ?chrome|google chrome|microsoft ?edge|microsoft|"
    r"edge|chrome|firefox|mozilla firefox|brave|vivaldi|opera|arc|qq浏览器|360极速浏览器|"
    r"360安全浏览器|网页|internet explorer)\s*$",
    re.IGNORECASE,
)
_PERSONAL_SUFFIX_RE = re.compile(r"\s*[-—|·]\s*个人\s*$")


def clean_site_text(text: str) -> str:
    """去掉浏览器多标签/后缀噪音，保留可读文本（不改大小写）。"""
    t = (text or "").strip()
    t = "".join(ch for ch in t if ch not in _ZERO_WIDTH)
    t = _TAB_SUFFIX_RE.sub("", t)
    t = re.sub(r"\s*和另外\s*$", "", t)  # 被截断只剩“和另外”的尾巴
    t = _BROWSER_SUFFIX_RE.sub("", t)
    t = _PERSONAL_SUFFIX_RE.sub("", t)
    t = re.sub(r"\s+", " ", t).strip()
    # 多标签后缀去掉后可能留下悬空的分隔符（如 "页面A -"）
    t = re.sub(r"\s*[-—|·]\s*$", "", t).strip()
    return t


def normalize_site_key(text: str) -> str:
    """站点分组 key：小写、去后缀噪音、URL 只保留主机名、去掉 www.。"""
    t = clean_site_text(text).lower()
    if "://" in t:
        t = t.split("://", 1)[1].split("/", 1)[0]
    elif "/" in t and "." in t.split("/", 1)[0]:
        t = t.split("/", 1)[0]
    t = t.split("?", 1)[0].split("#", 1)[0]
    if t.startswith("www."):
        t = t[4:]
    return t.strip(" .-_")


def fmt_date(value: date, *, include_year: bool = False) -> str:
    """直接格式化数字，避免英文 Windows 的 strftime 无法编码中文。"""
    month_day = f"{value.month:02d} 月 {value.day:02d} 日"
    return f"{value.year:04d} 年 {month_day}" if include_year else month_day


def fmt_duration(seconds: float) -> str:
    """把秒数格式化为“x小时y分”的中文可读形式。"""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}小时{m}分"
    if m:
        return f"{m}分{s}秒"
    return f"{s}秒"


def fmt_hms(seconds: float) -> str:
    """把秒数格式化为 HH:MM:SS。"""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def fmt_minsec(seconds: float) -> str:
    """把秒数格式化为“X分钟X秒 / X小时X分钟”。"""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}小时{m}分钟"
    if m:
        return f"{m}分钟{s}秒"
    return f"{s}秒"


def short_duration(seconds: float) -> str:
    """图表和紧凑列表使用的易读格式，省略为零的末尾单位。"""
    if 0 < seconds < .5:
        return "<1 秒"
    hours, rem = divmod(round(seconds), 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} 小时 {minutes} 分" if minutes else f"{hours} 小时"
    if minutes:
        return f"{minutes} 分 {secs} 秒" if secs else f"{minutes} 分钟"
    return f"{secs} 秒"


def ellipsize(text, max_width, measure):
    """使用当前渲染器的实际字宽，按二分查找截断过长的标签。"""
    if measure(text) <= max_width:
        return text
    left, right = 0, len(text)
    while left < right:
        mid = (left + right + 1) // 2
        if measure(text[:mid] + "…") <= max_width:
            left = mid
        else:
            right = mid - 1
    return text[:left].rstrip() + "…"


def chart_unit(buckets, hourly=False):
    """选择柱图单位，避免短记录被显示成 0.0 小时。"""
    peak = max((sum(bucket.values()) for bucket in buckets), default=0.0)
    if 0 < peak < 60:
        return 1, "秒"
    if hourly or 0 < peak < 3600:
        return 60, "分钟"
    return 3600, "小时"
