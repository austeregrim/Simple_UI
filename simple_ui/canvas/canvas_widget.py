"""Interactive QWidget canvas for drawing, moving, resizing, and inspecting UI layouts."""

from __future__ import annotations

import copy
import math
from typing import Any, Callable, Optional

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPen, QWheelEvent
from PyQt5.QtWidgets import QWidget

from simple_ui.canvas.renderer import (
    RenderOptions,
    handle_rects_for,
    render_screen,
    tab_header_rects,
)
from simple_ui.model.buffer_engine import BufferReport, SnapGuide, analyze_buffers, snap_rect_to_buffer
from simple_ui.model.combos import ComboDefinition, stamp_combo
from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import (
    LayoutResult,
    MarkupStroke,
    Rect,
    Screen,
    create_element,
    resolve_layout,
    set_element_abs_rect,
)

RULER_SIZE = 22
VIEWPORT_HANDLE_SIZE = 12
MARKUP_TOOLS = {"markup_pen", "markup_line", "markup_arrow", "markup_box", "markup_eraser"}


def _snap_square_end(start: QPointF, end: QPointF) -> QPointF:
    dx = end.x() - start.x()
    dy = end.y() - start.y()
    side = max(abs(dx), abs(dy))
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    return QPointF(start.x() + side * sx, start.y() + side * sy)


def _point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _snap_45_deg(start: QPointF, end: QPointF) -> QPointF:
    dx = end.x() - start.x()
    dy = end.y() - start.y()
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return end
    angle = round(math.atan2(dy, dx) / (math.pi / 4.0)) * (math.pi / 4.0)
    return QPointF(start.x() + dist * math.cos(angle), start.y() + dist * math.sin(angle))


def _event_pos_f(event) -> QPointF:
    """Return widget-local floating-point position across Qt5 mouse/wheel events."""
    if hasattr(event, "localPos"):
        return event.localPos()
    if hasattr(event, "posF"):
        return event.posF()
    return QPointF(event.pos())


class CanvasWidget(QWidget):
    """Interactive layout canvas with rulers, zoom/pan, snapping, and direct manipulation."""

    selection_changed = pyqtSignal(list)
    layout_mutated = pyqtSignal(str, object, list)  # desc, before_state, before_sel
    viewport_resized = pyqtSignal(int, int)
    cursor_moved = pyqtSignal(float, float)
    zoom_changed = pyqtSignal(float)
    tool_changed = pyqtSignal(str)
    buffer_updated = pyqtSignal(object)  # BufferReport
    context_menu_requested = pyqtSignal(object, list)  # global QPoint, hit element IDs (top->bottom)

    def __init__(
        self,
        get_screen: Callable[[], Screen],
        capture_state: Callable[[], dict[str, Any]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._get_screen = get_screen
        self._capture_state = capture_state
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)

        self.zoom: float = 1.0
        self.pan_x: float = 44.0
        self.pan_y: float = 44.0

        self.active_tool: str = "select"  # "select" | widget_type | "combo:<id>" | "markup_*"
        self.active_combo: Optional[ComboDefinition] = None
        self.selected_ids: list[str] = []
        self.selected_markup_id: Optional[str] = None
        self.hovered_id: Optional[str] = None

        self.markup_color: str = "#FACC15"
        self.markup_width: float = 2.5

        self.show_ai_annotations: bool = False
        self.show_focus_order: bool = False

        self._cursor_canvas = QPointF(0, 0)
        self._guides: list[SnapGuide] = []
        self._layout: Optional[LayoutResult] = None
        self._report: BufferReport = BufferReport()

        # Interaction state
        self._mode: str = "idle"  # idle|pan|move|resize|draw|marquee|viewport_resize|markup_draw|markup_erase
        self._space_held: bool = False
        self._drag_start_view = QPointF(0, 0)
        self._drag_start_canvas = QPointF(0, 0)
        self._before_state: Optional[dict[str, Any]] = None
        self._before_sel: list[str] = []
        self._drag_pan_start = (0.0, 0.0)
        self._move_start_rects: dict[str, Rect] = {}
        self._resize_target_id: Optional[str] = None
        self._resize_handle: str = ""
        self._resize_start_rect: Optional[Rect] = None
        self._draw_rect: Optional[Rect] = None
        self._active_stroke: Optional[MarkupStroke] = None
        self._erase_changed: bool = False
        self._marquee_rect: Optional[QRectF] = None
        self._vp_start_size = (720, 480)
        self._place_stagger = 0

        self.refresh()

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------

    @property
    def screen_obj(self) -> Screen:
        return self._get_screen()

    def set_tool(self, tool: str, combo: Optional[ComboDefinition] = None) -> None:
        self.active_tool = tool
        self.active_combo = combo
        if tool == "select":
            self.setCursor(Qt.ArrowCursor)
        else:
            self.setCursor(Qt.CrossCursor)
        self.tool_changed.emit(tool)
        self.update()

    def set_selection(self, ids: list[str], emit: bool = True) -> None:
        scr = self.screen_obj
        valid = [eid for eid in ids if scr.get_element(eid) is not None]
        self.selected_ids = valid
        if valid:
            self.selected_markup_id = None
        if emit:
            self.selection_changed.emit(list(valid))
        self.update()

    def set_markup_selection(self, layer_id: Optional[str]) -> None:
        self.selected_markup_id = layer_id
        if layer_id is not None:
            self.selected_ids = []
        self.update()

    def _erase_at(self, cp: QPointF, radius: float = 8.0) -> bool:
        scr = self.screen_obj
        removed = False
        for layer in scr.markup_layers:
            if not layer.visible or layer.locked:
                continue
            kept: list[MarkupStroke] = []
            for st in layer.strokes:
                hit = False
                pts = st.points
                tol = max(radius, st.width + 4.0)
                if st.kind == "pen":
                    for i in range(len(pts) - 1):
                        if _point_to_segment_dist(cp.x(), cp.y(), pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) <= tol:
                            hit = True
                            break
                elif st.kind == "box" and len(pts) >= 2:
                    x1, y1 = min(pts[0][0], pts[-1][0]), min(pts[0][1], pts[-1][1])
                    x2, y2 = max(pts[0][0], pts[-1][0]), max(pts[0][1], pts[-1][1])
                    edges = [
                        (x1, y1, x2, y1),
                        (x2, y1, x2, y2),
                        (x2, y2, x1, y2),
                        (x1, y2, x1, y1),
                    ]
                    for ax, ay, bx, by in edges:
                        if _point_to_segment_dist(cp.x(), cp.y(), ax, ay, bx, by) <= tol:
                            hit = True
                            break
                elif len(pts) >= 2:
                    if _point_to_segment_dist(cp.x(), cp.y(), pts[0][0], pts[0][1], pts[-1][0], pts[-1][1]) <= tol:
                        hit = True
                if hit:
                    removed = True
                else:
                    kept.append(st)
            layer.strokes = kept
        return removed

    def refresh(self) -> BufferReport:
        scr = self.screen_obj
        self._layout = resolve_layout(scr, include_inactive_tabs=False)
        self._report = analyze_buffers(scr, self._layout)
        self.buffer_updated.emit(self._report)
        self.update()
        return self._report

    def get_layout(self) -> LayoutResult:
        if self._layout is None:
            self.refresh()
        return self._layout  # type: ignore[return-value]

    def get_report(self) -> BufferReport:
        return self._report

    # ------------------------------------------------------------------
    # Coordinate mapping
    # ------------------------------------------------------------------

    def view_to_canvas(self, p: QPointF) -> QPointF:
        return QPointF(
            (p.x() - RULER_SIZE - self.pan_x) / self.zoom,
            (p.y() - RULER_SIZE - self.pan_y) / self.zoom,
        )

    def canvas_to_view(self, p: QPointF) -> QPointF:
        return QPointF(
            p.x() * self.zoom + self.pan_x + RULER_SIZE,
            p.y() * self.zoom + self.pan_y + RULER_SIZE,
        )

    def fit_to_view(self, margin: float = 36.0) -> None:
        scr = self.screen_obj
        avail_w = max(80.0, self.width() - RULER_SIZE - margin * 2)
        avail_h = max(80.0, self.height() - RULER_SIZE - margin * 2)
        zx = avail_w / max(1.0, scr.width)
        zy = avail_h / max(1.0, scr.height)
        self.zoom = max(0.15, min(3.0, min(zx, zy)))
        self.pan_x = (self.width() - RULER_SIZE - scr.width * self.zoom) * 0.5
        self.pan_y = (self.height() - RULER_SIZE - scr.height * self.zoom) * 0.5
        self.zoom_changed.emit(self.zoom)
        self.update()

    def set_zoom(self, z: float, anchor_view: Optional[QPointF] = None) -> None:
        new_z = max(0.15, min(4.0, z))
        if anchor_view is None:
            anchor_view = QPointF(self.width() * 0.5, self.height() * 0.5)
        before = self.view_to_canvas(anchor_view)
        self.zoom = new_z
        self.pan_x = anchor_view.x() - RULER_SIZE - before.x() * self.zoom
        self.pan_y = anchor_view.y() - RULER_SIZE - before.y() * self.zoom
        self.zoom_changed.emit(self.zoom)
        self.update()

    def _snap_val(self, v: float) -> float:
        scr = self.screen_obj
        if scr.snap_to_grid and scr.grid_size > 1:
            g = float(scr.grid_size)
            return round(v / g) * g
        return round(v)

    # ------------------------------------------------------------------
    # Quick placement (double-click palette item)
    # ------------------------------------------------------------------

    def _target_container_for_placement(self) -> tuple[Optional[str], int]:
        scr = self.screen_obj
        if len(self.selected_ids) == 1:
            sel = scr.get_element(self.selected_ids[0])
            if sel and sel.is_container:
                tidx = int(sel.props.get("active_tab", 0)) if sel.widget_type == "tab_container" else 0
                return sel.id, tidx
        return None, 0

    def place_default_widget(self, widget_type: str) -> Optional[str]:
        if widget_type not in WIDGET_CATALOG:
            return None
        scr = self.screen_obj
        spec = WIDGET_CATALOG[widget_type]
        before = self._capture_state()
        before_sel = list(self.selected_ids)

        parent_id, tab_index = self._target_container_for_placement()
        layout = resolve_layout(scr, include_inactive_tabs=True)
        if parent_id and parent_id in layout.content_rects:
            pr = layout.content_rects[parent_id]
        else:
            pr = Rect(0.0, 0.0, float(scr.width), float(scr.height))

        w = min(spec.default_w, max(24.0, pr.w - 20.0)) if parent_id else spec.default_w
        h = min(spec.default_h, max(16.0, pr.h - 20.0)) if parent_id else spec.default_h
        offset = (self._place_stagger % 6) * 16
        self._place_stagger += 1
        x = self._snap_val(pr.cx - w * 0.5 + offset - 24)
        y = self._snap_val(pr.cy - h * 0.5 + offset - 24)
        x = max(pr.x + 10, min(x, pr.right - w - 10))
        y = max(pr.y + 10, min(y, pr.bottom - h - 10))

        el = create_element(scr, widget_type, Rect(x, y, w, h), parent_id=parent_id, tab_index=tab_index)
        self.set_selection([el.id])
        self.refresh()
        self.layout_mutated.emit(f"Add {spec.display_name}", before, before_sel)
        return el.id

    def place_default_combo(self, combo: ComboDefinition) -> list[str]:
        scr = self.screen_obj
        before = self._capture_state()
        before_sel = list(self.selected_ids)
        parent_id, tab_index = self._target_container_for_placement()
        layout = resolve_layout(scr, include_inactive_tabs=True)
        if parent_id and parent_id in layout.content_rects:
            pr = layout.content_rects[parent_id]
        else:
            pr = Rect(0.0, 0.0, float(scr.width), float(scr.height))

        w = min(combo.default_w, max(60.0, pr.w - 16.0)) if parent_id else combo.default_w
        h = min(combo.default_h, max(40.0, pr.h - 16.0)) if parent_id else combo.default_h
        offset = (self._place_stagger % 5) * 14
        self._place_stagger += 1
        x = max(pr.x, min(self._snap_val(pr.cx - w * 0.5 + offset - 14), pr.right - w))
        y = max(pr.y, min(self._snap_val(pr.cy - h * 0.5 + offset - 14), pr.bottom - h))
        ids = stamp_combo(scr, combo, Rect(x, y, w, h), parent_id=parent_id, tab_index=tab_index)
        if ids:
            self.set_selection([ids[0]])
        self.refresh()
        self.layout_mutated.emit(f"Place Combo: {combo.name}", before, before_sel)
        return ids

    # ------------------------------------------------------------------
    # Hit testing
    # ------------------------------------------------------------------

    def _hit_viewport_handle(self, vp: QPointF) -> bool:
        scr = self.screen_obj
        br = self.canvas_to_view(QPointF(scr.width, scr.height))
        hr = QRectF(br.x(), br.y(), VIEWPORT_HANDLE_SIZE + 4, VIEWPORT_HANDLE_SIZE + 4)
        return hr.contains(vp)

    def _hit_resize_handle(self, cp: QPointF) -> tuple[Optional[str], str]:
        layout = self.get_layout()
        inv = 1.0 / max(0.15, self.zoom)
        hs = 10.0 * inv
        for eid in reversed(self.selected_ids):
            el = self.screen_obj.get_element(eid)
            if not el or el.locked or eid not in layout.rects or eid not in layout.visible_ids:
                continue
            for hname, hrect in handle_rects_for(layout.rects[eid], hs).items():
                if hrect.contains(cp):
                    return eid, hname
        return None, ""

    def _hit_element(self, cp: QPointF) -> Optional[str]:
        hits = self.elements_at(cp)
        return hits[0] if hits else None

    def elements_at(self, cp: QPointF) -> list[str]:
        """Return all visible element IDs under cp ordered top-most to bottom-most."""
        scr = self.screen_obj
        layout = self.get_layout()
        found: list[str] = []
        for el in reversed(scr.elements):
            if el.id not in layout.visible_ids or el.id not in layout.rects:
                continue
            if layout.rects[el.id].contains(cp.x(), cp.y()):
                found.append(el.id)
        return found

    def _hit_tab_header(self, cp: QPointF) -> tuple[Optional[str], int]:
        scr = self.screen_obj
        layout = self.get_layout()
        for el in reversed(scr.elements):
            if el.widget_type != "tab_container":
                continue
            if el.id not in layout.visible_ids or el.id not in layout.rects:
                continue
            for idx, tr, _ in tab_header_rects(el, layout.rects[el.id]):
                if tr.contains(cp):
                    return el.id, idx
        return None, -1

    def _cursor_for_handle(self, hname: str) -> Qt.CursorShape:
        mapping = {
            "nw": Qt.SizeFDiagCursor,
            "se": Qt.SizeFDiagCursor,
            "ne": Qt.SizeBDiagCursor,
            "sw": Qt.SizeBDiagCursor,
            "n": Qt.SizeVerCursor,
            "s": Qt.SizeVerCursor,
            "e": Qt.SizeHorCursor,
            "w": Qt.SizeHorCursor,
        }
        return mapping.get(hname, Qt.ArrowCursor)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#111318"))

        scr = self.screen_obj
        layout = self.get_layout()

        # Clip main canvas area excluding rulers
        painter.save()
        painter.setClipRect(QRectF(RULER_SIZE, RULER_SIZE, self.width() - RULER_SIZE, self.height() - RULER_SIZE))
        painter.translate(RULER_SIZE + self.pan_x, RULER_SIZE + self.pan_y)
        painter.scale(self.zoom, self.zoom)

        # Subtle drop shadow around canvas frame
        painter.fillRect(QRectF(6 / self.zoom, 6 / self.zoom, scr.width, scr.height), QColor(0, 0, 0, 120))

        preview_label = ""
        if self._draw_rect is not None:
            nr = self._draw_rect.normalized()
            preview_label = f"{nr.w:.0f} × {nr.h:.0f} px"

        opts = RenderOptions(
            show_grid=scr.show_grid,
            show_buffer_glow=scr.buffer_enabled,
            show_safe_zone=scr.show_safe_zone,
            show_ai_annotations=self.show_ai_annotations,
            show_focus_order=self.show_focus_order,
            show_legend=False,
            show_selection=True,
            selected_ids=set(self.selected_ids),
            selected_markup_id=self.selected_markup_id,
            hovered_id=self.hovered_id,
            guides=self._guides,
            scale_factor=self.zoom,
            draw_preview_rect=self._draw_rect,
            draw_preview_label=preview_label,
            draw_markup_preview=(
                (self._active_stroke, self.markup_color) if self._active_stroke is not None else None
            ),
            is_export=False,
        )
        render_screen(painter, scr, layout, self._report, opts)
        painter.restore()

        # Live viewport resize handle (screen space)
        br = self.canvas_to_view(QPointF(scr.width, scr.height))
        if br.x() > RULER_SIZE and br.y() > RULER_SIZE:
            hr = QRectF(br.x() + 1, br.y() + 1, VIEWPORT_HANDLE_SIZE, VIEWPORT_HANDLE_SIZE)
            painter.setBrush(QColor("#3B82F6"))
            painter.setPen(QPen(QColor("#DBEAFE"), 1.0))
            painter.drawRoundedRect(hr, 2, 2)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.2))
            painter.drawLine(QPointF(hr.left() + 3, hr.bottom() - 3), QPointF(hr.right() - 3, hr.top() + 3))
            painter.drawLine(QPointF(hr.left() + 7, hr.bottom() - 3), QPointF(hr.right() - 3, hr.top() + 7))

        # Marquee box
        if self._marquee_rect is not None:
            painter.setBrush(QColor(59, 130, 246, 38))
            painter.setPen(QPen(QColor("#60A5FA"), 1.0, Qt.DashLine))
            painter.drawRect(self._marquee_rect.normalized())

        # Rulers
        self._draw_rulers(painter)

    def _draw_rulers(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        painter.fillRect(QRectF(0, 0, w, RULER_SIZE), QColor("#181B22"))
        painter.fillRect(QRectF(0, 0, RULER_SIZE, h), QColor("#181B22"))
        painter.fillRect(QRectF(0, 0, RULER_SIZE, RULER_SIZE), QColor("#20242E"))

        painter.setPen(QPen(QColor("#2F3542"), 1.0))
        painter.drawLine(0, RULER_SIZE, w, RULER_SIZE)
        painter.drawLine(RULER_SIZE, 0, RULER_SIZE, h)

        # Pick readable tick spacing
        raw_step = 50.0 / max(0.15, self.zoom)
        step = 10
        for s in (10, 20, 25, 50, 100, 200, 500):
            if s >= raw_step:
                step = s
                break

        font = QFont("Sans Serif", 7)
        painter.setFont(font)
        painter.setPen(QColor("#94A3B8"))

        # Top ruler
        start_x = int(max(-500, self.view_to_canvas(QPointF(RULER_SIZE, 0)).x() // step * step))
        end_x = int(self.view_to_canvas(QPointF(w, 0)).x()) + step
        for cx in range(start_x, end_x, step):
            vx = self.canvas_to_view(QPointF(cx, 0)).x()
            if vx < RULER_SIZE or vx > w:
                continue
            painter.drawLine(QPointF(vx, RULER_SIZE - 6), QPointF(vx, RULER_SIZE))
            painter.drawText(QPointF(vx + 2, 11), str(cx))

        # Left ruler
        start_y = int(max(-500, self.view_to_canvas(QPointF(0, RULER_SIZE)).y() // step * step))
        end_y = int(self.view_to_canvas(QPointF(0, h)).y()) + step
        for cy in range(start_y, end_y, step):
            vy = self.canvas_to_view(QPointF(0, cy)).y()
            if vy < RULER_SIZE or vy > h:
                continue
            painter.drawLine(QPointF(RULER_SIZE - 6, vy), QPointF(RULER_SIZE, vy))
            painter.save()
            painter.translate(10, vy - 2)
            painter.rotate(-90)
            painter.drawText(0, 0, str(cy))
            painter.restore()

        # Cursor tick indicators
        cv = self.canvas_to_view(self._cursor_canvas)
        painter.setPen(QPen(QColor("#3B82F6"), 1.5))
        if RULER_SIZE <= cv.x() <= w:
            painter.drawLine(QPointF(cv.x(), 0), QPointF(cv.x(), RULER_SIZE))
        if RULER_SIZE <= cv.y() <= h:
            painter.drawLine(QPointF(0, cv.y()), QPointF(RULER_SIZE, cv.y()))

    # ------------------------------------------------------------------
    # Mouse & keyboard events
    # ------------------------------------------------------------------

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else (1.0 / 1.15)
            self.set_zoom(self.zoom * factor, _event_pos_f(event))
            event.accept()
            return
        # Scroll pan
        self.pan_x += event.angleDelta().x() * 0.4
        self.pan_y += event.angleDelta().y() * 0.4
        self.update()
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus()
        vp = _event_pos_f(event)
        cp = self.view_to_canvas(vp)
        self._drag_start_view = vp
        self._drag_start_canvas = cp

        if event.button() == Qt.MiddleButton or (self._space_held and event.button() == Qt.LeftButton):
            self._mode = "pan"
            self._drag_pan_start = (self.pan_x, self.pan_y)
            self.setCursor(Qt.ClosedHandCursor)
            return

        if event.button() == Qt.RightButton:
            self.context_menu_requested.emit(event.globalPos(), self.elements_at(cp))
            return

        if event.button() != Qt.LeftButton:
            return

        # Live viewport resize handle
        if self._hit_viewport_handle(vp):
            self._mode = "viewport_resize"
            self._vp_start_size = (self.screen_obj.width, self.screen_obj.height)
            self._before_state = self._capture_state()
            self._before_sel = list(self.selected_ids)
            return

        # Markup tools (pen, line, arrow, eraser)
        if self.active_tool in MARKUP_TOOLS:
            self._before_state = self._capture_state()
            self._before_sel = list(self.selected_ids)
            if self.active_tool == "markup_eraser":
                self._mode = "markup_erase"
                self._erase_changed = self._erase_at(cp)
                if self._erase_changed:
                    self.update()
            elif self.active_tool == "markup_pen":
                self._mode = "markup_draw"
                self._active_stroke = MarkupStroke(
                    kind="pen",
                    points=[[cp.x(), cp.y()]],
                    width=self.markup_width,
                )
            else:
                if self.active_tool == "markup_arrow":
                    kind = "arrow"
                elif self.active_tool == "markup_box":
                    kind = "box"
                else:
                    kind = "line"
                self._mode = "markup_draw"
                self._active_stroke = MarkupStroke(
                    kind=kind,
                    points=[[cp.x(), cp.y()], [cp.x(), cp.y()]],
                    width=self.markup_width,
                )
            self.update()
            return

        # Draw mode (widget or combo)
        if self.active_tool != "select":
            self._mode = "draw"
            sx = self._snap_val(cp.x())
            sy = self._snap_val(cp.y())
            self._draw_rect = Rect(sx, sy, 1, 1)
            self._before_state = self._capture_state()
            self._before_sel = list(self.selected_ids)
            return

        # Interactive tab header switching on tab_container
        tab_el_id, tab_idx = self._hit_tab_header(cp)
        if tab_el_id is not None and tab_idx >= 0:
            el = self.screen_obj.get_element(tab_el_id)
            if el is not None and int(el.props.get("active_tab", 0)) != tab_idx:
                before = self._capture_state()
                before_sel = list(self.selected_ids)
                el.props["active_tab"] = tab_idx
                self.set_selection([el.id])
                self.refresh()
                self.layout_mutated.emit("Switch Tab", before, before_sel)
                return

        # Resize handle check
        rid, rhandle = self._hit_resize_handle(cp)
        if rid is not None:
            self._mode = "resize"
            self._resize_target_id = rid
            self._resize_handle = rhandle
            self._resize_start_rect = copy.deepcopy(self.get_layout().rects[rid])
            self._before_state = self._capture_state()
            self._before_sel = list(self.selected_ids)
            return

        # Element hit / selection / move
        hit_ids = self.elements_at(cp)
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        hit_id: Optional[str] = hit_ids[0] if hit_ids else None
        # Keep currently selected element (even if behind another) when clicking inside it to drag
        if not shift and len(self.selected_ids) == 1 and self.selected_ids[0] in hit_ids:
            hit_id = self.selected_ids[0]
        if hit_id is not None:
            if shift:
                new_sel = list(self.selected_ids)
                if hit_id in new_sel:
                    new_sel.remove(hit_id)
                else:
                    new_sel.append(hit_id)
                self.set_selection(new_sel)
            elif hit_id not in self.selected_ids:
                self.set_selection([hit_id])

            el = self.screen_obj.get_element(hit_id)
            if el and not el.locked and hit_id in self.selected_ids:
                self._mode = "move"
                layout = self.get_layout()
                self._move_start_rects = {
                    eid: copy.deepcopy(layout.rects[eid])
                    for eid in self.selected_ids
                    if eid in layout.rects and not (self.screen_obj.get_element(eid).locked)
                }
                self._before_state = self._capture_state()
                self._before_sel = list(self.selected_ids)
            return

        # Otherwise start marquee selection
        if not shift:
            self.set_selection([])
        self._mode = "marquee"
        self._marquee_rect = QRectF(vp, vp)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        vp = _event_pos_f(event)
        cp = self.view_to_canvas(vp)
        self._cursor_canvas = cp
        self.cursor_moved.emit(cp.x(), cp.y())

        if self._mode == "pan":
            self.pan_x = self._drag_pan_start[0] + (vp.x() - self._drag_start_view.x())
            self.pan_y = self._drag_pan_start[1] + (vp.y() - self._drag_start_view.y())
            self.update()
            return

        if self._mode == "viewport_resize":
            dx = (vp.x() - self._drag_start_view.x()) / self.zoom
            dy = (vp.y() - self._drag_start_view.y()) / self.zoom
            nw = max(200, int(round((self._vp_start_size[0] + dx) / 4.0) * 4))
            nh = max(160, int(round((self._vp_start_size[1] + dy) / 4.0) * 4))
            scr = self.screen_obj
            scr.width = nw
            scr.height = nh
            scr.preset_name = "Custom"
            self.viewport_resized.emit(nw, nh)
            self.refresh()
            return

        if self._mode == "markup_erase":
            if self._erase_at(cp):
                self._erase_changed = True
                self.update()
            return

        if self._mode == "markup_draw" and self._active_stroke is not None:
            if self._active_stroke.kind == "pen":
                lx, ly = self._active_stroke.points[-1]
                if math.hypot(cp.x() - lx, cp.y() - ly) >= 2.0:
                    self._active_stroke.points.append([cp.x(), cp.y()])
            elif self._active_stroke.kind == "box":
                start = QPointF(self._active_stroke.points[0][0], self._active_stroke.points[0][1])
                end = _snap_square_end(start, cp) if (event.modifiers() & Qt.ShiftModifier) else cp
                self._active_stroke.points[-1] = [end.x(), end.y()]
            else:
                start = QPointF(self._active_stroke.points[0][0], self._active_stroke.points[0][1])
                end = _snap_45_deg(start, cp) if (event.modifiers() & Qt.ShiftModifier) else cp
                self._active_stroke.points[-1] = [end.x(), end.y()]
            self.update()
            return

        if self._mode == "draw" and self._draw_rect is not None:
            ex = self._snap_val(cp.x())
            ey = self._snap_val(cp.y())
            self._draw_rect = Rect(
                self._draw_rect.x,
                self._draw_rect.y,
                ex - self._draw_rect.x,
                ey - self._draw_rect.y,
            )
            self.update()
            return

        if self._mode == "move" and self._move_start_rects:
            dx = cp.x() - self._drag_start_canvas.x()
            dy = cp.y() - self._drag_start_canvas.y()
            scr = self.screen_obj
            layout = self.get_layout()
            moving_set = set(self._move_start_rects.keys())
            primary_id = next(iter(self._move_start_rects.keys()))
            primary_el = scr.get_element(primary_id)
            start_r = self._move_start_rects[primary_id]
            cand = Rect(self._snap_val(start_r.x + dx), self._snap_val(start_r.y + dy), start_r.w, start_r.h)

            snapped, guides = snap_rect_to_buffer(
                scr,
                layout,
                moving_set,
                cand,
                primary_el.parent_id if primary_el else None,
                primary_el.tab_index if primary_el else 0,
            )
            self._guides = guides
            final_dx = snapped.x - start_r.x
            final_dy = snapped.y - start_r.y
            for eid, sr in self._move_start_rects.items():
                set_element_abs_rect(scr, eid, Rect(sr.x + final_dx, sr.y + final_dy, sr.w, sr.h))
            self.refresh()
            return

        if self._mode == "resize" and self._resize_target_id and self._resize_start_rect:
            sr = self._resize_start_rect
            h = self._resize_handle
            x1, y1, x2, y2 = sr.left, sr.top, sr.right, sr.bottom
            nx = self._snap_val(cp.x())
            ny = self._snap_val(cp.y())
            if "w" in h:
                x1 = min(x2 - 8.0, nx)
            if "e" in h:
                x2 = max(x1 + 8.0, nx)
            if "n" in h:
                y1 = min(y2 - 8.0, ny)
            if "s" in h:
                y2 = max(y1 + 8.0, ny)
            set_element_abs_rect(self.screen_obj, self._resize_target_id, Rect(x1, y1, x2 - x1, y2 - y1))
            self.refresh()
            return

        if self._mode == "marquee" and self._marquee_rect is not None:
            self._marquee_rect = QRectF(self._drag_start_view, vp)
            self.update()
            return

        # Hover feedback
        if self._hit_viewport_handle(vp):
            self.setCursor(Qt.SizeFDiagCursor)
        elif self.active_tool != "select":
            self.setCursor(Qt.CrossCursor)
        else:
            rid, rhandle = self._hit_resize_handle(cp)
            if rid is not None:
                self.setCursor(self._cursor_for_handle(rhandle))
            else:
                self.setCursor(Qt.ArrowCursor)

        hid = self._hit_element(cp)
        if hid != self.hovered_id:
            self.hovered_id = hid
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._mode == "pan":
            self._mode = "idle"
            self.setCursor(Qt.ArrowCursor if self.active_tool == "select" else Qt.CrossCursor)
            return

        if self._mode == "viewport_resize":
            self._mode = "idle"
            if self._before_state is not None:
                self.layout_mutated.emit("Resize Viewport", self._before_state, self._before_sel)
            self._before_state = None
            return

        if self._mode == "markup_erase":
            self._mode = "idle"
            if self._erase_changed and self._before_state is not None:
                self.refresh()
                self.layout_mutated.emit("Erase Markup", self._before_state, self._before_sel)
            self._erase_changed = False
            self._before_state = None
            return

        if self._mode == "markup_draw" and self._active_stroke is not None:
            st = self._active_stroke
            self._active_stroke = None
            self._mode = "idle"
            valid = False
            if len(st.points) >= 2:
                if st.kind == "pen":
                    valid = True
                elif st.kind == "box":
                    valid = (
                        abs(st.points[-1][0] - st.points[0][0]) >= 3.0
                        or abs(st.points[-1][1] - st.points[0][1]) >= 3.0
                    )
                else:
                    valid = math.hypot(st.points[-1][0] - st.points[0][0], st.points[-1][1] - st.points[0][1]) >= 2.0
            if valid:
                layer = self.screen_obj.get_or_create_markup_layer_for_color(self.markup_color)
                layer.visible = True
                layer.strokes.append(st)
                self.selected_markup_id = layer.id
                self.refresh()
                if self._before_state is not None:
                    self.layout_mutated.emit(f"Markup ({layer.name})", self._before_state, self._before_sel)
            self._before_state = None
            self.update()
            return

        if self._mode == "draw" and self._draw_rect is not None:
            nr = self._draw_rect.normalized()
            self._draw_rect = None
            self._mode = "idle"
            scr = self.screen_obj
            parent_id, tab_index = self._target_container_for_placement()

            if self.active_tool.startswith("combo:") and self.active_combo is not None:
                combo = self.active_combo
                if nr.w < 16 or nr.h < 16:
                    target = Rect(nr.x, nr.y, combo.default_w, combo.default_h)
                else:
                    target = nr
                ids = stamp_combo(scr, combo, target, parent_id=parent_id, tab_index=tab_index)
                if ids:
                    self.set_selection([ids[0]])
                self.refresh()
                if self._before_state is not None:
                    self.layout_mutated.emit(f"Place Combo: {combo.name}", self._before_state, self._before_sel)
            elif self.active_tool in WIDGET_CATALOG:
                spec = WIDGET_CATALOG[self.active_tool]
                if nr.w < 8 or nr.h < 8:
                    target = Rect(nr.x, nr.y, spec.default_w, spec.default_h)
                else:
                    target = nr
                el = create_element(scr, self.active_tool, target, parent_id=parent_id, tab_index=tab_index)
                self.set_selection([el.id])
                self.refresh()
                if self._before_state is not None:
                    self.layout_mutated.emit(f"Add {spec.display_name}", self._before_state, self._before_sel)

            self._before_state = None
            self.set_tool("select")
            return

        if self._mode == "move":
            self._mode = "idle"
            self._guides = []
            dc = self._drag_start_canvas - self.view_to_canvas(_event_pos_f(event))
            if abs(dc.x()) > 0.5 or abs(dc.y()) > 0.5:
                if self._before_state is not None:
                    self.layout_mutated.emit("Move Elements", self._before_state, self._before_sel)
            self._move_start_rects = {}
            self._before_state = None
            self.update()
            return

        if self._mode == "resize":
            self._mode = "idle"
            if self._before_state is not None:
                self.layout_mutated.emit("Resize Element", self._before_state, self._before_sel)
            self._resize_target_id = None
            self._resize_start_rect = None
            self._before_state = None
            return

        if self._mode == "marquee" and self._marquee_rect is not None:
            mr = self._marquee_rect.normalized()
            self._marquee_rect = None
            self._mode = "idle"
            p1 = self.view_to_canvas(mr.topLeft())
            p2 = self.view_to_canvas(mr.bottomRight())
            cbox = Rect(p1.x(), p1.y(), p2.x() - p1.x(), p2.y() - p1.y())
            layout = self.get_layout()
            found: list[str] = []
            for el in self.screen_obj.elements:
                if el.id in layout.visible_ids and el.id in layout.rects:
                    if cbox.intersects(layout.rects[el.id]):
                        found.append(el.id)
            self.set_selection(found)
            return

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key_Space:
            self._space_held = True
            self.setCursor(Qt.OpenHandCursor)
            return
        if key == Qt.Key_Escape:
            self.set_tool("select")
            return
        if key == Qt.Key_0:
            self.fit_to_view()
            return
        if key == Qt.Key_1:
            self.set_zoom(1.0)
            return
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and self.selected_ids:
            step = float(self.screen_obj.grid_size) if (mods & Qt.ShiftModifier) else 1.0
            dx = -step if key == Qt.Key_Left else (step if key == Qt.Key_Right else 0.0)
            dy = -step if key == Qt.Key_Up else (step if key == Qt.Key_Down else 0.0)
            before = self._capture_state()
            before_sel = list(self.selected_ids)
            layout = self.get_layout()
            moved = False
            for eid in self.selected_ids:
                el = self.screen_obj.get_element(eid)
                if el and not el.locked and eid in layout.rects:
                    r = layout.rects[eid]
                    set_element_abs_rect(self.screen_obj, eid, Rect(r.x + dx, r.y + dy, r.w, r.h))
                    moved = True
            if moved:
                self.refresh()
                self.layout_mutated.emit("Nudge Elements", before, before_sel)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Space:
            self._space_held = False
            self.setCursor(Qt.ArrowCursor if self.active_tool == "select" else Qt.CrossCursor)
            return
        super().keyReleaseEvent(event)
