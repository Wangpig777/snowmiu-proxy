"""Application entry point."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from . import APP_NAME, __version__, theme
from .icons import draw_icon
from .main_window import MainWindow


def _make_icon() -> QIcon:
    """Window icon: bundled snowmiu-icon.png, drawn fallback if missing."""
    candidates = []
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        candidates.append(meipass / "clash_clone" / "assets" / "snowmiu-icon.png")
    candidates.append(Path(__file__).resolve().parent / "assets" / "snowmiu-icon.png")
    for candidate in candidates:
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_icon(painter, "cat", QRectF(4, 4, 56, 56), "#000000")
    painter.end()
    return QIcon(pixmap)


def main(argv: list[str] | None = None) -> int:
    # Frozen builds: make sure the bundled Qt platform plugin is findable
    # even if the default search path misses it (the classic
    # "could not load the Qt platform plugin windows" failure).
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        for candidate in (meipass / "PySide6" / "plugins", meipass / "plugins"):
            if candidate.is_dir():
                QCoreApplication.addLibraryPath(str(candidate))
                os.environ.setdefault("QT_PLUGIN_PATH", str(candidate))

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("SnowMiu")
    # MainWindow applies the saved theme stylesheet itself.
    app.setWindowIcon(_make_icon())
    font = QFont("Microsoft YaHei UI", 10)
    app.setFont(font)

    window = MainWindow()
    window.setWindowIcon(_make_icon())
    window.show()
    # CI smoke mode: SNOWMIU_SMOKE=1 launches the real exe, shows the main
    # window briefly, prints a marker and exits 0. Guards against frozen
    # entry-point/import crashes shipping again.
    if os.environ.get("SNOWMIU_SMOKE") == "1":
        def _smoke_done() -> None:
            print("SNOWMIU_SMOKE_OK", flush=True)
            app.quit()
        QTimer.singleShot(800, _smoke_done)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
