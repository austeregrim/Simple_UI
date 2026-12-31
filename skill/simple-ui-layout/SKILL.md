---
name: simple-ui-layout
description: >-
  Generate, convert, validate, and read editable `.sui.json` UI layout files for
  the Simple UI desktop layout planner (Simple_UI / $SIMPLE_UI_ROOT).
  Use when asked to export programmatic UI code (LÖVE2D/Lua, Pioneer PiGUI,
  Godot, PyQt, HTML/CSS, Android Compose) into Simple UI, create wireframes
  directly as `.sui.json`, or implement an app from Simple UI exported bundles.
---

# Simple UI Layout Skill (`.sui.json`)

**Simple UI** (`$SIMPLE_UI_ROOT` / `Simple_UI`) is a standalone PyQt5 desktop UI layout planner supporting desktop, mobile, and handheld emulation consoles. Programmatic UI code (like procedural Lua/LÖVE2D `drawUI` functions or computed layout loops) often cannot be parsed reliably by static regex importers—use this skill to translate code or design requirements directly into clean, editable `.sui.json` files.

## 1. File Format Schema (`schema_version: "1.0"`)

A `.sui.json` file is a UTF-8 JSON object with this top-level structure:

```json
{
  "schema_version": "1.0",
  "name": "My App Layout",
  "active_screen_id": "scr_main",
  "screens": [
    {
      "id": "scr_main",
      "name": "Main Screen",
      "width": 720,
      "height": 480,
      "preset_name": "RG34XXSP 3:2",
      "default_sizing_mode": "static",
      "global_buffer": 10.0,
      "buffer_enabled": true,
      "check_parent_padding": true,
      "check_canvas_edges": false,
      "grid_size": 8,
      "show_grid": true,
      "snap_to_grid": true,
      "snap_to_guides": true,
      "snap_to_buffer": true,
      "show_safe_zone": false,
      "safe_margins": [0, 0, 0, 0],
      "elements": [],
      "markup_layers": []
    }
  ]
}
```

### Common Screen Presets
- **Handheld:** `RG34XXSP 3:2` (`720×480`), `RG353VS / Classic 4:3` (`640×480`), `Steam Deck 16:10` (`1280×800`), `Switch / Retroid 16:9` (`1280×720`), `RGB30 Square 1:1` (`720×720`), `Compact 3:2` (`480×320`)
- **Desktop:** `Desktop 1080p` (`1920×1080`), `Desktop 720p` (`1280×720`), `Desktop 16:10` (`1440×900`), `Desktop 4:3` (`1024×768`)
- **Mobile:** `Phone Portrait` (`390×844`, `safe_margins: [47,0,34,0]`), `Phone Landscape` (`844×390`, `safe_margins: [0,44,21,44]`), `Android Portrait` (`412×915`, `safe_margins: [28,0,24,0]`)

## 2. `UIElement` Object

Every element in `screen.elements` sits in tree/z-order (parents before children):

```json
{
  "id": "el_play_btn",
  "name": "Play Button",
  "widget_type": "button",
  "parent_id": null,
  "tab_index": 0,
  "sizing_mode": "static",
  "x": 20, "y": 20, "w": 140, "h": 40,
  "rx": 0.0278, "ry": 0.0417, "rw": 0.1944, "rh": 0.0833,
  "anchor": "top-left",
  "lock_aspect": false, "aspect_ratio": 3.5,
  "min_w": 0, "min_h": 0, "max_w": 0, "max_h": 0,
  "buffer_override": null,
  "padding": 10.0, "layout_hint": "free", "gap": 8.0,
  "visible": true, "locked": false,
  "props": { "text": "Play", "font_size": 12, "text_align": "center" },
  "state": "default",
  "focus_order": 1,
  "navigates_to": "",
  "ai_notes": "Starts gameplay from current selection."
}
```

### Valid `widget_type` Values & Key `props` (16 widgets)
- `button`: `text`, `font_size`, `text_align`
- `textbox`: `text`, `placeholder`, `font_size`, `text_align`
- `label`: `text`, `font_size`, `text_align`
- `progressbar`: `text`, `value` (0–100), `font_size`
- `graphic`: `text`, `font_size`, optional `image_path` (local PNG/JPG/WebP, nearest-neighbor scaled; relative paths resolve against the `.sui.json` folder), optional `smooth_scale` (bool)
- `dropdown`: `text`, `options` (string list), `font_size`, `text_align`
- `stepper`: `< Value >` inline console/D-pad selector — `text`, `options` (string list), `selected_index`, `font_size`, `text_align`
- `listbox` (alias: `scroll_list`): `items` (string list), `selected_index`, `visible_rows`, `show_scrollbar` (bool), `font_size`
- `slot_grid` (alias: `grid`): `cols`, `rows`, `gap`, `selected_index`, optional `slot_labels` (string list), `font_size`
- `radio`: `text`, `checked` (bool), `font_size`
- `checkbox`: `text`, `checked` (bool), `font_size`
- `toggle`: `text`, `checked` (bool), `font_size`
- `slider`: `text`, `value` (0–100), `orientation` (`"horizontal"` | `"vertical"`)
- `container`: `text` (is a container; children use `parent_id`)
- `tab_container`: `text`, `tabs` (list of tab names), `active_tab` (0-based int). Children live below the `28px` header and filter by `tab_index`.
- `divider`: `orientation` (`"horizontal"` | `"vertical"`)

### Optional Color Overrides (on any widget's `props`)
- `bg_color`: hex fill/track color (e.g. `"#1E1B2E"`)
- `border_color`: hex border/frame color (e.g. `"#D4AF37"` for Gold Leaf card tier)
- `text_color`: hex text color (e.g. `"#FEF3C7"`)
- `accent_color`: hex accent/fill bar/selected highlight override

### Focus Order Convention
- Set `focus_order` to `null` (or omit) on non-interactive labels, containers, and dividers. Values `<= 0` are ignored when drawing focus badges/arrows so only the real D-pad path (`1 → 2 → 3 → ...`) is rendered.

### Coordinate Rules
- Coordinates `(x, y, w, h)` are **relative to the parent's content box** (`0,0` of screen for top-level elements; inside container for children; below the `28px` tab header for `tab_container` children).
- Always also provide matching normalized ratios `(rx, ry, rw, rh)` relative to parent content box width/height so switching to `dynamic` mode works cleanly.
- Maintain at least `global_buffer` (default `10px`) between siblings and inside container `padding`.

## 3. Drawn `markup_layers` (Optional Annotations)

Use `markup_layers` to sketch visual instructions that aren't standard widgets (selection rings, motion arrows, custom game overlays). Each color acts as its own grouped note layer:

```json
{
  "id": "mk_sel_ring",
  "name": "Selection Highlight",
  "color": "#FACC15",
  "visible": true,
  "locked": false,
  "ai_notes": "Glow ring around focused inventory slot.",
  "strokes": [
    { "kind": "pen", "width": 2.5, "points": [[100, 100], [160, 100], [160, 150]] },
    { "kind": "arrow", "width": 2.5, "points": [[170, 125], [220, 125]] }
  ]
}
```
Supported stroke `kind`: `"pen"`, `"line"`, `"arrow"`, `"box"`.

## 4. Validating & Rendering Generated Files

Always validate generated `.sui.json` files using the bundled helper script:

```bash
# Annotated PNG (IDs, focus arrows, buffer glow, legend)
python3 ~/.agents/skills/simple-ui-layout/scripts/validate_and_render.py \
  path/to/layout.sui.json \
  --render /tmp/preview_annotated.png

# Clean PNG (widgets + markup only, no #ID badges, focus arrows, or glow)
python3 ~/.agents/skills/simple-ui-layout/scripts/validate_and_render.py \
  path/to/layout.sui.json \
  --render /tmp/preview_clean.png --clean

# Render every tab of every tab_container across all screens
python3 ~/.agents/skills/simple-ui-layout/scripts/validate_and_render.py \
  path/to/layout.sui.json \
  --render /tmp/preview.png --clean --all-tabs
```

The script checks schema validity, prints element counts and any buffer spacing violations, and optionally renders 2× PNG previews (`--clean`, `--glow`/`--no-glow`, `--all-tabs`, `--scale`).

## 5. Reading Simple UI Bundles & Concise Change Prompts

When the user pastes a **concise Simple UI prompt** (`Copy Prompt` / `AI Share...`):
- It lists only what changed vs. baseline (`Added`, `Removed`, `Changed` with exact pixel bounds) plus `## Markup Notes` (`pen`, `line`, `arrow`, `box` with coordinates and intent notes). Apply those targeted edits directly without regenerating unchanged UI.
- If the user also pastes a **clean+markup image** or **single JSON**, use the image for visual intent and the JSON coordinates/notes for exact placement.

When the user hands you a full Simple UI export bundle:
1. Inspect `*_annotated.png` (if available) to understand spatial placement, widget colors, focus arrows, and markup sketches.
2. Read `*_spec.json` or `*.sui.json` for exact hierarchy, `static` vs `dynamic` bounds, `tab_index`, `focus_order`, `navigates_to`, `ai_notes`, and `markup_layers`.
3. Honor `global_buffer` / `padding` constraints when translating into the target framework (Godot `.tscn`, LÖVE2D Lua, Pioneer PiGUI, HTML/CSS, PyQt5, Android Compose).
