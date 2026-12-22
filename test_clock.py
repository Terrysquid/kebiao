from dataclasses import replace
from datetime import datetime
import os
from pathlib import Path
import unittest
from PySide6.QtCore import QRect, QSize
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QImage, QPainter
from clock import BGCOLOR, clock_band, clock_size, clock_text, draw_clock, number_to_time
from view import draw_view, subtitle_band
from config import load_config
from schedule import Schedule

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
        cls.app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])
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
                canvas.fill(QColor(BGCOLOR))
                blank = canvas.copy()
                with QPainter(canvas) as painter:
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
        note = "模拟时间  " + config["display"]["note"]
        for width, height in [(1366, 768), (1440, 960), (1920, 1080), (3840, 2160)]:
            size = QSize(width, height)
            blank = QImage(size, QImage.Format_RGB32)
            blank.fill(QColor(BGCOLOR))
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

    def test_partial_repaint(self) -> None:
        schedule = Schedule(load_config(EXAMPLE))
        size = QSize(1920, 1080)
        canvas = QImage(size, QImage.Format_RGB32)
        expected = QImage(size, QImage.Format_RGB32)
        before = datetime(2026, 9, 7, 9, 28, 59)
        after = datetime(2026, 9, 7, 9, 29)
        with QPainter(canvas) as painter:
            draw_view(painter, size, clock_text(before), schedule.at(before), "left", "")
            for region in (clock_band(size), subtitle_band(size)):
                painter.setClipRect(region)
                draw_view(painter, size, clock_text(after), schedule.at(after), "left", "")
        with QPainter(expected) as painter:
            draw_view(painter, size, clock_text(after), schedule.at(after), "left", "")
        self.assertEqual(canvas, expected)

if __name__ == "__main__":
    unittest.main()
