"""Structured JSON, Markdown spec, and ready-to-paste AI prompt bundle exporters."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Optional

from simple_ui.exporters.png_exporter import export_png
from simple_ui.exporters.svg_exporter import export_svg
from simple_ui.model.buffer_engine import analyze_buffers
from simple_ui.model.presets import WIDGET_CATALOG
from simple_ui.model.schema import Rect, Screen, UIElement, resolve_layout

TARGET_FRAMEWORKS = [
    "Generic",
    "Godot 4 (.tscn / GDScript)",
    "LÖVE2D (Lua)",
    "Pioneer PiGUI (Lua)",
    "HTML / CSS",
    "PyQt5 / Qt",
    "Android Compose",
]


def _slug(name: str) -> str:
    out = "".join(ch.lower() if ch.isalnum() else "_" for ch in name.strip())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_") or "screen"


def build_layout_json(screen: Screen) -> dict[str, Any]:
    layout = resolve_layout(screen, include_inactive_tabs=True)
    report = analyze_buffers(screen, resolve_layout(screen, include_inactive_tabs=False))
    g = math.gcd(screen.width, screen.height)
    ratio = f"{screen.width // g}:{screen.height // g}"

    by_parent: dict[Optional[str], list[UIElement]] = {}
    for el in screen.elements:
        by_parent.setdefault(el.parent_id, []).append(el)

    def ser_node(el: UIElement) -> dict[str, Any]:
        r = layout.rects.get(el.id, Rect(0, 0, el.w, el.h))
        return {
            "num_id": el.num_id,
            "id": el.id,
            "name": el.name,
            "type": el.widget_type,
            "tab_index": el.tab_index,
            "sizing_mode": el.sizing_mode,
            "anchor": el.anchor,
            "bounds_px": r.to_dict(),
            "relative_px": {"x": round(el.x, 2), "y": round(el.y, 2), "w": round(el.w, 2), "h": round(el.h, 2)},
            "relative_ratio": {"rx": round(el.rx, 4), "ry": round(el.ry, 4), "rw": round(el.rw, 4), "rh": round(el.rh, 4)},
            "constraints": {
                "lock_aspect": el.lock_aspect,
                "min_w": el.min_w,
                "min_h": el.min_h,
                "max_w": el.max_w,
                "max_h": el.max_h,
            },
            "spacing": {
                "buffer_px": screen.effective_buffer(el),
                "padding_px": el.padding if el.is_container else None,
                "layout_hint": el.layout_hint if el.is_container else None,
                "gap_px": el.gap if el.is_container else None,
            },
            "state": el.state,
            "visible": el.visible,
            "focus_order": el.focus_order,
            "navigates_to": el.navigates_to or None,
            "props": el.props,
            "ai_notes": el.ai_notes,
            "children": [ser_node(c) for c in by_parent.get(el.id, [])],
        }

    return {
        "schema_version": "1.0",
        "screen": {
            "id": screen.id,
            "name": screen.name,
            "preset": screen.preset_name,
            "width": screen.width,
            "height": screen.height,
            "aspect_ratio": ratio,
            "default_sizing_mode": screen.default_sizing_mode,
            "global_buffer_px": screen.global_buffer,
            "safe_margins": {
                "top": screen.safe_margins[0],
                "right": screen.safe_margins[1],
                "bottom": screen.safe_margins[2],
                "left": screen.safe_margins[3],
            },
        },
        "spacing_status": {
            "ok": report.ok,
            "violation_count": len(report.violations),
            "violations": [
                {
                    "kind": v.kind,
                    "element_a": v.element_a,
                    "element_b": v.element_b,
                    "distance_px": round(v.distance, 2),
                    "required_px": round(v.required, 2),
                }
                for v in report.violations
            ],
        },
        "elements": [ser_node(e) for e in by_parent.get(None, [])],
        "markup_layers": [
            {
                "id": ml.id,
                "name": ml.name,
                "color": ml.color,
                "visible": ml.visible,
                "ai_notes": ml.ai_notes,
                "bounds_px": (ml.bounding_box().to_dict() if ml.bounding_box() else None),
                "stroke_count": len(ml.strokes),
                "strokes": [s.to_dict() for s in ml.strokes],
            }
            for ml in screen.markup_layers
        ],
    }


def build_markdown_spec(screen: Screen) -> str:
    layout = resolve_layout(screen, include_inactive_tabs=True)
    vis_layout = resolve_layout(screen, include_inactive_tabs=False)
    report = analyze_buffers(screen, vis_layout)
    g = math.gcd(screen.width, screen.height)
    ratio = f"{screen.width // g}:{screen.height // g}"

    lines: list[str] = [
        f"# UI Layout Spec: {screen.name}",
        "",
        f"- **Resolution:** `{screen.width}×{screen.height}` ({ratio})",
        f"- **Preset:** {screen.preset_name}",
        f"- **Default Sizing Mode:** `{screen.default_sizing_mode}`",
        f"- **Minimum Buffer Spacing:** `{screen.global_buffer:.0f}px` ({'OK' if report.ok else f'{len(report.violations)} violation(s)'})",
    ]
    if any(m > 0 for m in screen.safe_margins):
        st, sr, sb, sl = screen.safe_margins
        lines.append(f"- **Safe Margins (T/R/B/L):** `{st} / {sr} / {sb} / {sl} px`")

    by_parent: dict[Optional[str], list[UIElement]] = {}
    for el in screen.elements:
        by_parent.setdefault(el.parent_id, []).append(el)

    lines.extend(["", "## Hierarchy", ""])
    if not screen.elements:
        lines.append("_No elements placed yet._")
    else:
        def write_tree(el: UIElement, depth: int, parent_el: Optional[UIElement]) -> None:
            indent = "  " * depth
            spec = WIDGET_CATALOG.get(el.widget_type)
            tag = spec.tag if spec else el.widget_type.upper()
            tab_txt = f" [Tab {el.tab_index + 1}]" if (parent_el and parent_el.widget_type == "tab_container") else ""
            r = layout.rects.get(el.id, Rect(0, 0, el.w, el.h))
            lines.append(
                f"{indent}- **#{el.num_id} `{tag}` {el.name}**{tab_txt} — "
                f"`{el.sizing_mode}` `{r.x:.0f},{r.y:.0f} {r.w:.0f}×{r.h:.0f}px`"
            )
            for c in by_parent.get(el.id, []):
                write_tree(c, depth + 1, el)

        for root in by_parent.get(None, []):
            write_tree(root, 0, None)

    lines.extend([
        "",
        "## Element Specifications",
        "",
        "| # | Name | Type | Mode | Bounds (px) | Ratios (rx,ry,rw,rh) | Text / Value | State / Focus | Notes |",
        "|---:|---|---|---|---|---|---|---|---|",
    ])
    for el in sorted(screen.elements, key=lambda e: e.num_id):
        r = layout.rects.get(el.id, Rect(0, 0, el.w, el.h))
        txt = str(el.props.get("text", "") or el.props.get("placeholder", ""))
        if el.widget_type in ("progressbar", "slider"):
            txt = f"{el.props.get('value', 0)}% {txt}".strip()
        elif el.widget_type == "tab_container":
            txt = "Tabs: " + ", ".join(str(t) for t in el.props.get("tabs", []))
        elif el.widget_type == "listbox":
            items = el.props.get("items", [])
            txt = f"Items({len(items)}): " + ", ".join(str(x) for x in items[:4])
        elif el.widget_type == "slot_grid":
            txt = f"{el.props.get('cols', 4)}×{el.props.get('rows', 3)} grid"
        elif el.widget_type == "stepper":
            opts = el.props.get("options", [])
            if opts:
                txt = str(opts[int(el.props.get("selected_index", 0)) % len(opts)])
        elif el.widget_type == "graphic" and el.props.get("image_path"):
            txt = f"{txt} [{el.props.get('image_path')}]".strip()
        sf = el.state
        if el.focus_order is not None and el.focus_order > 0:
            sf += f" (focus #{el.focus_order})"
        if el.navigates_to:
            sf += f" -> {el.navigates_to}"
        notes = el.ai_notes.replace("\n", " ").replace("|", "/")
        lines.append(
            f"| {el.num_id} | {el.name} | `{el.widget_type}` | `{el.sizing_mode}` | "
            f"`{r.x:.0f}, {r.y:.0f}, {r.w:.0f}×{r.h:.0f}` | "
            f"`{el.rx:.2f}, {el.ry:.2f}, {el.rw:.2f}, {el.rh:.2f}` | "
            f"{txt.replace('|', '/')} | {sf} | {notes} |"
        )

    if screen.markup_layers:
        lines.extend([
            "",
            "## Drawn Markup Annotations",
            "",
            "| Layer | Color | Strokes | Bounds (px) | Notes |",
            "|---|---|---:|---|---|",
        ])
        for ml in screen.markup_layers:
            if not ml.visible:
                continue
            bb = ml.bounding_box()
            bb_txt = f"`{bb.x:.0f}, {bb.y:.0f}, {bb.w:.0f}×{bb.h:.0f}`" if bb else "-"
            notes = ml.ai_notes.replace("\n", " ").replace("|", "/")
            lines.append(f"| {ml.name} | `{ml.color}` | {len(ml.strokes)} | {bb_txt} | {notes} |")

    return "\n".join(lines) + "\n"


def build_compact_single_json(screen: Screen) -> str:
    """Return a compact single-file JSON payload of the screen and markup layers."""
    return json.dumps(build_layout_json(screen), separators=(",", ":"))


def _format_stroke_summary(kind: str, points: list[list[float]]) -> str:
    if len(points) < 2:
        return kind
    p1 = (points[0][0], points[0][1])
    p2 = (points[-1][0], points[-1][1])
    if kind == "box":
        x1, y1 = min(p1[0], p2[0]), min(p1[1], p2[1])
        x2, y2 = max(p1[0], p2[0]), max(p1[1], p2[1])
        return f"box ({x1:.0f},{y1:.0f} {x2 - x1:.0f}×{y2 - y1:.0f})"
    if kind in ("line", "arrow"):
        return f"{kind} ({p1[0]:.0f},{p1[1]:.0f})->({p2[0]:.0f},{p2[1]:.0f})"
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return f"pen ({min(xs):.0f},{min(ys):.0f} {max(xs) - min(xs):.0f}×{max(ys) - min(ys):.0f})"


def build_concise_ai_prompt(
    screen: Screen,
    baseline_screen: Optional[Screen] = None,
    file_path: str = "",
) -> str:
    """Build a token-lean prompt listing only layout changes vs baseline + markup annotations."""
    lines: list[str] = [f"Update UI `{screen.name}` ({screen.width}×{screen.height}, {screen.preset_name})"]
    if file_path:
        lines[0] += f" from `{file_path}`"
    lines.append("")

    # 1. Diff against baseline_screen
    changes: list[str] = []
    if baseline_screen is not None:
        base_map = {e.id: e for e in baseline_screen.elements}
        cur_map = {e.id: e for e in screen.elements}
        cur_layout = resolve_layout(screen, include_inactive_tabs=True)
        base_layout = resolve_layout(baseline_screen, include_inactive_tabs=True)

        for eid, el in cur_map.items():
            if eid not in base_map:
                r = cur_layout.rects.get(eid, Rect(0, 0, el.w, el.h))
                changes.append(
                    f"- **Added** `{el.name}` (`{el.widget_type}`) at ({r.x:.0f},{r.y:.0f} {r.w:.0f}×{r.h:.0f})"
                    + (f" — {el.ai_notes}" if el.ai_notes else "")
                )
        for eid, bel in base_map.items():
            if eid not in cur_map:
                changes.append(f"- **Removed** `{bel.name}` (`{bel.widget_type}`, `{eid}`)")

        for eid, el in cur_map.items():
            bel = base_map.get(eid)
            if bel is None:
                continue
            parts: list[str] = []
            br = base_layout.rects.get(eid)
            cr = cur_layout.rects.get(eid)
            if br and cr and (abs(br.x - cr.x) > 0.5 or abs(br.y - cr.y) > 0.5 or abs(br.w - cr.w) > 0.5 or abs(br.h - cr.h) > 0.5):
                parts.append(f"({br.x:.0f},{br.y:.0f} {br.w:.0f}×{br.h:.0f})->({cr.x:.0f},{cr.y:.0f} {cr.w:.0f}×{cr.h:.0f})")
            if el.name != bel.name:
                parts.append(f"renamed `{bel.name}`->`{el.name}`")
            if el.sizing_mode != bel.sizing_mode:
                parts.append(f"mode {bel.sizing_mode}->{el.sizing_mode}")
            if el.parent_id != bel.parent_id or el.tab_index != bel.tab_index:
                parts.append(f"reparented (tab {el.tab_index})")
            if el.focus_order != bel.focus_order:
                parts.append(f"focus {bel.focus_order}->{el.focus_order}")
            if el.ai_notes != bel.ai_notes and el.ai_notes:
                parts.append(f'note: "{el.ai_notes}"')
            for k in ("text", "bg_color", "border_color", "text_color"):
                if el.props.get(k) != bel.props.get(k):
                    parts.append(f"{k}: {el.props.get(k)!r}")
            if parts:
                changes.append(f"- **Changed** `{el.name}` (`{el.widget_type}`): " + "; ".join(parts))

    if changes:
        lines.append("## Changes")
        lines.extend(changes)
        lines.append("")

    # 2. Visible Markup Annotations
    mk_lines: list[str] = []
    for ml in screen.markup_layers:
        if not ml.visible or not ml.strokes:
            continue
        geom_list = ", ".join(_format_stroke_summary(s.kind, s.points) for s in ml.strokes[:6])
        if len(ml.strokes) > 6:
            geom_list += f", +{len(ml.strokes) - 6} more"
        note = f' — "{ml.ai_notes.strip()}"' if ml.ai_notes.strip() else ""
        mk_lines.append(f"- [{ml.color}] **{ml.name}**: {geom_list}{note}")

    if mk_lines:
        lines.append("## Markup Notes")
        lines.extend(mk_lines)
        lines.append("")

    # 3. Any element AI notes not already listed in Changes
    if not changes and not mk_lines:
        lines.append("No structural changes or markup notes yet. Compact layout:")
        cur_layout = resolve_layout(screen, include_inactive_tabs=True)
        for el in sorted(screen.elements, key=lambda e: e.num_id):
            r = cur_layout.rects.get(el.id, Rect(0, 0, el.w, el.h))
            note = f' — "{el.ai_notes}"' if el.ai_notes else ""
            lines.append(f"- #{el.num_id} `{el.widget_type}` **{el.name}** ({r.x:.0f},{r.y:.0f} {r.w:.0f}×{r.h:.0f}){note}")

    return "\n".join(lines).strip() + "\n"


def build_ai_prompt(screen: Screen, target_framework: str = "Generic") -> str:
    spec_md = build_markdown_spec(screen)
    intro = (
        f"Implement the UI layout shown in the attached annotated wireframe image "
        f"using **{target_framework}**.\n\n"
        f"Instructions:\n"
        f"- Match the hierarchy, element IDs (`#1`, `#2`, ...), and widget types accurately.\n"
        f"- Honor `static` elements with pixel bounds and `dynamic` elements with relative ratios/anchors.\n"
        f"- Maintain at least `{screen.global_buffer:.0f}px` spacing between sibling elements and container padding.\n"
        f"- Preserve focus navigation order and navigation target notes where specified.\n\n"
        f"---\n\n"
    )
    return intro + spec_md


def export_ai_bundle(
    screen: Screen,
    out_dir: str,
    target_framework: str = "Generic",
    include_annotated_png: bool = True,
    include_clean_png: bool = True,
    include_svg: bool = True,
    include_json: bool = True,
    include_markdown: bool = True,
    include_prompt: bool = True,
    png_scale: int = 2,
    include_buffer_glow: bool = True,
    include_grid: bool = False,
    include_focus_order: bool = True,
) -> list[str]:
    """Export selected AI handoff artifacts to out_dir and return created file paths."""
    os.makedirs(out_dir, exist_ok=True)
    slug = _slug(screen.name)
    created: list[str] = []

    if include_annotated_png:
        p = os.path.join(out_dir, f"{slug}_annotated.png")
        export_png(
            screen,
            p,
            annotated=True,
            scale=png_scale,
            include_buffer_glow=include_buffer_glow,
            include_grid=include_grid,
            include_focus_order=include_focus_order,
        )
        created.append(p)

    if include_clean_png:
        p = os.path.join(out_dir, f"{slug}_clean.png")
        export_png(
            screen,
            p,
            annotated=False,
            scale=png_scale,
            include_buffer_glow=False,
            include_grid=False,
            include_focus_order=False,
        )
        created.append(p)

    if include_svg:
        p = os.path.join(out_dir, f"{slug}.svg")
        export_svg(screen, p)
        created.append(p)

    if include_json:
        p = os.path.join(out_dir, f"{slug}_spec.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(build_layout_json(screen), f, indent=2)
        created.append(p)

    if include_markdown:
        p = os.path.join(out_dir, f"{slug}_spec.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(build_markdown_spec(screen))
        created.append(p)

    if include_prompt:
        p = os.path.join(out_dir, f"{slug}_ai_prompt.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write(build_ai_prompt(screen, target_framework))
        created.append(p)

    return created
