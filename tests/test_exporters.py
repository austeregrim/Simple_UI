"""Tests for Annotated PNG, Clean PNG, Semantic SVG, and AI Prompt bundle exporters."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from simple_ui.exporters.ai_bundle import build_ai_prompt, build_layout_json, build_markdown_spec, export_ai_bundle
from simple_ui.exporters.png_exporter import render_screen_image
from simple_ui.exporters.svg_exporter import generate_svg
from simple_ui.model.combos import BUILTIN_COMBOS, stamp_combo
from simple_ui.model.schema import Rect, Screen, create_element

_APP = QApplication.instance() or QApplication([])


class TestExporters(unittest.TestCase):
    def _sample_screen(self) -> Screen:
        scr = Screen(name="Handheld Home", width=720, height=480, global_buffer=10.0)
        carousel = next(c for c in BUILTIN_COMBOS if c.id == "builtin_carousel")
        stamp_combo(scr, carousel, Rect(20, 20, 380, 176))
        tabs = next(c for c in BUILTIN_COMBOS if c.id == "builtin_tabbed")
        stamp_combo(scr, tabs, Rect(416, 20, 284, 216))
        b1 = create_element(scr, "button", Rect(20, 220, 120, 40), name="Launch")
        b1.focus_order = 1
        b1.ai_notes = "Launches selected title."
        from simple_ui.model.schema import MarkupStroke
        mk = scr.get_or_create_markup_layer_for_color("#FACC15", "Selection Sketch")
        mk.ai_notes = "Custom selection glow arc."
        mk.strokes.append(MarkupStroke(kind="pen", points=[[20, 275], [80, 295], [140, 275]], width=2.5))
        mk.strokes.append(MarkupStroke(kind="arrow", points=[[150, 240], [210, 240]], width=2.5))
        mk.strokes.append(MarkupStroke(kind="box", points=[[20, 310], [160, 370]], width=2.5))
        return scr

    def test_png_and_svg_and_bundle(self) -> None:
        scr = self._sample_screen()
        img = render_screen_image(scr, annotated=True, scale=1)
        self.assertEqual(img.width(), 720)
        self.assertGreater(img.height(), 480)

        svg_str = generate_svg(scr)
        root = ET.fromstring(svg_str)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("data-bounds-px", svg_str)
        self.assertIn("data-notes", svg_str)
        self.assertIn('class="markup-layer"', svg_str)
        self.assertIn('data-kind="box"', svg_str)

        data = build_layout_json(scr)
        self.assertEqual(data["screen"]["width"], 720)
        self.assertIn("spacing_status", data)
        self.assertEqual(len(data["markup_layers"]), 1)

        md = build_markdown_spec(scr)
        self.assertIn("# UI Layout Spec: Handheld Home", md)
        self.assertIn("Launches selected title.", md)
        self.assertIn("## Drawn Markup Annotations", md)

        prompt = build_ai_prompt(scr, "LÖVE2D (Lua)")
        self.assertIn("LÖVE2D (Lua)", prompt)

        with tempfile.TemporaryDirectory() as td:
            files = export_ai_bundle(scr, td, target_framework="Godot 4 (.tscn / GDScript)", png_scale=1)
            self.assertEqual(len(files), 6)
            for f in files:
                self.assertTrue(Path(f).exists())
                self.assertGreater(Path(f).stat().st_size, 0)
            parsed = json.loads((Path(td) / "handheld_home_spec.json").read_text(encoding="utf-8"))
            self.assertTrue(parsed["elements"])

    def test_new_widgets_colors_and_graphic_image_path(self) -> None:
        from PyQt5.QtGui import QColor, QImage

        with tempfile.TemporaryDirectory() as td:
            # Create a tiny solid green sprite PNG
            sprite = QImage(16, 16, QImage.Format_ARGB32)
            sprite.fill(QColor("#22C55E"))
            sp_path = Path(td) / "sprite.png"
            sprite.save(str(sp_path), "PNG")

            scr = Screen(name="RPG Sheet", width=720, height=480, global_buffer=10.0)
            scr.source_dir = td
            lbl = create_element(scr, "label", Rect(20, 14, 180, 24), name="Title")
            lbl.focus_order = 0  # should be ignored in focus arrows/SVG
            lbl.props["text_color"] = "#FDE68A"

            stp = create_element(scr, "stepper", Rect(20, 50, 200, 34), name="Essence")
            stp.props["options"] = ["Ember Essence", "Frost Essence"]
            stp.props["border_color"] = "#F97316"
            stp.focus_order = 1

            lst = create_element(scr, "listbox", Rect(20, 96, 220, 140), name="Grimoire")
            lst.props["items"] = ["Fireball", "Ice Shard", "Wind Step", "Bloom"]
            lst.props["selected_index"] = 1
            lst.props["bg_color"] = "#172033"
            lst.focus_order = 2

            grd = create_element(scr, "slot_grid", Rect(260, 96, 220, 140), name="Card Tray")
            grd.props["cols"] = 3
            grd.props["rows"] = 2
            grd.props["slot_labels"] = ["I", "II", "III", "IV", "V", "VI"]
            grd.props["border_color"] = "#D4AF37"
            grd.focus_order = 3

            gfx = create_element(scr, "graphic", Rect(500, 96, 140, 140), name="Creature")
            gfx.props["image_path"] = "sprite.png"
            gfx.props["border_color"] = "#22C55E"

            img = render_screen_image(scr, annotated=False, scale=1, include_buffer_glow=False)
            # Sample center pixel of graphic widget -> should match green sprite (#22C55E)
            px = QColor(img.pixel(570, 166))
            self.assertGreater(px.green(), 170)
            self.assertLess(px.red(), 60)

            svg_str = generate_svg(scr)
            self.assertIn('fill="#172033"', svg_str)
            self.assertIn('stroke="#D4AF37"', svg_str)
            self.assertNotIn('data-focus-order="0"', svg_str)
            self.assertIn('data-focus-order="1"', svg_str)

    def test_concise_ai_prompt_diff_and_markup(self) -> None:
        from simple_ui.exporters.ai_bundle import build_compact_single_json, build_concise_ai_prompt
        from simple_ui.model.schema import MarkupStroke

        base = Screen(name="Shop", width=720, height=480)
        b1 = create_element(base, "button", Rect(20, 20, 120, 40), name="Buy")
        b_old = create_element(base, "label", Rect(20, 80, 100, 20), name="OldHint")

        cur = Screen.from_dict(base.to_dict())
        cur.get_element(b1.id).x = 50
        cur.elements = [e for e in cur.elements if e.id != b_old.id]
        create_element(cur, "button", Rect(200, 20, 120, 40), name="Sell")
        mk = cur.get_or_create_markup_layer_for_color("#FACC15", "Glow Border")
        mk.ai_notes = "Draw a glowing border here"
        mk.strokes.append(MarkupStroke(kind="box", points=[[40, 10], [180, 70]], width=2.5))
        mk.strokes.append(MarkupStroke(kind="arrow", points=[[190, 40], [200, 40]], width=2.5))

        prompt = build_concise_ai_prompt(cur, base, "/tmp/shop.sui.json")
        self.assertIn("## Changes", prompt)
        self.assertIn("Added", prompt)
        self.assertIn("Sell", prompt)
        self.assertIn("Removed", prompt)
        self.assertIn("OldHint", prompt)
        self.assertIn("Changed", prompt)
        self.assertIn("Buy", prompt)
        self.assertIn("## Markup Notes", prompt)
        self.assertIn("Glow Border", prompt)
        self.assertIn("box (40,10 140×60)", prompt)
        self.assertIn("Draw a glowing border here", prompt)

        compact = build_compact_single_json(cur)
        parsed = json.loads(compact)
        self.assertEqual(parsed["screen"]["name"], "Shop")
        self.assertEqual(len(parsed["markup_layers"]), 1)


if __name__ == "__main__":
    unittest.main()
