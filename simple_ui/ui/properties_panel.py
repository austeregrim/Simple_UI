"""Compact properties panel with collapsible sections, pinnable rows, and markup layer editor."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import (
    ANCHOR_OPTIONS,
    ELEMENT_STATES,
    LAYOUT_HINTS,
    LayoutResult,
    MarkupLayer,
    Rect,
    Screen,
    UIElement,
    convert_sizing_mode,
    parent_content_rect_for,
)


def _set_plain_text_if_changed(edit: QPlainTextEdit, text: str) -> None:
    if edit.toPlainText() != text:
        edit.setPlainText(text)


def _set_line_text_if_changed(edit: QLineEdit, text: str) -> None:
    if edit.text() != text:
        edit.setText(text)


def default_ui_prefs_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / "simple_ui" / "ui_prefs.json"


class CollapsibleSection(QWidget):
    """Compact collapsible section where pinned rows stay visible when collapsed."""

    state_changed = pyqtSignal()

    def __init__(self, section_id: str, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.section_id = section_id
        self.title = title
        self._collapsed = False
        self._rows: list[tuple[str, QLabel, QWidget, QToolButton]] = []
        self._row_enabled: dict[str, bool] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)

        self.header_btn = QPushButton()
        self.header_btn.setObjectName("sectionHeaderBtn")
        self.header_btn.setCursor(Qt.PointingHandCursor)
        self.header_btn.clicked.connect(lambda: self.set_collapsed(not self._collapsed, emit=True))
        outer.addWidget(self.header_btn)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(4, 2, 2, 2)
        self.grid.setHorizontalSpacing(5)
        self.grid.setVerticalSpacing(2)
        self.grid.setColumnStretch(1, 1)
        outer.addWidget(self.grid_host)

        self._refresh_header()

    def add_row(self, key: str, label_text: str, widget: QWidget, pinned: bool = False) -> None:
        row_idx = len(self._rows)
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #94A3B8; font-size: 8.5pt;")
        pin_btn = QToolButton()
        pin_btn.setObjectName("pinBtn")
        pin_btn.setCheckable(True)
        pin_btn.setChecked(pinned)
        pin_btn.setFixedSize(16, 16)
        pin_btn.setText("★" if pinned else "☆")
        pin_btn.setToolTip("Pin property to stay visible when section is collapsed")
        pin_btn.toggled.connect(lambda checked, b=pin_btn: self._on_pin_toggled(b, checked))

        self.grid.addWidget(lbl, row_idx, 0)
        self.grid.addWidget(widget, row_idx, 1)
        self.grid.addWidget(pin_btn, row_idx, 2)
        self._rows.append((key, lbl, widget, pin_btn))
        self._row_enabled[key] = True
        self._apply_row_visibility()

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool, emit: bool = False) -> None:
        self._collapsed = bool(collapsed)
        self._apply_row_visibility()
        self._refresh_header()
        if emit:
            self.state_changed.emit()

    def set_row_pinned(self, key: str, pinned: bool) -> None:
        for k, _, _, pin_btn in self._rows:
            if k == key:
                pin_btn.blockSignals(True)
                pin_btn.setChecked(bool(pinned))
                pin_btn.setText("★" if pinned else "☆")
                pin_btn.blockSignals(False)
        self._apply_row_visibility()
        self._refresh_header()

    def is_row_pinned(self, key: str) -> bool:
        for k, _, _, pin_btn in self._rows:
            if k == key:
                return pin_btn.isChecked()
        return False

    def is_row_visible(self, key: str) -> bool:
        for k, _, w, _ in self._rows:
            if k == key:
                return not w.isHidden()
        return False

    def pinned_keys(self) -> list[str]:
        return [k for k, _, _, pin_btn in self._rows if pin_btn.isChecked()]

    def _on_pin_toggled(self, btn: QToolButton, checked: bool) -> None:
        btn.setText("★" if checked else "☆")
        self._apply_row_visibility()
        self._refresh_header()
        self.state_changed.emit()

    def _apply_row_visibility(self) -> None:
        any_vis = False
        for k, lbl, widget, pin_btn in self._rows:
            show = (not self._collapsed) or pin_btn.isChecked()
            lbl.setVisible(show)
            widget.setVisible(show)
            pin_btn.setVisible(show)
            if show:
                any_vis = True
        self.grid_host.setVisible(any_vis)

    def _refresh_header(self) -> None:
        arrow = "▸" if self._collapsed else "▾"
        pin_count = sum(1 for _, _, _, b in self._rows if b.isChecked())
        suffix = f"  ({pin_count} pinned)" if (self._collapsed and pin_count > 0) else ""
        self.header_btn.setText(f"{arrow} {self.title}{suffix}")


class PropertiesPanel(QWidget):
    """Compact scrollable inspector for UI elements and markup note layers."""

    property_edited = pyqtSignal(str, int)  # description, merge_id
    markup_edited = pyqtSignal(str, int)  # description, merge_id
    markup_clear_requested = pyqtSignal(str)  # layer_id

    def __init__(self, parent: Optional[QWidget] = None, prefs_path: Optional[Path] = None) -> None:
        super().__init__(parent)
        self._updating = False
        self._screen: Optional[Screen] = None
        self._element: Optional[UIElement] = None
        self._markup_layer: Optional[MarkupLayer] = None
        self._layout: Optional[LayoutResult] = None
        self._all_screens: list[Screen] = []
        self._prefs_path = prefs_path or default_ui_prefs_path()
        self.sections: dict[str, CollapsibleSection] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Mini toolbar: Collapse / Expand all
        top_bar = QWidget()
        tb_l = QHBoxLayout(top_bar)
        tb_l.setContentsMargins(4, 3, 4, 3)
        tb_l.setSpacing(4)
        self.collapse_all_btn = QPushButton("Collapse All")
        self.collapse_all_btn.clicked.connect(lambda: self._set_all_collapsed(True))
        self.expand_all_btn = QPushButton("Expand All")
        self.expand_all_btn.clicked.connect(lambda: self._set_all_collapsed(False))
        tb_l.addWidget(self.collapse_all_btn)
        tb_l.addWidget(self.expand_all_btn)
        tb_l.addStretch(1)
        outer.addWidget(top_bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll, 1)

        self.body = QWidget()
        self.scroll.setWidget(self.body)
        self.vlayout = QVBoxLayout(self.body)
        self.vlayout.setContentsMargins(4, 4, 4, 4)
        self.vlayout.setSpacing(4)

        self.empty_label = QLabel("Select an element or markup layer to edit.")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setStyleSheet("color: #64748B; padding: 18px;")
        self.vlayout.addWidget(self.empty_label)

        # --- Element inspector ---
        self.content = QWidget()
        c_layout = QVBoxLayout(self.content)
        c_layout.setContentsMargins(0, 0, 0, 0)
        c_layout.setSpacing(4)
        self.vlayout.addWidget(self.content)

        self._build_identity_section(c_layout)
        self._build_sizing_section(c_layout)
        self._build_buffer_section(c_layout)
        self._build_widget_section(c_layout)
        self._build_ai_section(c_layout)

        # --- Markup layer inspector ---
        self.markup_content = QWidget()
        self._build_markup_inspector(self.markup_content)
        self.vlayout.addWidget(self.markup_content)
        self.markup_content.setVisible(False)

        self.vlayout.addStretch(1)
        self.content.setVisible(False)
        self._load_prefs()

    # ------------------------------------------------------------------
    # Section builders
    # ------------------------------------------------------------------

    def _add_section(self, parent_layout: QVBoxLayout, sid: str, title: str) -> CollapsibleSection:
        sec = CollapsibleSection(sid, title)
        sec.state_changed.connect(self._save_prefs)
        self.sections[sid] = sec
        parent_layout.addWidget(sec)
        return sec

    def _pair_widget(self, w1: QWidget, sep: str, w2: QWidget) -> QWidget:
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        hl.addWidget(w1, 1)
        if sep:
            s = QLabel(sep)
            s.setStyleSheet("color: #64748B; font-size: 8pt;")
            hl.addWidget(s)
        hl.addWidget(w2, 1)
        return holder

    def _make_dspin(self, lo: float, hi: float, dec: int) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(lo, hi)
        sp.setDecimals(dec)
        sp.setSingleStep(1.0 if dec <= 1 else 0.1)
        return sp

    def _build_identity_section(self, parent_layout: QVBoxLayout) -> None:
        sec = self._add_section(parent_layout, "identity", "Identity")
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(lambda v: self._set_attr("name", v, "Rename Element", 10))
        self.type_uid_label = QLabel("-")
        self.type_uid_label.setStyleSheet("color: #94A3B8; font-size: 8pt;")
        self.visible_chk = QCheckBox("Visible")
        self.visible_chk.toggled.connect(lambda v: self._set_attr("visible", bool(v), "Toggle Visibility", -1))
        self.locked_chk = QCheckBox("Locked")
        self.locked_chk.toggled.connect(lambda v: self._set_attr("locked", bool(v), "Toggle Lock", -1))
        sec.add_row("name", "Name", self.name_edit, pinned=True)
        sec.add_row("type_id", "Type / ID", self.type_uid_label, pinned=False)
        sec.add_row("flags", "Flags", self._pair_widget(self.visible_chk, "", self.locked_chk), pinned=False)

    def _build_sizing_section(self, parent_layout: QVBoxLayout) -> None:
        sec = self._add_section(parent_layout, "sizing", "Sizing & Placement")
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["static", "dynamic"])
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        self.x_spin = self._make_dspin(-2000, 8000, 1)
        self.y_spin = self._make_dspin(-2000, 8000, 1)
        self.w_spin = self._make_dspin(0.1, 8000, 1)
        self.h_spin = self._make_dspin(0.1, 8000, 1)
        for sp, field in [(self.x_spin, "x"), (self.y_spin, "y"), (self.w_spin, "w"), (self.h_spin, "h")]:
            sp.valueChanged.connect(lambda val, f=field: self._on_geom_changed(f, val))
        self.resolved_lbl = QLabel("-")
        self.resolved_lbl.setStyleSheet("color: #94A3B8; font-size: 8pt;")
        self.anchor_combo = QComboBox()
        self.anchor_combo.addItems(ANCHOR_OPTIONS)
        self.anchor_combo.currentTextChanged.connect(lambda v: self._set_attr("anchor", v, "Change Anchor", 20))
        self.aspect_chk = QCheckBox("Lock Aspect Ratio")
        self.aspect_chk.toggled.connect(lambda v: self._set_attr("lock_aspect", bool(v), "Toggle Aspect Lock", 21))
        self.min_w_spin = self._make_dspin(0, 4000, 0)
        self.min_h_spin = self._make_dspin(0, 4000, 0)
        self.min_w_spin.valueChanged.connect(lambda v: self._set_attr("min_w", v, "Edit Min W", 22))
        self.min_h_spin.valueChanged.connect(lambda v: self._set_attr("min_h", v, "Edit Min H", 23))

        sec.add_row("mode", "Mode", self.mode_combo, pinned=True)
        sec.add_row("xy", "X / Y", self._pair_widget(self.x_spin, ",", self.y_spin), pinned=True)
        sec.add_row("wh", "W / H", self._pair_widget(self.w_spin, "×", self.h_spin), pinned=True)
        sec.add_row("resolved", "Resolved", self.resolved_lbl, pinned=False)
        sec.add_row("anchor", "Anchor", self.anchor_combo, pinned=False)
        sec.add_row("aspect", "Aspect", self.aspect_chk, pinned=False)
        sec.add_row("min_wh", "Min W×H", self._pair_widget(self.min_w_spin, "×", self.min_h_spin), pinned=False)

    def _build_buffer_section(self, parent_layout: QVBoxLayout) -> None:
        sec = self._add_section(parent_layout, "buffer", "Buffer & Container")
        self.buf_override_chk = QCheckBox("Ovr")
        self.buf_override_chk.toggled.connect(self._on_buf_override_toggled)
        self.buf_spin = self._make_dspin(0, 120, 0)
        self.buf_spin.setSuffix("px")
        self.buf_spin.valueChanged.connect(self._on_buf_spin_changed)
        buf_holder = QWidget()
        bl = QHBoxLayout(buf_holder)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(4)
        bl.addWidget(self.buf_override_chk)
        bl.addWidget(self.buf_spin, 1)

        self.padding_spin = self._make_dspin(0, 120, 0)
        self.padding_spin.setSuffix("px")
        self.padding_spin.valueChanged.connect(lambda v: self._set_attr("padding", v, "Edit Padding", 31))
        self.layout_hint_combo = QComboBox()
        self.layout_hint_combo.addItems(LAYOUT_HINTS)
        self.layout_hint_combo.currentTextChanged.connect(lambda v: self._set_attr("layout_hint", v, "Layout Hint", 32))
        self.gap_spin = self._make_dspin(0, 100, 0)
        self.gap_spin.setSuffix("px")
        self.gap_spin.valueChanged.connect(lambda v: self._set_attr("gap", v, "Edit Gap", 33))
        self.tab_idx_spin = QSpinBox()
        self.tab_idx_spin.setRange(0, 20)
        self.tab_idx_spin.valueChanged.connect(lambda v: self._set_attr("tab_index", int(v), "Move to Tab", 34))
        self.tabs_edit = QLineEdit()
        self.tabs_edit.setPlaceholderText("Tab 1, Tab 2, Tab 3")
        self.tabs_edit.editingFinished.connect(self._on_tabs_edited)
        self.active_tab_spin = QSpinBox()
        self.active_tab_spin.setRange(0, 20)
        self.active_tab_spin.valueChanged.connect(self._on_active_tab_changed)

        self.container_rows = (self.padding_spin, self.layout_hint_combo, self.gap_spin)
        sec.add_row("buffer", "Buffer", buf_holder, pinned=True)
        sec.add_row("padding", "Padding", self.padding_spin, pinned=False)
        sec.add_row("layout_gap", "Layout/Gap", self._pair_widget(self.layout_hint_combo, "", self.gap_spin), pinned=False)
        sec.add_row("tab_idx", "Tab Idx", self.tab_idx_spin, pinned=False)
        sec.add_row("tabs", "Tabs (csv)", self.tabs_edit, pinned=False)
        sec.add_row("active_tab", "Active Tab", self.active_tab_spin, pinned=False)

    def _build_widget_section(self, parent_layout: QVBoxLayout) -> None:
        sec = self._add_section(parent_layout, "widget", "Widget Properties")
        self.text_edit = QLineEdit()
        self.text_edit.textEdited.connect(lambda v: self._set_prop("text", v, "Edit Text", 40))
        self.placeholder_edit = QLineEdit()
        self.placeholder_edit.textEdited.connect(lambda v: self._set_prop("placeholder", v, "Edit Placeholder", 41))
        self.value_spin = QSpinBox()
        self.value_spin.setRange(0, 100)
        self.value_spin.valueChanged.connect(lambda v: self._set_prop("value", int(v), "Edit Value", 42))
        self.checked_chk = QCheckBox("Checked / On")
        self.checked_chk.toggled.connect(lambda v: self._set_prop("checked", bool(v), "Toggle Checked", 43))
        self.options_edit = QLineEdit()
        self.options_edit.setPlaceholderText("Option A, Option B")
        self.options_edit.editingFinished.connect(self._on_options_edited)
        self.font_spin = QSpinBox()
        self.font_spin.setRange(7, 48)
        self.font_spin.valueChanged.connect(lambda v: self._set_prop("font_size", int(v), "Edit Font Size", 44))
        self.align_combo = QComboBox()
        self.align_combo.addItems(["left", "center", "right"])
        self.align_combo.currentTextChanged.connect(lambda v: self._set_prop("text_align", v, "Edit Alignment", 45))
        self.orient_combo = QComboBox()
        self.orient_combo.addItems(["horizontal", "vertical"])
        self.orient_combo.currentTextChanged.connect(lambda v: self._set_prop("orientation", v, "Edit Orientation", 46))
        self.color_btn = QPushButton("Accent")
        self.color_btn.clicked.connect(self._pick_accent_color)
        self.color_reset_btn = QPushButton("↺")
        self.color_reset_btn.setFixedWidth(26)
        self.color_reset_btn.setToolTip("Reset all color overrides")
        self.color_reset_btn.clicked.connect(self._reset_all_colors)
        self.bg_color_btn = QPushButton("BG")
        self.bg_color_btn.clicked.connect(lambda: self._pick_prop_color("bg_color", "Background Color"))
        self.border_color_btn = QPushButton("Bdr")
        self.border_color_btn.clicked.connect(lambda: self._pick_prop_color("border_color", "Border Color"))
        self.text_color_btn = QPushButton("Txt")
        self.text_color_btn.clicked.connect(lambda: self._pick_prop_color("text_color", "Text Color"))
        color_row = QWidget()
        crl = QHBoxLayout(color_row)
        crl.setContentsMargins(0, 0, 0, 0)
        crl.setSpacing(3)
        for cb in (self.bg_color_btn, self.border_color_btn, self.text_color_btn, self.color_reset_btn):
            crl.addWidget(cb, 1 if cb is not self.color_reset_btn else 0)

        self.image_path_edit = QLineEdit()
        self.image_path_edit.setPlaceholderText("path/to/sprite.png")
        self.image_path_edit.editingFinished.connect(lambda: self._set_prop("image_path", self.image_path_edit.text().strip(), "Edit Image Path", -1))
        self.image_browse_btn = QPushButton("...")
        self.image_browse_btn.setFixedWidth(28)
        self.image_browse_btn.clicked.connect(self._browse_image_path)
        img_row = QWidget()
        irl = QHBoxLayout(img_row)
        irl.setContentsMargins(0, 0, 0, 0)
        irl.setSpacing(3)
        irl.addWidget(self.image_path_edit, 1)
        irl.addWidget(self.image_browse_btn)

        self.items_edit = QLineEdit()
        self.items_edit.setPlaceholderText("Item 1, Item 2, Item 3")
        self.items_edit.editingFinished.connect(self._on_items_edited)
        self.sel_idx_spin = QSpinBox()
        self.sel_idx_spin.setRange(-1, 999)
        self.sel_idx_spin.valueChanged.connect(lambda v: self._set_prop("selected_index", int(v), "Edit Selected Index", 47))
        self.vis_rows_spin = QSpinBox()
        self.vis_rows_spin.setRange(1, 50)
        self.vis_rows_spin.valueChanged.connect(lambda v: self._set_prop("visible_rows", int(v), "Edit Visible Rows", 48))
        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(1, 24)
        self.cols_spin.valueChanged.connect(lambda v: self._set_prop("cols", int(v), "Edit Grid Cols", 49))
        self.rows_spin = QSpinBox()
        self.rows_spin.setRange(1, 24)
        self.rows_spin.valueChanged.connect(lambda v: self._set_prop("rows", int(v), "Edit Grid Rows", 50))

        sec.add_row("text", "Text", self.text_edit, pinned=True)
        sec.add_row("placeholder", "Hint", self.placeholder_edit, pinned=False)
        sec.add_row("value", "Value", self.value_spin, pinned=False)
        sec.add_row("checked", "State", self.checked_chk, pinned=False)
        sec.add_row("options", "Options", self.options_edit, pinned=False)
        sec.add_row("items", "Items", self.items_edit, pinned=False)
        sec.add_row("sel_rows", "Sel / Rows", self._pair_widget(self.sel_idx_spin, "/", self.vis_rows_spin), pinned=False)
        sec.add_row("cols_rows", "Cols × Rows", self._pair_widget(self.cols_spin, "×", self.rows_spin), pinned=False)
        sec.add_row("image", "Image", img_row, pinned=False)
        sec.add_row("font_align", "Font/Align", self._pair_widget(self.font_spin, "", self.align_combo), pinned=False)
        sec.add_row("orient", "Orient", self.orient_combo, pinned=False)
        sec.add_row("color", "Colors", color_row, pinned=False)

    def _build_ai_section(self, parent_layout: QVBoxLayout) -> None:
        sec = self._add_section(parent_layout, "ai", "AI & Navigation")
        self.state_combo = QComboBox()
        self.state_combo.addItems(ELEMENT_STATES)
        self.state_combo.currentTextChanged.connect(lambda v: self._set_attr("state", v, "Edit State", 50))
        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(0, 999)
        self.focus_spin.setSpecialValueText("None")
        self.focus_spin.valueChanged.connect(self._on_focus_order_changed)
        self.nav_combo = QComboBox()
        self.nav_combo.setEditable(True)
        self.nav_combo.currentTextChanged.connect(lambda v: self._set_attr("navigates_to", v, "Edit Navigation", 52))
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setFixedHeight(52)
        self.notes_edit.setPlaceholderText("Behavior/intent notes for AI...")
        self.notes_edit.textChanged.connect(self._on_notes_changed)

        sec.add_row("notes", "AI Notes", self.notes_edit, pinned=True)
        sec.add_row("state_focus", "State/Focus", self._pair_widget(self.state_combo, "", self.focus_spin), pinned=False)
        sec.add_row("nav", "Navigates", self.nav_combo, pinned=False)

    def _build_markup_inspector(self, host: QWidget) -> None:
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        sec = CollapsibleSection("markup_layer", "Markup Layer")
        self.mk_name_edit = QLineEdit()
        self.mk_name_edit.textEdited.connect(self._on_mk_name_edited)
        self.mk_color_btn = QPushButton("Layer Color")
        self.mk_color_btn.clicked.connect(self._pick_markup_color)
        self.mk_vis_chk = QCheckBox("Visible")
        self.mk_vis_chk.toggled.connect(self._on_mk_vis_toggled)
        self.mk_lock_chk = QCheckBox("Locked")
        self.mk_lock_chk.toggled.connect(self._on_mk_lock_toggled)
        self.mk_strokes_lbl = QLabel("0 strokes")
        self.mk_clear_btn = QPushButton("Clear")
        self.mk_clear_btn.clicked.connect(self._on_mk_clear)
        self.mk_bbox_lbl = QLabel("-")
        self.mk_bbox_lbl.setStyleSheet("color: #94A3B8; font-size: 8pt;")
        self.mk_notes_edit = QPlainTextEdit()
        self.mk_notes_edit.setFixedHeight(72)
        self.mk_notes_edit.setPlaceholderText("Explain what this drawn markup represents...")
        self.mk_notes_edit.textChanged.connect(self._on_mk_notes_changed)

        sec.add_row("mk_name", "Name", self.mk_name_edit, pinned=True)
        sec.add_row("mk_color", "Color", self.mk_color_btn, pinned=True)
        sec.add_row("mk_flags", "Flags", self._pair_widget(self.mk_vis_chk, "", self.mk_lock_chk), pinned=False)
        sec.add_row("mk_strokes", "Strokes", self._pair_widget(self.mk_strokes_lbl, "", self.mk_clear_btn), pinned=False)
        sec.add_row("mk_bbox", "Bounds", self.mk_bbox_lbl, pinned=False)
        sec.add_row("mk_notes", "AI Notes", self.mk_notes_edit, pinned=True)
        lay.addWidget(sec)

    # ------------------------------------------------------------------
    # Prefs persistence
    # ------------------------------------------------------------------

    def _set_all_collapsed(self, collapsed: bool) -> None:
        for sec in self.sections.values():
            sec.set_collapsed(collapsed, emit=False)
        self._save_prefs()

    def _save_prefs(self) -> None:
        try:
            self._prefs_path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "collapsed": {sid: s.is_collapsed() for sid, s in self.sections.items()},
                "pinned": {sid: s.pinned_keys() for sid, s in self.sections.items()},
            }
            with open(self._prefs_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _load_prefs(self) -> None:
        if not self._prefs_path.exists():
            return
        try:
            with open(self._prefs_path, "r", encoding="utf-8") as f:
                data: dict[str, Any] = json.load(f)
            for sid, is_col in data.get("collapsed", {}).items():
                if sid in self.sections:
                    self.sections[sid].set_collapsed(bool(is_col), emit=False)
            for sid, pkeys in data.get("pinned", {}).items():
                if sid in self.sections:
                    sec = self.sections[sid]
                    pset = set(pkeys)
                    for k, _, _, _ in sec._rows:
                        sec.set_row_pinned(k, k in pset)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Populate
    # ------------------------------------------------------------------

    def populate(
        self,
        screen: Screen,
        element: Optional[UIElement],
        layout: Optional[LayoutResult],
        all_screens: list[Screen],
    ) -> None:
        self._updating = True
        try:
            self._screen = screen
            self._element = element
            self._markup_layer = None
            self._layout = layout
            self._all_screens = all_screens
            self.markup_content.setVisible(False)

            if element is None:
                self.empty_label.setVisible(True)
                self.content.setVisible(False)
                return

            self.empty_label.setVisible(False)
            self.content.setVisible(True)

            spec = WIDGET_CATALOG.get(element.widget_type)
            _set_line_text_if_changed(self.name_edit, element.name)
            tname = spec.display_name if spec else element.widget_type
            self.type_uid_label.setText(f"{tname}  •  #{element.num_id} ({element.id})")
            self.visible_chk.setChecked(element.visible)
            self.locked_chk.setChecked(element.locked)

            self.mode_combo.setCurrentText(element.sizing_mode)
            if element.sizing_mode == "dynamic":
                for sp in (self.x_spin, self.y_spin, self.w_spin, self.h_spin):
                    sp.setSuffix("%")
                self.x_spin.setValue(element.rx * 100.0)
                self.y_spin.setValue(element.ry * 100.0)
                self.w_spin.setValue(element.rw * 100.0)
                self.h_spin.setValue(element.rh * 100.0)
            else:
                for sp in (self.x_spin, self.y_spin, self.w_spin, self.h_spin):
                    sp.setSuffix("px")
                self.x_spin.setValue(element.x)
                self.y_spin.setValue(element.y)
                self.w_spin.setValue(element.w)
                self.h_spin.setValue(element.h)

            if layout and element.id in layout.rects:
                r = layout.rects[element.id]
                self.resolved_lbl.setText(f"{r.x:.0f},{r.y:.0f} ({r.w:.0f}×{r.h:.0f}px)")
            else:
                self.resolved_lbl.setText("-")

            self.anchor_combo.setCurrentText(element.anchor)
            self.aspect_chk.setChecked(element.lock_aspect)
            self.min_w_spin.setValue(element.min_w)
            self.min_h_spin.setValue(element.min_h)

            self.buf_override_chk.setChecked(element.buffer_override is not None)
            self.buf_spin.setEnabled(element.buffer_override is not None)
            self.buf_spin.setValue(screen.effective_buffer(element))

            is_cnt = element.is_container
            for w in self.container_rows:
                w.setEnabled(is_cnt)
            self.padding_spin.setValue(element.padding)
            self.layout_hint_combo.setCurrentText(element.layout_hint)
            self.gap_spin.setValue(element.gap)

            parent_el = screen.get_element(element.parent_id)
            self.tab_idx_spin.setEnabled(bool(parent_el and parent_el.widget_type == "tab_container"))
            self.tab_idx_spin.setValue(element.tab_index)

            is_tab_cnt = element.widget_type == "tab_container"
            self.tabs_edit.setEnabled(is_tab_cnt)
            self.active_tab_spin.setEnabled(is_tab_cnt)
            if is_tab_cnt:
                tabs = list(element.props.get("tabs", ["Tab 1", "Tab 2"]))
                _set_line_text_if_changed(self.tabs_edit, ", ".join(str(t) for t in tabs))
                self.active_tab_spin.setMaximum(max(0, len(tabs) - 1))
                self.active_tab_spin.setValue(int(element.props.get("active_tab", 0)))
            else:
                _set_line_text_if_changed(self.tabs_edit, "")
                self.active_tab_spin.setValue(0)

            _set_line_text_if_changed(self.text_edit, str(element.props.get("text", "")))
            _set_line_text_if_changed(self.placeholder_edit, str(element.props.get("placeholder", "")))
            self.value_spin.setValue(int(element.props.get("value", 50)))
            self.checked_chk.setChecked(bool(element.props.get("checked", True)))
            opts = element.props.get("options", [])
            _set_line_text_if_changed(self.options_edit, ", ".join(str(o) for o in opts))
            self.font_spin.setValue(int(element.props.get("font_size", 11)))
            self.align_combo.setCurrentText(str(element.props.get("text_align", "left")))
            self.orient_combo.setCurrentText(str(element.props.get("orientation", "horizontal")))
            _set_line_text_if_changed(self.image_path_edit, str(element.props.get("image_path", "")))
            items = element.props.get("items", [])
            _set_line_text_if_changed(self.items_edit, ", ".join(str(x) for x in items))
            self.sel_idx_spin.setValue(int(element.props.get("selected_index", 0)))
            self.vis_rows_spin.setValue(int(element.props.get("visible_rows", 4)))
            self.cols_spin.setValue(int(element.props.get("cols", 4)))
            self.rows_spin.setValue(int(element.props.get("rows", 3)))
            self._refresh_color_swatches(element)

            self.state_combo.setCurrentText(element.state)
            self.focus_spin.setValue(0 if element.focus_order is None else int(element.focus_order))
            self.nav_combo.clear()
            self.nav_combo.addItem("")
            for s in all_screens:
                self.nav_combo.addItem(s.name)
            self.nav_combo.setCurrentText(element.navigates_to)
            _set_plain_text_if_changed(self.notes_edit, element.ai_notes)
        finally:
            self._updating = False

    def populate_markup(self, screen: Screen, layer: Optional[MarkupLayer]) -> None:
        self._updating = True
        try:
            self._screen = screen
            self._element = None
            self._markup_layer = layer
            self.content.setVisible(False)
            if layer is None:
                self.empty_label.setVisible(True)
                self.markup_content.setVisible(False)
                return
            self.empty_label.setVisible(False)
            self.markup_content.setVisible(True)
            _set_line_text_if_changed(self.mk_name_edit, layer.name)
            self.mk_color_btn.setStyleSheet(f"border-left: 8px solid {layer.color};")
            self.mk_vis_chk.setChecked(layer.visible)
            self.mk_lock_chk.setChecked(layer.locked)
            self.mk_strokes_lbl.setText(f"{len(layer.strokes)} stroke(s)")
            bbox = layer.bounding_box()
            self.mk_bbox_lbl.setText(
                f"{bbox.x:.0f},{bbox.y:.0f} ({bbox.w:.0f}×{bbox.h:.0f}px)" if bbox else "-"
            )
            _set_plain_text_if_changed(self.mk_notes_edit, layer.ai_notes)
        finally:
            self._updating = False

    # ------------------------------------------------------------------
    # Element handlers
    # ------------------------------------------------------------------

    def _emit(self, desc: str, merge_id: int = -1) -> None:
        if not self._updating and self._element is not None:
            self.property_edited.emit(desc, merge_id)

    def _set_attr(self, attr: str, val, desc: str, merge_id: int) -> None:
        if self._updating or self._element is None:
            return
        setattr(self._element, attr, val)
        self._emit(desc, merge_id)

    def _set_prop(self, key: str, val, desc: str, merge_id: int) -> None:
        if self._updating or self._element is None:
            return
        self._element.props[key] = val
        self._emit(desc, merge_id)

    def _on_mode_changed(self, mode: str) -> None:
        if self._updating or self._element is None or self._screen is None:
            return
        convert_sizing_mode(self._screen, self._element.id, mode)
        self._emit("Switch Sizing Mode", -1)

    def _on_geom_changed(self, field: str, val: float) -> None:
        if self._updating or self._element is None or self._screen is None:
            return
        el = self._element
        p_rect = (
            parent_content_rect_for(self._screen, self._layout, el.parent_id)
            if self._layout
            else Rect(0, 0, self._screen.width, self._screen.height)
        )
        pw = max(1.0, p_rect.w)
        ph = max(1.0, p_rect.h)
        if el.sizing_mode == "dynamic":
            ratio = val / 100.0
            if field == "x":
                el.rx, el.x = ratio, ratio * pw
            elif field == "y":
                el.ry, el.y = ratio, ratio * ph
            elif field == "w":
                el.rw = max(0.01, ratio)
                el.w = el.rw * pw
            elif field == "h":
                el.rh = max(0.01, ratio)
                el.h = el.rh * ph
        else:
            if field == "x":
                el.x, el.rx = val, val / pw
            elif field == "y":
                el.y, el.ry = val, val / ph
            elif field == "w":
                el.w = max(4.0, val)
                el.rw = el.w / pw
            elif field == "h":
                el.h = max(4.0, val)
                el.rh = el.h / ph
        if el.h > 0:
            el.aspect_ratio = el.w / el.h
        self._emit("Edit Geometry", 15)

    def _on_buf_override_toggled(self, checked: bool) -> None:
        if self._updating or self._element is None:
            return
        self.buf_spin.setEnabled(checked)
        self._element.buffer_override = self.buf_spin.value() if checked else None
        self._emit("Toggle Buffer Override", -1)

    def _on_buf_spin_changed(self, val: float) -> None:
        if self._updating or self._element is None:
            return
        if self.buf_override_chk.isChecked():
            self._element.buffer_override = float(val)
            self._emit("Edit Buffer Override", 30)

    def _on_tabs_edited(self) -> None:
        if self._updating or self._element is None:
            return
        tabs = [t.strip() for t in self.tabs_edit.text().split(",") if t.strip()] or ["Tab 1"]
        self._element.props["tabs"] = tabs
        cur = int(self._element.props.get("active_tab", 0))
        self._element.props["active_tab"] = min(cur, len(tabs) - 1)
        self._emit("Edit Tabs", -1)

    def _on_active_tab_changed(self, val: int) -> None:
        self._set_prop("active_tab", int(val), "Switch Active Tab", -1)

    def _on_options_edited(self) -> None:
        if self._updating or self._element is None:
            return
        opts = [o.strip() for o in self.options_edit.text().split(",") if o.strip()]
        self._element.props["options"] = opts
        if opts and not self._element.props.get("text"):
            self._element.props["text"] = opts[0]
        self._emit("Edit Dropdown Options", -1)

    def _pick_accent_color(self) -> None:
        if self._element is None:
            return
        col = QColorDialog.getColor(QColor(self._element.accent_color()), self, "Choose Accent Color")
        if col.isValid():
            self._element.props["accent_color"] = col.name()
            self.color_btn.setStyleSheet(f"border-left: 6px solid {col.name()};")
            self._emit("Change Accent Color", -1)

    def _reset_accent_color(self) -> None:
        if self._element is None:
            return
        self._element.props.pop("accent_color", None)
        self._refresh_color_swatches(self._element)
        self._emit("Reset Accent Color", -1)

    def _pick_prop_color(self, key: str, title: str) -> None:
        if self._element is None:
            return
        cur = str(self._element.props.get(key) or self._element.accent_color())
        col = QColorDialog.getColor(QColor(cur), self, title)
        if col.isValid():
            self._element.props[key] = col.name()
            self._refresh_color_swatches(self._element)
            self._emit(f"Change {title}", -1)

    def _reset_all_colors(self) -> None:
        if self._element is None:
            return
        for k in ("accent_color", "bg_color", "border_color", "text_color"):
            self._element.props.pop(k, None)
        self._refresh_color_swatches(self._element)
        self._emit("Reset Colors", -1)

    def _refresh_color_swatches(self, el: UIElement) -> None:
        bg = str(el.props.get("bg_color") or "#1E293B")
        bdr = str(el.props.get("border_color") or el.accent_color())
        txt = str(el.props.get("text_color") or "#F8FAFC")
        self.bg_color_btn.setStyleSheet(f"border-left: 6px solid {bg};")
        self.border_color_btn.setStyleSheet(f"border-left: 6px solid {bdr};")
        self.text_color_btn.setStyleSheet(f"border-left: 6px solid {txt};")

    def _browse_image_path(self) -> None:
        if self._element is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Graphic Image", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*)"
        )
        if path:
            self.image_path_edit.setText(path)
            self._set_prop("image_path", path, "Set Image Path", -1)

    def _on_items_edited(self) -> None:
        if self._updating or self._element is None:
            return
        items = [x.strip() for x in self.items_edit.text().split(",") if x.strip()]
        self._element.props["items"] = items
        self._emit("Edit List Items", -1)

    def _on_focus_order_changed(self, val: int) -> None:
        if self._updating or self._element is None:
            return
        self._element.focus_order = None if val <= 0 else int(val)
        self._emit("Edit Focus Order", 51)

    def _on_notes_changed(self) -> None:
        if self._updating or self._element is None:
            return
        self._element.ai_notes = self.notes_edit.toPlainText()
        self._emit("Edit AI Notes", 55)

    # ------------------------------------------------------------------
    # Markup layer handlers
    # ------------------------------------------------------------------

    def _emit_mk(self, desc: str, merge_id: int = -1) -> None:
        if not self._updating and self._markup_layer is not None:
            self.markup_edited.emit(desc, merge_id)

    def _on_mk_name_edited(self, text: str) -> None:
        if self._updating or self._markup_layer is None:
            return
        self._markup_layer.name = text
        self._emit_mk("Rename Markup Layer", 60)

    def _pick_markup_color(self) -> None:
        if self._markup_layer is None:
            return
        col = QColorDialog.getColor(QColor(self._markup_layer.color), self, "Choose Markup Layer Color")
        if col.isValid():
            self._markup_layer.color = col.name()
            self.mk_color_btn.setStyleSheet(f"border-left: 8px solid {col.name()};")
            self._emit_mk("Change Markup Color", -1)

    def _on_mk_vis_toggled(self, v: bool) -> None:
        if self._updating or self._markup_layer is None:
            return
        self._markup_layer.visible = bool(v)
        self._emit_mk("Toggle Markup Visibility", -1)

    def _on_mk_lock_toggled(self, v: bool) -> None:
        if self._updating or self._markup_layer is None:
            return
        self._markup_layer.locked = bool(v)
        self._emit_mk("Toggle Markup Lock", -1)

    def _on_mk_clear(self) -> None:
        if self._markup_layer is not None:
            self.markup_clear_requested.emit(self._markup_layer.id)

    def _on_mk_notes_changed(self) -> None:
        if self._updating or self._markup_layer is None:
            return
        self._markup_layer.ai_notes = self.mk_notes_edit.toPlainText()
        self._emit_mk("Edit Markup Notes", 65)
