"""SQLite 存储：会话记录与聚合查询。"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .browser import BROWSER_PROCESSES
from .config import project_root
from .csv_export import write_csv
from .privacy import UrlPolicy
from .summaries import SiteTotals, desktop_ranking, group_sessions, hourly_parts, summarize_period

# schema 版本：改动 sessions 结构或分类回填逻辑时 +1。
# 只有版本变化（首次建库 / 升级）才触发全量回填，见 _migrate。
_SCHEMA_VERSION = 4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    process TEXT NOT NULL,
    exe_path TEXT NOT NULL DEFAULT '',
    window_title TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '应用',
    site TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    duration REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_time);
CREATE INDEX IF NOT EXISTS idx_sessions_process ON sessions(process);
"""

_METADATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_EXTRA_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_sessions_category ON sessions(category);
CREATE INDEX IF NOT EXISTS idx_sessions_site ON sessions(site);
-- 组合索引：GUI 的聚合查询固定是「start_time 区间 + 分类/进程过滤」，
-- 只有单列索引时仍需回表过滤，组合索引可以直接定位区间
CREATE INDEX IF NOT EXISTS idx_sessions_start_category ON sessions(start_time, category);
CREATE INDEX IF NOT EXISTS idx_sessions_start_process ON sessions(start_time, process);
"""

_BROWSER_PROCESSES = tuple(sorted(BROWSER_PROCESSES))


def _bounds(start: datetime, end: datetime) -> tuple[str, str]:
    return start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds")


def _split_by_day(start: datetime, end: datetime):
    """跨天的会话按天拆分为多段。"""
    parts = []
    cur = start
    while cur < end:
        next_midnight = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        seg_end = min(end, next_midnight)
        if seg_end > cur:
            parts.append((cur, seg_end))
        cur = seg_end
    return parts


def _check_distinct_files(source: Path, target: Path) -> None:
    if target.exists() and source.samefile(target):
        raise ValueError("源文件和目标文件不能是同一个数据库")


@contextmanager
def _validated_backup(source: Path):
    """校验与后续读取共用同一个只读快照，避免检查后源文件变化。"""
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        src.execute("BEGIN")
        # 兼容可由 _migrate 补充 category、site、url 的旧版库。
        columns = {r[1] for r in src.execute("PRAGMA table_info(sessions)")}
        required = {"id", "process", "exe_path", "window_title", "start_time", "end_time", "duration"}
        if not required.issubset(columns):
            raise ValueError("备份缺少必要的会话字段")
        if src.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("备份未通过 SQLite 完整性检查")
        count = src.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        yield src, columns, count


def inspect_backup(source: Path) -> tuple[int, str, str]:
    """供恢复确认框展示备份内的记录数和日期范围。恢复时另行校验。"""
    with _validated_backup(Path(source)) as (src, _, count):
        first, last = src.execute(
            "SELECT MIN(start_time), MAX(start_time) FROM sessions"
        ).fetchone()
        return count, (first or "")[:10], (last or "")[:10]


def restore_backup(source: Path, target: Path) -> int:
    """离线恢复整个数据库，调用方负责在操作期间持有采集锁。"""
    source, target = Path(source), Path(target)
    _check_distinct_files(source, target)
    with _validated_backup(source) as (src, _, count):
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target)) as dest:
            src.backup(dest)
        return count


class UsageDB:
    def __init__(self, db_path: Path, url_policy: UrlPolicy | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # URL 落库策略：默认去掉 query/fragment，避免搜索词与临时 token 落盘
        self.url_policy = url_policy or UrlPolicy()
        # check_same_thread=False：监控线程写、GUI 线程读
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.executescript(_SCHEMA)
        self._lock = threading.Lock()
        self._migrate()
        self.conn.executescript(_EXTRA_INDEXES)
        self.conn.commit()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self._lock:
            self.conn.close()

    def _migrate(self):
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(sessions)").fetchall()}
        if "category" not in cols:
            self.conn.execute("ALTER TABLE sessions ADD COLUMN category TEXT NOT NULL DEFAULT '应用'")
        if "site" not in cols:
            self.conn.execute("ALTER TABLE sessions ADD COLUMN site TEXT NOT NULL DEFAULT ''")
        if "url" not in cols:
            self.conn.execute("ALTER TABLE sessions ADD COLUMN url TEXT NOT NULL DEFAULT ''")

        self.conn.executescript(_METADATA_SCHEMA)

        if self._get_meta_int("schema_version", 0) < _SCHEMA_VERSION:
            # 首次建库 / 版本升级：只有这一次需要全量回填
            self._reclassify_all()
            self._set_meta("schema_version", str(_SCHEMA_VERSION))
        else:
            # 常规启动：规则文件没变就完全跳过，不再每次扫全表
            self._reclassify_if_rules_changed()
        self.conn.commit()

    def _reclassify_all(self):
        """全量回填：浏览器会话分类、游戏规则、手动覆盖。"""
        marks = ",".join("?" * len(_BROWSER_PROCESSES))
        self.conn.execute(
            "UPDATE sessions SET category='网站' WHERE category='应用' AND site='' "
            f"AND lower(process) IN ({marks})",
            _BROWSER_PROCESSES,
        )
        self._backfill_games()
        self._apply_overrides()
        # 同时记下当前文件指纹：否则下次启动会误判为「规则变了」再全量跑一遍
        self._set_meta("classification_stamp", self._classification_stamp())

    def _reclassify_if_rules_changed(self):
        """游戏规则或手动覆盖文件变化时才重新分类。

        历史数据积累到几十万条以后，每次启动都全表跑一遍 ``is_game()`` 会让
        启动时间随使用时长线性增长。这里用文件指纹把「规则没变」的情况直接
        跳过——正常启动只读两个文件的 stat，不碰 sessions 表。
        """
        stamp = self._classification_stamp()
        if stamp == self._get_meta("classification_stamp", ""):
            return
        self._backfill_games()
        self._apply_overrides()
        self._set_meta("classification_stamp", stamp)

    @staticmethod
    def _file_stamp(path: Path) -> str:
        try:
            st = path.stat()
        except OSError:
            return ""
        return f"{st.st_mtime_ns}:{st.st_size}"

    def _classification_stamp(self) -> str:
        from .games import GAME_RULES_FILENAME
        from .overrides import OVERRIDES_FILENAME

        root = project_root()
        return "|".join((
            self._file_stamp(root / GAME_RULES_FILENAME),
            self._file_stamp(root / OVERRIDES_FILENAME),
        ))

    # ---------- metadata ----------

    def _get_meta(self, key: str, default: str = "") -> str:
        row = self.conn.execute(
            "SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def _get_meta_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self._get_meta(key, ""))
        except (TypeError, ValueError):
            return default

    def _set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO metadata (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def schema_version(self) -> int:
        """当前数据库的 schema 版本（供 doctor 自检展示）。"""
        return self._get_meta_int("schema_version", 0)

    def _backfill_games(self):
        """游戏规则只依赖进程名和路径，每种组合只判定一次。"""
        from .games import is_game

        pairs = self.conn.execute(
            "SELECT DISTINCT process, exe_path FROM sessions WHERE category='应用'"
        ).fetchall()
        self.conn.executemany(
            "UPDATE sessions SET category='游戏' "
            "WHERE process=? AND exe_path=? AND category='应用'",
            ((proc, path) for proc, path in pairs if is_game(path, proc)),
        )

    def _apply_overrides(self):
        from .overrides import all_overrides

        overrides = all_overrides()
        if not overrides:
            return
        # 保留实际拼写以便 UPDATE 使用 process 索引，兼容同一进程不同大小写的记录。
        names = self.conn.execute("SELECT DISTINCT process FROM sessions").fetchall()
        self.conn.executemany(
            "UPDATE sessions SET category=?1 WHERE process=?2 "
            "AND category IN ('应用', '游戏') AND category<>?1",
            ((overrides[name.lower()], name) for (name,) in names if name.lower() in overrides),
        )

    def apply_overrides(self):
        """手动改判已有记录，网站/系统不动。迁移时由外层事务统一提交。"""
        with self._lock, self.conn:
            self._apply_overrides()

    def reclassify_process(self, process: str):
        """清除手动覆盖后按路径重新判定，避免按会话 ID 拼接超长 IN 列表。"""
        from .games import is_game
        from .overrides import override_for

        name = (process or "").strip().lower()
        if not name or override_for(process):
            return
        with self._lock, self.conn:
            pairs = self.conn.execute(
                "SELECT DISTINCT process, exe_path FROM sessions "
                "WHERE lower(process)=? AND category IN ('应用', '游戏')",
                (name,),
            ).fetchall()
            self.conn.executemany(
                "UPDATE sessions SET category=?1 WHERE process=?2 AND exe_path=?3 "
                "AND category IN ('应用', '游戏') AND category<>?1",
                (("游戏" if is_game(path, proc) else "应用", proc, path) for proc, path in pairs),
            )

    def add_session(self, start: datetime, end: datetime, process: str, exe_path: str = "",
                    title: str = "", category: str = "应用", site: str = "", url: str = "") -> None:
        # URL 按策略清洗后再落库（默认剥离 query 与 fragment）
        url = self.url_policy.apply(url)
        with self._lock, self.conn:
            for s, e in _split_by_day(start, end):
                duration = (e - s).total_seconds()
                if duration <= 0:
                    continue
                self.conn.execute(
                    "INSERT INTO sessions (process, exe_path, window_title, category, site, url, "
                    "start_time, end_time, duration) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (process, exe_path or "", title or "", category or "应用", site or "",
                     url or "", s.isoformat(timespec="seconds"), e.isoformat(timespec="seconds"),
                     round(duration, 3)),
                )

    def summary_between(self, start: datetime, end: datetime):
        """按进程聚合 [start, end) 区间的总时长（CLI 报告用）。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT process, SUM(duration) AS total FROM sessions "
                "WHERE start_time >= ? AND start_time < ? "
                "GROUP BY process ORDER BY total DESC",
                _bounds(start, end),
            ).fetchall()
        return [{"process": r[0], "seconds": r[1]} for r in rows]

    def desktop_summary_between(self, start: datetime, end: datetime):
        """应用 + 游戏按进程聚合。

        展示分类取「该进程在区间内时长最长的那个分类」，而不是原来的
        ``MAX(category)``。``MAX`` 是按字符串排序取最大值，既不代表真实分类，
        也不代表占用时间最多的分类——同一个进程历史上既当过应用又当过游戏时，
        会出现「总时长包含两类、分类却只显示其中一个」的自相矛盾结果。
        """
        with self._lock:
            rows = self.conn.execute(
                "SELECT process, category, SUM(duration) AS total FROM sessions "
                "WHERE start_time >= ? AND start_time < ? AND category IN ('应用', '游戏') "
                "GROUP BY process, category",
                _bounds(start, end),
            ).fetchall()

        return desktop_ranking(rows)

    def sites_summary_between(self, start: datetime, end: datetime):
        """网站按站点聚合，显示最新的非空页面标题。"""
        sites = SiteTotals()
        with self._lock:
            rows = self.conn.execute(
                "SELECT site, window_title, url, duration FROM sessions "
                "WHERE start_time >= ? AND start_time < ? AND category='网站' AND site <> '' "
                "ORDER BY start_time DESC, id DESC",
                _bounds(start, end),
            )
            for row in rows:
                sites.add(*row)
        return sites.ranking()

    def period_revision(self, start: datetime, end: datetime) -> tuple:
        """仅在同一连接上比较。外部提交、本地写入或时间窗跨过一条记录时失效。"""
        bounds = _bounds(start, end)
        with self._lock:
            # data_version 不包含本连接的写入。最新时间点用索引定位，处理同秒
            # 写入的会话在下一次刷新才进入 [start, end) 的情况，也能应对时钟回拨。
            external = self.conn.execute("PRAGMA data_version").fetchone()[0]
            latest = self.conn.execute(
                "SELECT MAX(start_time) FROM sessions WHERE start_time >= ? AND start_time < ?",
                bounds,
            ).fetchone()[0]
            return bounds[0], external, self.conn.total_changes, latest

    def period_summary_between(self, start: datetime, end: datetime) -> dict:
        """一次有序扫描生成当前时间窗的所有概览，不传输桌面程序的标题和 URL。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT category, process, site, "
                "CASE WHEN category='网站' THEN window_title END, "
                "CASE WHEN category='网站' THEN url END, duration, start_time "
                "FROM sessions WHERE start_time >= ? AND start_time < ? "
                "ORDER BY start_time DESC, id DESC",
                _bounds(start, end),
            )
            return summarize_period(rows, include_hours=end - start <= timedelta(days=1))

    def category_summary_between(self, start: datetime, end: datetime):
        """按分类聚合：{分类: {"seconds": …, "count": …}}。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT category, SUM(duration), COUNT(*) FROM sessions "
                "WHERE start_time >= ? AND start_time < ? GROUP BY category",
                _bounds(start, end),
            ).fetchall()
        return {r[0]: {"seconds": r[1], "count": r[2]} for r in rows}

    def total_seconds_between(self, start: datetime, end: datetime, category: str | None = None):
        with self._lock:
            if category:
                row = self.conn.execute(
                    "SELECT COALESCE(SUM(duration), 0) FROM sessions "
                    "WHERE start_time >= ? AND start_time < ? AND category = ?",
                    (*_bounds(start, end), category),
                ).fetchone()
            else:
                row = self.conn.execute(
                    "SELECT COALESCE(SUM(duration), 0) FROM sessions "
                    "WHERE start_time >= ? AND start_time < ?",
                    _bounds(start, end),
                ).fetchone()
        return row[0]

    def elapsed_seconds_between(self, start: datetime, end: datetime) -> float:
        """累计与 [start, end) 重合的时长，截止时刻之后的片段不参与同期对比。"""
        if end <= start:
            return 0.0
        # 会话入库已按天拆分，最早只需查询起始日零点。完整片段直接累加原始
        # 时长，仅在边界处计算重叠。与 SQLite 一致，按本地墙钟计算，不做时区转换。
        epoch = datetime(1970, 1, 1)
        params = {
            "midnight": start.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
            "start": start.isoformat(), "end": end.isoformat(),
            "last_second": end.isoformat(timespec="seconds"),
            "lower": (start - epoch).total_seconds(), "upper": (end - epoch).total_seconds(),
        }
        with self._lock:
            row = self.conn.execute("""
                SELECT COALESCE(SUM(CASE
                    WHEN start_time >= :start AND end_time < :last_second THEN duration
                    ELSE MAX(0, MIN(duration, :upper - strftime('%s', start_time))
                              - MAX(0, :lower - strftime('%s', start_time)))
                END), 0)
                FROM sessions WHERE start_time >= :midnight AND start_time < :end
            """, params).fetchone()
        return round(row[0], 3)

    def report_breakdown(self, start: datetime, end: datetime, *, hourly: bool):
        """报告的分类与进程图共用同一份时间窗，不读取标题、网址或程序路径。"""
        count = 24 if hourly else (end.date() - start.date()).days + 1
        # 历史日报用 time.max 截止，保留微秒以纳入 23:59:59 开始的记录。
        bounds = (start.isoformat(timespec="seconds"), end.isoformat())
        categories = [{} for _ in range(count)]
        processes = [{} for _ in range(count)]

        def add(i, category, process, seconds):
            cats, apps = categories[i], processes[i]
            cats[category] = cats.get(category, 0.0) + seconds
            apps[process] = apps.get(process, 0.0) + seconds

        with self._lock:
            if hourly:
                rows = self.conn.execute(
                    "SELECT category, process, start_time, duration FROM sessions "
                    "WHERE start_time >= ? AND start_time < ?", bounds)
                for category, process, stamp, duration in rows:
                    for hour, part in hourly_parts(datetime.fromisoformat(stamp), duration):
                        add(hour.hour, category, process, part)
            else:
                rows = self.conn.execute(
                    "SELECT category, process, date(start_time) AS d, SUM(duration) FROM sessions "
                    "WHERE start_time >= ? AND start_time < ? GROUP BY d, category, process", bounds)
                for category, process, stamp, duration in rows:
                    day = datetime.fromisoformat(stamp).date()
                    add((day - start.date()).days, category, process, duration)
        return categories, processes

    def daily_breakdown(self, days: int):
        """返回 {日期: {进程: 秒数}}（CLI 报告用）。"""
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
        with self._lock:
            rows = self.conn.execute(
                "SELECT date(start_time) AS d, process, SUM(duration) AS total FROM sessions "
                "WHERE start_time >= ? GROUP BY d, process",
                (start.isoformat(timespec="seconds"),),
            ).fetchall()
        out: dict[str, dict[str, float]] = {}
        for d, process, total in rows:
            day = out.setdefault(d, {})
            day[process] = day.get(process, 0.0) + total
        return out

    def daily_category_totals(self, days: int):
        now = datetime.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
        return self.daily_categories_between(start, now)

    def daily_categories_between(self, start: datetime, end: datetime):
        """返回指定区间内的 {日期: {分类: 秒数}}。"""
        with self._lock:
            rows = self.conn.execute(
                "SELECT date(start_time) AS d, category, SUM(duration) AS total FROM sessions "
                "WHERE start_time >= ? AND start_time < ? GROUP BY d, category",
                _bounds(start, end),
            ).fetchall()
        out: dict[str, dict[str, float]] = {}
        for day, category, total in rows:
            out.setdefault(day, {})[category] = total
        return out

    def recent_sessions_between(self, start: datetime, end: datetime, limit: int = 300):
        with self._lock:
            rows = self.conn.execute(
                "SELECT process, window_title, site, url, category, start_time, end_time, duration "
                "FROM sessions WHERE start_time >= ? AND start_time < ? "
                "ORDER BY start_time DESC LIMIT ?",
                (*_bounds(start, end), limit),
            ).fetchall()
        return [
            {
                "process": r[0], "title": r[1], "site": r[2], "url": r[3],
                "category": r[4], "start": r[5], "end": r[6], "duration": r[7],
            }
            for r in rows
        ]

    def grouped_sessions_between(self, start: datetime, end: datetime) -> list[dict]:
        """先合并全部切片再分页，避免把超过原始行数上限的会话静默截掉。"""
        with self._lock, closing(self.conn.cursor()) as cursor:
            cursor.row_factory = sqlite3.Row
            cursor.execute(
                "SELECT process, window_title AS title, site, category, start_time AS start, "
                "end_time AS end, duration FROM sessions WHERE start_time >= ? AND start_time < ? "
                "ORDER BY start_time DESC, id DESC",
                _bounds(start, end),
            )
            return group_sessions(cursor, end)

    def hourly_usage_between(self, start: datetime, end: datetime) -> list[dict]:
        """统计图与详细记录共用按小时切段的规则。"""
        buckets = [{} for _ in range(24)]
        with self._lock:
            rows = self.conn.execute(
                "SELECT category, start_time, duration FROM sessions "
                "WHERE start_time >= ? AND start_time < ?",
                _bounds(start, end),
            )
            for category, stamp, duration in rows:
                for hour, seconds in hourly_parts(datetime.fromisoformat(stamp), duration):
                    bucket = buckets[hour.hour]
                    bucket[category] = bucket.get(category, 0.0) + seconds
        return buckets

    def latest_exe_path(self, process: str) -> str:
        """从历史会话中查找某进程最近一次非空的 exe_path（线程安全）。"""
        if not process:
            return ""
        with self._lock:
            row = self.conn.execute(
                "SELECT exe_path FROM sessions WHERE process=? AND exe_path<>'' "
                "ORDER BY id DESC LIMIT 1",
                (process,),
            ).fetchone()
        return row[0] if row and row[0] else ""

    def sessions_signature_between(self, start: datetime,
                                   end: datetime) -> tuple[int, int, float]:
        """返回指定区间会话的数据指纹（行数、最大 id、总时长），用于统计检查。"""
        with self._lock:
            row = self.conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(duration), 0) "
                "FROM sessions WHERE start_time >= ? AND start_time < ?",
                _bounds(start, end),
            ).fetchone()
        return (int(row[0]), int(row[1]), float(row[2]))

    def hourly_sessions_between(self, start: datetime,
                                end: datetime) -> list[tuple[str, str, str]]:
        """返回指定区间的 ``(category, start_time, end_time)`` 列表，供按小时分桶。"""
        with self._lock:
            return self.conn.execute(
                "SELECT category, start_time, end_time FROM sessions "
                "WHERE start_time >= ? AND start_time < ?",
                _bounds(start, end),
            ).fetchall()

    def export_sessions_csv(self, start: datetime, end: datetime, out_path: Path) -> int:
        """导出指定时间区间的会话明细为 UTF-8-BOM CSV（Excel 直接打开不乱码），返回导出行数。"""
        _check_distinct_files(self.db_path, Path(out_path))
        sql = (
            "SELECT start_time, end_time, duration, category, process, site, "
            "window_title, url, exe_path FROM sessions "
            "WHERE start_time >= ? AND start_time < ? ORDER BY start_time DESC, id DESC"
        )
        params = _bounds(start, end)
        header = ("开始时间", "结束时间", "时长(秒)", "分类", "进程", "站点", "窗口标题", "URL", "程序路径")
        with self._lock, closing(self.conn.execute(sql, params)) as rows:
            return write_csv(out_path, header, rows)

    # ---------- 数据保留与维护 ----------

    def backup_to(self, target: Path) -> None:
        """通过 SQLite 在线备份 API 读取已提交的数据（包含 WAL）。"""
        target = Path(target)
        _check_distinct_files(self.db_path, target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, closing(sqlite3.connect(target)) as dest:
            self.conn.backup(dest)

    def restore_history(self, source: Path, safety_copy: Path) -> int:
        """在线替换会话记录，不导入外部表结构或触发器。调用方须先暂停采集。

        自动备份成功后才开始事务。读到无效记录或写入失败时，整次替换回滚。
        """
        source, safety_copy = Path(source), Path(safety_copy)
        _check_distinct_files(self.db_path, source)
        _check_distinct_files(self.db_path, safety_copy)
        fields = ("process", "exe_path", "window_title", "category", "site", "url",
                  "start_time", "end_time", "duration")
        defaults = {"category": "'应用'", "site": "''", "url": "''"}
        with _validated_backup(source) as (src, columns, count):
            select = ", ".join(k if k in columns else defaults[k] for k in fields)

            def records():
                for row in src.execute(f"SELECT {select} FROM sessions ORDER BY id"):
                    if not all(isinstance(value, str) for value in row[:-1]):
                        raise ValueError("备份含有无效的文本字段")
                    start, end = (datetime.fromisoformat(t) for t in row[-3:-1])
                    seconds = row[-1]
                    if (end < start or not isinstance(seconds, (float, int))
                            or not 0 <= seconds <= 86400):
                        raise ValueError("备份含有无效的时间或时长")
                    yield row

            safety_copy.parent.mkdir(parents=True, exist_ok=True)
            with self._lock:
                # 独占创建，防止覆盖手工备份或用户误选的源文件。
                safety_copy.touch(exist_ok=False)
                with closing(sqlite3.connect(safety_copy)) as dest:
                    self.conn.backup(dest)
                with self.conn:
                    self.conn.execute("DELETE FROM sessions")
                    self.conn.executemany(
                        f"INSERT INTO sessions ({', '.join(fields)}) VALUES (?,?,?,?,?,?,?,?,?)",
                        records(),
                    )
                    self._apply_overrides()
            return count

    def count_sessions(self) -> int:
        with self._lock:
            return self.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]

    def purge_sessions_before(self, cutoff: datetime) -> int:
        """删除 ``start_time < cutoff`` 的会话，返回删除行数。"""
        with self._lock:
            cur = self.conn.execute(
                "DELETE FROM sessions WHERE start_time < ?",
                (cutoff.isoformat(timespec="seconds"),),
            )
            self.conn.commit()
            return cur.rowcount or 0

    def purge_all_sessions(self) -> int:
        """清空全部历史记录（「清除全部历史」用）。"""
        with self._lock:
            cur = self.conn.execute("DELETE FROM sessions")
            self.conn.commit()
            return cur.rowcount or 0

    def vacuum(self) -> None:
        """回收删除后的空洞、压缩数据库文件。

        VACUUM 不能在事务里执行，因此先把连接切到自动提交模式。
        """
        with self._lock:
            self.conn.commit()
            previous = self.conn.isolation_level
            self.conn.isolation_level = None
            try:
                self.conn.execute("VACUUM")
            finally:
                self.conn.isolation_level = previous

    def find_overlapping_sessions(self, since: datetime | None = None,
                                  limit: int = 20) -> list[dict]:
        """按开始时间扫描，只保留尚未结束的会话，遇到足够多的重叠对就停止。

        每个旧会话要么到期移除，要么与当前会话重叠。借助 start_time 索引，
        扫描成本与读到的行数及实际输出的重叠对数成正比。
        """
        if limit == 0:
            return []
        sql = "SELECT id, process, start_time, end_time FROM sessions"
        params = ()
        if since is not None:
            sql += " WHERE start_time >= ?"
            params = (since.isoformat(timespec="seconds"),)
        sql += " ORDER BY start_time, id"

        active = []
        pairs = []
        with self._lock, closing(self.conn.execute(sql, params)) as rows:
            for row in rows:
                start, end = row[2:]
                if end <= start:
                    continue
                active = [prev for prev in active if prev[3] > start]
                for prev in active:
                    # 保持原有 a_id < b_id 约定，导入的记录不一定按时间顺序插入。
                    a, b = (prev, row) if prev[0] < row[0] else (row, prev)
                    pairs.append({
                        "a_id": a[0], "b_id": b[0], "a_process": a[1], "b_process": b[1],
                        "a_start": a[2], "a_end": a[3], "b_start": b[2], "b_end": b[3],
                    })
                    if len(pairs) == limit:
                        return pairs
                active.append(row)
        return pairs
