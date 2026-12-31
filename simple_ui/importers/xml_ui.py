"""Qt Designer (.ui) and Android Layout XML importers."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Optional

from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Rect, Screen, create_element

QT_CLASS_MAP = {
    "QPushButton": "button",
    "QToolButton": "button",
    "QLabel": "label",
    "QLineEdit": "textbox",
    "QTextEdit": "textbox",
    "QPlainTextEdit": "textbox",
    "QProgressBar": "progressbar",
    "QComboBox": "dropdown",
    "QRadioButton": "radio",
    "QCheckBox": "checkbox",
    "QSlider": "slider",
    "QTabWidget": "tab_container",
    "QWidget": "container",
    "QFrame": "container",
    "QGroupBox": "container",
    "QScrollArea": "container",
}

ANDROID_TAG_MAP = {
    "Button": "button",
    "ImageButton": "button",
    "TextView": "label",
    "EditText": "textbox",
    "ProgressBar": "progressbar",
    "ImageView": "graphic",
    "Spinner": "dropdown",
    "CheckBox": "checkbox",
    "RadioButton": "radio",
    "Switch": "toggle",
    "SwitchCompat": "toggle",
    "SeekBar": "slider",
    "LinearLayout": "container",
    "ConstraintLayout": "container",
    "RelativeLayout": "container",
    "FrameLayout": "container",
    "CardView": "container",
    "ScrollView": "container",
    "TabLayout": "tab_container",
}


def import_qt_ui(text: str, default_name: str = "Qt UI") -> tuple[Screen, list[str]]:
    screen = Screen(name=default_name, width=800, height=600, preset_name="Qt .ui Import")
    root = ET.fromstring(text)
    count = 0

    def _prop_text(w_el: ET.Element, pname: str) -> str:
        for p in w_el.findall("property"):
            if p.attrib.get("name") == pname:
                s = p.find("string")
                if s is not None and s.text:
                    return s.text
        return ""

    def _geom(w_el: ET.Element) -> Optional[Rect]:
        for p in w_el.findall("property"):
            if p.attrib.get("name") == "geometry":
                r = p.find("rect")
                if r is not None:
                    return Rect(
                        float(r.findtext("x", "0")),
                        float(r.findtext("y", "0")),
                        float(r.findtext("width", "120")),
                        float(r.findtext("height", "36")),
                    )
        return None

    def walk(w_el: ET.Element, parent_id: Optional[str], is_top: bool = False) -> None:
        nonlocal count
        cls = w_el.attrib.get("class", "")
        name = w_el.attrib.get("name", cls or "Widget")
        wtype = QT_CLASS_MAP.get(cls, "container")
        g = _geom(w_el)

        if is_top and g is not None:
            screen.width = max(200, int(g.w))
            screen.height = max(160, int(g.h))
            for child in w_el.findall("widget"):
                walk(child, None, False)
            return

        spec = WIDGET_CATALOG[wtype]
        rect = g or Rect(16, 16 + count * 42, spec.default_w, spec.default_h)
        el = create_element(screen, wtype, rect, parent_id=parent_id, name=name)
        txt = _prop_text(w_el, "text") or _prop_text(w_el, "title")
        if txt:
            el.props["text"] = txt
        count += 1
        for child in w_el.findall("widget"):
            walk(child, el.id if el.is_container else parent_id, False)

    top_widget = root.find("widget")
    if top_widget is not None:
        walk(top_widget, None, True)
    screen.assign_num_ids()
    return screen, [f"Imported {count} widget(s) from Qt Designer .ui XML."]


def _parse_dp(val: str, fallback: float) -> float:
    m = re.match(r'^([-\d.]+)\s*(dp|sp|px|dip)?$', val.strip())
    if m:
        return float(m.group(1))
    return fallback


def import_android_xml(text: str, default_name: str = "Android Layout") -> tuple[Screen, list[str]]:
    screen = Screen(name=default_name, width=412, height=915, preset_name="Android Portrait", show_safe_zone=True, safe_margins=(28, 0, 24, 0))
    root = ET.fromstring(text)
    count = 0
    ns_android = "{http://schemas.android.com/apk/res/android}"

    def local_tag(tag: str) -> str:
        t = tag.split("}")[-1]
        return t.split(".")[-1]

    def walk(node: ET.Element, parent_id: Optional[str], ox: float, oy: float) -> float:
        nonlocal count
        t = local_tag(node.tag)
        wtype = ANDROID_TAG_MAP.get(t, "container")
        spec = WIDGET_CATALOG[wtype]
        raw_id = node.attrib.get(ns_android + "id", "")
        name = raw_id.split("/")[-1] if raw_id else t
        raw_w = node.attrib.get(ns_android + "layout_width", "")
        raw_h = node.attrib.get(ns_android + "layout_height", "")
        w = screen.width - 24 if raw_w == "match_parent" else _parse_dp(raw_w, spec.default_w)
        h = screen.height - 64 if raw_h == "match_parent" else _parse_dp(raw_h, spec.default_h)
        if w <= 0:
            w = spec.default_w
        if h <= 0:
            h = spec.default_h

        el = create_element(screen, wtype, Rect(ox, oy, w, h), parent_id=parent_id, name=name)
        txt = node.attrib.get(ns_android + "text") or node.attrib.get(ns_android + "hint") or ""
        if txt:
            el.props["text"] = txt
        count += 1

        cy = oy + 12.0
        for child in list(node):
            ch_h = walk(child, el.id if el.is_container else parent_id, ox + 12.0, cy)
            cy += ch_h + 10.0
        return h

    walk(root, None, 12.0, 36.0)
    screen.assign_num_ids()
    return screen, [f"Imported {count} view(s) from Android XML."]
