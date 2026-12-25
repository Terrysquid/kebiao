from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from config import ConfigFile, EXAMPLE_PATH, load_config, save_config
from remote import Remote
from schedule import Schedule

class RemoteTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings.json"
        self.config = load_config(EXAMPLE_PATH)
        save_config(self.config, self.path)
        self.settings = ConfigFile(self.path)
        self.server = Remote(self.settings, 0)
        self.addCleanup(self.server.close)
        self.url = f"http://127.0.0.1:{self.server.port}"
        self.config["remote"]["port"] = self.server.port
        save_config(self.config, self.path)
        self.settings.reload()
        self.opener = build_opener(ProxyHandler({}))

    def request(self, data: dict | None = None, status: int = 200, origin: str = "", page: str = "text") -> dict:
        headers = {"Content-Type": "application/json", "Origin": origin or self.url}
        body = json.dumps(data).encode() if data is not None else None
        request = Request(self.url + "/api/" + page, body, headers)
        try:
            response = self.opener.open(request, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            self.assertEqual(response.status, status)
            return json.load(response)

    def edit_text(self, **fields: str) -> dict:
        current = self.request()["text"]
        return {"previous": current, "text": {**current, **fields}}

    def test_plain_text(self) -> None:
        self.assertEqual(self.request()["text"]["extra_text"], "")
        text = '第一行\r\n\r\n"第二行"\\n\n/extra_text "abc"'
        lines = ["第一行", "", '"第二行"\\n', '/extra_text "abc"']
        self.request(self.edit_text(extra_text=text))
        self.assertTrue(self.settings.reload())
        self.assertEqual(self.settings.config["extra_text"], lines)
        self.assertEqual(self.request()["text"]["extra_text"], "\n".join(lines))
        self.request(self.edit_text(extra_text=""))
        self.assertEqual(load_config(self.path)["extra_text"], [])

    def test_only_extra_text_changes(self) -> None:
        self.config["display"]["note"] = "保留这行"
        save_config(self.config, self.path)
        data = self.edit_text(extra_text="第一行\n第二行")
        self.request({**data, "display": {}}, 400)
        self.request(self.edit_text(extra_text="a" * 4097, note="未保存"), 400)
        self.request(data, 403, "https://example.org")
        self.assertEqual(load_config(self.path), self.config)
        self.request(data)
        self.config["extra_text"] = ["第一行", "第二行"]
        self.assertEqual(load_config(self.path), self.config)
        self.request(data, 409)
        self.assertEqual(load_config(self.path), self.config)

    def test_display_and_conflicts(self) -> None:
        self.config["display"]["theme"] = "classic"
        save_config(self.config, self.path)
        result = self.request(page="display")
        self.assertEqual(set(result), {"display", "options"})
        self.assertEqual(result["options"]["defaults"], self.config["display"]["layout"])
        current = result["display"]
        self.assertNotIn("theme", current)
        self.assertEqual(set(current), {"colors", "layout", "font_file", "schedule_side", "in_class"})
        updated = {**current, "colors": {**current["colors"], "background": "#abcdef"}}
        data = {"previous": current, "display": updated}
        self.request(self.edit_text(extra_text="作业"))
        self.assertEqual(self.request(data, page="display")["display"], updated)
        self.request(data, 409, page="display")
        self.config["display"].update(updated)
        self.config["extra_text"] = ["作业"]
        self.assertTrue(self.settings.reload())
        self.assertEqual(self.settings.config, self.config)

    def test_display_layout_and_fonts(self) -> None:
        del self.config["display"]["layout"]
        del self.config["display"]["colors"]["stroke"]
        save_config(self.config, self.path)
        folder = self.path.parent / "fonts"
        folder.mkdir()
        for name in ("新字体.TTF", "notes.txt"):
            (folder / name).touch()
        with patch("remote.APP_DIR", self.path.parent):
            result = self.request(page="display")
            self.assertEqual(result["options"]["fonts"], ["新字体.TTF"])
            current = result["display"]
            self.assertEqual(current["layout"], result["options"]["defaults"])
            layout = dict(current["layout"], line_spacing=12, info_size=32, sidebar_align="center")
            updated = dict(current, layout=layout, font_file="新字体.TTF")
            data = {"previous": current, "display": updated}
            self.request(data, page="display")
            self.assertTrue(self.settings.reload())
            self.config["display"].update(updated)
            self.assertEqual(self.settings.config, self.config)
            self.request(data, 409, page="display")
            for invalid in ({"layout": {}}, {"layout": dict(layout, clock_size=True)},
                            {"layout": dict(layout, title_top=550)}, {"layout": dict(layout, line_spacing=-1)},
                            {"font_file": "../bad.ttf"}, {"font_file": "missing.ttf"}):
                self.request({"previous": updated, "display": {**updated, **invalid}}, 400, page="display")
            self.assertEqual(load_config(self.path), self.config)

    def test_save_text_once(self) -> None:
        display = self.request(page="display")["display"]
        prompts = {"note": "加油", "before_school": "早安", "after_school": "明天见"}
        data = self.edit_text(extra_text="作业\n公告", **prompts)
        with patch("remote.save_config", wraps=save_config) as save:
            self.assertEqual(self.request(data), {"text": data["text"]})
            save.assert_called_once()
        self.request({"previous": display, "display": {**display, "schedule_side": "right"}}, page="display")
        self.config["display"].update(prompts, schedule_side="right")
        self.config["extra_text"] = ["作业", "公告"]
        self.assertEqual(load_config(self.path), self.config)

    def test_concurrent_text_edits(self) -> None:
        homework = self.edit_text(extra_text="作业")
        conflict = self.edit_text(extra_text="覆盖", after_school="不应保存")
        self.request(self.edit_text(note="新提示"))
        result = self.request(homework)["text"]
        self.assertEqual(result["note"], "新提示")
        self.assertEqual(result["extra_text"], "作业")
        self.request(conflict, 409)
        self.assertEqual(self.request()["text"], result)

    def test_birthdays(self) -> None:
        result = self.request(page="birthdays")
        self.assertEqual(result, {"birthdays": self.config["birthdays"]})
        current = result["birthdays"]
        updated = {"enabled": False, "time": "08:15", "duration_minutes": 5,
                   "students": [{"name": "同学丙", "date": "02-29"}]}
        data = {"previous": current, "birthdays": updated}
        self.assertEqual(self.request(data, page="birthdays"), {"birthdays": updated})
        self.request(data, 409, page="birthdays")
        self.config["birthdays"] = updated
        self.assertEqual(load_config(self.path), self.config)

    def test_schedule_and_overrides(self) -> None:
        current = self.request(page="schedule")["schedule"]
        self.assertEqual(set(current), {"periods", "week", "breaks", "visible_breaks", "overrides"})
        week = {day: [None, "数学", "数学", "休息", None] for day in current["week"]}
        week["mon"][1] = "物理"
        updated = {
            "periods": ["00:00", "08:00", "08:20", "08:40", "09:00"],
            "week": week, "breaks": ["休息"], "visible_breaks": ["休息"],
            "overrides": {"2026-09-12": "mon", "2026-09-14": "holiday"}
        }
        data = {"previous": current, "schedule": updated}
        self.request(self.edit_text(extra_text="保留文字"))
        self.assertEqual(self.request(data, page="schedule"), {"schedule": updated})
        self.request(data, 409, page="schedule")
        self.config.update(updated, extra_text=["保留文字"])
        self.assertTrue(self.settings.reload())
        self.assertEqual(self.settings.config, self.config)
        schedule = Schedule(self.settings.config)
        self.assertEqual(schedule.at(datetime(2026, 9, 12, 8, 5)).title, "物理")
        self.assertEqual(schedule.at(datetime(2026, 9, 14, 8, 5)).title, "放假")
        self.assertEqual(schedule.at(datetime(2026, 9, 8, 8, 5)).current_class.end, 8 * 3600 + 40 * 60)

    def test_five_minute_schedule(self) -> None:
        current = self.request(page="schedule")["schedule"]
        periods = [f"{n // 60:02}:{n % 60:02}" for n in range(0, 1440, 5)]
        week = {day: ["信息技术课"] * len(periods) for day in current["week"]}
        updated = {**current, "periods": periods, "week": week}
        self.request({"previous": current, "schedule": updated}, page="schedule")
        again = {**updated, "overrides": {}}
        self.request({"previous": updated, "schedule": again}, page="schedule")
        self.assertEqual(self.request(page="schedule")["schedule"], again)

    def test_duty_page(self) -> None:
        original = self.config["duty"]
        self.assertEqual(self.request(page="duty"), {"duty": original})
        updated = {
            "tasks": ["一组", "", "", "", "", "", ""],
            "weeks": {"2026-09-07": ["甲", None, None, None, None, "乙（扫地）", None]}
        }
        data = {"duty": updated, "previous": original}
        self.request(self.edit_text(extra_text="通知"))
        self.assertEqual(self.request(data, page="duty"), {"duty": updated})
        self.request(data, 409, page="duty")
        self.config.update(duty=updated, extra_text=["通知"])
        self.assertTrue(self.settings.reload())
        self.assertEqual(self.settings.config, self.config)
        state = Schedule(self.settings.config).at(datetime(2026, 9, 10))
        self.assertEqual(state.duty, ("一组/周一：甲", "周六：乙（扫地）"))

    def test_legacy_duty(self) -> None:
        self.config["duty"] = {
            "2026-09-07": [{"day": "mon", "task": "扫地", "name": "甲"},
                           {"day": "mon", "task": "扫地", "name": "乙"},
                           {"day": "wed", "task": "讲台", "name": "丙"}],
            "2026-09-14": [{"day": "wed", "task": "黑板", "name": "丁"}]
        }
        save_config(self.config, self.path)
        duty = self.request(page="duty")["duty"]
        self.assertEqual(duty["tasks"], ["扫地"] + [""] * 6)
        self.assertEqual(duty["weeks"]["2026-09-07"][:3], ["甲、乙", None, "丙（讲台）"])
        self.assertEqual(duty["weeks"]["2026-09-14"][2], "丁（黑板）")
        self.assertEqual(load_config(self.path), self.config)
        self.request({"previous": duty, "duty": duty}, page="duty")
        self.assertEqual(load_config(self.path)["duty"], duty)

    def test_missing_duty(self) -> None:
        del self.config["duty"]
        save_config(self.config, self.path)
        self.assertEqual(self.request(page="duty"), {"duty": {"tasks": [""] * 7, "weeks": {}}})

    def test_remote_is_local_only(self) -> None:
        for data in (None, b'{"enabled":false}'):
            with self.assertRaises(HTTPError) as caught:
                self.opener.open(self.url + "/api/remote", data=data, timeout=3)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.close()
        self.assertEqual(load_config(self.path), self.config)

    def test_allowed_fields(self) -> None:
        for key, fields in (
            ("text", {"note": 42, "extra_text": "无效修改"}),
            ("text", {"extra_text": ["abc"]}),
            ("text", {"schedule_side": "right"}),
            ("display", {"note": "错误栏目"}),
            ("display", {"schedule_side": "center"}),
            ("display", {"colors": {"text": "#ffffff"}}),
            ("display", {"colors": {**self.config["display"]["colors"], "text": "bad"}}),
            ("display", {"remote": {}}),
            ("schedule", {"remote": {"enabled": False}}),
            ("schedule", {"duty": {}}),
            ("schedule", {"periods": ["00:00", "00:00"]}),
            ("schedule", {"week": {**self.config["week"], "wed": []}}),
            ("schedule", {"week": {**self.config["week"], "remote": []}}),
            ("schedule", {"visible_breaks": ["数学"]}),
            ("schedule", {"overrides": {"2026-02-30": "holiday"}}),
            ("schedule", {"overrides": {"2026-05-03": "sunday"}}),
            ("duty", {"tasks": [""] * 6}),
            ("duty", {"tasks": [None] * 7}),
            ("duty", {"weeks": {"2026-09-08": [None] * 7}}),
            ("duty", {"weeks": {"2026-09-07": [None] * 6}}),
            ("duty", {"weeks": {"2026-09-07": [None] * 6 + [" "]}}),
            ("duty", {"remote": {"enabled": False}}),
            ("birthdays", {"enabled": "false"}),
            ("birthdays", {"time": "24:00"}),
            ("birthdays", {"duration_minutes": 0}),
            ("birthdays", {"duration_minutes": 1441}),
            ("birthdays", {"students": [{"name": "甲", "date": "02-30"}]}),
            ("birthdays", {"students": [{"name": "甲", "date": "02-29", "id": 42}]})
        ):
            current = self.request(page=key)[key]
            self.request({"previous": current, key: {**current, **fields}}, 400, page=key)
        self.assertEqual(load_config(self.path), self.config)

    def test_optional_sections(self) -> None:
        for key in ("display", "birthdays"):
            del self.config[key]
        save_config(self.config, self.path)
        self.assertEqual(self.request(page="birthdays")["birthdays"]["duration_minutes"], 10)
        for key, change in (("display", {"in_class": "countdown"}), ("birthdays", {"enabled": True})):
            current = self.request(page=key)[key]
            self.config[key] = {**current, **change}
            self.request({"previous": current, key: self.config[key]}, page=key)
        self.assertEqual(load_config(self.path), self.config)

    def test_invalid_or_disabled(self) -> None:
        data = self.edit_text(extra_text="abc")
        self.path.write_text("{", encoding="utf-8")
        self.request(data, 503)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{")
        self.config["remote"]["enabled"] = False
        save_config(self.config, self.path)
        self.request(data, 503)
        self.assertEqual(load_config(self.path), self.config)

    def test_first_save_creates_local_file(self) -> None:
        local = self.path.with_name("新配置.json")
        with patch("config.DEFAULT_PATH", local), patch("config.EXAMPLE_PATH", self.path):
            self.server.settings = ConfigFile()
        self.request(self.edit_text(extra_text="abc"))
        self.assertEqual(load_config(local)["extra_text"], ["abc"])
        self.assertEqual(load_config(self.path), self.config)

if __name__ == "__main__":
    unittest.main()
