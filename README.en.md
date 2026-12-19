# Focus-time-tracker

<div align="center">

[中文](README.md) | **English**

</div>

Focus Time Tracker is a Windows desktop app that records time spent in the foreground. Explore app, website, game and system usage, select a date, and open an hourly breakdown from a chart. The interface is in Chinese.

![Overview layout preview with sample data](docs/overview.png)

[Focus timer](docs/focus.png) · [First launch](docs/welcome.png) · [Statistics layout](docs/statistics.png) · [Records layout](docs/records.png) · [Expanded record](docs/drilldown.png) · [Categories](docs/categories.png) · [Settings](docs/settings.png) · [Sample daily report](docs/daily-report.png) · [Sample weekly report](docs/weekly-report.png)

## Quick start

Extract the entire portable ZIP to a writable folder. Keep the `_internal` directory next to `屏幕使用时间.exe`. Double-click the executable to start tracking. To run from source, install Python 3.10 or later with Tk on Windows 10 or 11 and run the following commands from the project root.

```powershell
python -m pip install -r requirements.txt
python main.py dashboard
```

The default minimum session is 3 seconds. An ongoing session is saved every 45 seconds. Pause or resume in the sidebar or the tray menu. Closing the window hides it when the tray is available. Use the tray menu or Settings to quit.

## Using the dashboard

| Page | Actions |
| --- | --- |
| Overview | See totals, changes, peaks and rankings. Hover over a bar for the category breakdown. Select an hour or category to see records, or a weekday to open that date |
| Focus timer | Select 15, 25, 45 or 60 minutes in the sidebar. Pause, resume or reset the timer. Press `Esc` to return and follow progress in the sidebar |
| Statistics | Check the total, peak hour and average across active days. Hover over stacked bars to see times by category and click to open records. Export a daily and trailing seven-day PNG, or a week-to-date report |
| Records | Search by name, domain or recorded title. Filter by category and sort by recency or duration. Bars show the fraction of an hour used. Expand a row to inspect titles and timestamps for individual fragments. Pages contain up to 60 hourly groups |
| Categories | Search across all pages by name, process or website. Shares use the full category total. Move a process between apps and games, update historical records and restore automatic classification |
| Settings | Choose a scene from three previews. This saves the scene and keeps other edits pending. Configure sampling, idle detection, startup and privacy. Back up, restore or clear history |

Today and this week are compared with yesterday and last week up to the same time. Past dates are compared with the full preceding day. Comparisons appear only when both periods have data.

The timer runs independently of tracking. It keeps running in the tray. Windows notification settings determine whether a completion alert appears. Quitting ends the timer. Press `Ctrl+L` on any page or click 换风景 on the overview or timer to switch between lake, coast and aurora. The illustrations are bundled with the app and your choice is saved locally.

Overview, Statistics, Records and Categories share the date selection. Click the calendar to choose an earlier day. Weeks begin on Monday. Averages use active hours or days. From a chart or ranking, open a record and press `Alt+Left` or click the back button to return to the original page and date range. If you selected a different date in Records, it stays selected.

`Ctrl+1` through `Ctrl+5` switch pages. `Ctrl+F` starts a fresh search from another page and retains filters when used within Records. The × in the search field clears just the query. `Esc` closes the calendar, clears filters or returns to the previous view. `Ctrl+S` saves changes only while Settings is visible.

## Privacy and recovery

- The app stores records locally in `data/usage.db`. It saves window titles and URL paths by default and strips credentials, query strings and fragments from standard URLs. Paths and titles may still contain private information. Privacy changes affect new records.
- To record browser time without page details, turn off both website recognition and title storage. Process exclusions take effect immediately.
- Export filtered hourly totals or all raw sessions for the selected period as CSV. A title search counts only matching fragments. Export is disabled when the filter has no matches. Raw CSV may contain URLs, executable paths and window titles. PNG reports show process names and totals without page details.
- Settings can restore a backup after confirmation. The app creates a safety copy first and replaces the session history in a transaction. Current category overrides and retention settings still apply. Clearing history leaves backups and exports intact.

## Architecture

- **Capture Layer** (`tracker/monitor.py`): Win32 API polls the foreground window every second by default, identifies window process, title, and path, calls the classification engine, writes to SQLite
- `tracker/processes.py` reads the foreground process path directly and shares a 10-second process snapshot for display names and icons.
- `tracker/summaries.py` aggregates the overview and category rankings in one pass. Charts and records use the same hourly split.
- **Classification Engine** (`tracker/games.py`): Priority is "Manual override > Game rules > Website > App". Rules support path_keywords / process_suffix / process_exact / exclusion rules
- **Browser Identification** (`tracker/browser.py`): Matches Chrome / Edge / Firefox history databases (SQLite) to extract the current website domain
- **Storage Layer** (`tracker/db.py`): SQLite WAL mode, supports concurrent GUI reads and background writes; automatically splits cross-midnight sessions by day
- `tracker/lock.py` serializes lock checks, stale-owner cleanup and acquisition. An empty `tracking.guard` file can remain after the collector exits.
- `tracker/app.py` assembles the pages in `tracker/ui/`. `tracker/report.py` generates PNG files and `tracker/csv_export.py` writes CSV files atomically.

## Command reference

`dashboard` reuses an existing collector and loads Matplotlib on the first visit to Statistics.

| Command | Description |
| --- | --- |
| `python main.py dashboard [--minimized]` | Open the GUI (automatically starts background capture) |
| `python main.py start` | Background capture (foreground loop, Ctrl+C to stop) |
| `python main.py stop` | Save the current session and stop the collector |
| `python main.py backup [--out PATH]` | Back up the database including committed WAL data |
| `python main.py restore BACKUP --force` | Check the backup and restore it while holding the capture lock |
| `python main.py doctor` | Check lock status, storage and overlapping sessions |
| `python main.py stats` | Print today's statistics to console |
| `python main.py report` | Generate today's report PNG |
| `python main.py report --days N` | Generate N-day trend chart |
| `python main.py now` | View current foreground window info (diagnostic) |
| `python main.py game rules` | Print currently active game identification rules |
| `python main.py game check --path "..." --process ...` | Check if a process/path is classified as a game |
| `python main.py unlock` | Clear stale capture lock |
| `python main.py demo --db data/demo.db` | Generate seven days of sample records in a separate database |

## Usage Example

```bash
# Start GUI with automatic capture
python main.py dashboard

# Background capture only, no GUI
python main.py start

# View today's statistics
python main.py stats

# Generate 7-day trend chart
python main.py report --days 7

# Diagnostic: view current foreground window
python main.py now

# Test game identification rules
python main.py game check --process VALORANT.exe --path "C:\Riot Games\VALORANT\live\VALORANT.exe"

# Generate sample data for preview
python main.py demo --db data/demo.db
```

## Configuration

### config.json

| Key | Description | Default |
| --- | --- | --- |
| `landscape` | Background for the overview and timer. Choose `lake`, `coast` or `aurora` | `lake` |
| `poll_interval_seconds` | Sampling interval in seconds; smaller = more precise, larger = less resource usage | `1.0` |
| `min_session_seconds` | Window switches shorter than this duration are not recorded, preventing fragmented data | `3` |
| `checkpoint_seconds` | Save an ongoing session every N seconds. The final segment is kept even when it is shorter than the minimum session duration | `45` |
| `idle_timeout_seconds` | Pause after N seconds of inactivity. Zero disables idle detection | `0` |
| `exclude_processes` | Case-insensitive process names to exclude from tracking | `[]` |
| `browser_site_tracking` | When disabled, browsers count as apps. The collector and Settings preview skip history lookups for disabled or excluded browsers | `true` |
| `data_dir` | Data directory (relative to project root, or absolute path) | `"data"` |
| `report_dir` | Report directory (relative to project root, or absolute path) | `"reports"` |
| `retention_days` | Keep N days of history. Zero keeps all history | `0` |
| `store_window_titles` | Disable to omit titles from new sessions and group unresolved sites under a generic label | `true` |
| `store_full_url` | Disable to store only the scheme and host | `true` |
| `strip_url_query` | Remove URL query strings and fragments before storage | `true` |

### game_rules.json

Game classification is determined by a "rule engine" rather than individually maintaining game names:

| Rule Type | Description | Example |
| --- | --- | --- |
| `path_keywords` | Install directory keywords; match = game | `steamapps`, `riot games`, `epic games` |
| `process_suffix` | Process name suffix characteristics | `-win64-shipping.exe` (Unreal Engine clients) |
| `process_exact` | Exact process name matches (lowercase, with `.exe`) | `valorant.exe`, `genshinimpact.exe` |
| `exclude_path_keywords` | Exclusion path keywords to prevent false positives | `netease`, `cloudmusic` |
| `exclude_process_exact` | Exclusion exact process name matches | `weixin.exe`, `qq.exe` |

Rules **append to the built-in list** by default with automatic deduplication. To completely replace the built-in list, set `replace_defaults` to `true`. The collector reloads rules automatically when the file changes.

### category_overrides.json

Manual category override format: `{ "process_name_lowercase": "应用" | "游戏" }`, e.g. `{"cs2.exe": "应用"}`. Classification priority: **Manual override > Game rules > Website > App**. Changes take effect **immediately** without restarting capture.

## Testing

Run the automated tests on a Windows desktop with Python 3.10 or newer.

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

## Building the portable ZIP

```powershell
python -m pip install -r requirements-build.txt
python -m scripts.build_windows
```

The build writes `dist/屏幕使用时间-风景版-1.5.0.zip` and checks its integrity. It includes default preferences, game rules, a Chinese quick start and license texts. Local history, reports, user preferences and category overrides stay out of the archive. To build again, choose a new filename with `--output dist/another-name.zip`. The executable is unsigned.

## Contributing

1. Fork the repo
2. Create your feature branch (`git checkout -b feature/xxx`)
3. Commit your changes (`git commit -m 'feat: add xxx'`)
4. Push to the branch (`git push origin feature/xxx`)
5. Open a Pull Request

## License

This project is licensed under the [MIT](LICENSE) License.

## Contact

- GitHub: https://github.com/Qiongkura
- WeChat: Qiongkura

## Known Limitations

- Windows only (depends on Win32 API); macOS / Linux not supported
- `python main.py now` shows "No foreground window captured" in non-interactive desktop/sessions (remote sessions, scheduled tasks, services, etc.)
- Website identification depends on browser history databases; falls back to window title in private mode or when history is cleared
- Game identification rules are based on path/process name keywords; games not installed in rule-covered directories may need manual classification

## Related Projects

- [dsh-interface-settings](https://github.com/Qiongkura/dsh-interface-settings): Reference for README format conventions
