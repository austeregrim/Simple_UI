"""Heuristic Lua UI importer for LÖVE2D (Wildloom) and Pioneer PiGUI layouts."""

from __future__ import annotations

import re

from simple_ui.model.schema import Rect, Screen, create_element

_LOVE_RECT_RE = re.compile(
    r'love\.graphics\.rectangle\s*\(\s*"(fill|line)"\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,\)]+)'
)
_LOVE_TEXT_RE = re.compile(
    r'(?:drawTextShadow|love\.graphics\.print)\s*\([^,]*,\s*"([^"]+)"\s*,\s*([^,]+),\s*([^,\)]+)'
)
_PIGUI_WIN_RE = re.compile(r'ui\.window\s*\(\s*"([^"]+)"')
_PIGUI_BTN_RE = re.compile(r'ui\.button\s*\(\s*"([^"]+)"')
_PIGUI_TXT_RE = re.compile(r'ui\.text\s*\(\s*"([^"]+)"')


def _safe_eval_dim(expr: str, env: dict[str, float]) -> float | None:
    cleaned = expr.strip()
    if not re.match(r'^[a-zA-Z0-9_+\-*/().\s]+$', cleaned):
        return None
    try:
        val = eval(cleaned, {"__builtins__": {}}, env)
        if isinstance(val, (int, float)):
            return float(val)
    except Exception:
        return None
    return None


def import_lua_ui(text: str, default_name: str = "Lua UI") -> tuple[Screen, list[str]]:
    is_pigui = "pigui" in text or "ui.button(" in text or "ui.window(" in text
    if is_pigui:
        return _import_pigui(text, default_name)
    return _import_love2d(text, default_name)


def _import_love2d(text: str, default_name: str) -> tuple[Screen, list[str]]:
    win_w, win_h = 720, 480
    screen = Screen(name=default_name, width=win_w, height=win_h, preset_name="RG34XXSP 3:2")
    env = {
        "winW": float(win_w),
        "winH": float(win_h),
        "w": float(win_w),
        "h": float(win_h),
        "mx": 100.0,
        "my": 60.0,
        "mw": 520.0,
        "mh": 360.0,
        "ox": 0.0,
        "oy": 0.0,
    }
    count = 0
    seen_rects: set[tuple[int, int, int, int]] = set()
    for m in _LOVE_RECT_RE.finditer(text):
        mode, ex, ey, ew, eh = m.groups()
        if mode != "fill":
            continue
        x = _safe_eval_dim(ex, env)
        y = _safe_eval_dim(ey, env)
        w = _safe_eval_dim(ew, env)
        h = _safe_eval_dim(eh, env)
        if None in (x, y, w, h) or w < 12 or h < 12:
            continue
        if w >= win_w - 2 and h >= win_h - 2:
            continue  # skip fullscreen dim backdrop
        key = (int(x), int(y), int(w), int(h))
        if key in seen_rects:
            continue
        seen_rects.add(key)
        wtype = "container" if (w > 240 or h > 140) else "button"
        create_element(screen, wtype, Rect(x, y, w, h), name=f"LuaRect")
        count += 1
        if count >= 40:
            break

    for m in _LOVE_TEXT_RE.finditer(text):
        label, ex, ey = m.groups()
        x = _safe_eval_dim(ex, env)
        y = _safe_eval_dim(ey, env)
        if x is None or y is None:
            continue
        el = create_element(screen, "label", Rect(x, y, max(80.0, len(label) * 7.5), 22), name=label[:18])
        el.props["text"] = label
        count += 1
        if count >= 60:
            break

    screen.assign_num_ids()
    return screen, [f"Imported {count} heuristic LÖVE2D UI element(s) from Lua (720×480 reference)."]


def _import_pigui(text: str, default_name: str) -> tuple[Screen, list[str]]:
    screen = Screen(name=default_name, width=1280, height=720, preset_name="Desktop 720p")
    count = 0
    y = 24.0
    for m in _PIGUI_WIN_RE.finditer(text):
        create_element(screen, "container", Rect(24, y, 360, 220), name=m.group(1))
        y += 236.0
        count += 1
    by = 36.0
    for m in _PIGUI_BTN_RE.finditer(text):
        el = create_element(screen, "button", Rect(40, by, 140, 34), name=m.group(1))
        el.props["text"] = m.group(1)
        by += 44.0
        count += 1
        if count >= 40:
            break
    for m in _PIGUI_TXT_RE.finditer(text):
        el = create_element(screen, "label", Rect(40, by, 200, 24), name=m.group(1)[:20])
        el.props["text"] = m.group(1)
        by += 30.0
        count += 1
        if count >= 50:
            break
    screen.assign_num_ids()
    return screen, [f"Imported {count} heuristic Pioneer PiGUI element(s) from Lua."]
