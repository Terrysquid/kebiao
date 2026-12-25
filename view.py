from pathlib import Path
from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from clock import FONT_FAMILIES, clock_band, draw_clock, draw_text, scaled, text_band
from config import Colors, Layout
from schedule import Period, ScheduleState

def subtitle_band(screen: QSize, layout: Layout = Layout()) -> QRect:
    return text_band(screen, layout.subtitle_top, layout.subtitle_size)

def sidebar_layout(screen: QSize, layout: Layout, size: int) -> tuple[int, int, int]:
    margin = scaled(screen, layout.sidebar_margin)
    top = scaled(screen, layout.sidebar_top)
    step = scaled(screen, size + layout.line_spacing)
    return margin, top, step

def offsets(widths: list[float], align: str) -> list[float]:
    factor = {"outer": 0, "center": 0.5, "inner": 1}[align]
    widest = max(widths)
    return [(widest - w) * factor for w in widths]

def draw_sidebar(painter: QPainter, screen: QSize, rows: tuple[Period, ...], side: str,
                 colors: Colors, layout: Layout) -> None:
    if not rows:
        return
    margin, start, step = sidebar_layout(screen, layout, layout.schedule_size)
    limit = max(1, screen.width() // 5 - 2 * margin)
    scale = min(1, (screen.height() * 0.92 - start) / (len(rows) * step))
    font = painter.font()
    font.setPixelSize(max(1, round(scaled(screen, layout.schedule_size) * scale)))
    metrics = QFontMetricsF(font, painter.device())
    painter.setFont(font)
    texts = [metrics.elidedText(row.name or "", Qt.ElideRight, limit) for row in rows]
    widths = [metrics.horizontalAdvance(text) for text in texts]
    for index, offset in enumerate(offsets(widths, layout.sidebar_align)):
        x = margin + offset if side == "left" else screen.width() - margin - offset - widths[index]
        y = start + index * step * scale + font.pixelSize()
        painter.setPen(QColor(colors.break_text if rows[index].is_break else colors.text))
        painter.drawText(QPointF(x, y), texts[index])

def draw_info(painter: QPainter, screen: QSize, rows: tuple[str, ...], side: str,
              layout: Layout, bands: tuple[QRect, ...]) -> list[int]:
    limits = [round(screen.width() * 0.6)] * len(bands)
    if not rows:
        return limits
    margin, start, step = sidebar_layout(screen, layout, layout.info_size)
    size = scaled(screen, layout.info_size)
    width = max(1, screen.width() // 3 - 2 * margin)
    height = max(1, screen.height() * 0.92 - start)
    font = painter.font()
    font.setPixelSize(size)
    metrics = QFontMetricsF(font, painter.device())
    widths = [metrics.horizontalAdvance(row) for row in rows]
    scale = min(1, width / max(1, max(widths)), height / (len(rows) * step))
    painter.save()
    painter.translate(margin if side == "left" else screen.width() - margin, start)
    painter.scale(scale, scale)
    painter.setFont(font)
    for index, offset in enumerate(offsets(widths, layout.sidebar_align)):
        x = offset if side == "left" else -widths[index] - offset
        painter.drawText(QPointF(x, size + index * step), rows[index])
        top = start + index * step * scale
        bottom = top + step * scale
        space = round(screen.width() - 2 * ((widths[index] + offset) * scale + 2 * margin))
        for i, band in enumerate(bands):
            if bottom > band.top() and top <= band.bottom():
                limits[i] = min(limits[i], space)
    painter.restore()
    return limits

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
              families: tuple[str, ...] = (), layout: Layout = Layout()) -> None:
    painter.setFont(QFont([*families, *FONT_FAMILIES]))
    rows = ("值日生", *state.duty) if state.duty else ()
    if state.duty and extra_text:
        rows += ("",)
    rows += tuple(line for item in extra_text for line in item.split("\n"))
    painter.fillRect(0, 0, screen.width(), screen.height(), QColor(colors.background))
    draw_sidebar(painter, screen, state.sidebar, side, colors, layout)
    painter.setPen(QColor(colors.text))
    info_side = "right" if side == "left" else "left"
    bands = (clock_band(screen, layout), text_band(screen, layout.note_top, layout.note_size),
             text_band(screen, layout.title_top, layout.title_size), subtitle_band(screen, layout))
    limits = draw_info(painter, screen, rows, info_side, layout, bands)
    stroke = None
    if layout.stroke_width:
        stroke = QPen(QColor(colors.stroke), 2 * scaled(screen, layout.stroke_width))
        stroke.setJoinStyle(Qt.RoundJoin)
    draw_clock(painter, screen, clock, layout, limits[0], stroke)
    texts = (note, state.title, state.subtitle)
    sizes = (layout.note_size, layout.title_size, layout.subtitle_size)
    for i, (text, size) in enumerate(zip(texts, sizes), 1):
        if text:
            draw_text(painter, screen.width(), bands[i].top(), text, scaled(screen, size), limits[i], stroke)
