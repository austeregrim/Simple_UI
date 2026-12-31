"""Built-in and user-saved reusable UI combos."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from simple_ui.model.schema import (
    LayoutResult,
    Rect,
    Screen,
    UIElement,
    new_uid,
    resolve_layout,
    set_element_abs_rect,
)


def default_user_combos_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / "simple_ui" / "user_combos.json"


@dataclass
class ComboDefinition:
    id: str
    name: str
    category: str
    description: str
    default_w: float
    default_h: float
    # Normalized elements with local_id, parent_local_id, x,y,w,h relative to parent or combo origin
    elements_data: list[dict[str, Any]] = field(default_factory=list)
    builtin: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "default_w": self.default_w,
            "default_h": self.default_h,
            "elements_data": copy.deepcopy(self.elements_data),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], builtin: bool = False) -> "ComboDefinition":
        return cls(
            id=str(data.get("id") or new_uid("cmb")),
            name=str(data.get("name", "Custom Combo")),
            category=str(data.get("category", "Custom")),
            description=str(data.get("description", "")),
            default_w=float(data.get("default_w", 280)),
            default_h=float(data.get("default_h", 140)),
            elements_data=copy.deepcopy(data.get("elements_data", [])),
            builtin=builtin,
        )


def _el(
    local_id: str,
    name: str,
    wtype: str,
    x: float,
    y: float,
    w: float,
    h: float,
    parent: Optional[str] = None,
    tab_index: int = 0,
    padding: float = 10.0,
    props: Optional[dict[str, Any]] = None,
    ai_notes: str = "",
) -> dict[str, Any]:
    return {
        "local_id": local_id,
        "parent_local_id": parent,
        "name": name,
        "widget_type": wtype,
        "tab_index": tab_index,
        "x": x,
        "y": y,
        "w": w,
        "h": h,
        "padding": padding,
        "props": props or {},
        "ai_notes": ai_notes,
    }


BUILTIN_COMBOS: list[ComboDefinition] = [
    ComboDefinition(
        id="builtin_carousel",
        name="Item Selection Carousel",
        category="Navigation",
        description="Left/right buttons flanking a graphic preview, title, and page indicator.",
        default_w=380,
        default_h=196,
        builtin=True,
        elements_data=[
            _el("root", "Carousel", "container", 0, 0, 380, 196, padding=10,
                props={"text": "Item Carousel"}, ai_notes="Cycles through selectable items/ROMs/cards."),
            _el("prev", "Prev Item Btn", "button", 12, 74, 40, 44, parent="root",
                props={"text": "<"}, ai_notes="Select previous item (also D-Pad Left / L1)."),
            _el("art", "Item Preview", "graphic", 66, 12, 248, 108, parent="root",
                props={"text": "Item Art / Cover"}),
            _el("title", "Item Title", "label", 66, 132, 248, 22, parent="root",
                props={"text": "Selected Item Name", "text_align": "center", "font_size": 12}),
            _el("dots", "Page Indicator", "label", 66, 166, 248, 18, parent="root",
                props={"text": "●  ○  ○  ○  ○", "text_align": "center", "font_size": 10}),
            _el("next", "Next Item Btn", "button", 328, 74, 40, 44, parent="root",
                props={"text": ">"}, ai_notes="Select next item (also D-Pad Right / R1)."),
        ],
    ),
    ComboDefinition(
        id="builtin_player_controls",
        name="Media Player Controls",
        category="Media",
        description="Transport button set (Prev, Play/Pause, Next, Stop) with progress bar and timestamp.",
        default_w=340,
        default_h=102,
        builtin=True,
        elements_data=[
            _el("root", "Player Controls", "container", 0, 0, 340, 102, padding=10,
                props={"text": "Player Controls"}, ai_notes="Media/replay playback control strip."),
            _el("prog", "Seek Progress", "progressbar", 12, 12, 252, 18, parent="root",
                props={"value": 42, "text": ""}),
            _el("time", "Time Label", "label", 274, 11, 54, 20, parent="root",
                props={"text": "01:24", "text_align": "right", "font_size": 10}),
            _el("prev", "Prev Btn", "button", 12, 44, 68, 42, parent="root", props={"text": "|<<"}),
            _el("play", "Play/Pause Btn", "button", 94, 44, 88, 42, parent="root", props={"text": "▶ / ||"}),
            _el("next", "Next Btn", "button", 196, 44, 68, 42, parent="root", props={"text": ">>|"}),
            _el("stop", "Stop Btn", "button", 276, 44, 52, 42, parent="root", props={"text": "■"}),
        ],
    ),
    ComboDefinition(
        id="builtin_gamepad",
        name="Handheld Gamepad Overlay",
        category="Handheld",
        description="D-Pad, A/B/X/Y action buttons, and Select/Start strip.",
        default_w=380,
        default_h=144,
        builtin=True,
        elements_data=[
            _el("root", "Gamepad Overlay", "container", 0, 0, 380, 144, padding=10,
                props={"text": "Gamepad"}, ai_notes="On-screen touch controller / button legend."),
            _el("d_up", "D-Pad Up", "button", 48, 12, 34, 34, parent="root", props={"text": "▲"}),
            _el("d_left", "D-Pad Left", "button", 12, 48, 34, 34, parent="root", props={"text": "◀"}),
            _el("d_right", "D-Pad Right", "button", 84, 48, 34, 34, parent="root", props={"text": "▶"}),
            _el("d_down", "D-Pad Down", "button", 48, 84, 34, 34, parent="root", props={"text": "▼"}),
            _el("sel", "Select Btn", "button", 132, 98, 52, 28, parent="root", props={"text": "SEL", "font_size": 10}),
            _el("sta", "Start Btn", "button", 196, 98, 52, 28, parent="root", props={"text": "STA", "font_size": 10}),
            _el("b_x", "Btn X", "button", 296, 12, 34, 34, parent="root", props={"text": "X"}),
            _el("b_y", "Btn Y", "button", 260, 48, 34, 34, parent="root", props={"text": "Y"}),
            _el("b_a", "Btn A", "button", 332, 48, 34, 34, parent="root", props={"text": "A"}),
            _el("b_b", "Btn B", "button", 296, 84, 34, 34, parent="root", props={"text": "B"}),
        ],
    ),
    ComboDefinition(
        id="builtin_tabbed",
        name="Tabbed Container (3 Tabs)",
        category="Containers",
        description="Tabbed panel with General, Controls, and Display tabs pre-populated.",
        default_w=340,
        default_h=216,
        builtin=True,
        elements_data=[
            _el("root", "Settings Tabs", "tab_container", 0, 0, 340, 216, padding=10,
                props={"text": "Settings Tabs", "tabs": ["General", "Controls", "Display"], "active_tab": 0},
                ai_notes="Switch tabs via header click or L1/R1 shoulders."),
            # Tab 0: General (coordinates inside content rect below 28px header)
            _el("t0_lbl", "Profile Label", "label", 12, 12, 96, 28, parent="root", tab_index=0, props={"text": "Profile:"}),
            _el("t0_txt", "Profile Input", "textbox", 118, 12, 208, 30, parent="root", tab_index=0, props={"placeholder": "Player 1"}),
            _el("t0_chk", "Autosave Check", "checkbox", 12, 56, 160, 26, parent="root", tab_index=0, props={"text": "Auto-Save", "checked": True}),
            _el("t0_btn", "Apply General", "button", 214, 134, 112, 36, parent="root", tab_index=0, props={"text": "Apply"}),
            # Tab 1: Controls
            _el("t1_lbl", "Preset Label", "label", 12, 14, 96, 28, parent="root", tab_index=1, props={"text": "Input:"}),
            _el("t1_drp", "Preset Dropdown", "dropdown", 122, 12, 204, 32, parent="root", tab_index=1,
                props={"text": "Handheld", "options": ["Handheld", "Keyboard", "Gamepad"]}),
            _el("t1_tgl", "Rumble Toggle", "toggle", 12, 58, 160, 28, parent="root", tab_index=1, props={"text": "Vibration", "checked": True}),
            # Tab 2: Display
            _el("t2_lbl", "Bright Label", "label", 12, 14, 110, 24, parent="root", tab_index=2, props={"text": "Brightness"}),
            _el("t2_sld", "Bright Slider", "slider", 130, 12, 196, 26, parent="root", tab_index=2, props={"value": 75}),
            _el("t2_rad", "Aspect Ratio", "radio", 12, 54, 170, 26, parent="root", tab_index=2, props={"text": "Integer Scale", "checked": True}),
            _el("t2_prg", "Shader Cache", "progressbar", 12, 98, 314, 22, parent="root", tab_index=2, props={"value": 80}),
        ],
    ),
    ComboDefinition(
        id="builtin_dialog",
        name="Confirmation Dialog",
        category="Modals",
        description="Modal card with title, message, Cancel, and Confirm buttons.",
        default_w=300,
        default_h=152,
        builtin=True,
        elements_data=[
            _el("root", "Confirm Dialog", "container", 0, 0, 300, 152, padding=12,
                props={"text": "Dialog"}, ai_notes="Centered confirmation prompt modal."),
            _el("title", "Dialog Title", "label", 14, 14, 272, 24, parent="root",
                props={"text": "Confirm Action", "font_size": 13}),
            _el("msg", "Dialog Message", "label", 14, 48, 272, 38, parent="root",
                props={"text": "Are you sure you want to continue?", "font_size": 11}),
            _el("cancel", "Cancel Btn", "button", 72, 100, 102, 36, parent="root", props={"text": "Cancel"}),
            _el("ok", "Confirm Btn", "button", 186, 100, 100, 36, parent="root", props={"text": "Confirm"}),
        ],
    ),
    ComboDefinition(
        id="builtin_labeled_input",
        name="Labeled Input Row",
        category="Forms",
        description="Label aligned beside a text input field.",
        default_w=280,
        default_h=56,
        builtin=True,
        elements_data=[
            _el("root", "Input Row", "container", 0, 0, 280, 56, padding=10,
                props={"text": "Input Row"}),
            _el("lbl", "Field Label", "label", 10, 14, 86, 28, parent="root", props={"text": "Field:"}),
            _el("txt", "Field Input", "textbox", 108, 11, 162, 34, parent="root", props={"placeholder": "Value..."}),
        ],
    ),
    ComboDefinition(
        id="builtin_header_bar",
        name="Header / Status Bar",
        category="Navigation",
        description="Top bar with Back button, Screen Title, Status label, and Settings button.",
        default_w=640,
        default_h=56,
        builtin=True,
        elements_data=[
            _el("root", "Header Bar", "container", 0, 0, 640, 56, padding=10,
                props={"text": "Header Bar"}, ai_notes="Top persistent navigation bar."),
            _el("back", "Back Btn", "button", 10, 10, 74, 36, parent="root", props={"text": "< Back"}),
            _el("title", "Screen Title", "label", 98, 14, 340, 28, parent="root",
                props={"text": "Screen Title", "font_size": 14}),
            _el("status", "Status Label", "label", 450, 16, 86, 24, parent="root",
                props={"text": "100%  12:00", "text_align": "right", "font_size": 10}),
            _el("cfg", "Settings Btn", "button", 548, 10, 82, 36, parent="root", props={"text": "Menu"}),
        ],
    ),
]


def load_user_combos(path: Optional[Path] = None) -> list[ComboDefinition]:
    p = path or default_user_combos_path()
    if not p.exists():
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)
        items = raw if isinstance(raw, list) else raw.get("combos", [])
        return [ComboDefinition.from_dict(d, builtin=False) for d in items]
    except Exception:
        return []


def save_user_combos(combos: list[ComboDefinition], path: Optional[Path] = None) -> None:
    p = path or default_user_combos_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"combos": [c.to_dict() for c in combos if not c.builtin]}
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def stamp_combo(
    screen: Screen,
    combo: ComboDefinition,
    target_rect: Rect,
    parent_id: Optional[str] = None,
    tab_index: int = 0,
) -> list[str]:
    """Instantiate a combo onto a screen, scaling to target_rect and generating unique IDs."""
    id_map: dict[str, str] = {}
    sx = target_rect.w / max(1.0, combo.default_w)
    sy = target_rect.h / max(1.0, combo.default_h)
    created_ids: list[str] = []

    layout = resolve_layout(screen, include_inactive_tabs=True)
    for item in combo.elements_data:
        local_id = item["local_id"]
        real_id = new_uid("el")
        id_map[local_id] = real_id
        parent_local = item.get("parent_local_id")
        if parent_local is None:
            real_parent = parent_id
            real_tab = tab_index
        else:
            real_parent = id_map.get(parent_local, parent_id)
            real_tab = int(item.get("tab_index", 0))

        el = UIElement(
            id=real_id,
            name=screen.unique_name(str(item.get("name", "Element"))),
            widget_type=str(item.get("widget_type", "container")),
            parent_id=real_parent,
            tab_index=real_tab,
            sizing_mode=screen.default_sizing_mode,
            x=float(item.get("x", 0)) * sx,
            y=float(item.get("y", 0)) * sy,
            w=max(6.0, float(item.get("w", 80)) * sx),
            h=max(6.0, float(item.get("h", 30)) * sy),
            padding=float(item.get("padding", screen.global_buffer)),
            props=copy.deepcopy(item.get("props", {})),
            ai_notes=str(item.get("ai_notes", "")),
        )
        screen.elements.append(el)
        created_ids.append(real_id)

        if parent_local is None:
            abs_r = Rect(
                target_rect.x + float(item.get("x", 0)) * sx,
                target_rect.y + float(item.get("y", 0)) * sy,
                max(6.0, float(item.get("w", 80)) * sx),
                max(6.0, float(item.get("h", 30)) * sy),
            )
            set_element_abs_rect(screen, real_id, abs_r, layout)
        else:
            # Sync dynamic ratios inside newly created parent
            parent_el = screen.get_element(real_parent)
            if parent_el is not None:
                pw = max(1.0, parent_el.w)
                ph = max(1.0, parent_el.h - (28.0 if parent_el.widget_type == "tab_container" else 0.0))
                el.rx = el.x / pw
                el.ry = el.y / ph
                el.rw = el.w / pw
                el.rh = el.h / ph
                el.aspect_ratio = el.w / max(1.0, el.h)

    screen.assign_num_ids()
    return created_ids


def create_combo_from_selection(
    screen: Screen,
    layout: LayoutResult,
    element_ids: list[str],
    name: str,
    category: str = "Custom",
    description: str = "",
) -> ComboDefinition:
    """Create a normalized ComboDefinition from selected elements (plus their descendants)."""
    selected = [eid for eid in element_ids if screen.get_element(eid) is not None]
    if not selected:
        raise ValueError("No elements selected")

    # Include all descendants of selected elements
    full_ids: list[str] = []
    full_set: set[str] = set()
    for eid in selected:
        if eid not in full_set:
            full_ids.append(eid)
            full_set.add(eid)
        for d in screen.descendants_of(eid):
            if d.id not in full_set:
                full_ids.append(d.id)
                full_set.add(d.id)

    # Top-level roots inside selection
    roots = [eid for eid in full_ids if (screen.get_element(eid).parent_id not in full_set)]
    root_rects = [layout.rects[eid] for eid in roots if eid in layout.rects]
    if not root_rects:
        raise ValueError("Selected elements have no resolved layout rects")

    min_x = min(r.left for r in root_rects)
    min_y = min(r.top for r in root_rects)
    max_x = max(r.right for r in root_rects)
    max_y = max(r.bottom for r in root_rects)
    total_w = max(16.0, max_x - min_x)
    total_h = max(16.0, max_y - min_y)

    local_map = {eid: f"n{i}" for i, eid in enumerate(full_ids)}
    elements_data: list[dict[str, Any]] = []

    for eid in full_ids:
        el = screen.get_element(eid)
        if el is None:
            continue
        is_root = el.parent_id not in full_set
        r = layout.rects.get(eid, Rect(0, 0, el.w, el.h))
        if is_root:
            x, y, w, h = r.x - min_x, r.y - min_y, r.w, r.h
            p_local = None
            tidx = 0
        else:
            x, y, w, h = el.x, el.y, el.w, el.h
            p_local = local_map[el.parent_id]
            tidx = el.tab_index
        elements_data.append(
            _el(
                local_id=local_map[eid],
                name=el.name,
                wtype=el.widget_type,
                x=round(x, 2),
                y=round(y, 2),
                w=round(w, 2),
                h=round(h, 2),
                parent=p_local,
                tab_index=tidx,
                padding=el.padding,
                props=copy.deepcopy(el.props),
                ai_notes=el.ai_notes,
            )
        )

    return ComboDefinition(
        id=new_uid("cmb"),
        name=name.strip() or "Custom Combo",
        category=category,
        description=description,
        default_w=round(total_w, 2),
        default_h=round(total_h, 2),
        elements_data=elements_data,
        builtin=False,
    )
