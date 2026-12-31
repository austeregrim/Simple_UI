"""HTML / CSS layout importer using Python's stdlib html.parser."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Optional

from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Rect, Screen, create_element

_STYLE_DIM_RE = re.compile(r'([\w-]+)\s*:\s*([-\d.]+)\s*(px|%)?')

TAG_MAP = {
    "button": "button",
    "input": "textbox",
    "textarea": "textbox",
    "select": "dropdown",
    "progress": "progressbar",
    "img": "graphic",
    "label": "label",
    "h1": "label",
    "h2": "label",
    "h3": "label",
    "p": "label",
    "span": "label",
    "hr": "divider",
    "div": "container",
    "section": "container",
    "header": "container",
    "footer": "container",
    "nav": "container",
    "main": "container",
    "form": "container",
}

VOID_TAGS = {"input", "img", "hr", "br", "meta", "link"}


class _UIHTMLParser(HTMLParser):
    def __init__(self, screen: Screen) -> None:
        super().__init__()
        self.screen = screen
        self.stack: list[Optional[str]] = []
        self.cursor_y = 16.0
        self.last_el_id: Optional[str] = None
        self.count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        wtype = TAG_MAP.get(t)
        ad = {k.lower(): (v or "") for k, v in attrs}
        if t == "input":
            itype = ad.get("type", "text").lower()
            if itype == "checkbox":
                wtype = "checkbox"
            elif itype == "radio":
                wtype = "radio"
            elif itype == "range":
                wtype = "slider"
            elif itype in ("button", "submit"):
                wtype = "button"

        if not wtype:
            return

        style = ad.get("style", "")
        smap = {k.lower(): float(v) for k, v, _ in _STYLE_DIM_RE.findall(style)}
        spec = WIDGET_CATALOG[wtype]
        x = smap.get("left", 24.0)
        y = smap.get("top", self.cursor_y)
        w = smap.get("width", spec.default_w)
        h = smap.get("height", spec.default_h)
        if "top" not in smap:
            self.cursor_y += h + 12.0

        parent_id = next((pid for pid in reversed(self.stack) if pid is not None), None)
        name = ad.get("id") or ad.get("name") or ad.get("placeholder") or ad.get("alt") or spec.display_name
        el = create_element(self.screen, wtype, Rect(x, y, w, h), parent_id=parent_id, name=name)
        if ad.get("value"):
            el.props["text"] = ad["value"]
        if ad.get("placeholder"):
            el.props["placeholder"] = ad["placeholder"]
        if ad.get("alt"):
            el.props["text"] = ad["alt"]

        self.last_el_id = el.id
        self.count += 1
        if t not in VOID_TAGS:
            self.stack.append(el.id if el.is_container else None)

    def handle_data(self, data: str) -> None:
        txt = data.strip()
        if txt and self.last_el_id:
            el = self.screen.get_element(self.last_el_id)
            if el and not el.is_container and not el.props.get("text"):
                el.props["text"] = txt[:48]

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in TAG_MAP and t not in VOID_TAGS and self.stack:
            self.stack.pop()


def import_html(text: str, default_name: str = "HTML Layout") -> tuple[Screen, list[str]]:
    screen = Screen(name=default_name, width=1280, height=720, preset_name="HTML Import")
    parser = _UIHTMLParser(screen)
    parser.feed(text)
    screen.assign_num_ids()
    return screen, [f"Imported {parser.count} element(s) from HTML/CSS."]
