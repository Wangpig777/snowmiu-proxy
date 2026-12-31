"""Main window: Clash Verge Rev replica UI (v0.2).

Eight pages 首页/代理/订阅/连接/规则/日志/测试/设置, light MUI-style
theme by default (primary #007AFF on #F5F5F5), dark switchable in
设置. Layout, wording and card structure follow the reference app;
icons are hand-drawn geometry (icons.py), no third-party assets.

Backend (subscription parsing, config builder, Mihomo controller,
system proxy, core manager) is reused unchanged from v0.1.
"""
from __future__ import annotations

import socket
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QCloseEvent, QColor, QFont, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFrame, QGraphicsDropShadowEffect,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__, system_proxy, theme
from .builtin_subscription import (describe_builtin_subscription,
                                   pending_builtin_subscription)
from .config_builder import DEFAULT_GROUP, build_runtime_config, dump_config
from .controller import ControllerError, MihomoClient
from .core_manager import (CoreManager, diagnose_core_exit, find_core,
                           port_in_use)
from .icons import IconWidget, draw_icon
from .storage import Settings, Storage
from .subscription import (
    SubscriptionError, SubscriptionInfo, extract_rules, fetch_subscription,
    human_bytes, mask_url, parse_subscription, split_rule,
)
from .workers import CoreLogReader, DelayWorker, FunctionWorker

MODE_LABELS = [("rule", "规则"), ("global", "全局"), ("direct", "直连")]
MODE_HINTS = {
    "rule": "基于预设规则智能判断流量走向，提供灵活的代理策略",
    "global": "所有流量都通过当前选中的代理节点转发",
    "direct": "所有流量直接连接，不经过任何代理节点",
}
NAV_ITEMS = [
    ("home", "首页"), ("wifi", "代理"), ("layers", "订阅"), ("globe", "连接"),
    ("rules", "规则"), ("logs", "日志"), ("lock", "测试"), ("gear", "设置"),
]
GROUP_TYPE_LABELS = {
    "select": "Selector", "url-test": "URLTest", "fallback": "Fallback",
    "load-balance": "LoadBalance", "relay": "Relay",
}
NODE_TYPE_LABELS = {
    "ss": "Shadowsocks", "ssr": "ShadowsocksR", "vmess": "Vmess",
    "vless": "Vless", "trojan": "Trojan", "hysteria": "Hysteria",
    "hysteria2": "Hysteria2", "hy2": "Hysteria2", "tuic": "Tuic",
    "wireguard": "WireGuard", "http": "Http", "socks5": "Socks5",
    "direct": "Direct", "reject": "Reject",
}
TEST_SITES = [
    ("Google", "www.google.com"), ("YouTube", "www.youtube.com"),
    ("GitHub", "github.com"), ("ChatGPT", "chatgpt.com"),
    ("Cloudflare", "www.cloudflare.com"), ("Telegram", "telegram.org"),
    ("百度", "www.baidu.com"), ("哔哩哔哩", "www.bilibili.com"),
]


def _qcolor(css: str) -> QColor:
    """Parse #RRGGBB or rgba(r,g,b,a) CSS colour for QPainter."""
    text = css.strip()
    if text.startswith("rgba(") and text.endswith(")"):
        parts = [part.strip() for part in text[5:-1].split(",")]
        if len(parts) == 4:
            return QColor(int(parts[0]), int(parts[1]), int(parts[2]),
                          int(float(parts[3]) * 255))
    return QColor(text)


def _dispose(widget: QWidget) -> None:
    """Remove a dynamic widget immediately (deleteLater alone leaves
    ghost painting until the deferred-delete event runs)."""
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def _kind(widget: QWidget, kind: str) -> QWidget:
    widget.setProperty("frameKind", kind)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    return widget


def _set_role(widget: QWidget, role: str) -> QWidget:
    widget.setProperty("role", role)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    return widget


def _named(widget: QWidget, name: str) -> QWidget:
    """Stable id for Windows UIA / pywinauto (windows_desktop_e2e skill)."""
    widget.setObjectName(name)
    widget.setAccessibleName(name)
    widget.setAccessibleIdentifier(name)
    return widget


class Switch(QAbstractButton):
    """MUI-style switch: 44x24 pill, blue when on, white thumb."""

    def __init__(self, palette: dict, checked: bool = False, parent=None):
        super().__init__(parent)
        self.p = palette
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = _qcolor(self.p["primary"] if self.isChecked()
                        else self.p["switch_off"])
        if not self.isEnabled():
            track.setAlpha(110)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(1, 2, 42, 20), 10, 10)
        thumb_x = 23 if self.isChecked() else 3
        painter.setBrush(QColor(0, 0, 0, 40))
        painter.drawEllipse(QRectF(thumb_x, 4.6, 18, 18))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(thumb_x, 3.6, 18, 18))
        painter.end()


def _cover_rect(pixmap_size, widget_size) -> QRectF:
    """Rect (in widget coords) where pixmap covers widget, centred."""
    scale = max(widget_size.width() / max(pixmap_size.width(), 1),
                widget_size.height() / max(pixmap_size.height(), 1))
    w = pixmap_size.width() * scale
    h = pixmap_size.height() * scale
    return QRectF((widget_size.width() - w) / 2,
                  (widget_size.height() - h) / 2, w, h)


class GlassFrame(QFrame):
    """Card that paints frosted glass over the wallpaper when enabled.

    Qt has no backdrop-filter, so the main window pre-blurs the winter
    wallpaper and each card draws the blurred crop aligned to its
    position in the window, plus a white overlay (SkillManager glass
    40% -> frost alpha ~0.30, fluid card 44%).
    """

    glass_radius = 8
    glass_tint: str | None = None

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        window = self.window()
        painter_fn = getattr(window, "paint_glass", None)
        if painter_fn is not None and painter_fn(self):
            return
        super().paintEvent(event)


class WallpaperWidget(QWidget):
    """Central widget painting the winter wallpaper (veil 0%)."""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        window = self.window()
        painter_fn = getattr(window, "paint_wallpaper", None)
        if painter_fn is not None and painter_fn(self):
            return
        super().paintEvent(event)


class ClickableFrame(GlassFrame):
    clicked = Signal()
    right_clicked = Signal(object)  # global QPoint

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        elif event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(event.globalPosition().toPoint())
        super().mousePressEvent(event)


class TrafficChart(QWidget):
    """Upload/download line chart like the home 流量统计 card."""

    def __init__(self, palette: dict, parent=None, compact: bool = False):
        super().__init__(parent)
        self.p = palette
        self.compact = compact
        self.up: list[float] = []
        self.down: list[float] = []
        self.setMinimumHeight(56 if compact else 150)

    def set_data(self, up: list[float], down: list[float]) -> None:
        self.up, self.down = list(up), list(down)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left = 0 if self.compact else 44
        top = 4 if self.compact else 22
        bottom = h - (2 if self.compact else 8)
        painter.setPen(QPen(_qcolor(self.p["border"]), 1))
        rows = 2 if self.compact else 4
        for i in range(rows + 1):
            y = top + (bottom - top) * i / rows
            painter.drawLine(QPointF(left, y), QPointF(w - 2, y))
        peak = max([1.0] + self.up + self.down)
        if not self.compact:
            painter.setPen(QColor(self.p["muted"]))
            font = painter.font()
            font.setPixelSize(11)
            painter.setFont(font)
            painter.drawText(QRectF(left + 4, 2, 120, 16), "10 Minutes")
            for i in range(rows + 1):
                value = peak * (rows - i) / rows
                y = top + (bottom - top) * i / rows
                painter.drawText(QRectF(0, y - 7, left - 6, 14),
                                 Qt.AlignmentFlag.AlignRight,
                                 human_bytes(value).replace(" ", ""))
            painter.setPen(QColor(self.p["secondary"]))
            painter.drawText(QRectF(w - 34, 0, 32, 14),
                             Qt.AlignmentFlag.AlignRight, "上传")
            painter.setPen(QColor(self.p["primary"]))
            painter.drawText(QRectF(w - 34, 13, 32, 14),
                             Qt.AlignmentFlag.AlignRight, "下载")
        for series, colour in ((self.up, self.p["secondary"]),
                               (self.down, self.p["primary"])):
            if len(series) < 2:
                series = [0.0] * 30
            path = QPainterPath()
            span = max(len(series) - 1, 1)
            for i, value in enumerate(series):
                x = left + (w - left - 4) * i / span
                y = bottom - (bottom - top) * min(value / peak, 1.0)
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            if self.compact:
                fill = QPainterPath(path)
                fill.lineTo(left + (w - left - 4), bottom)
                fill.lineTo(left, bottom)
                fill.closeSubpath()
                gradient = QLinearGradient(0, top, 0, bottom)
                top_colour = _qcolor(colour)
                top_colour.setAlpha(90)
                bottom_colour = _qcolor(colour)
                bottom_colour.setAlpha(8)
                gradient.setColorAt(0, top_colour)
                gradient.setColorAt(1, bottom_colour)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gradient)
                painter.drawPath(fill)
            painter.setPen(QPen(QColor(colour), 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.end()


class SnowStrip(QWidget):
    """Gradient winter strip with snow dots under the sidebar brand."""

    def __init__(self, palette: dict, parent=None):
        super().__init__(parent)
        self.p = palette
        self.setFixedHeight(7)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0, _qcolor(self.p["primary"]))
        gradient.setColorAt(0.55, QColor("#7FB2F0"))
        gradient.setColorAt(1, _qcolor(self.p["secondary"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(0, 1, self.width(), 5), 2.5, 2.5)
        painter.setBrush(QColor(255, 255, 255, 220))
        for frac, radius in ((0.08, 1.6), (0.24, 1.1), (0.42, 1.8),
                             (0.63, 1.2), (0.81, 1.6), (0.94, 1.1)):
            painter.drawEllipse(
                QPointF(self.width() * frac, 3.5), radius, radius)
        painter.end()


def _draw_snowflake(painter: QPainter, cx: float, cy: float,
                    radius: float, colour: QColor, width: float = 1.6) -> None:
    """Six-arm snowflake with small branch ticks (hand-drawn geometry)."""
    import math
    painter.setPen(QPen(colour, width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap))
    for step in range(6):
        angle = math.radians(60 * step - 90)
        dx, dy = math.cos(angle), math.sin(angle)
        painter.drawLine(QPointF(cx, cy),
                         QPointF(cx + dx * radius, cy + dy * radius))
        for frac in (0.55, 0.8):
            bx, by = cx + dx * radius * frac, cy + dy * radius * frac
            tick = radius * 0.32
            for sign in (-1, 1):
                branch = angle + sign * math.radians(45)
                painter.drawLine(
                    QPointF(bx, by),
                    QPointF(bx + math.cos(branch) * tick,
                            by + math.sin(branch) * tick))


class BrandDecor(QWidget):
    """Decor for the blank right of the sidebar brand title: gradient
    infinity badge (echoing the hairpin) + snowflake + sparkle dots."""

    def __init__(self, palette: dict, parent=None):
        super().__init__(parent)
        self.p = palette
        self.setFixedSize(30, 42)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Snowflake on top, soft blue.
        flake = QColor("#7FB2F0")
        flake.setAlpha(210)
        _draw_snowflake(painter, 15, 9, 7.5, flake, 1.4)
        # Gradient infinity pill under the snowflake.
        pill = QRectF(1, 21, 28, 17)
        gradient = QLinearGradient(pill.left(), pill.top(),
                                   pill.right(), pill.bottom())
        gradient.setColorAt(0, _qcolor(self.p["primary"]))
        gradient.setColorAt(1, QColor("#8B7CF6"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(pill, 8.5, 8.5)
        painter.setBrush(QColor(255, 255, 255, 160))
        for x, y, r in ((6, 25, 1.0), (24, 34, 0.9)):
            painter.drawEllipse(QPointF(x, y), r, r)
        painter.setPen(QColor(255, 255, 255))
        font = QFont()
        font.setPixelSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, "∞")
        # Sparkle dots beside the snowflake.
        painter.setPen(Qt.PenStyle.NoPen)
        for x, y, r, alpha in ((27, 4, 1.4, 180), (3, 15, 1.1, 140)):
            dot = _qcolor(self.p["primary"])
            dot.setAlpha(alpha)
            painter.setBrush(dot)
            painter.drawEllipse(QPointF(x, y), r, r)
        painter.end()


class TitleDecor(QWidget):
    """Small snowflake + fading gradient line beside page titles."""

    def __init__(self, palette: dict, parent=None):
        super().__init__(parent)
        self.p = palette
        self.setFixedSize(64, 20)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        flake = _qcolor(self.p["primary"])
        flake.setAlpha(190)
        _draw_snowflake(painter, 10, 10, 7, flake, 1.4)
        gradient = QLinearGradient(22, 0, 62, 0)
        start = _qcolor(self.p["primary"])
        start.setAlpha(170)
        end = QColor("#8B7CF6")
        end.setAlpha(0)
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(22, 8.5, 40, 3), 1.5, 1.5)
        dot = _qcolor(self.p["secondary"])
        dot.setAlpha(200)
        painter.setBrush(dot)
        painter.drawEllipse(QPointF(27, 4), 1.5, 1.5)
        painter.end()


class MainWindow(QMainWindow):
    def __init__(self, storage: Storage | None = None):
        super().__init__()
        self.storage = storage or Storage()
        self.settings: Settings = self.storage.load_settings()
        self.core = CoreManager()
        self.subscription: SubscriptionInfo | None = None
        self.delays: dict[str, int] = {}
        self.test_results: dict[str, int] = {}
        self._workers: list = []
        self._log_reader: CoreLogReader | None = None
        self._log_lines: list[str] = []
        self._core_error = ""  # last core start/exit failure, shown on home
        self._core_log_tail: list[str] = []
        self._traffic_totals = (0, 0)
        self._traffic_at = 0.0
        self._up_history: list[float] = [0.0] * 40
        self._down_history: list[float] = [0.0] * 40
        self._conn_prev: dict[str, tuple[int, int, float]] = {}
        self._expanded_groups: set[str] = set()
        self._sort_by_delay = False
        self._only_available = False
        self._net_tab = "system"  # home 网络设置 tab: system | tun
        self._page_index = 0
        self.node_card_count = 0
        self.ip_text = "未检测"
        self.p = theme.palette(self.settings.theme_mode)

        self.setWindowTitle("雪缪代理 SnowMiu")
        # Fixed compact window (owner request): not resizable, no maximize.
        self.setFixedSize(940, 620)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)

        self._load_wallpaper()
        self._load_saved_profile()
        start_pages = [label for _icon, label in NAV_ITEMS]
        if self.settings.start_page in start_pages:
            self._page_index = start_pages.index(self.settings.start_page)
        self._build_ui()
        self.pages.setCurrentIndex(self._page_index)
        self._refresh_all()

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_core)
        self._poll_timer.start(3000)

        self.log("应用已启动。导入订阅后即可查看节点；放好 Mihomo 核心后可启动代理。")
        self._maybe_import_builtin_subscription()
        # Auto-start the core: before this the core NEVER started by itself,
        # so enabling system proxy pointed all traffic at a dead port.
        QTimer.singleShot(300, self._auto_start_core)

    # ------------------------------------------------------------- helpers
    def _label(self, text: str, size: int = 14, colour: str | None = None,
               bold: bool = False) -> QLabel:
        widget = QLabel(text)
        weight = "600" if bold else "400"
        widget.setStyleSheet(
            f"QLabel {{ font-size: {size}px; font-weight: {weight}; "
            f"color: {colour or self.p['text']}; background-color: transparent; "
            "border: none; }")
        return widget

    def _card(self, radius: int | None = None) -> tuple[QFrame, QVBoxLayout]:
        radius = radius or int(self.p.get("card_radius", 8))
        frame = GlassFrame()
        frame.glass_radius = radius
        _kind(frame, "card")
        shadow = QGraphicsDropShadowEffect(frame)
        shadow.setBlurRadius(10)
        shadow.setOffset(0, 1)
        shadow.setColor(QColor(0, 0, 0, 22))
        frame.setGraphicsEffect(shadow)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(13, 10, 13, 11)
        layout.setSpacing(6)
        return frame, layout

    def _chip(self, text: str, primary: bool = False) -> QLabel:
        colour = self.p["primary"] if primary else self.p["muted"]
        widget = QLabel(text)
        widget.setStyleSheet(
            f"QLabel {{ font-size: 11px; color: {colour}; "
            f"background-color: transparent; border: 1px solid "
            f"{self.p['primary'] if primary else self.p['border']}; "
            "border-radius: 4px; padding: 1px 6px; }")
        widget.setFixedHeight(19)
        return widget

    def _icon_button(self, kind: str, tooltip: str, size: int = 34,
                     colour: str | None = None) -> QPushButton:
        button = QPushButton()
        button.setToolTip(tooltip)
        button.setFixedSize(size, size)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        _set_role(button, "plain")
        layout = QHBoxLayout(button)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(IconWidget(kind, colour or self.p["text"], 21),
                         alignment=Qt.AlignmentFlag.AlignCenter)
        return button

    def _segmented(self, options: list[tuple[str, str]], current: str,
                   on_change, filled: bool = True, height: int = 32,
                   font_size: int = 13, padding_x: int = 16,
                   expand: bool = False) -> tuple[QWidget, dict[str, QPushButton]]:
        """MUI toggle-button group; selected = blue filled, rest outlined."""
        holder = QWidget()
        _kind(holder, "transparent")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(holder)
        group.setExclusive(True)
        for index, (value, label) in enumerate(options):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setChecked(value == current)
            button.setFixedHeight(height)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            radius_l = "6px" if index == 0 else "0px"
            radius_r = "6px" if index == len(options) - 1 else "0px"
            if filled:
                button.setStyleSheet(
                    "QPushButton { background-color: " + self.p["card"] + "; "
                    f"color: {self.p['primary']}; font-size: {font_size}px; "
                    f"border: 1px solid {self.p['primary']}; "
                    f"border-top-left-radius: {radius_l}; "
                    f"border-bottom-left-radius: {radius_l}; "
                    f"border-top-right-radius: {radius_r}; "
                    f"border-bottom-right-radius: {radius_r}; "
                    f"padding: 4px {padding_x}px; }}"
                    "QPushButton:checked { background-color: "
                    + self.p["primary"] + "; color: #FFFFFF; }"
                    "QPushButton:hover { background-color: "
                    + self.p["primary_chip_bg"] + "; color: "
                    + self.p["primary"] + "; }"
                    "QPushButton:checked:hover { background-color: "
                    + self.p["primary"] + "; color: #FFFFFF; }")
            button.clicked.connect(
                lambda _checked=False, v=value: on_change(v))
            group.addButton(button)
            buttons[value] = button
            row.addWidget(button, 1 if expand else 0)
        holder._group = group  # keep alive
        return holder, buttons

    def _sync_segmented(self, buttons: dict[str, QPushButton], value: str) -> None:
        for key, button in buttons.items():
            button.blockSignals(True)
            button.setChecked(key == value)
            button.blockSignals(False)

    def _page_header(self, title: str) -> tuple[QWidget, QHBoxLayout]:
        holder = QWidget()
        _kind(holder, "header")
        row = QHBoxLayout(holder)
        row.setContentsMargins(16, 9, 16, 9)
        row.setSpacing(8)
        row.addWidget(self._label(title, 18, bold=True))
        row.addWidget(TitleDecor(self.p))
        row.addStretch(1)
        return holder, row

    def _scroll_page(self, header: QWidget, body: QWidget) -> QWidget:
        page = QWidget()
        _kind(page, "body")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        return page

    def _body_widget(self) -> tuple[QWidget, QVBoxLayout]:
        body = QWidget()
        _kind(body, "body")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(13, 11, 13, 13)
        layout.setSpacing(10)
        return body, layout

    # ------------------------------------------------------------ wallpaper
    def _load_wallpaper(self) -> None:
        self._wallpaper: QPixmap | None = None
        self._wallpaper_blurred: QPixmap | None = None
        candidates = [Path(__file__).resolve().parent / "assets" / "winter.jpg"]
        meipass = getattr(__import__("sys"), "_MEIPASS", None)
        if meipass:
            candidates.insert(0, Path(meipass) / "clash_clone" / "assets"
                              / "winter.jpg")
        for candidate in candidates:
            if candidate.is_file():
                pixmap = QPixmap(str(candidate))
                if not pixmap.isNull():
                    self._wallpaper = pixmap
                    image = pixmap.toImage().scaled(
                        max(8, pixmap.width() // 14),
                        max(8, pixmap.height() // 14),
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
                    image = image.scaled(
                        pixmap.size(),
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
                    self._wallpaper_blurred = QPixmap.fromImage(image)
                break

    def paint_wallpaper(self, widget: QWidget) -> bool:
        if not self.p.get("wallpaper") or self._wallpaper is None:
            return False
        painter = QPainter(widget)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        target = _cover_rect(self._wallpaper.size(), widget.size())
        painter.drawPixmap(target, self._wallpaper,
                           QRectF(self._wallpaper.rect()))
        painter.end()
        return True

    def paint_glass(self, widget: GlassFrame) -> bool:
        if not self.p.get("wallpaper") or self._wallpaper_blurred is None:
            return False
        painter = QPainter(widget)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        radius = widget.glass_radius
        path = QPainterPath()
        path.addRoundedRect(QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                            radius, radius)
        painter.setClipPath(path)
        window_size = self.size()
        cover = _cover_rect(self._wallpaper_blurred.size(), window_size)
        origin = widget.mapTo(self, widget.rect().topLeft())
        scale = cover.width() / max(self._wallpaper_blurred.width(), 1)
        source = QRectF((origin.x() - cover.x()) / scale,
                        (origin.y() - cover.y()) / scale,
                        widget.width() / scale, widget.height() / scale)
        painter.drawPixmap(QRectF(widget.rect()), self._wallpaper_blurred,
                           source)
        painter.fillRect(widget.rect(), QColor(255, 255, 255, 112))
        if widget.glass_tint:
            painter.fillRect(widget.rect(), QColor(*widget.glass_tint))
        painter.setClipping(False)
        painter.setPen(QPen(QColor(255, 255, 255, 140), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()
        return True

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.p = theme.palette(self.settings.theme_mode)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(self.p))
        central = WallpaperWidget()
        _kind(central, "body")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_home_page())
        self.pages.addWidget(self._build_proxy_page())
        self.pages.addWidget(self._build_subscription_page())
        self.pages.addWidget(self._build_connections_page())
        self.pages.addWidget(self._build_rules_page())
        self.pages.addWidget(self._build_logs_page())
        self.pages.addWidget(self._build_test_page())
        self.pages.addWidget(self._build_settings_page())
        self.pages.currentChanged.connect(self._on_page_changed)
        root.addWidget(self.pages, 1)
        self.setCentralWidget(central)
        self._sync_nav()

    def _on_page_changed(self, index: int) -> None:
        self._page_index = index
        self._sync_nav()
        if index == 3:
            self._refresh_connections()
        elif index == 4:
            self._refresh_rules()

    def _goto(self, index: int) -> None:
        self.pages.setCurrentIndex(index)

    def _brand_pixmap(self, size: int = 40) -> QPixmap:
        """Rounded anime app icon for the sidebar brand area."""
        candidates = [Path(__file__).resolve().parent / "assets"
                      / "snowmiu-icon.png"]
        meipass = getattr(__import__("sys"), "_MEIPASS", None)
        if meipass:
            candidates.insert(0, Path(meipass) / "clash_clone" / "assets"
                              / "snowmiu-icon.png")
        for candidate in candidates:
            if candidate.is_file():
                source = QPixmap(str(candidate))
                if not source.isNull():
                    scaled = source.scaled(
                        size, size, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
                    rounded = QPixmap(size, size)
                    rounded.fill(Qt.GlobalColor.transparent)
                    painter = QPainter(rounded)
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    path = QPainterPath()
                    path.addRoundedRect(QRectF(0, 0, size, size), 10, 10)
                    painter.setClipPath(path)
                    painter.drawPixmap(0, 0, scaled)
                    painter.end()
                    return rounded
        return QPixmap()

    def _sidebar_divider(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(
            f"QFrame {{ background-color: {self.p['border']}; "
            f"color: {self.p['text']}; border: none; }}")
        return line

    def _build_sidebar(self) -> QWidget:
        frame = QFrame()
        frame.setFixedWidth(192)
        _kind(frame, "sidebar")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 10, 10, 8)
        layout.setSpacing(3)

        # Brand: bigger anime icon + name + version + winter strip.
        logo_row = QHBoxLayout()
        logo_row.setContentsMargins(2, 0, 2, 0)
        logo_row.setSpacing(6)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setPixmap(self._brand_pixmap(40))
        logo.setStyleSheet(
            f"QLabel {{ color: {self.p['text']}; "
            "background-color: transparent; border: none; }")
        logo_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(1)
        brand_text.addWidget(self._label("雪缪代理", 17, bold=True))
        brand_text.addWidget(self._label(
            f"SnowMiu · v{__version__}", 10, self.p["muted"]))
        logo_row.addLayout(brand_text)
        logo_row.addStretch(1)
        logo_row.addWidget(BrandDecor(self.p))
        layout.addLayout(logo_row)
        layout.addWidget(SnowStrip(self.p))

        # Grouped, left-aligned nav: roomier item spacing, shifted a
        # little toward the sidebar centre (larger left padding).
        self._nav_buttons: list[QPushButton] = []
        self._nav_dots: list[QLabel] = []
        groups = [("主要功能", NAV_ITEMS[:4]), ("工具", NAV_ITEMS[4:])]
        index = 0
        for group_name, items in groups:
            caption = self._label(group_name, 11, self.p["muted"])
            caption.setContentsMargins(20, 6, 0, 2)
            layout.addWidget(caption)
            for item_index, (icon, label) in enumerate(items):
                if item_index:
                    layout.addSpacing(2)
                button = QPushButton()
                _named(button, f"nav_{index}_{label}")
                button.setCheckable(True)
                button.setFixedHeight(42)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                row = QHBoxLayout(button)
                row.setContentsMargins(20, 0, 12, 0)
                row.setSpacing(12)
                row.addWidget(IconWidget(icon, self.p["text"], 19))
                text = self._label(label, 14)
                text.setAlignment(Qt.AlignmentFlag.AlignLeft
                                  | Qt.AlignmentFlag.AlignVCenter)
                row.addWidget(text)
                row.addStretch(1)
                dot = self._label("●", 8, self.p["primary"])
                dot.setVisible(False)
                row.addWidget(dot)
                self._nav_dots.append(dot)
                button.clicked.connect(
                    lambda _checked=False, i=index: self._goto(i))
                self._nav_buttons.append(button)
                layout.addWidget(button)
                index += 1

        layout.addStretch(1)

        # Rich glass status/control card: core + node + delay badge,
        # mode quick-switch, system-proxy switch, live traffic area
        # chart and a 2x2 metric grid. All values are real state.
        card, card_layout = self._card()
        card_layout.setContentsMargins(9, 8, 9, 8)
        card_layout.setSpacing(4)
        core_row = QHBoxLayout()
        core_row.setSpacing(7)
        self.sidebar_core_dot = self._label("●", 9, self.p["muted"])
        core_row.addWidget(self.sidebar_core_dot)
        self.sidebar_core_label = self._label("内核未运行", 12, bold=True)
        core_row.addWidget(self.sidebar_core_label)
        core_row.addStretch(1)
        self.sidebar_delay_badge = self._label("—", 11, self.p["muted"])
        self.sidebar_delay_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sidebar_delay_badge.setFixedHeight(19)
        self.sidebar_delay_badge.setMinimumWidth(46)
        self._style_delay_badge(None)
        core_row.addWidget(self.sidebar_delay_badge)
        card_layout.addLayout(core_row)
        self.sidebar_node_label = self._label(
            "未选择节点", 13, bold=True)
        self.sidebar_node_label.setContentsMargins(14, 0, 0, 0)
        card_layout.addWidget(self.sidebar_node_label)
        self.sidebar_node_sub = self._label(
            "导入订阅后显示当前节点", 11, self.p["muted"])
        self.sidebar_node_sub.setContentsMargins(14, 0, 0, 0)
        card_layout.addWidget(self.sidebar_node_sub)
        card_layout.addWidget(self._sidebar_divider())
        mode_tabs, self._sidebar_mode_buttons = self._segmented(
            MODE_LABELS, self.settings.mode, self._set_mode,
            height=27, font_size=12, padding_x=4, expand=True)
        for value, button in self._sidebar_mode_buttons.items():
            _named(button, f"sidebar_mode_{value}")
        card_layout.addWidget(mode_tabs)
        sys_row = QHBoxLayout()
        sys_row.setContentsMargins(2, 0, 2, 0)
        sys_row.setSpacing(8)
        sys_row.addWidget(IconWidget("pause-circle", self.p["muted"], 17))
        sys_row.addWidget(self._label("系统代理", 13))
        sys_row.addStretch(1)
        self.sidebar_sys_switch = Switch(
            self.p, bool(self.settings.system_proxy_enabled
                         and system_proxy.is_windows()))
        _named(self.sidebar_sys_switch, "sidebar_system_proxy_switch")
        self.sidebar_sys_switch.toggled.connect(self._toggle_system_proxy)
        sys_row.addWidget(self.sidebar_sys_switch)
        card_layout.addLayout(sys_row)
        card_layout.addWidget(self._sidebar_divider())
        self.sidebar_chart = TrafficChart(self.p, compact=True)
        self.sidebar_chart.setFixedHeight(38)
        card_layout.addWidget(self.sidebar_chart)
        metrics = QGridLayout()
        metrics.setContentsMargins(2, 0, 2, 0)
        metrics.setHorizontalSpacing(6)
        metrics.setVerticalSpacing(2)
        self.sidebar_up = self._sidebar_stat(
            "arrow-up", "0", "B/s", self.p["secondary"])
        self.sidebar_down = self._sidebar_stat(
            "arrow-down", "0", "B/s", self.p["primary"])
        self.sidebar_mem = self._sidebar_stat(
            "cpu", "—", "MB", self.p["text"])
        self.sidebar_conn = self._sidebar_stat(
            "globe", "—", "连接", self.p["text"])
        metrics.addLayout(self.sidebar_up, 0, 0)
        metrics.addLayout(self.sidebar_down, 0, 1)
        metrics.addLayout(self.sidebar_mem, 1, 0)
        metrics.addLayout(self.sidebar_conn, 1, 1)
        card_layout.addLayout(metrics)
        layout.addWidget(card)

        self.sidebar_footer = self._label("", 10, self.p["muted"])
        self.sidebar_footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.sidebar_footer)
        return frame

    def _style_delay_badge(self, delay: int | None) -> None:
        colour = self._delay_colour(delay)
        self.sidebar_delay_badge.setStyleSheet(
            f"QLabel {{ font-size: 11px; font-weight: 600; color: {colour}; "
            f"background-color: transparent; border: 1px solid {colour}; "
            "border-radius: 9px; padding: 1px 7px; }")

    def _sidebar_stat(self, icon: str, value: str, unit: str,
                      colour: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        row.addWidget(IconWidget(icon, self.p["muted"], 13))
        value_label = self._label(value, 12, colour)
        value_label.setAlignment(Qt.AlignmentFlag.AlignRight
                                 | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(value_label, 1)
        unit_label = self._label(unit, 10, self.p["muted"])
        unit_label.setAlignment(Qt.AlignmentFlag.AlignRight
                                | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(unit_label)
        row._value = value_label  # type: ignore[attr-defined]
        row._unit = unit_label  # type: ignore[attr-defined]
        return row

    def _sync_nav(self) -> None:
        for index, button in enumerate(getattr(self, "_nav_buttons", [])):
            selected = index == self._page_index
            button.blockSignals(True)
            button.setChecked(selected)
            button.blockSignals(False)
            bg = self.p["primary_soft"] if selected else "transparent"
            button.setStyleSheet(
                f"QPushButton {{ background-color: {bg}; "
                f"color: {self.p['text']}; border: none; "
                "border-radius: 10px; padding: 0px; }"
                f"QPushButton:hover {{ background-color: "
                f"{self.p['primary_chip_bg']}; color: {self.p['text']}; }}")
            dots = getattr(self, "_nav_dots", [])
            if index < len(dots):
                dots[index].setVisible(selected)

    # ------------------------------------------------------------ home page
    def _card_header(self, layout: QVBoxLayout, icon: str, title: str,
                     icon_colour: str | None = None) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        chip = QFrame()
        chip.setFixedSize(34, 34)
        _kind(chip, "iconChip")
        chip_layout = QHBoxLayout(chip)
        chip_layout.setContentsMargins(0, 0, 0, 0)
        chip_layout.addWidget(
            IconWidget(icon, icon_colour or self.p["primary"], 20),
            alignment=Qt.AlignmentFlag.AlignCenter)
        row.addWidget(chip)
        row.addWidget(self._label(title, 16))
        row.addStretch(1)
        layout.addLayout(row)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(
            f"QFrame {{ background-color: {self.p['border']}; "
            f"color: {self.p['muted']}; border: none; }}")
        layout.addWidget(line)
        return row

    def _build_home_page(self) -> QWidget:
        header, header_row = self._page_header("首页")
        for kind, tip in (("network", "轻量模式"), ("help", "帮助"),
                          ("gear", "设置")):
            button = self._icon_button(kind, tip)
            if kind == "gear":
                button.clicked.connect(lambda: self._goto(7))
            header_row.addWidget(button)

        body, layout = self._body_widget()
        self.core_banner = QFrame()
        _kind(self.core_banner, "banner")
        banner_layout = QHBoxLayout(self.core_banner)
        banner_layout.setContentsMargins(14, 9, 14, 9)
        self.core_banner_text = self._label("", 13, "#7A4A00")
        self.core_banner_text.setWordWrap(True)
        banner_layout.addWidget(self.core_banner_text, 1)
        layout.addWidget(self.core_banner)

        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        # 订阅 card
        sub_card, sub_layout = self._card()
        self._card_header(sub_layout, "cloud", "订阅")
        self.home_sub_body = QVBoxLayout()
        self.home_sub_body.setSpacing(6)
        sub_layout.addLayout(self.home_sub_body, 1)
        grid.addWidget(sub_card, 0, 0)

        # 当前节点 card
        node_card, node_layout = self._card()
        node_header = self._card_header(node_layout, "diamond", "当前节点")
        sort_button = self._icon_button("sort", "排序")
        node_header.addWidget(sort_button)
        proxy_button = QPushButton("代理  ›")
        _named(proxy_button, "home_goto_proxy")
        proxy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        proxy_button.clicked.connect(lambda: self._goto(1))
        node_header.addWidget(proxy_button)
        self.home_node_body = QVBoxLayout()
        node_layout.addLayout(self.home_node_body, 1)
        grid.addWidget(node_card, 0, 1)

        # 网络设置 card
        net_card, net_layout = self._card()
        self._card_header(net_layout, "network", "网络设置")
        net_tabs, self._net_tab_buttons = self._segmented(
            [("system", "系统代理"), ("tun", "虚拟网卡模式")], self._net_tab,
            self._set_net_tab, height=38)
        net_layout.addWidget(net_tabs)
        self.net_hint = self._label("", 12, self.p["muted"])  # type: ignore[arg-type]
        self.net_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.net_hint.setWordWrap(True)
        self.net_hint.setStyleSheet(
            f"QLabel {{ font-size: 12px; color: {self.p['muted']}; "
            f"background-color: transparent; border: 1px solid "
            f"{self.p['primary_soft']}; border-radius: 6px; padding: 7px; }}")
        net_layout.addWidget(self.net_hint)
        self.net_switch_row = QHBoxLayout()
        net_layout.addLayout(self.net_switch_row)
        grid.addWidget(net_card, 1, 0)

        # 代理模式 card
        mode_card, mode_layout = self._card()
        self._card_header(mode_layout, "mode-rule", "代理模式")
        mode_tabs, self._home_mode_buttons = self._segmented(
            MODE_LABELS, self.settings.mode, self._set_mode, height=38)
        mode_layout.addWidget(mode_tabs)
        self.mode_hint = self._label(MODE_HINTS[self.settings.mode], 12,
                                     self.p["muted"])
        self.mode_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mode_hint.setWordWrap(True)
        self.mode_hint.setStyleSheet(
            f"QLabel {{ font-size: 12px; color: {self.p['muted']}; "
            f"background-color: transparent; border: 1px solid "
            f"{self.p['primary_soft']}; border-radius: 6px; padding: 7px; }}")
        mode_layout.addWidget(self.mode_hint)
        mode_layout.addStretch(1)
        grid.addWidget(mode_card, 1, 1)
        layout.addLayout(grid)

        # 流量统计 card
        traffic_card, traffic_layout = self._card()
        self._card_header(traffic_layout, "bolt", "流量统计",
                          self.p["secondary"])
        self.traffic_chart = TrafficChart(self.p)
        traffic_layout.addWidget(self.traffic_chart)
        layout.addWidget(traffic_card)

        # IP 信息 / 网站测试 / 订阅信息 row
        grid2 = QGridLayout()
        grid2.setSpacing(10)
        for col in range(3):
            grid2.setColumnStretch(col, 1)
        ip_card, ip_layout = self._card()
        self._card_header(ip_layout, "globe", "IP 信息")
        self.ip_label = self._label(self.ip_text, 15)
        self.ip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ip_layout.addWidget(self.ip_label)
        ip_button = QPushButton("检测 IP")
        ip_button.setCursor(Qt.CursorShape.PointingHandCursor)
        ip_button.clicked.connect(self._detect_ip)
        ip_layout.addWidget(ip_button, alignment=Qt.AlignmentFlag.AlignCenter)
        grid2.addWidget(ip_card, 0, 0)

        test_card, test_layout = self._card()
        test_header = self._card_header(test_layout, "target", "网站测试")
        go_test = QPushButton("测试  ›")
        go_test.setCursor(Qt.CursorShape.PointingHandCursor)
        go_test.clicked.connect(lambda: self._goto(6))
        test_header.addWidget(go_test)
        self.home_test_label = self._label("点击进入测试页测常用网站延迟", 13,
                                           self.p["muted"])
        self.home_test_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.home_test_label.setWordWrap(True)
        test_layout.addWidget(self.home_test_label, 1)
        grid2.addWidget(test_card, 0, 1)

        info_card, info_layout = self._card()
        self._card_header(info_layout, "info", "订阅信息")
        self.home_info_label = self._label("暂无订阅", 13, self.p["muted"])
        self.home_info_label.setWordWrap(True)
        info_layout.addWidget(self.home_info_label, 1)
        grid2.addWidget(info_card, 0, 2)
        layout.addLayout(grid2)
        layout.addStretch(1)
        return self._scroll_page(header, body)

    def _set_net_tab(self, tab: str) -> None:
        self._net_tab = tab
        self._sync_segmented(self._net_tab_buttons, tab)
        self._refresh_net_card()

    def _refresh_net_card(self) -> None:
        if not hasattr(self, "net_switch_row"):
            return
        while self.net_switch_row.count():
            item = self.net_switch_row.takeAt(0)
            if item.widget():
                _dispose(item.widget())
        is_system = self._net_tab == "system"
        if is_system:
            enabled = bool(self.settings.system_proxy_enabled
                           and system_proxy.is_windows())
            self.net_hint.setText(
                "系统代理已开启，浏览器等应用将通过代理访问网络" if enabled
                else "系统代理已关闭，建议大多数用户打开此选项")
            label_text, icon = "系统代理", "pause-circle"
        else:
            enabled = bool(self.settings.tun_enabled)
            self.net_hint.setText(
                "TUN（虚拟网卡）模式接管系统所有流量，启用时无须打开系统代理；"
                "需要以管理员身份运行核心或安装服务模式")
            label_text, icon = "虚拟网卡模式", "shield"
        self.net_switch_row.addWidget(IconWidget(icon, self.p["muted"], 22))
        self.net_switch_row.addWidget(self._label(label_text, 14))
        self.net_switch_row.addStretch(1)
        gear = self._icon_button("gear", "设置")
        gear.clicked.connect(lambda: self._goto(7))
        self.net_switch_row.addWidget(gear)
        switch = Switch(self.p, enabled)
        _named(switch, "home_system_proxy_switch" if is_system
               else "home_tun_switch")
        if is_system:
            switch.toggled.connect(self._toggle_system_proxy)
        else:
            switch.toggled.connect(self._toggle_tun)
        self.net_switch_row.addWidget(switch)

    def _detect_ip(self) -> None:
        self.ip_label.setText("检测中…")

        def job():
            request = urllib.request.Request(
                "https://api.ipify.org", headers={"User-Agent": "SnowMiu"})
            with urllib.request.urlopen(request, timeout=8) as response:
                return response.read().decode().strip()

        def done(ip):
            self.ip_text = str(ip)
            self.ip_label.setText(self.ip_text)
            self.log(f"公网 IP：{self.ip_text}")

        def failed(message):
            self.ip_label.setText("检测失败")
            self.log(f"IP 检测失败：{message}")

        self._run_worker(FunctionWorker(job), done, failed)

    # ----------------------------------------------------------- proxy page
    def _build_proxy_page(self) -> QWidget:
        header, header_row = self._page_header("代理组")
        collection = QPushButton("代理集合")
        collection.setCursor(Qt.CursorShape.PointingHandCursor)
        collection.clicked.connect(
            lambda: self.log("代理集合：当前订阅未提供 proxy-providers。"))
        header_row.addWidget(collection)
        mode_tabs, self._proxy_mode_buttons = self._segmented(
            MODE_LABELS, self.settings.mode, self._set_mode, height=34)
        header_row.addWidget(mode_tabs)

        body, layout = self._body_widget()
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        locate = self._icon_button("target", "定位当前节点")
        locate.clicked.connect(self._locate_current)
        toolbar.addWidget(locate)
        self.delay_button = self._icon_button("wifi", "延迟测试")
        _named(self.delay_button, "proxy_delay_test")
        self.delay_button.clicked.connect(self._test_all_delays)
        toolbar.addWidget(self.delay_button)
        sort_button = self._icon_button("sort", "按延迟排序")
        sort_button.clicked.connect(self._toggle_sort)
        toolbar.addWidget(sort_button)
        eye_button = self._icon_button("eye", "只显示可用节点")
        eye_button.clicked.connect(self._toggle_only_available)
        toolbar.addWidget(eye_button)
        toolbar.addStretch(1)
        self.node_search = QLineEdit()
        _named(self.node_search, "proxy_search")
        self.node_search.setPlaceholderText("搜索节点")
        self.node_search.setFixedWidth(180)
        self.node_search.textChanged.connect(lambda _t: self._refresh_proxy())
        toolbar.addWidget(self.node_search)
        layout.addLayout(toolbar)

        self.proxy_container = QVBoxLayout()
        self.proxy_container.setSpacing(10)
        layout.addLayout(self.proxy_container)
        layout.addStretch(1)
        return self._scroll_page(header, body)

    def _locate_current(self) -> None:
        group = self.settings.selected_group
        if group:
            self._expanded_groups.add(group)
            self._refresh_proxy()
        self.log(f"当前节点：{self.settings.selected_node or '未选择'}")

    def _toggle_sort(self) -> None:
        self._sort_by_delay = not self._sort_by_delay
        self.log("节点排序：" + ("按延迟" if self._sort_by_delay else "默认顺序"))
        self._refresh_proxy()

    def _toggle_only_available(self) -> None:
        self._only_available = not self._only_available
        self.log("只显示可用节点：" + ("开" if self._only_available else "关"))
        self._refresh_proxy()

    def _delay_colour(self, delay: int | None) -> str:
        if delay is None:
            return self.p["muted"]
        if delay < 0:
            return self.p["error"]
        if delay < 200:
            return self.p["success"]
        if delay < 500:
            return self.p["warning"]
        return self.p["error"]

    def _node_card(self, proxy: dict, group_name: str) -> ClickableFrame:
        name = str(proxy["name"])
        selected = (name == self.settings.selected_node
                    and group_name == self.settings.selected_group)
        if self.settings.mode == "global":
            selected = name == self.settings.selected_node
        card = ClickableFrame()
        card.glass_radius = int(self.p.get("card_radius", 8))
        card.glass_tint = (91, 91, 245, 51) if selected else None
        _kind(card, "nodeSelected" if selected else "node")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(8)
        shadow.setOffset(0, 1)
        shadow.setColor(QColor(0, 0, 0, 18))
        card.setGraphicsEffect(shadow)
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)
        top = QHBoxLayout()
        name_label = self._label(name, 14)
        name_label.setWordWrap(True)
        top.addWidget(name_label, 1)
        delay = self.delays.get(name)
        if delay is not None:
            delay_text = "timeout" if delay < 0 else str(delay)
            top.addWidget(self._label(delay_text, 13,
                                      self._delay_colour(delay)))
        if selected:
            top.addWidget(IconWidget("check-circle", self.p["primary"], 19))
        layout.addLayout(top)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        type_label = NODE_TYPE_LABELS.get(
            str(proxy.get("type", "")).lower(), str(proxy.get("type", "—")))
        chips.addWidget(self._chip(type_label))
        chips.addWidget(self._chip("UDP"))
        chips.addStretch(1)
        layout.addLayout(chips)
        card.clicked.connect(
            lambda n=name, g=group_name: self._select_node(g, n))
        self.node_card_count += 1
        return card

    def _filtered_nodes(self, nodes: list[dict]) -> list[dict]:
        keyword = ""
        if hasattr(self, "node_search"):
            keyword = self.node_search.text().strip().lower()
        result = [p for p in nodes
                  if not keyword or keyword in str(p["name"]).lower()]
        if self._only_available:
            result = [p for p in result
                      if self.delays.get(str(p["name"]), -1) >= 0]
        if self._sort_by_delay:
            result.sort(key=lambda p: self.delays.get(str(p["name"]), 10 ** 9))
        return result

    def _node_grid(self, nodes: list[dict], group_name: str) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for index, proxy in enumerate(nodes):
            grid.addWidget(self._node_card(proxy, group_name),
                           index // 2, index % 2)
        return grid

    def _refresh_proxy(self) -> None:
        if not hasattr(self, "proxy_container"):
            return
        while self.proxy_container.count():
            item = self.proxy_container.takeAt(0)
            if item.widget():
                _dispose(item.widget())
            elif item.layout():
                self._clear_layout(item.layout())
        self.node_card_count = 0
        if not self.subscription:
            empty = self._label("暂无订阅，先到「订阅」页导入订阅链接。", 14,
                                self.p["muted"])
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.proxy_container.addWidget(empty)
            return
        if self.settings.mode == "direct":
            note = self._label("直连模式：所有流量不经过代理节点。", 14,
                               self.p["muted"])
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.proxy_container.addWidget(note)
            return
        if self.settings.mode == "global":
            nodes = [{"name": "DIRECT", "type": "direct"},
                     {"name": "REJECT", "type": "reject"}]
            nodes += self._filtered_nodes(list(self.subscription.proxies))
            self.proxy_container.addLayout(self._node_grid(nodes, "GLOBAL"))
            return
        for group in self._groups():
            self.proxy_container.addWidget(self._group_card(group))

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                _dispose(item.widget())
            elif item.layout():
                self._clear_layout(item.layout())
        layout.deleteLater()

    def _group_card(self, group: dict) -> QFrame:
        name = str(group["name"])
        expanded = name in self._expanded_groups
        card, layout = self._card()
        layout.setContentsMargins(16, 12, 16, 12)
        head = ClickableFrame()
        _kind(head, "transparent")
        head.setCursor(Qt.CursorShape.PointingHandCursor)
        head_layout = QHBoxLayout(head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.setSpacing(10)
        head_layout.addWidget(IconWidget("check-circle", self.p["success"], 30))
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(self._label(name, 16, bold=True))
        sub = QHBoxLayout()
        sub.setSpacing(8)
        type_label = GROUP_TYPE_LABELS.get(
            str(group.get("type", "select")).lower(),
            str(group.get("type", "Selector")))
        sub.addWidget(self._chip(type_label, primary=True))
        current = (self.settings.selected_node
                   if self.settings.selected_group == name else "")
        if not current:
            members = group.get("proxies") or []
            current = str(members[0]) if members else ""
        sub.addWidget(self._label(current, 13, self.p["muted"]))
        sub.addStretch(1)
        texts.addLayout(sub)
        head_layout.addLayout(texts, 1)
        delay_button = self._icon_button("bolt", f"测试「{name}」延迟")
        delay_button.clicked.connect(
            lambda _c=False, g=name: self._test_group_delays(g))
        head_layout.addWidget(delay_button)
        head_layout.addWidget(IconWidget(
            "chevron-up" if expanded else "chevron-down",
            self.p["text"], 20))
        head.clicked.connect(lambda g=name: self._toggle_group(g))
        layout.addWidget(head)
        if expanded:
            nodes = self._filtered_nodes(self._group_nodes(name))
            if nodes:
                layout.addLayout(self._node_grid(nodes, name))
            else:
                layout.addWidget(self._label("没有符合条件的节点。", 13,
                                             self.p["muted"]))
        return card

    def _toggle_group(self, group_name: str) -> None:
        if group_name in self._expanded_groups:
            self._expanded_groups.discard(group_name)
        else:
            self._expanded_groups.add(group_name)
        self._refresh_proxy()

    def _select_node(self, group: str, node: str) -> None:
        self.settings.selected_group = group
        self.settings.selected_node = node
        self.storage.save_settings(self.settings)
        self.log(f"当前节点：{group} → {node}")
        if self.core.running and group != "GLOBAL":
            self._run_worker(
                FunctionWorker(
                    lambda: self.client().select_proxy(group, node) or True),
                lambda _r: None,
                lambda msg: self.log(f"选节点同步到核心失败：{msg}"))
        self._refresh_proxy()
        self._refresh_home()
        self._refresh_status()

    # ---------------------------------------------------- subscription page
    def _build_subscription_page(self) -> QWidget:
        header, header_row = self._page_header("订阅")
        refresh_all = self._icon_button("refresh", "更新全部订阅")
        refresh_all.clicked.connect(lambda: self._import_subscription(True))
        header_row.addWidget(refresh_all)
        file_button = self._icon_button("file", "从文件导入")
        file_button.clicked.connect(self._import_local_file)
        header_row.addWidget(file_button)
        header_row.addWidget(self._icon_button(
            "flame", "订阅", colour="#FF9500"))

        body, layout = self._body_widget()
        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.subscription_input = QLineEdit()
        _named(self.subscription_input, "subscription_input")
        self.subscription_input.setPlaceholderText("订阅文件链接")
        self.subscription_input.setMinimumHeight(38)
        if self.settings.subscription_url:
            # Masked on screen: the real link (with token) stays in local
            # settings only. _import_subscription maps this back.
            self.subscription_input.setText(
                mask_url(self.settings.subscription_url))
        input_row.addWidget(self.subscription_input, 1)
        paste = self._icon_button("paste", "粘贴剪贴板内容")
        paste.clicked.connect(self._paste_subscription)
        input_row.addWidget(paste)
        self.import_button = QPushButton("导入")
        _named(self.import_button, "subscription_import")
        _set_role(self.import_button, "primary")
        self.import_button.setFixedHeight(38)
        self.import_button.setMinimumWidth(76)
        self.import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_button.clicked.connect(
            lambda: self._import_subscription(False))
        input_row.addWidget(self.import_button)
        new_button = QPushButton("新建")
        _set_role(new_button, "primary")
        new_button.setFixedHeight(38)
        new_button.setMinimumWidth(76)
        new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        new_button.clicked.connect(self._new_profile_menu)
        input_row.addWidget(new_button)
        layout.addLayout(input_row)

        self.sub_container = QVBoxLayout()
        self.sub_container.setSpacing(10)
        layout.addLayout(self.sub_container)
        layout.addStretch(1)
        return self._scroll_page(header, body)

    def _paste_subscription(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            self.subscription_input.setText(clipboard.text().strip())

    def _new_profile_menu(self) -> None:
        menu = QMenu(self)
        menu.addAction("远程订阅（粘贴链接导入）",
                       lambda: self.subscription_input.setFocus())
        menu.addAction("本地文件（Clash YAML）", self._import_local_file)
        menu.exec(self.cursor().pos())

    def _refresh_subscription_page(self) -> None:
        if not hasattr(self, "sub_container"):
            return
        while self.sub_container.count():
            item = self.sub_container.takeAt(0)
            if item.widget():
                _dispose(item.widget())
            elif item.layout():
                self._clear_layout(item.layout())
        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        row = 0
        if self.subscription:
            grid.addWidget(self._subscription_card(), 0, 0)
            row = 1
        merge_card = self._extension_card(
            "全局扩展覆写配置", "Merge",
            "覆写配置会在订阅配置基础上合并（本复刻版暂未启用编辑）")
        script_card = self._extension_card(
            "全局扩展脚本", "Script",
            "扩展脚本可在配置生成时改写内容（本复刻版暂未启用编辑）")
        grid.addWidget(merge_card, row, 0)
        grid.addWidget(script_card, row, 1)
        self.sub_container.addLayout(grid)

    def _extension_card(self, title: str, chip_text: str,
                        hint: str) -> ClickableFrame:
        card = ClickableFrame()
        _kind(card, "ext")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(8)
        shadow.setOffset(0, 1)
        shadow.setColor(QColor(0, 0, 0, 18))
        card.setGraphicsEffect(shadow)
        card.setMinimumHeight(86)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        top.addWidget(self._label(title, 16))
        top.addStretch(1)
        top.addWidget(self._chip(chip_text, primary=True))
        layout.addLayout(top)
        layout.addWidget(IconWidget("file", self.p["muted"], 18))
        layout.addStretch(1)
        card.clicked.connect(lambda h=hint: self.log(h))
        return card

    def _subscription_card(self) -> ClickableFrame:
        info = self.subscription
        assert info is not None
        card = ClickableFrame()
        _named(card, "subscription_card")
        _kind(card, "sub")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(8)
        shadow.setOffset(0, 1)
        shadow.setColor(QColor(0, 0, 0, 18))
        card.setGraphicsEffect(shadow)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(5)
        top = QHBoxLayout()
        top.addWidget(self._label("⠿", 14, self.p["muted"]))
        name = self.settings.subscription_name or "订阅"
        top.addWidget(self._label(name, 15, self.p["primary"], bold=True))
        top.addStretch(1)
        refresh = self._icon_button("refresh", "更新订阅", size=28)
        refresh.clicked.connect(lambda: self._import_subscription(True))
        top.addWidget(refresh)
        layout.addLayout(top)
        mid = QHBoxLayout()
        mid.addWidget(self._label(info.source_url_masked or "本地文件", 12,
                                  self.p["muted"]))
        mid.addStretch(1)
        mid.addWidget(self._label(self._updated_text(), 12, self.p["muted"]))
        layout.addLayout(mid)
        bottom = QHBoxLayout()
        if info.total:
            bottom.addWidget(self._label(
                f"{human_bytes(info.used)} / {human_bytes(info.total)}",
                12, self.p["muted"]))
        else:
            bottom.addWidget(self._label(f"{len(info.proxies)} 个节点", 12,
                                         self.p["muted"]))
        bottom.addStretch(1)
        bottom.addWidget(self._label(info.expire_text, 12, self.p["muted"]))
        layout.addLayout(bottom)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setRange(0, 100)
        bar.setValue(min(100, int(info.used * 100 / info.total))
                     if info.total else 0)
        layout.addWidget(bar)
        card.right_clicked.connect(self._subscription_menu)
        return card

    def _updated_text(self) -> str:
        stamp = self.settings.subscription_updated_at
        if not stamp:
            return ""
        delta = max(0, int(time.time()) - int(stamp))
        if delta < 60:
            return "刚刚"
        if delta < 3600:
            return f"{delta // 60} 分钟前"
        if delta < 86400:
            return f"{delta // 3600} 小时前"
        return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")

    def _subscription_menu(self, global_pos) -> None:
        menu = QMenu(self)
        menu.addAction("更新", lambda: self._import_subscription(True))
        menu.addAction("编辑信息", self._edit_subscription)
        menu.addSeparator()
        menu.addAction("删除", self._delete_subscription)
        menu.exec(global_pos)

    def _edit_subscription(self) -> None:
        name, ok = QInputDialog.getText(
            self, "编辑信息", "订阅名称",
            text=self.settings.subscription_name or "订阅")
        if ok and name.strip():
            self.settings.subscription_name = name.strip()
            self.storage.save_settings(self.settings)
            self._refresh_subscription_page()
            self._refresh_home()

    def _delete_subscription(self) -> None:
        answer = QMessageBox.question(
            self, "删除订阅", "确定删除当前订阅？节点和规则将一并移除。")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.subscription = None
        self.delays.clear()
        self.settings.subscription_url = ""
        self.settings.subscription_name = ""
        self.settings.subscription_updated_at = 0
        self.storage.save_settings(self.settings)
        for path in (self.storage.profile_file,
                     self.storage.profile_meta_file):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        self.subscription_input.clear()
        self._write_runtime_config()
        self.log("订阅已删除。")
        self._refresh_all()

    def _import_local_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Clash YAML 配置", "",
            "YAML 配置 (*.yaml *.yml);;所有文件 (*)")
        if not path:
            return
        try:
            body = Path(path).read_text(encoding="utf-8", errors="replace")
            info = parse_subscription(body)
        except (OSError, SubscriptionError) as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self._apply_subscription(body, info, url="",
                                 name=Path(path).stem)

    # ---------------------------------------------------- connections page
    def _build_connections_page(self) -> QWidget:
        header, header_row = self._page_header("连接")
        self.conn_summary = self._label("", 13, self.p["muted"])
        header_row.addWidget(self.conn_summary)
        refresh = self._icon_button("refresh", "刷新连接")
        refresh.clicked.connect(self._refresh_connections)
        header_row.addWidget(refresh)
        close_all = QPushButton("关闭全部")
        close_all.setCursor(Qt.CursorShape.PointingHandCursor)
        close_all.clicked.connect(self._close_all_connections)
        header_row.addWidget(close_all)

        body, layout = self._body_widget()
        self.conn_table = QTableWidget(0, 6)
        _named(self.conn_table, "connections_table")
        self.conn_table.setHorizontalHeaderLabels(
            ["主机", "规则", "链路", "速度 ↑/↓", "上传", "下载"])
        self.conn_table.verticalHeader().setVisible(False)
        self.conn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.conn_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        header_view = self.conn_table.horizontalHeader()
        for col in range(6):
            header_view.setSectionResizeMode(
                col, QHeaderView.ResizeMode.Stretch if col in (0, 2)
                else QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.conn_table, 1)
        return self._scroll_page(header, body)

    # ---------------------------------------------------------- rules page
    def _build_rules_page(self) -> QWidget:
        header, header_row = self._page_header("规则")
        self.rules_count = self._label("", 13, self.p["muted"])
        header_row.addWidget(self.rules_count)
        self.rules_search = QLineEdit()
        _named(self.rules_search, "rules_search")
        self.rules_search.setPlaceholderText("搜索规则")
        self.rules_search.setFixedWidth(190)
        self.rules_search.textChanged.connect(lambda _t: self._refresh_rules())
        header_row.addWidget(self.rules_search)

        body, layout = self._body_widget()
        self.rules_table = QTableWidget(0, 4)
        _named(self.rules_table, "rules_table")
        self.rules_table.setHorizontalHeaderLabels(["#", "类型", "内容", "策略"])
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header_view = self.rules_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.rules_table, 1)
        return self._scroll_page(header, body)

    def _refresh_rules(self) -> None:
        if not hasattr(self, "rules_table"):
            return
        rules = self.subscription.rules if self.subscription else []
        keyword = self.rules_search.text().strip().lower()
        shown = [(i, r) for i, r in enumerate(rules)
                 if not keyword or keyword in r.lower()]
        self.rules_count.setText(f"共 {len(rules)} 条")
        self.rules_table.setRowCount(len(shown))
        for row, (index, rule) in enumerate(shown):
            rule_type, payload, policy = split_rule(rule)
            for col, value in enumerate(
                    [str(index + 1), rule_type, payload, policy]):
                self.rules_table.setItem(row, col, QTableWidgetItem(value))

    # ----------------------------------------------------------- logs page
    def _build_logs_page(self) -> QWidget:
        header, header_row = self._page_header("日志")
        self.log_level_combo = QComboBox()
        self.log_level_combo.addItems(
            ["Debug", "Info", "Warning", "Error", "Silent"])
        current = self.settings.log_level.capitalize()
        if current in ("Debug", "Info", "Warning", "Error", "Silent"):
            self.log_level_combo.setCurrentText(current)
        self.log_level_combo.currentTextChanged.connect(self._set_log_level)
        header_row.addWidget(self.log_level_combo)
        clear = QPushButton("清空")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self._clear_logs)
        header_row.addWidget(clear)

        body, layout = self._body_widget()
        self.log_view = QPlainTextEdit()
        _named(self.log_view, "log_view")
        self.log_view.setReadOnly(True)
        self.log_view.setPlainText("\n".join(self._log_lines))
        layout.addWidget(self.log_view, 1)
        return self._scroll_page(header, body)

    def _set_log_level(self, text: str) -> None:
        self.settings.log_level = text.lower()
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log(f"日志等级：{text}（重启核心后生效）")

    def _clear_logs(self) -> None:
        self._log_lines.clear()
        self.log_view.clear()

    # ----------------------------------------------------------- test page
    def _build_test_page(self) -> QWidget:
        header, header_row = self._page_header("测试")
        test_all = QPushButton("全部测试")
        _set_role(test_all, "primary")
        test_all.setCursor(Qt.CursorShape.PointingHandCursor)
        test_all.clicked.connect(self._test_all_sites)
        header_row.addWidget(test_all)

        body, layout = self._body_widget()
        note = self._label(
            "点击卡片测试网站连通性；核心运行时走当前节点测延迟，"
            "未运行时为本机 TCP 粗测。", 13, self.p["muted"])
        note.setWordWrap(True)
        layout.addWidget(note)
        self.test_container = QVBoxLayout()
        layout.addLayout(self.test_container)
        layout.addStretch(1)
        self._refresh_test_page()
        return self._scroll_page(header, body)

    def _refresh_test_page(self) -> None:
        if not hasattr(self, "test_container"):
            return
        while self.test_container.count():
            item = self.test_container.takeAt(0)
            if item.widget():
                _dispose(item.widget())
            elif item.layout():
                self._clear_layout(item.layout())
        grid = QGridLayout()
        grid.setSpacing(10)
        for col in range(4):
            grid.setColumnStretch(col, 1)
        for index, (name, host) in enumerate(TEST_SITES):
            card = ClickableFrame()
            _kind(card, "test")
            shadow = QGraphicsDropShadowEffect(card)
            shadow.setBlurRadius(8)
            shadow.setOffset(0, 1)
            shadow.setColor(QColor(0, 0, 0, 18))
            card.setGraphicsEffect(shadow)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 14, 16, 14)
            card_layout.setSpacing(4)
            card_layout.addWidget(self._label(name, 15, bold=True))
            card_layout.addWidget(self._label(host, 12, self.p["muted"]))
            delay = self.test_results.get(name)
            if delay is None:
                text, colour = "点击测试", self.p["muted"]
            elif delay < 0:
                text, colour = "超时", self.p["error"]
            else:
                text, colour = f"{delay} ms", self._delay_colour(delay)
            card_layout.addWidget(self._label(text, 16, colour, bold=True))
            card.clicked.connect(
                lambda n=name, h=host: self._test_site(n, h))
            grid.addWidget(card, index // 4, index % 4)
        self.test_container.addLayout(grid)

    # ------------------------------------------------------- settings page
    def _setting_row(self, layout: QVBoxLayout, label: str, control: QWidget,
                     icon: str | None = None) -> None:
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self._label(label, 14))
        if icon:
            row.addWidget(IconWidget(icon, self.p["muted"], 16))
        row.addStretch(1)
        row.addWidget(control)
        layout.addLayout(row)

    def _switch(self, checked: bool, handler, name: str) -> Switch:
        switch = Switch(self.p, checked)
        _named(switch, name)
        switch.toggled.connect(handler)
        return switch

    def _combo(self, items: list[str], current: str, handler,
               width: int = 150) -> QComboBox:
        combo = QComboBox()
        combo.addItems(items)
        if current in items:
            combo.setCurrentText(current)
        combo.setFixedWidth(width)
        combo.currentTextChanged.connect(handler)
        return combo

    def _build_settings_page(self) -> QWidget:
        header, header_row = self._page_header("设置")
        header_row.addWidget(self._icon_button("help", "帮助"))
        header_row.addWidget(self._icon_button("send", "反馈"))

        body, layout = self._body_widget()
        columns = QHBoxLayout()
        columns.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(10)
        right = QVBoxLayout()
        right.setSpacing(10)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        layout.addLayout(columns)
        layout.addStretch(1)

        # 系统设置
        card, card_layout = self._card()
        card_layout.addWidget(self._label("系统设置", 16, bold=True))
        self.settings_tun_switch = self._switch(
            self.settings.tun_enabled, self._toggle_tun, "settings_tun_switch")
        self._setting_row(card_layout, "虚拟网卡模式",
                          self.settings_tun_switch, icon="gear")
        self.settings_sys_switch = self._switch(
            bool(self.settings.system_proxy_enabled
                 and system_proxy.is_windows()),
            self._toggle_system_proxy, "settings_system_proxy_switch")
        self._setting_row(card_layout, "系统代理",
                          self.settings_sys_switch, icon="gear")
        self._setting_row(
            card_layout, "开机自启",
            self._switch(self.settings.autostart,
                         lambda v: self._save_flag("autostart", v),
                         "settings_autostart_switch"))
        self._setting_row(
            card_layout, "静默启动",
            self._switch(self.settings.silent_start,
                         lambda v: self._save_flag("silent_start", v),
                         "settings_silent_switch"),
            icon="info")
        left.addWidget(card)

        # Clash 设置
        card, card_layout = self._card()
        card_layout.addWidget(self._label("Clash 设置", 16, bold=True))
        self._setting_row(
            card_layout, "局域网连接",
            self._switch(self.settings.allow_lan,
                         lambda v: self._save_flag("allow_lan", v, True),
                         "settings_allow_lan_switch"),
            icon="globe")
        self._setting_row(
            card_layout, "DNS 覆写",
            self._switch(self.settings.dns_override,
                         lambda v: self._save_flag("dns_override", v),
                         "settings_dns_switch"),
            icon="gear")
        self._setting_row(
            card_layout, "IPv6",
            self._switch(self.settings.ipv6,
                         lambda v: self._save_flag("ipv6", v, True),
                         "settings_ipv6_switch"))
        self._setting_row(
            card_layout, "统一延迟",
            self._switch(self.settings.unified_delay,
                         lambda v: self._save_flag("unified_delay", v, True),
                         "settings_unified_delay_switch"),
            icon="info")
        self._setting_row(
            card_layout, "日志等级",
            self._combo(["Debug", "Info", "Warning", "Error", "Silent"],
                        self.settings.log_level.capitalize(),
                        self._set_log_level, width=110),
            icon="info")
        self.mixed_port_spin = QSpinBox()
        _named(self.mixed_port_spin, "settings_mixed_port")
        self.mixed_port_spin.setRange(1, 65535)
        self.mixed_port_spin.setValue(self.settings.mixed_port)
        self.mixed_port_spin.setFixedWidth(110)
        self.mixed_port_spin.valueChanged.connect(self._set_mixed_port)
        self._setting_row(card_layout, "端口设置", self.mixed_port_spin)
        self.core_button = QPushButton("启动核心")
        _named(self.core_button, "settings_core_button")
        self.core_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.core_button.clicked.connect(self._toggle_core)
        self._setting_row(card_layout, "Clash 内核", self.core_button)
        self.core_state_label = self._label("", 12, self.p["muted"])
        self.core_state_label.setWordWrap(True)
        card_layout.addWidget(self.core_state_label)
        left.addWidget(card)
        left.addStretch(1)

        # Verge 基础设置
        card, card_layout = self._card()
        card_layout.addWidget(self._label("Verge 基础设置", 16, bold=True))
        self._setting_row(
            card_layout, "语言设置",
            self._combo(["中文", "English"], self.settings.language,
                        lambda v: self._save_flag("language", v)))
        theme_tabs, self._theme_buttons = self._segmented(
            [("skillmanager", "冬日主题"), ("light", "浅色"), ("dark", "深色")],
            self.settings.theme_mode if self.settings.theme_mode
            in ("skillmanager", "light", "dark") else "light",
            self._set_theme, height=32, font_size=13)
        self._setting_row(card_layout, "主题模式", theme_tabs)
        self._setting_row(
            card_layout, "托盘点击事件",
            self._combo(["显示主窗口", "显示托盘菜单"],
                        self.settings.tray_click,
                        lambda v: self._save_flag("tray_click", v)))
        self._setting_row(
            card_layout, "复制环境变量类型",
            self._combo(["PowerShell", "Bash", "CMD"], self.settings.env_type,
                        lambda v: self._save_flag("env_type", v)))
        self._setting_row(
            card_layout, "启动页面",
            self._combo([label for _i, label in NAV_ITEMS],
                        self.settings.start_page,
                        lambda v: self._save_flag("start_page", v)))
        for label in ("主题设置", "界面设置", "杂项设置", "热键设置"):
            button = QPushButton("›")
            _set_role(button, "plain")
            button.setFixedWidth(36)
            button.clicked.connect(
                lambda _c=False, text=label: self.log(f"{text}：复刻版暂未提供。"))
            self._setting_row(card_layout, label, button)
        right.addWidget(card)

        # Verge 高级设置
        card, card_layout = self._card()
        card_layout.addWidget(self._label("Verge 高级设置", 16, bold=True))
        self.controller_port_spin = QSpinBox()
        self.controller_port_spin.setRange(1, 65535)
        self.controller_port_spin.setValue(self.settings.controller_port)
        self.controller_port_spin.setFixedWidth(110)
        self.controller_port_spin.valueChanged.connect(
            self._set_controller_port)
        self._setting_row(card_layout, "外部控制端口",
                          self.controller_port_spin, icon="info")
        self.controller_secret_input = QLineEdit()
        self.controller_secret_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.controller_secret_input.setText(self.settings.controller_secret)
        self.controller_secret_input.setPlaceholderText("可留空")
        self.controller_secret_input.setFixedWidth(150)
        self.controller_secret_input.editingFinished.connect(
            self._set_controller_secret)
        self._setting_row(card_layout, "外部控制密钥",
                          self.controller_secret_input)
        core_row = QHBoxLayout()
        self.core_path_input = QLineEdit()
        self.core_path_input.setPlaceholderText("自动检测 core/mihomo.exe")
        self.core_path_input.setText(self.settings.core_path)
        self.core_path_input.editingFinished.connect(self._set_core_path)
        core_row.addWidget(self.core_path_input, 1)
        browse = QPushButton("浏览")
        _set_role(browse, "plain")
        browse.clicked.connect(self._browse_core)
        core_row.addWidget(browse)
        card_layout.addWidget(self._label("核心路径", 14))
        card_layout.addLayout(core_row)
        about = QPushButton("›")
        _set_role(about, "plain")
        about.setFixedWidth(36)
        about.clicked.connect(self._show_about)
        self._setting_row(card_layout, "关于", about, icon="info")
        right.addWidget(card)
        right.addStretch(1)
        return self._scroll_page(header, body)

    def _show_about(self) -> None:
        QMessageBox.information(
            self, "关于",
            f"雪缪代理 SnowMiu v{__version__}（Clash Verge 界面复刻版，非官方）\n"
            "PySide6 + Mihomo 核心，界面布局对标 Clash Verge Rev。\n"
            "冬日主题壁纸来自主人自己的 Wangpig777/SkillManager 仓库。")

    def _save_flag(self, field: str, value, rewrite: bool = False) -> None:
        setattr(self.settings, field, value)
        self.storage.save_settings(self.settings)
        if rewrite:
            self._write_runtime_config()
        self.log(f"设置已保存：{field} = {value}"
                 + ("（重启核心后生效）" if rewrite else ""))

    def _set_mixed_port(self, value: int) -> None:
        self.settings.mixed_port = int(value)
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log(f"混合端口：{value}（重启核心后生效）")

    def _set_controller_port(self, value: int) -> None:
        self.settings.controller_port = int(value)
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log(f"外部控制端口：{value}（重启核心后生效）")

    def _set_controller_secret(self) -> None:
        self.settings.controller_secret = \
            self.controller_secret_input.text().strip()
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log("外部控制密钥已保存（重启核心后生效）。")

    def _set_core_path(self) -> None:
        self.settings.core_path = self.core_path_input.text().strip()
        self.storage.save_settings(self.settings)
        self._refresh_status()

    def _browse_core(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 Mihomo 核心", "",
            "可执行文件 (*.exe);;所有文件 (*)")
        if path:
            self.core_path_input.setText(path)
            self._set_core_path()

    def _set_theme(self, mode: str) -> None:
        if mode == self.settings.theme_mode:
            return
        self.settings.theme_mode = mode
        self.storage.save_settings(self.settings)
        page = self._page_index
        self._build_ui()
        self.pages.setCurrentIndex(page)
        self._refresh_all()
        labels = {"skillmanager": "冬日主题（SkillManager）",
                  "light": "浅色", "dark": "深色"}
        self.log(f"主题模式：{labels.get(mode, mode)}")

    # ---------------------------------------------------------------- logic
    def log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {message}"
        self._log_lines.append(line)
        self._log_lines = self._log_lines[-2000:]
        if hasattr(self, "log_view"):
            self.log_view.appendPlainText(line)

    def client(self) -> MihomoClient:
        return MihomoClient(port=self.settings.controller_port,
                            secret=self.settings.controller_secret)

    def _run_worker(self, worker, on_success=None, on_failure=None) -> None:
        self._workers.append(worker)

        def cleanup(*_args):
            if worker in self._workers:
                self._workers.remove(worker)

        if on_success is not None:
            worker.succeeded.connect(on_success)
        worker.failed.connect(on_failure or (lambda msg: self.log(f"操作失败：{msg}")))
        worker.finished.connect(cleanup)
        worker.start()

    def _groups(self) -> list[dict]:
        if not self.subscription:
            return []
        if self.subscription.groups:
            return self.subscription.groups
        return [{"name": DEFAULT_GROUP, "type": "select",
                 "proxies": [p["name"] for p in self.subscription.proxies]}]

    def _group_nodes(self, group_name: str) -> list[dict]:
        if not self.subscription:
            return []
        by_name = {p["name"]: p for p in self.subscription.proxies}
        for group in self._groups():
            if group["name"] == group_name:
                names = group.get("proxies") or []
                nodes = [by_name[n] for n in names if n in by_name]
                return nodes or list(self.subscription.proxies)
        return list(self.subscription.proxies)

    # ------------------------------------------------------------ profile
    def _load_saved_profile(self) -> None:
        text = self.storage.load_profile_text()
        if not text:
            return
        meta = self.storage.load_profile_meta()
        try:
            self.subscription = parse_subscription(text)
        except SubscriptionError as exc:
            self._log_lines.append(f"已保存的订阅解析失败：{exc}")
            return
        self.subscription.upload = int(meta.get("upload") or 0)
        self.subscription.download = int(meta.get("download") or 0)
        self.subscription.total = int(meta.get("total") or 0)
        self.subscription.expire = int(meta.get("expire") or 0)
        self.subscription.source_url_masked = str(
            meta.get("source_url_masked") or "")

    def _maybe_import_builtin_subscription(self) -> None:
        """First start with a personal package: auto-import the seed link.

        data/default-subscription.txt next to the exe (project root in
        dev). Only when no subscription record exists and it was never
        imported before; otherwise a no-op. Failure only logs (masked),
        never blocks startup, and the next start retries.
        """
        url = pending_builtin_subscription(self.storage, self.settings)
        if not url:
            return
        self.log(describe_builtin_subscription(url))
        if hasattr(self, "import_button"):
            self.import_button.setEnabled(False)

        def job():
            body, userinfo = fetch_subscription(url)
            info = parse_subscription(body, userinfo, source_url=url)
            return body, info

        def done(result):
            body, info = result
            self.settings.builtin_subscription_imported = True
            self._apply_subscription(body, info, url=url)
            if hasattr(self, "subscription_input"):
                self.subscription_input.setText(mask_url(url))

        def failed(message: str):
            self.log(f"内置订阅自动导入失败：{message}"
                     "（下次启动会重试，也可在订阅页手动导入）")

        worker = FunctionWorker(job)
        worker.finished.connect(
            lambda: hasattr(self, "import_button")
            and self.import_button.setEnabled(True))
        self._run_worker(worker, done, failed)

    def _import_subscription(self, refresh: bool) -> None:
        url = ""
        if hasattr(self, "subscription_input"):
            url = self.subscription_input.text().strip()
        if url and "***" in url:
            # Input shows the masked saved link; use the real one locally.
            url = self.settings.subscription_url
        if refresh and not url:
            url = self.settings.subscription_url
        if not url:
            QMessageBox.information(self, "订阅", "先粘贴订阅链接。")
            return
        if hasattr(self, "import_button"):
            self.import_button.setEnabled(False)
        self.log(f"正在拉取订阅：{mask_url(url)}")

        def job():
            body, userinfo = fetch_subscription(url)
            info = parse_subscription(body, userinfo, source_url=url)
            return body, info

        def done(result):
            body, info = result
            self._apply_subscription(body, info, url=url)
            if hasattr(self, "subscription_input"):
                self.subscription_input.setText(mask_url(url))

        def failed(message: str):
            self.log(f"订阅导入失败：{message}")
            QMessageBox.warning(self, "订阅导入失败", message)

        worker = FunctionWorker(job)
        worker.finished.connect(
            lambda: hasattr(self, "import_button")
            and self.import_button.setEnabled(True))
        self._run_worker(worker, done, failed)

    def _apply_subscription(self, body: str, info: SubscriptionInfo,
                            url: str, name: str = "") -> None:
        self.subscription = info
        self.delays.clear()
        if url:
            self.settings.subscription_url = url
        if name:
            self.settings.subscription_name = name
        elif not self.settings.subscription_name:
            self.settings.subscription_name = "订阅"
        self.settings.subscription_updated_at = int(time.time())
        self.storage.save_settings(self.settings)
        self.storage.save_profile(body, {
            "upload": info.upload, "download": info.download,
            "total": info.total, "expire": info.expire,
            "source_url_masked": info.source_url_masked,
            "node_count": len(info.proxies),
        })
        if self._groups():
            first = self._groups()[0]
            self._expanded_groups = {str(first["name"])}
            if not self.settings.selected_node:
                self.settings.selected_group = str(first["name"])
                members = first.get("proxies") or []
                node_names = {p["name"] for p in info.proxies}
                for member in members:
                    if member in node_names:
                        self.settings.selected_node = str(member)
                        break
                self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log(f"订阅导入成功：{len(info.proxies)} 个节点，"
                 f"{len(info.groups)} 个分组，{len(info.rules)} 条规则。")
        if self.core.running:
            self._reload_core_config()
        else:
            self._start_core(auto=True)
        self._refresh_all()

    def _write_runtime_config(self) -> Path:
        sub_config = self.subscription.config if self.subscription else None
        config = build_runtime_config(sub_config, self.settings)
        self.storage.runtime_config.write_text(dump_config(config),
                                               encoding="utf-8")
        return self.storage.runtime_config

    def _reload_core_config(self) -> None:
        path = str(self.storage.runtime_config)

        def job():
            self.client().reload_config(path)
            return True

        self._run_worker(FunctionWorker(job),
                         lambda _r: self.log("核心已重载新配置。"),
                         lambda msg: self.log(
                             f"核心重载配置失败：{msg}（可重启核心生效）"))

    # ---------------------------------------------------------------- core
    def _core_path(self) -> Path | None:
        return find_core(self.settings.core_path,
                         extra_dirs=[self.storage.data_dir / "core"])

    def _toggle_core(self) -> None:
        if self.core.running:
            self._stop_core()
        else:
            self._start_core()

    def _auto_start_core(self) -> None:
        if self.core.running:
            return
        if self._core_path() is None:
            return  # banner already explains the missing core
        self._start_core(auto=True)

    def _start_core(self, auto: bool = False) -> bool:
        core_path = self._core_path()
        if core_path is None:
            self._core_error = ("未找到 Mihomo 核心文件（core/mihomo.exe），"
                                "内核无法启动。")
            if not auto:
                QMessageBox.warning(
                    self, "找不到核心",
                    "没有找到 Mihomo 核心。请从官方仓库 MetaCubeX/mihomo 下载 "
                    "Windows 构建，改名为 mihomo.exe 放到应用目录的 core/ "
                    "文件夹，或在「设置」里指定核心路径。\n"
                    "在此之前，订阅导入和节点浏览仍可正常使用。")
            self.log("启动核心失败：未找到核心文件（core/mihomo.exe）。")
            self._refresh_status()
            return False
        for port, label in ((self.settings.mixed_port, "混合端口"),
                            (self.settings.controller_port, "控制端口")):
            if port_in_use(port):
                self._core_error = (
                    f"{label} {port} 被占用（多半是 Clash Verge 还开着），"
                    "内核无法启动。请先退出 Clash Verge，或在设置里换一个"
                    "端口，再点「启动核心」。")
                self.log(f"启动核心失败：{self._core_error}")
                if not auto:
                    QMessageBox.warning(self, "端口被占用", self._core_error)
                self._refresh_status()
                return False
        config_file = self._write_runtime_config()
        try:
            process = self.core.start(core_path, self.storage.runtime_dir,
                                      config_file)
        except OSError as exc:
            self._core_error = f"核心启动失败：{exc}"
            if not auto:
                QMessageBox.warning(self, "启动核心失败", str(exc))
            self.log(f"启动核心失败：{exc}")
            self._refresh_status()
            return False
        self._core_error = ""
        self._core_log_tail = []
        self.log(f"核心已启动：{core_path.name}，混合端口 "
                 f"{self.settings.mixed_port}。")
        self._log_reader = CoreLogReader(process, parent=self)
        self._log_reader.line_received.connect(self._on_core_line)
        self._log_reader.process_exited.connect(self._on_core_exited)
        self._log_reader.start()
        self._refresh_status()
        QTimer.singleShot(800, self._apply_state_to_core)
        return True

    def _on_core_line(self, line: str) -> None:
        self._core_log_tail = (self._core_log_tail + [line])[-30:]
        self.log(f"[core] {line}")

    def _stop_core(self) -> None:
        self.core.stop()
        self.log("核心已停止。")
        self._refresh_status()

    def _on_core_exited(self, code: int) -> None:
        self._core_error = diagnose_core_exit(
            self._core_log_tail, code, self.settings.mixed_port,
            self.settings.controller_port)
        self.log(f"核心进程已退出：{self._core_error}")
        # Never leave system proxy pointing at a dead core (whole PC offline).
        if self.settings.system_proxy_enabled:
            ok, message = system_proxy.disable(
                self.settings.previous_system_proxy)
            if ok:
                self.settings.system_proxy_enabled = False
                self.settings.previous_system_proxy = {}
                self.storage.save_settings(self.settings)
            self.log("内核已停止，已自动关闭系统代理恢复直连上网。")
            self._sync_switches()
        self._refresh_status()

    def _apply_state_to_core(self) -> None:
        if not self.core.running:
            return
        mode, group, node = (self.settings.mode,
                             self.settings.selected_group,
                             self.settings.selected_node)

        def job():
            client = self.client()
            version = client.version()
            client.set_mode(mode)
            if group and node and group != "GLOBAL":
                try:
                    client.select_proxy(group, node)
                except ControllerError:
                    pass
            return version

        self._run_worker(
            FunctionWorker(job),
            lambda v: self.log(f"核心接口已连接：{v.get('version', 'mihomo')}"),
            lambda msg: self.log(f"核心接口暂不可用：{msg}"))

    # ------------------------------------------------------- mode / proxy
    def _set_mode(self, mode: str) -> None:
        self.settings.mode = mode
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        self.log(f"代理模式切换为：{dict(MODE_LABELS)[mode]}")
        if hasattr(self, "_home_mode_buttons"):
            self._sync_segmented(self._home_mode_buttons, mode)
            self.mode_hint.setText(MODE_HINTS[mode])
        if hasattr(self, "_proxy_mode_buttons"):
            self._sync_segmented(self._proxy_mode_buttons, mode)
        if hasattr(self, "_sidebar_mode_buttons"):
            self._sync_segmented(self._sidebar_mode_buttons, mode)
        if self.core.running:
            self._run_worker(
                FunctionWorker(lambda: self.client().set_mode(mode) or True),
                lambda _r: None,
                lambda msg: self.log(f"模式同步到核心失败：{msg}"))
        self._refresh_proxy()
        self._refresh_status()

    def _toggle_system_proxy(self, checked: bool) -> None:
        if checked and not self.core.running:
            # Enabling system proxy with a dead core cuts the whole PC off.
            if not self._start_core(auto=True):
                QMessageBox.warning(
                    self, "内核未运行",
                    "内核还没跑起来，系统代理先不开，不然全网都会断。\n"
                    + (self._core_error or "请先启动核心。"))
                self._sync_switches()
                self._refresh_status()
                return
            QTimer.singleShot(1500, self._verify_core_or_disable_proxy)
        if checked:
            ok, message, previous = system_proxy.enable(
                self.settings.mixed_port)
            if ok:
                self.settings.previous_system_proxy = previous
                self.settings.system_proxy_enabled = True
                self.storage.save_settings(self.settings)
            else:
                QMessageBox.information(self, "系统代理", message)
            self.log(message)
        else:
            ok, message = system_proxy.disable(
                self.settings.previous_system_proxy)
            if ok:
                self.settings.system_proxy_enabled = False
                self.settings.previous_system_proxy = {}
                self.storage.save_settings(self.settings)
            self.log(message)
        self._sync_switches()
        self._refresh_net_card()
        self._refresh_status()

    def _verify_core_or_disable_proxy(self) -> None:
        if self.core.running or not self.settings.system_proxy_enabled:
            return
        ok, _message = system_proxy.disable(
            self.settings.previous_system_proxy)
        if ok:
            self.settings.system_proxy_enabled = False
            self.settings.previous_system_proxy = {}
            self.storage.save_settings(self.settings)
        self.log("内核启动后随即退出，已自动关闭系统代理恢复直连。"
                 + (self._core_error or ""))
        self._sync_switches()
        self._refresh_net_card()
        self._refresh_status()

    def _toggle_tun(self, checked: bool) -> None:
        self.settings.tun_enabled = bool(checked)
        self.storage.save_settings(self.settings)
        self._write_runtime_config()
        if checked:
            self.log("虚拟网卡模式已写入配置（tun.enable=true）。"
                     "真正接管流量需要以管理员身份运行核心或安装服务模式，"
                     "并重启核心生效；未满足条件时不会生效。")
            QMessageBox.information(
                self, "虚拟网卡模式",
                "已写入配置 tun.enable=true。\n"
                "真正接管系统流量需要以管理员身份运行核心（或安装服务模式），"
                "并重启核心后生效；条件不满足时开关不会真正生效。")
        else:
            self.log("虚拟网卡模式已关闭（tun.enable=false，重启核心生效）。")
        if self.core.running:
            self._reload_core_config()
        self._sync_switches()
        self._refresh_net_card()

    def _sync_switches(self) -> None:
        sys_on = bool(self.settings.system_proxy_enabled
                      and system_proxy.is_windows())
        for attr, value in (("settings_sys_switch", sys_on),
                            ("sidebar_sys_switch", sys_on),
                            ("settings_tun_switch",
                             bool(self.settings.tun_enabled))):
            switch = getattr(self, attr, None)
            if switch is not None:
                switch.blockSignals(True)
                switch.setChecked(value)
                switch.blockSignals(False)

    # -------------------------------------------------------------- delays
    def _measure_node(self, proxy: dict) -> int:
        if self.core.running:
            return self.client().proxy_delay(str(proxy["name"]))
        host = str(proxy.get("server", ""))
        port = int(proxy.get("port") or 0)
        started = time.perf_counter()
        with socket.create_connection((host, port), timeout=4):
            return int((time.perf_counter() - started) * 1000)

    def _test_all_delays(self) -> None:
        if not self.subscription:
            QMessageBox.information(self, "测速", "还没有节点，先导入订阅。")
            return
        self._run_delay_worker(list(self.subscription.proxies))

    def _test_group_delays(self, group_name: str) -> None:
        nodes = self._group_nodes(group_name)
        if nodes:
            self._run_delay_worker(nodes)

    def _run_delay_worker(self, nodes: list[dict]) -> None:
        by_name = {str(p["name"]): p for p in nodes}
        self.log(f"开始测速 {len(nodes)} 个节点"
                 f"（{'核心延迟' if self.core.running else 'TCP 粗测'}）…")
        worker = DelayWorker(
            lambda name: self._measure_node(by_name[name]),
            list(by_name), parent=self)
        worker.progress.connect(self._on_delay_progress)
        worker.finished_all.connect(self._on_delay_done)
        self._workers.append(worker)
        worker.finished.connect(
            lambda: self._workers.remove(worker)
            if worker in self._workers else None)
        worker.start()

    def _on_delay_progress(self, node: str, delay: int) -> None:
        self.delays[node] = delay
        self._refresh_proxy()
        self._refresh_status()

    def _on_delay_done(self, results: dict) -> None:
        ok = [d for d in results.values() if d >= 0]
        self.log(f"测速完成：{len(ok)}/{len(results)} 个节点可达"
                 + (f"，最快 {min(ok)} ms。" if ok else "。"))
        self._refresh_home()

    # ------------------------------------------------------------ test page
    def _measure_site(self, host: str) -> int:
        if self.core.running and self.settings.selected_node:
            return self.client().proxy_delay(
                self.settings.selected_node,
                test_url=f"https://{host}/")
        started = time.perf_counter()
        with socket.create_connection((host, 443), timeout=5):
            return int((time.perf_counter() - started) * 1000)

    def _test_site(self, name: str, host: str) -> None:
        def job():
            try:
                return self._measure_site(host)
            except Exception:
                return -1

        def done(delay):
            self.test_results[name] = int(delay)
            self._refresh_test_page()
            self._refresh_home_test()

        self._run_worker(FunctionWorker(job), done,
                         lambda msg: self.log(f"测试 {name} 失败：{msg}"))

    def _test_all_sites(self) -> None:
        for name, host in TEST_SITES:
            self._test_site(name, host)

    def _refresh_home_test(self) -> None:
        if not hasattr(self, "home_test_label"):
            return
        if not self.test_results:
            return
        parts = []
        for name, _host in TEST_SITES[:4]:
            delay = self.test_results.get(name)
            if delay is not None:
                parts.append(f"{name} {'超时' if delay < 0 else str(delay) + ' ms'}")
        if parts:
            self.home_test_label.setText(" · ".join(parts))

    # ---------------------------------------------------------- connections
    def _refresh_connections(self) -> None:
        if not hasattr(self, "conn_table"):
            return
        if not self.core.running:
            self._conn_count = 0
            self.conn_summary.setText("核心未运行时无连接数据")
            self.conn_table.setRowCount(0)
            return
        self._run_worker(FunctionWorker(lambda: self.client().get_connections()),
                         self._show_connections,
                         lambda msg: self.log(f"读取连接失败：{msg}"))

    def _show_connections(self, data: dict) -> None:
        connections = data.get("connections") or []
        self._conn_count = len(connections)
        if hasattr(self, "sidebar_conn"):
            self.sidebar_conn._value.setText(  # type: ignore[attr-defined]
                str(len(connections)))
        self.conn_summary.setText(
            f"活动连接 {len(connections)} 个 · 累计上传 "
            f"{human_bytes(data.get('uploadTotal', 0))} · 累计下载 "
            f"{human_bytes(data.get('downloadTotal', 0))}")
        self._update_traffic_stats(int(data.get("uploadTotal") or 0),
                                   int(data.get("downloadTotal") or 0))
        now = time.monotonic()
        self.conn_table.setRowCount(len(connections))
        for row, conn in enumerate(connections):
            metadata = conn.get("metadata") or {}
            target = metadata.get("host") or metadata.get("destinationIP") or "—"
            if metadata.get("destinationPort"):
                target = f"{target}:{metadata['destinationPort']}"
            chains = " → ".join(reversed(conn.get("chains") or [])) or "—"
            upload = int(conn.get("upload") or 0)
            download = int(conn.get("download") or 0)
            conn_id = str(conn.get("id") or row)
            prev = self._conn_prev.get(conn_id)
            if prev and now > prev[2]:
                span = now - prev[2]
                speed = (f"{human_bytes(max(0, upload - prev[0]) / span)}/s ↑ "
                         f"{human_bytes(max(0, download - prev[1]) / span)}/s ↓")
            else:
                speed = "—"
            self._conn_prev[conn_id] = (upload, download, now)
            values = [target, str(conn.get("rule") or "—"), chains, speed,
                      human_bytes(upload), human_bytes(download)]
            for col, value in enumerate(values):
                self.conn_table.setItem(row, col, QTableWidgetItem(value))

    def _close_all_connections(self) -> None:
        if not self.core.running:
            self.log("核心未运行，无连接可关闭。")
            return
        self._run_worker(
            FunctionWorker(lambda: self.client().close_all_connections() or True),
            lambda _r: (self.log("已关闭全部连接。"),
                        self._refresh_connections()),
            lambda msg: self.log(f"关闭连接失败：{msg}"))

    def _update_traffic_stats(self, upload_total: int,
                              download_total: int) -> None:
        now = time.monotonic()
        prev_up, prev_down = self._traffic_totals
        up_rate = down_rate = 0.0
        if self._traffic_at and now > self._traffic_at:
            span = now - self._traffic_at
            up_rate = max(0, upload_total - prev_up) / span
            down_rate = max(0, download_total - prev_down) / span
        self._traffic_totals = (upload_total, download_total)
        self._traffic_at = now
        self._up_history = (self._up_history + [up_rate])[-40:]
        self._down_history = (self._down_history + [down_rate])[-40:]
        self._refresh_traffic_widgets(up_rate, down_rate)

    def _refresh_traffic_widgets(self, up_rate: float = 0.0,
                                 down_rate: float = 0.0) -> None:
        if hasattr(self, "traffic_chart"):
            self.traffic_chart.set_data(self._up_history, self._down_history)
        if hasattr(self, "sidebar_chart"):
            self.sidebar_chart.set_data(self._up_history, self._down_history)
            for stat, rate in ((self.sidebar_up, up_rate),
                               (self.sidebar_down, down_rate)):
                number, _, unit = human_bytes(rate).partition(" ")
                stat._value.setText(number)  # type: ignore[attr-defined]
                stat._unit.setText(f"{unit}/s")  # type: ignore[attr-defined]

    def _poll_core(self) -> None:
        self._refresh_status()
        self._refresh_memory()
        if self.core.running and self._page_index in (0, 3):
            self._run_worker(
                FunctionWorker(lambda: self.client().get_connections()),
                self._show_connections, lambda _msg: None)

    def _refresh_memory(self) -> None:
        if not hasattr(self, "sidebar_mem"):
            return
        rss_mb = None
        try:
            with open("/proc/self/status", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("VmRSS:"):
                        rss_mb = int(line.split()[1]) / 1024
                        break
        except OSError:
            pass
        if rss_mb is None:
            try:
                import ctypes
                import ctypes.wintypes as wt

                class _Counters(ctypes.Structure):
                    _fields_ = [("cb", wt.DWORD),
                                ("PageFaultCount", wt.DWORD),
                                ("PeakWorkingSetSize", ctypes.c_size_t),
                                ("WorkingSetSize", ctypes.c_size_t),
                                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                                ("PagefileUsage", ctypes.c_size_t),
                                ("PeakPagefileUsage", ctypes.c_size_t)]

                counters = _Counters()
                counters.cb = ctypes.sizeof(counters)
                handle = ctypes.windll.kernel32.GetCurrentProcess()
                if ctypes.windll.psapi.GetProcessMemoryInfo(
                        handle, ctypes.byref(counters), counters.cb):
                    rss_mb = counters.WorkingSetSize / 1024 / 1024
            except Exception:
                rss_mb = None
        self.sidebar_mem._value.setText(  # type: ignore[attr-defined]
            f"{rss_mb:.1f}" if rss_mb else "—")

    # -------------------------------------------------------------- refresh
    def _clear_box(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                _dispose(item.widget())
            elif item.layout():
                self._clear_layout(item.layout())

    def _refresh_home(self) -> None:
        if not hasattr(self, "home_sub_body"):
            return
        self._clear_box(self.home_sub_body)
        self._clear_box(self.home_node_body)
        info = self.subscription
        if info is None:
            import_area = ClickableFrame()
            _kind(import_area, "transparent")
            import_area.setCursor(Qt.CursorShape.PointingHandCursor)
            area_layout = QVBoxLayout(import_area)
            area_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            area_layout.addWidget(
                IconWidget("cloud-upload", self.p["primary"], 54),
                alignment=Qt.AlignmentFlag.AlignCenter)
            title = self._label("导入订阅", 17)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            area_layout.addWidget(title)
            hint = self._label("点击导入订阅", 13, self.p["muted"])
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            area_layout.addWidget(hint)
            import_area.clicked.connect(lambda: self._goto(2))
            self.home_sub_body.addWidget(import_area, 1)
            self.home_info_label.setText("暂无订阅")
        else:
            name = self.settings.subscription_name or "订阅"
            self.home_sub_body.addWidget(
                self._label(name, 16, self.p["primary"], bold=True))
            if info.total:
                percent = min(100, int(info.used * 100 / info.total))
                self.home_sub_body.addWidget(self._label(
                    f"已用 {human_bytes(info.used)} / "
                    f"{human_bytes(info.total)}（{percent}%）",
                    13, self.p["muted"]))
                bar = QProgressBar()
                bar.setTextVisible(False)
                bar.setRange(0, 100)
                bar.setValue(percent)
                self.home_sub_body.addWidget(bar)
            self.home_sub_body.addWidget(self._label(
                f"{len(info.proxies)} 个节点 · {len(info.groups)} 个分组 · "
                f"到期 {info.expire_text}", 13, self.p["muted"]))
            self.home_sub_body.addStretch(1)
            types: dict[str, int] = {}
            for proxy in info.proxies:
                key = str(proxy.get("type", "?"))
                types[key] = types.get(key, 0) + 1
            type_text = "、".join(f"{k} {v}" for k, v in sorted(types.items()))
            self.home_info_label.setText(
                f"节点 {len(info.proxies)} 个（{type_text}）\n"
                f"规则 {len(info.rules)} 条 · 到期 {info.expire_text}"
                + (f"\n来源：{info.source_url_masked}"
                   if info.source_url_masked else ""))
        node = self.settings.selected_node
        if not node:
            empty = self._label("暂无激活的代理节点", 14, self.p["muted"])
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.home_node_body.addWidget(empty, 1)
        else:
            self.home_node_body.addWidget(self._label(node, 17, bold=True))
            delay = self.delays.get(node)
            delay_text = ("延迟 —" if delay is None else
                          "延迟 timeout" if delay < 0 else f"延迟 {delay} ms")
            self.home_node_body.addWidget(self._label(
                f"{self.settings.selected_group} · {delay_text} · "
                f"{dict(MODE_LABELS).get(self.settings.mode, '')}模式",
                13, self.p["muted"]))
            self.home_node_body.addStretch(1)
        self._refresh_net_card()
        self._refresh_home_test()

    def _refresh_all(self) -> None:
        if self.subscription and not self._expanded_groups:
            groups = self._groups()
            if groups:
                self._expanded_groups = {str(groups[0]["name"])}
        self._refresh_home()
        self._refresh_proxy()
        self._refresh_subscription_page()
        self._refresh_rules()
        self._refresh_test_page()
        self._refresh_status()
        self._refresh_traffic_widgets()
        self._refresh_memory()
        self._sync_switches()

    def _refresh_status(self) -> None:
        running = self.core.running
        core_path = self._core_path()
        if hasattr(self, "core_banner"):
            danger = bool(self.settings.system_proxy_enabled
                          and not running)
            self.core_banner.setVisible(
                core_path is None or bool(self._core_error) or danger)
            if danger:
                self.core_banner_text.setText(
                    "警告：系统代理开着但内核未运行，网页软件会打不开。"
                    "请启动核心，或先关闭系统代理恢复上网。"
                    + (f"原因：{self._core_error}" if self._core_error else ""))
            elif self._core_error and not running:
                self.core_banner_text.setText(
                    f"内核未运行：{self._core_error}")
            elif core_path is None:
                self.core_banner_text.setText(
                    "未找到 Mihomo 核心：从官方仓库 MetaCubeX/mihomo 下载 "
                    "Windows 构建，改名为 mihomo.exe 放进应用目录 core/ "
                    "文件夹后，在「设置 → Clash 内核」启动。订阅导入、"
                    "节点浏览不受影响。")
        if hasattr(self, "sidebar_core_label"):
            self.sidebar_core_label.setText(
                "内核运行中" if running else
                "内核启动失败" if self._core_error else "内核未运行")
            dot_colour = "#2EAF5E" if running else self.p["muted"]
            self.sidebar_core_dot.setStyleSheet(
                f"QLabel {{ font-size: 9px; color: {dot_colour}; "
                "background-color: transparent; border: none; }")
            node = self.settings.selected_node
            if node:
                shown = node if len(node) <= 15 else node[:15] + "…"
                self.sidebar_node_label.setText(shown)
                protocol = ""
                if self.subscription:
                    for proxy in self.subscription.proxies:
                        if str(proxy.get("name")) == node:
                            protocol = NODE_TYPE_LABELS.get(
                                str(proxy.get("type", "")).lower(),
                                str(proxy.get("type", "")))
                            break
                parts = [part for part in
                         (self.settings.selected_group, protocol) if part]
                self.sidebar_node_sub.setText(
                    " · ".join(parts) if parts else "当前节点")
                delay = self.delays.get(node)
                self.sidebar_delay_badge.setText(
                    "—" if delay is None else
                    "超时" if delay < 0 else f"{delay} ms")
                self._style_delay_badge(delay)
            else:
                self.sidebar_node_label.setText("未选择节点")
                self.sidebar_node_sub.setText("导入订阅后显示当前节点")
                self.sidebar_delay_badge.setText("—")
                self._style_delay_badge(None)
            if hasattr(self, "sidebar_conn") and not running:
                self.sidebar_conn._value.setText("—")  # type: ignore[attr-defined]
            if hasattr(self, "sidebar_footer"):
                self.sidebar_footer.setText(
                    f"SnowMiu v{__version__} · 混合端口 "
                    f"{self.settings.mixed_port}")
        if hasattr(self, "core_button"):
            self.core_button.setText("停止核心" if running else "启动核心")
            self.core_state_label.setText(
                f"核心：{'运行中' if running else '未运行'} · "
                f"混合端口 {self.settings.mixed_port} · "
                f"{dict(MODE_LABELS).get(self.settings.mode, '')}模式"
                + (f"\n{core_path}" if core_path else "\n未找到核心文件"))

    # ----------------------------------------------------------------- misc
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        if self.settings.system_proxy_enabled:
            ok, message = system_proxy.disable(
                self.settings.previous_system_proxy)
            if ok:
                self.settings.system_proxy_enabled = False
                self.settings.previous_system_proxy = {}
                self.storage.save_settings(self.settings)
            self.log(message)
        self.core.stop()
        super().closeEvent(event)
