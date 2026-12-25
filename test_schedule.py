from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from config import ConfigFile, load_config, save_config, validate_config
from schedule import Schedule, ScheduleState

EXAMPLE = Path(__file__).parent / "examples" / "settings.example.json"

class ConfigTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        config = load_config(EXAMPLE)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "课表.json"
            save_config(config, path)
            self.assertEqual(load_config(path), config)
            self.assertIn("午休", path.read_text(encoding="utf-8"))
            config["extra_text"] = ["#1", "", "换教室", "  保留空格  "]
            save_config(config, path)
            self.assertEqual(load_config(path), config)

    def test_config_reload(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "课表.json"
            config = load_config(EXAMPLE)
            save_config(config, path)
            settings = ConfigFile(path)
            with patch("config.load_config") as read:
                self.assertFalse(settings.reload())
                read.assert_not_called()
            path.write_text('{"week":', encoding="utf-8")
            self.assertFalse(settings.reload())
            path.write_text('{"periods": []}', encoding="utf-8")
            self.assertFalse(settings.reload())
            self.assertEqual(settings.config, config)
            config["extra_text"] = ["明天换教室"]
            save_config(config, path)
            with patch("config.load_config", side_effect=PermissionError):
                self.assertFalse(settings.reload())
            self.assertTrue(settings.reload())
            self.assertEqual(settings.config, config)
            save_config(config, path)
            self.assertFalse(settings.reload())
            config["display"]["before_school"] = "早安"
            save_config(config, path)
            self.assertTrue(settings.reload())
            self.assertEqual(settings.config, config)

    def test_config_created_after_startup(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            with patch("config.DEFAULT_PATH", path):
                settings = ConfigFile()
            self.assertEqual(settings.config, load_config(EXAMPLE))
            with self.assertRaises(FileNotFoundError):
                ConfigFile(path)
            config = load_config(EXAMPLE)
            config["display"]["note"] = "欢迎回来"
            save_config(config, path)
            self.assertTrue(settings.reload())
            path.unlink()
            self.assertFalse(settings.reload())
            self.assertEqual(settings.config, config)
            save_config(load_config(EXAMPLE), path)
            self.assertTrue(settings.reload())
            self.assertEqual(settings.config, load_config(EXAMPLE))

    def test_failed_save_keeps_original(self) -> None:
        config = load_config(EXAMPLE)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            save_config(config, path)
            original = path.read_bytes()
            config["week"]["mon"].pop()
            with self.assertRaisesRegex(ValueError, "week.mon"):
                save_config(config, path)
            self.assertEqual(path.read_bytes(), original)
            with patch.object(Path, "replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    save_config(load_config(EXAMPLE), path)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_bad_json(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            for text in ('{"a":1,"a":2}', '{"a":NaN}', "{'week': {}}", "[]"):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    path.write_text(text, encoding="utf-8")
                    load_config(path)

    def test_invalid_fields(self) -> None:
        cases = [
            ("periods", ["08:00"]), ("periods", ["00:00", "09:00", "08:00"]),
            ("periods", ["00:00", "00:00"]), ("periods", ["00:00", "24:00"]),
            ("week", {}), ("breaks", [None]), ("visible_breaks", ["数学"]),
            ("overrides", {"2026-02-29": "mon"}), ("overrides", {"2026-09-07": "周一"}),
            ("duty", {"2026-09-08": []}), ("extra_text", "通知"), ("extra_text", ["通知", 1]),
            ("display", {"in_class": "no"}), ("remote", {"enabled": "否"}),
            ("display", {"layout": []}), ("display", {"layout": {"unknown": 10}}),
            ("display", {"layout": {"sidebar_align": "left"}}), ("display", {"layout": {"stroke_width": 9}}),
            ("display", {"layout": {"info_size": "45"}}), ("display", {"layout": {"clock_size": False}}),
            ("display", {"font_file": 123}), ("display", {"font_file": "demo.txt"}),
            ("display", {"font_file": "../demo.ttf"}), ("display", {"font_file": r"..\demo.ttf"}),
            ("display", {"before_school": 123}), ("display", {"colors": "classic"}),
            ("display", {"colors": {"text": "#fff"}}), ("display", {"colors": {"background": None}}),
            ("display", {"colors": {"break_text": "#abcdefg"}}), ("display", {"colors": {"typo": "#abcdef"}}),
            ("birthdays", {"enabled": True, "time": "7:5"})
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                config = load_config(EXAMPLE)
                config[field] = value
                with self.assertRaisesRegex(ValueError, field):
                    validate_config(config)

    def test_blank_cell_and_leap_day(self) -> None:
        config = load_config(EXAMPLE)
        config["birthdays"]["students"][0]["date"] = "02-29"
        validate_config(config)
        config["week"]["wed"][1] = "   "
        with self.assertRaisesRegex(ValueError, "week.wed"):
            validate_config(config)

class ScheduleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(EXAMPLE)
        self.schedule = Schedule(self.config)

    def at(self, day: int, clock: str) -> ScheduleState:
        return self.schedule.at(datetime.fromisoformat(f"2026-09-{day:02d}T{clock}"))

    def test_before_school(self) -> None:
        self.config["display"]["before_school"] = "早安"
        self.schedule = Schedule(self.config)
        self.assertEqual(self.at(7, "07:59:59").title, "早安")
        self.assertEqual(self.at(7, "07:59:59").subtitle, "1秒后BM SL")
        self.assertEqual(self.at(7, "08:00").title, "BM SL")
        self.assertEqual(self.at(7, "08:40").title, "课间")
        self.assertEqual(self.at(7, "20:45").title, "放学")
        self.assertEqual(self.at(13, "07:30").title, "周末")
        self.config["week"]["mon"][0] = "升旗仪式"
        self.schedule = Schedule(self.config)
        self.assertEqual(self.at(7, "07:30").title, "升旗仪式")

    def test_legacy_display(self) -> None:
        self.config["display"] = {"theme": "classic"}
        self.schedule = Schedule(self.config)
        self.assertEqual(self.at(7, "07:30").title, "早上好")

    def test_legacy_countdown(self) -> None:
        self.assertEqual(self.at(7, "07:59:59").subtitle, "1秒后BM SL")
        self.assertEqual(self.at(7, "08:40").subtitle, "5分钟后BM SL")
        self.assertEqual(self.at(7, "08:42:30").subtitle, "2分30秒后BM SL")
        self.assertEqual(self.at(7, "09:26").title, "升旗仪式")
        self.assertEqual(self.at(7, "09:26").subtitle, "9分钟后L&L HL")

    def test_lesson_and_boundary(self) -> None:
        state = self.at(7, "08:00")
        self.assertEqual(state.current_class.name, "BM SL")
        self.assertEqual(state.next_class.start, 8 * 3600 + 45 * 60)
        self.assertEqual(state.subtitle, "08:00~08:40")
        self.assertEqual(state.remaining_seconds, 2400)
        self.assertEqual(self.at(7, "08:39:59").remaining_seconds, 1)
        self.assertIsNone(self.at(7, "08:40").current_class)
        self.assertEqual(self.at(7, "08:45").subtitle, "08:45~09:25")

    def test_merge_before_filtering(self) -> None:
        self.assertEqual([p.name for p in self.at(7, "08:40").sidebar[:2]], ["BM SL", "BM SL"])
        self.config["week"]["mon"][2] = "BM SL"
        self.schedule = Schedule(self.config)
        state = self.at(7, "08:40")
        self.assertEqual(state.subtitle, "08:00~09:25")
        self.assertEqual(state.next_class.name, "L&L HL")
        self.assertEqual([p.name for p in state.sidebar[:2]], ["BM SL", "L&L HL"])
        self.assertEqual(len(self.config["week"]["mon"]), len(self.config["periods"]))

    def test_skipping_breaks_does_not_merge_them(self) -> None:
        state = self.at(9, "10:15")
        self.assertEqual(state.title, "课间")
        self.assertEqual(state.subtitle, "150分钟后BM SL")
        self.assertEqual(self.at(9, "10:20").title, "空课")
        self.assertEqual(self.at(9, "11:45").subtitle, "60分钟后BM SL")
        self.assertEqual([p.name for p in state.sidebar if p.is_break], ["空课", "空课", "午休"])
        self.config["visible_breaks"] = []
        self.schedule = Schedule(self.config)
        hidden = self.at(9, "10:15")
        self.assertFalse(any(p.is_break for p in hidden.sidebar))
        self.assertEqual(hidden.subtitle, state.subtitle)
        self.assertEqual(self.at(9, "11:45").title, "午休")

    def test_last_class_and_trailing_breaks(self) -> None:
        self.config["display"]["in_class"] = "countdown"
        self.config["display"]["after_school"] = "明天见"
        self.config["week"]["fri"][14:16] = ["课间", "空课"]
        self.schedule = Schedule(self.config)
        state = self.at(11, "14:09:59")
        self.assertEqual(state.subtitle, "1秒后下课")
        self.assertIsNone(state.next_class)
        end = self.at(11, "14:10")
        self.assertEqual((end.title, end.subtitle), ("放学", "明天见"))
        self.assertIsNone(end.remaining_seconds)

    def test_overrides_and_date_changes(self) -> None:
        self.assertEqual(self.at(12, "08:00").title, "MAI HL")
        self.assertEqual(self.at(13, "00:00").title, "周末")
        self.assertEqual(self.at(14, "08:00").title, "放假")
        self.assertEqual(self.at(7, "20:45").title, "放学")
        self.assertEqual(self.at(8, "00:00").title, "早上好")
        self.assertEqual(self.at(8, "00:00").next_class.name, "物化生")
        self.assertEqual(self.at(7, "08:00").title, "BM SL")

    def test_birthday_note(self) -> None:
        self.config["display"]["note"] = "早安"
        schedule = Schedule(self.config)
        greeting = "同学甲、同学乙 生日快乐"
        self.assertEqual(schedule.note_at(datetime(2026, 9, 8, 23, 59, 59)), "早安")
        self.assertEqual(schedule.note_at(datetime(2026, 9, 9)), greeting)
        self.assertEqual(schedule.note_at(datetime(2026, 9, 9, 8)), greeting)
        self.assertEqual(schedule.note_at(datetime(2026, 9, 9, 23, 59, 59)), greeting)
        self.assertEqual(schedule.note_at(datetime(2026, 9, 10)), "早安")

    def test_birthday_window(self) -> None:
        names = ("同学甲", "同学乙")
        self.assertEqual(self.schedule.birthday_at(datetime(2026, 9, 9, 7, 44, 59)), ())
        for minute in (45, 50, 54):
            self.assertEqual(self.schedule.birthday_at(datetime(2026, 9, 9, 7, minute)), names)
        self.assertEqual(self.schedule.birthday_at(datetime(2026, 9, 9, 7, 55)), ())
        self.assertEqual(self.schedule.birthday_at(datetime(2026, 9, 10, 7, 45)), ())
        self.assertEqual(self.schedule.birthday_at(datetime(2027, 9, 9, 7, 54, 59)), names)

    def test_default_birthday_duration(self) -> None:
        del self.config["birthdays"]["duration_minutes"]
        schedule = Schedule(self.config)
        self.assertTrue(schedule.birthday_at(datetime(2026, 9, 9, 7, 54, 59)))
        self.assertFalse(schedule.birthday_at(datetime(2026, 9, 9, 7, 55)))
        self.config["birthdays"]["duration_minutes"] = 15
        self.assertTrue(Schedule(self.config).birthday_at(datetime(2026, 9, 9, 7, 59, 59)))

    def test_full_day_birthday(self) -> None:
        self.config["birthdays"]["duration_minutes"] = 1440
        schedule = Schedule(self.config)
        self.assertTrue(schedule.birthday_at(datetime(2026, 9, 10, 7, 44, 59)))
        self.assertFalse(schedule.birthday_at(datetime(2026, 9, 10, 7, 45)))
        self.config["birthdays"]["duration_minutes"] = 1441
        with self.assertRaisesRegex(ValueError, "birthdays.duration_minutes"):
            validate_config(self.config)

    def test_disabled_and_empty_birthdays(self) -> None:
        now = datetime(2026, 9, 9, 7, 45)
        self.config["birthdays"]["enabled"] = False
        schedule = Schedule(self.config)
        self.assertEqual(schedule.birthday_at(now), ())
        self.assertEqual(schedule.note_at(now), self.config["display"]["note"])
        self.config["birthdays"].update(enabled=True, students=[])
        self.assertEqual(Schedule(self.config).birthday_at(now), ())
        del self.config["birthdays"]
        self.assertEqual(Schedule(self.config).birthday_at(now), ())

    def test_birthday_across_midnight(self) -> None:
        self.config["birthdays"].update(time="23:55", duration_minutes=10,
                                        students=[{"name": "甲", "date": "02-29"}])
        schedule = Schedule(self.config)
        self.assertEqual(schedule.note_at(datetime(2028, 2, 29)), "甲 生日快乐")
        self.assertEqual(schedule.note_at(datetime(2028, 3, 1)), self.config["display"]["note"])
        self.assertEqual(schedule.birthday_at(datetime(2028, 2, 29, 23, 55)), ("甲",))
        self.assertEqual(schedule.birthday_at(datetime(2028, 3, 1, 0, 4, 59)), ("甲",))
        self.assertEqual(schedule.birthday_at(datetime(2028, 3, 1, 0, 5)), ())
        self.assertEqual(schedule.birthday_at(datetime(2027, 3, 1, 0, 1)), ())

    def test_weekly_duty(self) -> None:
        rows = ("第一组/周一：同学甲", "第二组/周二：同学乙",
                "第三组/周三：同学丙", "黑板、讲台/周四：同学丁")
        self.assertEqual(self.at(6, "23:59:59").duty, ())
        for day in range(7, 14):
            with self.subTest(day=day):
                self.assertEqual(self.at(day, "00:00").duty, rows)
                self.assertEqual(self.at(day, "08:00").duty, rows)
                self.assertEqual(self.at(day, "23:59:59").duty, rows)
        self.assertEqual(self.at(14, "00:00").duty[0], "第一组/周一：同学戊")
        self.assertEqual(self.at(21, "00:00").duty, ())

    def test_duty_across_year_and_overrides(self) -> None:
        self.config["duty"] = {
            "tasks": ["扫地", "", "", "", "", "讲台", ""],
            "weeks": {
                "2026-12-28": [None] * 5 + ["甲", None],
                "2027-01-04": ["乙"] + [None] * 6,
                "2027-01-11": [None] * 7
            }
        }
        self.config["overrides"] = {"2027-01-01": "holiday", "2027-01-03": "wed"}
        schedule = Schedule(self.config)
        self.assertEqual(schedule.at(datetime(2027, 1, 1)).duty, ("讲台/周六：甲",))
        self.assertEqual(schedule.at(datetime(2027, 1, 3, 23, 59, 59)).duty, ("讲台/周六：甲",))
        self.assertEqual(schedule.at(datetime(2027, 1, 4)).duty, ("扫地/周一：乙",))
        self.assertEqual(schedule.at(datetime(2027, 1, 11)).duty, ())
        del self.config["duty"]
        self.assertEqual(Schedule(self.config).at(datetime(2027, 1, 1)).duty, ())

    def test_duty_with_optional_tasks(self) -> None:
        self.config["duty"] = {
            "tasks": [""] * 7,
            "weeks": {"2026-09-07": [None] * 4 + ["甲（扫地）", "乙、丙", None]}
        }
        duty = Schedule(self.config).at(datetime(2026, 9, 12)).duty
        self.assertEqual(duty, ("周五：甲（扫地）", "周六：乙、丙"))

    def test_empty_day_and_null_gap(self) -> None:
        self.config["week"]["mon"] = [None] * len(self.config["periods"])
        self.config["week"]["tue"][2] = None
        self.schedule = Schedule(self.config)
        self.assertEqual(self.at(7, "11:00").title, "休息")
        self.assertEqual(self.at(8, "08:40").title, "课间")
        self.assertEqual(self.at(8, "08:40").subtitle, "5分钟后物化生")

    def test_five_minute_grid_and_midnight(self) -> None:
        periods = [f"{i // 60:02d}:{i % 60:02d}" for i in range(0, 1440, 5)]
        row = [None] * len(periods)
        row[96:106] = ["数学"] * 8 + ["课间"] * 2
        row[106:114] = ["物理"] * 8
        row[-1] = "自习"
        self.config["periods"] = periods
        self.config["week"] = {day: row.copy() for day in self.config["week"]}
        self.schedule = Schedule(self.config)
        self.assertEqual(self.at(7, "08:13").subtitle, "08:00~08:40")
        self.assertEqual(self.at(7, "08:40").subtitle, "10分钟后物理")
        self.assertEqual(self.at(7, "23:59:59").subtitle, "23:55~24:00")
        self.assertEqual(self.at(8, "00:00").title, "早上好")

if __name__ == "__main__":
    unittest.main()
