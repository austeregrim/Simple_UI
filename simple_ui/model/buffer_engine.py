"""Buffer spacing violation detection and snap-to-buffer geometry."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from simple_ui.model.schema import LayoutResult, Rect, Screen, UIElement, parent_content_rect_for


def rect_distance(a: Rect, b: Rect) -> float:
    """Exact Euclidean minimum distance between two axis-aligned rectangles (0 if touching/overlapping)."""
    dx = max(0.0, b.left - a.right, a.left - b.right)
    dy = max(0.0, b.top - a.bottom, a.top - b.bottom)
    return math.hypot(dx, dy)


def closest_points_between_rects(a: Rect, b: Rect) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return a representative segment connecting the nearest faces/corners of two rects."""
    if a.right <= b.left:
        ax, bx = a.right, b.left
    elif b.right <= a.left:
        ax, bx = a.left, b.right
    else:
        ox = (max(a.left, b.left) + min(a.right, b.right)) * 0.5
        ax = bx = ox

    if a.bottom <= b.top:
        ay, by = a.bottom, b.top
    elif b.bottom <= a.top:
        ay, by = a.top, b.bottom
    else:
        oy = (max(a.top, b.top) + min(a.bottom, b.bottom)) * 0.5
        ay = by = oy

    return (ax, ay), (bx, by)


@dataclass
class BufferViolation:
    element_a: str
    element_b: Optional[str]  # None for canvas_edge
    kind: str  # "sibling" | "parent_padding" | "canvas_edge"
    distance: float
    required: float
    p1: tuple[float, float] = (0.0, 0.0)
    p2: tuple[float, float] = (0.0, 0.0)


@dataclass
class BufferReport:
    violations: list[BufferViolation] = field(default_factory=list)
    violated_ids: set[str] = field(default_factory=set)

    @property
    def ok(self) -> bool:
        return len(self.violations) == 0


def analyze_buffers(screen: Screen, layout: LayoutResult) -> BufferReport:
    """Analyze sibling buffer spacing, container inner padding, and optional canvas edges."""
    report = BufferReport()
    if not screen.buffer_enabled:
        return report

    visible_elements = [el for el in screen.elements if el.id in layout.visible_ids and el.id in layout.rects]

    # Group siblings by (parent_id, tab_index if parent is tab_container else 0)
    groups: dict[tuple[Optional[str], int], list[UIElement]] = {}
    for el in visible_elements:
        parent = screen.get_element(el.parent_id)
        tidx = el.tab_index if (parent and parent.widget_type == "tab_container") else 0
        groups.setdefault((el.parent_id, tidx), []).append(el)

    # 1. Sibling-to-sibling spacing checks
    for _, siblings in groups.items():
        n = len(siblings)
        for i in range(n):
            ea = siblings[i]
            ra = layout.rects[ea.id]
            ba = screen.effective_buffer(ea)
            for j in range(i + 1, n):
                eb = siblings[j]
                rb = layout.rects[eb.id]
                bb = screen.effective_buffer(eb)
                required = max(ba, bb)
                if required <= 0:
                    continue
                dist = rect_distance(ra, rb)
                if dist < required - 1e-3:
                    p1, p2 = closest_points_between_rects(ra, rb)
                    report.violations.append(
                        BufferViolation(
                            element_a=ea.id,
                            element_b=eb.id,
                            kind="sibling",
                            distance=dist,
                            required=required,
                            p1=p1,
                            p2=p2,
                        )
                    )
                    report.violated_ids.add(ea.id)
                    report.violated_ids.add(eb.id)

    # 2. Container inner padding checks (children vs parent's content_rect walls)
    if screen.check_parent_padding:
        for el in visible_elements:
            if not el.parent_id:
                continue
            parent = screen.get_element(el.parent_id)
            if parent is None or parent.id not in layout.content_rects:
                continue
            req = max(0.0, float(parent.padding))
            if req <= 0:
                continue
            c = layout.content_rects[parent.id]
            r = layout.rects[el.id]
            d_left = r.left - c.left
            d_right = c.right - r.right
            d_top = r.top - c.top
            d_bottom = c.bottom - r.bottom
            min_d = min(d_left, d_right, d_top, d_bottom)
            if min_d < req - 1e-3:
                if min_d == d_left:
                    p1, p2 = (c.left, r.cy), (r.left, r.cy)
                elif min_d == d_right:
                    p1, p2 = (r.right, r.cy), (c.right, r.cy)
                elif min_d == d_top:
                    p1, p2 = (r.cx, c.top), (r.cx, r.top)
                else:
                    p1, p2 = (r.cx, r.bottom), (r.cx, c.bottom)
                report.violations.append(
                    BufferViolation(
                        element_a=el.id,
                        element_b=parent.id,
                        kind="parent_padding",
                        distance=min_d,
                        required=req,
                        p1=p1,
                        p2=p2,
                    )
                )
                report.violated_ids.add(el.id)

    # 3. Optional canvas edge / safe zone checks for top-level elements
    if screen.check_canvas_edges:
        req = max(0.0, float(screen.global_buffer))
        if req > 0:
            st, sr, sb, sl = screen.safe_margins if screen.show_safe_zone else (0, 0, 0, 0)
            bounds = Rect(sl, st, max(1.0, screen.width - sl - sr), max(1.0, screen.height - st - sb))
            for el in visible_elements:
                if el.parent_id is not None:
                    continue
                r = layout.rects[el.id]
                d_left = r.left - bounds.left
                d_right = bounds.right - r.right
                d_top = r.top - bounds.top
                d_bottom = bounds.bottom - r.bottom
                min_d = min(d_left, d_right, d_top, d_bottom)
                if min_d < req - 1e-3:
                    if min_d == d_left:
                        p1, p2 = (bounds.left, r.cy), (r.left, r.cy)
                    elif min_d == d_right:
                        p1, p2 = (r.right, r.cy), (bounds.right, r.cy)
                    elif min_d == d_top:
                        p1, p2 = (r.cx, bounds.top), (r.cx, r.top)
                    else:
                        p1, p2 = (r.cx, r.bottom), (r.cx, bounds.bottom)
                    report.violations.append(
                        BufferViolation(
                            element_a=el.id,
                            element_b=None,
                            kind="canvas_edge",
                            distance=min_d,
                            required=req,
                            p1=p1,
                            p2=p2,
                        )
                    )
                    report.violated_ids.add(el.id)

    return report


@dataclass
class SnapGuide:
    orientation: str  # "v" | "h"
    pos: float
    start: float
    end: float
    kind: str = "align"  # "align" | "buffer"


def snap_rect_to_buffer(
    screen: Screen,
    layout: LayoutResult,
    moving_ids: set[str],
    candidate: Rect,
    parent_id: Optional[str],
    tab_index: int = 0,
    threshold: float = 7.0,
) -> tuple[Rect, list[SnapGuide]]:
    """Snap a moving rect cleanly to sibling buffer boundaries and/or alignment edges."""
    dx_best = 0.0
    dy_best = 0.0
    best_x_dist = threshold + 1e-6
    best_y_dist = threshold + 1e-6
    x_guide: Optional[SnapGuide] = None
    y_guide: Optional[SnapGuide] = None

    moving_buf = screen.global_buffer
    for mid in moving_ids:
        el = screen.get_element(mid)
        if el:
            moving_buf = max(moving_buf, screen.effective_buffer(el))

    parent = screen.get_element(parent_id)
    is_tab_parent = bool(parent and parent.widget_type == "tab_container")

    # Collect target sibling rects
    targets: list[tuple[Rect, float]] = []
    for el in screen.elements:
        if el.id in moving_ids or el.id not in layout.visible_ids or el.id not in layout.rects:
            continue
        if el.parent_id != parent_id:
            continue
        if is_tab_parent and el.tab_index != tab_index:
            continue
        targets.append((layout.rects[el.id], max(moving_buf, screen.effective_buffer(el))))

    for tr, req in targets:
        # Alignment snaps
        if screen.snap_to_guides:
            x_checks = [
                (candidate.left, tr.left, tr.left),
                (candidate.right, tr.right, tr.right),
                (candidate.cx, tr.cx, tr.cx),
            ]
            for c_val, t_val, g_pos in x_checks:
                d = abs(t_val - c_val)
                if d < best_x_dist:
                    best_x_dist = d
                    dx_best = t_val - c_val
                    x_guide = SnapGuide("v", g_pos, min(candidate.top, tr.top), max(candidate.bottom, tr.bottom), "align")

            y_checks = [
                (candidate.top, tr.top, tr.top),
                (candidate.bottom, tr.bottom, tr.bottom),
                (candidate.cy, tr.cy, tr.cy),
            ]
            for c_val, t_val, g_pos in y_checks:
                d = abs(t_val - c_val)
                if d < best_y_dist:
                    best_y_dist = d
                    dy_best = t_val - c_val
                    y_guide = SnapGuide("h", g_pos, min(candidate.left, tr.left), max(candidate.right, tr.right), "align")

        # Buffer boundary snaps
        if screen.snap_to_buffer and req > 0:
            # X buffer snap when vertically overlapping or close
            if candidate.bottom > tr.top - req and candidate.top < tr.bottom + req:
                for c_val, t_val in [(candidate.left, tr.right + req), (candidate.right, tr.left - req)]:
                    d = abs(t_val - c_val)
                    if d < best_x_dist:
                        best_x_dist = d
                        dx_best = t_val - c_val
                        x_guide = SnapGuide("v", t_val, min(candidate.top, tr.top), max(candidate.bottom, tr.bottom), "buffer")
            # Y buffer snap when horizontally overlapping or close
            if candidate.right > tr.left - req and candidate.left < tr.right + req:
                for c_val, t_val in [(candidate.top, tr.bottom + req), (candidate.bottom, tr.top - req)]:
                    d = abs(t_val - c_val)
                    if d < best_y_dist:
                        best_y_dist = d
                        dy_best = t_val - c_val
                        y_guide = SnapGuide("h", t_val, min(candidate.left, tr.left), max(candidate.right, tr.right), "buffer")

    # Container inner padding snap
    if screen.snap_to_buffer and parent is not None and parent.padding > 0:
        p_rect = parent_content_rect_for(screen, layout, parent_id)
        pad = parent.padding
        for c_val, t_val in [(candidate.left, p_rect.left + pad), (candidate.right, p_rect.right - pad)]:
            d = abs(t_val - c_val)
            if d < best_x_dist:
                best_x_dist = d
                dx_best = t_val - c_val
                x_guide = SnapGuide("v", t_val, p_rect.top, p_rect.bottom, "buffer")
        for c_val, t_val in [(candidate.top, p_rect.top + pad), (candidate.bottom, p_rect.bottom - pad)]:
            d = abs(t_val - c_val)
            if d < best_y_dist:
                best_y_dist = d
                dy_best = t_val - c_val
                y_guide = SnapGuide("h", t_val, p_rect.left, p_rect.right, "buffer")

    guides = [g for g in (x_guide, y_guide) if g is not None]
    snapped = Rect(candidate.x + dx_best, candidate.y + dy_best, candidate.w, candidate.h)
    return snapped, guides
