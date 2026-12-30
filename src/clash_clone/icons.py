"""Hand-drawn geometric icons (QPainter), no image assets.

Shapes are generic Material-style glyphs sketched with lines/arcs so the
replica needs no third-party icon files.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


def _pen(color: str, width: float = 1.9) -> QPen:
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def draw_icon(painter: QPainter, kind: str, rect: QRectF, color: str,
              width: float = 1.9) -> None:
    """Draw `kind` centred in rect. Coordinates are in a 24x24 grid."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = min(rect.width(), rect.height()) / 24.0
    painter.translate(rect.center())
    painter.scale(scale, scale)
    painter.translate(-12, -12)
    painter.setPen(_pen(color, width / max(scale, 0.01) * scale))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    c = QColor(color)

    def line(x1, y1, x2, y2):
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def poly(points, close=False, fill=False):
        path = QPainterPath()
        path.moveTo(*points[0])
        for pt in points[1:]:
            path.lineTo(*pt)
        if close:
            path.closeSubpath()
        if fill:
            painter.fillPath(path, c)
        else:
            painter.drawPath(path)

    if kind == "home":
        poly([(4, 11), (12, 4), (20, 11)], fill=True)
        painter.fillRect(QRectF(6.5, 11, 11, 8.5), c)
        painter.setBrush(QColor("#FFFFFF") if color != "#FFFFFF" else QColor("#000000"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(QRectF(10.4, 14.5, 3.2, 5))
    elif kind == "wifi":
        for r, a1 in ((9.5, 0), (6.2, 0), (3.0, 0)):
            painter.drawArc(QRectF(12 - r, 15 - r, 2 * r, 2 * r), 35 * 16, 110 * 16)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 17.5), 1.7, 1.7)
    elif kind == "layers":  # subscription
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(4, 5, 16, 5.6), 1.6, 1.6)
        painter.drawRoundedRect(QRectF(4, 13.4, 16, 5.6), 1.6, 1.6)
        painter.setBrush(QColor("#FFFFFF") if color != "#FFFFFF" else QColor("#000000"))
        painter.drawEllipse(QPointF(7.6, 7.8), 1.1, 1.1)
        painter.drawEllipse(QPointF(7.6, 16.2), 1.1, 1.1)
    elif kind == "globe":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        painter.drawEllipse(QRectF(8, 3.5, 8, 17))
        line(3.5, 12, 20.5, 12)
        painter.drawArc(QRectF(4.6, 5.6, 14.8, 6), 200 * 16, 140 * 16)
        painter.drawArc(QRectF(4.6, 12.4, 14.8, 6), 20 * 16, 140 * 16)
    elif kind == "rules":  # fork arrow
        line(7, 20, 7, 6)
        poly([(4.2, 9), (7, 5.5), (9.8, 9)])
        path = QPainterPath()
        path.moveTo(7, 13)
        path.cubicTo(7, 9.5, 14, 10.5, 16.5, 8)
        painter.drawPath(path)
        poly([(13.8, 6.2), (17, 7.6), (15.8, 11)])
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(7, 20), 1.6, 1.6)
    elif kind == "logs":
        for y, x2 in ((6.5, 20), (12, 20), (17.5, 14)):
            line(4, y, x2, y)
    elif kind == "lock":  # test / unlock page
        painter.drawArc(QRectF(7.5, 3.5, 9, 10), 0, 180 * 16)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(5.5, 10.5, 13, 10), 2, 2)
        painter.setBrush(QColor("#FFFFFF") if color != "#FFFFFF" else QColor("#000000"))
        painter.drawEllipse(QPointF(12, 15), 1.6, 1.6)
        painter.drawRect(QRectF(11.2, 15.8, 1.6, 2.6))
    elif kind == "gear":
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(8):
            ang = math.radians(i * 45)
            x, y = 12 + 7.6 * math.cos(ang), 12 + 7.6 * math.sin(ang)
            painter.save()
            painter.translate(x, y)
            painter.rotate(i * 45)
            painter.drawRoundedRect(QRectF(-1.7, -2.6, 3.4, 5.2), 1.2, 1.2)
            painter.restore()
        painter.drawEllipse(QPointF(12, 12), 6.4, 6.4)
        painter.setBrush(QColor("#FFFFFF") if color != "#FFFFFF" else QColor("#000000"))
        painter.drawEllipse(QPointF(12, 12), 2.7, 2.7)
    elif kind == "cloud":
        path = QPainterPath()
        path.moveTo(7, 18.5)
        path.arcTo(QRectF(3, 11, 8, 8), 180, -140)
        path.arcTo(QRectF(8.5, 5.5, 9, 9), 130, -150)
        path.arcTo(QRectF(14.5, 11, 7, 7.5), 90, -160)
        path.closeSubpath()
        painter.drawPath(path)
    elif kind == "cloud-upload":
        draw_icon(painter, "cloud", QRectF(0, 0, 24, 24), color, width)
        line(12, 17.5, 12, 10.5)
        poly([(9.3, 13), (12, 10.3), (14.7, 13)])
    elif kind == "diamond":
        poly([(12, 4), (20, 10), (12, 20), (4, 10)], close=True)
        poly([(4, 10), (20, 10)])
        poly([(8.5, 10), (12, 20), (15.5, 10)])
    elif kind == "network":
        painter.drawRoundedRect(QRectF(4, 5, 16, 6), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(4, 13.5, 16, 6), 1.5, 1.5)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(7.5, 8), 1.1, 1.1)
        painter.drawEllipse(QPointF(7.5, 16.5), 1.1, 1.1)
    elif kind == "mode-rule":
        line(4, 7, 13, 7)
        line(17, 7, 20, 7)
        painter.drawEllipse(QPointF(15, 7), 2.1, 2.1)
        line(4, 12, 8, 12)
        line(12, 12, 20, 12)
        painter.drawEllipse(QPointF(10, 12), 2.1, 2.1)
        line(4, 17, 15, 17)
        line(19, 17, 20, 17)
        painter.drawEllipse(QPointF(17, 17), 2.1, 2.1)
    elif kind == "mode-global":
        draw_icon(painter, "globe", QRectF(0, 0, 24, 24), color, width)
    elif kind == "mode-direct":
        poly([(12, 4.5), (19.5, 12), (12, 19.5), (4.5, 12)], close=True, fill=True)
    elif kind == "refresh":
        painter.drawArc(QRectF(4.5, 4.5, 15, 15), 55 * 16, 290 * 16)
        poly([(18.6, 3.6), (19.4, 8.2), (14.9, 7.2)])
    elif kind == "file":
        poly([(7, 3.5), (14, 3.5), (18, 7.5), (18, 20.5), (7, 20.5)], close=True)
        poly([(14, 3.5), (14, 7.5), (18, 7.5)])
        line(9.5, 12, 15.5, 12)
        line(9.5, 15.5, 15.5, 15.5)
    elif kind == "flame":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.cubicTo(13, 7, 18, 9, 18, 14)
        path.cubicTo(18, 18.5, 15, 21, 12, 21)
        path.cubicTo(9, 21, 6, 18.5, 6, 14.5)
        path.cubicTo(6, 11, 8.5, 9, 9.5, 6.5)
        path.cubicTo(10.5, 8.5, 11.5, 9, 12.5, 9.5)
        path.cubicTo(12, 7, 12, 5, 12, 3)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
    elif kind == "target":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawEllipse(QRectF(8.5, 8.5, 7, 7))
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 12), 1.6, 1.6)
    elif kind == "sort":
        line(5, 7, 19, 7)
        line(5, 12, 15, 12)
        line(5, 17, 11, 17)
    elif kind == "eye":
        path = QPainterPath()
        path.moveTo(3, 12)
        path.cubicTo(6, 6, 18, 6, 21, 12)
        path.cubicTo(18, 18, 6, 18, 3, 12)
        painter.drawPath(path)
        painter.drawEllipse(QPointF(12, 12), 3, 3)
    elif kind == "eye-off":
        draw_icon(painter, "eye", QRectF(0, 0, 24, 24), color, width)
        line(4.5, 19.5, 19.5, 4.5)
    elif kind == "bolt":
        poly([(13, 3), (5.5, 13.5), (11, 13.5), (9.5, 21), (18, 10), (12.5, 10)],
             close=True, fill=True)
    elif kind == "check":
        poly([(5, 12.5), (10, 17.5), (19, 6.5)])
    elif kind == "check-circle":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        poly([(8.5, 12.5), (11, 15), (15.5, 9.5)])
    elif kind == "chevron-down":
        poly([(6, 9.5), (12, 15.5), (18, 9.5)])
    elif kind == "chevron-up":
        poly([(6, 14.5), (12, 8.5), (18, 14.5)])
    elif kind == "chevron-right":
        poly([(9.5, 6), (15.5, 12), (9.5, 18)])
    elif kind == "pause-circle":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        line(9.8, 9, 9.8, 15)
        line(14.2, 9, 14.2, 15)
    elif kind == "play":
        poly([(8, 5.5), (18.5, 12), (8, 18.5)], close=True, fill=True)
    elif kind == "help":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        path = QPainterPath()
        path.moveTo(9.6, 9.6)
        path.cubicTo(10, 7.8, 14, 7.8, 14.2, 10)
        path.cubicTo(14.4, 12, 12, 12.4, 12, 14.6)
        painter.drawPath(path)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 17.2), 1.2, 1.2)
    elif kind == "send":
        poly([(21, 3.5), (3.5, 10.5), (10, 13.5), (12.5, 20.5),
              (15.5, 14.5), (21, 3.5)], close=True, fill=True)
    elif kind == "paste":
        painter.drawRoundedRect(QRectF(6, 5, 12, 16), 2, 2)
        painter.drawRoundedRect(QRectF(9, 3, 6, 4.5), 1.5, 1.5)
    elif kind == "search":
        painter.drawEllipse(QRectF(4.5, 4.5, 12.5, 12.5))
        line(15.5, 15.5, 20.5, 20.5)
    elif kind == "x":
        line(6, 6, 18, 18)
        line(18, 6, 6, 18)
    elif kind == "plus":
        line(12, 5, 12, 19)
        line(5, 12, 19, 12)
    elif kind == "info":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        line(12, 11, 12, 16.5)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 8), 1.3, 1.3)
    elif kind == "cpu":
        painter.drawRoundedRect(QRectF(7, 7, 10, 10), 1.5, 1.5)
        for i in (9, 12, 15):
            line(i, 4, i, 7)
            line(i, 17, i, 20)
            line(4, i, 7, i)
            line(17, i, 20, i)
    elif kind == "arrow-up":
        line(12, 19, 12, 6)
        poly([(6.5, 11), (12, 5.5), (17.5, 11)])
    elif kind == "arrow-down":
        line(12, 5, 12, 18)
        poly([(6.5, 13), (12, 18.5), (17.5, 13)])
    elif kind == "monitor":
        painter.drawRoundedRect(QRectF(3.5, 5, 17, 12), 1.5, 1.5)
        line(9, 20.5, 15, 20.5)
        line(12, 17, 12, 20.5)
    elif kind == "shield":
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.lineTo(19, 6)
        path.cubicTo(19, 13, 16, 18, 12, 20.5)
        path.cubicTo(8, 18, 5, 13, 5, 6)
        path.closeSubpath()
        painter.drawPath(path)
    elif kind == "cat":
        # Original geometric cat-head silhouette (two triangle ears).
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        poly([(5, 10), (5.5, 3.5), (10, 6.5)], close=True, fill=True)
        poly([(19, 10), (18.5, 3.5), (14, 6.5)], close=True, fill=True)
        painter.drawEllipse(QRectF(3.8, 6, 16.4, 14.5))
        painter.setBrush(QColor("#FFFFFF") if color != "#FFFFFF" else QColor("#000000"))
        painter.drawEllipse(QPointF(8.8, 13.2), 1.35, 1.7)
        painter.drawEllipse(QPointF(15.2, 13.2), 1.35, 1.7)
    else:
        painter.drawEllipse(QRectF(5, 5, 14, 14))
    painter.restore()


class IconWidget(QWidget):
    """Fixed-size painted icon."""

    def __init__(self, kind: str, color: str, size: int = 22, parent=None,
                 width: float = 1.9):
        super().__init__(parent)
        self.kind = kind
        self.color = color
        self.icon_width = width
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_color(self, color: str) -> None:
        self.color = color
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        draw_icon(painter, self.kind, QRectF(self.rect()), self.color,
                  self.icon_width)
        painter.end()
