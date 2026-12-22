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

def draw_info(painter: QPainter, screen: QSize, rows: tuple[str, ...], side: str) -> tuple[int, int]:
    title_limit = subtitle_limit = round(screen.width() * 0.6)
    if not rows:
        return title_limit, subtitle_limit
    size = clock_size(screen)
    margin = max(1, round(size / 2))
    width = max(1, screen.width() // 3 - 2 * margin)
    height = max(1, screen.height() * 0.92 - margin)
    title_y = round(TITLEPOS * screen.height() / 1080)
    subtitle = subtitle_band(screen)
    font = QFont(FONT_FAMILIES)
    font.setPixelSize(size)
    metrics = QFontMetricsF(font, painter.device())
    widths = [metrics.horizontalAdvance(row) for row in rows]
    step = size * 1.125
    scale = min(1, width / max(1, max(widths)), height / (len(rows) * step))
    painter.save()
    painter.translate(margin if side == "left" else screen.width() - margin, margin)
    painter.scale(scale, scale)
    painter.setFont(font)
    painter.setPen(QColor(TEXTCOLOR))
    for index, row in enumerate(rows):
        x = 0 if side == "left" else -widths[index]
        painter.drawText(QPointF(x, size + index * step), row)
        top = margin + index * step * scale
        bottom = top + step * scale
        space = round(screen.width() - 2 * (widths[index] * scale + 2 * margin))
        if bottom >= title_y and top < subtitle.top():
            title_limit = min(title_limit, space)
        if bottom >= subtitle.top() and top <= subtitle.bottom():
            subtitle_limit = min(subtitle_limit, space)
    painter.restore()
    return title_limit, subtitle_limit

def draw_view(painter: QPainter, screen: QSize, clock: str, state: ScheduleState,
              side: str, note: str, extra_text: tuple[str, ...] = ()) -> None:
    width, height = screen.width(), screen.height()
    size = clock_size(screen)
    rows = ("值日生", *state.duty) if state.duty else ()
    rows += tuple(line for item in extra_text for line in item.split("\n"))
    painter.fillRect(0, 0, width, height, QColor(BGCOLOR))
    draw_sidebar(painter, screen, state.sidebar, side)
    title_limit, subtitle_limit = draw_info(painter, screen, rows, "right" if side == "left" else "left")
    draw_clock(painter, screen, clock)
    if note:
        note_limit = width // 3 if rows else title_limit
        draw_text(painter, width, round(160 * height / 1080), note, max(1, round(size * 0.55)), note_limit)
    draw_text(painter, width, round(TITLEPOS * height / 1080), state.title, size * 5, title_limit)
    draw_text(painter, width, subtitle_band(screen).top(), state.subtitle, size * 3, subtitle_limit)
