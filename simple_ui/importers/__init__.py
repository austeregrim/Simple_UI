"""Modular importers for existing UI layout formats."""

from __future__ import annotations

import os
from pathlib import Path

from simple_ui.model.schema import Screen

from simple_ui.importers.design_formats import (
    import_excalidraw_json,
    import_figma_json,
    import_svg,
)
from simple_ui.importers.godot_tscn import import_godot_tscn
from simple_ui.importers.html_css import import_html
from simple_ui.importers.lua_ui import import_lua_ui
from simple_ui.importers.xml_ui import import_android_xml, import_qt_ui


def import_ui_file(path: str) -> tuple[Screen, list[str]]:
    """Auto-detect and import an existing UI format file into a Screen."""
    p = Path(path)
    ext = p.suffix.lower()
    text = p.read_text(encoding="utf-8", errors="replace")

    if p.name.endswith(".sui.json"):
        from simple_ui.model.schema import Project
        proj = Project.load_json(path)
        return proj.active_screen, [f"Loaded native Simple UI screen '{proj.active_screen.name}'."]

    if ext == ".tscn":
        return import_godot_tscn(text, p.stem)
    if ext in (".html", ".htm"):
        return import_html(text, p.stem)
    if ext == ".ui":
        return import_qt_ui(text, p.stem)
    if ext == ".xml":
        if "<widget" in text or "<ui " in text:
            return import_qt_ui(text, p.stem)
        return import_android_xml(text, p.stem)
    if ext == ".svg":
        return import_svg(text, p.stem)
    if ext == ".excalidraw":
        return import_excalidraw_json(text, p.stem)
    if ext == ".json":
        if '"excalidraw"' in text or '"elements"' in text:
            return import_excalidraw_json(text, p.stem)
        if '"absoluteBoundingBox"' in text or '"document"' in text:
            return import_figma_json(text, p.stem)
        from simple_ui.model.schema import Project
        proj = Project.load_json(path)
        return proj.active_screen, [f"Loaded JSON layout '{proj.active_screen.name}'."]
    if ext == ".lua":
        return import_lua_ui(text, p.stem)

    raise ValueError(f"Unsupported UI format: {ext or os.path.basename(path)}")
