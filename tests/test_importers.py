"""Tests for all UI format importers (including real workspace project files)."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from simple_ui.importers.design_formats import import_excalidraw_json, import_figma_json, import_svg
from simple_ui.importers.godot_tscn import import_godot_tscn
from simple_ui.importers.html_css import import_html
from simple_ui.importers.lua_ui import import_lua_ui
from simple_ui.importers.xml_ui import import_android_xml, import_qt_ui


class TestImporters(unittest.TestCase):
    def test_godot_real_or_synthetic(self) -> None:
        real_orb_env = os.environ.get("SIMPLE_UI_TEST_TSCN")
        real_orb = Path(real_orb_env) if real_orb_env else None
        if real_orb and real_orb.exists():
            scr, notes = import_godot_tscn(real_orb.read_text(encoding="utf-8", errors="replace"), "SideTabDrawer")
            self.assertGreaterEqual(len(scr.elements), 3)
            self.assertTrue(notes)

        sample = """[gd_scene format=3]
[node name="Root" type="Control"]
offset_right = 640.0
offset_bottom = 480.0
[node name="PlayBtn" type="Button" parent="."]
offset_left = 20.0
offset_top = 20.0
offset_right = 140.0
offset_bottom = 60.0
text = "Play"
"""
        scr2, _ = import_godot_tscn(sample, "Sample")
        self.assertEqual(len(scr2.elements), 2)
        self.assertEqual(scr2.elements[1].props["text"], "Play")

    def test_html_css(self) -> None:
        html = """<div><h1>Menu</h1><button id="play_btn">Play</button><input placeholder="Name"/></div>"""
        scr, _ = import_html(html, "HTML Test")
        self.assertGreaterEqual(len(scr.elements), 4)

    def test_qt_ui_and_android_xml(self) -> None:
        qt = """<ui version="4.0"><widget class="QDialog" name="Dlg">
        <property name="geometry"><rect><x>0</x><y>0</y><width>400</width><height>300</height></rect></property>
        <widget class="QPushButton" name="OkBtn"><property name="text"><string>OK</string></property></widget>
        </widget></ui>"""
        scr_qt, _ = import_qt_ui(qt, "Qt Test")
        self.assertEqual(scr_qt.width, 400)
        self.assertEqual(len(scr_qt.elements), 1)

        android = """<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
        android:layout_width="match_parent" android:layout_height="match_parent">
        <TextView android:id="@+id/title" android:layout_width="200dp" android:layout_height="36dp" android:text="Hello"/>
        <Button android:id="@+id/btn_go" android:layout_width="160dp" android:layout_height="48dp" android:text="Go"/>
        </LinearLayout>"""
        scr_and, _ = import_android_xml(android, "Android Test")
        self.assertGreaterEqual(len(scr_and.elements), 3)

    def test_svg_excalidraw_figma(self) -> None:
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480">
        <g id="el_1" data-type="button" data-name="Start"><rect x="20" y="20" width="120" height="40"/><text>Start</text></g>
        </svg>"""
        scr_svg, _ = import_svg(svg)
        self.assertEqual(len(scr_svg.elements), 1)
        self.assertEqual(scr_svg.elements[0].widget_type, "button")

        ex = json.dumps({"type": "excalidraw", "elements": [{"type": "rectangle", "x": 10, "y": 10, "width": 120, "height": 40}]})
        scr_ex, _ = import_excalidraw_json(ex)
        self.assertEqual(len(scr_ex.elements), 1)

        fig = json.dumps({"name": "F", "document": {"type": "FRAME", "name": "Main", "absoluteBoundingBox": {"x": 0, "y": 0, "width": 400, "height": 300}, "children": [{"type": "TEXT", "name": "Title", "characters": "Hi", "absoluteBoundingBox": {"x": 20, "y": 20, "width": 100, "height": 24}}]}})
        scr_fig, _ = import_figma_json(fig)
        self.assertEqual(len(scr_fig.elements), 2)

    def test_lua_love2d_and_pigui(self) -> None:
        wildloom_env = os.environ.get("SIMPLE_UI_TEST_LUA")
        wildloom = Path(wildloom_env) if wildloom_env else None
        if wildloom and wildloom.exists():
            scr_w, _ = import_lua_ui(wildloom.read_text(encoding="utf-8", errors="replace"), "Wildloom Town")
            self.assertGreaterEqual(len(scr_w.elements), 1)

        pigui_sample = """local ui = require 'pigui'
ui.window("Ship Status", function()
  ui.text("Hull: 100%")
  ui.button("Launch")
end)"""
        scr_p, _ = import_lua_ui(pigui_sample, "PiGUI Test")
        self.assertGreaterEqual(len(scr_p.elements), 3)


if __name__ == "__main__":
    unittest.main()
