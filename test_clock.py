from dataclasses import replace
from datetime import datetime
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFontDatabase, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu
from clock import clock_band, clock_size, clock_text, draw_clock, draw_text, number_to_time
from view import draw_birthday, draw_view, subtitle_band
from config import Colors, Layout, load_config
from schedule import Schedule
from main import FullScreen, RemoteDialog, SimulationDialog, Surface

EXAMPLE = Path(__file__).parent / "examples" / "settings.example.json"

class TimeTest(unittest.TestCase):
    def test_time_labels(self) -> None:
        for seconds, label in [(0, "00:00"), (28799, "07:59"), (28800, "08:00"), (86399, "23:59")]:
            self.assertEqual(number_to_time(seconds), label)

    def test_date_and_padding(self) -> None:
        self.assertEqual(clock_text(datetime(2025, 2, 27, 1, 40, 5)), "2025/2/27 01:40:05")
        self.assertEqual(clock_text(datetime(2026, 12, 31, 23, 59, 59)), "2026/12/31 23:59:59")
        self.assertEqual(clock_text(datetime(2027, 1, 1)), "2027/1/1 00:00:00")

class RenderingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
        for name in ("STKAITI.TTF", "simkai.ttf", "msyh.ttc", "segoeui.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name)
            if path.is_file() and QFontDatabase.addApplicationFont(str(path)) >= 0:
                break

    def test_scaling_and_repaint_area(self) -> None:
        for width, height, pixels in [(1920, 1080, 40), (2880, 1920, 60), (1440, 960, 30),
                                      (1366, 768, 28), (3840, 2160, 80)]:
            with self.subTest(screen=(width, height)):
                size = QSize(width, height)
                self.assertEqual(clock_size(size), pixels)
                band = clock_band(size)
                self.assertEqual(band.top(), round(height * 100 / 1080))
                canvas = QImage(size, QImage.Format_RGB32)
                canvas.fill(QColor(Colors.background))
                blank = canvas.copy()
                with QPainter(canvas) as painter:
                    painter.setPen(QColor(Colors.text))
                    draw_clock(painter, size, "2026/12/31 23:59:59")
                self.assertNotEqual(canvas, blank)
                scan = canvas.copy(band).convertToFormat(QImage.Format_Grayscale8)
                rows = bytes(scan.constBits())
                ink = [i % scan.bytesPerLine() for i, val in enumerate(rows)
                       if val < 150 and i % scan.bytesPerLine() < width]
                self.assertLess(abs((max(ink) + min(ink)) / 2 - width / 2), 5)
                with QPainter(canvas) as painter:
                    painter.fillRect(band, blank.pixelColor(0, 0))
                self.assertEqual(canvas, blank)

    def test_daily_view(self) -> None:
        config = load_config(EXAMPLE)
        schedule = Schedule(config)
        now = datetime(2026, 9, 9, 10, 15)
        state = schedule.at(now)
        note = "模拟时间"
        for width, height in [(1366, 768), (1440, 960), (1920, 1080), (3840, 2160)]:
            size = QSize(width, height)
            blank = QImage(size, QImage.Format_RGB32)
            blank.fill(QColor(Colors.background))
            left = QRect(0, 0, width // 5, height)
            right = QRect(width - width // 5, 0, width // 5, height)
            title = QRect(width // 5, height // 4, width * 3 // 5, height // 4)
            for side in ("left", "right"):
                with self.subTest(screen=size, side=side):
                    canvas = QImage(size, QImage.Format_RGB32)
                    with QPainter(canvas) as painter:
                        draw_view(painter, size, clock_text(now), state, side, note)
                    used, free = (left, right) if side == "left" else (right, left)
                    without = QImage(size, QImage.Format_RGB32)
                    with QPainter(without) as painter:
                        draw_view(painter, size, clock_text(now), replace(state, duty=()), side, note)
                    self.assertEqual(without.copy(free), blank.copy(free))
                    self.assertNotEqual(canvas.copy(free), without.copy(free))
                    x = width - width // 3 if side == "left" else 0
                    with QPainter(without) as painter:
                        region = QRect(x, 0, width // 3, height // 3)
                        painter.drawImage(region, canvas, region)
                    self.assertEqual(canvas, without)
                    for region in (used, title, subtitle_band(size), clock_band(size)):
                        self.assertNotEqual(canvas.copy(region), blank.copy(region))

    def test_classic_layout(self) -> None:
        config = load_config(EXAMPLE)
        self.assertEqual(Colors(**config["display"]["colors"]), Colors())
        self.assertEqual(config["display"]["note"], "Survive in IB!")
        self.assertEqual(config["display"]["schedule_side"], "left")
        self.assertEqual(config["extra_text"], [])
        now = datetime(2026, 9, 9, 10, 15)
        state = Schedule(config).at(now)
        for note in (config["display"]["note"], "模拟时间"):
            with self.subTest(note=note):
                canvas = QImage(1920, 1080, QImage.Format_RGB32)
                with QPainter(canvas) as painter:
                    draw_view(painter, canvas.size(), clock_text(now), state, "left", note, tuple(config["extra_text"]))
                expected = QImage(canvas.size(), QImage.Format_RGB32)
                expected.fill(QColor(Colors.background))
                with QPainter(expected) as painter:
                    painter.setPen(QColor(Colors.text))
                    draw_text(painter, 1920, 100, clock_text(now), 40)
                    draw_text(painter, 1920, 160, note, 60)
                    draw_text(painter, 1920, 350, state.title, 200)
                    draw_text(painter, 1920, 600, state.subtitle, 120)
                for region in (QRect(600, 80, 720, 180), QRect(384, 300, 1152, 520)):
                    self.assertEqual(canvas.copy(region), expected.copy(region))

    def test_font_file_selection_and_fallback(self) -> None:
        source = Path(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
        if not all((source / name).is_file() for name in ("arial.ttf", "times.ttf")):
            self.skipTest("需要两款不同的测试字体")
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("main.APP_DIR", root))
        fonts = root / "fonts"
        fonts.mkdir()
        (fonts / "STKAITI.TTF").write_bytes((source / "arial.ttf").read_bytes())
        (fonts / "测试.ttf").write_bytes((source / "times.ttf").read_bytes())
        (fonts / "bad.ttf").write_bytes(b"invalid")
        config = load_config(EXAMPLE)
        del config["display"]["font_file"]
        surface = Surface(config, datetime(2026, 9, 7, 8, 5))
        self.addCleanup(surface.close)
        surface.resize(1366, 768)
        first = surface.font_families
        self.assertTrue(first)
        band = clock_band(surface.size())
        clock = surface.grab(band).toImage()
        config["display"]["font_file"] = "测试.ttf"
        surface.set_config(config)
        self.assertTrue(surface.font_families)
        self.assertNotEqual(first, surface.font_families)
        self.assertNotEqual(clock, surface.grab(band).toImage())
        for name in ("missing.ttf", "bad.ttf", ""):
            with self.subTest(name=name):
                config["display"]["font_file"] = name
                surface.set_config(config)
                self.assertEqual(surface.font_families, ())
                self.assertFalse(surface.grab().isNull())

    def test_custom_colors(self) -> None:
        now = datetime(2026, 9, 9, 7, 30)
        config = load_config(EXAMPLE)
        config["display"]["colors"] = {"background": "#000000", "text": "#FF0000", "break_text": "#00ff00"}
        state = Schedule(config).at(now)
        colors = Colors(**config["display"]["colors"])
        canvas = QImage(1920, 1080, QImage.Format_RGBA8888)
        with QPainter(canvas) as painter:
            draw_view(painter, canvas.size(), clock_text(now), state, "left", "提示", ("通知",), colors)
        self.assertEqual(canvas.pixelColor(0, 0), QColor(colors.background))
        for region in (QRect(0, 20, 300, 135), QRect(1300, 20, 620, 270), clock_band(canvas.size()),
                       QRect(540, 160, 840, 100), QRect(384, 350, 1152, 220), subtitle_band(canvas.size())):
            sample = canvas.copy(region)
            pixels = bytes(sample.constBits())
            self.assertTrue(any(pixels[0::4]))
            self.assertFalse(any(pixels[1::4]))
        sample = canvas.copy(0, 155, 300, 135)
        pixels = bytes(sample.constBits())
        self.assertTrue(any(pixels[1::4]))
        self.assertFalse(any(pixels[0::4]))

    def test_birthday_view(self) -> None:
        for width, height in [(1920, 1080), (1440, 960), (1366, 768)]:
            with self.subTest(screen=(width, height)):
                def render(names: tuple[str, ...]) -> QImage:
                    image = QImage(width, height, QImage.Format_RGB32)
                    with QPainter(image) as painter:
                        draw_birthday(painter, image.size(), names)
                    return image

                single = render(("同学甲",))
                group = render(("同学甲", "同学乙", "同学丙", "同学丁"))
                self.assertNotEqual(single, group)
                lower = QRect(0, height // 3, width, height // 2)
                self.assertEqual(single.copy(lower), group.copy(lower))
                self.assertNotEqual(single.pixelColor(width // 2, height * 2 // 3), QColor("#f6f6f6"))
                edge = QRect(0, 0, width // 30, height)
                self.assertEqual(single.copy(edge), group.copy(edge))
                self.assertEqual(single.copy(edge.translated(width - edge.width(), 0)),
                                 group.copy(edge.translated(width - edge.width(), 0)))

    def test_extra_text(self) -> None:
        now = datetime(2026, 9, 7, 8)
        state = Schedule(load_config(EXAMPLE)).at(now)
        size = QSize(1920, 1080)

        def render(lines: tuple[str, ...], side: str = "left", duty: bool = True) -> QImage:
            canvas = QImage(size, QImage.Format_RGB32)
            with QPainter(canvas) as painter:
                current = state if duty else replace(state, duty=())
                draw_view(painter, size, clock_text(now), current, side, "", lines)
            return canvas

        first = QRect(1280, 300, 640, 30)
        gap = first.translated(0, 45)
        last = gap.translated(0, 45)
        empty = render(())
        full = render(("#1", "", "换教室"))
        self.assertEqual(full.copy(1280, 0, 640, 290), empty.copy(1280, 0, 640, 290))
        self.assertNotEqual(full.copy(first), empty.copy(first))
        self.assertEqual(full.copy(gap), empty.copy(gap))
        self.assertNotEqual(full.copy(last), empty.copy(last))
        self.assertEqual(full, render(("#1\n\n换教室",)))
        self.assertNotEqual(full.copy(first), render(("换教室",)).copy(first))
        self.assertEqual(render(("",)), empty)
        for side in ("left", "right"):
            x = 1280 if side == "left" else 0
            blank = render((), side, False)
            text = render(("换教室",), side, False)
            self.assertNotEqual(text.copy(x, 20, 640, 45), blank.copy(x, 20, 640, 45))
            self.assertEqual(text.copy(x, 80, 640, 1000), blank.copy(x, 80, 640, 1000))
            long_line = render(("", "", "", "周五班会请带好社团报名表"), side)
            original = render((), side)
            self.assertEqual(render(("通知",), side).copy(x, 245, 640, 45), original.copy(x, 245, 640, 45))
            self.assertNotEqual(long_line.copy(x, 425, 640, 45), original.copy(x, 425, 640, 45))
            self.assertEqual(long_line.copy(x, 485, 640, 200), original.copy(x, 485, 640, 200))

    def test_repeat_simulation_action(self) -> None:
        start = datetime(2026, 9, 7, 8, 30)
        chosen = datetime(2026, 9, 9, 7, 45)
        surface = Surface(load_config(EXAMPLE), start)
        self.addCleanup(surface.close)
        dialog = SimulationDialog(surface)
        self.addCleanup(dialog.close)
        menu = QMenu()
        action = menu.addAction("模拟时间…", dialog.show_editor)
        action.trigger()
        dialog.editor.setDateTime(chosen)
        action.trigger()
        self.app.processEvents()
        visible = [w for w in self.app.topLevelWidgets() if isinstance(w, SimulationDialog) and w.isVisible()]
        self.assertEqual(visible, [dialog])
        self.assertEqual(dialog.editor.dateTime().toPython(), chosen)
        dialog.reject()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(surface.start, start)
        action.trigger()
        self.assertEqual(dialog.editor.dateTime().date().toPython(), start.date())
        dialog.editor.setDateTime(chosen)
        dialog.accept()
        self.assertEqual(surface.start, chosen)
        self.assertFalse(dialog.isVisible())

    def test_repeat_remote_action(self) -> None:
        dialog = RemoteDialog()
        self.addCleanup(dialog.close)
        menu = QMenu()
        action = menu.addAction("局域网管理…", dialog.show_manager)
        dialog.set_port(11457)
        action.trigger()
        dialog.addresses.setCurrentIndex(dialog.addresses.findData("127.0.0.1"))
        first = dialog.qr.pixmap().toImage()
        self.assertFalse(first.isNull())
        for _ in range(3):
            action.trigger()
        self.app.processEvents()
        visible = [w for w in self.app.topLevelWidgets() if isinstance(w, RemoteDialog) and w.isVisible()]
        self.assertEqual(visible, [dialog])
        self.assertIn("http://127.0.0.1:11457/", dialog.link.text())
        self.assertEqual(dialog.qr.pixmap().toImage(), first)
        dialog.set_port(11458)
        self.assertIn("http://127.0.0.1:11458/", dialog.link.text())
        self.assertNotEqual(dialog.qr.pixmap().toImage(), first)
        dialog.reject()
        self.assertFalse(dialog.isVisible())
        action.trigger()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.addresses.currentData(), "127.0.0.1")
        dialog.set_port(None)
        action.trigger()
        self.assertFalse(dialog.isVisible())

    def test_fullscreen(self) -> None:
        surface = Surface(load_config(EXAMPLE), datetime(2026, 9, 7, 8, 39))
        self.addCleanup(surface.close)
        window = FullScreen(surface)
        self.addCleanup(window.close)
        surface.show()
        self.assertFalse(window.isVisible())
        window.showFullScreen()
        self.app.processEvents()
        self.assertTrue(window.isFullScreen())
        self.assertEqual(window.geometry(), self.app.primaryScreen().geometry())
        self.assertEqual(window.grab().toImage(), surface.grab().toImage())
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, QPoint(1, 1))
        self.assertTrue(window.isVisible())
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, QPoint(1, 1))
        self.assertFalse(window.isVisible())
        self.assertTrue(surface.isVisible())

        window.showFullScreen()
        surface.set_time(datetime(2026, 9, 9, 7, 45))
        self.app.processEvents()
        self.assertTrue(surface.birthday)
        self.assertEqual(window.grab().toImage(), surface.grab().toImage())
        device = QTest.createTouchDevice()
        point = window.rect().bottomRight() - QPoint(1, 1)
        QTest.touchEvent(window, device).press(0, point, window).commit()
        self.assertTrue(window.isVisible())
        QTest.touchEvent(window, device).release(0, point, window).commit()
        self.assertFalse(window.isVisible())
        self.assertTrue(surface.isVisible())

    def test_fullscreen_over_dialog(self) -> None:
        surface = Surface(load_config(EXAMPLE), datetime(2026, 9, 9, 7, 45))
        self.addCleanup(surface.close)
        dialog = RemoteDialog()
        self.addCleanup(dialog.close)
        dialog.set_port(11457)
        dialog.show_manager()
        window = FullScreen(surface)
        self.addCleanup(window.close)
        for action in ("click", "tap"):
            with self.subTest(action=action):
                window.showFullScreen()
                self.app.processEvents()
                self.assertIs(self.app.activeModalWidget(), window)
                if action == "click":
                    QTest.mouseClick(window.windowHandle(), Qt.LeftButton)
                else:
                    device = QTest.createTouchDevice()
                    point = window.rect().center()
                    QTest.touchEvent(window, device).press(0, point, window).commit()
                    QTest.touchEvent(window, device).release(0, point, window).commit()
                self.assertFalse(window.isVisible())
                self.assertIs(self.app.activeModalWidget(), dialog)

    def test_custom_layout(self) -> None:
        config = load_config(EXAMPLE)
        surface = Surface(config, datetime(2026, 9, 7, 8, 10))
        self.addCleanup(surface.close)
        window = FullScreen(surface)
        self.addCleanup(window.close)
        surface.resize(1920, 1080)
        window.resize(surface.size())
        self.enterContext(patch.object(surface, "now", return_value=surface.start))
        original = surface.grab().toImage()
        config["display"]["layout"] = {"clock_top": 30, "clock_size": 52, "subtitle_top": 790,
                                       "schedule_size": 32, "info_size": 28, "sidebar_top": 85,
                                       "sidebar_margin": 48, "line_spacing": 14, "sidebar_align": "center"}
        surface.set_config(config)
        image = surface.grab().toImage()
        self.assertEqual(image, window.grab().toImage())
        self.assertEqual(surface.text_layout.title_size, 200)
        self.assertEqual(clock_size(QSize(960, 540), surface.text_layout), 26)
        self.assertEqual(subtitle_band(QSize(960, 540), surface.text_layout).top(), 395)
        for area in (QRect(600, 20, 720, 130), QRect(500, 790, 920, 180),
                     QRect(0, 0, 380, 500), QRect(1440, 0, 480, 500)):
            self.assertNotEqual(image.copy(area), original.copy(area))
        del config["display"]["layout"]
        surface.set_config(config)
        self.assertEqual(surface.grab().toImage(), original)

    def test_partial_repaint(self) -> None:
        schedule = Schedule(load_config(EXAMPLE))
        size = QSize(1920, 1080)
        canvas = QImage(size, QImage.Format_RGB32)
        expected = QImage(size, QImage.Format_RGB32)
        lines = ("通知", "", "今天换教室", "请提前五分钟到场")
        before = datetime(2026, 9, 7, 9, 28, 59)
        after = datetime(2026, 9, 7, 9, 29)
        for layout in (Layout(), Layout(clock_top=45, clock_size=56, subtitle_top=710,
                                        subtitle_size=95, stroke_width=3, sidebar_align="inner")):
            with QPainter(canvas) as painter:
                draw_view(painter, size, clock_text(before), schedule.at(before), "left", "", lines, layout=layout)
                for region in (clock_band(size, layout), subtitle_band(size, layout)):
                    painter.setClipRect(region)
                    draw_view(painter, size, clock_text(after), schedule.at(after), "left", "", lines, layout=layout)
            with QPainter(expected) as painter:
                draw_view(painter, size, clock_text(after), schedule.at(after), "left", "", lines, layout=layout)
            self.assertEqual(canvas, expected)

if __name__ == "__main__":
    unittest.main()
