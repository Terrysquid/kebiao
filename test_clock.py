from datetime import datetime
import os
from pathlib import Path
import unittest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QImage, QPainter
from classic_clock import BGCOLOR, clock_band, clock_size, clock_text, draw_clock, number_to_time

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

if __name__ == "__main__":
    unittest.main()
