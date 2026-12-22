# Kebiao 5.0

教室白板用的 Windows 桌面课表。当前显示日期、时钟、当天课表、当前课程、倒计时、本周值日生和自定义文字。

## 运行与退出

解压整个 `kebiao-win-x64.zip`，保持 `kebiao.exe` 与 `_internal` 在一起。双击 EXE 启动，再次双击或右击托盘图标选择“退出桌面课表”即可退出。在仓库中请运行 `dist\kebiao\kebiao.exe`，`build` 下的同名文件缺少运行依赖。旧演示和新版共用退出信号，请先关掉旧演示。

右击托盘图标选“模拟时间…”，填入 `2026-09-07 08:39:55`，五秒后画面会从上课切换到课间。选“跟随系统时间”回到现在。模拟只影响课表，退出后自动清除。

`main.py` 将课表放在主屏图标下方，每秒刷新时钟和变化的倒计时，保留系统壁纸和原有启动设置。Windows 11 25H2 已通过本机自检，Windows 10 待实机验证。Explorer 重启或显示配置变化后可退出重开。

`clock.py` 沿用 4.1.1 的米色背景、深灰文字和华文楷体，缺少字体时尝试楷体和微软雅黑 UI。以 1920 × 1080 下的字号 40、顶部坐标 100 为基准缩放。时钟和课表共用旧版的 `number_to_time()`。

## 配置

[示例配置](examples/settings.example.json) 参考高二版作息，周三增加了两节空课。真实班级资料请保存在本机。以下五项必填。

| 字段 | 填写规则 |
| --- | --- |
| `periods` | 从 `00:00` 开始，按 `HH:MM` 严格递增。每格从该节点开始，到下一节点前结束，最后一格延续至次日零点。 |
| `week` | `mon` 至 `sun` 每行与 `periods` 等长。填课程或活动名称，未安排填 `null`。“空课”保留明确的时段。 |
| `breaks` | 休息时段的名称。标题显示当前名称，倒计时跳过连续休息时段和空白格，指向下一节课。 |
| `visible_breaks` | `breaks` 中要在侧栏浅色显示的名称。示例保留“空课”和“午休”，填 `[]` 可全部隐藏，不影响倒计时。 |
| `overrides` | 用 `YYYY-MM-DD` 指定当天借用哪个星期的课表，或填 `holiday` 放假。调休只替换课表，保留真实日期。 |

保存时保留每一格。查询时先合并相邻同名格，再筛选侧栏。下面两行分别得到两节课和一节 85 分钟的连堂课。

| 周一 | 08:00 | 08:40 | 08:45 | 09:25 |
| --- | --- | --- | --- | --- |
| 分开上课 | BM SL | 课间 | BM SL | 升旗仪式 |
| 连堂 | BM SL | BM SL | BM SL | 升旗仪式 |

插入新时间节点时，先复制各行左侧格子的内容，再改目标格，其他日期的安排就能保持不变。

第一节课前的空白显示“早上好”，课间空白显示“课间”。最后一节结束即显示“放学”，即使后面还有休息时段，也不跨天倒计时。全天无课时显示“周末”或“休息”，指定放假时优先显示“放假”。

`display.schedule_side` 取 `left` 或 `right` 设置课表位置，`display.note` 设置时钟下方的提示。`display.in_class` 取 `time_range` 显示起止时间，取 `countdown` 显示下课倒计时。`display.after_school` 设置结束后的副标题。

- `duty` 以当周周一的日期分组。`day` 是全天值日的星期，`task` 是周五大扫除的分工，`name` 是同学姓名。整周名单按填写顺序显示在课表另一侧，调课不改变名单。未排班的周留空。可模拟 `2026-09-07` 查看示例。
- `extra_text` 按列表顺序显示在值日生下方。未排班时从该侧顶部开始。每项一行，`""` 留空一行，不自动换行。标题、日期和分隔线都可以自己写。填 `[]` 或省略此项即可隐藏。
- `birthdays` 保存月日、姓名、弹出时间和时长，允许多人同日。`remote` 预留远程管理开关。示例中两项均关闭。

## 查询课表

在项目根目录运行，无需 Qt。

```python
from datetime import datetime
from config import load_config
from schedule import Schedule

config = load_config("examples/settings.example.json")
schedule = Schedule(config)
state = schedule.at(datetime(2026, 9, 9, 10, 15))
print(state.title, state.subtitle)
```

示例输出“课间 150分钟后BM SL”。改用 `datetime.now()` 查询当前时间，配置变更后重新创建 `Schedule`。

| 示例日期和时间 | 预期结果 |
| --- | --- |
| 2026-09-07 周一 08:40 | 课间，5 分钟后上 BM SL |
| 2026-09-07 周一 09:26 | 升旗仪式，9 分钟后上 L&L HL |
| 2026-09-09 周三 10:15 | 跳过两节空课和午休，150 分钟后上 BM SL |
| 2026-09-09 周三 11:45 | 午休，60 分钟后上 BM SL |
| 2026-09-11 周五 14:10 | 放学，没课了 |
| 2026-09-12 周六 08:00 | 按周三课表上 MAI HL |
| 2026-09-14 周一 08:00 | 放假，没课了 |

`state.current_class` 和 `state.next_class` 分别是本节课和下一节课，缺失时为 `None`。`remaining_seconds` 表示距下课或下一节课的秒数，无倒计时时为 `None`。`sidebar` 各项包含 `name`、`start`、`end`、`is_break`，时间从当天零点按秒计算。

`config.py` 提供 `validate_config(config)`、`load_config(path)` 和 `save_config(config, path)`。格式错误会抛出 `ValueError`。修改程序同目录的 `settings.json` 后重启生效。缺少此文件时使用内置示例。保存时先校验，再用同目录的临时文件替换目标。Git 忽略根目录的本机配置。

## 开发和打包

在 Windows x64 上用 Python 3.13，在项目根目录打开 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe .\main.py
```

先退出演示再打包。自检会短暂显示课表，检查窗口层级、尺寸、输入样式、底色和时钟变化，然后自动退出。

```powershell
.\.venv\Scripts\python.exe .\main.py --check
.\.venv\Scripts\python.exe -m PyInstaller --noconsole --onedir --noupx --name kebiao --specpath build --add-data "$PWD\examples\settings.example.json:examples" .\main.py
.\dist\kebiao\kebiao.exe --check --at 2026-09-07T08:39:59 --report build\check.json --snapshot build\preview.png
```
