"""Main desktop window for Simple UI layout planner."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Optional

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabBar,
    QToolBar,
    QToolButton,
    QUndoStack,
    QVBoxLayout,
    QWidget,
)

from simple_ui.canvas.canvas_widget import CanvasWidget
from simple_ui.commands.undo_commands import SnapshotCommand
from simple_ui.exporters.ai_bundle import build_concise_ai_prompt
from simple_ui.exporters.png_exporter import render_screen_image
from simple_ui.importers import import_ui_file
from simple_ui.model.buffer_engine import BufferReport
from simple_ui.model.combos import (
    BUILTIN_COMBOS,
    ComboDefinition,
    create_combo_from_selection,
    load_user_combos,
    save_user_combos,
)
from simple_ui.model.presets import DEVICE_PRESETS, WIDGET_CATALOG, get_preset_by_name
from simple_ui.model.schema import (
    Project,
    Rect,
    Screen,
    apply_preset_to_screen,
    create_element,
    new_uid,
    reparent_element,
    resolve_layout,
    set_element_abs_rect,
)
from simple_ui.ui.export_dialog import ExportDialog
from simple_ui.ui.hierarchy_panel import HierarchyPanel
from simple_ui.ui.palette_panel import PalettePanel
from simple_ui.ui.properties_panel import PropertiesPanel, default_ui_prefs_path

MAX_RECENT_FILES = 10
QUICK_TOOL_CATALOG: list[tuple[str, str, str]] = [
    ("ai_view", "AI View", "Toggle AI annotation overlay (A)"),
    ("focus_order", "Focus", "Toggle D-Pad focus arrows"),
    ("safe_zone", "Safe", "Toggle mobile/screen safe zone"),
    ("markup_pen", "✎ Pen", "Freehand markup pen (P)"),
    ("markup_line", "╱ Line", "Straight markup line (L)"),
    ("markup_arrow", "➔ Arrow", "Markup arrow"),
    ("markup_box", "▢ Box", "Markup box outline (R)"),
    ("markup_eraser", "⌫ Eraser", "Markup eraser"),
    ("btn", "BTN", "Place Button"),
    ("label", "LBL", "Place Label"),
    ("container", "CNT", "Place Container"),
    ("graphic", "GFX", "Place Graphic"),
    ("stepper", "STP", "Place Stepper"),
    ("listbox", "LST", "Place List Box"),
    ("slot_grid", "GRD", "Place Slot Grid"),
]
DEFAULT_QUICK_TOOLS = ["ai_view"]


class _CompactDockTitle(QLabel):
    """Dock title label that never blocks narrow 1-column dock collapse."""

    def minimumSizeHint(self) -> QSize:
        sh = super().minimumSizeHint()
        return QSize(0, sh.height())


class MainWindow(QMainWindow):
    """Top-level Simple UI desktop IDE window."""

    def __init__(self, user_combos_path=None, ui_prefs_path=None) -> None:
        super().__init__()
        self.setWindowTitle("Simple UI — Layout Planner")
        self.resize(1380, 860)

        self.project = Project(name="Untitled Layout")
        self._baseline_project: Project = Project.from_dict(self.project.to_dict())
        self.current_file: Optional[str] = None
        self._user_combos_path = user_combos_path
        self._ui_prefs_path: Path = Path(ui_prefs_path) if ui_prefs_path else default_ui_prefs_path()
        self.recent_files: list[str] = []
        self.quick_tools: list[str] = list(DEFAULT_QUICK_TOOLS)
        self._load_app_prefs()
        self.user_combos: list[ComboDefinition] = load_user_combos(self._user_combos_path)
        self._clipboard: list[dict[str, Any]] = []
        self.undo_stack = QUndoStack(self)
        self._syncing_toolbar = False
        self._prop_before_state: Optional[dict[str, Any]] = None
        self._prop_before_sel: list[str] = []

        # --- Central area: Screen tabs + Canvas ---
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        scr_bar_row = QHBoxLayout()
        scr_bar_row.setContentsMargins(6, 4, 6, 0)
        self.screen_tabs = QTabBar()
        self.screen_tabs.setExpanding(False)
        self.screen_tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.screen_tabs.currentChanged.connect(self._on_screen_tab_changed)
        self.screen_tabs.tabBarDoubleClicked.connect(self._rename_screen_tab)
        self.screen_tabs.customContextMenuRequested.connect(self._screen_tab_menu)
        scr_bar_row.addWidget(self.screen_tabs, 1)

        add_scr_btn = QPushButton("+ Screen")
        add_scr_btn.clicked.connect(self._add_screen)
        scr_bar_row.addWidget(add_scr_btn)
        central_layout.addLayout(scr_bar_row)

        self.canvas = CanvasWidget(
            get_screen=lambda: self.project.active_screen,
            capture_state=self._capture_state,
        )
        self.canvas.selection_changed.connect(self._on_canvas_selection_changed)
        self.canvas.layout_mutated.connect(self._on_canvas_mutated)
        self.canvas.viewport_resized.connect(self._on_viewport_resized)
        self.canvas.cursor_moved.connect(self._on_cursor_moved)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        self.canvas.tool_changed.connect(self._on_tool_changed)
        self.canvas.buffer_updated.connect(self._on_buffer_updated)
        self.canvas.context_menu_requested.connect(self._on_canvas_context_menu)
        central_layout.addWidget(self.canvas, 1)
        self.setCentralWidget(central)

        # --- Left Dock: Palette ---
        self.palette_panel = PalettePanel(prefs_path=self._ui_prefs_path)
        self.palette_panel.element_tool_selected.connect(self._on_palette_tool)
        self.palette_panel.element_double_clicked.connect(self._on_palette_dbl)
        self.palette_panel.combo_tool_selected.connect(self._on_combo_tool)
        self.palette_panel.combo_double_clicked.connect(self._on_combo_dbl)
        self.palette_panel.save_combo_requested.connect(self._save_selection_as_combo)
        self.palette_panel.delete_combo_requested.connect(self._delete_user_combo)
        self.palette_panel.markup_tool_selected.connect(self._on_palette_tool)
        self.palette_panel.markup_color_changed.connect(self._on_markup_color_changed)
        self.palette_panel.markup_width_changed.connect(self._on_markup_width_changed)
        self.palette_panel.snap_width_requested.connect(self._on_palette_snap_width)
        left_dock = QDockWidget("Tools", self)
        left_dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        left_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        dock_title = _CompactDockTitle("Tools")
        dock_title.setStyleSheet(
            "background-color: #20242C; color: #94A3B8; font-size: 7.5pt; font-weight: bold; "
            "padding: 3px 4px; border-bottom: 1px solid #2E333E;"
        )
        dock_title.setMinimumWidth(0)
        dock_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        left_dock.setTitleBarWidget(dock_title)
        left_dock.setMinimumWidth(42)
        left_dock.setWidget(self.palette_panel)
        self.left_dock = left_dock
        self.addDockWidget(Qt.LeftDockWidgetArea, left_dock)

        # --- Right Docks: Hierarchy + Properties ---
        self.hierarchy_panel = HierarchyPanel()
        self.hierarchy_panel.selection_changed.connect(self._on_tree_selection_changed)
        self.hierarchy_panel.markup_selected.connect(self._on_tree_markup_selected)
        self.hierarchy_panel.reparent_requested.connect(self._on_reparent_requested)
        self.hierarchy_panel.toggle_visible_requested.connect(self._on_toggle_visible)
        self.hierarchy_panel.toggle_locked_requested.connect(self._on_toggle_locked)
        self.hierarchy_panel.toggle_markup_visible_requested.connect(self._on_toggle_markup_visible)
        self.hierarchy_panel.toggle_markup_locked_requested.connect(self._on_toggle_markup_locked)
        self.hierarchy_panel.context_action.connect(self._on_hierarchy_context)
        self.hierarchy_panel.markup_context_action.connect(self._on_markup_context)
        hier_dock = QDockWidget("Hierarchy", self)
        hier_dock.setWidget(self.hierarchy_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, hier_dock)

        self.properties_panel = PropertiesPanel(prefs_path=ui_prefs_path)
        self.properties_panel.property_edited.connect(self._on_property_edited)
        self.properties_panel.markup_edited.connect(self._on_markup_edited)
        self.properties_panel.markup_clear_requested.connect(self._on_markup_clear)
        prop_dock = QDockWidget("Properties", self)
        prop_dock.setWidget(self.properties_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, prop_dock)

        self.resizeDocks([left_dock, hier_dock, prop_dock], [204, 340, 340], Qt.Horizontal)
        self.resizeDocks([hier_dock, prop_dock], [280, 480], Qt.Vertical)

        # --- Menus, Toolbar, Status Bar ---
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()

        self._refresh_combos()
        self._rebuild_screen_tabs()
        self._sync_toolbar_from_screen()
        self._full_refresh()
        self._capture_prop_baseline()
        QTimer.singleShot(50, self.canvas.fit_to_view)

    # ------------------------------------------------------------------
    # State snapshot & Undo/Redo
    # ------------------------------------------------------------------

    def _capture_state(self) -> dict[str, Any]:
        return self.project.to_dict()

    def _capture_prop_baseline(self) -> None:
        self._prop_before_state = self._capture_state()
        self._prop_before_sel = list(self.canvas.selected_ids)

    def _apply_state(self, state_dict: dict[str, Any], sel_ids: list[str]) -> None:
        self.project = Project.from_dict(state_dict)
        self._rebuild_screen_tabs()
        self._sync_toolbar_from_screen()
        self.canvas.set_selection(sel_ids, emit=False)
        self._full_refresh()
        self._capture_prop_baseline()

    def _push_undo(self, desc: str, before_state: dict[str, Any], before_sel: list[str], merge_id: int = -1) -> None:
        after_state = self._capture_state()
        after_sel = list(self.canvas.selected_ids)
        cmd = SnapshotCommand(desc, before_state, after_state, before_sel, after_sel, self._apply_state, merge_id=merge_id)
        self.undo_stack.push(cmd)
        self._capture_prop_baseline()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_menus(self) -> None:
        mb = self.menuBar()

        # File
        file_menu = mb.addMenu("&File")
        self._add_action(file_menu, "New Project", self._new_project, "Ctrl+N")
        self._add_action(file_menu, "Open Layout (.sui.json)...", self._open_project, "Ctrl+O")
        self.recent_menu = file_menu.addMenu("Open &Recent")
        self._rebuild_recent_menu()
        self._add_action(file_menu, "Save Layout", self._save_project, "Ctrl+S")
        self._add_action(file_menu, "Save Layout As...", self._save_project_as, "Ctrl+Shift+S")
        file_menu.addSeparator()
        self._add_action(file_menu, "Import Existing UI...", self._import_ui, "Ctrl+I")
        self._add_action(file_menu, "Share with AI...", self._open_export_dialog, "Ctrl+E")
        file_menu.addSeparator()
        self._add_action(file_menu, "Quit", self.close, "Ctrl+Q")

        # Edit
        edit_menu = mb.addMenu("&Edit")
        undo_act = self.undo_stack.createUndoAction(self, "&Undo")
        undo_act.setShortcut(QKeySequence("Ctrl+Z"))
        redo_act = self.undo_stack.createRedoAction(self, "&Redo")
        redo_act.setShortcut(QKeySequence("Ctrl+Y"))
        edit_menu.addAction(undo_act)
        edit_menu.addAction(redo_act)
        edit_menu.addSeparator()
        self._add_action(edit_menu, "Copy", self._copy_selection, "Ctrl+C")
        self._add_action(edit_menu, "Paste", self._paste_clipboard, "Ctrl+V")
        self._add_action(edit_menu, "Duplicate", self._duplicate_selection, "Ctrl+D")
        self._add_action(edit_menu, "Delete", self._delete_selection, "Delete")
        self._add_action(edit_menu, "Select All", self._select_all, "Ctrl+A")

        # Arrange
        arr_menu = mb.addMenu("&Arrange")
        for label, mode in [
            ("Align Left", "left"),
            ("Align Center H", "cx"),
            ("Align Right", "right"),
            ("Align Top", "top"),
            ("Align Middle V", "cy"),
            ("Align Bottom", "bottom"),
        ]:
            self._add_action(arr_menu, label, lambda m=mode: self._align_selection(m))
        arr_menu.addSeparator()
        self._add_action(arr_menu, "Bring to Front", lambda: self._reorder_z("front"))
        self._add_action(arr_menu, "Send to Back", lambda: self._reorder_z("back"))

        # View
        view_menu = mb.addMenu("&View")
        self._add_action(view_menu, "Zoom In", lambda: self.canvas.set_zoom(self.canvas.zoom * 1.2), "Ctrl++")
        self._add_action(view_menu, "Zoom Out", lambda: self.canvas.set_zoom(self.canvas.zoom / 1.2), "Ctrl+-")
        self._add_action(view_menu, "Fit to View", self.canvas.fit_to_view, "0")
        self._add_action(view_menu, "100% Zoom", lambda: self.canvas.set_zoom(1.0), "1")
        view_menu.addSeparator()
        self._add_action(view_menu, "Toggle Grid", lambda: self._toggle_screen_flag("show_grid"), "G")
        self._add_action(view_menu, "Toggle Buffer Glow", lambda: self._toggle_screen_flag("buffer_enabled"), "B")
        self._add_action(view_menu, "Toggle AI Annotations", self._toggle_ai_overlay, "A")
        self._add_action(view_menu, "Toggle Focus Order", self._toggle_focus_order)
        self._add_action(view_menu, "Toggle Safe Zone", lambda: self._toggle_screen_flag("show_safe_zone"))
        view_menu.addSeparator()
        self._add_action(view_menu, "Markup Pen", lambda: self._on_palette_tool("markup_pen"), "P")
        self._add_action(view_menu, "Markup Line", lambda: self._on_palette_tool("markup_line"), "L")
        self._add_action(view_menu, "Markup Box", lambda: self._on_palette_tool("markup_box"), "R")

        # Combos
        cmb_menu = mb.addMenu("&Combos")
        self._add_action(cmb_menu, "Save Selection as Combo...", self._save_selection_as_combo)

    def _add_action(self, menu: QMenu, text: str, slot, shortcut: Optional[str] = None) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _make_ribbon_group(self, title: str) -> tuple[QFrame, QHBoxLayout]:
        frame = QFrame()
        frame.setObjectName("ribbonGroup")
        vl = QVBoxLayout(frame)
        vl.setContentsMargins(6, 3, 6, 2)
        vl.setSpacing(1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        vl.addLayout(row)
        lbl = QLabel(title.upper())
        lbl.setObjectName("ribbonTitle")
        lbl.setAlignment(Qt.AlignCenter)
        vl.addWidget(lbl)
        return frame, row

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main Ribbon")
        tb.setMovable(False)
        self.addToolBar(tb)

        container = QWidget()
        rl = QHBoxLayout(container)
        rl.setContentsMargins(4, 2, 4, 2)
        rl.setSpacing(6)
        tb.addWidget(container)

        # 1. Canvas section
        g_canvas, c_row = self._make_ribbon_group("Canvas")
        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(168)
        for p in DEVICE_PRESETS:
            self.preset_combo.addItem(p.label, p.name)
        self.preset_combo.addItem("Custom", "Custom")
        self.preset_combo.currentIndexChanged.connect(self._on_preset_selected)
        c_row.addWidget(self.preset_combo)

        self.vp_w_spin = QSpinBox()
        self.vp_w_spin.setRange(64, 4096)
        self.vp_w_spin.setSuffix("px")
        self.vp_w_spin.valueChanged.connect(self._on_vp_spin_changed)
        c_row.addWidget(self.vp_w_spin)
        c_row.addWidget(QLabel("×"))
        self.vp_h_spin = QSpinBox()
        self.vp_h_spin.setRange(64, 4096)
        self.vp_h_spin.setSuffix("px")
        self.vp_h_spin.valueChanged.connect(self._on_vp_spin_changed)
        c_row.addWidget(self.vp_h_spin)

        rot_btn = QToolButton()
        rot_btn.setText("↻")
        rot_btn.setToolTip("Rotate canvas orientation")
        rot_btn.clicked.connect(self._rotate_canvas)
        c_row.addWidget(rot_btn)
        rl.addWidget(g_canvas)

        # 2. Sizing Mode section
        g_mode, m_row = self._make_ribbon_group("Mode")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Static (px)", "static")
        self.mode_combo.addItem("Dynamic (%)", "dynamic")
        self.mode_combo.currentIndexChanged.connect(self._on_default_mode_changed)
        m_row.addWidget(self.mode_combo)
        rl.addWidget(g_mode)

        # 3. Buffer section
        g_buf, b_row = self._make_ribbon_group("Buffer")
        self.buf_toggle_btn = QToolButton()
        self.buf_toggle_btn.setText("Glow")
        self.buf_toggle_btn.setToolTip("Toggle buffer spacing glow (B)")
        self.buf_toggle_btn.setCheckable(True)
        self.buf_toggle_btn.setChecked(True)
        self.buf_toggle_btn.toggled.connect(self._on_buf_toggled)
        b_row.addWidget(self.buf_toggle_btn)

        self.buf_spin = QDoubleSpinBox()
        self.buf_spin.setRange(0, 120)
        self.buf_spin.setDecimals(0)
        self.buf_spin.setSuffix("px")
        self.buf_spin.setValue(10)
        self.buf_spin.valueChanged.connect(self._on_global_buffer_changed)
        b_row.addWidget(self.buf_spin)

        self.snap_buf_btn = QToolButton()
        self.snap_buf_btn.setText("Snap")
        self.snap_buf_btn.setToolTip("Snap-to-buffer boundary while dragging")
        self.snap_buf_btn.setCheckable(True)
        self.snap_buf_btn.setChecked(True)
        self.snap_buf_btn.toggled.connect(lambda v: self._set_screen_attr("snap_to_buffer", bool(v)))
        b_row.addWidget(self.snap_buf_btn)

        self.spacing_pill = QLabel("✓ OK")
        self.spacing_pill.setStyleSheet(
            "background-color: #064E3B; color: #A7F3D0; border-radius: 4px; padding: 2px 6px; font-weight: bold;"
        )
        b_row.addWidget(self.spacing_pill)
        rl.addWidget(g_buf)

        # 4. Customizable Quick Tools section
        g_quick, q_row = self._make_ribbon_group("Quick Tools")
        self._quick_host = QWidget()
        self._quick_layout = QHBoxLayout(self._quick_host)
        self._quick_layout.setContentsMargins(0, 0, 0, 0)
        self._quick_layout.setSpacing(3)
        q_row.addWidget(self._quick_host)
        self._quick_buttons: dict[str, QToolButton] = {}
        self.ai_btn = QToolButton()  # kept synced for menu shortcut A
        self.ai_btn.setCheckable(True)
        self.ai_btn.toggled.connect(self._on_ai_btn_toggled)
        self.ai_btn.setVisible(False)
        q_row.addWidget(self.ai_btn)

        self.quick_cfg_btn = QToolButton()
        self.quick_cfg_btn.setText("⚙")
        self.quick_cfg_btn.setToolTip("Customize Quick Tools")
        self.quick_cfg_btn.clicked.connect(self._open_quick_tools_menu)
        q_row.addWidget(self.quick_cfg_btn)
        rl.addWidget(g_quick)
        self._rebuild_quick_tools()

        # 5. AI Handoff section
        g_ai, a_row = self._make_ribbon_group("AI")
        copy_prompt_btn = QToolButton()
        copy_prompt_btn.setText("Copy Prompt")
        copy_prompt_btn.setToolTip("Copy concise diff & markup notes to clipboard")
        copy_prompt_btn.clicked.connect(self._quick_copy_prompt)
        a_row.addWidget(copy_prompt_btn)

        copy_img_btn = QToolButton()
        copy_img_btn.setText("Copy Image")
        copy_img_btn.setToolTip("Copy clean + markup PNG image to clipboard")
        copy_img_btn.clicked.connect(self._quick_copy_image)
        a_row.addWidget(copy_img_btn)

        share_btn = QPushButton("AI Share...")
        share_btn.setObjectName("primaryBtn")
        share_btn.clicked.connect(self._open_export_dialog)
        a_row.addWidget(share_btn)
        rl.addWidget(g_ai)

        rl.addStretch(1)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self.coord_lbl = QLabel("0, 0 px")
        self.zoom_lbl = QLabel("100%")
        self.sel_lbl = QLabel("0 selected")
        self.tool_lbl = QLabel("Tool: Select")
        for w in (self.tool_lbl, self.sel_lbl, self.zoom_lbl, self.coord_lbl):
            sb.addPermanentWidget(w)

    # ------------------------------------------------------------------
    # Refresh & Sync
    # ------------------------------------------------------------------

    def _refresh_combos(self) -> None:
        self.palette_panel.set_combos(list(BUILTIN_COMBOS) + list(self.user_combos))

    def _rebuild_screen_tabs(self) -> None:
        self.screen_tabs.blockSignals(True)
        while self.screen_tabs.count() > 0:
            self.screen_tabs.removeTab(0)
        active_idx = 0
        for i, s in enumerate(self.project.screens):
            self.screen_tabs.addTab(s.name)
            if s.id == self.project.active_screen_id:
                active_idx = i
        self.screen_tabs.setCurrentIndex(active_idx)
        self.screen_tabs.blockSignals(False)

    def _sync_toolbar_from_screen(self) -> None:
        self._syncing_toolbar = True
        try:
            scr = self.project.active_screen
            idx = self.preset_combo.findData(scr.preset_name)
            self.preset_combo.setCurrentIndex(idx if idx >= 0 else self.preset_combo.findData("Custom"))
            self.vp_w_spin.setValue(scr.width)
            self.vp_h_spin.setValue(scr.height)
            midx = self.mode_combo.findData(scr.default_sizing_mode)
            self.mode_combo.setCurrentIndex(midx if midx >= 0 else 0)
            self.buf_toggle_btn.setChecked(scr.buffer_enabled)
            self.buf_spin.setValue(scr.global_buffer)
            self.snap_buf_btn.setChecked(scr.snap_to_buffer)
        finally:
            self._syncing_toolbar = False

    def _full_refresh(self) -> None:
        scr = self.project.active_screen
        report = self.canvas.refresh()
        layout = self.canvas.get_layout()
        self.hierarchy_panel.rebuild(scr, self.canvas.selected_ids, report, self.canvas.selected_markup_id)
        if self.canvas.selected_markup_id:
            layer = scr.get_markup_layer(self.canvas.selected_markup_id)
            self.properties_panel.populate_markup(scr, layer)
            self.sel_lbl.setText("1 markup layer")
        else:
            sel_el = scr.get_element(self.canvas.selected_ids[0]) if len(self.canvas.selected_ids) == 1 else None
            self.properties_panel.populate(scr, sel_el, layout, self.project.screens)
            self.sel_lbl.setText(f"{len(self.canvas.selected_ids)} selected")

    # ------------------------------------------------------------------
    # Slots: Toolbar & Screen Tabs
    # ------------------------------------------------------------------

    def _on_preset_selected(self, idx: int) -> None:
        if self._syncing_toolbar:
            return
        pname = str(self.preset_combo.itemData(idx))
        if pname == "Custom":
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        if apply_preset_to_screen(self.project.active_screen, pname):
            self._sync_toolbar_from_screen()
            self._full_refresh()
            self.canvas.fit_to_view()
            self._push_undo(f"Preset: {pname}", before, before_sel)

    def _on_vp_spin_changed(self) -> None:
        if self._syncing_toolbar:
            return
        scr = self.project.active_screen
        scr.width = self.vp_w_spin.value()
        scr.height = self.vp_h_spin.value()
        scr.preset_name = "Custom"
        self._full_refresh()

    def _rotate_canvas(self) -> None:
        scr = self.project.active_screen
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        scr.width, scr.height = scr.height, scr.width
        st, sr, sb, sl = scr.safe_margins
        scr.safe_margins = (sl, st, sr, sb)
        self._sync_toolbar_from_screen()
        self._full_refresh()
        self.canvas.fit_to_view()
        self._push_undo("Rotate Canvas", before, before_sel)

    def _on_default_mode_changed(self, idx: int) -> None:
        if self._syncing_toolbar:
            return
        self.project.active_screen.default_sizing_mode = str(self.mode_combo.itemData(idx))

    def _on_buf_toggled(self, checked: bool) -> None:
        if self._syncing_toolbar:
            return
        self.project.active_screen.buffer_enabled = bool(checked)
        self._full_refresh()

    def _on_global_buffer_changed(self, val: float) -> None:
        if self._syncing_toolbar:
            return
        self.project.active_screen.global_buffer = float(val)
        self._full_refresh()

    def _set_screen_attr(self, attr: str, val: Any) -> None:
        setattr(self.project.active_screen, attr, val)
        self._full_refresh()

    def _toggle_screen_flag(self, attr: str) -> None:
        scr = self.project.active_screen
        setattr(scr, attr, not bool(getattr(scr, attr)))
        self._sync_toolbar_from_screen()
        self._full_refresh()

    def _toggle_ai_overlay(self) -> None:
        self.ai_btn.setChecked(not self.ai_btn.isChecked())

    def _on_ai_btn_toggled(self, checked: bool) -> None:
        self.canvas.show_ai_annotations = bool(checked)
        self.canvas.update()

    def _toggle_focus_order(self) -> None:
        self.canvas.show_focus_order = not self.canvas.show_focus_order
        self.canvas.update()

    def _add_screen(self) -> None:
        cur = self.project.active_screen
        name, ok = QInputDialog.getText(self, "New Screen", "Screen Name:", text=f"Screen {len(self.project.screens) + 1}")
        if not ok or not name.strip():
            return
        scr = Screen(
            name=name.strip(),
            width=cur.width,
            height=cur.height,
            preset_name=cur.preset_name,
            default_sizing_mode=cur.default_sizing_mode,
            global_buffer=cur.global_buffer,
            safe_margins=cur.safe_margins,
            show_safe_zone=cur.show_safe_zone,
        )
        self.project.screens.append(scr)
        self.project.active_screen_id = scr.id
        self.canvas.set_selection([], emit=False)
        self._rebuild_screen_tabs()
        self._sync_toolbar_from_screen()
        self._full_refresh()
        self.canvas.fit_to_view()

    def _on_screen_tab_changed(self, idx: int) -> None:
        if 0 <= idx < len(self.project.screens):
            self.project.active_screen_id = self.project.screens[idx].id
            self.canvas.set_selection([], emit=False)
            self._sync_toolbar_from_screen()
            self._full_refresh()

    def _rename_screen_tab(self, idx: int) -> None:
        if 0 <= idx < len(self.project.screens):
            scr = self.project.screens[idx]
            name, ok = QInputDialog.getText(self, "Rename Screen", "New Name:", text=scr.name)
            if ok and name.strip():
                scr.name = name.strip()
                self._rebuild_screen_tabs()

    def _screen_tab_menu(self, pos) -> None:
        idx = self.screen_tabs.tabAt(pos)
        if idx < 0:
            return
        menu = QMenu(self)
        ren = menu.addAction("Rename Screen")
        dup = menu.addAction("Duplicate Screen")
        dlt = menu.addAction("Delete Screen")
        dlt.setEnabled(len(self.project.screens) > 1)
        act = menu.exec_(self.screen_tabs.mapToGlobal(pos))
        if act == ren:
            self._rename_screen_tab(idx)
        elif act == dup:
            src = self.project.screens[idx]
            copy_scr = Screen.from_dict(src.to_dict())
            copy_scr.id = new_uid("scr")
            copy_scr.name = f"{src.name} Copy"
            self.project.screens.append(copy_scr)
            self.project.active_screen_id = copy_scr.id
            self._rebuild_screen_tabs()
            self._full_refresh()
        elif act == dlt and len(self.project.screens) > 1:
            self.project.screens.pop(idx)
            self.project.active_screen_id = self.project.screens[max(0, idx - 1)].id
            self._rebuild_screen_tabs()
            self._full_refresh()

    # ------------------------------------------------------------------
    # Slots: Palette, Canvas, Hierarchy, Properties
    # ------------------------------------------------------------------

    def _on_palette_tool(self, tool: str) -> None:
        self.canvas.set_tool(tool)

    def _on_palette_dbl(self, widget_type: str) -> None:
        self.canvas.place_default_widget(widget_type)
        self.canvas.set_tool("select")

    def _on_combo_tool(self, combo: ComboDefinition) -> None:
        self.canvas.set_tool(f"combo:{combo.id}", combo=combo)

    def _on_combo_dbl(self, combo: ComboDefinition) -> None:
        self.canvas.place_default_combo(combo)
        self.canvas.set_tool("select")

    def _on_markup_color_changed(self, hex_col: str) -> None:
        self.canvas.markup_color = hex_col

    def _on_markup_width_changed(self, width: float) -> None:
        self.canvas.markup_width = float(width)

    def _on_palette_snap_width(self, target_w: int) -> None:
        self.palette_panel.updateGeometry()
        self.left_dock.updateGeometry()
        self.resizeDocks([self.left_dock], [int(target_w)], Qt.Horizontal)

    def _on_tool_changed(self, tool: str) -> None:
        self.palette_panel.set_active_tool(tool)
        for qid, btn in self._quick_buttons.items():
            if qid.startswith("markup_") or qid in WIDGET_CATALOG:
                btn.setChecked(tool == qid)
        label = tool.replace("markup_", "Markup ").title() if tool.startswith("markup_") else ("Combo" if tool.startswith("combo:") else tool.title())
        self.tool_lbl.setText(f"Tool: {label}")

    def _load_app_prefs(self) -> None:
        if not self._ui_prefs_path.exists():
            return
        try:
            data = json.loads(self._ui_prefs_path.read_text(encoding="utf-8"))
            rec = data.get("recent_files")
            if isinstance(rec, list):
                self.recent_files = [str(p) for p in rec if isinstance(p, str)][:MAX_RECENT_FILES]
            qt = data.get("quick_tools")
            if isinstance(qt, list):
                valid_ids = {t[0] for t in QUICK_TOOL_CATALOG}
                self.quick_tools = [str(x) for x in qt if x in valid_ids]
        except Exception:
            pass

    def _save_app_prefs(self) -> None:
        try:
            data = {}
            if self._ui_prefs_path.exists():
                data = json.loads(self._ui_prefs_path.read_text(encoding="utf-8"))
            data["recent_files"] = list(self.recent_files[:MAX_RECENT_FILES])
            data["quick_tools"] = list(self.quick_tools)
            self._ui_prefs_path.parent.mkdir(parents=True, exist_ok=True)
            self._ui_prefs_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _record_recent_file(self, path: str) -> None:
        norm = str(Path(path).resolve())
        self.recent_files = [norm] + [p for p in self.recent_files if p != norm]
        self.recent_files = self.recent_files[:MAX_RECENT_FILES]
        self._save_app_prefs()
        self._rebuild_recent_menu()

    def _clear_recent_files(self) -> None:
        self.recent_files = []
        self._save_app_prefs()
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self) -> None:
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        if not self.recent_files:
            empty = self.recent_menu.addAction("(No recent files)")
            empty.setEnabled(False)
            return
        for p in self.recent_files:
            act = self.recent_menu.addAction(Path(p).name)
            act.setToolTip(p)
            act.triggered.connect(lambda _c=False, fp=p: self.open_project_path(fp))
        self.recent_menu.addSeparator()
        clr = self.recent_menu.addAction("Clear Recent Files")
        clr.triggered.connect(self._clear_recent_files)

    def _rebuild_quick_tools(self) -> None:
        while self._quick_layout.count():
            item = self._quick_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._quick_buttons = {}
        cat_map = {t[0]: (t[1], t[2]) for t in QUICK_TOOL_CATALOG}
        for qid in self.quick_tools:
            if qid not in cat_map:
                continue
            label, tip = cat_map[qid]
            btn = QToolButton()
            btn.setText(label)
            btn.setToolTip(tip)
            btn.setCheckable(True)
            if qid == "ai_view":
                btn.setChecked(self.canvas.show_ai_annotations)
                btn.toggled.connect(self.ai_btn.setChecked)
            elif qid == "focus_order":
                btn.setChecked(self.canvas.show_focus_order)
                btn.clicked.connect(self._toggle_focus_order)
            elif qid == "safe_zone":
                btn.setChecked(self.project.active_screen.show_safe_zone)
                btn.clicked.connect(lambda: self._toggle_screen_flag("show_safe_zone"))
            elif qid.startswith("markup_") or qid in WIDGET_CATALOG:
                btn.setChecked(self.canvas.active_tool == qid)
                btn.clicked.connect(lambda c, t=qid: self._on_palette_tool(t if c else "select"))
            self._quick_layout.addWidget(btn)
            self._quick_buttons[qid] = btn

    def toggle_quick_tool_pinned(self, qid: str) -> None:
        valid_ids = {t[0] for t in QUICK_TOOL_CATALOG}
        if qid not in valid_ids:
            return
        if qid in self.quick_tools:
            self.quick_tools.remove(qid)
        else:
            self.quick_tools.append(qid)
        self._save_app_prefs()
        self._rebuild_quick_tools()

    def _open_quick_tools_menu(self) -> None:
        menu = QMenu(self)
        for qid, label, tip in QUICK_TOOL_CATALOG:
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(qid in self.quick_tools)
            act.setToolTip(tip)
            act.triggered.connect(lambda _c=False, k=qid: self.toggle_quick_tool_pinned(k))
        menu.exec_(self.quick_cfg_btn.mapToGlobal(self.quick_cfg_btn.rect().bottomLeft()))

    def _on_canvas_context_menu(self, global_pos, hit_ids: list[str]) -> None:
        scr = self.project.active_screen
        menu = QMenu(self)
        if hit_ids:
            hdr = menu.addAction("Select Under Cursor")
            hdr.setEnabled(False)
            for eid in hit_ids:
                el = scr.get_element(eid)
                if not el:
                    continue
                spec = WIDGET_CATALOG.get(el.widget_type)
                tag = spec.tag if spec else "EL"
                act = menu.addAction(f"#{el.num_id} [{tag}] {el.name}")
                act.setCheckable(True)
                act.setChecked(eid in self.canvas.selected_ids)
                act.triggered.connect(lambda _c=False, target=eid: self.canvas.set_selection([target]))
            menu.addSeparator()

        target_id = self.canvas.selected_ids[0] if self.canvas.selected_ids else (hit_ids[0] if hit_ids else None)
        if target_id:
            if target_id not in self.canvas.selected_ids:
                self.canvas.set_selection([target_id])
            for label, zdir in [
                ("Bring to Front", "front"),
                ("Bring Forward", "forward"),
                ("Send Backward", "backward"),
                ("Send to Back", "back"),
            ]:
                a = menu.addAction(label)
                a.triggered.connect(lambda _c=False, d=zdir: self._reorder_z(d))
            menu.addSeparator()
            menu.addAction("Duplicate", self._duplicate_selection)
            menu.addAction("Delete", self._delete_selection)
            menu.addAction("Toggle Lock", lambda: self._on_toggle_locked(target_id))
            menu.addAction("Hide", lambda: self._on_toggle_visible(target_id))
        else:
            empty = menu.addAction("No elements under cursor")
            empty.setEnabled(False)
        menu.exec_(global_pos)

    def _quick_copy_prompt(self) -> None:
        base_scr = self._baseline_project.get_screen(self.project.active_screen_id) if self._baseline_project else None
        prompt = build_concise_ai_prompt(self.project.active_screen, base_scr, self.current_file or "")
        cb = QApplication.clipboard()
        if cb:
            cb.setText(prompt)
            approx_tok = max(1, len(prompt) // 4)
            self.statusBar().showMessage(f"Copied concise AI prompt (~{approx_tok} tokens).", 4000)

    def _quick_copy_image(self) -> None:
        img = render_screen_image(
            self.project.active_screen,
            annotated=False,
            scale=2,
            include_buffer_glow=False,
            include_grid=False,
            include_focus_order=False,
        )
        cb = QApplication.clipboard()
        if cb:
            cb.setImage(img)
            self.statusBar().showMessage("Copied clean + markup image to clipboard.", 4000)

    def _on_canvas_selection_changed(self, ids: list[str]) -> None:
        scr = self.project.active_screen
        self.hierarchy_panel.rebuild(scr, ids, self.canvas.get_report(), self.canvas.selected_markup_id)
        sel_el = scr.get_element(ids[0]) if len(ids) == 1 else None
        self.properties_panel.populate(scr, sel_el, self.canvas.get_layout(), self.project.screens)
        self.sel_lbl.setText(f"{len(ids)} selected")
        self._capture_prop_baseline()

    def _on_tree_selection_changed(self, ids: list[str]) -> None:
        self.canvas.set_selection(ids, emit=False)
        scr = self.project.active_screen
        sel_el = scr.get_element(ids[0]) if len(ids) == 1 else None
        self.properties_panel.populate(scr, sel_el, self.canvas.get_layout(), self.project.screens)
        self.sel_lbl.setText(f"{len(ids)} selected")
        self._capture_prop_baseline()

    def _on_tree_markup_selected(self, layer_id: str) -> None:
        self.canvas.set_markup_selection(layer_id)
        layer = self.project.active_screen.get_markup_layer(layer_id)
        self.properties_panel.populate_markup(self.project.active_screen, layer)
        self.sel_lbl.setText("1 markup layer" if layer else "0 selected")
        self._capture_prop_baseline()

    def _on_markup_edited(self, desc: str, merge_id: int) -> None:
        if self._prop_before_state is not None:
            self._push_undo(desc, self._prop_before_state, self._prop_before_sel, merge_id=merge_id)
        self._full_refresh()

    def _on_markup_clear(self, layer_id: str) -> None:
        layer = self.project.active_screen.get_markup_layer(layer_id)
        if not layer:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        layer.strokes.clear()
        self._push_undo("Clear Markup Layer", before, before_sel)
        self._full_refresh()

    def _on_toggle_markup_visible(self, layer_id: str) -> None:
        layer = self.project.active_screen.get_markup_layer(layer_id)
        if not layer:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        layer.visible = not layer.visible
        self._push_undo("Toggle Markup Visible", before, before_sel)
        self._full_refresh()

    def _on_toggle_markup_locked(self, layer_id: str) -> None:
        layer = self.project.active_screen.get_markup_layer(layer_id)
        if not layer:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        layer.locked = not layer.locked
        self._push_undo("Toggle Markup Locked", before, before_sel)
        self._full_refresh()

    def _on_markup_context(self, action: str, layer_id: str) -> None:
        scr = self.project.active_screen
        layer = scr.get_markup_layer(layer_id)
        if not layer:
            return
        if action == "rename":
            name, ok = QInputDialog.getText(self, "Rename Markup Layer", "Layer Name:", text=layer.name)
            if ok and name.strip():
                before = self._capture_state()
                before_sel = list(self.canvas.selected_ids)
                layer.name = name.strip()
                self._push_undo("Rename Markup Layer", before, before_sel)
                self._full_refresh()
        elif action == "toggle_visible":
            self._on_toggle_markup_visible(layer_id)
        elif action == "toggle_locked":
            self._on_toggle_markup_locked(layer_id)
        elif action == "clear":
            self._on_markup_clear(layer_id)
        elif action == "delete":
            before = self._capture_state()
            before_sel = list(self.canvas.selected_ids)
            scr.markup_layers = [m for m in scr.markup_layers if m.id != layer_id]
            if self.canvas.selected_markup_id == layer_id:
                self.canvas.selected_markup_id = None
            self._push_undo("Delete Markup Layer", before, before_sel)
            self._full_refresh()

    def _on_canvas_mutated(self, desc: str, before_state: dict[str, Any], before_sel: list[str]) -> None:
        self._push_undo(desc, before_state, before_sel)
        self._full_refresh()

    def _on_property_edited(self, desc: str, merge_id: int) -> None:
        if self._prop_before_state is not None:
            self._push_undo(desc, self._prop_before_state, self._prop_before_sel, merge_id=merge_id)
        self._full_refresh()

    def _on_viewport_resized(self, w: int, h: int) -> None:
        self._sync_toolbar_from_screen()
        self.hierarchy_panel.rebuild(self.project.active_screen, self.canvas.selected_ids, self.canvas.get_report())

    def _on_cursor_moved(self, x: float, y: float) -> None:
        self.coord_lbl.setText(f"{x:.0f}, {y:.0f} px")

    def _on_zoom_changed(self, z: float) -> None:
        self.zoom_lbl.setText(f"{z * 100:.0f}%")

    def _on_buffer_updated(self, report: BufferReport) -> None:
        if not self.project.active_screen.buffer_enabled:
            self.spacing_pill.setText("  Buffer Off  ")
            self.spacing_pill.setStyleSheet(
                "background-color: #334155; color: #CBD5E1; border-radius: 4px; padding: 3px 8px; font-weight: bold;"
            )
        elif report.ok:
            self.spacing_pill.setText("  ✓ Spacing OK  ")
            self.spacing_pill.setStyleSheet(
                "background-color: #064E3B; color: #A7F3D0; border-radius: 4px; padding: 3px 8px; font-weight: bold;"
            )
        else:
            n = len(report.violations)
            self.spacing_pill.setText(f"  ⚠ {n} spacing violation{'s' if n != 1 else ''}  ")
            self.spacing_pill.setStyleSheet(
                "background-color: #7F1D1D; color: #FECACA; border-radius: 4px; padding: 3px 8px; font-weight: bold;"
            )

    def _on_reparent_requested(self, element_ids: list[str], new_parent_id: Optional[str], tab_idx: int) -> None:
        if not element_ids:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        changed = False
        for eid in element_ids:
            if reparent_element(self.project.active_screen, eid, new_parent_id, tab_idx):
                changed = True
        if changed:
            desc = f"Reparent {len(element_ids)} Elements" if len(element_ids) > 1 else "Reparent Element"
            self._push_undo(desc, before, before_sel)
            self._full_refresh()

    def _on_toggle_visible(self, element_id: str) -> None:
        el = self.project.active_screen.get_element(element_id)
        if not el:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        el.visible = not el.visible
        self._push_undo("Toggle Visible", before, before_sel)
        self._full_refresh()

    def _on_toggle_locked(self, element_id: str) -> None:
        el = self.project.active_screen.get_element(element_id)
        if not el:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        el.locked = not el.locked
        self._push_undo("Toggle Locked", before, before_sel)
        self._full_refresh()

    def _on_hierarchy_context(self, action: str, element_id: str) -> None:
        if element_id not in self.canvas.selected_ids:
            self.canvas.set_selection([element_id], emit=False)
        if action == "duplicate":
            self._duplicate_selection()
        elif action == "delete":
            self._delete_selection()
        elif action == "move_up":
            self._reorder_z("up")
        elif action == "move_down":
            self._reorder_z("down")
        elif action == "front":
            self._reorder_z("front")
        elif action == "back":
            self._reorder_z("back")
        elif action == "unparent":
            targets = list(self.canvas.selected_ids) if element_id in self.canvas.selected_ids else [element_id]
            self._on_reparent_requested(targets, None, 0)
        elif action == "toggle_visible":
            self._on_toggle_visible(element_id)
        elif action == "toggle_locked":
            self._on_toggle_locked(element_id)
        elif action == "save_combo":
            self._save_selection_as_combo()

    # ------------------------------------------------------------------
    # Edit / Arrange Actions
    # ------------------------------------------------------------------

    def _select_all(self) -> None:
        layout = self.canvas.get_layout()
        self.canvas.set_selection(list(layout.visible_ids))

    def _copy_selection(self) -> None:
        scr = self.project.active_screen
        sel = set(self.canvas.selected_ids)
        if not sel:
            return
        include = set(sel)
        for eid in sel:
            for d in scr.descendants_of(eid):
                include.add(d.id)
        self._clipboard = [el.to_dict() for el in scr.elements if el.id in include]

    def _paste_clipboard(self) -> None:
        if not self._clipboard:
            return
        scr = self.project.active_screen
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        id_map: dict[str, str] = {}
        new_roots: list[str] = []
        clip_ids = {d["id"] for d in self._clipboard}
        for d in self._clipboard:
            nd = copy.deepcopy(d)
            old_id = nd["id"]
            nid = new_uid("el")
            id_map[old_id] = nid
            nd["id"] = nid
            if nd.get("parent_id") in id_map:
                nd["parent_id"] = id_map[nd["parent_id"]]
            elif nd.get("parent_id") not in clip_ids:
                nd["x"] = float(nd.get("x", 0)) + 16
                nd["y"] = float(nd.get("y", 0)) + 16
                new_roots.append(nid)
            el = type(scr.elements[0]).from_dict(nd) if scr.elements else None
            if el is None:
                from simple_ui.model.schema import UIElement
                el = UIElement.from_dict(nd)
            el.name = scr.unique_name(el.name)
            scr.elements.append(el)
        self.canvas.set_selection(new_roots, emit=False)
        self._push_undo("Paste Elements", before, before_sel)
        self._full_refresh()

    def _duplicate_selection(self) -> None:
        self._copy_selection()
        self._paste_clipboard()

    def _delete_selection(self) -> None:
        if not self.canvas.selected_ids:
            return
        scr = self.project.active_screen
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        remove = set(self.canvas.selected_ids)
        for eid in list(remove):
            for d in scr.descendants_of(eid):
                remove.add(d.id)
        scr.elements = [el for el in scr.elements if el.id not in remove]
        self.canvas.set_selection([], emit=False)
        self._push_undo("Delete Elements", before, before_sel)
        self._full_refresh()

    def _reorder_z(self, direction: str) -> None:
        if not self.canvas.selected_ids:
            return
        scr = self.project.active_screen
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        els = scr.elements
        sel = set(self.canvas.selected_ids)
        if direction == "front":
            els[:] = [e for e in els if e.id not in sel] + [e for e in els if e.id in sel]
        elif direction == "back":
            els[:] = [e for e in els if e.id in sel] + [e for e in els if e.id not in sel]
        elif direction in ("up", "backward"):
            for i in range(1, len(els)):
                if els[i].id in sel and els[i - 1].id not in sel:
                    els[i], els[i - 1] = els[i - 1], els[i]
        elif direction in ("down", "forward"):
            for i in range(len(els) - 2, -1, -1):
                if els[i].id in sel and els[i + 1].id not in sel:
                    els[i], els[i + 1] = els[i + 1], els[i]
        self._push_undo(f"Reorder Z ({direction})", before, before_sel)
        self._full_refresh()

    def _align_selection(self, mode: str) -> None:
        if len(self.canvas.selected_ids) < 2:
            return
        scr = self.project.active_screen
        layout = self.canvas.get_layout()
        rects = {eid: layout.rects[eid] for eid in self.canvas.selected_ids if eid in layout.rects}
        if len(rects) < 2:
            return
        before = self._capture_state()
        before_sel = list(self.canvas.selected_ids)
        if mode == "left":
            target = min(r.left for r in rects.values())
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(target, r.y, r.w, r.h))
        elif mode == "right":
            target = max(r.right for r in rects.values())
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(target - r.w, r.y, r.w, r.h))
        elif mode == "cx":
            target = sum(r.cx for r in rects.values()) / len(rects)
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(target - r.w * 0.5, r.y, r.w, r.h))
        elif mode == "top":
            target = min(r.top for r in rects.values())
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(r.x, target, r.w, r.h))
        elif mode == "bottom":
            target = max(r.bottom for r in rects.values())
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(r.x, target - r.h, r.w, r.h))
        elif mode == "cy":
            target = sum(r.cy for r in rects.values()) / len(rects)
            for eid, r in rects.items():
                set_element_abs_rect(scr, eid, Rect(r.x, target - r.h * 0.5, r.w, r.h))
        self._push_undo(f"Align {mode}", before, before_sel)
        self._full_refresh()

    # ------------------------------------------------------------------
    # Combos
    # ------------------------------------------------------------------

    def _save_selection_as_combo(self) -> None:
        if not self.canvas.selected_ids:
            QMessageBox.information(self, "Save Combo", "Select one or more elements on the canvas first.")
            return
        name, ok = QInputDialog.getText(self, "Save UI Combo", "Combo Name:")
        if not ok or not name.strip():
            return
        combo = create_combo_from_selection(
            self.project.active_screen,
            resolve_layout(self.project.active_screen, include_inactive_tabs=True),
            self.canvas.selected_ids,
            name.strip(),
        )
        self.user_combos.append(combo)
        save_user_combos(self.user_combos, self._user_combos_path)
        self._refresh_combos()
        self.palette_panel.focus_combos_section()

    def _delete_user_combo(self, combo_id: str) -> None:
        self.user_combos = [c for c in self.user_combos if c.id != combo_id]
        save_user_combos(self.user_combos, self._user_combos_path)
        self._refresh_combos()

    # ------------------------------------------------------------------
    # File Operations
    # ------------------------------------------------------------------

    def _new_project(self) -> None:
        self.project = Project(name="Untitled Layout")
        self._baseline_project = Project.from_dict(self.project.to_dict())
        self.current_file = None
        self.undo_stack.clear()
        self.canvas.set_selection([], emit=False)
        self._rebuild_screen_tabs()
        self._sync_toolbar_from_screen()
        self._full_refresh()
        self.canvas.fit_to_view()
        self.setWindowTitle("Simple UI — Layout Planner")

    def _open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Simple UI Layout", "", "Simple UI Layout (*.sui.json *.json);;All Files (*)"
        )
        if path:
            self.open_project_path(path)

    def open_project_path(self, path: str) -> None:
        try:
            self.project = Project.load_json(path)
            self._baseline_project = Project.from_dict(self.project.to_dict())
            self.current_file = path
            self._record_recent_file(path)
            self.undo_stack.clear()
            self.canvas.set_selection([], emit=False)
            self._rebuild_screen_tabs()
            self._sync_toolbar_from_screen()
            self._full_refresh()
            self.canvas.fit_to_view()
            self.setWindowTitle(f"Simple UI — {path}")
        except Exception as exc:
            QMessageBox.critical(self, "Open Failed", str(exc))

    def _save_project(self) -> None:
        if not self.current_file:
            self._save_project_as()
            return
        try:
            self.project.save_json(self.current_file)
            self._record_recent_file(self.current_file)
            self.statusBar().showMessage(f"Saved {self.current_file}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))

    def _save_project_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Simple UI Layout", f"{self.project.name}.sui.json", "Simple UI Layout (*.sui.json);;JSON (*.json)"
        )
        if not path:
            return
        if not path.endswith(".json"):
            path += ".sui.json"
        self.current_file = path
        self._save_project()
        self.setWindowTitle(f"Simple UI — {path}")

    def _import_ui(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Existing UI Format",
            "",
            "UI Files (*.tscn *.html *.htm *.ui *.xml *.svg *.json *.excalidraw *.lua);;All Files (*)",
        )
        if not path:
            return
        try:
            screen, notes = import_ui_file(path)
            self.project.screens.append(screen)
            self.project.active_screen_id = screen.id
            self._baseline_project = Project.from_dict(self.project.to_dict())
            self.canvas.set_selection([], emit=False)
            self._rebuild_screen_tabs()
            self._sync_toolbar_from_screen()
            self._full_refresh()
            self.canvas.fit_to_view()
            QMessageBox.information(self, "Import Complete", "\n".join(notes))
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))

    def _reset_diff_baseline(self) -> None:
        self._baseline_project = Project.from_dict(self.project.to_dict())

    def _open_export_dialog(self) -> None:
        base_scr = self._baseline_project.get_screen(self.project.active_screen_id) if self._baseline_project else None
        dlg = ExportDialog(
            self.project.active_screen,
            self,
            baseline_screen=base_scr,
            file_path=self.current_file or "",
            on_reset_baseline=self._reset_diff_baseline,
        )
        dlg.exec_()
