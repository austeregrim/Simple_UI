#!/usr/bin/env python3
"""Validate a Simple UI .sui.json layout and optionally render PNG previews."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SIMPLE_UI_ROOT = Path(os.environ.get("SIMPLE_UI_ROOT", Path(__file__).resolve().parents[3]))
if str(SIMPLE_UI_ROOT) not in sys.path:
    sys.path.insert(0, str(SIMPLE_UI_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from simple_ui.model.buffer_engine import analyze_buffers  # noqa: E402
from simple_ui.model.presets import WIDGET_CATALOG  # noqa: E402
from simple_ui.model.schema import Project, resolve_layout  # noqa: E402


def _slug(name: str) -> str:
    out = "".join(ch.lower() if ch.isalnum() else "_" for ch in str(name).strip())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_") or "view"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and optionally render a .sui.json file.")
    parser.add_argument("input", help="Path to .sui.json file")
    parser.add_argument("--render", help="Output PNG path (or base path when used with --all-tabs)")
    parser.add_argument("--clean", action="store_true", help="Render clean wireframe + markup (no #ID badges, focus arrows, or legend)")
    glow_group = parser.add_mutually_exclusive_group()
    glow_group.add_argument("--glow", action="store_true", help="Force buffer glow on in rendered PNG")
    glow_group.add_argument("--no-glow", action="store_true", help="Force buffer glow off in rendered PNG")
    parser.add_argument("--all-tabs", action="store_true", help="Render every tab of every tab_container across all screens")
    parser.add_argument("--scale", type=int, default=2, help="PNG scale factor (1-4, default 2)")
    args = parser.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"ERROR: File not found: {in_path}", file=sys.stderr)
        return 1

    try:
        proj = Project.load_json(str(in_path))
    except Exception as exc:
        print(f"ERROR: Failed to parse {in_path}: {exc}", file=sys.stderr)
        return 1

    print(f"Project: {proj.name} ({len(proj.screens)} screen(s))")
    for scr in proj.screens:
        layout = resolve_layout(scr, include_inactive_tabs=False)
        report = analyze_buffers(scr, layout)
        unknown = [e.widget_type for e in scr.elements if e.widget_type not in WIDGET_CATALOG]
        status = "OK" if report.ok else f"{len(report.violations)} spacing violation(s)"
        print(
            f"  - Screen '{scr.name}': {scr.width}x{scr.height} ({scr.preset_name}), "
            f"{len(scr.elements)} element(s), {len(scr.markup_layers)} markup layer(s), "
            f"buffer={scr.global_buffer:.0f}px [{status}]"
        )
        if unknown:
            print(f"    WARNING: Unknown widget types: {unknown}")
        for v in report.violations[:10]:
            print(f"    ! {v.kind}: {v.element_a} vs {v.element_b} ({v.distance:.1f}px < {v.required:.1f}px)")

    if args.render:
        from PyQt5.QtWidgets import QApplication
        from simple_ui.exporters.png_exporter import export_png

        _app = QApplication.instance() or QApplication([])
        annotated = not args.clean
        if args.glow:
            show_glow = True
        elif args.no_glow:
            show_glow = False
        else:
            show_glow = not args.clean
        show_focus = not args.clean

        base = Path(args.render)
        base.parent.mkdir(parents=True, exist_ok=True)
        stem = base.stem
        suffix = base.suffix or ".png"

        def _render_one(scr, out_file: Path) -> None:
            export_png(
                scr,
                str(out_file),
                annotated=annotated,
                scale=args.scale,
                include_buffer_glow=show_glow,
                include_grid=False,
                include_focus_order=show_focus,
            )
            mode = "Clean" if args.clean else "Annotated"
            print(f"Rendered {mode} PNG: {out_file}")

        if not args.all_tabs:
            _render_one(proj.active_screen, base if base.suffix else base.with_suffix(".png"))
        else:
            multi_scr = len(proj.screens) > 1
            for scr in proj.screens:
                tab_containers = [e for e in scr.elements if e.widget_type == "tab_container"]
                scr_prefix = f"{stem}_{_slug(scr.name)}" if multi_scr else stem
                if not tab_containers:
                    _render_one(scr, base.parent / f"{scr_prefix}{suffix}")
                    continue
                tc = tab_containers[0]
                tabs = list(tc.props.get("tabs") or ["Tab 1"])
                orig_tab = int(tc.props.get("active_tab", 0))
                try:
                    for idx, tname in enumerate(tabs):
                        tc.props["active_tab"] = idx
                        out_file = base.parent / f"{scr_prefix}_tab{idx}_{_slug(tname)}{suffix}"
                        _render_one(scr, out_file)
                finally:
                    tc.props["active_tab"] = orig_tab

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
