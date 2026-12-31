"""Application entry point for Simple UI."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from simple_ui.ui.main_window import MainWindow
from simple_ui.ui.theme import apply_dark_theme


def _asset_path(rel_path: str) -> Path:
    """Locate bundled asset in both source and PyInstaller frozen builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "simple_ui" / rel_path
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent / rel_path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(argv)
    app.setApplicationName("Simple UI")
    app.setOrganizationName("SimpleUI")
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName("simple-ui")

    icon_path = _asset_path("assets/simple-ui.png")
    app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    apply_dark_theme(app)

    window = MainWindow()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    if len(argv) > 1:
        window.open_project_path(argv[1])
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
