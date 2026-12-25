from pathlib import Path
from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from clock import FONT_FAMILIES, SMALLSIZE, clock_size, draw_clock, draw_text, scaled
from config import Colors
from schedule import Period, ScheduleState

SCHEDULEPOSX = 1900
SCHEDULEPOSY = 20
SCHEDULESPACE = 5
TINYPOS = 160
TITLEPOS = 350
SUBTITLEPOS = 600
TINYSIZE = 60
TITLESIZE = 200
SUBTITLESIZE = 120

def subtitle_band(screen: QSize) -> QRect:
    top = round(SUBTITLEPOS * screen.height() / 1080)
    return QRect(0, top, screen.width(), round(1.5 * scaled(screen, SUBTITLESIZE)))

def sidebar_layout(screen: QSize) -> tuple[int, int, int]:
    margin = scaled(screen, 1920 - SCHEDULEPOSX)
    top = scaled(screen, SCHEDULEPOSY)
    step = scaled(screen, SMALLSIZE + SCHEDULESPACE)
    return margin, top, step

def draw_sidebar(painter: QPainter, screen: QSize, rows: tuple[Period, ...], side: str, colors: Colors) -> None:
    if not rows:
        return
    margin, start, step = sidebar_layout(screen)
    limit = max(1, screen.width() // 5 - 2 * margin)
    scale = min(1, (screen.height() * 0.92 - start) / (len(rows) * step))
    font = painter.font()
    font.setPixelSize(max(1, round(clock_size(screen) * scale)))
    metrics = QFontMetricsF(font, painter.device())
    painter.setFont(font)
    for index, row in enumerate(rows):
        text = metrics.elidedText(row.name or "", Qt.ElideRight, limit)
        x = margin if side == "left" else screen.width() - margin - metrics.horizontalAdvance(text)
        y = start + index * step * scale + font.pixelSize()
        painter.setPen(QColor(colors.break_text if row.is_break else colors.text))
        painter.drawText(QPointF(x, y), text)

def draw_info(painter: QPainter, screen: QSize, rows: tuple[str, ...], side: str) -> tuple[int, int, int]:
    note_limit = title_limit = subtitle_limit = round(screen.width() * 0.6)
    if not rows:
        return note_limit, title_limit, subtitle_limit
    margin, start, step = sidebar_layout(screen)
    size = clock_size(screen)
    width = max(1, screen.width() // 3 - 2 * margin)
    height = max(1, screen.height() * 0.92 - start)
    note_y = round(TINYPOS * screen.height() / 1080)
    note_bottom = note_y + scaled(screen, TINYSIZE)
    title_y = round(TITLEPOS * screen.height() / 1080)
    subtitle = subtitle_band(screen)
    font = painter.font()
    font.setPixelSize(size)
    metrics = QFontMetricsF(font, painter.device())
    widths = [metrics.horizontalAdvance(row) for row in rows]
    scale = min(1, width / max(1, max(widths)), height / (len(rows) * step))
    painter.save()
    painter.translate(margin if side == "left" else screen.width() - margin, start)
    painter.scale(scale, scale)
    painter.setFont(font)
    for index, row in enumerate(rows):
        x = 0 if side == "left" else -widths[index]
        painter.drawText(QPointF(x, size + index * step), row)
        top = start + index * step * scale
        bottom = top + step * scale
        space = round(screen.width() - 2 * (widths[index] * scale + 2 * margin))
        if bottom > note_y and top < note_bottom:
            note_limit = min(note_limit, space)
        if bottom >= title_y and top < subtitle.top():
            title_limit = min(title_limit, space)
        if bottom >= subtitle.top() and top <= subtitle.bottom():
            subtitle_limit = min(subtitle_limit, space)
    painter.restore()
    return note_limit, title_limit, subtitle_limit

def draw_birthday(painter: QPainter, screen: QSize, names: tuple[str, ...], families: tuple[str, ...] = ()) -> None:
    width, height = screen.width(), screen.height()
    scale = min(width / 1920, height / 1080)
    painter.save()
    painter.fillRect(0, 0, width, height, QColor("#f6f6f6"))
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    painter.translate((width - 1920 * scale) / 2, (height - 1080 * scale) / 2)
    painter.scale(scale, scale)
    image = QPixmap(str(Path(__file__).parent / "assets" / "hbd.png"))
    painter.drawPixmap(0, 0, 1920, 1080, image)
    font = QFont([*families, "KaiTi", "楷体", *FONT_FAMILIES])
    font.setPixelSize(150)
    path = QPainterPath()
    path.addText(0, 0, font, "、".join(names) + " 生日快乐!")
    bounds = path.boundingRect()
    fit = min(1, 1720 / max(1, bounds.width()), 150 / max(1, bounds.height()))
    painter.translate(960, 185)
    painter.scale(fit, fit)
    painter.translate(-bounds.center())
    pen = QPen(QColor("#4b3425"), 10)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.strokePath(path, pen)
    painter.fillPath(path, QColor("#ebb97e"))
    painter.restore()

def draw_view(painter: QPainter, screen: QSize, clock: str, state: ScheduleState,
              side: str, note: str, extra_text: tuple[str, ...] = (), colors: Colors = Colors(),
              families: tuple[str, ...] = ()) -> None:
    painter.setFont(QFont([*families, *FONT_FAMILIES]))
    width, height = screen.width(), screen.height()
    rows = ("值日生", *state.duty) if state.duty else ()
    if state.duty and extra_text:
        rows += ("",)
    rows += tuple(line for item in extra_text for line in item.split("\n"))
    painter.fillRect(0, 0, width, height, QColor(colors.background))
    draw_sidebar(painter, screen, state.sidebar, side, colors)
    painter.setPen(QColor(colors.text))
    info_side = "right" if side == "left" else "left"
    note_limit, title_limit, subtitle_limit = draw_info(painter, screen, rows, info_side)
    draw_clock(painter, screen, clock)
    if note:
        draw_text(painter, width, round(TINYPOS * height / 1080), note, scaled(screen, TINYSIZE), note_limit)
    draw_text(painter, width, round(TITLEPOS * height / 1080), state.title, scaled(screen, TITLESIZE), title_limit)
    draw_text(painter, width, subtitle_band(screen).top(), state.subtitle, scaled(screen, SUBTITLESIZE), subtitle_limit)
