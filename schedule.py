from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from operator import attrgetter
from config import BIRTHDAY_MINUTES, Config, DAYS, duty_table, validate_config

DAY_NAMES = "一二三四五六日"

@dataclass(frozen=True)
class Period:
    start: int
    end: int
    name: str | None
    is_break: bool

@dataclass(frozen=True)
class DaySchedule:
    periods: tuple[Period, ...]
    lessons: tuple[Period, ...]
    sidebar: tuple[Period, ...]

@dataclass(frozen=True)
class ScheduleState:
    title: str
    subtitle: str
    current_class: Period | None
    next_class: Period | None
    remaining_seconds: int | None
    sidebar: tuple[Period, ...]
    duty: tuple[str, ...] = ()

def number_to_time(number: int) -> str:
    minute = number // 60
    hour = minute // 60
    minute = minute % 60
    return f"{str(hour).rjust(2,'0')}:{str(minute).rjust(2,'0')}"

def time_to_number(now: datetime | time) -> int:
    return (now.hour * 60 + now.minute) * 60 + now.second

def countdown_text(delta_time: int) -> str:
    delta_minute = delta_time // 60
    delta_second = delta_time % 60
    if delta_minute == 0:
        return f"{delta_second}秒"
    if delta_second == 0:
        return f"{delta_minute}分钟"
    return f"{delta_minute}分{delta_second}秒"

def _build_day(starts: list[int], row: list[str | None], breaks: set[str], visible: set[str]) -> DaySchedule:
    periods = []
    start = 0
    for i, name in enumerate(row):
        if i + 1 < len(row) and name == row[i + 1]:
            continue
        end = starts[i + 1] if i + 1 < len(row) else 86400
        periods.append(Period(start, end, name, name is None or name in breaks))
        start = end
    lessons = tuple(p for p in periods if not p.is_break)
    sidebar = tuple(p for p in periods if not p.is_break or p.name in visible)
    return DaySchedule(tuple(periods), lessons, sidebar)

class Schedule:
    def __init__(self, config: Config) -> None:
        validate_config(config)
        starts = [time_to_number(time.fromisoformat(t)) for t in config["periods"]]
        breaks = set(config["breaks"])
        visible = set(config["visible_breaks"])
        self.week = {day: _build_day(starts, row, breaks, visible) for day, row in config["week"].items()}
        self.overrides = config["overrides"].copy()
        duty = duty_table(config.get("duty", {}))
        labels = [f"{task}/周{day}" if task else f"周{day}" for task, day in zip(duty["tasks"], DAY_NAMES)]
        self.duty = {
            date.fromisoformat(monday): tuple(f"{label}：{name}" for label, name in zip(labels, names) if name)
            for monday, names in duty["weeks"].items()
        }
        birthdays = config.get("birthdays", {})
        self.birthdays = {}
        if birthdays.get("enabled"):
            start = time.fromisoformat(birthdays["time"])
            self.birthday_start = timedelta(seconds=time_to_number(start))
            self.birthday_duration = birthdays.get("duration_minutes", BIRTHDAY_MINUTES) * 60
            for student in birthdays["students"]:
                self.birthdays.setdefault(student["date"], []).append(student["name"])
        display = config.get("display", {})
        self.note = display.get("note", "")
        self.in_class = display.get("in_class", "time_range")
        self.before_school = display.get("before_school", "早上好")
        self.after_school = display.get("after_school", "没课了")

    def note_at(self, now: datetime) -> str:
        names = self.birthdays.get(now.strftime("%m-%d"))
        return "、".join(names) + " 生日快乐！" if names else self.note

    def birthday_at(self, now: datetime) -> tuple[str, ...]:
        if not self.birthdays:
            return ()
        shifted = now - self.birthday_start
        if time_to_number(shifted) >= self.birthday_duration:
            return ()
        return tuple(self.birthdays.get(shifted.strftime("%m-%d"), ()))

    def at(self, now: datetime) -> ScheduleState:
        monday = now.date() - timedelta(days=now.weekday())
        duty = self.duty.get(monday, ())
        today = self.overrides.get(now.date().isoformat(), DAYS[now.weekday()])
        if today == "holiday":
            return ScheduleState("放假", self.after_school, None, None, None, (), duty)

        day = self.week[today]
        if not day.lessons:
            title = "周末" if today in ("sat", "sun") else "休息"
            return ScheduleState(title, self.after_school, None, None, None, (), duty)

        now_value = time_to_number(now)
        pointer = bisect_right(day.periods, now_value, key=attrgetter("start")) - 1
        current = day.periods[pointer]
        pointer_next = bisect_right(day.lessons, now_value, key=attrgetter("start"))
        next_class = day.lessons[pointer_next] if pointer_next < len(day.lessons) else None

        if current.name is not None and not current.is_break:
            delta_time = current.end - now_value
            if self.in_class == "countdown":
                subtitle = countdown_text(delta_time) + "后下课"
            else:
                subtitle = number_to_time(current.start) + "~" + number_to_time(current.end)
            return ScheduleState(current.name, subtitle, current, next_class, delta_time, day.sidebar, duty)

        if next_class is None:
            return ScheduleState("放学", self.after_school, None, None, None, day.sidebar, duty)

        title = current.name or (self.before_school if pointer_next == 0 else "课间")
        delta_time = next_class.start - now_value
        subtitle = f"{countdown_text(delta_time)}后{next_class.name}"
        return ScheduleState(title, subtitle, None, next_class, delta_time, day.sidebar, duty)
