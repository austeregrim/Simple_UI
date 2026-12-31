"""Object hierarchy tree panel with resizable columns, multi-item DnD, and markup layers."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QDropEvent
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from simple_ui.model.buffer_engine import BufferReport
from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Screen, UIElement

# Item kind stored in Qt.UserRole + 5
ITEM_ELEMENT = "element"
ITEM_MARKUP = "markup"
ITEM_GROUP = "group"


class _HierarchyTree(QTreeWidget):
    reparent_requested = pyqtSignal(list, object, int)  # element_ids, new_parent_id|None, tab_idx

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setHeaderLabels(["Element", "Mode", "V", "L"])
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        hdr = self.header()
        hdr.setStretchLastSection(False)
        hdr.setMinimumSectionSize(22)
        for col in range(4):
            hdr.setSectionResizeMode(col, QHeaderView.Interactive)
        self.setColumnWidth(0, 210)
        self.setColumnWidth(1, 46)
        self.setColumnWidth(2, 26)
        self.setColumnWidth(3, 26)
        self._dragged_element_ids: list[str] = []

    def _collect_root_drag_ids(self) -> list[str]:
        selected_items = [
            it for it in self.selectedItems()
            if it.data(0, Qt.UserRole + 5) == ITEM_ELEMENT
        ]
        if not selected_items:
            return []
        sel_set = {str(it.data(0, Qt.UserRole)) for it in selected_items}
        # Keep only items whose parent ancestor is NOT also in sel_set
        roots: list[str] = []
        for it in selected_items:
            eid = str(it.data(0, Qt.UserRole))
            p = it.parent()
            ancestor_selected = False
            while p is not None:
                if p.data(0, Qt.UserRole + 5) == ITEM_ELEMENT and str(p.data(0, Qt.UserRole)) in sel_set:
                    ancestor_selected = True
                    break
                p = p.parent()
            if not ancestor_selected:
                roots.append(eid)
        return roots

    def startDrag(self, supportedActions) -> None:
        self._dragged_element_ids = self._collect_root_drag_ids()
        if not self._dragged_element_ids:
            return
        super().startDrag(supportedActions)

    def dropEvent(self, event: QDropEvent) -> None:
        drag_ids = self._dragged_element_ids or self._collect_root_drag_ids()
        self._dragged_element_ids = []
        if not drag_ids:
            event.ignore()
            return

        target = self.itemAt(event.pos())
        pos = self.dropIndicatorPosition()

        if target is None or target.data(0, Qt.UserRole + 5) != ITEM_ELEMENT:
            new_parent_id = None
            tab_idx = 0
        elif pos == QAbstractItemView.OnItem:
            cand_id = str(target.data(0, Qt.UserRole))
            is_container = bool(target.data(0, Qt.UserRole + 1))
            if is_container:
                new_parent_id = cand_id
                tab_idx = int(target.data(0, Qt.UserRole + 2) or 0)
            else:
                new_parent_id = target.data(0, Qt.UserRole + 3)
                tab_idx = int(target.data(0, Qt.UserRole + 4) or 0)
        else:
            new_parent_id = target.data(0, Qt.UserRole + 3)
            tab_idx = int(target.data(0, Qt.UserRole + 4) or 0)

        # Do not drop elements onto themselves
        drag_ids = [eid for eid in drag_ids if eid != new_parent_id]
        event.ignore()
        if drag_ids:
            self.reparent_requested.emit(drag_ids, new_parent_id, tab_idx)


class HierarchyPanel(QWidget):
    """Right-top dock showing full parent-child tree and color-grouped markup layers."""

    selection_changed = pyqtSignal(list)
    markup_selected = pyqtSignal(str)
    reparent_requested = pyqtSignal(list, object, int)
    toggle_visible_requested = pyqtSignal(str)
    toggle_locked_requested = pyqtSignal(str)
    toggle_markup_visible_requested = pyqtSignal(str)
    toggle_markup_locked_requested = pyqtSignal(str)
    context_action = pyqtSignal(str, str)  # action_name, element_id
    markup_context_action = pyqtSignal(str, str)  # action_name, markup_id

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.tree = _HierarchyTree()
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.reparent_requested.connect(self.reparent_requested.emit)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self.tree)

    def rebuild(
        self,
        screen: Screen,
        selected_ids: list[str],
        report: Optional[BufferReport] = None,
        selected_markup_id: Optional[str] = None,
    ) -> None:
        self._updating = True
        try:
            screen.assign_num_ids()
            violated = report.violated_ids if report else set()
            self.tree.clear()
            item_map: dict[str, QTreeWidgetItem] = {}
            markup_map: dict[str, QTreeWidgetItem] = {}

            def add_node(el: UIElement, parent_item: Optional[QTreeWidgetItem], parent_el: Optional[UIElement]) -> None:
                spec = WIDGET_CATALOG.get(el.widget_type)
                tag = spec.tag if spec else "EL"
                tab_prefix = ""
                if parent_el and parent_el.widget_type == "tab_container":
                    tab_prefix = f"[T{el.tab_index + 1}] "
                warn = " ⚠" if el.id in violated else ""
                label = f"#{el.num_id} [{tag}] {tab_prefix}{el.name}{warn}"
                mode_lbl = "%" if el.sizing_mode == "dynamic" else "px"
                vis_lbl = "●" if el.visible else "○"
                lock_lbl = "L" if el.locked else "·"

                node = QTreeWidgetItem([label, mode_lbl, vis_lbl, lock_lbl])
                node.setData(0, Qt.UserRole, el.id)
                node.setData(0, Qt.UserRole + 1, el.is_container)
                node.setData(0, Qt.UserRole + 2, int(el.props.get("active_tab", 0)))
                node.setData(0, Qt.UserRole + 3, el.parent_id)
                node.setData(0, Qt.UserRole + 4, el.tab_index)
                node.setData(0, Qt.UserRole + 5, ITEM_ELEMENT)
                if el.id in violated:
                    node.setForeground(0, QColor("#FCA5A5"))
                elif spec:
                    node.setForeground(0, QColor(spec.color).lighter(130))
                if not el.visible:
                    node.setForeground(2, QColor("#64748B"))
                if el.locked:
                    node.setForeground(3, QColor("#F59E0B"))

                if parent_item is None:
                    self.tree.addTopLevelItem(node)
                else:
                    parent_item.addChild(node)
                item_map[el.id] = node

                for child in screen.children_of(el.id):
                    add_node(child, node, el)

            for el in screen.children_of(None):
                add_node(el, None, None)

            # Markup Layers section
            if screen.markup_layers:
                grp = QTreeWidgetItem(["Markup Layers", "", "", ""])
                grp.setData(0, Qt.UserRole + 5, ITEM_GROUP)
                grp.setFlags(Qt.ItemIsEnabled)
                grp.setForeground(0, QColor("#94A3B8"))
                self.tree.addTopLevelItem(grp)
                for ml in screen.markup_layers:
                    vis_lbl = "●" if ml.visible else "○"
                    lock_lbl = "L" if ml.locked else "·"
                    item = QTreeWidgetItem([f"[INK] {ml.name} ({len(ml.strokes)})", "ink", vis_lbl, lock_lbl])
                    item.setData(0, Qt.UserRole, ml.id)
                    item.setData(0, Qt.UserRole + 5, ITEM_MARKUP)
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    item.setForeground(0, QColor(ml.color))
                    if not ml.visible:
                        item.setForeground(2, QColor("#64748B"))
                    if ml.locked:
                        item.setForeground(3, QColor("#F59E0B"))
                    grp.addChild(item)
                    markup_map[ml.id] = item

            self.tree.expandAll()
            for eid in selected_ids:
                if eid in item_map:
                    item_map[eid].setSelected(True)
            if selected_markup_id and selected_markup_id in markup_map:
                markup_map[selected_markup_id].setSelected(True)
        finally:
            self._updating = False

    def _on_selection_changed(self) -> None:
        if self._updating:
            return
        items = self.tree.selectedItems()
        el_ids = [str(it.data(0, Qt.UserRole)) for it in items if it.data(0, Qt.UserRole + 5) == ITEM_ELEMENT]
        mk_ids = [str(it.data(0, Qt.UserRole)) for it in items if it.data(0, Qt.UserRole + 5) == ITEM_MARKUP]
        if mk_ids and not el_ids:
            self.markup_selected.emit(mk_ids[0])
        else:
            self.selection_changed.emit(el_ids)

    def _on_item_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating:
            return
        kind = item.data(0, Qt.UserRole + 5)
        uid = str(item.data(0, Qt.UserRole))
        if kind == ITEM_ELEMENT:
            if column == 2:
                self.toggle_visible_requested.emit(uid)
            elif column == 3:
                self.toggle_locked_requested.emit(uid)
        elif kind == ITEM_MARKUP:
            if column == 2:
                self.toggle_markup_visible_requested.emit(uid)
            elif column == 3:
                self.toggle_markup_locked_requested.emit(uid)

    def _show_context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if not item:
            return
        kind = item.data(0, Qt.UserRole + 5)
        uid = str(item.data(0, Qt.UserRole))
        menu = QMenu(self)
        if kind == ITEM_MARKUP:
            for label, act_key in [
                ("Rename Layer", "rename"),
                ("Toggle Visible", "toggle_visible"),
                ("Toggle Locked", "toggle_locked"),
                ("Clear Strokes", "clear"),
                ("Delete Layer", "delete"),
            ]:
                act = menu.addAction(label)
                act.triggered.connect(lambda _checked=False, k=act_key: self.markup_context_action.emit(k, uid))
            menu.exec_(self.tree.viewport().mapToGlobal(pos))
            return

        if kind != ITEM_ELEMENT:
            return
        actions = [
            ("Duplicate", "duplicate"),
            ("Delete", "delete"),
            ("Move Up (Z-)", "move_up"),
            ("Move Down (Z+)", "move_down"),
            ("Bring to Front", "front"),
            ("Send to Back", "back"),
            ("Unparent to Root", "unparent"),
            ("Toggle Visible", "toggle_visible"),
            ("Toggle Locked", "toggle_locked"),
            ("Save as Combo", "save_combo"),
        ]
        for label, act_key in actions:
            act = menu.addAction(label)
            act.triggered.connect(lambda _checked=False, k=act_key: self.context_action.emit(k, uid))
        menu.exec_(self.tree.viewport().mapToGlobal(pos))
