"""Streamlined AI handoff dialog: Quick Copy to Clipboard + Advanced File Export."""

from __future__ import annotations

from typing import Callable, Optional

from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from simple_ui.exporters.ai_bundle import (
    TARGET_FRAMEWORKS,
    build_ai_prompt,
    build_compact_single_json,
    build_concise_ai_prompt,
    export_ai_bundle,
)
from simple_ui.exporters.png_exporter import render_screen_image
from simple_ui.model.schema import Screen


class ExportDialog(QDialog):
    """Two-tab AI handoff dialog: Quick Copy (concise prompt/image/JSON) and Export Files."""

    def __init__(
        self,
        screen: Screen,
        parent: Optional[QWidget] = None,
        baseline_screen: Optional[Screen] = None,
        file_path: str = "",
        on_reset_baseline: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._screen = screen
        self._baseline_screen = baseline_screen
        self._file_path = file_path
        self._on_reset_baseline = on_reset_baseline
        self.setWindowTitle("Share with AI")
        self.resize(700, 520)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # ------------------------------------------------------------------
        # Tab 1: Quick Copy to AI (default)
        # ------------------------------------------------------------------
        quick_tab = QWidget()
        ql = QVBoxLayout(quick_tab)
        ql.setSpacing(8)

        opts_row = QHBoxLayout()
        opts_row.addWidget(QLabel("Copy Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Changes & Markup (Concise)", "concise")
        self.mode_combo.addItem("Single JSON (Compact)", "json")
        self.mode_combo.addItem("Full Prompt + Spec", "full")
        self.mode_combo.currentIndexChanged.connect(self._refresh_quick_preview)
        opts_row.addWidget(self.mode_combo, 1)

        self.reset_base_btn = QPushButton("Reset Baseline")
        self.reset_base_btn.setToolTip("Set current layout as baseline so future prompts list only new edits")
        self.reset_base_btn.clicked.connect(self._handle_reset_baseline)
        opts_row.addWidget(self.reset_base_btn)
        ql.addLayout(opts_row)

        img_row = QHBoxLayout()
        img_row.addWidget(QLabel("Image Style:"))
        self.img_style_combo = QComboBox()
        self.img_style_combo.addItem("Clean + Markup (Recommended)", "clean")
        self.img_style_combo.addItem("Annotated (#IDs + Focus Arrows)", "annotated")
        img_row.addWidget(self.img_style_combo, 1)
        self.quick_glow_chk = QCheckBox("Buffer Glow")
        self.quick_glow_chk.setChecked(False)
        img_row.addWidget(self.quick_glow_chk)
        ql.addLayout(img_row)

        self.quick_preview = QPlainTextEdit()
        self.quick_preview.setReadOnly(True)
        ql.addWidget(self.quick_preview, 1)

        self.tok_lbl = QLabel("")
        self.tok_lbl.setStyleSheet("color: #94A3B8; font-size: 8pt;")
        ql.addWidget(self.tok_lbl)

        copy_btns = QHBoxLayout()
        self.copy_prompt_btn = QPushButton("Copy Prompt")
        self.copy_prompt_btn.setObjectName("primaryBtn")
        self.copy_prompt_btn.clicked.connect(self._copy_prompt)
        copy_btns.addWidget(self.copy_prompt_btn)

        self.copy_img_btn = QPushButton("Copy Image")
        self.copy_img_btn.clicked.connect(self._copy_image)
        copy_btns.addWidget(self.copy_img_btn)

        self.copy_json_btn = QPushButton("Copy JSON")
        self.copy_json_btn.clicked.connect(self._copy_json)
        copy_btns.addWidget(self.copy_json_btn)
        ql.addLayout(copy_btns)

        self.tabs.addTab(quick_tab, "Quick Copy to AI")

        # ------------------------------------------------------------------
        # Tab 2: Export Files (Advanced)
        # ------------------------------------------------------------------
        adv_tab = QWidget()
        al = QVBoxLayout(adv_tab)
        top_row = QHBoxLayout()

        art_box = QGroupBox("Output Files")
        art_l = QVBoxLayout(art_box)
        self.chk_annotated_png = QCheckBox("Annotated PNG (IDs, borders, legend)")
        self.chk_annotated_png.setChecked(True)
        self.chk_clean_png = QCheckBox("Clean Wireframe PNG")
        self.chk_clean_png.setChecked(True)
        self.chk_svg = QCheckBox("Semantic SVG (nested groups + data-*)")
        self.chk_svg.setChecked(True)
        self.chk_json = QCheckBox("Structured JSON Layout Spec")
        self.chk_json.setChecked(True)
        self.chk_md = QCheckBox("Markdown Spec Table")
        self.chk_md.setChecked(False)
        self.chk_prompt = QCheckBox("AI Implementation Prompt (.md)")
        self.chk_prompt.setChecked(True)
        for c in (
            self.chk_annotated_png,
            self.chk_clean_png,
            self.chk_svg,
            self.chk_json,
            self.chk_md,
            self.chk_prompt,
        ):
            art_l.addWidget(c)
        top_row.addWidget(art_box, 1)

        opt_box = QGroupBox("Render & Prompt Options")
        opt_f = QFormLayout(opt_box)
        self.framework_combo = QComboBox()
        self.framework_combo.addItems(TARGET_FRAMEWORKS)
        self.framework_combo.currentTextChanged.connect(self._refresh_quick_preview)
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(1, 4)
        self.scale_spin.setValue(2)
        self.scale_spin.setSuffix("x")
        self.chk_glow = QCheckBox("Include Buffer Glow")
        self.chk_glow.setChecked(True)
        self.chk_grid = QCheckBox("Include Grid")
        self.chk_grid.setChecked(False)
        self.chk_focus = QCheckBox("Include Focus Order Arrows")
        self.chk_focus.setChecked(True)
        opt_f.addRow("Target Framework:", self.framework_combo)
        opt_f.addRow("PNG Scale:", self.scale_spin)
        opt_f.addRow("", self.chk_glow)
        opt_f.addRow("", self.chk_grid)
        opt_f.addRow("", self.chk_focus)
        top_row.addWidget(opt_box, 1)
        al.addLayout(top_row)
        al.addStretch(1)

        self.export_btn = QPushButton("Export Bundle to Folder...")
        self.export_btn.setObjectName("primaryBtn")
        self.export_btn.clicked.connect(self._export_bundle)
        al.addWidget(self.export_btn)

        self.tabs.addTab(adv_tab, "Export Files (Advanced)")

        # Bottom row
        bottom = QHBoxLayout()
        self.status_lbl = QLabel("")
        bottom.addWidget(self.status_lbl, 1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        self._refresh_quick_preview()

    def _current_prompt_text(self) -> str:
        mode = str(self.mode_combo.currentData())
        if mode == "json":
            return build_compact_single_json(self._screen)
        if mode == "full":
            return build_ai_prompt(self._screen, self.framework_combo.currentText())
        return build_concise_ai_prompt(self._screen, self._baseline_screen, self._file_path)

    def _refresh_quick_preview(self) -> None:
        txt = self._current_prompt_text()
        self.quick_preview.setPlainText(txt)
        approx_tokens = max(1, len(txt) // 4)
        self.tok_lbl.setText(f"{len(txt):,} chars  •  ~{approx_tokens:,} tokens")

    def _handle_reset_baseline(self) -> None:
        if self._on_reset_baseline:
            self._on_reset_baseline()
        self._baseline_screen = self._screen
        self._refresh_quick_preview()
        self.status_lbl.setText("Diff baseline reset to current layout.")

    def _copy_prompt(self) -> None:
        cb = QApplication.clipboard()
        if cb:
            cb.setText(self._current_prompt_text())
            self.status_lbl.setText("Copied prompt to clipboard.")

    def _copy_json(self) -> None:
        cb = QApplication.clipboard()
        if cb:
            cb.setText(build_compact_single_json(self._screen))
            self.status_lbl.setText("Copied compact single JSON to clipboard.")

    def _copy_image(self) -> None:
        annotated = (self.img_style_combo.currentData() == "annotated")
        img = render_screen_image(
            self._screen,
            annotated=annotated,
            scale=2,
            include_buffer_glow=self.quick_glow_chk.isChecked(),
            include_grid=False,
            include_focus_order=annotated,
        )
        cb = QApplication.clipboard()
        if cb:
            cb.setImage(img)
            self.status_lbl.setText(f"Copied {'annotated' if annotated else 'clean'} image to clipboard.")

    def _export_bundle(self) -> None:
        out_dir = QFileDialog.getExistingDirectory(self, "Select Output Folder for Export")
        if not out_dir:
            return
        try:
            created = export_ai_bundle(
                self._screen,
                out_dir,
                target_framework=self.framework_combo.currentText(),
                include_annotated_png=self.chk_annotated_png.isChecked(),
                include_clean_png=self.chk_clean_png.isChecked(),
                include_svg=self.chk_svg.isChecked(),
                include_json=self.chk_json.isChecked(),
                include_markdown=self.chk_md.isChecked(),
                include_prompt=self.chk_prompt.isChecked(),
                png_scale=self.scale_spin.value(),
                include_buffer_glow=self.chk_glow.isChecked(),
                include_grid=self.chk_grid.isChecked(),
                include_focus_order=self.chk_focus.isChecked(),
            )
            QMessageBox.information(self, "Export Complete", f"Exported {len(created)} file(s) to:\n{out_dir}")
            self.status_lbl.setText(f"Exported {len(created)} file(s).")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
