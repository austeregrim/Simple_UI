"""Godot 3 & Godot 4 .tscn UI scene importer."""

from __future__ import annotations

import re
from typing import Optional

from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Rect, Screen, create_element, resolve_layout, set_element_abs_rect

_NODE_RE = re.compile(r'^\[node\s+([^\]]+)\]', re.M)
_ATTR_RE = re.compile(r'(\w+)="([^"]*)"')
_VEC2_RE = re.compile(r'Vector2\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)')

GODOT_TYPE_MAP = {
    "Button": "button",
    "TextureButton": "button",
    "LinkButton": "button",
    "Label": "label",
    "RichTextLabel": "label",
    "LineEdit": "textbox",
    "TextEdit": "textbox",
    "ProgressBar": "progressbar",
    "TextureProgress": "progressbar",
    "TextureProgressBar": "progressbar",
    "TextureRect": "graphic",
    "ColorRect": "graphic",
    "OptionButton": "dropdown",
    "CheckBox": "checkbox",
    "CheckButton": "toggle",
    "HSlider": "slider",
    "VSlider": "slider",
    "HSeparator": "divider",
    "VSeparator": "divider",
    "TabContainer": "tab_container",
    "Control": "container",
    "Panel": "container",
    "PanelContainer": "container",
    "VBoxContainer": "container",
    "HBoxContainer": "container",
    "GridContainer": "container",
    "MarginContainer": "container",
    "CenterContainer": "container",
    "ScrollContainer": "container",
}


def import_godot_tscn(text: str, default_name: str = "Godot Scene") -> tuple[Screen, list[str]]:
    screen = Screen(name=default_name, width=1280, height=720, preset_name="Godot Import")
    notes: list[str] = []

    blocks = list(_NODE_RE.finditer(text))
    if not blocks:
        notes.append("No [node] sections found in .tscn file.")
        return screen, notes

    path_to_id: dict[str, str] = {}
    node_meta: dict[str, dict] = {}
    created_count = 0

    for i, m in enumerate(blocks):
        attrs = dict(_ATTR_RE.findall(m.group(1)))
        name = attrs.get("name", f"Node{i}")
        ntype = attrs.get("type", "")
        parent_path = attrs.get("parent")
        body_start = m.end()
        body_end = blocks[i + 1].start() if i + 1 < len(blocks) else len(text)
        body = text[body_start:body_end]

        if not ntype:
            continue
        wtype = GODOT_TYPE_MAP.get(ntype)
        if not wtype:
            continue

        # Parse properties
        kv: dict[str, str] = {}
        for line in body.splitlines():
            s = line.strip()
            if "=" in s and not s.startswith(";"):
                k, v = s.split("=", 1)
                kv[k.strip()] = v.strip()

        parent_id: Optional[str] = None
        if parent_path == ".":
            parent_id = path_to_id.get(".")
        elif parent_path:
            parent_id = path_to_id.get(parent_path)

        node_path = "." if parent_path is None else (name if parent_path == "." else f"{parent_path}/{name}")

        # Determine bounds (supports both Godot 3 margin_* and Godot 4 offset_*)
        def _f(keys: list[str], default: float) -> float:
            for k in keys:
                if k in kv:
                    try:
                        return float(kv[k])
                    except ValueError:
                        pass
            return default

        min_w, min_h = 0.0, 0.0
        for mk in ("custom_minimum_size", "rect_min_size"):
            if mk in kv:
                vm = _VEC2_RE.search(kv[mk])
                if vm:
                    min_w, min_h = float(vm.group(1)), float(vm.group(2))

        left = _f(["offset_left", "margin_left"], 0.0)
        top = _f(["offset_top", "margin_top"], 0.0)
        right = _f(["offset_right", "margin_right"], 0.0)
        bottom = _f(["offset_bottom", "margin_bottom"], 0.0)
        anchor_r = _f(["anchor_right"], 0.0)
        anchor_b = _f(["anchor_bottom"], 0.0)

        spec = WIDGET_CATALOG[wtype]
        if right > left:
            w = right - left
        elif min_w > 0:
            w = min_w
        elif anchor_r >= 0.99:
            w = float(screen.width)
        else:
            w = spec.default_w

        if bottom > top:
            h = bottom - top
        elif min_h > 0:
            h = min_h
        elif anchor_b >= 0.99:
            h = float(screen.height)
        else:
            h = spec.default_h

        el = create_element(screen, wtype, Rect(left, top, w, h), parent_id=parent_id, name=name)
        if ntype == "VBoxContainer":
            el.layout_hint = "vbox"
        elif ntype == "HBoxContainer":
            el.layout_hint = "hbox"
        elif ntype == "GridContainer":
            el.layout_hint = "grid"

        txt = kv.get("text", "").strip('"')
        if not txt:
            txt = kv.get("hint_tooltip", "").strip('"')
        if txt:
            el.props["text"] = txt

        # Auto-fit root screen if Godot scene is a compact Control component (like SideTabDrawer 54x282)
        if parent_path is None and 32 <= w <= 1920 and 32 <= h <= 1080:
            if w < 400 and h < 400:
                screen.width = max(int(w) + 80, 240)
                screen.height = max(int(h) + 80, 320)
                set_element_abs_rect(screen, el.id, Rect(40, 40, w, h))
            else:
                screen.width = int(w)
                screen.height = int(h)
                set_element_abs_rect(screen, el.id, Rect(0, 0, w, h))

        path_to_id[node_path] = el.id
        node_meta[el.id] = {"parent_type": ntype, "sep": 6.0}
        sep_raw = kv.get("custom_constants/separation") or kv.get("theme_override_constants/separation")
        if sep_raw:
            try:
                node_meta[el.id]["sep"] = float(sep_raw)
            except ValueError:
                pass
        created_count += 1

    # Post-pass: stack children inside VBoxContainer / HBoxContainer cleanly
    layout = resolve_layout(screen, include_inactive_tabs=True)
    for el in screen.elements:
        if el.layout_hint in ("vbox", "hbox") and el.id in layout.content_rects:
            pr = layout.content_rects[el.id]
            sep = node_meta.get(el.id, {}).get("sep", 6.0)
            cx, cy = pr.x, pr.y
            for ch in screen.children_of(el.id):
                set_element_abs_rect(screen, ch.id, Rect(cx, cy, ch.w, ch.h), layout)
                if el.layout_hint == "vbox":
                    cy += ch.h + sep
                else:
                    cx += ch.w + sep
            layout = resolve_layout(screen, include_inactive_tabs=True)

    screen.assign_num_ids()
    notes.append(f"Imported {created_count} Godot Control node(s) from .tscn.")
    return screen, notes
