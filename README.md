# Kebiao 5.0

教室白板用的 Windows 桌面课表。当前显示日期、时钟、当天课表、当前课程、倒计时、本周值日生和自定义文字。

## 运行与退出

解压整个 `kebiao-win-x64.zip`，保持 `kebiao.exe` 与 `_internal` 在一起。双击 EXE 启动，再次双击或右击托盘图标选择“退出桌面课表”即可退出。在仓库中请运行 `dist\kebiao\kebiao.exe`，`build` 下的同名文件缺少运行依赖。旧演示和新版共用退出信号，请先关掉旧演示。

右击托盘图标选“全屏”，可在主屏上全屏显示当前课表或生日祝福。单击或轻触屏幕任意位置即可收起，桌面课表继续运行。

右击托盘图标选“模拟时间…”，填入 `2026-09-07 08:39:55`，五秒后画面会从上课切换到课间。选“跟随系统时间”回到现在。模拟只影响课表，退出后自动清除。

右击托盘图标，勾选“开机自启动”后，当前 Windows 用户登录时会自动启动课表。默认关闭。取消勾选会移除启动文件夹里的 `Kebiao.lnk`。双击 EXE 退出只结束本次运行，下次登录仍会启动。移动程序前请先取消勾选，移好后再开启。

`main.py` 将课表放在主屏图标下方，每秒刷新时钟和变化的倒计时，保留系统壁纸。启动时若桌面尚未就绪，会在约 10 秒内重试。Windows 11 25H2 已通过本机自检，Windows 10 待实机验证。Explorer 重启或显示配置变化后可退出重开。

`clock.py` 沿用 4.1.1 的米色背景、深灰文字和华文楷体，缺少字体时尝试楷体和微软雅黑 UI。时钟和课表共用旧版的 `number_to_time()`。

排版以 1920 × 1080 为基准。时钟、课表和值日生字号为 40，侧栏距边缘 20 像素，每行间隔 5 像素。时钟、提示语、主标题和副标题的纵坐标分别为 100、160、350、600，字号分别为 40、60、200、120。旧版 `GIANTSIZE = 400` 仅用于已停用的考试倒计时。

## 配置

编辑程序同目录的 `settings.json` 并保存，桌面课表每半秒检查一次文件变化。新配置通过校验后自动生效，模拟时间会继续走。文件暂时读不到或内容有误时，课表沿用上一次有效配置，修正后再次保存即可。

启动时没有 `settings.json` 会先使用[示例配置](examples/settings.example.json)，可以在运行中复制一份到程序同目录并命名为 `settings.json`。用 `--config` 指定文件时只跟踪该文件。真实班级资料请保存在本机。

示例参考高二版作息，周三增加了两节空课。以下五项必填。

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

第一节课前的空白显示 `display.before_school`，默认“早上好”。已填写的活动保留原名，课间空白显示“课间”。最后一节结束即显示“放学”，即使后面还有休息时段，也不跨天倒计时。全天无课时显示“周末”或“休息”，指定放假时优先显示“放假”。

把 TTF 字体放在 `kebiao.exe` 旁的 `fonts` 文件夹里，源码运行时放在项目根目录的 `fonts` 里。`display.font_file` 只填文件名，默认使用 `STKAITI.TTF`。修改文件名并保存配置即可切换。留空、找不到文件或加载失败时，课表会用系统字体。字体文件不随仓库提供。

`display.colors` 中的 `background` 设置背景色，`text` 设置正文颜色，`break_text` 设置侧栏中空课、午休等休息时段的文字颜色。颜色使用 `#RRGGBB` 格式。只需填写想改的颜色，未填写的沿用经典配色。旧配置中的 `"theme": "classic"` 仍然可用。

`display.layout` 使用 1920 × 1080 下的像素值，其他分辨率会自动缩放。旧配置可省略整项或部分字段。中间文字从上到下依次为时钟、提示语、当前课程和倒计时，距顶部的数值按屏幕顶边计算。`line_spacing` 是两侧相邻两行字之间的额外间隔，`sidebar_margin` 是距屏幕左右边缘的距离。`stroke_width` 为 0 时关闭描边，颜色使用 `display.colors.stroke`。

`display.schedule_side` 取 `left` 或 `right` 设置课表位置，`display.note` 设置时钟下方的提示，示例为 `Survive in IB!`，模拟时只显示“模拟时间”。`display.in_class` 取 `time_range` 显示起止时间，取 `countdown` 显示下课倒计时。`display.after_school` 设置结束后的副标题。

- `duty.tasks` 是周一至周日共用的七个分工，分工留空填 `""`。`duty.weeks` 以每周周一的日期为键，每行按周一到周日填写七个姓名，未安排填 `null`。白板只显示当前自然周有姓名的格子，调课不改变名单。旧版按周保存的 `day`、`task`、`name` 记录可直接读取，保存“值日”页时才转换。同一天有多人时用顿号连接，不同周的分工不一致时写在各自的姓名后。
- `extra_text` 按列表顺序显示在值日生下方。未排班时从该侧顶部开始。每项一行，`""` 留空一行，不自动换行。标题、日期和分隔线都可以自己写。填 `[]` 或省略此项即可隐藏。
- `birthdays` 开启时，生日当天时钟下方会显示“同学甲、同学乙 生日快乐”，次日零点恢复 `display.note`。模拟时这行仍只显示“模拟时间”。到设定时间，生日画面会临时替换课表。示例中两位同学同在 9 月 9 日过生日，模拟到 `2026-09-09 07:54:55` 可看到祝福，五秒后自动切回课表。时间从 `time` 起算，持续 `duration_minutes` 分钟，可设为 1 至 1440 的整数，默认 10 分钟，中途开机只显示剩余时间。将 `enabled` 设为 `false` 可关闭。请用本机配置保存真实名单，每人只需姓名和 `MM-DD` 格式的月日。
- 新示例默认开启局域网管理，使用 TCP 端口 `11457`。原有配置中 `remote.enabled` 为 `false` 或没有 `remote` 时保持关闭。修改开关或 `remote.port` 后保存即可。自检模式不启动服务。

## 从手机或电脑管理白板

首次部署时，先把整个文件夹解压到固定位置。若同一局域网的手机无法连接，右键点击与 `kebiao.exe` 同目录的 [防火墙配置.bat](防火墙配置.bat)，选择“以管理员身份运行”。多张网卡可用时，选择白板连接教室网络的那一张。学校统一管理的设备请联系网管。

脚本读取 `settings.json` 中的管理端口，为当前程序、网卡、网络类型和 IPv4 子网设置 TCP 入站规则 `Kebiao - LAN HTTP`。移动程序、更换网段或修改端口后，重新运行即可更新这条规则。要预览配置，在发布目录的 PowerShell 中运行 `.\防火墙配置.bat --check`。要撤销，可在 `wf.msc` 的入站规则中删除该规则。

白板和手机连到允许设备互访的可信局域网。右击课表托盘图标，选择“局域网管理”，扫码或打开窗口里的地址。白板本机可以选 `127.0.0.1`。要切换白板，修改网页左上角的 IP 和端口并按回车。这里只切换浏览器的连接目标。服务开关和监听端口只能在白板本机的 `settings.json` 中修改。

- “文字”页的“作业/公告”、提示语、上课前和放学后共用一个“保存”按钮。作业/公告对应 `extra_text`，回车换行，删空后保存即可清空。
- “外观”可以选白板上的字体、配色、课表位置和上课时显示的内容。中间四行可分别调字号、距顶部的位置，还可以开启描边。课表和值日公告各有独立字号，共用行间距、边距和对齐方式。“恢复默认排版”只重置布局和描边宽度，按“保存”后生效。
- “课表”按开始时间分行，周一至周日各一列。直接填写课程或从 Excel 粘贴一块课程，留空表示无安排。选中课程后按住 Shift 点击同列另一格，可把中间所有格子填成这节课。首行固定从 `00:00` 开始。插入时间点会复制上一行的安排，删除时间点会把上一行延长到下一个时间点。
- 表格下方的“调课”按日期选择实际使用的星期课表或放假。展开“课间设置”可指定哪些名称算休息，以及是否显示在白板侧栏。三处共用课表页的“保存”按钮。
- “值日”一行一周。调整首周周一会整体平移日期，点星期表头可修改所有周共用的分工。可以从 Excel 复制不含日期的姓名区域，粘贴到起始格，缺少的周会自动补齐。单周例外可在姓名后标注，例如“同学甲（扫地）”。日期从首周周一起连续排列。删除任意一行，后面的同学会提前一周值日，首周日期保持不变。放假时保留一行空白。
- “生日”可以开关祝福、设置开始时间和持续分钟数、增删同学或编辑姓名和生日月日。月日按 `MM-DD` 填写，例如 `09-09`。

切回栏目时，有未保存的草稿会保留原样，没有草稿则重新读取白板上的最新内容。每次只保存当前表单，白板自动刷新。“文字”页会保留其他人对未编辑字段的更新。若多人修改了同一项，页面会提示冲突，整次修改都不会写入。请先复制草稿再刷新核对。首次从内置示例启动时，保存修改会创建本机 `settings.json`，不会改动内置示例。

管理网页无需登录，局域网内能访问该地址的任何人都能查看和修改以上内容，包括值日和生日名单。服务配置仅在白板本机修改。服务使用 HTTP，仅在可信局域网中启用，不要转发到公网。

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

`config.py` 提供 `validate_config(config)`、`load_config(path)` 和 `save_config(config, path)`。格式错误会抛出 `ValueError`。保存时先校验，再用同目录的临时文件替换目标。Git 忽略根目录的本机配置。

## 开发和打包

在 Windows x64 上用 Python 3.13，在项目根目录打开 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe .\main.py
```

先退出演示再打包。自检会短暂显示当前画面，检查窗口层级、尺寸、输入样式、背景和计时，然后自动退出。

```powershell
.\.venv\Scripts\python.exe .\main.py --check
.\.venv\Scripts\python.exe -m PyInstaller --noconsole --onedir --noupx --name kebiao --icon "$PWD\assets\kebiao.ico" --specpath build --add-data "$PWD\examples\settings.example.json:examples" --add-data "$PWD\assets:assets" --add-data "$PWD\web:web" .\main.py
Copy-Item -LiteralPath .\防火墙配置.bat, .\使用说明.txt -Destination .\dist\kebiao
if (Test-Path -LiteralPath .\fonts) { Copy-Item -LiteralPath .\fonts -Destination .\dist\kebiao -Recurse -Force }
.\dist\kebiao\kebiao.exe --check --at 2026-09-07T08:39:59 --report build\check.json --snapshot build\preview.png
```
