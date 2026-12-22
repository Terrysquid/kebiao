from datetime import datetime
from PySide6.QtCore import QPointF, QRect, QSize
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from schedule import number_to_time, time_to_number

BGCOLOR = "#fff5e1"
TEXTCOLOR = "#202020"
SMALLPOS = 100
SMALLSIZE = 40
FONT_FAMILIES = ["STKaiti", "华文楷体", "KaiTi", "楷体", "Microsoft YaHei UI"]

def clock_text(now: datetime) -> str:
    now_value = time_to_number(now)
    return f"{now.year}/{now.month}/{now.day} {number_to_time(now_value)}:{now.second:02d}"

def clock_size(screen: QSize) -> int:
    scale = min(screen.width() / 1920, screen.height() / 1080)
    return max(1, round(SMALLSIZE * scale))

def clock_band(screen: QSize) -> QRect:
    y = round(SMALLPOS * screen.height() / 1080)
    return QRect(0, y, screen.width(), round(1.5 * clock_size(screen)))

def draw_text(painter: QPainter, width: int, y: int, text: str, size: int) -> None:
    font = QFont(FONT_FAMILIES)
    font.setPixelSize(size)
    painter.setFont(font)
    painter.setPen(QColor(TEXTCOLOR))
    w = QFontMetricsF(font, painter.device()).horizontalAdvance(text)
    painter.drawText(QPointF((width - w) / 2, y + size), text)

def draw_clock(painter: QPainter, screen: QSize, text: str) -> None:
    painter.save()
    draw_text(painter, screen.width(), clock_band(screen).top(), text, clock_size(screen))
    painter.restore()
