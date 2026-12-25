from datetime import datetime
from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QPainter, QPainterPath, QPen
from config import Layout
from schedule import number_to_time, time_to_number

FONT_FAMILIES = ["STKaiti", "华文楷体", "KaiTi", "楷体", "Microsoft YaHei UI"]

def clock_text(now: datetime) -> str:
    now_value = time_to_number(now)
    return f"{now.year}/{now.month}/{now.day} {number_to_time(now_value)}:{now.second:02d}"

def scaled(screen: QSize, pixels: int) -> int:
    scale = min(screen.width() / 1920, screen.height() / 1080)
    return max(1, round(pixels * scale)) if pixels else 0

def clock_size(screen: QSize, layout: Layout = Layout()) -> int:
    return scaled(screen, layout.clock_size)

def text_band(screen: QSize, top: int, size: int) -> QRect:
    y = round(top * screen.height() / 1080)
    return QRect(0, y, screen.width(), round(1.5 * scaled(screen, size)))

def clock_band(screen: QSize, layout: Layout = Layout()) -> QRect:
    return text_band(screen, layout.clock_top, layout.clock_size)

def draw_text(painter: QPainter, width: int, y: int, text: str, size: int, limit: int | None = None,
              stroke: QPen | None = None) -> None:
    font = painter.font()
    font.setPixelSize(size)
    metrics = QFontMetricsF(font, painter.device())
    if limit and metrics.horizontalAdvance(text) > limit:
        fitted = max(1, size // 2, int(size * limit / metrics.horizontalAdvance(text)))
        font.setPixelSize(fitted)
        metrics = QFontMetricsF(font, painter.device())
        text = metrics.elidedText(text, Qt.ElideRight, limit)
        y += (size - fitted) // 2
    painter.setFont(font)
    w = metrics.horizontalAdvance(text)
    point = QPointF((width - w) / 2, y + font.pixelSize())
    if stroke is None:
        painter.drawText(point, text)
        return
    path = QPainterPath()
    path.addText(point, font, text)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.strokePath(path, stroke)
    painter.fillPath(path, painter.pen().color())
    painter.restore()

def draw_clock(painter: QPainter, screen: QSize, text: str, layout: Layout = Layout(),
               limit: int | None = None, stroke: QPen | None = None) -> None:
    painter.save()
    draw_text(painter, screen.width(), clock_band(screen, layout).top(), text, clock_size(screen, layout), limit, stroke)
    painter.restore()
