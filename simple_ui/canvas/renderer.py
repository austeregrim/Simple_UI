"""Shared QPainter renderer for interactive canvas and PNG exports."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from simple_ui.model.buffer_engine import BufferReport, SnapGuide
from simple_ui.model.presets import TAB_HEADER_H, WIDGET_CATALOG, WIDGET_ORDER
from simple_ui.model.schema import LayoutResult, MarkupStroke, Rect, Screen, UIElement


@dataclass
class RenderOptions:
    show_grid: bool = True
    show_buffer_glow: bool = True
    show_safe_zone: bool = False
    show_ai_annotations: bool = False
    show_focus_order: bool = False
    show_legend: bool = False
    show_selection: bool = True
    selected_ids: set[str] = field(default_factory=set)
    selected_markup_id: Optional[str] = None
    hovered_id: Optional[str] = None
    guides: list[SnapGuide] = field(default_factory=list)
    scale_factor: float = 1.0
    draw_preview_rect: Optional[Rect] = None
    draw_preview_label: str = ""
    draw_markup_preview: Optional[tuple[MarkupStroke, str]] = None
    is_export: bool = False
    show_violation_labels: bool = True


def _qrect(r: Rect) -> QRectF:
    return QRectF(r.x, r.y, r.w, r.h)


def _color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return c


def _opt_color(el: UIElement, key: str, fallback: QColor) -> QColor:
    raw = el.props.get(key)
    if isinstance(raw, str) and raw.strip():
        c = QColor(raw.strip())
        if c.isValid():
            return c
    return QColor(fallback)


_IMAGE_CACHE: dict[tuple[str, float], Optional[QPixmap]] = {}


def _load_graphic_pixmap(image_path: str, source_dir: str = "") -> Optional[QPixmap]:
    raw = str(image_path or "").strip()
    if not raw:
        return None
    p = Path(raw).expanduser()
    if not p.is_absolute() and source_dir:
        p = Path(source_dir) / p
    try:
        resolved = str(p.resolve())
        if not os.path.isfile(resolved):
            return None
        mtime = os.path.getmtime(resolved)
    except OSError:
        return None
    key = (resolved, mtime)
    if key in _IMAGE_CACHE:
        return _IMAGE_CACHE[key]
    pm = QPixmap(resolved)
    res = None if pm.isNull() else pm
    if len(_IMAGE_CACHE) > 64:
        _IMAGE_CACHE.clear()
    _IMAGE_CACHE[key] = res
    return res


def _sharp_falloff_stops(base_color: QColor) -> list[tuple[float, QColor]]:
    """Radial/edge glow stops with luminous interior and sharp falloff at 1.0."""
    def at(alpha: int) -> QColor:
        c = QColor(base_color)
        c.setAlpha(alpha)
        return c

    return [
        (0.00, at(132)),
        (0.50, at(88)),
        (0.82, at(38)),
        (0.95, at(10)),
        (1.00, at(0)),
    ]


def draw_buffer_glow(
    painter: QPainter,
    rect: Rect,
    radius: float,
    is_violated: bool,
) -> None:
    """Draw exact Minkowski-sum radial glow with sharp outer falloff around a rectangle."""
    if radius <= 0.5:
        return

    base = QColor("#FF2D3A") if is_violated else QColor("#22D3EE")
    stops = _sharp_falloff_stops(base)

    x, y, w, h = rect.x, rect.y, rect.w, rect.h
    R = float(radius)

    painter.save()
    painter.setPen(Qt.NoPen)

    # Top strip
    g_top = QLinearGradient(0, y, 0, y - R)
    for pos, col in stops:
        g_top.setColorAt(pos, col)
    painter.fillRect(QRectF(x, y - R, w, R), g_top)

    # Bottom strip
    g_bot = QLinearGradient(0, y + h, 0, y + h + R)
    for pos, col in stops:
        g_bot.setColorAt(pos, col)
    painter.fillRect(QRectF(x, y + h, w, R), g_bot)

    # Left strip
    g_left = QLinearGradient(x, 0, x - R, 0)
    for pos, col in stops:
        g_left.setColorAt(pos, col)
    painter.fillRect(QRectF(x - R, y, R, h), g_left)

    # Right strip
    g_right = QLinearGradient(x + w, 0, x + w + R, 0)
    for pos, col in stops:
        g_right.setColorAt(pos, col)
    painter.fillRect(QRectF(x + w, y, R, h), g_right)

    # 4 corner radial quadrants (clipped cleanly so seams are invisible)
    corners = [
        (x, y, QRectF(x - R, y - R, R, R)),
        (x + w, y, QRectF(x + w, y - R, R, R)),
        (x, y + h, QRectF(x - R, y + h, R, R)),
        (x + w, y + h, QRectF(x + w, y + h, R, R)),
    ]
    for cx, cy, clip_rect in corners:
        painter.save()
        painter.setClipRect(clip_rect)
        rg = QRadialGradient(QPointF(cx, cy), R)
        for pos, col in stops:
            rg.setColorAt(pos, col)
        painter.fillRect(clip_rect, rg)
        painter.restore()

    # Sharp outer boundary ring at exact radius R
    ring_color = QColor("#FF3B47") if is_violated else QColor("#22D3EE")
    ring_color.setAlpha(215 if is_violated else 150)
    pen = QPen(ring_color, 1.4 if is_violated else 1.0, Qt.SolidLine if is_violated else Qt.DashLine)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(QRectF(x - R, y - R, w + 2 * R, h + 2 * R), R, R)
    painter.restore()


def _draw_grid(painter: QPainter, screen: Screen) -> None:
    step = max(4, int(screen.grid_size))
    painter.save()
    minor = QColor("#2B313D")
    major = QColor("#363E4D")
    minor_pen = QPen(minor, 1.0)
    minor_pen.setCosmetic(True)
    major_pen = QPen(major, 1.0)
    major_pen.setCosmetic(True)

    major_every = step * 4
    for x in range(0, screen.width + 1, step):
        painter.setPen(major_pen if x % major_every == 0 else minor_pen)
        painter.drawLine(x, 0, x, screen.height)
    for y in range(0, screen.height + 1, step):
        painter.setPen(major_pen if y % major_every == 0 else minor_pen)
        painter.drawLine(0, y, screen.width, y)
    painter.restore()


def _draw_safe_zone(painter: QPainter, screen: Screen) -> None:
    st, sr, sb, sl = screen.safe_margins
    if st == sr == sb == sl == 0:
        return
    painter.save()
    overlay = QColor(245, 158, 11, 34)
    painter.setPen(Qt.NoPen)
    if st > 0:
        painter.fillRect(QRectF(0, 0, screen.width, st), overlay)
    if sb > 0:
        painter.fillRect(QRectF(0, screen.height - sb, screen.width, sb), overlay)
    if sl > 0:
        painter.fillRect(QRectF(0, st, sl, screen.height - st - sb), overlay)
    if sr > 0:
        painter.fillRect(QRectF(screen.width - sr, st, sr, screen.height - st - sb), overlay)
    pen = QPen(QColor(245, 158, 11, 160), 1.0, Qt.DashLine)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(QRectF(sl, st, screen.width - sl - sr, screen.height - st - sb))
    painter.restore()


def _align_flags(align_str: str) -> Qt.Alignment:
    if align_str == "center":
        return Qt.AlignCenter
    if align_str == "right":
        return Qt.AlignVCenter | Qt.AlignRight
    return Qt.AlignVCenter | Qt.AlignLeft


def tab_header_rects(el: UIElement, rect: Rect) -> list[tuple[int, QRectF, str]]:
    """Compute clickable header tab rectangles for a tab_container."""
    tabs = list(el.props.get("tabs") or ["Tab 1", "Tab 2"])
    if not tabs:
        tabs = ["Tab 1"]
    header_h = min(TAB_HEADER_H, max(12.0, rect.h))
    tw = rect.w / len(tabs)
    out = []
    for i, name in enumerate(tabs):
        out.append((i, QRectF(rect.x + i * tw, rect.y, tw, header_h), str(name)))
    return out


def draw_element(
    painter: QPainter,
    el: UIElement,
    rect: Rect,
    is_violated: bool = False,
    ai_mode: bool = False,
    is_hovered: bool = False,
    source_dir: str = "",
) -> None:
    """Draw a single UI element with distinct visual silhouette per widget type."""
    spec = WIDGET_CATALOG.get(el.widget_type)
    accent = _color(el.accent_color())
    fill = _opt_color(el, "bg_color", _color(spec.fill_color if spec else "#1F2937"))
    text_col = _opt_color(el, "text_color", QColor("#F8FAFC"))
    has_bg_override = isinstance(el.props.get("bg_color"), str) and QColor(str(el.props.get("bg_color"))).isValid()
    qr = _qrect(rect)
    wtype = el.widget_type

    painter.save()
    if el.state == "disabled":
        painter.setOpacity(0.55)

    # Border color emphasizes violation or focus/hover, honoring optional border_color override
    base_border = _opt_color(el, "border_color", accent)
    border_color = QColor("#FF3B47") if is_violated else base_border
    border_w = 2.0 if (ai_mode or is_violated or el.state == "focused") else 1.4
    if is_hovered and not is_violated:
        border_color = border_color.lighter(125)
        border_w = 2.0

    font_size = max(7, int(el.props.get("font_size", 11)))
    font = QFont("Sans Serif", font_size)
    painter.setFont(font)
    text = str(el.props.get("text", ""))
    align = _align_flags(str(el.props.get("text_align", "left")))

    if wtype == "container":
        if not has_bg_override:
            fill.setAlpha(195 if not ai_mode else 210)
        painter.setBrush(fill)
        pen = QPen(border_color, border_w, Qt.SolidLine if ai_mode else Qt.DashLine)
        painter.setPen(pen)
        painter.drawRoundedRect(qr, 6, 6)
        if text and not ai_mode:
            lbl_font = QFont("Sans Serif", max(7, font_size - 1))
            painter.setFont(lbl_font)
            painter.setPen(_opt_color(el, "text_color", _color("#94A3B8")))
            painter.drawText(qr.adjusted(6, 2, -6, -2), Qt.AlignTop | Qt.AlignLeft, text)

    elif wtype == "tab_container":
        if not has_bg_override:
            fill.setAlpha(215)
        painter.setBrush(fill)
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 6, 6)

        active_tab = int(el.props.get("active_tab", 0))
        tabs = tab_header_rects(el, rect)
        if active_tab >= len(tabs):
            active_tab = 0
        tab_font = QFont("Sans Serif", max(7, font_size))
        tab_font.setBold(True)
        painter.setFont(tab_font)
        for idx, tr, tname in tabs:
            if idx == active_tab:
                painter.setBrush(_color(el.accent_color(), 210))
                painter.setPen(QPen(border_color, 1.2))
                painter.drawRoundedRect(tr.adjusted(0, 0, 0, 2), 4, 4)
                painter.setPen(text_col)
            else:
                painter.setBrush(QColor("#141720"))
                painter.setPen(QPen(_color("#3F4657"), 1.0))
                painter.drawRoundedRect(tr, 3, 3)
                painter.setPen(QColor("#A3AEC2"))
            painter.drawText(tr.adjusted(4, 0, -4, 0), Qt.AlignCenter, tname)
        header_h = min(TAB_HEADER_H, rect.h)
        painter.setPen(QPen(border_color, 1.2))
        painter.drawLine(QPointF(rect.x, rect.y + header_h), QPointF(rect.right, rect.y + header_h))

    elif wtype == "button":
        default_btn_fill = accent.darker(155) if el.state != "active" else accent.darker(115)
        btn_fill = _opt_color(el, "bg_color", default_btn_fill)
        painter.setBrush(btn_fill)
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 6, 6)
        # Subtle top bevel highlight
        painter.setPen(QPen(QColor(255, 255, 255, 45), 1.0))
        painter.drawLine(QPointF(rect.x + 5, rect.y + 1.5), QPointF(rect.right - 5, rect.y + 1.5))
        bf = QFont("Sans Serif", font_size)
        bf.setBold(True)
        painter.setFont(bf)
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(6, 2, -6, -2), _align_flags(str(el.props.get("text_align", "center"))), text or "Button")

    elif wtype == "textbox":
        painter.setBrush(_opt_color(el, "bg_color", QColor("#0F141A")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 4, 4)
        display_txt = text if text else str(el.props.get("placeholder", "Enter text..."))
        painter.setPen(_opt_color(el, "text_color", QColor("#F1F5F9")) if text else QColor("#64748B"))
        painter.drawText(qr.adjusted(8, 2, -8, -2), align, display_txt)

    elif wtype == "label":
        if has_bg_override:
            painter.setBrush(fill)
            painter.setPen(QPen(border_color, 1.0 if ai_mode else 0.8, Qt.DotLine if ai_mode else Qt.NoPen))
            painter.drawRect(qr)
        elif ai_mode:
            painter.setBrush(QColor(37, 40, 48, 130))
            painter.setPen(QPen(border_color, 1.2, Qt.DotLine))
            painter.drawRect(qr)
        else:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(148, 163, 184, 70), 1.0, Qt.DotLine))
            painter.drawRect(qr)
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(4, 1, -4, -1), align, text or "Label")

    elif wtype == "progressbar":
        val = max(0.0, min(100.0, float(el.props.get("value", 65))))
        painter.setBrush(_opt_color(el, "bg_color", QColor("#11161E")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 5, 5)
        inner_w = max(0.0, (rect.w - 4) * (val / 100.0))
        if inner_w > 1:
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(rect.x + 2, rect.y + 2, inner_w, max(2.0, rect.h - 4)), 3, 3)
        pct_text = f"{text} {int(val)}%" if text else f"{int(val)}%"
        painter.setPen(text_col)
        painter.drawText(qr, Qt.AlignCenter, pct_text.strip())

    elif wtype == "graphic":
        painter.setBrush(fill)
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 4, 4)
        pm = _load_graphic_pixmap(str(el.props.get("image_path", "")), source_dir)
        if pm is not None:
            inner = qr.adjusted(2, 2, -2, -2)
            xform = Qt.SmoothTransformation if el.props.get("smooth_scale") else Qt.FastTransformation
            scaled = pm.scaled(max(1, int(inner.width())), max(1, int(inner.height())), Qt.KeepAspectRatio, xform)
            ix = inner.x() + (inner.width() - scaled.width()) * 0.5
            iy = inner.y() + (inner.height() - scaled.height()) * 0.5
            painter.drawPixmap(QPointF(ix, iy), scaled)
            if text:
                cap_h = min(18.0, inner.height() * 0.35)
                cap_r = QRectF(inner.x(), inner.bottom() - cap_h, inner.width(), cap_h)
                painter.fillRect(cap_r, QColor(12, 15, 22, 185))
                painter.setPen(text_col)
                painter.drawText(cap_r, Qt.AlignCenter, text)
        else:
            # Diagonal placeholder cross
            cross_pen = QPen(base_border.lighter(115), 1.0, Qt.DashLine)
            painter.setPen(cross_pen)
            painter.drawLine(qr.topLeft(), qr.bottomRight())
            painter.drawLine(qr.topRight(), qr.bottomLeft())
            if text:
                painter.setBrush(QColor(20, 16, 28, 200))
                painter.setPen(Qt.NoPen)
                fm = QFontMetricsF(font)
                tw = min(rect.w - 8, fm.horizontalAdvance(text) + 12)
                th = fm.height() + 4
                pill = QRectF(rect.cx - tw * 0.5, rect.cy - th * 0.5, tw, th)
                painter.drawRoundedRect(pill, 3, 3)
                painter.setPen(_opt_color(el, "text_color", QColor("#F3E8FF")))
                painter.drawText(pill, Qt.AlignCenter, text)

    elif wtype == "dropdown":
        painter.setBrush(_opt_color(el, "bg_color", QColor("#111F21")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 4, 4)
        opts = el.props.get("options") or []
        label_txt = text or (str(opts[0]) if opts else "Select...")
        arrow_w = min(24.0, rect.w * 0.28)
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(8, 2, -arrow_w - 4, -2), align, label_txt)
        # Chevron
        painter.setPen(QPen(base_border, 1.0))
        painter.drawLine(QPointF(rect.right - arrow_w, rect.y + 4), QPointF(rect.right - arrow_w, rect.bottom - 4))
        cx = rect.right - arrow_w * 0.5
        cy = rect.cy
        painter.setBrush(base_border)
        painter.setPen(Qt.NoPen)
        tri = QPainterPath()
        tri.moveTo(cx - 4.5, cy - 2.5)
        tri.lineTo(cx + 4.5, cy - 2.5)
        tri.lineTo(cx, cy + 3.5)
        tri.closeSubpath()
        painter.drawPath(tri)

    elif wtype == "stepper":
        painter.setBrush(_opt_color(el, "bg_color", QColor("#122633")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 5, 5)
        arrow_w = min(26.0, max(16.0, rect.w * 0.16))
        left_r = QRectF(rect.x, rect.y, arrow_w, rect.h)
        right_r = QRectF(rect.right - arrow_w, rect.y, arrow_w, rect.h)
        mid_r = QRectF(rect.x + arrow_w + 2, rect.y + 1, max(10.0, rect.w - 2 * arrow_w - 4), rect.h - 2)
        sep_pen = QPen(base_border, 1.0)
        painter.setPen(sep_pen)
        painter.drawLine(QPointF(left_r.right(), rect.y + 3), QPointF(left_r.right(), rect.bottom - 3))
        painter.drawLine(QPointF(right_r.left(), rect.y + 3), QPointF(right_r.left(), rect.bottom - 3))
        bf = QFont("Sans Serif", font_size)
        bf.setBold(True)
        painter.setFont(bf)
        painter.setPen(base_border.lighter(120))
        painter.drawText(left_r, Qt.AlignCenter, "<")
        painter.drawText(right_r, Qt.AlignCenter, ">")
        opts = el.props.get("options") or []
        sidx = max(0, int(el.props.get("selected_index", 0)))
        cur_txt = str(opts[sidx % len(opts)]) if opts else (text or "Value")
        if text and not opts:
            cur_txt = text
        painter.setFont(font)
        painter.setPen(text_col)
        painter.drawText(mid_r, _align_flags(str(el.props.get("text_align", "center"))), cur_txt)

    elif wtype == "listbox":
        painter.setBrush(_opt_color(el, "bg_color", QColor("#112626")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 5, 5)
        items = list(el.props.get("items") or [])
        vis_rows = max(1, int(el.props.get("visible_rows", max(1, len(items) or 4))))
        sel_idx = int(el.props.get("selected_index", 0))
        show_sb = bool(el.props.get("show_scrollbar", True))
        sb_w = 8.0 if show_sb else 0.0
        inner_x = rect.x + 3
        inner_w = max(8.0, rect.w - 6 - sb_w)
        row_h = max(12.0, (rect.h - 6) / vis_rows)
        for ri in range(vis_rows):
            ry = rect.y + 3 + ri * row_h
            rr = QRectF(inner_x, ry, inner_w, row_h - 1)
            is_sel = (ri == sel_idx)
            if is_sel:
                sel_bg = QColor(accent)
                sel_bg.setAlpha(72)
                painter.setBrush(sel_bg)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(rr, 3, 3)
                painter.fillRect(QRectF(rr.x(), rr.y() + 1, 3.0, max(2.0, rr.height() - 2)), accent)
            elif ri % 2 == 1:
                painter.fillRect(rr, QColor(255, 255, 255, 10))
            if ri < len(items):
                painter.setPen(text_col if is_sel else text_col.darker(118))
                painter.drawText(rr.adjusted(7, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, str(items[ri]))
        if show_sb:
            sb_x = rect.right - sb_w - 1
            sb_track = QRectF(sb_x, rect.y + 4, sb_w - 2, max(6.0, rect.h - 8))
            painter.setBrush(QColor(0, 0, 0, 80))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(sb_track, 2.5, 2.5)
            total = max(vis_rows, len(items))
            thumb_h = max(10.0, sb_track.height() * (vis_rows / total))
            painter.setBrush(base_border)
            painter.drawRoundedRect(QRectF(sb_x, sb_track.y() + 1, sb_w - 2, thumb_h), 2.5, 2.5)

    elif wtype == "slot_grid":
        painter.setBrush(_opt_color(el, "bg_color", QColor("#1D1318")))
        painter.setPen(QPen(border_color, border_w))
        painter.drawRoundedRect(qr, 5, 5)
        cols = max(1, int(el.props.get("cols", 4)))
        rows = max(1, int(el.props.get("rows", 3)))
        gap = max(1.0, float(el.props.get("gap", 6)))
        sel_idx = int(el.props.get("selected_index", -1))
        labels = list(el.props.get("slot_labels") or [])
        pad = 6.0
        avail_w = max(8.0, rect.w - pad * 2 - gap * (cols - 1))
        avail_h = max(8.0, rect.h - pad * 2 - gap * (rows - 1))
        cw = avail_w / cols
        ch = avail_h / rows
        for r_i in range(rows):
            for c_i in range(cols):
                idx = r_i * cols + c_i
                cx = rect.x + pad + c_i * (cw + gap)
                cy = rect.y + pad + r_i * (ch + gap)
                cell = QRectF(cx, cy, cw, ch)
                is_sel = (idx == sel_idx)
                if is_sel:
                    cbg = QColor(accent)
                    cbg.setAlpha(64)
                    painter.setBrush(cbg)
                    painter.setPen(QPen(accent.lighter(120), 1.8))
                else:
                    painter.setBrush(QColor(255, 255, 255, 14))
                    painter.setPen(QPen(QColor(base_border.red(), base_border.green(), base_border.blue(), 130), 1.0))
                painter.drawRoundedRect(cell, 3, 3)
                if idx < len(labels) and labels[idx]:
                    painter.setPen(text_col)
                    painter.drawText(cell.adjusted(2, 1, -2, -1), Qt.AlignCenter, str(labels[idx]))

    elif wtype == "radio":
        if ai_mode or has_bg_override:
            painter.setBrush(fill if has_bg_override else QColor(45, 22, 35, 110))
            painter.setPen(QPen(border_color, 1.0, Qt.DotLine))
            painter.drawRect(qr)
        r = min(8.0, (rect.h - 6) * 0.5)
        circle = QRectF(rect.x + 5, rect.cy - r, r * 2, r * 2)
        painter.setBrush(QColor("#12151C"))
        painter.setPen(QPen(border_color, 1.8))
        painter.drawEllipse(circle)
        if el.props.get("checked", True):
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(circle.adjusted(4, 4, -4, -4))
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(r * 2 + 12, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, text or "Radio")

    elif wtype == "checkbox":
        if ai_mode or has_bg_override:
            painter.setBrush(fill if has_bg_override else QColor(16, 39, 46, 110))
            painter.setPen(QPen(border_color, 1.0, Qt.DotLine))
            painter.drawRect(qr)
        s = min(16.0, max(10.0, rect.h - 8))
        box = QRectF(rect.x + 5, rect.cy - s * 0.5, s, s)
        checked = bool(el.props.get("checked", True))
        painter.setBrush(accent if checked else QColor("#12151C"))
        painter.setPen(QPen(border_color, 1.6))
        painter.drawRoundedRect(box, 3, 3)
        if checked:
            painter.setPen(QPen(QColor("#FFFFFF"), 2.0))
            painter.drawLine(QPointF(box.x() + 3, box.center().y()), QPointF(box.center().x() - 1, box.bottom() - 3.5))
            painter.drawLine(QPointF(box.center().x() - 1, box.bottom() - 3.5), QPointF(box.right() - 2.5, box.y() + 3.5))
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(s + 12, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, text or "Check")

    elif wtype == "toggle":
        if ai_mode or has_bg_override:
            painter.setBrush(fill if has_bg_override else QColor(29, 43, 16, 110))
            painter.setPen(QPen(border_color, 1.0, Qt.DotLine))
            painter.drawRect(qr)
        checked = bool(el.props.get("checked", True))
        th = min(18.0, max(12.0, rect.h - 8))
        tw = th * 1.9
        track = QRectF(rect.x + 4, rect.cy - th * 0.5, tw, th)
        painter.setBrush(accent if checked else QColor("#334155"))
        painter.setPen(QPen(border_color, 1.2))
        painter.drawRoundedRect(track, th * 0.5, th * 0.5)
        knob_r = th - 4
        kx = track.right() - knob_r - 2 if checked else track.x() + 2
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(kx, track.y() + 2, knob_r, knob_r))
        painter.setPen(text_col)
        painter.drawText(qr.adjusted(tw + 12, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, text or "Toggle")

    elif wtype == "slider":
        if ai_mode or has_bg_override:
            painter.setBrush(fill if has_bg_override else QColor(44, 26, 16, 100))
            painter.setPen(QPen(border_color, 1.0, Qt.DotLine))
            painter.drawRect(qr)
        val = max(0.0, min(100.0, float(el.props.get("value", 50))))
        orient = str(el.props.get("orientation", "horizontal"))
        if orient == "vertical":
            track_w = 5.0
            track = QRectF(rect.cx - track_w * 0.5, rect.y + 8, track_w, max(6.0, rect.h - 16))
            painter.setBrush(QColor("#334155"))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(track, 2.5, 2.5)
            ky = track.bottom() - (val / 100.0) * track.height()
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(track.x(), ky, track_w, track.bottom() - ky), 2.5, 2.5)
            painter.setBrush(QColor("#FFFFFF"))
            painter.setPen(QPen(accent, 2.0))
            painter.drawEllipse(QPointF(rect.cx, ky), 7, 7)
        else:
            track_h = 5.0
            track = QRectF(rect.x + 8, rect.cy - track_h * 0.5, max(6.0, rect.w - 16), track_h)
            painter.setBrush(QColor("#334155"))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(track, 2.5, 2.5)
            kx = track.x() + (val / 100.0) * track.width()
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(track.x(), track.y(), kx - track.x(), track_h), 2.5, 2.5)
            painter.setBrush(QColor("#FFFFFF"))
            painter.setPen(QPen(accent, 2.0))
            painter.drawEllipse(QPointF(kx, rect.cy), 7, 7)

    elif wtype == "divider":
        orient = str(el.props.get("orientation", "horizontal"))
        painter.setPen(QPen(border_color, 2.0))
        if orient == "vertical":
            painter.drawLine(QPointF(rect.cx, rect.y + 2), QPointF(rect.cx, rect.bottom - 2))
        else:
            painter.drawLine(QPointF(rect.x + 2, rect.cy), QPointF(rect.right - 2, rect.cy))

    # Focused state outer ring
    if el.state == "focused":
        fpen = QPen(QColor("#FACC15"), 2.0, Qt.DashDotLine)
        painter.setPen(fpen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(qr.adjusted(-2, -2, 2, 2), 6, 6)

    painter.restore()


def _draw_ai_badge(painter: QPainter, el: UIElement, rect: Rect) -> None:
    """Draw crisp high-contrast [#ID TAG] / [#ID TAG name] badge for AI vision comprehension."""
    spec = WIDGET_CATALOG.get(el.widget_type)
    tag = spec.tag if spec else "EL"
    accent = _color(el.accent_color())
    if rect.w >= 175:
        label = f"#{el.num_id} {tag} {el.name}"
        if len(label) > 22:
            label = label[:20] + "…"
    else:
        label = f"#{el.num_id} {tag}"

    font = QFont("Sans Serif", 7)
    font.setBold(True)
    painter.save()
    painter.setFont(font)
    fm = QFontMetricsF(font)
    pw = fm.horizontalAdvance(label) + 8
    ph = fm.height() + 2

    bx = rect.x + 1
    by = rect.y - ph - 1 if rect.y - ph >= 2 else rect.y + 1
    if el.is_container:
        bx = rect.x + 3
        by = rect.y + 2 if el.widget_type != "tab_container" else max(2.0, rect.y - ph)
    pill = QRectF(bx, by, pw, ph)

    painter.setBrush(QColor(11, 14, 20, 232))
    painter.setPen(QPen(accent, 1.0))
    painter.drawRoundedRect(pill, 2.5, 2.5)
    painter.setPen(QColor("#F8FAFC"))
    painter.drawText(pill, Qt.AlignCenter, label)
    painter.restore()


def _draw_focus_arrows(painter: QPainter, screen: Screen, layout: LayoutResult) -> None:
    """Draw controller/D-pad focus navigation order arrows."""
    ordered = [
        el
        for el in screen.elements
        if el.focus_order is not None and el.focus_order > 0 and el.id in layout.visible_ids and el.id in layout.rects
    ]
    ordered.sort(key=lambda e: (e.focus_order, e.num_id))
    if not ordered:
        return

    painter.save()
    pen = QPen(QColor("#FACC15"), 1.6, Qt.DashLine)
    painter.setPen(pen)
    for i in range(len(ordered) - 1):
        r1 = layout.rects[ordered[i].id]
        r2 = layout.rects[ordered[i + 1].id]
        p1 = QPointF(r1.cx, r1.cy)
        p2 = QPointF(r2.cx, r2.cy)
        painter.drawLine(p1, p2)
        angle = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
        size = 8.0
        a1 = QPointF(p2.x() - size * math.cos(angle - 0.45), p2.y() - size * math.sin(angle - 0.45))
        a2 = QPointF(p2.x() - size * math.cos(angle + 0.45), p2.y() - size * math.sin(angle + 0.45))
        painter.setBrush(QColor("#FACC15"))
        painter.drawPolygon(p2, a1, a2)

    badge_font = QFont("Sans Serif", 8)
    badge_font.setBold(True)
    painter.setFont(badge_font)
    for el in ordered:
        r = layout.rects[el.id]
        c = QPointF(r.right - 8, r.top + 8)
        painter.setBrush(QColor("#FACC15"))
        painter.setPen(QPen(QColor("#111827"), 1.0))
        painter.drawEllipse(c, 8.5, 8.5)
        painter.setPen(QColor("#111827"))
        painter.drawText(QRectF(c.x() - 8.5, c.y() - 8.5, 17, 17), Qt.AlignCenter, str(el.focus_order))
    painter.restore()


def _draw_violation_markers(painter: QPainter, report: BufferReport) -> None:
    """Draw concise red gap measurement badges for buffer violations."""
    if not report.violations:
        return
    painter.save()
    font = QFont("Sans Serif", 7)
    font.setBold(True)
    painter.setFont(font)
    fm = QFontMetricsF(font)
    for v in report.violations[:20]:
        p1 = QPointF(v.p1[0], v.p1[1])
        p2 = QPointF(v.p2[0], v.p2[1])
        pen = QPen(QColor("#FF3B47"), 1.4, Qt.SolidLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(p1, p2)
        mx = (p1.x() + p2.x()) * 0.5
        my = (p1.y() + p2.y()) * 0.5
        txt = f"{v.distance:.0f}<{v.required:.0f}px"
        tw = fm.horizontalAdvance(txt) + 8
        th = fm.height() + 2
        pill = QRectF(mx - tw * 0.5, my - th * 0.5, tw, th)
        painter.setBrush(QColor("#B91C1C"))
        painter.setPen(QPen(QColor("#FCA5A5"), 0.8))
        painter.drawRoundedRect(pill, 3, 3)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(pill, Qt.AlignCenter, txt)
    painter.restore()


def handle_rects_for(rect: Rect, handle_size: float = 8.0) -> dict[str, QRectF]:
    hs = handle_size
    hh = hs * 0.5
    pts = {
        "nw": (rect.left, rect.top),
        "n": (rect.cx, rect.top),
        "ne": (rect.right, rect.top),
        "e": (rect.right, rect.cy),
        "se": (rect.right, rect.bottom),
        "s": (rect.cx, rect.bottom),
        "sw": (rect.left, rect.bottom),
        "w": (rect.left, rect.cy),
    }
    return {k: QRectF(px - hh, py - hh, hs, hs) for k, (px, py) in pts.items()}


def _draw_selection(painter: QPainter, rect: Rect, scale_factor: float) -> None:
    inv = 1.0 / max(0.1, scale_factor)
    pen = QPen(QColor("#60A5FA"), 1.6 * inv, Qt.SolidLine)
    painter.save()
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(_qrect(rect))
    hs = 8.0 * inv
    for hr in handle_rects_for(rect, hs).values():
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(QPen(QColor("#2563EB"), 1.3 * inv))
        painter.drawRect(hr)
    painter.restore()


def _draw_guides(painter: QPainter, guides: list[SnapGuide]) -> None:
    if not guides:
        return
    painter.save()
    for g in guides:
        color = QColor("#22D3EE") if g.kind == "buffer" else QColor("#F472B6")
        pen = QPen(color, 1.0, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        if g.orientation == "v":
            painter.drawLine(QPointF(g.pos, g.start - 16), QPointF(g.pos, g.end + 16))
        else:
            painter.drawLine(QPointF(g.start - 16, g.pos), QPointF(g.end + 16, g.pos))
    painter.restore()


def legend_bar_height(screen_width: int) -> int:
    return 76 if screen_width >= 580 else 96


def draw_legend_bar(
    painter: QPainter,
    screen: Screen,
    report: BufferReport,
    y_offset: float,
    bar_h: float,
) -> None:
    """Draw structured spec & widget color legend bar at bottom of annotated PNG exports."""
    painter.save()
    painter.fillRect(QRectF(0, y_offset, screen.width, bar_h), QColor("#0F1117"))
    painter.setPen(QPen(QColor("#334155"), 1.0))
    painter.drawLine(QPointF(0, y_offset), QPointF(screen.width, y_offset))

    g = math.gcd(screen.width, screen.height)
    ratio = f"{screen.width // g}:{screen.height // g}"
    status = "Spacing OK" if report.ok else f"{len(report.violations)} spacing violation(s)"
    header = (
        f"{screen.name} | {screen.width}×{screen.height} ({ratio}) | "
        f"Buf: {screen.global_buffer:.0f}px ({status}) | Mode: {screen.default_sizing_mode.upper()}"
    )
    hfont = QFont("Sans Serif", 8)
    hfont.setBold(True)
    painter.setFont(hfont)
    painter.setPen(QColor("#E2E8F0"))
    painter.drawText(QRectF(10, y_offset + 4, screen.width - 20, 20), Qt.AlignVCenter | Qt.AlignLeft, header)

    lfont = QFont("Sans Serif", 8)
    painter.setFont(lfont)
    fm = QFontMetricsF(lfont)
    cx = 10.0
    cy = y_offset + 30.0
    for wtype in WIDGET_ORDER:
        spec = WIDGET_CATALOG[wtype]
        item_w = 14 + fm.horizontalAdvance(spec.tag) + 12
        if cx + item_w > screen.width - 10:
            cx = 10.0
            cy += 18.0
        painter.setBrush(_color(spec.color))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(cx, cy + 2, 10, 10), 2, 2)
        painter.setPen(QColor("#CBD5E1"))
        painter.drawText(QRectF(cx + 14, cy, item_w - 14, 15), Qt.AlignVCenter | Qt.AlignLeft, spec.tag)
        cx += item_w
    painter.restore()


def _draw_single_stroke(painter: QPainter, stroke: MarkupStroke, color: QColor) -> None:
    if len(stroke.points) < 2:
        return
    pen = QPen(color, max(1.0, float(stroke.width)), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    if stroke.kind == "pen":
        path = QPainterPath()
        path.moveTo(stroke.points[0][0], stroke.points[0][1])
        for pt in stroke.points[1:]:
            path.lineTo(pt[0], pt[1])
        painter.drawPath(path)
    elif stroke.kind == "box":
        p1 = QPointF(stroke.points[0][0], stroke.points[0][1])
        p2 = QPointF(stroke.points[-1][0], stroke.points[-1][1])
        painter.drawRect(QRectF(p1, p2).normalized())
    else:
        p1 = QPointF(stroke.points[0][0], stroke.points[0][1])
        p2 = QPointF(stroke.points[-1][0], stroke.points[-1][1])
        painter.drawLine(p1, p2)
        if stroke.kind == "arrow":
            angle = math.atan2(p2.y() - p1.y(), p2.x() - p1.x())
            head = max(8.0, float(stroke.width) * 3.6)
            a1 = QPointF(p2.x() - head * math.cos(angle - 0.45), p2.y() - head * math.sin(angle - 0.45))
            a2 = QPointF(p2.x() - head * math.cos(angle + 0.45), p2.y() - head * math.sin(angle + 0.45))
            painter.setBrush(color)
            painter.drawPolygon(p2, a1, a2)


def draw_markup_layers(
    painter: QPainter,
    screen: Screen,
    show_ai_labels: bool = False,
    selected_markup_id: Optional[str] = None,
) -> None:
    """Draw all visible color-grouped markup annotation layers."""
    if not screen.markup_layers:
        return
    painter.save()
    for layer in screen.markup_layers:
        if not layer.visible or not layer.strokes:
            continue
        col = QColor(layer.color)
        for stroke in layer.strokes:
            _draw_single_stroke(painter, stroke, col)

        bbox = layer.bounding_box()
        if bbox is None:
            continue
        if selected_markup_id == layer.id:
            sel_pen = QPen(col.lighter(120), 1.2, Qt.DashLine)
            sel_pen.setCosmetic(True)
            painter.setPen(sel_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(bbox.x - 5, bbox.y - 5, bbox.w + 10, bbox.h + 10))
        if show_ai_labels:
            label = f"[MARKUP: {layer.name}]"
            lf = QFont("Sans Serif", 7)
            lf.setBold(True)
            painter.setFont(lf)
            fm = QFontMetricsF(lf)
            pw = fm.horizontalAdvance(label) + 8
            ph = fm.height() + 2
            bx = max(2.0, min(bbox.x, screen.width - pw - 2.0))
            by = bbox.y - ph - 3 if bbox.y - ph - 3 >= 2 else min(screen.height - ph - 2.0, bbox.bottom + 3)
            pill = QRectF(bx, by, pw, ph)
            painter.setBrush(QColor(11, 14, 20, 232))
            painter.setPen(QPen(col, 1.1))
            painter.drawRoundedRect(pill, 2.5, 2.5)
            painter.setPen(col.lighter(130))
            painter.drawText(pill, Qt.AlignCenter, label)
    painter.restore()


def render_screen(
    painter: QPainter,
    screen: Screen,
    layout: LayoutResult,
    report: BufferReport,
    opts: RenderOptions,
) -> None:
    """Render the full screen canvas (shared between interactive view and exporters)."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.TextAntialiasing, True)

    # Canvas background
    painter.fillRect(QRectF(0, 0, screen.width, screen.height), QColor("#14171E"))
    if opts.show_grid:
        _draw_grid(painter, screen)

    if opts.show_safe_zone:
        _draw_safe_zone(painter, screen)

    # 1. Buffer glow layer (drawn underneath widgets so widget labels stay crisp)
    if opts.show_buffer_glow and screen.buffer_enabled:
        for el in screen.elements:
            if el.id not in layout.visible_ids or el.id not in layout.rects:
                continue
            buf = screen.effective_buffer(el)
            if buf > 0:
                draw_buffer_glow(painter, layout.rects[el.id], buf, el.id in report.violated_ids)

    # 2. Elements in z-order (containers naturally precede children when ordered in tree)
    visible_els = [el for el in screen.elements if el.id in layout.visible_ids and el.id in layout.rects]
    for el in visible_els:
        draw_element(
            painter,
            el,
            layout.rects[el.id],
            is_violated=(el.id in report.violated_ids and opts.show_buffer_glow),
            ai_mode=opts.show_ai_annotations,
            is_hovered=(el.id == opts.hovered_id and not opts.is_export),
            source_dir=screen.source_dir,
        )

    # 3. AI Annotation badges
    if opts.show_ai_annotations:
        for el in visible_els:
            _draw_ai_badge(painter, el, layout.rects[el.id])

    # 4. Focus order arrows
    if opts.show_focus_order:
        _draw_focus_arrows(painter, screen, layout)

    # 5. Buffer violation callout lines
    if opts.show_buffer_glow and opts.show_violation_labels and report.violations:
        _draw_violation_markers(painter, report)

    # 5b. Markup annotation layers (pen / line / arrow)
    draw_markup_layers(
        painter,
        screen,
        show_ai_labels=opts.show_ai_annotations,
        selected_markup_id=(None if opts.is_export else opts.selected_markup_id),
    )
    if opts.draw_markup_preview is not None:
        pstroke, pcol = opts.draw_markup_preview
        painter.save()
        _draw_single_stroke(painter, pstroke, QColor(pcol))
        painter.restore()

    # 6. Snap guides
    if not opts.is_export and opts.guides:
        _draw_guides(painter, opts.guides)

    # 7. Selection handles
    if opts.show_selection and not opts.is_export:
        for eid in opts.selected_ids:
            if eid in layout.rects and eid in layout.visible_ids:
                _draw_selection(painter, layout.rects[eid], opts.scale_factor)

    # 8. Draw tool live preview rect
    if opts.draw_preview_rect is not None:
        pr = opts.draw_preview_rect.normalized()
        painter.setBrush(QColor(59, 130, 246, 48))
        pen = QPen(QColor("#60A5FA"), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawRect(_qrect(pr))
        if opts.draw_preview_label:
            lf = QFont("Sans Serif", 9)
            lf.setBold(True)
            painter.setFont(lf)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(QPointF(pr.x + 4, max(12.0, pr.y - 4)), opts.draw_preview_label)

    # Canvas border
    bpen = QPen(QColor("#475569"), 1.2)
    bpen.setCosmetic(True)
    painter.setPen(bpen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(QRectF(0, 0, screen.width, screen.height))

    painter.restore()
