import json
import re
import sys
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

Config = dict[str, Any]
FileVersion = tuple[Path, int, int, int]
REMOTE_PORT = 11457
BIRTHDAY_MINUTES = 10
DEFAULT_FONT = "STKAITI.TTF"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
DEFAULT_PATH = APP_DIR / "settings.json"
EXAMPLE_PATH = Path(__file__).parent / "examples" / "settings.example.json"

@dataclass(frozen=True)
class Colors:
    background: str = "#fff5e1"
    text: str = "#202020"
    break_text: str = "#cfc5b1"
    stroke: str = "#fffaf0"

COLOR_KEYS = {f.name for f in fields(Colors)}

def _pixels(default: int, minimum: int, maximum: int) -> int:
    return field(default=default, metadata={"min": minimum, "max": maximum})

@dataclass(frozen=True)
class Layout:
    clock_size: int = _pixels(40, 12, 120)
    clock_top: int = _pixels(100, 0, 980)
    note_size: int = _pixels(60, 12, 180)
    note_top: int = _pixels(160, 0, 980)
    title_size: int = _pixels(200, 16, 360)
    title_top: int = _pixels(350, 0, 980)
    subtitle_size: int = _pixels(120, 12, 240)
    subtitle_top: int = _pixels(600, 0, 980)
    schedule_size: int = _pixels(40, 12, 96)
    info_size: int = _pixels(40, 12, 96)
    line_spacing: int = _pixels(5, 0, 80)
    sidebar_top: int = _pixels(20, 0, 720)
    sidebar_margin: int = _pixels(20, 0, 120)
    sidebar_align: str = "outer"
    stroke_width: int = _pixels(0, 0, 8)

LAYOUT_LIMITS = {f.name: dict(f.metadata) for f in fields(Layout) if f.metadata}

def _check(ok: bool, field: str, message: str) -> None:
    if not ok:
        raise ValueError(f"{field} {message}")

def _name(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())

def _time(value: object, field: str) -> None:
    _check(isinstance(value, str) and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value) is not None,
           field, "应为 HH:MM 格式的时间")

def _date(value: str, field: str) -> date:
    try:
        result = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field} 日期无效") from None
    _check(result.isoformat() == value, field, "日期应为 YYYY-MM-DD 格式")
    return result

def _validate_schedule(config: Config) -> None:
    periods = config.get("periods")
    _check(isinstance(periods, list) and periods[:1] == ["00:00"], "periods", "必须从 00:00 开始")
    for i, start in enumerate(periods):
        _time(start, f"periods[{i}]")
        if i:
            _check(start > periods[i - 1], f"periods[{i}]", "必须晚于上一个时间节点")

    week = config.get("week")
    _check(isinstance(week, dict) and set(week) == set(DAYS), "week", "应包含 mon 至 sun 七天")
    for day, row in week.items():
        _check(isinstance(row, list) and len(row) == len(periods), f"week.{day}", "格数必须与 periods 相同")
        for i, name in enumerate(row):
            _check(name is None or _name(name), f"week.{day}[{i}]", "应为非空名称或 null")

    for key in ("breaks", "visible_breaks"):
        names = config.get(key)
        _check(isinstance(names, list) and all(map(_name, names)), key, "应为名称列表")
    _check(set(config["visible_breaks"]) <= set(config["breaks"]), "visible_breaks", "只能包含 breaks 中的名称")

    overrides = config.get("overrides")
    _check(isinstance(overrides, dict), "overrides", "应为日期和课表的映射")
    for day, target in overrides.items():
        _date(day, f"overrides.{day}")
        _check(target in DAYS or target == "holiday", f"overrides.{day}", "应为星期缩写或 holiday")

def duty_table(duty: Config) -> Config:
    _check(isinstance(duty, dict), "duty", "应为值日表")
    if "tasks" in duty or "weeks" in duty:
        _check(duty.keys() == {"tasks", "weeks"}, "duty", "需要 tasks 和 weeks")
        tasks, weeks = duty["tasks"], duty["weeks"]
        _check(isinstance(tasks, list) and len(tasks) == 7 and all(t == "" or _name(t) for t in tasks),
               "duty.tasks", "需要七个分工，未安排填空字符串")
        _check(isinstance(weeks, dict), "duty.weeks", "应按周一日期分组")
        for monday, names in weeks.items():
            field = f"duty.weeks.{monday}"
            _check(_date(monday, field).weekday() == 0, field, "必须是周一")
            _check(isinstance(names, list) and len(names) == 7 and all(n is None or _name(n) for n in names),
                   field, "需要七个姓名，未安排填 null")
        return duty

    labels = {day: set() for day in DAYS}
    for monday, tasks in duty.items():
        field = f"duty.{monday}"
        _check(_date(monday, field).weekday() == 0, field, "必须是周一")
        _check(isinstance(tasks, list), field, "应为值日列表")
        for i, task in enumerate(tasks):
            _check(isinstance(task, dict) and task.get("day") in DAYS
                   and _name(task.get("task")) and _name(task.get("name")),
                   f"{field}[{i}]", "需要有效的 day、task 和 name")
            labels[task["day"]].add(task["task"])
    headers = [next(iter(items)) if len(items) == 1 else "" for items in labels.values()]
    weeks = {}
    for monday, entries in duty.items():
        row = [[] for day in DAYS]
        for entry in entries:
            index = DAYS.index(entry["day"])
            suffix = "" if headers[index] else f"（{entry['task']}）"
            row[index].append(entry["name"] + suffix)
        weeks[monday] = ["、".join(names) or None for names in row]
    return {"tasks": headers, "weeks": weeks}

def _validate_layout(data: Config) -> None:
    _check(isinstance(data, dict), "display.layout", "应为对象")
    for key, value in data.items():
        name = f"display.layout.{key}"
        if key == "sidebar_align":
            _check(value in ("outer", "center", "inner"), name, "应为 outer、center 或 inner")
            continue
        _check(key in LAYOUT_LIMITS, name, "不是有效的排版项")
        bounds = LAYOUT_LIMITS[key]
        low, high = bounds["min"], bounds["max"]
        _check(type(value) is int and low <= value <= high, name, f"应为 {low} 至 {high} 的整数")
    layout = Layout(**data)
    rows = (("时钟", layout.clock_top, layout.clock_size), ("提示语", layout.note_top, layout.note_size),
            ("当前课程", layout.title_top, layout.title_size), ("倒计时", layout.subtitle_top, layout.subtitle_size))
    for (previous, top, size), (name, next_top, _) in zip(rows, rows[1:]):
        _check(top + size <= next_top, f"{previous}与{name}重叠，", f"请将{name}距顶部设为至少 {top + size} 像素，或缩小{previous}字号")
    _check(layout.subtitle_top + layout.subtitle_size <= 1000, "倒计时", "距顶部加字号不能超过 1000")

def _validate_extras(config: Config) -> None:
    lines = config.get("extra_text", [])
    _check(isinstance(lines, list) and all(isinstance(line, str) for line in lines), "extra_text", "应为文本列表")

    if "duty" in config:
        duty_table(config["duty"])

    for key in ("birthdays", "remote"):
        if key in config:
            _check(isinstance(config[key], dict) and isinstance(config[key].get("enabled"), bool),
                   f"{key}.enabled", "应为布尔值")
    port = config.get("remote", {}).get("port", REMOTE_PORT)
    _check(type(port) is int and 1024 <= port <= 65535, "remote.port", "应为 1024 至 65535 的整数")
    if "birthdays" in config:
        birthdays = config["birthdays"]
        _time(birthdays.get("time"), "birthdays.time")
        minutes = birthdays.get("duration_minutes", BIRTHDAY_MINUTES)
        _check(type(minutes) is int and 1 <= minutes <= 1440, "birthdays.duration_minutes", "应为 1 至 1440 的整数")
        students = birthdays.get("students")
        _check(isinstance(students, list), "birthdays.students", "应为学生列表")
        for i, student in enumerate(students):
            field = f"birthdays.students[{i}]"
            _check(isinstance(student, dict) and _name(student.get("name")), field, "需要姓名")
            _date(f"2000-{student.get('date')}", f"{field}.date")

    display = config.get("display", {})
    _check(isinstance(display, dict), "display", "应为对象")
    _check(display.get("schedule_side", "left") in ("left", "right"), "display.schedule_side", "应为 left 或 right")
    _check(display.get("in_class", "time_range") in ("time_range", "countdown"),
           "display.in_class", "应为 time_range 或 countdown")
    font = display.get("font_file", "")
    _check(isinstance(font, str) and (not font or re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]+\.ttf', font, re.I)),
           "display.font_file", "请填写 fonts 文件夹中的 TTF 文件名")
    _validate_layout(display.get("layout", {}))
    colors = display.get("colors", {})
    _check(isinstance(colors, dict), "display.colors", "应为对象")
    for key, value in colors.items():
        _check(key in COLOR_KEYS, f"display.colors.{key}", "不是有效的颜色项")
        _check(isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) is not None,
               f"display.colors.{key}", "应为 #RRGGBB 格式的颜色")
    for key in ("theme", "before_school", "after_school", "note"):
        _check(isinstance(display.get(key, ""), str), f"display.{key}", "应为文本")

def validate_config(config: Config) -> None:
    _check(isinstance(config, dict), "配置", "最外层必须是 JSON 对象")
    _validate_schedule(config)
    _validate_extras(config)

def _unique_keys(pairs: list[tuple[str, Any]]) -> Config:
    result = {}
    for key, value in pairs:
        _check(key not in result, key, "字段重复")
        result[key] = value
    return result

def _invalid_number(value: str) -> None:
    raise ValueError(f"JSON 不支持 {value}")

def load_config(path: str | Path = DEFAULT_PATH) -> Config:
    with Path(path).open(encoding="utf-8-sig") as file:
        config = json.load(file, object_pairs_hook=_unique_keys, parse_constant=_invalid_number)
    validate_config(config)
    return config

def save_config(config: Config, path: str | Path = DEFAULT_PATH, *, expected: FileVersion | None = None) -> None:
    validate_config(config)
    text = json.dumps(config, ensure_ascii=False, allow_nan=False, indent=2)
    path = Path(path)
    temp = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False)
    try:
        with temp:
            temp.write(text + "\n")
        if expected is not None and (file_version(expected[0]) != expected or (expected[0] != path and path.exists())):
            raise FileExistsError("保存期间配置已变化")
        Path(temp.name).replace(path)
    finally:
        Path(temp.name).unlink(missing_ok=True)

def file_version(path: Path) -> FileVersion:
    info = path.stat()
    return path, info.st_ino, info.st_size, info.st_mtime_ns

class ConfigFile:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = DEFAULT_PATH if path is None else Path(path)
        self.source = EXAMPLE_PATH if path is None and not self.path.exists() else self.path
        self.version = file_version(self.source)
        self.config = load_config(self.source)

    def reload(self) -> bool:
        try:
            path = self.source
            if path != self.path and self.path.exists():
                path = self.path
            version = file_version(path)
        except OSError:
            return False
        if version == self.version:
            return False
        try:
            config = load_config(path)
        except OSError:
            return False
        except (ValueError, RecursionError):
            self.version = version
            return False
        self.source = path
        self.version = version
        if config == self.config:
            return False
        self.config = config
        return True
