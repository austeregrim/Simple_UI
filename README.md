# Simple UI

Fast, standalone native desktop UI layout planner built with **Python 3 + PyQt5**. Design wireframes quickly for **desktop apps, mobile phones, and handheld emulation consoles**, visualize spacing buffers with a sharp-falloff radial glow, sketch markup annotations directly on the canvas, reuse UI combos, import existing UI files, and export crisp AI-ready visual + semantic specs.

![Simple UI Screenshot](docs/screenshot.png)

## Key Features

- **Multi-Screen Presets:** 13 built-in presets across:
  - **Handheld Emulation Consoles:** `RG34XXSP 3:2` (`720×480`), `RG353VS / Classic 4:3` (`640×480`), `Steam Deck 16:10` (`1280×800`), `Switch / Retroid 16:9` (`1280×720`), `RGB30 Square 1:1` (`720×720`), `Compact 3:2` (`480×320`).
  - **Desktop:** `1080p` (`1920×1080`), `720p` (`1280×720`), `16:10` (`1440×900`), `4:3` (`1024×768`).
  - **Mobile:** `Phone Portrait` (`390×844` with safe margins), `Phone Landscape` (`844×390`), `Android Portrait` (`412×915`).
- **Static & Dynamic Sizing:** Per-element `static` (`px`) or `dynamic` (`%` ratios relative to parent content box) with anchors, aspect-ratio lock, and min/max clamps. Drag the canvas bottom-right resize handle to test live responsive behavior.
- **16 Standard Widgets:** Button, Textbox, Label, Progress Bar, Graphic (with local image preview), Dropdown, Stepper, List Box, Slot Grid, Radio Button, Checkbox, Toggle Switch, Slider, Container, Tabbed Container, and Divider — plus optional per-widget color overrides (`bg_color`, `border_color`, `text_color`, `accent_color`).
- **UI Combos:** 7 built-in combos (Item Selection Carousel, Media Player Controls, Handheld Gamepad Overlay, Tabbed Container, Confirmation Dialog, Labeled Input Row, Header/Status Bar). Save any selection or container as a reusable custom combo.
- **Buffer Spacing Glow Tool:** Analytical radial glow with sharp outer falloff around elements (`cyan` when valid, vivid `red` when violated). Separately checks sibling-to-sibling distance and container inner padding (no false parent-child violations). Optional **Snap-to-Buffer** alignment.
- **Drawn Markup Layers:** Freehand **Pen**, **Line**, **Arrow**, **Box**, and **Eraser** tools grouped by color into editable markup layers with per-layer AI notes.
- **Hierarchy Tree & Properties Panel:** Drag-and-drop reparenting and z-ordering, tabbed container child badges, live visibility/lock toggles, collapsible/pinned properties sections, Quick Tools bar, and recent files menu.
- **Import Existing UI Formats:** Godot `.tscn` (v3 & v4), HTML/CSS, Qt Designer `.ui`, Android Layout XML, SVG, Excalidraw JSON, Figma-like JSON, LÖVE2D Lua, Pioneer PiGUI Lua, and native `.sui.json`.
- **AI-Ready Export Bundle & Concise Diff Prompt:** High-contrast Annotated PNG (1x–4x), Clean PNG, Semantic SVG (`data-*` metadata), Structured JSON, Markdown Spec, ready-to-paste AI Prompt Bundle tailored to your target framework, plus one-click **Copy Prompt** and **Copy Image** toolbar actions.
- **Bundled Agent Skill:** Includes `skill/simple-ui-layout/` with schema documentation and a validation/rendering helper script (`validate_and_render.py`) for generating and inspecting `.sui.json` layouts from code or AI workflows.

## Running from Source

```bash
./run.sh
# or
python3 -m simple_ui
```

Optionally pass a `.sui.json` project file to open on startup:

```bash
python3 -m simple_ui path/to/layout.sui.json
```

You can also install the package in editable mode:

```bash
pip install -e .
simple-ui
```

## Building & Installing Standalone Desktop App

To build a standalone PyInstaller Linux bundle and install the desktop launcher entry and icons under `~/.local/`:

```bash
./build_and_install.sh
```

Then launch **Simple UI** from your application launcher or run `simple-ui`.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Automated Releases

Pushing a tag matching `v*` (e.g. `v1.0.1`) or publishing a GitHub Release runs [.github/workflows/build.yml](.github/workflows/build.yml), which:

1. Runs the unit and offscreen Qt UI smoke test suite (`python -m unittest discover -s tests -v`).
2. Builds single-file standalone native binaries with PyInstaller:
   - **Linux (`x86_64`):** `SimpleUI-<version>-linux-x86_64.AppImage`
   - **Windows (`x86_64`):** `SimpleUI-<version>-windows-x86_64.exe`
   - **macOS (`arm64`):** `SimpleUI-<version>-macos-arm64.dmg`
3. Packages the bundled `simple-ui-layout` agent skill zip (`simple-ui-layout-skill-<version>.zip`) and generates `SHA256SUMS.txt`.
4. Uploads workflow artifacts and attaches all assets with descriptive release notes to the GitHub Release.

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Esc` | Switch to Select tool |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo |
| `Ctrl+C` / `Ctrl+V` / `Ctrl+D` | Copy / Paste / Duplicate |
| `Del` / `Backspace` | Delete selected elements |
| `Arrow` / `Shift+Arrow` | Nudge 1px / grid size |
| `B` | Toggle Buffer Glow |
| `G` | Toggle Grid |
| `A` | Toggle AI Annotation Overlay |
| `P` / `L` / `R` | Markup Pen / Line / Box tools |
| `0` / `1` | Fit to View / 100% Zoom |
| `Ctrl+Wheel` | Zoom canvas |
| `Middle-Drag` / `Space+Drag` | Pan canvas |
| `Double-click` palette item | Place default-size element immediately |
