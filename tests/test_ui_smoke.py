"""Offscreen GUI smoke test that exercises core flows and writes verification PNGs."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtWidgets import QApplication

from simple_ui.exporters.png_exporter import export_png
from simple_ui.model.combos import BUILTIN_COMBOS, stamp_combo
from simple_ui.model.schema import Rect, create_element
from simple_ui.ui.main_window import MainWindow
from simple_ui.ui.theme import apply_dark_theme

_APP = QApplication.instance() or QApplication([])
apply_dark_theme(_APP)


class TestUISmoke(unittest.TestCase):
    def test_mainwindow_flows_and_render(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            win.show()
            _APP.processEvents()

            scr = win.project.active_screen
            scr.name = "Handheld Launcher"
            scr.global_buffer = 10.0

            # Stamp Carousel, Player Controls, and Tabbed Container
            carousel = next(c for c in BUILTIN_COMBOS if c.id == "builtin_carousel")
            player = next(c for c in BUILTIN_COMBOS if c.id == "builtin_player_controls")
            tabbed = next(c for c in BUILTIN_COMBOS if c.id == "builtin_tabbed")
            stamp_combo(scr, carousel, Rect(18, 18, 360, 196))
            stamp_combo(scr, player, Rect(18, 232, 340, 102))
            tab_ids = stamp_combo(scr, tabbed, Rect(396, 18, 306, 224))

            # Switch active tab on tabbed container to tab 1 ("Controls")
            tab_el = scr.get_element(tab_ids[0])
            tab_el.props["active_tab"] = 1

            # Place two buttons 4px apart to demonstrate RED buffer violation glow
            b1 = create_element(scr, "button", Rect(18, 356, 128, 40), name="Play Game")
            b1.focus_order = 1
            b1.state = "focused"
            b1.ai_notes = "Launches selected game."
            b2 = create_element(scr, "button", Rect(150, 356, 128, 40), name="Favorites")
            b2.focus_order = 2

            # Dynamic slider + dropdown on bottom-right
            sl = create_element(scr, "slider", Rect(396, 270, 306, 28), name="Volume")
            sl.props["value"] = 68
            drp = create_element(scr, "dropdown", Rect(396, 320, 180, 34), name="Core Select")
            drp.props["text"] = "mGBA"
            rad = create_element(scr, "radio", Rect(594, 324, 108, 26), name="CRT")
            rad.props["checked"] = True
            tgl = create_element(scr, "toggle", Rect(396, 372, 130, 28), name="Shaders")
            chk = create_element(scr, "checkbox", Rect(546, 372, 140, 28), name="Save State")

            # Verify undo/redo with palette double-click
            count_before = len(scr.elements)
            win._on_palette_dbl("button")
            self.assertEqual(len(scr.elements), count_before + 1)
            win.undo_stack.undo()
            self.assertEqual(len(win.project.active_screen.elements), count_before)
            win.undo_stack.redo()
            self.assertEqual(len(win.project.active_screen.elements), count_before + 1)
            win.undo_stack.undo()

            # Add sample markup layer (pen + arrow) for visual verification
            from simple_ui.model.schema import MarkupStroke
            scr = win.project.active_screen
            mk = scr.get_or_create_markup_layer_for_color("#FACC15", "Selection Visual")
            mk.ai_notes = "Sketched selection ring + arrow cue."
            mk.strokes.append(MarkupStroke(kind="pen", points=[[386, 262], [396, 254], [708, 254], [708, 306], [396, 306], [386, 298]], width=2.5))
            mk.strokes.append(MarkupStroke(kind="arrow", points=[[290, 376], [386, 340]], width=2.5))

            win.canvas.show_ai_annotations = False
            win.canvas.show_focus_order = True
            win._full_refresh()
            win.canvas.fit_to_view()
            _APP.processEvents()

            # Confirm red violation is detected (b1 and b2 are 4px apart < 10px)
            self.assertFalse(win.canvas.get_report().ok)
            self.assertIn("violation", win.spacing_pill.text())

            # Save verification screenshots
            out_dir = Path(td)
            mw_png = out_dir / "verify_mainwindow.png"
            exp_png = out_dir / "verify_annotated_export.png"
            win.grab().save(str(mw_png), "PNG")
            export_png(
                win.project.active_screen,
                str(exp_png),
                annotated=True,
                scale=2,
                include_buffer_glow=True,
                include_grid=False,
                include_focus_order=True,
            )
            self.assertTrue(mw_png.exists() and mw_png.stat().st_size > 5000)
            self.assertTrue(exp_png.exists() and exp_png.stat().st_size > 5000)
            win.close()

    def test_canvas_mouse_and_wheel_events(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            win.show()
            _APP.processEvents()
            canvas = win.canvas

            # Hover move
            move_ev = QMouseEvent(
                QMouseEvent.MouseMove,
                QPointF(160.0, 140.0),
                Qt.NoButton,
                Qt.NoButton,
                Qt.NoModifier,
            )
            canvas.mouseMoveEvent(move_ev)

            # Draw a button with press -> move -> release
            canvas.set_tool("button")
            press_ev = QMouseEvent(
                QMouseEvent.MouseButtonPress,
                QPointF(100.0, 100.0),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            drag_ev = QMouseEvent(
                QMouseEvent.MouseMove,
                QPointF(240.0, 150.0),
                Qt.LeftButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            rel_ev = QMouseEvent(
                QMouseEvent.MouseButtonRelease,
                QPointF(240.0, 150.0),
                Qt.LeftButton,
                Qt.NoButton,
                Qt.NoModifier,
            )
            canvas.mousePressEvent(press_ev)
            canvas.mouseMoveEvent(drag_ev)
            canvas.mouseReleaseEvent(rel_ev)
            self.assertEqual(len(win.project.active_screen.elements), 1)

            # Ctrl+Wheel zoom
            wheel_ev = QWheelEvent(
                QPointF(180.0, 140.0),
                QPointF(180.0, 140.0),
                QPoint(0, 0),
                QPoint(0, 120),
                Qt.NoButton,
                Qt.ControlModifier,
                Qt.NoScrollPhase,
                False,
            )
            z_before = canvas.zoom
            canvas.wheelEvent(wheel_ev)
            self.assertGreater(canvas.zoom, z_before)
            win.close()

    def test_dropdown_palette_contrast(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            pal = _APP.palette()
            base = pal.color(pal.Base)
            text = pal.color(pal.Text)
            self.assertLess(base.lightness(), 80)
            self.assertGreater(text.lightness(), 200)
            self.assertIn("QComboBox QAbstractItemView", _APP.styleSheet())
            win.close()

    def test_hierarchy_columns_and_multi_reparent(self) -> None:
        from PyQt5.QtWidgets import QHeaderView
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            hdr = win.hierarchy_panel.tree.header()
            for col in range(4):
                self.assertEqual(hdr.sectionResizeMode(col), QHeaderView.Interactive)
            scr = win.project.active_screen
            cnt = create_element(scr, "container", Rect(20, 20, 300, 200), name="Box")
            b1 = create_element(scr, "button", Rect(40, 40, 80, 32), name="B1")
            b2 = create_element(scr, "button", Rect(140, 40, 80, 32), name="B2")
            win._on_reparent_requested([b1.id, b2.id], cnt.id, 0)
            self.assertEqual(b1.parent_id, cnt.id)
            self.assertEqual(b2.parent_id, cnt.id)
            win.undo_stack.undo()
            self.assertIsNone(win.project.active_screen.get_element(b1.id).parent_id)
            self.assertIsNone(win.project.active_screen.get_element(b2.id).parent_id)
            win.close()

    def test_collapsible_pinned_properties(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            scr = win.project.active_screen
            b = create_element(scr, "button", Rect(20, 20, 120, 40), name="TestBtn")
            win.canvas.set_selection([b.id])
            win._full_refresh()
            sec = win.properties_panel.sections["sizing"]
            self.assertTrue(sec.is_row_pinned("mode"))
            self.assertFalse(sec.is_row_pinned("anchor"))
            sec.set_collapsed(True)
            self.assertTrue(sec.is_row_visible("mode"))
            self.assertTrue(sec.is_row_visible("xy"))
            self.assertFalse(sec.is_row_visible("anchor"))
            sec.set_row_pinned("anchor", True)
            self.assertTrue(sec.is_row_visible("anchor"))
            win.close()

    def test_markup_canvas_tools_and_eraser(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            win.show()
            _APP.processEvents()
            canvas = win.canvas
            canvas.markup_color = "#22D3EE"
            canvas.set_tool("markup_pen")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(80, 80), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(120, 100), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(160, 90), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(160, 90), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            scr = win.project.active_screen
            self.assertEqual(len(scr.markup_layers), 1)
            self.assertEqual(len(scr.markup_layers[0].strokes), 1)

            # Second stroke same color stays on same layer
            canvas.set_tool("markup_line")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(80, 130), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(180, 130), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(180, 130), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(len(scr.markup_layers), 1)
            self.assertEqual(len(scr.markup_layers[0].strokes), 2)

            # Eraser removes the line stroke
            canvas.set_tool("markup_eraser")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(130, 130), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(130, 130), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(len(scr.markup_layers[0].strokes), 1)

            # Markup Box tool draws a box and eraser hits its perimeter edge
            canvas.set_tool("markup_box")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(90, 160), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(210, 220), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(210, 220), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(len(scr.markup_layers[0].strokes), 2)
            self.assertEqual(scr.markup_layers[0].strokes[-1].kind, "box")

            # Click top edge of the box (canvas coord ~150, 160) using canvas_to_view
            edge_view = canvas.canvas_to_view(QPointF(150, 160))
            box_view_start = canvas.canvas_to_view(QPointF(90, 160))
            box_view_end = canvas.canvas_to_view(QPointF(210, 220))
            scr.markup_layers[0].strokes.clear()
            canvas.set_tool("markup_box")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, box_view_start, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, box_view_end, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, box_view_end, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(len(scr.markup_layers[0].strokes), 1)
            canvas.set_tool("markup_eraser")
            canvas.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, edge_view, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            canvas.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, edge_view, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertEqual(len(scr.markup_layers[0].strokes), 0)
            win.close()

    def test_ai_notes_cursor_preserved_while_typing(self) -> None:
        from PyQt5.QtGui import QTextCursor
        from simple_ui.model.schema import MarkupStroke

        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            scr = win.project.active_screen
            btn = create_element(scr, "button", Rect(20, 20, 120, 40), name="Etch")
            btn.ai_notes = "Base"
            win.canvas.set_selection([btn.id])
            win._full_refresh()

            # Append characters one at a time at the end of element AI notes
            ne = win.properties_panel.notes_edit
            cur = ne.textCursor()
            cur.movePosition(QTextCursor.End)
            ne.setTextCursor(cur)
            for ch in " note!":
                ne.insertPlainText(ch)
            self.assertEqual(ne.toPlainText(), "Base note!")
            self.assertEqual(ne.textCursor().position(), len("Base note!"))

            # Append characters one at a time at the end of markup layer AI notes
            mk = scr.get_or_create_markup_layer_for_color("#FACC15", "Etch Flow Arrow")
            mk.ai_notes = "Flow"
            mk.strokes.append(MarkupStroke(kind="arrow", points=[[10, 10], [80, 10]], width=2.5))
            win._on_tree_markup_selected(mk.id)
            me = win.properties_panel.mk_notes_edit
            cur2 = me.textCursor()
            cur2.movePosition(QTextCursor.End)
            me.setTextCursor(cur2)
            for ch in " arrow.":
                me.insertPlainText(ch)
            self.assertEqual(me.toPlainText(), "Flow arrow.")
            self.assertEqual(me.textCursor().position(), len("Flow arrow."))
            win.close()

    def test_palette_snap_modes_and_reflow(self) -> None:
        from PyQt5.QtCore import Qt as _Qt
        from simple_ui.ui.palette_panel import SNAP_WIDTHS

        with tempfile.TemporaryDirectory() as td:
            win = MainWindow(
                user_combos_path=Path(td) / "user_combos.json",
                ui_prefs_path=Path(td) / "ui_prefs.json",
            )
            win.show()
            _APP.processEvents()
            pal = win.palette_panel
            # Confirm top column-selector bar was removed
            self.assertFalse(hasattr(pal, "_mode_bar"))

            # Verify automatic snap targets prevent half-column widths
            # AND never bounce wider when dragged at or below 1col width
            self.assertIsNone(pal.snap_target_for_width(SNAP_WIDTHS["1col"]))
            self.assertIsNone(pal.snap_target_for_width(40))
            self.assertEqual(pal.snap_target_for_width(54), SNAP_WIDTHS["1col"])
            self.assertEqual(pal.snap_target_for_width(86), SNAP_WIDTHS["2col"])
            self.assertEqual(pal.snap_target_for_width(140), SNAP_WIDTHS["3col"])
            self.assertEqual(pal.snap_target_for_width(180), SNAP_WIDTHS["wide"])
            self.assertIsNone(pal.snap_target_for_width(240))

            # Verify section reordering & persistence
            self.assertEqual(pal.section_order[0], "elements")
            pal.reorder_section("markup", "top")
            self.assertEqual(pal.section_order[0], "markup")
            pal.reorder_section("elements", "top")

            expected_cols = {"1col": 1, "2col": 2, "3col": 3, "wide": 1}
            for mode in ("wide", "3col", "2col", "1col"):
                pal.set_layout_mode(mode, request_snap=True)
                _APP.processEvents()
                _APP.processEvents()
                self.assertEqual(
                    pal.current_mode,
                    mode,
                    f"dock.w={win.left_dock.width()} dock.min={win.left_dock.minimumSizeHint().width()} pal.w={pal.width()}",
                )
                self.assertEqual(pal.grid_columns_for_mode(mode), expected_cols[mode])
                if mode == "wide":
                    self.assertEqual(pal.select_btn.toolButtonStyle(), _Qt.ToolButtonTextBesideIcon)
                else:
                    self.assertEqual(pal.select_btn.toolButtonStyle(), _Qt.ToolButtonIconOnly)
                out_dir = Path(td)
                win.grab().save(str(out_dir / f"verify_palette_{mode}.png"), "PNG")
                self.assertLessEqual(abs(win.left_dock.width() - SNAP_WIDTHS[mode]), 18)

            # Verify double-click signal places a default element
            placed = []
            pal.element_double_clicked.connect(placed.append)
            pal._el_buttons[0][1].double_clicked.emit()
            self.assertEqual(len(placed), 1)
            win.close()

    def test_recents_quick_tools_and_select_behind(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prefs = Path(td) / "ui_prefs.json"
            proj_file = Path(td) / "recent_demo.sui.json"
            win = MainWindow(user_combos_path=Path(td) / "user_combos.json", ui_prefs_path=prefs)
            scr = win.project.active_screen
            back = create_element(scr, "button", Rect(40, 40, 200, 120), name="BackBtn")
            front = create_element(scr, "container", Rect(20, 20, 260, 160), name="FrontOverlay")
            win.current_file = str(proj_file)
            win._save_project()

            # Recent files menu populated and persisted
            self.assertIn(str(proj_file.resolve()), win.recent_files)
            self.assertGreaterEqual(len(win.recent_menu.actions()), 2)

            # Customizable quick tools pin/unpin
            self.assertNotIn("markup_pen", win.quick_tools)
            win.toggle_quick_tool_pinned("markup_pen")
            self.assertIn("markup_pen", win.quick_tools)
            self.assertIn("markup_pen", win._quick_buttons)

            # elements_at returns front first, back second
            win._full_refresh()
            hits = win.canvas.elements_at(QPointF(100, 100))
            self.assertEqual(hits, [front.id, back.id])

            # Selecting behind-element works & z-order bring forward moves it above front
            win.canvas.set_selection([back.id])
            win._reorder_z("forward")
            hits_after = win.canvas.elements_at(QPointF(100, 100))
            self.assertEqual(hits_after[0], back.id)

            # Quick copy image places valid image on clipboard
            win._quick_copy_image()
            self.assertFalse(_APP.clipboard().image().isNull())
            win._quick_copy_prompt()
            self.assertIn("Update UI", _APP.clipboard().text())
            win.close()


if __name__ == "__main__":
    unittest.main()
