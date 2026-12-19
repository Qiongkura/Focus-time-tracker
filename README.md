# Focus-time-tracker（屏幕使用时间统计工具）

<div align="center">

**中文** | [English](README.en.md)

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Star](https://img.shields.io/github/stars/Qiongkura/Focus-time-tracker.svg)](https://github.com/Qiongkura/Focus-time-tracker/stargazers)
[![Issues](https://img.shields.io/github/issues/Qiongkura/Focus-time-tracker.svg)](https://github.com/Qiongkura/Focus-time-tracker/issues)

</div>

屏幕使用时间是一款 Windows 本地计时工具。它会按前台窗口统计应用、网站、游戏和系统时长。你可以在图表中回看每一小时，也可以选一幅风景，安静地专注一会儿。

![使用概览的布局预览，使用模拟数据](docs/overview.png)

[专注计时](docs/focus.png) · [首次使用](docs/welcome.png) · [趋势统计](docs/statistics.png) · [使用明细](docs/records.png) · [明细展开](docs/drilldown.png) · [分类管理](docs/categories.png) · [偏好设置](docs/settings.png) · [日报示例](docs/daily-report.png) · [周报示例](docs/weekly-report.png)

## 快速开始

- **风景版 1.5.0**　把整个 ZIP 解压到可写入的目录，保留 `_internal` 文件夹，双击 `屏幕使用时间.exe`。升级和迁移见[使用说明](docs/使用说明.txt)。
- **源码运行**　在 Windows 10 或 11 上安装带 Tk 的 Python 3.10 及以上版本，在项目根目录执行以下命令。

```powershell
python -m pip install -r requirements.txt
python main.py dashboard
```

首次启动会开始记录。默认忽略短于 3 秒的窗口切换，同一窗口持续使用时每 45 秒保存一次。点击左下角或右键托盘图标可暂停或恢复。关闭窗口会在托盘可用时隐藏界面，完全退出请使用托盘菜单或「偏好设置」底部的退出按钮。

## 日常使用

| 页面 | 可以做什么 |
| --- | --- |
| 使用概览 | 查看总时长、同期变化、使用高峰和排行。悬停柱形可看该时段的分类占比，点击小时或分类名称可看明细。在本周视图点击某天可进入当天 |
| 专注计时 | 点击侧栏倒计时，选择 15、25、45 或 60 分钟。支持暂停、继续和重置。按 `Esc` 返回原页面后，侧栏继续显示进度 |
| 趋势统计 | 查看时长、高峰时段与活跃日均。分时和每日柱图按分类着色。悬停可看分类时长，点击柱形可查看对应记录。可导出所选日期及其近 7 天的 PNG 报告，或导出本周至今的报告 |
| 使用明细 | 按小时和应用或站点合并，每页 60 项。点选分类或按最近、最长排序，支持多关键词搜索。色条表示该小时内的使用占比。点击行可查看标题，单个片段显示起止时间 |
| 分类管理 | 按名称、进程或网站搜索全部项目。每类先显示 12 项，占比以该类总时长计算。可在应用与游戏间调整分类或恢复自动识别，历史记录同步更新 |
| 偏好设置 | 点选风景预览，直接输入或用加减按钮调整数值。管理启动、隐私、排除进程和本地备份。切换风景不会提交其他设置草稿 |

概览、趋势、明细和分类页共用日期选择。点击顶栏日期可选择任意过去的日期，「本周」从周一开始。趋势图中的平均值只计算有记录的小时或日期。网站识别依赖本机 Chrome、Edge、Firefox 等浏览器的历史库，匹配失败时可能退回窗口标题。

概览里的今日、本周分别与昨日、上周截至同一时刻的记录比较。查看已结束的日期时与前一天全天比较。没有可比记录就不显示差值。

专注计时独立运行，暂停使用记录不影响倒计时。隐藏到托盘会继续计时，到点通知取决于 Windows 的通知设置。完全退出程序会结束本轮专注。点「换风景」可在湖畔、海岸和极光间切换，插画随程序提供，选择保存在本机。

从趋势图、概览或分类排行进入明细后，点击返回按钮或按 `Alt+←` 可恢复原来的页面和日期范围。若已在明细中手动更改日期，返回时会保留新选择。搜索框中的 × 只清空关键词，点「重置」可以清除全部筛选。展开底部的记录时，列表会自动滚动以显示详情。

**快捷键**　`Ctrl+1` 至 `Ctrl+5` 切换页面。`Ctrl+F` 从其他页开始新搜索，在明细页内则保留筛选并选中搜索词。`Ctrl+L` 在任意页面切换风景。`Esc` 可离开专注、关闭日历或清空明细筛选，筛选已清空时可返回来源页。`Ctrl+S` 只在设置页可见时保存更改。

## 隐私与备份

- 记录写入本机 `data/usage.db`，程序不上传数据。默认保存窗口标题和网址路径，移除标准网址的用户凭据、查询参数和锚点。标题和路径仍可能包含私人信息。关闭这些选项只影响后续记录。
- 排除进程后立即生效。关闭「识别网站」会跳过浏览器历史查询。只想记录浏览器使用时长时，也请关闭「保存窗口标题」。
- CSV 可导出当前筛选结果或选定时段的**全部原始会话**。搜索命中某个标题时，筛选结果只合计匹配的片段。没有匹配结果时导出按钮会停用。原始会话包含已保存的窗口标题、网址与程序路径。PNG 报告展示进程名和统计结果，不展示标题或网址。
- 「恢复备份」会先校验备份，列出日期与记录数。确认后自动备份当前数据，再用事务替换历史。保留天数和手动分类规则仍然生效。清空记录不会删除备份及已导出的文件。

## 架构设计

- **采集层**（`tracker/monitor.py`）：按职责拆成 `WindowSampler`（取前台窗口）、`SessionAccumulator`（切段与 checkpoint）、`SessionWriter`（落库）、`TrackingService`（编排主循环）；模块级 `run_tracking` / `get_foreground_info` 接口保持不变
- **进程查询**（`tracker/processes.py`）：采集按 PID 实时获取路径，界面共用 10 秒进程快照，为需要展示的程序按需读取图标和名称
- **统计汇总**（`tracker/summaries.py`）：单次遍历生成桌面、网站和分类排行。首页合计同一进程的时长，按分类筛选时只计入该分类。统计图和详细记录共用整点切分逻辑
- **分类引擎**（`tracker/games.py`）：规则引擎优先级为「手动覆盖 > 游戏规则 > 网站 > 应用」，规则支持 path_keywords / process_suffix / process_exact / 排除规则
- **浏览器识别**（`tracker/browser.py`）：匹配 Chrome / Edge / Firefox 的历史数据库（SQLite），提取当前正在访问的网站域名
- **存储层**（`tracker/db.py`）：SQLite WAL 模式，支持 GUI 并发读取和后台写入；按天自动拆分跨午夜会话；`metadata` 表记录 schema 版本，分类回填只在版本升级或规则文件变化时执行
- `tracker/lock.py` 通过系统文件锁保护锁文件的校验、回收和创建。`tracking.guard` 为空的同步文件，进程退出时系统释放锁。只有 `tracking.lock` 中的进程和创建时间有效时才表示采集正在运行。
- `tracker/privacy.py` 执行网址存储策略与历史清理。`tracker/csv_export.py` 逐行写出 CSV，成功后再替换目标文件。`tracker/report.py` 用独立的 Matplotlib 画布生成本地 PNG。
- `tracker/app.py` 组装界面。页面和通用控件按职责放在 `tracker/ui/` 下。

  | 模块 | 职责 |
  | --- | --- |
  | `app_shell.py` | 窗口骨架：DPI、样式、侧边栏、页面容器、日志轮转、生命周期 |
  | `home_page.py`、`periods.py` | 概览、日历与时段选择 |
  | `overview.py`、`comparison.py`、`rankings.py` | 分时柱图、分类占比、同期对比与排行 |
  | `landscape.py`、`focus_view.py` | 本地插画与专注界面。倒计时由 `tracker/focus.py` 的单调时钟驱动 |
  | `page_banner.py`、`scene_picker.py` | 风景数据横幅和设置页风景选择器 |
  | `filters.py` | 搜索框和自适应导出按钮 |
  | `record_row.py`、`preferences.py` | 明细行、设置分区、开关与数值校验 |
  | `stats_page.py` | 统计页（matplotlib 懒加载，自定义圆角柱） |
  | `records_page.py` | 详细记录页（分页、分批渲染、复用行控件） |
  | `categories_page.py` | 分类页（三栏布局 + 进程改判） |
  | `settings_page.py` | 设置页（采样参数 / 排除进程 / 数据文件） |
  | `refresh_controller.py` | 刷新调度与跨 0 点提示 |
  | `background.py` | 后台采集子进程、系统托盘、启动期自检 |
  | `preview.py` | 前台窗口预览采样线程 |
  | `common.py` | 跨页面共用的纯展示函数 |

## 命令行

`dashboard` 会复用已有的采集进程。界面首次打开统计页时才加载 Matplotlib。

| 命令 | 说明 |
| --- | --- |
| `python main.py dashboard [--minimized]` | 打开可视化界面（自动管理后台采集，支持静默驻留托盘与单实例唤醒） |
| `python main.py start` | 后台采集（前台循环，Ctrl+C 停止） |
| `python main.py stop` | 通知正在运行的后台采集进程刷盘保存并优雅退出 |
| `python main.py stats` | 控制台打印今日统计 |
| `python main.py report` | 生成今日报告 PNG |
| `python main.py report --days N` | 生成近 N 天趋势图 |
| `python main.py now` | 查看当前前台窗口信息（诊断用） |
| `python main.py game rules` | 打印当前生效的游戏识别规则 |
| `python main.py game check --path "C:\Riot Games\VALORANT\live\VALORANT.exe" --process VALORANT.exe` | 按规则判断某个进程/路径是否为游戏 |
| `python main.py doctor` | 自检：残留锁 / 重叠记录 / 数据库体积 / 隐私策略 |
| `python main.py unlock` | 强制清除残留采集锁 |
| `python main.py backup [--out 路径]` | 备份数据库（含 WAL 中的最新数据） |
| `python main.py restore 备份文件 --force` | 持有采集锁后校验备份的会话字段和数据库完整性，再恢复数据。采集运行中会取消恢复 |
| `python main.py demo [--db data/demo.db]` | 生成 7 天示例数据（真实库非空时默认拦截，防止污染数据） |

## 📝 使用示例

```bash
# 启动 GUI 并自动采集
python main.py dashboard

# 仅后台采集，不开界面
python main.py start

# 查看今日统计
python main.py stats

# 生成 7 天趋势图
python main.py report --days 7

# 诊断：查看当前前台窗口
python main.py now

# 测试游戏识别规则
python main.py game check --process VALORANT.exe --path "C:\Riot Games\VALORANT\live\VALORANT.exe"

# 在单独的数据库中生成示例数据
python main.py demo --db data/demo.db
```

## ⚙️ 配置说明

### config.json

| 配置项 | 说明 | 默认 |
| --- | --- | --- |
| `landscape` | 概览和专注计时的背景，可选 `lake`、`coast`、`aurora` | `lake` |
| `poll_interval_seconds` | 采样间隔（秒），调小更精确、调大更省资源；低于 `0.2` 会被自动提到 `0.2` | `1.0` |
| `min_session_seconds` | 跳过短会话。已达到门槛的长会话会保留最后一次分段保存后的短尾段 | `3` |
| `checkpoint_seconds` | 长会话每隔该秒数落盘一段，进程被强杀/断电时最多丢这一段 | `45` |
| `idle_timeout_seconds` | 键鼠无操作超过该秒数自动暂停计时，`0` 表示不启用 | `0` |
| `exclude_processes` | 不想统计的进程名列表，如 `["explorer.exe"]`；**大小写不敏感** | `[]` |
| `browser_site_tracking` | 关闭后浏览器按普通应用统计，采集和设置页预览均跳过历史库查询。排除的浏览器也会跳过查询 | `true` |
| `data_dir` | 数据目录（相对项目根目录，也可写绝对路径） | `"data"` |
| `report_dir` | 报告目录（相对项目根目录，也可写绝对路径） | `"reports"` |
| `retention_days` | 历史保留天数，`0` 表示永久保留；采集启动时清理更早的记录并 VACUUM | `0` |
| `store_window_titles` | 关闭后不保存新记录的窗口标题，无法匹配网址的网站归为“网页” | `true` |
| `store_full_url` | 是否保存完整 URL；设为 `false` 时只保存 `协议://域名` | `true` |
| `strip_url_query` | 保存 URL 时去掉 `?query` 与 `#fragment`，避免搜索词、临时 token 落盘 | `true` |

未填写的配置项使用上表中的默认值。读取配置时会校验类型、范围和进程名大小写。偏好设置中保存间隔需要大于或等于最短记录时长。

### game_rules.json

游戏分类按"规则引擎"判断，新增平台/游戏基本不用改代码：

| 规则类型 | 说明 | 示例 |
| --- | --- | --- |
| `path_keywords` | 安装目录关键字，命中即算游戏 | `steamapps`、`riot games`、`epic games` |
| `process_suffix` | 进程名后缀特征 | `-win64-shipping.exe`（Unreal 引擎客户端） |
| `process_exact` | 进程名精确匹配（小写、带 `.exe`） | `valorant.exe`、`genshinimpact.exe` |
| `exclude_path_keywords` | 排除路径关键字，防止误伤普通软件 | `netease`、`cloudmusic` |
| `exclude_process_exact` | 排除进程名精确匹配 | `weixin.exe`、`qq.exe` |

规则默认**向内置列表追加**并自动去重；若想彻底替换内置列表，把 `replace_defaults` 改为 `true`。改完 `game_rules.json` 后会自动检测时间戳热重载生效，无需重启采集进程。

### category_overrides.json

手动分类覆盖格式：`{ "进程名小写": "应用" | "游戏" }`，例如 `{"cs2.exe": "应用"}`。分类优先级：**手动覆盖 > 游戏规则 > 网站 > 应用**，改完**立即生效**，无需重启采集。

## 🧪 测试

测试覆盖采集与切段、隐私开关、后台并发写入、缓存失效、跨小时统计、翻页、备份恢复和 Tk 界面。数据库测试使用临时文件。

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

Windows CI（`.github/workflows/ci.yml`）会在 Python 3.10 / 3.12 上跑 `compileall`
语法检查、Ruff 和全部单测。Win32 进程、托盘和 Tk 界面测试需要 Windows 桌面环境。

## 构建 Windows 便携版

```powershell
python -m pip install -r requirements-build.txt
python -m scripts.build_windows
```

生成 `dist/屏幕使用时间-风景版-1.5.0.zip`。构建使用临时目录，附带默认配置、游戏规则、使用说明和许可文本。不会打包当前数据库、手动分类、用户配置或导出记录。重复构建请用 `--output dist/另一个文件名.zip` 指定新文件名。产物未经代码签名。

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建你的功能分支 (`git checkout -b feature/xxx`)
3. 提交你的修改 (`git commit -m 'feat: 新增xxx功能'`)
4. 推送到分支 (`git push origin feature/xxx`)
5. 打开 Pull Request

## 📄 许可证

本项目采用 [MIT](LICENSE) 许可证。

## 📮 联系方式

- GitHub：https://github.com/Qiongkura
- 微信：Qiongkura

## 已知限制

- 仅支持 Windows（依赖 Win32 API），不支持 macOS / Linux
- `python main.py now` 在非交互桌面/会话（远程会话、计划任务、服务等）下会显示"未获取到前台窗口"
- 网站识别依赖浏览器历史库，在隐私模式或历史被清空时可能只显示标题或“网页”
- 游戏识别规则基于路径/进程名关键字，未安装在规则覆盖目录的游戏可能需要手动分类

## 与相关项目的关系

- [dsh-interface-settings](https://github.com/Qiongkura/dsh-interface-settings)：参考其 README 格式规范
