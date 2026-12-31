"""Device screen presets and standard widget catalog."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DevicePreset:
    name: str
    category: str  # "Desktop" | "Mobile" | "Handheld"
    width: int
    height: int
    safe_margins: tuple[int, int, int, int] = (0, 0, 0, 0)  # top, right, bottom, left
    notes: str = ""

    @property
    def label(self) -> str:
        return f"{self.category}: {self.name} ({self.width}×{self.height})"


DEVICE_PRESETS: list[DevicePreset] = [
    # Handheld Emulation Consoles
    DevicePreset("RG34XXSP 3:2", "Handheld", 720, 480, (0, 0, 0, 0), "3:2 Anbernic RG34XXSP"),
    DevicePreset("RG353VS / Classic 4:3", "Handheld", 640, 480, (0, 0, 0, 0), "4:3 classic handheld"),
    DevicePreset("Steam Deck 16:10", "Handheld", 1280, 800, (0, 0, 0, 0), "16:10 Steam Deck"),
    DevicePreset("Switch / Retroid 16:9", "Handheld", 1280, 720, (0, 0, 0, 0), "16:9 720p handheld"),
    DevicePreset("RGB30 Square 1:1", "Handheld", 720, 720, (0, 0, 0, 0), "1:1 Powkiddy RGB30"),
    DevicePreset("Compact 3:2", "Handheld", 480, 320, (0, 0, 0, 0), "3:2 compact display"),
    # Desktop
    DevicePreset("Desktop 1080p", "Desktop", 1920, 1080, (0, 0, 0, 0), "16:9 Full HD"),
    DevicePreset("Desktop 720p", "Desktop", 1280, 720, (0, 0, 0, 0), "16:9 HD"),
    DevicePreset("Desktop 16:10", "Desktop", 1440, 900, (0, 0, 0, 0), "16:10 laptop"),
    DevicePreset("Desktop 4:3", "Desktop", 1024, 768, (0, 0, 0, 0), "4:3 classic desktop"),
    # Mobile
    DevicePreset("Phone Portrait", "Mobile", 390, 844, (47, 0, 34, 0), "iOS/modern safe notch"),
    DevicePreset("Phone Landscape", "Mobile", 844, 390, (0, 44, 21, 44), "Landscape safe area"),
    DevicePreset("Android Portrait", "Mobile", 412, 915, (28, 0, 24, 0), "Android status/nav bars"),
]


def get_preset_by_name(name: str) -> DevicePreset | None:
    for p in DEVICE_PRESETS:
        if p.name == name or p.label == name:
            return p
    return None


@dataclass(frozen=True)
class WidgetSpec:
    widget_type: str
    display_name: str
    tag: str
    color: str  # high-contrast hex accent
    fill_color: str
    default_w: float
    default_h: float
    is_container: bool = False
    default_props: dict[str, Any] = field(default_factory=dict)


WIDGET_CATALOG: dict[str, WidgetSpec] = {
    "button": WidgetSpec(
        widget_type="button",
        display_name="Button",
        tag="BTN",
        color="#3B82F6",
        fill_color="#1E3A5F",
        default_w=120,
        default_h=38,
        default_props={"text": "Button", "font_size": 12, "text_align": "center"},
    ),
    "textbox": WidgetSpec(
        widget_type="textbox",
        display_name="Textbox",
        tag="TXT",
        color="#10B981",
        fill_color="#152420",
        default_w=180,
        default_h=34,
        default_props={"text": "", "placeholder": "Enter text...", "font_size": 11, "text_align": "left"},
    ),
    "label": WidgetSpec(
        widget_type="label",
        display_name="Label",
        tag="LBL",
        color="#E5E7EB",
        fill_color="#252830",
        default_w=130,
        default_h=24,
        default_props={"text": "Label Text", "font_size": 12, "text_align": "left"},
    ),
    "progressbar": WidgetSpec(
        widget_type="progressbar",
        display_name="Progress Bar",
        tag="PRG",
        color="#F59E0B",
        fill_color="#2D2412",
        default_w=180,
        default_h=22,
        default_props={"text": "", "value": 65, "font_size": 10},
    ),
    "graphic": WidgetSpec(
        widget_type="graphic",
        display_name="Graphic",
        tag="GFX",
        color="#A855F7",
        fill_color="#281838",
        default_w=140,
        default_h=110,
        default_props={"text": "Image / Art", "font_size": 11},
    ),
    "dropdown": WidgetSpec(
        widget_type="dropdown",
        display_name="Dropdown",
        tag="DRP",
        color="#14B8A6",
        fill_color="#132A29",
        default_w=150,
        default_h=34,
        default_props={
            "text": "Option A",
            "options": ["Option A", "Option B", "Option C"],
            "font_size": 11,
            "text_align": "left",
        },
    ),
    "radio": WidgetSpec(
        widget_type="radio",
        display_name="Radio Button",
        tag="RAD",
        color="#EC4899",
        fill_color="#2D1623",
        default_w=130,
        default_h=26,
        default_props={"text": "Radio Option", "checked": True, "font_size": 11},
    ),
    "checkbox": WidgetSpec(
        widget_type="checkbox",
        display_name="Checkbox",
        tag="CHK",
        color="#06B6D4",
        fill_color="#10272E",
        default_w=130,
        default_h=26,
        default_props={"text": "Check Option", "checked": True, "font_size": 11},
    ),
    "toggle": WidgetSpec(
        widget_type="toggle",
        display_name="Toggle Switch",
        tag="TGL",
        color="#84CC16",
        fill_color="#1D2B10",
        default_w=124,
        default_h=28,
        default_props={"text": "Toggle", "checked": True, "font_size": 11},
    ),
    "slider": WidgetSpec(
        widget_type="slider",
        display_name="Slider",
        tag="SLD",
        color="#F97316",
        fill_color="#2C1A10",
        default_w=160,
        default_h=26,
        default_props={"text": "Slider", "value": 50, "orientation": "horizontal", "font_size": 10},
    ),
    "container": WidgetSpec(
        widget_type="container",
        display_name="Container",
        tag="CNT",
        color="#64748B",
        fill_color="#1C2029",
        default_w=260,
        default_h=180,
        is_container=True,
        default_props={"text": "Container", "font_size": 10},
    ),
    "tab_container": WidgetSpec(
        widget_type="tab_container",
        display_name="Tabbed Container",
        tag="TAB",
        color="#6366F1",
        fill_color="#1D1F30",
        default_w=320,
        default_h=210,
        is_container=True,
        default_props={
            "text": "Tabs",
            "tabs": ["General", "Controls", "Display"],
            "active_tab": 0,
            "font_size": 10,
        },
    ),
    "divider": WidgetSpec(
        widget_type="divider",
        display_name="Divider",
        tag="DIV",
        color="#94A3B8",
        fill_color="#1E293B",
        default_w=180,
        default_h=12,
        default_props={"orientation": "horizontal"},
    ),
    "stepper": WidgetSpec(
        widget_type="stepper",
        display_name="Stepper",
        tag="STP",
        color="#38BDF8",
        fill_color="#122633",
        default_w=180,
        default_h=34,
        default_props={
            "text": "Ember Essence",
            "options": ["Ember Essence", "Frost Essence", "Gale Essence"],
            "selected_index": 0,
            "font_size": 11,
            "text_align": "center",
        },
    ),
    "listbox": WidgetSpec(
        widget_type="listbox",
        display_name="List Box",
        tag="LST",
        color="#2DD4BF",
        fill_color="#112626",
        default_w=220,
        default_h=156,
        default_props={
            "items": ["Item 1", "Item 2", "Item 3", "Item 4"],
            "selected_index": 0,
            "visible_rows": 4,
            "show_scrollbar": True,
            "font_size": 10,
        },
    ),
    "slot_grid": WidgetSpec(
        widget_type="slot_grid",
        display_name="Slot Grid",
        tag="GRD",
        color="#FB7185",
        fill_color="#2A161D",
        default_w=216,
        default_h=144,
        default_props={
            "cols": 4,
            "rows": 3,
            "gap": 6,
            "selected_index": 0,
            "slot_labels": [],
            "font_size": 9,
        },
    ),
}

WIDGET_TYPE_ALIASES: dict[str, str] = {
    "scroll_list": "listbox",
    "grid": "slot_grid",
}

WIDGET_ORDER: list[str] = [
    "button",
    "textbox",
    "label",
    "progressbar",
    "graphic",
    "dropdown",
    "stepper",
    "listbox",
    "slot_grid",
    "radio",
    "checkbox",
    "toggle",
    "slider",
    "container",
    "tab_container",
    "divider",
]

TAB_HEADER_H = 28.0
CONTAINER_HEADER_H = 0.0  # Keep content box aligned to container inner padding

MARKUP_COLORS: list[tuple[str, str]] = [
    ("#FACC15", "Yellow Note"),
    ("#EC4899", "Magenta Note"),
    ("#22D3EE", "Cyan Note"),
    ("#4ADE80", "Green Note"),
    ("#FB923C", "Orange Note"),
    ("#F8FAFC", "White Note"),
]


def markup_color_name(hex_color: str) -> str:
    norm = hex_color.upper()
    for c, name in MARKUP_COLORS:
        if c.upper() == norm:
            return name
    return f"Note {norm}"
