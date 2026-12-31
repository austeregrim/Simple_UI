"""SVG, Excalidraw JSON, and Figma-like JSON importers."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from typing import Any, Optional

from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Rect, Screen, create_element


def import_svg(text: str, default_name: str = "SVG Layout") -> tuple[Screen, list[str]]:
    root = ET.fromstring(text)
    vb = root.attrib.get("viewBox", "")
    w, h = 800, 600
    if vb:
        parts = vb.replace(",", " ").split()
        if len(parts) == 4:
            w, h = max(64, int(float(parts[2]))), max(64, int(float(parts[3])))
    else:
        for attr, idx in (("width", 0), ("height", 1)):
            raw = root.attrib.get(attr, "").replace("px", "").strip()
            if raw:
                try:
                    val = max(64, int(float(raw)))
                    if idx == 0:
                        w = val
                    else:
                        h = val
                except ValueError:
                    pass

    screen = Screen(name=root.attrib.get("data-screen-name", default_name), width=w, height=h, preset_name="SVG Import")
    count = 0

    def local(tag: str) -> str:
        return tag.split("}")[-1]

    def walk(node: ET.Element, parent_id: Optional[str]) -> None:
        nonlocal count
        t = local(node.tag)
        if t == "g":
            dtype = node.attrib.get("data-type", "container")
            wtype = dtype if dtype in WIDGET_CATALOG else "container"
            name = node.attrib.get("data-name") or node.attrib.get("id") or "Group"
            rect_el = next((c for c in list(node) if local(c.tag) == "rect"), None)
            if rect_el is not None:
                r = Rect(
                    float(rect_el.attrib.get("x", 0)),
                    float(rect_el.attrib.get("y", 0)),
                    max(8.0, float(rect_el.attrib.get("width", 120))),
                    max(8.0, float(rect_el.attrib.get("height", 36))),
                )
            else:
                r = Rect(0, 0, 120, 40)
            el = create_element(screen, wtype, r, parent_id=parent_id, name=name)
            txt_el = next((c for c in list(node) if local(c.tag) == "text"), None)
            if txt_el is not None and txt_el.text:
                el.props["text"] = txt_el.text.strip()
            if node.attrib.get("data-notes"):
                el.ai_notes = node.attrib["data-notes"]
            count += 1
            for child in list(node):
                if local(child.tag) == "g":
                    walk(child, el.id if el.is_container else parent_id)
            return

        if t == "rect" and parent_id is None:
            rw = float(node.attrib.get("width", 0))
            rh = float(node.attrib.get("height", 0))
            if rw >= screen.width - 1 and rh >= screen.height - 1:
                return  # skip background rect
            r = Rect(float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0)), max(8.0, rw), max(8.0, rh))
            create_element(screen, "container", r, name=node.attrib.get("id", "Rect"))
            count += 1
        elif t == "text" and parent_id is None and node.text:
            r = Rect(float(node.attrib.get("x", 16)), max(0.0, float(node.attrib.get("y", 24)) - 14), 160, 24)
            el = create_element(screen, "label", r, name="Text")
            el.props["text"] = node.text.strip()
            count += 1

    for ch in list(root):
        walk(ch, None)
    screen.assign_num_ids()
    return screen, [f"Imported {count} element(s) from SVG."]


def import_excalidraw_json(text: str, default_name: str = "Excalidraw Import") -> tuple[Screen, list[str]]:
    data = json.loads(text)
    elements = [e for e in data.get("elements", []) if not e.get("isDeleted")]
    if not elements:
        return Screen(name=default_name), ["No Excalidraw elements found."]

    min_x = min(float(e.get("x", 0)) for e in elements)
    min_y = min(float(e.get("y", 0)) for e in elements)
    max_x = max(float(e.get("x", 0)) + float(e.get("width", 80)) for e in elements)
    max_y = max(float(e.get("y", 0)) + float(e.get("height", 30)) for e in elements)
    screen = Screen(
        name=default_name,
        width=max(320, int(max_x - min_x + 48)),
        height=max(240, int(max_y - min_y + 48)),
        preset_name="Excalidraw Import",
    )
    count = 0
    for e in elements:
        et = e.get("type", "rectangle")
        x = float(e.get("x", 0)) - min_x + 24
        y = float(e.get("y", 0)) - min_y + 24
        w = max(12.0, float(e.get("width", 100)))
        h = max(12.0, float(e.get("height", 36)))
        if et == "text":
            el = create_element(screen, "label", Rect(x, y, w, h), name="Text")
            el.props["text"] = str(e.get("text", "Label"))
        elif et in ("ellipse", "diamond"):
            create_element(screen, "radio" if w < 40 else "button", Rect(x, y, w, h), name=et.title())
        elif et in ("line", "arrow"):
            create_element(screen, "divider", Rect(x, y, w, max(10.0, h)), name="Divider")
        else:
            wtype = "container" if (w > 220 and h > 120) else "button"
            create_element(screen, wtype, Rect(x, y, w, h), name="Box")
        count += 1
    screen.assign_num_ids()
    return screen, [f"Imported {count} element(s) from Excalidraw JSON."]


def import_figma_json(text: str, default_name: str = "Figma Import") -> tuple[Screen, list[str]]:
    data = json.loads(text)
    root = data.get("document", data)
    screen = Screen(name=data.get("name", default_name), width=1280, height=720, preset_name="Figma Import")
    count = 0

    def walk(node: dict[str, Any], parent_id: Optional[str], ox: float, oy: float) -> None:
        nonlocal count
        bbox = node.get("absoluteBoundingBox")
        nt = str(node.get("type", "")).upper()
        name = str(node.get("name", nt or "Node"))
        next_parent = parent_id
        if bbox:
            r = Rect(
                float(bbox.get("x", 0)) - ox,
                float(bbox.get("y", 0)) - oy,
                max(8.0, float(bbox.get("width", 100))),
                max(8.0, float(bbox.get("height", 32))),
            )
            if nt == "TEXT":
                wtype = "label"
            elif nt in ("FRAME", "GROUP", "COMPONENT"):
                wtype = "container"
            elif "button" in name.lower():
                wtype = "button"
            elif "input" in name.lower():
                wtype = "textbox"
            else:
                wtype = "graphic" if "image" in name.lower() else "container"
            el = create_element(screen, wtype, r, parent_id=parent_id, name=name)
            if node.get("characters"):
                el.props["text"] = str(node["characters"])
            next_parent = el.id if el.is_container else parent_id
            count += 1
        for ch in node.get("children", []):
            if isinstance(ch, dict):
                walk(ch, next_parent, ox, oy)

    # Set canvas origin from first bounding box if available
    walk(root, None, 0.0, 0.0)
    screen.assign_num_ids()
    return screen, [f"Imported {count} node(s) from Figma-style JSON."]
