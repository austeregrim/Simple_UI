"""Clean dark studio Qt stylesheet and palette for Simple UI."""

from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication

DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #181A1F;
    color: #E2E8F0;
}
QWidget {
    color: #E2E8F0;
    font-family: "Sans Serif", "DejaVu Sans", sans-serif;
    font-size: 9pt;
}
QMenuBar {
    background-color: #14161B;
    border-bottom: 1px solid #2A2F3A;
    padding: 2px;
}
QMenuBar::item {
    padding: 4px 8px;
    border-radius: 3px;
}
QMenuBar::item:selected {
    background-color: #2E3440;
}
QMenu {
    background-color: #1F232B;
    border: 1px solid #333A48;
    padding: 4px;
}
QMenu::item {
    padding: 5px 18px 5px 12px;
    border-radius: 3px;
}
QMenu::item:selected {
    background-color: #3B82F6;
    color: #FFFFFF;
}
QToolBar {
    background-color: #1C1F26;
    border-bottom: 1px solid #2C313D;
    spacing: 6px;
    padding: 4px 6px;
}
QToolButton {
    background-color: #252932;
    border: 1px solid #343A47;
    border-radius: 4px;
    padding: 4px 8px;
    color: #E2E8F0;
}
QToolButton:hover {
    background-color: #2F3542;
    border-color: #4B5565;
}
QToolButton:checked {
    background-color: #1D4ED8;
    border-color: #60A5FA;
    color: #FFFFFF;
}
QDockWidget {
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
    font-weight: bold;
    color: #CBD5E1;
}
QDockWidget::title {
    background-color: #20242C;
    padding: 5px 8px;
    border-bottom: 1px solid #2E333E;
    text-align: left;
}
QTabWidget::pane {
    border: 1px solid #2E333E;
    background-color: #1E2128;
}
QTabBar::tab {
    background-color: #181B21;
    border: 1px solid #2C313D;
    padding: 5px 10px;
    margin-right: 1px;
    color: #94A3B8;
}
QTabBar::tab:selected {
    background-color: #252933;
    color: #F8FAFC;
    border-bottom-color: #3B82F6;
}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #15181E;
    border: 1px solid #323846;
    border-radius: 3px;
    padding: 2px 5px;
    color: #F1F5F9;
    selection-background-color: #3B82F6;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border-color: #3B82F6;
}
QComboBox::drop-down {
    border: none;
    background-color: #20242C;
    width: 18px;
}
QComboBox QAbstractItemView {
    background-color: #1B1E25;
    color: #F1F5F9;
    border: 1px solid #3B4252;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
    outline: none;
}
QComboBox QAbstractItemView::item {
    padding: 4px 8px;
    background-color: #1B1E25;
    color: #F1F5F9;
}
QComboBox QAbstractItemView::item:selected,
QComboBox QAbstractItemView::item:hover {
    background-color: #2563EB;
    color: #FFFFFF;
}
QToolTip {
    background-color: #1F232B;
    color: #F1F5F9;
    border: 1px solid #3B4252;
}
QPushButton {
    background-color: #282D38;
    border: 1px solid #3B4252;
    border-radius: 4px;
    padding: 5px 10px;
    color: #E2E8F0;
}
QPushButton:hover {
    background-color: #323946;
    border-color: #525C70;
}
QPushButton:pressed {
    background-color: #1E2430;
}
QPushButton#primaryBtn {
    background-color: #2563EB;
    border-color: #3B82F6;
    color: #FFFFFF;
    font-weight: bold;
}
QPushButton#primaryBtn:hover {
    background-color: #3B82F6;
}
QListWidget, QTreeWidget {
    background-color: #1B1E25;
    border: 1px solid #2C313D;
    outline: none;
}
QListWidget::item {
    padding: 5px 8px;
    border-radius: 3px;
    margin: 1px 2px;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background-color: #1E3A5F;
    color: #FFFFFF;
}
QListWidget::item:hover, QTreeWidget::item:hover {
    background-color: #252A35;
}
QHeaderView::section {
    background-color: #20242C;
    color: #94A3B8;
    padding: 4px 6px;
    border: none;
    border-bottom: 1px solid #2E333E;
}
QGroupBox {
    border: 1px solid #2E333E;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    color: #94A3B8;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 4px;
    left: 8px;
}
QScrollArea {
    border: none;
    background-color: #1B1E25;
}
QScrollArea > QWidget > QWidget {
    background-color: #1B1E25;
}
QToolButton#paletteBtn {
    padding: 0px;
    margin: 0px;
    border-radius: 4px;
    background-color: #20242D;
    border: 1px solid #2D3340;
}
QToolButton#paletteBtn:hover {
    background-color: #2A303C;
    border-color: #475569;
}
QToolButton#paletteBtn:checked {
    background-color: #1D4ED8;
    border-color: #60A5FA;
}
QPushButton#paletteHeaderBtn {
    background-color: #222630;
    border: 1px solid #2E3442;
    border-radius: 3px;
    padding: 2px 3px;
    font-size: 7.5pt;
    font-weight: bold;
    color: #CBD5E1;
    text-align: left;
}
QPushButton#paletteHeaderBtn:hover {
    background-color: #2C313E;
    color: #F8FAFC;
}
QPushButton#paletteMiniBtn {
    padding: 2px 2px;
    font-size: 7.5pt;
}
QScrollArea#paletteScroll QScrollBar:vertical {
    background: #14171E;
    width: 6px;
    margin: 0px;
}
QScrollArea#paletteScroll QScrollBar::handle:vertical {
    background: #333A48;
    min-height: 18px;
    border-radius: 3px;
    margin: 1px;
}
QFrame#ribbonGroup {
    background-color: #191C23;
    border: 1px solid #2B303C;
    border-radius: 5px;
}
QLabel#ribbonTitle {
    color: #64748B;
    font-size: 6.5pt;
    font-weight: bold;
    letter-spacing: 0.5px;
}
QScrollBar:vertical {
    background: #14171E;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #333A48;
    min-height: 22px;
    border-radius: 4px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover {
    background: #475569;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}
QPushButton#sectionHeaderBtn {
    background-color: #222630;
    border: 1px solid #2E3442;
    border-radius: 3px;
    padding: 3px 6px;
    text-align: left;
    font-weight: bold;
    font-size: 8.5pt;
    color: #CBD5E1;
}
QPushButton#sectionHeaderBtn:hover {
    background-color: #2A2F3C;
    color: #F8FAFC;
}
QToolButton#pinBtn {
    background-color: transparent;
    border: none;
    padding: 0px;
    color: #475569;
    font-size: 9pt;
}
QToolButton#pinBtn:hover {
    color: #94A3B8;
}
QToolButton#pinBtn:checked {
    color: #FACC15;
    background-color: transparent;
    border: none;
}
QStatusBar {
    background-color: #14161B;
    border-top: 1px solid #2A2F3A;
    color: #94A3B8;
}
"""


def apply_dark_theme(app: QApplication) -> None:
    """Apply Fusion style, dark QPalette, and studio stylesheet consistently."""
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#181A1F"))
    pal.setColor(QPalette.WindowText, QColor("#E2E8F0"))
    pal.setColor(QPalette.Base, QColor("#1B1E25"))
    pal.setColor(QPalette.AlternateBase, QColor("#20242C"))
    pal.setColor(QPalette.ToolTipBase, QColor("#1F232B"))
    pal.setColor(QPalette.ToolTipText, QColor("#F1F5F9"))
    pal.setColor(QPalette.Text, QColor("#F1F5F9"))
    pal.setColor(QPalette.Button, QColor("#252932"))
    pal.setColor(QPalette.ButtonText, QColor("#E2E8F0"))
    pal.setColor(QPalette.BrightText, QColor("#FFFFFF"))
    pal.setColor(QPalette.Highlight, QColor("#2563EB"))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(pal)
    app.setStyleSheet(DARK_STYLESHEET)
