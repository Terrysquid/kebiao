from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from clock import BGCOLOR, FONT_FAMILIES, TEXTCOLOR, clock_size, draw_clock, draw_text
from schedule import Period, ScheduleState

LIGHTCOLOR = "#cfc5b1"
TITLEPOS = 350
SUBTITLEPOS = 600

def subtitle_band(screen: QSize) -> QRect:
    top = round(SUBTITLEPOS * screen.height() / 1080)
    return QRect(0, top, screen.width(), clock_size(screen) * 5)

def draw_sidebar(painter: QPainter, screen: QSize, rows: tuple[Period, ...], side: str) -> None:
    if not rows:
        return
    size = clock_size(screen)
    margin = max(1, round(size / 2))
    limit = max(1, screen.width() // 5 - 2 * margin)
    step = min(size * 1.125, (screen.height() * 0.92 - margin) / len(rows))
    font = QFont(FONT_FAMILIES)
    font.setPixelSize(max(1, round(step / 1.125)))
    metrics = QFontMetricsF(font, painter.device())
    painter.setFont(font)
    for index, row in enumerate(rows):
        text = metrics.elidedText(row.name or "", Qt.ElideRight, limit)
        x = margin if side == "left" else screen.width() - margin - metrics.horizontalAdvance(text)
        y = margin + index * step + font.pixelSize()
        painter.setPen(QColor(LIGHTCOLOR if row.is_break else TEXTCOLOR))
        painter.drawText(QPointF(x, y), text)

def draw_duty(painter: QPainter, screen: QSize, duty: tuple[str, ...], side: str) -> None:
    if not duty:
        return
    rows = ("值日生", *duty)
    size = clock_size(screen)
    margin = max(1, round(size / 2))
    width = max(1, screen.width() // 3 - 2 * margin)
    height = max(1, TITLEPOS * screen.height() / 1080 - 2 * margin)
    font = QFont(FONT_FAMILIES)
    font.setPixelSize(size)
    metrics = QFontMetricsF(font, painter.device())
    longest = max(metrics.horizontalAdvance(row) for row in rows)
    scale = min(1, width / max(1, longest), height / (len(rows) * size * 1.125))
    painter.save()
    painter.translate(margin if side == "left" else screen.width() - margin, margin)
    painter.scale(scale, scale)
    painter.setFont(font)
    painter.setPen(QColor(TEXTCOLOR))
    for index, row in enumerate(rows):
        x = 0 if side == "left" else -metrics.horizontalAdvance(row)
        painter.drawText(QPointF(x, size + index * size * 1.125), row)
    painter.restore()

def draw_view(painter: QPainter, screen: QSize, clock: str, state: ScheduleState,
              side: str, note: str) -> None:
    width, height = screen.width(), screen.height()
    size = clock_size(screen)
    limit = round(width * 0.6)
    painter.fillRect(0, 0, width, height, QColor(BGCOLOR))
    draw_clock(painter, screen, clock)
    if note:
        note_limit = width // 3 if state.duty else limit
        draw_text(painter, width, round(160 * height / 1080), note, max(1, round(size * 0.55)), note_limit)
    draw_text(painter, width, round(TITLEPOS * height / 1080), state.title, size * 5, limit)
    draw_text(painter, width, subtitle_band(screen).top(), state.subtitle, size * 3, limit)
    draw_sidebar(painter, screen, state.sidebar, side)
    draw_duty(painter, screen, state.duty, "right" if side == "left" else "left")
