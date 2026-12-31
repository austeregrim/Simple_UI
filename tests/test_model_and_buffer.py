"""Tests for data model, static/dynamic sizing, buffer engine, and combos."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from simple_ui.model.buffer_engine import analyze_buffers, snap_rect_to_buffer
from simple_ui.model.combos import (
    BUILTIN_COMBOS,
    create_combo_from_selection,
    load_user_combos,
    save_user_combos,
    stamp_combo,
)
from simple_ui.model.schema import (
    Project,
    Rect,
    Screen,
    convert_sizing_mode,
    create_element,
    reparent_element,
    resolve_layout,
)


class TestModelAndBuffer(unittest.TestCase):
    def test_static_dynamic_conversion_and_resize(self) -> None:
        scr = Screen(name="Test", width=720, height=480)
        b_static = create_element(scr, "button", Rect(100, 100, 120, 40), sizing_mode="static")
        b_dyn = create_element(scr, "button", Rect(360, 240, 180, 96), sizing_mode="static")
        convert_sizing_mode(scr, b_dyn.id, "dynamic")
        self.assertAlmostEqual(b_dyn.rx, 0.5, places=3)
        self.assertAlmostEqual(b_dyn.ry, 0.5, places=3)
        self.assertAlmostEqual(b_dyn.rw, 0.25, places=3)
        self.assertAlmostEqual(b_dyn.rh, 0.20, places=3)

        # Resize viewport
        scr.width = 1440
        scr.height = 960
        layout = resolve_layout(scr)
        # Static element unchanged
        self.assertAlmostEqual(layout.rects[b_static.id].w, 120.0, places=1)
        self.assertAlmostEqual(layout.rects[b_static.id].h, 40.0, places=1)
        # Dynamic element scaled 2x
        self.assertAlmostEqual(layout.rects[b_dyn.id].x, 720.0, places=1)
        self.assertAlmostEqual(layout.rects[b_dyn.id].w, 360.0, places=1)
        self.assertAlmostEqual(layout.rects[b_dyn.id].h, 192.0, places=1)

    def test_aspect_ratio_lock_and_min_clamp(self) -> None:
        scr = Screen(name="Clamp", width=1000, height=500)
        gfx = create_element(scr, "graphic", Rect(0, 0, 200, 100), sizing_mode="dynamic")
        gfx.lock_aspect = True
        gfx.aspect_ratio = 2.0
        gfx.min_w = 150
        scr.width = 400
        scr.height = 400
        layout = resolve_layout(scr)
        # Raw rw*400 = 80 -> clamped to 150, h = w/2 = 75
        self.assertAlmostEqual(layout.rects[gfx.id].w, 150.0, places=1)
        self.assertAlmostEqual(layout.rects[gfx.id].h, 75.0, places=1)

    def test_reparent_preserves_visual_rect(self) -> None:
        scr = Screen(name="Reparent", width=720, height=480)
        cnt = create_element(scr, "container", Rect(100, 80, 300, 200))
        btn = create_element(scr, "button", Rect(140, 120, 100, 36))
        self.assertTrue(reparent_element(scr, btn.id, cnt.id))
        layout = resolve_layout(scr)
        self.assertAlmostEqual(layout.rects[btn.id].x, 140.0, places=1)
        self.assertAlmostEqual(layout.rects[btn.id].y, 120.0, places=1)
        # Circular reparenting blocked
        self.assertFalse(reparent_element(scr, cnt.id, btn.id))

    def test_buffer_sibling_and_parent_padding(self) -> None:
        scr = Screen(name="Buf", width=720, height=480, global_buffer=10.0)
        a = create_element(scr, "button", Rect(20, 20, 100, 40))
        b = create_element(scr, "button", Rect(129, 20, 100, 40))  # gap = 9px < 10px
        rep = analyze_buffers(scr, resolve_layout(scr))
        self.assertFalse(rep.ok)
        self.assertIn(a.id, rep.violated_ids)
        self.assertIn(b.id, rep.violated_ids)

        # Move b to exactly 10px gap
        b.x = 130
        rep2 = analyze_buffers(scr, resolve_layout(scr))
        self.assertTrue(rep2.ok)

        # Parent container with child comfortably padded should NOT trigger parent-child violation
        cnt = create_element(scr, "container", Rect(20, 100, 240, 120))
        cnt.padding = 10.0
        create_element(scr, "button", Rect(32, 112, 100, 36), parent_id=cnt.id)
        rep3 = analyze_buffers(scr, resolve_layout(scr))
        self.assertTrue(rep3.ok)

        # Child violating inner padding by 6px
        create_element(scr, "button", Rect(24, 160, 100, 36), parent_id=cnt.id)
        rep4 = analyze_buffers(scr, resolve_layout(scr))
        self.assertFalse(rep4.ok)
        self.assertTrue(any(v.kind == "parent_padding" for v in rep4.violations))

    def test_snap_to_buffer(self) -> None:
        scr = Screen(name="Snap", width=720, height=480, global_buffer=10.0, snap_to_buffer=True, snap_to_guides=False)
        a = create_element(scr, "button", Rect(20, 20, 100, 40))
        b = create_element(scr, "button", Rect(160, 20, 100, 40))
        layout = resolve_layout(scr)
        # Candidate placed at x=133 (3px past exact buffer edge 130)
        snapped, guides = snap_rect_to_buffer(scr, layout, {b.id}, Rect(133, 20, 100, 40), None)
        self.assertAlmostEqual(snapped.x, 130.0, places=1)
        self.assertTrue(any(g.kind == "buffer" for g in guides))

    def test_project_json_roundtrip_and_combos(self) -> None:
        scr = Screen(name="Roundtrip", width=720, height=480)
        carousel = next(c for c in BUILTIN_COMBOS if c.id == "builtin_carousel")
        ids = stamp_combo(scr, carousel, Rect(20, 20, 380, 176))
        self.assertGreater(len(ids), 3)

        proj = Project(name="Demo", screens=[scr], active_screen_id=scr.id)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.sui.json"
            proj.save_json(str(p))
            loaded = Project.load_json(str(p))
            self.assertEqual(loaded.name, "Demo")
            self.assertEqual(len(loaded.active_screen.elements), len(scr.elements))

            # Custom combo save/load
            custom = create_combo_from_selection(scr, resolve_layout(scr), [ids[0]], "My Carousel")
            cp = Path(td) / "user_combos.json"
            save_user_combos([custom], cp)
            reloaded = load_user_combos(cp)
            self.assertEqual(len(reloaded), 1)
            self.assertEqual(reloaded[0].name, "My Carousel")

    def test_markup_layers_grouping_and_roundtrip(self) -> None:
        from simple_ui.model.schema import MarkupStroke

        scr = Screen(name="Markup", width=720, height=480)
        y1 = scr.get_or_create_markup_layer_for_color("#FACC15")
        y1.strokes.append(MarkupStroke(kind="pen", points=[[10, 10], [40, 20], [60, 40]], width=2.5))
        y2 = scr.get_or_create_markup_layer_for_color("#facc15")
        self.assertIs(y1, y2)
        y2.strokes.append(MarkupStroke(kind="line", points=[[10, 50], [90, 50]], width=2.5))

        m1 = scr.get_or_create_markup_layer_for_color("#EC4899")
        m1.strokes.append(MarkupStroke(kind="arrow", points=[[100, 100], [180, 140]], width=3.0))
        m1.ai_notes = "Selection indicator"
        self.assertEqual(len(scr.markup_layers), 2)
        self.assertIsNotNone(y1.bounding_box())

        proj = Project(name="MarkupDemo", screens=[scr], active_screen_id=scr.id)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "markup.sui.json"
            proj.save_json(str(p))
            loaded = Project.load_json(str(p))
            mls = loaded.active_screen.markup_layers
            self.assertEqual(len(mls), 2)
            self.assertEqual(len(mls[0].strokes), 2)
            self.assertEqual(mls[1].ai_notes, "Selection indicator")

    def test_focus_zero_normalized_and_widget_aliases(self) -> None:
        from simple_ui.model.schema import UIElement

        el_zero = UIElement.from_dict({"name": "Label", "widget_type": "label", "focus_order": 0})
        self.assertIsNone(el_zero.focus_order)
        el_neg = UIElement.from_dict({"name": "Label2", "widget_type": "label", "focus_order": -3})
        self.assertIsNone(el_neg.focus_order)
        el_pos = UIElement.from_dict({"name": "Btn", "widget_type": "button", "focus_order": 2})
        self.assertEqual(el_pos.focus_order, 2)

        el_list = UIElement.from_dict({"name": "Shop", "widget_type": "scroll_list"})
        self.assertEqual(el_list.widget_type, "listbox")
        el_grid = UIElement.from_dict({"name": "Tray", "widget_type": "grid"})
        self.assertEqual(el_grid.widget_type, "slot_grid")
        el_step = UIElement.from_dict({"name": "Essence", "widget_type": "stepper"})
        self.assertEqual(el_step.widget_type, "stepper")


if __name__ == "__main__":
    unittest.main()
