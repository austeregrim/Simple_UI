#!/usr/bin/env python3
"""Generate crisp multi-resolution PNG icons and scalable SVG for Simple UI."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt5.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "simple_ui" / "assets"
ICON_SIZES = [16, 24, 32, 48, 64, 96, 128, 256, 512]


def render_icon(size: int) -> QImage:
    """Render the Simple UI icon onto a square transparent QImage."""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)

    s = size / 256.0
    p.scale(s, s)

    # Outer rounded dark studio tile
    bg_rect = QRectF(12, 12, 232, 232)
    bg_grad = QLinearGradient(0, 12, 0, 244)
    bg_grad.setColorAt(0.0, QColor("#1E2538"))
    bg_grad.setColorAt(1.0, QColor("#111520"))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor("#3B475F"), 6.0))
    p.drawRoundedRect(bg_rect, 46, 46)

    # Subtle grid dots inside canvas
    if size >= 32:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(148, 163, 184, 34))
        for gx in range(44, 220, 28):
            for gy in range(44, 220, 28):
                p.drawEllipse(QPointF(gx, gy), 2.2, 2.2)

    # Cyan buffer-glow halo around main wireframe layout group
    glow = QRadialGradient(QPointF(122, 118), 108)
    glow.setColorAt(0.0, QColor(34, 211, 238, 95))
    glow.setColorAt(0.55, QColor(34, 211, 238, 52))
    glow.setColorAt(0.88, QColor(34, 211, 238, 18))
    glow.setColorAt(1.0, QColor(34, 211, 238, 0))
    p.setBrush(glow)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(28, 30, 200, 188), 28, 28)

    # Top-left purple Graphic Placeholder card with diagonal cross
    gfx_rect = QRectF(42, 48, 104, 86)
    p.setBrush(QColor("#2E1A47"))
    p.setPen(QPen(QColor("#A855F7"), 5.5))
    p.drawRoundedRect(gfx_rect, 14, 14)
    p.setPen(QPen(QColor("#C084FC"), 3.2, Qt.DashLine))
    p.drawLine(QPointF(50, 56), QPointF(138, 126))
    p.drawLine(QPointF(138, 56), QPointF(50, 126))

    # Right blue Button card
    btn_rect = QRectF(162, 48, 52, 86)
    btn_grad = QLinearGradient(162, 48, 162, 134)
    btn_grad.setColorAt(0.0, QColor("#3B82F6"))
    btn_grad.setColorAt(1.0, QColor("#1D4ED8"))
    p.setBrush(btn_grad)
    p.setPen(QPen(QColor("#93C5FD"), 4.5))
    p.drawRoundedRect(btn_rect, 14, 14)

    # Bottom amber Progress Bar track + fill
    prg_track = QRectF(42, 152, 172, 34)
    p.setBrush(QColor("#141923"))
    p.setPen(QPen(QColor("#F59E0B"), 4.5))
    p.drawRoundedRect(prg_track, 12, 12)
    prg_fill = QRectF(48, 158, 108, 22)
    p.setBrush(QColor("#F59E0B"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(prg_fill, 8, 8)

    # Crisp yellow markup pen accent / stylus in bottom-right
    pen_path = QPainterPath()
    pen_path.moveTo(156, 206)
    pen_path.lineTo(176, 186)
    pen_path.lineTo(222, 140)
    pen_path.lineTo(234, 152)
    pen_path.lineTo(188, 198)
    pen_path.closeSubpath()
    p.setBrush(QColor("#FACC15"))
    p.setPen(QPen(QColor("#0F172A"), 4.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(pen_path)
    p.setBrush(QColor("#FFFFFF"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(158, 204), 5.0, 5.0)

    p.end()
    return img


def write_svg(out_path: Path) -> None:
    svg = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#1E2538"/>
      <stop offset="100%" stop-color="#111520"/>
    </linearGradient>
    <linearGradient id="btn" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#3B82F6"/>
      <stop offset="100%" stop-color="#1D4ED8"/>
    </linearGradient>
    <radialGradient id="halo" cx="50%" cy="48%" r="48%">
      <stop offset="0%" stop-color="#22D3EE" stop-opacity="0.38"/>
      <stop offset="55%" stop-color="#22D3EE" stop-opacity="0.20"/>
      <stop offset="88%" stop-color="#22D3EE" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#22D3EE" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="12" y="12" width="232" height="232" rx="46" fill="url(#bg)" stroke="#3B475F" stroke-width="6"/>
  <rect x="28" y="30" width="200" height="188" rx="28" fill="url(#halo)"/>
  <rect x="42" y="48" width="104" height="86" rx="14" fill="#2E1A47" stroke="#A855F7" stroke-width="5.5"/>
  <line x1="50" y1="56" x2="138" y2="126" stroke="#C084FC" stroke-width="3.2" stroke-dasharray="8,6"/>
  <line x1="138" y1="56" x2="50" y2="126" stroke="#C084FC" stroke-width="3.2" stroke-dasharray="8,6"/>
  <rect x="162" y="48" width="52" height="86" rx="14" fill="url(#btn)" stroke="#93C5FD" stroke-width="4.5"/>
  <rect x="42" y="152" width="172" height="34" rx="12" fill="#141923" stroke="#F59E0B" stroke-width="4.5"/>
  <rect x="48" y="158" width="108" height="22" rx="8" fill="#F59E0B"/>
  <polygon points="156,206 176,186 222,140 234,152 188,198" fill="#FACC15" stroke="#0F172A" stroke-width="4" stroke-linejoin="round"/>
  <circle cx="158" cy="204" r="5" fill="#FFFFFF"/>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")


def main() -> int:
    _app = QApplication.instance() or QApplication([])
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for sz in ICON_SIZES:
        d = ASSETS_DIR / "icons" / f"{sz}x{sz}"
        d.mkdir(parents=True, exist_ok=True)
        img = render_icon(sz)
        out = d / "simple-ui.png"
        if not img.save(str(out), "PNG"):
            raise RuntimeError(f"Failed to save {out}")
        if sz == 256:
            main_png = ASSETS_DIR / "simple-ui.png"
            img.save(str(main_png), "PNG")
    write_svg(ASSETS_DIR / "simple-ui.svg")
    print(f"Generated {len(ICON_SIZES)} PNG icons and simple-ui.svg in {ASSETS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
