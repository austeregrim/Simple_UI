"""Clean semantic SVG exporter with nested <g> hierarchy and data-* metadata."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Optional

from simple_ui.model.presets import TAB_HEADER_H, WIDGET_CATALOG
from simple_ui.model.schema import LayoutResult, Rect, Screen, UIElement, resolve_layout


def _fmt_rect(r: Rect) -> str:
    return f"{r.x:.1f},{r.y:.1f},{r.w:.1f},{r.h:.1f}"


def _build_element_group(
    parent_xml: ET.Element,
    el: UIElement,
    screen: Screen,
    layout: LayoutResult,
    by_parent: dict[Optional[str], list[UIElement]],
) -> None:
    r = layout.rects.get(el.id, Rect(0, 0, el.w, el.h))
    spec = WIDGET_CATALOG.get(el.widget_type)
    accent = el.accent_color()
    fill = str(el.props.get("bg_color") or (spec.fill_color if spec else "#1F2937"))
    stroke = str(el.props.get("border_color") or accent)
    text_fill = str(el.props.get("text_color") or "#F8FAFC")

    attrs = {
        "id": el.id,
        "data-uid": str(el.num_id),
        "data-name": el.name,
        "data-type": el.widget_type,
        "data-sizing": el.sizing_mode,
        "data-anchor": el.anchor,
        "data-tab-index": str(el.tab_index),
        "data-bounds-px": _fmt_rect(r),
        "data-bounds-ratio": f"{el.rx:.4f},{el.ry:.4f},{el.rw:.4f},{el.rh:.4f}",
        "data-state": el.state,
        "data-buffer-px": f"{screen.effective_buffer(el):.1f}",
    }
    if el.focus_order is not None and el.focus_order > 0:
        attrs["data-focus-order"] = str(el.focus_order)
    if el.navigates_to:
        attrs["data-navigates-to"] = el.navigates_to
    if el.ai_notes:
        attrs["data-notes"] = el.ai_notes

    g = ET.SubElement(parent_xml, "g", attrs)

    stroke_dash = "5,3" if el.widget_type == "container" else ""
    rect_attrs = {
        "x": f"{r.x:.1f}",
        "y": f"{r.y:.1f}",
        "width": f"{r.w:.1f}",
        "height": f"{r.h:.1f}",
        "rx": "4",
        "ry": "4",
        "fill": fill,
        "fill-opacity": "0.85" if el.is_container else "0.95",
        "stroke": stroke,
        "stroke-width": "1.6",
    }
    if stroke_dash:
        rect_attrs["stroke-dasharray"] = stroke_dash
    ET.SubElement(g, "rect", rect_attrs)

    if el.widget_type == "graphic":
        ET.SubElement(g, "line", {
            "x1": f"{r.left:.1f}", "y1": f"{r.top:.1f}",
            "x2": f"{r.right:.1f}", "y2": f"{r.bottom:.1f}",
            "stroke": accent, "stroke-dasharray": "4,3", "stroke-width": "1",
        })
        ET.SubElement(g, "line", {
            "x1": f"{r.right:.1f}", "y1": f"{r.top:.1f}",
            "x2": f"{r.left:.1f}", "y2": f"{r.bottom:.1f}",
            "stroke": accent, "stroke-dasharray": "4,3", "stroke-width": "1",
        })
    elif el.widget_type == "progressbar":
        val = max(0.0, min(100.0, float(el.props.get("value", 65))))
        ET.SubElement(g, "rect", {
            "x": f"{r.x + 2:.1f}", "y": f"{r.y + 2:.1f}",
            "width": f"{max(0.0, (r.w - 4) * val / 100.0):.1f}",
            "height": f"{max(2.0, r.h - 4):.1f}",
            "rx": "3", "fill": accent,
        })
    elif el.widget_type == "stepper":
        aw = min(24.0, r.w * 0.16)
        ET.SubElement(g, "line", {"x1": f"{r.x + aw:.1f}", "y1": f"{r.y:.1f}", "x2": f"{r.x + aw:.1f}", "y2": f"{r.bottom:.1f}", "stroke": stroke, "stroke-width": "1"})
        ET.SubElement(g, "line", {"x1": f"{r.right - aw:.1f}", "y1": f"{r.y:.1f}", "x2": f"{r.right - aw:.1f}", "y2": f"{r.bottom:.1f}", "stroke": stroke, "stroke-width": "1"})
        for cx, sym in ((r.x + aw * 0.5, "<"), (r.right - aw * 0.5, ">")):
            s_el = ET.SubElement(g, "text", {"x": f"{cx:.1f}", "y": f"{r.cy + 4:.1f}", "fill": stroke, "font-size": "11", "text-anchor": "middle", "font-family": "sans-serif"})
            s_el.text = sym
    elif el.widget_type == "listbox":
        items = list(el.props.get("items") or [])
        vis_rows = max(1, int(el.props.get("visible_rows", max(1, len(items) or 4))))
        sel_idx = int(el.props.get("selected_index", 0))
        rh = max(12.0, (r.h - 6) / vis_rows)
        for ri in range(min(vis_rows, len(items))):
            ry = r.y + 3 + ri * rh
            if ri == sel_idx:
                ET.SubElement(g, "rect", {"x": f"{r.x + 3:.1f}", "y": f"{ry:.1f}", "width": f"{max(4.0, r.w - 14):.1f}", "height": f"{rh - 1:.1f}", "fill": accent, "fill-opacity": "0.28"})
            it_el = ET.SubElement(g, "text", {"x": f"{r.x + 10:.1f}", "y": f"{ry + rh * 0.65:.1f}", "fill": text_fill, "font-size": "10", "font-family": "sans-serif"})
            it_el.text = str(items[ri])
    elif el.widget_type == "slot_grid":
        cols = max(1, int(el.props.get("cols", 4)))
        rows = max(1, int(el.props.get("rows", 3)))
        gap = max(1.0, float(el.props.get("gap", 6)))
        sel_idx = int(el.props.get("selected_index", -1))
        cw = max(4.0, (r.w - 12 - gap * (cols - 1)) / cols)
        ch = max(4.0, (r.h - 12 - gap * (rows - 1)) / rows)
        for ri in range(rows):
            for ci in range(cols):
                idx = ri * cols + ci
                ET.SubElement(g, "rect", {
                    "x": f"{r.x + 6 + ci * (cw + gap):.1f}", "y": f"{r.y + 6 + ri * (ch + gap):.1f}",
                    "width": f"{cw:.1f}", "height": f"{ch:.1f}", "rx": "3",
                    "fill": accent if idx == sel_idx else "#FFFFFF",
                    "fill-opacity": "0.25" if idx == sel_idx else "0.06",
                    "stroke": accent if idx == sel_idx else stroke, "stroke-width": "1.2" if idx == sel_idx else "0.8",
                })
    elif el.widget_type == "tab_container":
        tabs = list(el.props.get("tabs") or ["Tab 1"])
        active_tab = int(el.props.get("active_tab", 0))
        tw = r.w / max(1, len(tabs))
        hh = min(TAB_HEADER_H, r.h)
        for i, tname in enumerate(tabs):
            tx = r.x + i * tw
            ET.SubElement(g, "rect", {
                "x": f"{tx:.1f}", "y": f"{r.y:.1f}",
                "width": f"{tw:.1f}", "height": f"{hh:.1f}",
                "fill": accent if i == active_tab else "#141720",
                "stroke": accent, "stroke-width": "1",
            })
            tt = ET.SubElement(g, "text", {
                "x": f"{tx + tw * 0.5:.1f}", "y": f"{r.y + hh * 0.65:.1f}",
                "fill": "#FFFFFF" if i == active_tab else "#A3AEC2",
                "font-size": "10", "text-anchor": "middle", "font-family": "sans-serif",
            })
            tt.text = str(tname)

    txt_val = str(el.props.get("text", "") or el.props.get("placeholder", ""))
    if txt_val and el.widget_type not in ("tab_container", "listbox", "slot_grid"):
        ty = r.y + 14 if el.is_container else r.cy + 4
        tx = r.x + 8 if el.is_container else r.cx
        anchor = "start" if el.is_container else "middle"
        t_el = ET.SubElement(g, "text", {
            "x": f"{tx:.1f}",
            "y": f"{ty:.1f}",
            "fill": text_fill,
            "font-size": str(int(el.props.get("font_size", 11))),
            "text-anchor": anchor,
            "font-family": "sans-serif",
        })
        t_el.text = txt_val

    for child in by_parent.get(el.id, []):
        _build_element_group(g, child, screen, layout, by_parent)


def generate_svg(screen: Screen) -> str:
    """Generate a semantic SVG string preserving full hierarchy (all tabs included)."""
    layout = resolve_layout(screen, include_inactive_tabs=True)
    svg = ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg",
        "width": str(screen.width),
        "height": str(screen.height),
        "viewBox": f"0 0 {screen.width} {screen.height}",
        "data-screen-name": screen.name,
        "data-preset": screen.preset_name,
        "data-buffer-px": f"{screen.global_buffer:.1f}",
        "data-default-mode": screen.default_sizing_mode,
    })

    ET.SubElement(svg, "rect", {
        "x": "0", "y": "0",
        "width": str(screen.width), "height": str(screen.height),
        "fill": "#14171E",
    })

    by_parent: dict[Optional[str], list[UIElement]] = {}
    for el in screen.elements:
        by_parent.setdefault(el.parent_id, []).append(el)

    for el in by_parent.get(None, []):
        _build_element_group(svg, el, screen, layout, by_parent)

    # Export visible markup annotation layers
    for ml in screen.markup_layers:
        if not ml.visible or not ml.strokes:
            continue
        mg = ET.SubElement(svg, "g", {
            "id": ml.id,
            "class": "markup-layer",
            "data-name": ml.name,
            "data-color": ml.color,
            "data-notes": ml.ai_notes,
        })
        for st in ml.strokes:
            if len(st.points) < 2:
                continue
            if st.kind == "pen":
                pts = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in st.points)
                ET.SubElement(mg, "polyline", {
                    "points": pts,
                    "fill": "none",
                    "stroke": ml.color,
                    "stroke-width": f"{st.width:.1f}",
                    "stroke-linecap": "round",
                    "stroke-linejoin": "round",
                })
            elif st.kind == "box":
                x1, y1 = min(st.points[0][0], st.points[-1][0]), min(st.points[0][1], st.points[-1][1])
                x2, y2 = max(st.points[0][0], st.points[-1][0]), max(st.points[0][1], st.points[-1][1])
                ET.SubElement(mg, "rect", {
                    "x": f"{x1:.1f}",
                    "y": f"{y1:.1f}",
                    "width": f"{max(1.0, x2 - x1):.1f}",
                    "height": f"{max(1.0, y2 - y1):.1f}",
                    "fill": "none",
                    "stroke": ml.color,
                    "stroke-width": f"{st.width:.1f}",
                    "data-kind": "box",
                })
            else:
                ET.SubElement(mg, "line", {
                    "x1": f"{st.points[0][0]:.1f}",
                    "y1": f"{st.points[0][1]:.1f}",
                    "x2": f"{st.points[-1][0]:.1f}",
                    "y2": f"{st.points[-1][1]:.1f}",
                    "stroke": ml.color,
                    "stroke-width": f"{st.width:.1f}",
                    "stroke-linecap": "round",
                    "data-kind": st.kind,
                })

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(svg, encoding="unicode")


def export_svg(screen: Screen, out_path: str) -> str:
    svg_text = generate_svg(screen)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg_text)
    return out_path
