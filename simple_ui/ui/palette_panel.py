"""Ultra-compact left tool palette with true 1-col collapse, width snapping, and reorderable sections."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QMimeData, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QDrag, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QColorDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from simple_ui.model.combos import ComboDefinition
from simple_ui.model.presets import MARKUP_COLORS, WIDGET_CATALOG, WIDGET_ORDER


def _default_prefs_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / "simple_ui" / "ui_prefs.json"


# Tight dock widths for 32x32 square buttons + 2px gaps + 6px scrollbar + 2px margins
SNAP_WIDTHS: dict[str, int] = {
    "1col": 44,
    "2col": 78,
    "3col": 112,
    "wide": 204,
}
SQUARE_BTN_SIZE = 32
DEFAULT_SECTION_ORDER = ["elements", "markup", "combos"]


def _mode_for_width(w: int) -> str:
    if w < 61:
        return "1col"
    if w < 95:
        return "2col"
    if w < 164:
        return "3col"
    return "wide"


def _combo_short_tag(combo: ComboDefinition) -> str:
    known = {
        "builtin_carousel": "CAR",
        "builtin_player_controls": "PLY",
        "builtin_gamepad": "PAD",
        "builtin_tabbed": "TAB",
        "builtin_dialog": "DLG",
        "builtin_labeled_input": "INP",
        "builtin_header_bar": "HDR",
    }
    if combo.id in known:
        return known[combo.id]
    parts = [p for p in combo.name.replace("-", " ").replace("/", " ").split() if p]
    if len(parts) >= 3:
        return (parts[0][0] + parts[1][0] + parts[2][0]).upper()
    if len(parts) == 2:
        return (parts[0][:2] + parts[1][0]).upper()
    return combo.name[:3].upper() or "CMB"


def make_tool_glyph_icon(hex_color: str, tag: str, kind: str = "generic") -> QIcon:
    """Draw a crisp 28x28 color-coded wireframe glyph icon with tiny bottom tag."""
    pm = QPixmap(28, 28)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)

    accent = QColor(hex_color)
    p.setBrush(QColor("#141821"))
    p.setPen(QPen(accent, 1.3))
    p.drawRoundedRect(QRectF(1, 1, 26, 26), 4, 4)

    p.setPen(QPen(accent, 1.2))
    p.setBrush(Qt.NoBrush)
    if kind == "select":
        tri = QPainterPath()
        tri.moveTo(9, 4)
        tri.lineTo(9, 15)
        tri.lineTo(12, 12)
        tri.lineTo(15.5, 15.5)
        tri.lineTo(17, 14)
        tri.lineTo(13.5, 10.5)
        tri.lineTo(17.5, 10.5)
        tri.closeSubpath()
        p.setBrush(accent)
        p.setPen(Qt.NoPen)
        p.drawPath(tri)
    elif kind == "button":
        fill = QColor(accent)
        fill.setAlpha(155)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(5, 6, 18, 9), 2.5, 2.5)
    elif kind == "textbox":
        p.drawRoundedRect(QRectF(4, 6, 20, 9), 2, 2)
        p.drawLine(QPointF(8, 8.5), QPointF(8, 12.5))
    elif kind == "label":
        p.setPen(QPen(accent, 1.4))
        p.drawLine(QPointF(6, 8), QPointF(22, 8))
        p.drawLine(QPointF(6, 12), QPointF(17, 12))
    elif kind == "progressbar":
        p.drawRoundedRect(QRectF(4, 8, 20, 5.5), 2, 2)
        p.setBrush(accent)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(5, 9, 11.5, 3.5), 1.2, 1.2)
    elif kind == "graphic":
        p.drawRoundedRect(QRectF(6, 4.5, 16, 11), 1.5, 1.5)
        p.drawLine(QPointF(7, 5.5), QPointF(21, 14.5))
        p.drawLine(QPointF(21, 5.5), QPointF(7, 14.5))
    elif kind == "dropdown":
        p.drawRoundedRect(QRectF(4, 6, 20, 9), 2, 2)
        tri = QPainterPath()
        tri.moveTo(17, 9)
        tri.lineTo(21.5, 9)
        tri.lineTo(19.2, 12.5)
        tri.closeSubpath()
        p.setBrush(accent)
        p.setPen(Qt.NoPen)
        p.drawPath(tri)
    elif kind == "stepper":
        p.drawRoundedRect(QRectF(4, 6, 20, 9), 2, 2)
        p.drawLine(QPointF(8, 8.5), QPointF(6, 10.5))
        p.drawLine(QPointF(6, 10.5), QPointF(8, 12.5))
        p.drawLine(QPointF(20, 8.5), QPointF(22, 10.5))
        p.drawLine(QPointF(22, 10.5), QPointF(20, 12.5))
    elif kind == "listbox":
        p.drawRoundedRect(QRectF(5, 4.5, 18, 11), 1.5, 1.5)
        p.fillRect(QRectF(6.5, 8.5, 11, 3), accent)
        p.drawLine(QPointF(20, 6), QPointF(20, 14))
    elif kind == "slot_grid":
        for ri in range(2):
            for ci in range(3):
                p.drawRect(QRectF(6 + ci * 5.8, 5 + ri * 5.5, 4.4, 4.2))
    elif kind == "radio":
        p.drawEllipse(QRectF(9, 5, 10, 10))
        p.setBrush(accent)
        p.drawEllipse(QRectF(12, 8, 4, 4))
    elif kind == "checkbox":
        p.drawRoundedRect(QRectF(9, 5, 10, 10), 2, 2)
        p.drawLine(QPointF(11, 10), QPointF(13.2, 12.5))
        p.drawLine(QPointF(13.2, 12.5), QPointF(17, 7.5))
    elif kind == "toggle":
        p.drawRoundedRect(QRectF(5, 7, 18, 7), 3.5, 3.5)
        p.setBrush(accent)
        p.drawEllipse(QRectF(15.5, 8, 5, 5))
    elif kind == "slider":
        p.drawLine(QPointF(5, 10.5), QPointF(23, 10.5))
        p.setBrush(accent)
        p.drawEllipse(QPointF(13, 7.5), 3, 3)
    elif kind == "container":
        p.setPen(QPen(accent, 1.2, Qt.DashLine))
        p.drawRoundedRect(QRectF(5, 4.5, 18, 11), 2, 2)
    elif kind == "tab_container":
        p.drawRoundedRect(QRectF(4, 7, 20, 9), 2, 2)
        p.setBrush(accent)
        p.drawRect(QRectF(4, 4, 8, 3))
    elif kind == "divider":
        p.setPen(QPen(accent, 1.8))
        p.drawLine(QPointF(4, 10.5), QPointF(24, 10.5))
    elif kind == "markup_pen":
        path = QPainterPath()
        path.moveTo(8, 15)
        path.lineTo(17.5, 5.5)
        path.lineTo(20.5, 8.5)
        path.lineTo(11, 18)
        path.closeSubpath()
        p.setBrush(accent)
        p.setPen(Qt.NoPen)
        p.drawPath(path)
    elif kind == "markup_line":
        p.setPen(QPen(accent, 1.8))
        p.drawLine(QPointF(6, 15), QPointF(22, 5))
    elif kind == "markup_arrow":
        p.setPen(QPen(accent, 1.6))
        p.drawLine(QPointF(6, 14), QPointF(21, 6))
        tri = QPainterPath()
        tri.moveTo(22, 5.5)
        tri.lineTo(16.5, 5.5)
        tri.lineTo(19.5, 10.5)
        tri.closeSubpath()
        p.setBrush(accent)
        p.setPen(Qt.NoPen)
        p.drawPath(tri)
    elif kind == "markup_box":
        p.setPen(QPen(accent, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(6, 5, 16, 10.5))
    elif kind == "markup_eraser":
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(6, 7, 16, 8), 2, 2)
    elif kind == "combo":
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 110))
        p.drawRoundedRect(QRectF(5, 4.5, 8, 5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(15, 4.5, 8, 5), 1.5, 1.5)
        p.drawRoundedRect(QRectF(5, 11, 18, 4.5), 1.5, 1.5)

    f = QFont("Sans Serif", 5)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#E2E8F0"))
    p.drawText(QRectF(0, 17, 28, 10), Qt.AlignCenter, tag[:4])
    p.end()
    return QIcon(pm)


class _PaletteButton(QToolButton):
    """Square/wide tool button with zero-bloat padding and double-click placement."""

    double_clicked = pyqtSignal()

    def __init__(self, label: str, icon: QIcon, tooltip: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("paletteBtn")
        self._label = label
        self.setIcon(icon)
        self.setToolTip(tooltip)
        self.setCheckable(True)
        self.setAutoRaise(False)
        self.setCursor(Qt.PointingHandCursor)

    def apply_mode(self, mode: str) -> None:
        if mode == "wide":
            self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.setText(f" {self._label}")
            self.setMinimumSize(0, 28)
            self.setMaximumSize(16777215, 28)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.setIconSize(QSize(22, 22))
        else:
            self.setToolButtonStyle(Qt.ToolButtonIconOnly)
            self.setText("")
            self.setFixedSize(SQUARE_BTN_SIZE, SQUARE_BTN_SIZE)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            self.setIconSize(QSize(28, 28))

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class _SectionHeaderButton(QPushButton):
    """Collapsible section header supporting drag-to-reorder and context menu."""

    reorder_requested = pyqtSignal(str, str)  # section_id, "up"|"down"|"top"
    dropped_on = pyqtSignal(str, str)  # dragged_id, target_id

    def __init__(self, section_id: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.section_id = section_id
        self.setObjectName("paletteHeaderBtn")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setAcceptDrops(True)
        self._drag_start = None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None and (event.buttons() & Qt.LeftButton):
            if (event.pos() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData("application/x-simpleui-section", self.section_id.encode("utf-8"))
                drag.setMimeData(mime)
                self._drag_start = None
                drag.exec_(Qt.MoveAction)
                return
        super().mouseMoveEvent(event)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat("application/x-simpleui-section"):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        if event.mimeData().hasFormat("application/x-simpleui-section"):
            src = bytes(event.mimeData().data("application/x-simpleui-section")).decode("utf-8")
            if src and src != self.section_id:
                self.dropped_on.emit(src, self.section_id)
            event.acceptProposedAction()
            return
        event.ignore()


class _PaletteSection(QWidget):
    """Lightweight collapsible and reorderable grid section inside PalettePanel."""

    reorder_requested = pyqtSignal(str, str)  # section_id, action
    dropped_on = pyqtSignal(str, str)  # dragged_id, target_id

    def __init__(self, section_id: str, title: str, short_title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.section_id = section_id
        self._title = title
        self._short_title = short_title
        self._collapsed = False
        self._mode = "wide"
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)

        self.header_btn = _SectionHeaderButton(section_id)
        self.header_btn.clicked.connect(lambda: self.set_collapsed(not self._collapsed))
        self.header_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.header_btn.customContextMenuRequested.connect(self._show_menu)
        self.header_btn.dropped_on.connect(self.dropped_on.emit)
        lay.addWidget(self.header_btn)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 1, 0, 2)
        self.body_layout.setSpacing(2)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(2)
        self.grid.setVerticalSpacing(2)
        self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.body_layout.addWidget(self.grid_host)
        lay.addWidget(self.body)

        self._refresh_header()

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = bool(collapsed)
        self.body.setVisible(not self._collapsed)
        self._refresh_header()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._refresh_header()

    def _refresh_header(self) -> None:
        arrow = "▸" if self._collapsed else "▾"
        if self._mode == "1col":
            self.header_btn.setText(self._short_title)
            self.header_btn.setToolTip(f"{self._title} (right-click or drag to reorder)")
        elif self._mode == "2col":
            self.header_btn.setText(f"{arrow}{self._short_title}")
            self.header_btn.setToolTip(f"{self._title} (right-click or drag to reorder)")
        else:
            self.header_btn.setText(f"{arrow} {self._title}")
            self.header_btn.setToolTip("Drag or right-click to reorder section")

    def _show_menu(self, pos) -> None:
        menu = QMenu(self)
        act_up = menu.addAction("Move Section Up")
        act_dn = menu.addAction("Move Section Down")
        act_top = menu.addAction("Move to Top")
        menu.addSeparator()
        act_col = menu.addAction("Expand Section" if self._collapsed else "Collapse Section")
        chosen = menu.exec_(self.header_btn.mapToGlobal(pos))
        if chosen == act_up:
            self.reorder_requested.emit(self.section_id, "up")
        elif chosen == act_dn:
            self.reorder_requested.emit(self.section_id, "down")
        elif chosen == act_top:
            self.reorder_requested.emit(self.section_id, "top")
        elif chosen == act_col:
            self.set_collapsed(not self._collapsed)


class PalettePanel(QWidget):
    """Tight left tool palette with true 1-col collapse, width snapping, and reorderable sections."""

    element_tool_selected = pyqtSignal(str)
    element_double_clicked = pyqtSignal(str)
    combo_tool_selected = pyqtSignal(object)  # ComboDefinition
    combo_double_clicked = pyqtSignal(object)  # ComboDefinition
    save_combo_requested = pyqtSignal()
    delete_combo_requested = pyqtSignal(str)  # combo id
    markup_tool_selected = pyqtSignal(str)
    markup_color_changed = pyqtSignal(str)
    markup_width_changed = pyqtSignal(float)
    snap_width_requested = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None, prefs_path: Optional[Path] = None) -> None:
        super().__init__(parent)
        self._prefs_path = prefs_path or _default_prefs_path()
        self.setMinimumWidth(SNAP_WIDTHS["1col"] - 4)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self._combos: list[ComboDefinition] = []
        self._active_markup_color = MARKUP_COLORS[0][0]
        self._active_tool = "select"
        self.current_mode: str = "wide"
        self._selected_combo_id: Optional[str] = None
        self._snapping_guard = False
        self.section_order: list[str] = list(DEFAULT_SECTION_ORDER)

        self._snap_timer = QTimer(self)
        self._snap_timer.setInterval(40)
        self._snap_timer.timeout.connect(self._check_snap_on_release)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(2)

        # Select tool pinned cleanly at top
        self.select_btn = _PaletteButton(
            "Select / Move",
            make_tool_glyph_icon("#94A3B8", "SEL", "select"),
            "Select / Move (Esc)",
        )
        self.select_btn.setChecked(True)
        self.select_btn.clicked.connect(lambda: self.element_tool_selected.emit("select"))
        outer.addWidget(self.select_btn)

        # Scrollable reorderable sections
        self.scroll = QScrollArea()
        self.scroll.setObjectName("paletteScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setMinimumWidth(0)
        self.scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        outer.addWidget(self.scroll, 1)

        self._scroll_body = QWidget()
        self._sections_layout = QVBoxLayout(self._scroll_body)
        self._sections_layout.setContentsMargins(0, 0, 0, 0)
        self._sections_layout.setSpacing(2)
        self.scroll.setWidget(self._scroll_body)

        # --- Elements section ---
        self.elements_section = _PaletteSection("elements", "Elements", "ELM")
        self._el_buttons: list[tuple[str, _PaletteButton]] = []
        for wtype in WIDGET_ORDER:
            spec = WIDGET_CATALOG[wtype]
            btn = _PaletteButton(
                spec.display_name,
                make_tool_glyph_icon(spec.color, spec.tag, wtype),
                f"{spec.display_name} ({int(spec.default_w)}×{int(spec.default_h)}px)\nClick to draw • Double-click to place",
            )
            btn.clicked.connect(lambda _c=False, wt=wtype: self.element_tool_selected.emit(wt))
            btn.double_clicked.connect(lambda wt=wtype: self.element_double_clicked.emit(wt))
            self._el_buttons.append((wtype, btn))

        # --- Markup section ---
        self.markup_section = _PaletteSection("markup", "Markup", "INK")
        self.mk_buttons: dict[str, _PaletteButton] = {}
        for tool_id, label, tag, col in [
            ("markup_pen", "Pen (P)", "PEN", "#FACC15"),
            ("markup_line", "Line (L)", "LIN", "#38BDF8"),
            ("markup_arrow", "Arrow", "ARW", "#4ADE80"),
            ("markup_box", "Box (R)", "BOX", "#F97316"),
            ("markup_eraser", "Eraser", "ERS", "#FB7185"),
        ]:
            btn = _PaletteButton(label, make_tool_glyph_icon(col, tag, tool_id), f"Markup {label}")
            btn.clicked.connect(lambda _c=False, t=tool_id: self._on_markup_tool(t))
            self.mk_buttons[tool_id] = btn

        self._swatch_host = QWidget()
        self._swatch_grid = QGridLayout(self._swatch_host)
        self._swatch_grid.setContentsMargins(0, 1, 0, 0)
        self._swatch_grid.setSpacing(2)
        self.mk_color_btns: list[tuple[str, QPushButton]] = []
        for hex_col, cname in MARKUP_COLORS:
            sb = QPushButton("")
            sb.setObjectName("paletteMiniBtn")
            sb.setMinimumWidth(0)
            sb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            sb.setFixedHeight(16)
            sb.setToolTip(f"{cname} ({hex_col})")
            sb.clicked.connect(lambda _c=False, c=hex_col: self._set_markup_color(c))
            self.mk_color_btns.append((hex_col, sb))
        self.markup_section.body_layout.addWidget(self._swatch_host)

        self._mk_custom_btn = QPushButton("Custom Color...")
        self._mk_custom_btn.setObjectName("paletteMiniBtn")
        self._mk_custom_btn.setToolTip("Pick a custom markup note layer color")
        self._mk_custom_btn.setMinimumWidth(0)
        self._mk_custom_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._mk_custom_btn.clicked.connect(self._pick_custom_markup_color)
        self.markup_section.body_layout.addWidget(self._mk_custom_btn)

        self._mk_width_host = QWidget()
        wr = QHBoxLayout(self._mk_width_host)
        wr.setContentsMargins(0, 0, 0, 0)
        wr.setSpacing(2)
        self._mk_w_lbl = QLabel("W:")
        self.mk_width_spin = QDoubleSpinBox()
        self.mk_width_spin.setRange(1.0, 12.0)
        self.mk_width_spin.setSingleStep(0.5)
        self.mk_width_spin.setValue(2.5)
        self.mk_width_spin.setSuffix("px")
        self.mk_width_spin.setMinimumWidth(0)
        self.mk_width_spin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.mk_width_spin.setToolTip("Markup stroke width (px)")
        self.mk_width_spin.valueChanged.connect(self.markup_width_changed.emit)
        wr.addWidget(self._mk_w_lbl)
        wr.addWidget(self.mk_width_spin, 1)
        self.markup_section.body_layout.addWidget(self._mk_width_host)

        # --- Combos section ---
        self.combos_section = _PaletteSection("combos", "Combos", "CMB")
        self._combo_buttons: list[tuple[ComboDefinition, _PaletteButton]] = []
        self._combo_action_host = QWidget()
        cal = QHBoxLayout(self._combo_action_host)
        cal.setContentsMargins(0, 1, 0, 0)
        cal.setSpacing(2)
        self.save_combo_btn = QPushButton("Save Sel")
        self.save_combo_btn.setObjectName("paletteMiniBtn")
        self.save_combo_btn.setMinimumWidth(0)
        self.save_combo_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.save_combo_btn.setToolTip("Save selected elements as a reusable UI combo")
        self.save_combo_btn.clicked.connect(self.save_combo_requested.emit)
        self.del_combo_btn = QPushButton("×")
        self.del_combo_btn.setObjectName("paletteMiniBtn")
        self.del_combo_btn.setFixedWidth(20)
        self.del_combo_btn.setToolTip("Delete selected custom combo")
        self.del_combo_btn.clicked.connect(self._on_del_combo)
        cal.addWidget(self.save_combo_btn, 1)
        cal.addWidget(self.del_combo_btn)
        self.combos_section.body_layout.addWidget(self._combo_action_host)

        self._sections_map: dict[str, _PaletteSection] = {
            "elements": self.elements_section,
            "markup": self.markup_section,
            "combos": self.combos_section,
        }
        for sec in self._sections_map.values():
            sec.reorder_requested.connect(self.reorder_section)
            sec.dropped_on.connect(self._on_section_dropped)

        self._load_section_order()
        self._rebuild_sections_order()
        self._refresh_markup_swatches()
        self._apply_layout_mode("wide")

    # ------------------------------------------------------------------
    # Section reordering + prefs
    # ------------------------------------------------------------------

    def _load_section_order(self) -> None:
        if not self._prefs_path.exists():
            return
        try:
            data = json.loads(self._prefs_path.read_text(encoding="utf-8"))
            order = data.get("palette_section_order")
            if isinstance(order, list):
                valid = [k for k in order if k in self._sections_map]
                for k in DEFAULT_SECTION_ORDER:
                    if k not in valid:
                        valid.append(k)
                self.section_order = valid
        except Exception:
            pass

    def _save_section_order(self) -> None:
        try:
            data = {}
            if self._prefs_path.exists():
                data = json.loads(self._prefs_path.read_text(encoding="utf-8"))
            data["palette_section_order"] = list(self.section_order)
            self._prefs_path.parent.mkdir(parents=True, exist_ok=True)
            self._prefs_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _rebuild_sections_order(self) -> None:
        while self._sections_layout.count():
            item = self._sections_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                self._sections_layout.removeWidget(w)
        for sid in self.section_order:
            self._sections_layout.addWidget(self._sections_map[sid])
        self._sections_layout.addStretch(1)

    def reorder_section(self, section_id: str, action: str) -> None:
        if section_id not in self.section_order:
            return
        idx = self.section_order.index(section_id)
        if action == "up" and idx > 0:
            self.section_order[idx - 1], self.section_order[idx] = self.section_order[idx], self.section_order[idx - 1]
        elif action == "down" and idx < len(self.section_order) - 1:
            self.section_order[idx + 1], self.section_order[idx] = self.section_order[idx], self.section_order[idx + 1]
        elif action == "top":
            self.section_order.remove(section_id)
            self.section_order.insert(0, section_id)
        else:
            return
        self._rebuild_sections_order()
        self._save_section_order()

    def _on_section_dropped(self, src_id: str, target_id: str) -> None:
        if src_id not in self.section_order or target_id not in self.section_order:
            return
        self.section_order.remove(src_id)
        tidx = self.section_order.index(target_id)
        self.section_order.insert(tidx, src_id)
        self._rebuild_sections_order()
        self._save_section_order()

    # ------------------------------------------------------------------
    # Adaptive Layout & Tight Width Snapping
    # ------------------------------------------------------------------

    def minimumSizeHint(self) -> QSize:
        return QSize(SNAP_WIDTHS["1col"] - 4, 120)

    def grid_columns_for_mode(self, mode: Optional[str] = None) -> int:
        m = mode or self.current_mode
        if m == "2col":
            return 2
        if m == "3col":
            return 3
        return 1

    def snap_target_for_width(self, w: int) -> Optional[int]:
        """Return exact snap width; never widens when user dragged to smallest 1-col width."""
        mode = _mode_for_width(w)
        if mode == "1col":
            if w <= SNAP_WIDTHS["1col"]:
                return None  # Keep ultra-tight; never bounce wider!
            return SNAP_WIDTHS["1col"]
        if mode in ("2col", "3col"):
            t = SNAP_WIDTHS[mode]
            return t if abs(w - t) > 2 else None
        if w < SNAP_WIDTHS["wide"]:
            return SNAP_WIDTHS["wide"]
        return None

    def set_layout_mode(self, mode: str, request_snap: bool = False) -> None:
        if mode not in SNAP_WIDTHS:
            mode = "wide"
        self._apply_layout_mode(mode)
        if request_snap:
            self._request_snap(SNAP_WIDTHS[mode])

    def _request_snap(self, target_w: int) -> None:
        self._snapping_guard = True
        self.snap_width_requested.emit(int(target_w))
        QTimer.singleShot(220, self._clear_snap_guard)

    def _clear_snap_guard(self) -> None:
        self._snapping_guard = False

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w = event.size().width()
        target_mode = _mode_for_width(w)
        if target_mode != self.current_mode:
            self._apply_layout_mode(target_mode)
        if not self._snapping_guard and self.snap_target_for_width(w) is not None:
            if not self._snap_timer.isActive():
                self._snap_timer.start()

    def _check_snap_on_release(self) -> None:
        if self._snapping_guard:
            self._snap_timer.stop()
            return
        if QApplication.mouseButtons() & Qt.LeftButton:
            return
        self._snap_timer.stop()
        target_w = self.snap_target_for_width(self.width())
        if target_w is not None:
            self._request_snap(target_w)

    def _clear_grid(self, grid: QGridLayout) -> None:
        while grid.count():
            item = grid.takeAt(0)
            w = item.widget()
            if w is not None:
                grid.removeWidget(w)

    def _reflow_buttons(self, grid: QGridLayout, buttons: list[QWidget], cols: int) -> None:
        self._clear_grid(grid)
        for c in range(4):
            grid.setColumnStretch(c, 0)
        if self.current_mode == "wide":
            grid.setAlignment(Qt.AlignTop)
            for idx, btn in enumerate(buttons):
                grid.addWidget(btn, idx, 0)
            grid.setColumnStretch(0, 1)
        else:
            grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            for idx, btn in enumerate(buttons):
                grid.addWidget(btn, idx // cols, idx % cols)

    def _apply_layout_mode(self, mode: str) -> None:
        self.current_mode = mode
        cols = self.grid_columns_for_mode(mode)
        is_1col = (mode == "1col")
        is_wide = (mode == "wide")

        self.select_btn.apply_mode(mode)
        for sec in self._sections_map.values():
            sec.set_mode(mode)

        el_widgets: list[QWidget] = []
        for _, btn in self._el_buttons:
            btn.apply_mode(mode)
            el_widgets.append(btn)
        self._reflow_buttons(self.elements_section.grid, el_widgets, cols)

        mk_widgets: list[QWidget] = []
        for btn in self.mk_buttons.values():
            btn.apply_mode(mode)
            mk_widgets.append(btn)
        self._reflow_buttons(self.markup_section.grid, mk_widgets, cols)

        sw_cols = 3 if is_wide else cols
        sw_widgets: list[QWidget] = [sb for _, sb in self.mk_color_btns]
        self._clear_grid(self._swatch_grid)
        for idx, sb in enumerate(sw_widgets):
            sb.setFixedHeight(14 if is_1col else 18)
            self._swatch_grid.addWidget(sb, idx // sw_cols, idx % sw_cols)
        self._mk_custom_btn.setText("Custom Color..." if is_wide else "+")
        self._mk_w_lbl.setVisible(is_wide)
        self._mk_width_host.setVisible(not is_1col)
        self.mk_width_spin.setSuffix("px" if is_wide else "")

        cmb_widgets: list[QWidget] = []
        for _, btn in self._combo_buttons:
            btn.apply_mode(mode)
            cmb_widgets.append(btn)
        self._reflow_buttons(self.combos_section.grid, cmb_widgets, cols)

        self.save_combo_btn.setText("Save Sel" if is_wide else "+")
        self.del_combo_btn.setVisible(not is_1col)

    # ------------------------------------------------------------------
    # Public API & Signals
    # ------------------------------------------------------------------

    def focus_combos_section(self) -> None:
        self.combos_section.set_collapsed(False)
        self.scroll.ensureWidgetVisible(self.combos_section)

    def set_combos(self, combos: list[ComboDefinition]) -> None:
        self._combos = list(combos)
        for _, old_btn in self._combo_buttons:
            old_btn.deleteLater()
        self._combo_buttons = []

        for c in self._combos:
            prefix = "★ " if not c.builtin else ""
            col = "#8B5CF6" if c.builtin else "#10B981"
            tag = _combo_short_tag(c)
            btn = _PaletteButton(
                f"{prefix}{c.name}",
                make_tool_glyph_icon(col, tag, "combo"),
                f"{prefix}{c.name}\n{c.category}: {c.description}\nDefault: {int(c.default_w)}×{int(c.default_h)}px\nClick to place • Double-click to stamp",
            )
            btn.clicked.connect(lambda _ch=False, cmb=c: self._on_combo_clicked(cmb))
            btn.double_clicked.connect(lambda cmb=c: self.combo_double_clicked.emit(cmb))
            if not c.builtin:
                btn.setContextMenuPolicy(Qt.CustomContextMenu)
                btn.customContextMenuRequested.connect(lambda pos, b=btn, cid=c.id: self._combo_ctx_menu(b, pos, cid))
            self._combo_buttons.append((c, btn))
        self._apply_layout_mode(self.current_mode)

    def set_active_tool(self, tool: str) -> None:
        self._active_tool = tool
        self.select_btn.setChecked(tool == "select")
        for wtype, btn in self._el_buttons:
            btn.setChecked(tool == wtype)
        for tid, btn in self.mk_buttons.items():
            btn.setChecked(tool == tid)
        for c, btn in self._combo_buttons:
            btn.setChecked(tool == f"combo:{c.id}")

    def _on_markup_tool(self, tool_id: str) -> None:
        self.set_active_tool(tool_id)
        self.markup_tool_selected.emit(tool_id)

    def _set_markup_color(self, hex_col: str) -> None:
        self._active_markup_color = hex_col
        self._refresh_markup_swatches()
        self.markup_color_changed.emit(hex_col)

    def _pick_custom_markup_color(self) -> None:
        col = QColorDialog.getColor(QColor(self._active_markup_color), self, "Markup Layer Color")
        if col.isValid():
            self._set_markup_color(col.name())

    def _refresh_markup_swatches(self) -> None:
        active = self._active_markup_color.upper()
        for hex_col, btn in self.mk_color_btns:
            border = "2px solid #FFFFFF" if hex_col.upper() == active else "1px solid #334155"
            btn.setStyleSheet(f"background-color: {hex_col}; border: {border}; border-radius: 2px;")

    def _on_combo_clicked(self, combo: ComboDefinition) -> None:
        self._selected_combo_id = combo.id
        self.set_active_tool(f"combo:{combo.id}")
        self.combo_tool_selected.emit(combo)

    def _on_del_combo(self) -> None:
        if not self._selected_combo_id:
            return
        for c in self._combos:
            if c.id == self._selected_combo_id and not c.builtin:
                self.delete_combo_requested.emit(c.id)
                self._selected_combo_id = None
                return

    def _combo_ctx_menu(self, btn: QWidget, pos, combo_id: str) -> None:
        menu = QMenu(self)
        act = menu.addAction("Delete Custom Combo")
        act.triggered.connect(lambda: self.delete_combo_requested.emit(combo_id))
        menu.exec_(btn.mapToGlobal(pos))
