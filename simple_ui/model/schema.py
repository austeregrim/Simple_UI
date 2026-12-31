"""Core data structures, layout resolution, and serialization for Simple UI."""

from __future__ import annotations

import copy
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from simple_ui.model.presets import (
    TAB_HEADER_H,
    WIDGET_CATALOG,
    WIDGET_TYPE_ALIASES,
    get_preset_by_name,
    markup_color_name,
)


def new_uid(prefix: str = "el") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def top(self) -> float:
        return self.y

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w * 0.5

    @property
    def cy(self) -> float:
        return self.y + self.h * 0.5

    def contains(self, px: float, py: float) -> bool:
        return self.left <= px <= self.right and self.top <= py <= self.bottom

    def intersects(self, other: "Rect") -> bool:
        return not (
            other.right < self.left
            or other.left > self.right
            or other.bottom < self.top
            or other.top > self.bottom
        )

    def normalized(self) -> "Rect":
        x, y, w, h = self.x, self.y, self.w, self.h
        if w < 0:
            x += w
            w = -w
        if h < 0:
            y += h
            h = -h
        return Rect(x, y, w, h)

    def to_dict(self) -> dict[str, float]:
        return {
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "w": round(self.w, 2),
            "h": round(self.h, 2),
        }


ANCHOR_OPTIONS = [
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
    "center",
    "stretch",
]

LAYOUT_HINTS = ["free", "hbox", "vbox", "grid"]
ELEMENT_STATES = ["default", "focused", "active", "disabled"]


@dataclass
class UIElement:
    id: str
    name: str
    widget_type: str
    parent_id: Optional[str] = None
    tab_index: int = 0
    num_id: int = 0

    sizing_mode: str = "static"  # "static" | "dynamic"
    # Static coords relative to parent content rect
    x: float = 0.0
    y: float = 0.0
    w: float = 120.0
    h: float = 38.0
    # Dynamic ratios (0..1) relative to parent content rect
    rx: float = 0.0
    ry: float = 0.0
    rw: float = 0.2
    rh: float = 0.1

    anchor: str = "top-left"
    lock_aspect: bool = False
    aspect_ratio: float = 1.0
    min_w: float = 0.0
    min_h: float = 0.0
    max_w: float = 0.0
    max_h: float = 0.0

    buffer_override: Optional[float] = None
    padding: float = 10.0
    layout_hint: str = "free"
    gap: float = 8.0

    visible: bool = True
    locked: bool = False

    props: dict[str, Any] = field(default_factory=dict)

    state: str = "default"
    focus_order: Optional[int] = None
    navigates_to: str = ""
    ai_notes: str = ""

    @property
    def is_container(self) -> bool:
        spec = WIDGET_CATALOG.get(self.widget_type)
        return bool(spec and spec.is_container)

    def accent_color(self) -> str:
        for key in ("accent_color", "border_color"):
            custom = self.props.get(key)
            if isinstance(custom, str) and custom.startswith("#") and len(custom) in (4, 7):
                return custom
        spec = WIDGET_CATALOG.get(self.widget_type)
        return spec.color if spec else "#64748B"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "widget_type": self.widget_type,
            "parent_id": self.parent_id,
            "tab_index": self.tab_index,
            "sizing_mode": self.sizing_mode,
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "w": round(self.w, 3),
            "h": round(self.h, 3),
            "rx": round(self.rx, 5),
            "ry": round(self.ry, 5),
            "rw": round(self.rw, 5),
            "rh": round(self.rh, 5),
            "anchor": self.anchor,
            "lock_aspect": self.lock_aspect,
            "aspect_ratio": round(self.aspect_ratio, 5),
            "min_w": round(self.min_w, 2),
            "min_h": round(self.min_h, 2),
            "max_w": round(self.max_w, 2),
            "max_h": round(self.max_h, 2),
            "buffer_override": self.buffer_override,
            "padding": round(self.padding, 2),
            "layout_hint": self.layout_hint,
            "gap": round(self.gap, 2),
            "visible": self.visible,
            "locked": self.locked,
            "props": copy.deepcopy(self.props),
            "state": self.state,
            "focus_order": self.focus_order,
            "navigates_to": self.navigates_to,
            "ai_notes": self.ai_notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UIElement":
        raw_type = str(data.get("widget_type", "container"))
        wtype = WIDGET_TYPE_ALIASES.get(raw_type, raw_type)
        if wtype not in WIDGET_CATALOG:
            wtype = "container"
        spec = WIDGET_CATALOG[wtype]
        props = copy.deepcopy(spec.default_props)
        props.update(copy.deepcopy(data.get("props", {})))
        raw_focus = data.get("focus_order")
        if raw_focus is None:
            focus_order = None
        else:
            fi = int(raw_focus)
            focus_order = fi if fi > 0 else None
        return cls(
            id=str(data.get("id") or new_uid("el")),
            name=str(data.get("name") or spec.display_name),
            widget_type=wtype,
            parent_id=data.get("parent_id"),
            tab_index=int(data.get("tab_index", 0)),
            sizing_mode=str(data.get("sizing_mode", "static")),
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            w=float(data.get("w", spec.default_w)),
            h=float(data.get("h", spec.default_h)),
            rx=float(data.get("rx", 0.0)),
            ry=float(data.get("ry", 0.0)),
            rw=float(data.get("rw", 0.2)),
            rh=float(data.get("rh", 0.1)),
            anchor=str(data.get("anchor", "top-left")),
            lock_aspect=bool(data.get("lock_aspect", False)),
            aspect_ratio=float(data.get("aspect_ratio", 1.0) or 1.0),
            min_w=float(data.get("min_w", 0.0)),
            min_h=float(data.get("min_h", 0.0)),
            max_w=float(data.get("max_w", 0.0)),
            max_h=float(data.get("max_h", 0.0)),
            buffer_override=(
                None if data.get("buffer_override") is None else float(data["buffer_override"])
            ),
            padding=float(data.get("padding", 10.0)),
            layout_hint=str(data.get("layout_hint", "free")),
            gap=float(data.get("gap", 8.0)),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            props=props,
            state=str(data.get("state", "default")),
            focus_order=focus_order,
            navigates_to=str(data.get("navigates_to", "")),
            ai_notes=str(data.get("ai_notes", "")),
        )


@dataclass
class MarkupStroke:
    """A single pen polyline, straight line, or arrow stroke in canvas coordinates."""

    kind: str  # "pen" | "line" | "arrow" | "box"
    points: list[list[float]] = field(default_factory=list)
    width: float = 2.5

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "points": [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in self.points],
            "width": round(float(self.width), 2),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MarkupStroke":
        raw_pts = data.get("points", [])
        pts = [[float(p[0]), float(p[1])] for p in raw_pts if isinstance(p, (list, tuple)) and len(p) >= 2]
        kind = str(data.get("kind", "pen"))
        if kind not in ("pen", "line", "arrow", "box"):
            kind = "pen"
        return cls(kind=kind, points=pts, width=max(1.0, float(data.get("width", 2.5))))


@dataclass
class MarkupLayer:
    """A color-grouped annotation drawing layer."""

    id: str = field(default_factory=lambda: new_uid("mk"))
    name: str = "Yellow Note"
    color: str = "#FACC15"
    visible: bool = True
    locked: bool = False
    ai_notes: str = ""
    strokes: list[MarkupStroke] = field(default_factory=list)

    def bounding_box(self) -> Optional[Rect]:
        xs: list[float] = []
        ys: list[float] = []
        for s in self.strokes:
            for p in s.points:
                xs.append(float(p[0]))
                ys.append(float(p[1]))
        if not xs:
            return None
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        return Rect(min_x, min_y, max(1.0, max_x - min_x), max(1.0, max_y - min_y))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "visible": bool(self.visible),
            "locked": bool(self.locked),
            "ai_notes": self.ai_notes,
            "strokes": [s.to_dict() for s in self.strokes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MarkupLayer":
        color = str(data.get("color", "#FACC15"))
        return cls(
            id=str(data.get("id") or new_uid("mk")),
            name=str(data.get("name") or markup_color_name(color)),
            color=color,
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            ai_notes=str(data.get("ai_notes", "")),
            strokes=[MarkupStroke.from_dict(s) for s in data.get("strokes", [])],
        )


@dataclass
class Screen:
    id: str = field(default_factory=lambda: new_uid("scr"))
    name: str = "Main Screen"
    width: int = 720
    height: int = 480
    preset_name: str = "RG34XXSP 3:2"
    default_sizing_mode: str = "static"  # "static" | "dynamic"
    global_buffer: float = 10.0
    buffer_enabled: bool = True
    check_parent_padding: bool = True
    check_canvas_edges: bool = False
    grid_size: int = 8
    show_grid: bool = True
    snap_to_grid: bool = True
    snap_to_guides: bool = True
    snap_to_buffer: bool = True
    show_safe_zone: bool = False
    safe_margins: tuple[int, int, int, int] = (0, 0, 0, 0)  # top, right, bottom, left
    elements: list[UIElement] = field(default_factory=list)
    markup_layers: list[MarkupLayer] = field(default_factory=list)
    # Runtime-only directory of the loaded .sui.json for resolving relative image_path values
    source_dir: str = ""

    def get_markup_layer(self, layer_id: Optional[str]) -> Optional[MarkupLayer]:
        if not layer_id:
            return None
        for ml in self.markup_layers:
            if ml.id == layer_id:
                return ml
        return None

    def get_or_create_markup_layer_for_color(self, color: str, default_name: str = "") -> MarkupLayer:
        norm = color.upper()
        for ml in self.markup_layers:
            if ml.color.upper() == norm:
                return ml
        layer = MarkupLayer(
            id=new_uid("mk"),
            name=default_name or markup_color_name(color),
            color=color,
        )
        self.markup_layers.append(layer)
        return layer

    def get_element(self, element_id: Optional[str]) -> Optional[UIElement]:
        if not element_id:
            return None
        for el in self.elements:
            if el.id == element_id:
                return el
        return None

    def children_of(self, parent_id: Optional[str], tab_index: Optional[int] = None) -> list[UIElement]:
        out = [e for e in self.elements if e.parent_id == parent_id]
        if tab_index is not None:
            out = [e for e in out if e.tab_index == tab_index]
        return out

    def descendants_of(self, element_id: str) -> list[UIElement]:
        found: list[UIElement] = []
        queue = [element_id]
        seen = {element_id}
        while queue:
            pid = queue.pop(0)
            for el in self.elements:
                if el.parent_id == pid and el.id not in seen:
                    seen.add(el.id)
                    found.append(el)
                    queue.append(el.id)
        return found

    def effective_buffer(self, el: UIElement) -> float:
        if el.buffer_override is not None:
            return max(0.0, float(el.buffer_override))
        return max(0.0, float(self.global_buffer))

    def unique_name(self, base_name: str) -> str:
        existing = {el.name for el in self.elements}
        if base_name not in existing:
            return base_name
        idx = 2
        while f"{base_name} {idx}" in existing:
            idx += 1
        return f"{base_name} {idx}"

    def assign_num_ids(self) -> None:
        """Assign deterministic 1-based display IDs in tree traversal order."""
        counter = 1
        seen: set[str] = set()

        def visit(parent_id: Optional[str]) -> None:
            nonlocal counter
            for el in self.elements:
                if el.parent_id == parent_id and el.id not in seen:
                    seen.add(el.id)
                    el.num_id = counter
                    counter += 1
                    visit(el.id)

        visit(None)
        for el in self.elements:
            if el.id not in seen:
                el.num_id = counter
                counter += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "width": int(self.width),
            "height": int(self.height),
            "preset_name": self.preset_name,
            "default_sizing_mode": self.default_sizing_mode,
            "global_buffer": float(self.global_buffer),
            "buffer_enabled": bool(self.buffer_enabled),
            "check_parent_padding": bool(self.check_parent_padding),
            "check_canvas_edges": bool(self.check_canvas_edges),
            "grid_size": int(self.grid_size),
            "show_grid": bool(self.show_grid),
            "snap_to_grid": bool(self.snap_to_grid),
            "snap_to_guides": bool(self.snap_to_guides),
            "snap_to_buffer": bool(self.snap_to_buffer),
            "show_safe_zone": bool(self.show_safe_zone),
            "safe_margins": list(self.safe_margins),
            "elements": [el.to_dict() for el in self.elements],
            "markup_layers": [ml.to_dict() for ml in self.markup_layers],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Screen":
        sm = data.get("safe_margins", [0, 0, 0, 0])
        if len(sm) != 4:
            sm = [0, 0, 0, 0]
        screen = cls(
            id=str(data.get("id") or new_uid("scr")),
            name=str(data.get("name", "Main Screen")),
            width=max(64, int(data.get("width", 720))),
            height=max(64, int(data.get("height", 480))),
            preset_name=str(data.get("preset_name", "Custom")),
            default_sizing_mode=str(data.get("default_sizing_mode", "static")),
            global_buffer=float(data.get("global_buffer", 10.0)),
            buffer_enabled=bool(data.get("buffer_enabled", True)),
            check_parent_padding=bool(data.get("check_parent_padding", True)),
            check_canvas_edges=bool(data.get("check_canvas_edges", False)),
            grid_size=max(2, int(data.get("grid_size", 8))),
            show_grid=bool(data.get("show_grid", True)),
            snap_to_grid=bool(data.get("snap_to_grid", True)),
            snap_to_guides=bool(data.get("snap_to_guides", True)),
            snap_to_buffer=bool(data.get("snap_to_buffer", True)),
            show_safe_zone=bool(data.get("show_safe_zone", False)),
            safe_margins=(int(sm[0]), int(sm[1]), int(sm[2]), int(sm[3])),
            elements=[UIElement.from_dict(d) for d in data.get("elements", [])],
            markup_layers=[MarkupLayer.from_dict(d) for d in data.get("markup_layers", [])],
        )
        screen.assign_num_ids()
        return screen


@dataclass
class Project:
    schema_version: str = "1.0"
    name: str = "Untitled Layout"
    screens: list[Screen] = field(default_factory=list)
    active_screen_id: str = ""

    def __post_init__(self) -> None:
        if not self.screens:
            s = Screen(name="Main Screen")
            self.screens = [s]
            self.active_screen_id = s.id
        elif not self.active_screen_id or not self.get_screen(self.active_screen_id):
            self.active_screen_id = self.screens[0].id

    def get_screen(self, screen_id: str) -> Optional[Screen]:
        for s in self.screens:
            if s.id == screen_id:
                return s
        return None

    @property
    def active_screen(self) -> Screen:
        s = self.get_screen(self.active_screen_id)
        if s is None:
            s = self.screens[0]
            self.active_screen_id = s.id
        return s

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "active_screen_id": self.active_screen_id,
            "screens": [s.to_dict() for s in self.screens],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        screens = [Screen.from_dict(s) for s in data.get("screens", [])]
        if not screens:
            screens = [Screen(name="Main Screen")]
        return cls(
            schema_version=str(data.get("schema_version", "1.0")),
            name=str(data.get("name", "Untitled Layout")),
            screens=screens,
            active_screen_id=str(data.get("active_screen_id", screens[0].id)),
        )

    def save_json(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load_json(cls, path: str) -> "Project":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        src_dir = str(Path(path).resolve().parent)
        # Accept either a full Project dict or a bare Screen dict
        if "screens" in data:
            proj = cls.from_dict(data)
        else:
            screen = Screen.from_dict(data)
            proj = cls(name=screen.name, screens=[screen], active_screen_id=screen.id)
        for s in proj.screens:
            s.source_dir = src_dir
        return proj


@dataclass
class LayoutResult:
    rects: dict[str, Rect]
    content_rects: dict[str, Rect]
    visible_ids: set[str]


def container_content_rect(el: UIElement, abs_rect: Rect) -> Rect:
    """Return inner content box where children live (excludes tab header for tab_container)."""
    if el.widget_type == "tab_container":
        header_h = min(TAB_HEADER_H, max(0.0, abs_rect.h))
        return Rect(abs_rect.x, abs_rect.y + header_h, abs_rect.w, max(0.0, abs_rect.h - header_h))
    return Rect(abs_rect.x, abs_rect.y, abs_rect.w, abs_rect.h)


def resolve_layout(screen: Screen, include_inactive_tabs: bool = False) -> LayoutResult:
    """Resolve absolute canvas rects for all elements in tree order."""
    screen.assign_num_ids()
    rects: dict[str, Rect] = {}
    content_rects: dict[str, Rect] = {}
    visible_ids: set[str] = set()
    root_rect = Rect(0.0, 0.0, float(screen.width), float(screen.height))
    by_parent: dict[Optional[str], list[UIElement]] = {}
    for el in screen.elements:
        by_parent.setdefault(el.parent_id, []).append(el)

    visited: set[str] = set()

    def _resolve_node(el: UIElement, parent_content: Rect, parent_visible: bool) -> None:
        if el.id in visited:
            return
        visited.add(el.id)

        pw = max(1.0, parent_content.w)
        ph = max(1.0, parent_content.h)

        if el.sizing_mode == "dynamic":
            w = el.rw * pw
            h = el.rh * ph
            if el.min_w > 0:
                w = max(w, el.min_w)
            if el.max_w > 0:
                w = min(w, el.max_w)
            if el.lock_aspect and el.aspect_ratio > 0:
                h = w / el.aspect_ratio
            if el.min_h > 0:
                h = max(h, el.min_h)
            if el.max_h > 0:
                h = min(h, el.max_h)
            if el.lock_aspect and el.aspect_ratio > 0 and (el.min_h > 0 or el.max_h > 0):
                w = h * el.aspect_ratio
                if el.min_w > 0:
                    w = max(w, el.min_w)
                if el.max_w > 0:
                    w = min(w, el.max_w)
            x = parent_content.x + el.rx * pw
            y = parent_content.y + el.ry * ph
        else:
            x = parent_content.x + el.x
            y = parent_content.y + el.y
            w = el.w
            h = el.h
            if el.min_w > 0:
                w = max(w, el.min_w)
            if el.max_w > 0:
                w = min(w, el.max_w)
            if el.min_h > 0:
                h = max(h, el.min_h)
            if el.max_h > 0:
                h = min(h, el.max_h)

        w = max(4.0, w)
        h = max(4.0, h)
        abs_rect = Rect(x, y, w, h)
        rects[el.id] = abs_rect

        is_vis = parent_visible and el.visible
        if is_vis:
            visible_ids.add(el.id)

        if el.is_container:
            c_rect = container_content_rect(el, abs_rect)
            content_rects[el.id] = c_rect
            active_tab = int(el.props.get("active_tab", 0)) if el.widget_type == "tab_container" else 0
            for child in by_parent.get(el.id, []):
                child_vis = is_vis
                if el.widget_type == "tab_container" and not include_inactive_tabs:
                    if child.tab_index != active_tab:
                        child_vis = False
                _resolve_node(child, c_rect, child_vis)

    for el in by_parent.get(None, []):
        _resolve_node(el, root_rect, True)

    # Safety pass for any orphaned elements whose parent_id no longer exists
    for el in screen.elements:
        if el.id not in visited:
            el.parent_id = None
            _resolve_node(el, root_rect, True)

    return LayoutResult(rects=rects, content_rects=content_rects, visible_ids=visible_ids)


def parent_content_rect_for(screen: Screen, layout: LayoutResult, parent_id: Optional[str]) -> Rect:
    if parent_id and parent_id in layout.content_rects:
        return layout.content_rects[parent_id]
    return Rect(0.0, 0.0, float(screen.width), float(screen.height))


def set_element_abs_rect(
    screen: Screen,
    element_id: str,
    new_abs_rect: Rect,
    layout: Optional[LayoutResult] = None,
) -> None:
    """Update both static (px) and dynamic (%) coordinates from an absolute canvas rect."""
    el = screen.get_element(element_id)
    if el is None:
        return
    if layout is None:
        layout = resolve_layout(screen, include_inactive_tabs=True)
    p_rect = parent_content_rect_for(screen, layout, el.parent_id)
    pw = max(1.0, p_rect.w)
    ph = max(1.0, p_rect.h)
    r = new_abs_rect.normalized()
    w = max(4.0, r.w)
    h = max(4.0, r.h)
    el.x = r.x - p_rect.x
    el.y = r.y - p_rect.y
    el.w = w
    el.h = h
    el.rx = el.x / pw
    el.ry = el.y / ph
    el.rw = w / pw
    el.rh = h / ph
    if h > 0:
        el.aspect_ratio = w / h


def convert_sizing_mode(screen: Screen, element_id: str, target_mode: str) -> None:
    """Losslessly convert an element between static and dynamic sizing modes."""
    el = screen.get_element(element_id)
    if el is None or target_mode not in ("static", "dynamic"):
        return
    layout = resolve_layout(screen, include_inactive_tabs=True)
    abs_rect = layout.rects.get(el.id)
    if abs_rect is None:
        el.sizing_mode = target_mode
        return
    set_element_abs_rect(screen, element_id, abs_rect, layout)
    el.sizing_mode = target_mode


def reparent_element(
    screen: Screen,
    element_id: str,
    new_parent_id: Optional[str],
    tab_index: int = 0,
) -> bool:
    """Reparent an element while preserving its visual canvas position."""
    el = screen.get_element(element_id)
    if el is None:
        return False
    if new_parent_id == element_id:
        return False
    if new_parent_id is not None:
        new_parent = screen.get_element(new_parent_id)
        if new_parent is None or not new_parent.is_container:
            return False
        desc_ids = {d.id for d in screen.descendants_of(element_id)}
        if new_parent_id in desc_ids:
            return False

    layout = resolve_layout(screen, include_inactive_tabs=True)
    abs_rect = layout.rects.get(element_id)
    el.parent_id = new_parent_id
    el.tab_index = max(0, int(tab_index))
    if abs_rect is not None:
        set_element_abs_rect(screen, element_id, abs_rect, layout)
    return True


def create_element(
    screen: Screen,
    widget_type: str,
    abs_rect: Optional[Rect] = None,
    parent_id: Optional[str] = None,
    tab_index: int = 0,
    name: Optional[str] = None,
    sizing_mode: Optional[str] = None,
) -> UIElement:
    spec = WIDGET_CATALOG[widget_type]
    mode = sizing_mode or screen.default_sizing_mode
    el = UIElement(
        id=new_uid("el"),
        name=screen.unique_name(name or spec.display_name),
        widget_type=widget_type,
        parent_id=parent_id,
        tab_index=tab_index,
        sizing_mode=mode,
        w=spec.default_w,
        h=spec.default_h,
        props=copy.deepcopy(spec.default_props),
        padding=screen.global_buffer,
    )
    screen.elements.append(el)
    if abs_rect is not None:
        set_element_abs_rect(screen, el.id, abs_rect)
    else:
        layout = resolve_layout(screen, include_inactive_tabs=True)
        p_rect = parent_content_rect_for(screen, layout, parent_id)
        set_element_abs_rect(screen, el.id, Rect(p_rect.x + 20, p_rect.y + 20, spec.default_w, spec.default_h), layout)
    screen.assign_num_ids()
    return el


def apply_preset_to_screen(screen: Screen, preset_name: str) -> bool:
    preset = get_preset_by_name(preset_name)
    if preset is None:
        return False
    screen.preset_name = preset.name
    screen.width = preset.width
    screen.height = preset.height
    screen.safe_margins = preset.safe_margins
    if any(m > 0 for m in preset.safe_margins):
        screen.show_safe_zone = True
    return True
