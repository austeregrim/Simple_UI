"""High-contrast Annotated PNG and Clean Wireframe PNG exporters."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QImage, QPainter

from simple_ui.canvas.renderer import (
    RenderOptions,
    draw_legend_bar,
    legend_bar_height,
    render_screen,
)
from simple_ui.model.buffer_engine import analyze_buffers
from simple_ui.model.schema import Screen, resolve_layout


def render_screen_image(
    screen: Screen,
    annotated: bool = True,
    scale: int = 2,
    include_buffer_glow: bool = True,
    include_grid: bool = False,
    include_focus_order: bool = True,
) -> QImage:
    """Render a screen to a QImage (annotated for AI comprehension or clean wireframe)."""
    scale = max(1, min(4, int(scale)))
    layout = resolve_layout(screen, include_inactive_tabs=False)
    report = analyze_buffers(screen, layout)
    extra_h = legend_bar_height(screen.width) if annotated else 0
    total_h = screen.height + extra_h

    img = QImage(screen.width * scale, total_h * scale, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#14171E"))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.TextAntialiasing, True)
    painter.scale(scale, scale)

    opts = RenderOptions(
        show_grid=include_grid,
        show_buffer_glow=include_buffer_glow,
        show_safe_zone=screen.show_safe_zone,
        show_ai_annotations=annotated,
        show_focus_order=include_focus_order,
        show_legend=annotated,
        show_selection=False,
        is_export=True,
        show_violation_labels=annotated,
    )
    render_screen(painter, screen, layout, report, opts)

    if annotated:
        draw_legend_bar(painter, screen, report, float(screen.height), float(extra_h))

    painter.end()
    return img


def export_png(
    screen: Screen,
    out_path: str,
    annotated: bool = True,
    scale: int = 2,
    include_buffer_glow: bool = True,
    include_grid: bool = False,
    include_focus_order: bool = True,
) -> str:
    img = render_screen_image(
        screen,
        annotated=annotated,
        scale=scale,
        include_buffer_glow=include_buffer_glow,
        include_grid=include_grid,
        include_focus_order=include_focus_order,
    )
    if not img.save(out_path, "PNG"):
        raise IOError(f"Failed to save PNG to {out_path}")
    return out_path
