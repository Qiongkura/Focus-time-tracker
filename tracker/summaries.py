"""从按时间倒序读取的会话生成概览、分类与站点排行。"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from .utils import clean_site_text, normalize_site_key


def desktop_ranking(rows) -> list[dict]:
    """每个进程只展示一次，合计两类时长，取占时最长的分类。"""
    apps = {}
    for process, category, seconds in rows:
        item = apps.get(process)
        if item is None:
            apps[process] = {"process": process, "category": category, "seconds": seconds}
        else:
            # 输入已按进程和分类聚合，每个进程最多有应用、游戏两条。
            if seconds > item["seconds"]:
                item["category"] = category
            item["seconds"] += seconds
    return sorted(apps.values(), key=lambda item: item["seconds"], reverse=True)


class SiteTotals:
    """先读最新的会话，同一个原始站点名在一次汇总中只清洗一次。"""

    def __init__(self):
        self._by_site = {}
        self._by_key = {}

    def add(self, site: str, title: str, url: str, seconds: float) -> None:
        item = self._by_site.get(site)
        if item is None:
            key = normalize_site_key(site) or "网页"
            item = self._by_key.setdefault(key, {
                "site": clean_site_text(site) or site, "seconds": 0.0,
                "count": 0, "title": "", "url": "",
            })
            if "." in key and " " not in key:
                item["site"] = key
            self._by_site[site] = item
        item["seconds"] += seconds
        item["count"] += 1
        if title and not item["title"]:
            item["title"] = clean_site_text(title) or title
            item["url"] = url

    def ranking(self) -> list[dict]:
        return sorted(self._by_key.values(), key=lambda item: item["seconds"], reverse=True)


def summarize_period(rows, *, include_hours: bool) -> dict:
    """在同一次遍历中累计分类、桌面进程和网站，保证三者来自同一份数据。"""
    desktop = defaultdict(float)
    sites = SiteTotals()
    categories = {}
    days = {}
    hours = [{} for _ in range(24)]
    for category, process, site, title, url, seconds, stamp in rows:
        day = days.setdefault(stamp[:10], {})
        day[category] = day.get(category, 0.0) + seconds
        if include_hours:
            for hour, part in hourly_parts(datetime.fromisoformat(stamp), seconds):
                bucket = hours[hour.hour]
                bucket[category] = bucket.get(category, 0.0) + part
        if category not in categories:
            categories[category] = {"seconds": 0.0, "count": 0}
        categories[category]["seconds"] += seconds
        categories[category]["count"] += 1
        if category in ("应用", "游戏"):
            desktop[process, category] += seconds
        elif category == "网站" and site:
            sites.add(site, title, url, seconds)

    # 先按进程和分类排序，时长相同的情况与 SQLite GROUP BY 的展示顺序一致。
    totals = [(proc, cat, desktop[proc, cat]) for proc, cat in sorted(desktop)]
    by_category = {"应用": [], "游戏": []}
    for proc, cat, seconds in sorted(totals, key=lambda row: row[2], reverse=True):
        by_category[cat].append({"process": proc, "category": cat, "seconds": seconds})
    return {"apps": desktop_ranking(totals), "by_category": by_category,
            "sites": sites.ranking(), "cats": categories, "days": days, "hours": hours}


def hourly_parts(start: datetime, seconds: float):
    """按整点切分，采用实际记录的时长，避免秒精度时间戳相减丢掉小数。"""
    hour = start.replace(minute=0, second=0, microsecond=0)
    # 大多数 checkpoint 都在一个小时内，直接交出原始时长。
    remaining = 3600 - (start.minute * 60 + start.second + start.microsecond / 1_000_000)
    while seconds > remaining:
        yield hour, remaining
        seconds -= remaining
        hour += timedelta(hours=1)
        remaining = 3600
    yield hour, seconds


def combine_parts(group, parts):
    """从匹配的片段中重算时长与代表标题，避免搜索命中一个标题却计入整个小时。"""
    best = max(parts, key=lambda p: p["best"])
    return {
        **group, "parts": parts, "process": best["process"], "title": best["title"],
        "site": best["site"], "best": best["best"],
        "seconds": sum(p["seconds"] for p in parts),
        "count": sum(p["count"] for p in parts),
        "start": max(p["start"] for p in parts), "end": max(p["end"] for p in parts),
    }


def group_sessions(rows, fallback_end: datetime) -> list[dict]:
    """按小时、分类和进程或网站合并。输入可以是游标，无需先加载所有会话。"""
    groups = {}
    site_keys = {}
    for row in rows:
        try:
            start = datetime.fromisoformat(row["start"])
        except (TypeError, ValueError):
            start = fallback_end
        process, category, site = row["process"], row["category"], row["site"]
        identity = process
        if category == "网站" and site:
            if site not in site_keys:
                site_keys[site] = normalize_site_key(site) or site
            identity = site_keys[site]
        for hour, seconds in hourly_parts(start, float(row["duration"] or 0)):
            key = (identity, hour, category)
            item = groups.get(key)
            if item is None:
                item = {"identity": identity, "category": category, "hour": hour, "parts": {}}
                groups[key] = item
            # 同一小时内相同标题的连续保存片段合并，保留较短标题用于搜索。
            title = row["title"] or ""
            slot = (process, title, site)
            part = item["parts"].get(slot)
            if part is None:
                part = {
                    "process": process, "title": title, "site": site or "",
                    "start": max(start, hour).isoformat(),
                    "end": min(row["end"], (hour + timedelta(hours=1)).isoformat()),
                    "seconds": 0.0, "count": 0, "best": 0.0,
                }
                item["parts"][slot] = part
            part["seconds"] += seconds
            part["count"] += 1
            part["best"] = max(part["best"], seconds)
    totals = (combine_parts(g, tuple(g["parts"].values())) for g in groups.values())
    return sorted(totals, key=lambda g: (g["start"], -g["seconds"]), reverse=True)
