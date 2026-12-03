# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""The four launcher screens (Home, Options, Configure Controls, Starting the game), drawn on transparent layers.

Each `draw_*` function returns a Frame: the layer, the clickable regions (Hit) and the order the Tab key follows.
The numbers come from reference/preview-v2.css and the handoff README; the CSS clamp() values use the window size as
the viewport (see layout.Metrics)."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

from .. import controls
from .draw import Rect, Surface, clamp, composite, fit, text_width, wrap
from .layout import Metrics
from .svgmini import render_svg

ORANGE = "#d76f1d"
ORANGE_DARK = "#a9480b"
FRAME = "#ffb151"
CYAN = "#d1fffa"
FOCUS = "#ffbb70"
LINE = "#ffffff59"
SETTINGS_PANEL = "#1a2425e6"
ASSETS = Path(__file__).resolve().parents[1] / "assets"

LEFT_KEYS = [("key_l2", "L2"), ("key_l1", "L1"), ("key_up", "Up"), ("key_left", "Left"), ("key_right", "Right"),
             ("key_down", "Down"), ("key_l3", "L3"), ("key_select", "Select")]
RIGHT_KEYS = [("key_r2", "R2"), ("key_r1", "R1"), ("key_triangle", "Triangle"), ("key_square", "Square"),
              ("key_circle", "Circle"), ("key_cross", "Cross (X)"), ("key_r3", "R3"), ("key_start", "Start")]
HINT = "Select a slot and press a key. Esc cancels. Outside capture, Backspace clears the focused alternate key."
LOG_PLACEHOLDER = "Startup messages appear here when you start Play Offline."


@dataclass
class Hit:
    id: str
    rect: Rect
    enabled: bool = True
    tip: str = ""


@dataclass
class UiView:
    """What the window knows that the state does not: pointer, focus, scroll and the smoothed progress."""
    hover: Optional[str] = None
    focus: Optional[str] = None
    pointer: Tuple[int, int] = (0, 0)
    scroll: float = 0.0
    show_logs: bool = False
    progress_shown: float = 0.0
    elapsed: float = 0.0


@dataclass
class Frame:
    layer: Surface
    hits: List[Hit] = field(default_factory=list)
    order: List[str] = field(default_factory=list)       # Tab order
    order_tail: List[str] = field(default_factory=list)  # the footer buttons, appended to the order of the content
    viewport: Optional[Rect] = None                       # scrolling area, when the screen has one
    content_height: float = 0.0
    content_hits: Dict[str, Rect] = field(default_factory=dict)  # hit rects in content coordinates (scrolling area)
    scroll: float = 0.0
    max_scroll: float = 0.0


# ---------------------------------------------------------------------------------------------------------------
# shared pieces

def _inset(rect: Rect, d: float) -> Rect:
    return rect[0] - d, rect[1] - d, rect[2] + d, rect[3] + d


def _ring(s: Surface, rect: Rect, radii) -> None:
    r = tuple(x + 2 for x in radii) if isinstance(radii, tuple) else radii + 2
    s.shape(_inset(rect, 2), r, None, FOCUS, 2)


def banner(s: Surface, m: Metrics, text: str, width: float, size: float) -> None:
    """The upper-left capsule: white rim with a 5 px orange outline around an orange pill."""
    fx, fy, fw, fh = m.field
    x0, y0, h = fx - 0.0415 * fw, fy - 0.054 * fh, 0.155 * fh
    s.shape((x0, y0, x0 + width, y0 + h), 99, "#ffffff", FRAME, 5)
    px, py = 5 + 0.04 * fw, 5 + 4
    pill = (x0 + px, y0 + py, x0 + width - px, y0 + h - py)
    s.shape(pill, 99, ORANGE)
    avail = pill[2] - pill[0] - 24
    while text_width(text, "black", size) > avail and size > 10:
        size -= 1
    s.text((pill[0] + pill[2]) / 2, (pill[1] + pill[3]) / 2, text, "black", size, "#ffffff", "c")


def _fit_size(text: str, kind: str, size: float, width: float) -> float:
    while text_width(text, kind, size) > width and size > 9:
        size -= 1
    return size


def _checkbox(s: Surface, rect: Rect, checked: bool, color: str, border: str, enabled: bool = True) -> None:
    s.shape(rect, 2, color if checked else "#ffffff", border, 1, 1.0 if enabled else 0.55)
    if checked:
        s.tick(_inset(rect, -1), "#ffffff", 2)


def _chip(s: Surface, x: float, cy: float, label: str = "Coming soon") -> float:
    """The small 'Coming soon' badge; returns its width."""
    w = text_width(label, "black", 12) + 14 + 2
    s.shape((x, cy - 10.5, x + w, cy + 10.5), 99, "#492e1e", FRAME, 1)
    s.text(x + w / 2, cy, label, "black", 12, "#ffffff", "c")
    return w


def _label(s: Surface, x: float, cy: float, text: str, size: float, align: str = "l", heading: bool = False) -> float:
    """An outlined orange label (Arial Black, uppercase, white stroke painted behind the fill)."""
    return s.text(x, cy, text.upper(), "black", size, ORANGE, align, stroke=2.2 if heading else 1.55)


def _quiet_button(s: Surface, hits: List[Hit], ui: UiView, id: str, rect: Rect, label: str, enabled: bool = True) -> None:
    hovered = ui.hover == id and enabled
    s.shape(rect, 99, "#345253" if hovered else SETTINGS_PANEL, "#ffffff99", 1)
    s.text((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2, label, "black", 14, CYAN, "c")
    if ui.focus == id:
        _ring(s, rect, 99)
    hits.append(Hit(id, rect, enabled))


def _quiet_width(label: str, minimum: float = 0) -> float:
    return max(minimum, text_width(label, "black", 14) + 28 + 2)


# ---------------------------------------------------------------------------------------------------------------
# Home

def draw_home(m: Metrics, state, ui: UiView) -> Frame:
    s = Surface((m.width, m.height))
    frame = Frame(s)
    fx, fy, fw, fh = m.field
    bottom = fy + fh - 0.051 * fh
    h, gap = m.action_height, clamp(4, 0.7 * m.vh, 8)
    gw = 0.675 * fw
    col1 = gw * 1.94 / 2.94
    row3 = bottom - h
    row2 = row3 - gap - h
    row1 = row2 - gap - h
    size = m.action_text

    def action(id, rect, radii, label, bg, hover, enabled=True, tip="", align="l"):
        w = rect[2] - rect[0]
        hovered = ui.hover == id and enabled
        s.shape(rect, radii, hover if hovered else bg, "#0b0b0a", 3)
        fs = _fit_size(label, "black", size, w * (0.86 if align == "l" else 0.9) - 6)
        cy = (rect[1] + rect[3]) / 2
        if align == "l":
            s.text(rect[0] + 0.08 * w, cy, label, "black", fs, "#ffffff")
        else:
            s.text(rect[2] - 0.03 * gw, cy, label, "black", fs, "#ffffff", "r")
        if ui.focus == id and enabled:
            _ring(s, rect, tuple(radii) if isinstance(radii, (tuple, list)) else radii)
        frame.hits.append(Hit(id, rect, enabled, tip))

    right_round = (0, 99, 99, 0)
    action("online", (fx + 9, row1 + 7, fx + gw, row1 + 7 + h), 99, "ONLINE", "#111111bc", "#111111bc", False, "Coming soon", "r")
    ready = state.layout is not None
    off = "" if ready else "Runner not found"
    action("options", (fx, row3, fx + col1, row3 + h), right_round, "OPTIONS", "#121212d9", "#302b29", ready, off)
    action("color_edit", (fx, row2, fx + col1, row2 + h), right_round, "COLOR EDIT+", "#111111bc", "#111111bc", False, "Coming soon")
    action("play", (fx, row1, fx + col1, row1 + h), right_round, "PLAY OFFLINE", ORANGE, ORANGE_DARK, ready, off)

    # ISO and music rows, lower right
    ts = m.small_text
    right = fx + fw - clamp(10, 1.8 * m.vw, 24)
    labels = [state.iso_text, "LAUNCHER MUSIC"]
    widest = max(text_width(t, "black", ts) for t in labels) + 16 + 8
    x0 = right - widest
    rows = [("iso", state.iso_text, bottom - 24 - 6 - 24), ("music", "LAUNCHER MUSIC", bottom - 24)]
    for id, text, top in rows:
        cy = top + 12
        mark = (x0, cy - 8, x0 + 16, cy + 8)
        if id == "iso":
            if state.iso_checked:
                s.shape(mark, 2, "#245637", "#245637", 1)
                s.tick(_inset(mark, -2), "#ffffff", 2)
            else:
                s.shape(mark, 2, "#ffffff", "#49464b", 1)
        else:
            s.shape(mark, 2, "#245637" if state.music.enabled else "#ffffff", "#245637" if state.music.enabled else "#49464b", 1)
            if state.music.enabled:
                s.tick(_inset(mark, -2), "#ffffff", 2)
        tw = s.text(x0 + 24, cy, text, "black", ts, "#18171a", halo=True)
        if ui.hover == id and id == "iso":
            s.fill((x0 + 24, cy + ts * 0.62, x0 + 24 + tw, cy + ts * 0.62 + 1), "#18171a")
        rect = (x0, top, x0 + 24 + tw, top + 24)
        if ui.focus == id:
            s.shape(_inset(rect, 3), 2, None, "#32223d", 2)
        frame.hits.append(Hit(id, rect))

    if not ready:  # the runner (ps2EntryRunner.exe and game.ini) was not found: say why, like the old launcher did
        top = fy + 0.101 * fh + 28
        width = 0.55 * fw
        lines = wrap(state.locate_error or "The game runner could not be found.", "segoe-bold", 14, width - 40)[:8]
        height = 58 + 20 * len(lines)
        s.shape((fx + 24, top, fx + 24 + width, top + height), 12, "#151515ed", FRAME, 1)
        s.text(fx + 44, top + 24, "THE GAME CANNOT START RIGHT NOW", "black", 16, "#ffffff")
        for i, line in enumerate(lines):
            s.text(fx + 44, top + 54 + 20 * i, line, "segoe-bold", 14, "#f3e8dc")

    if ready and state.status_is_error and state.status:  # a refused Play (for example game.ini could not be saved)
        lines = wrap(state.status, "segoe-bold", 14, 0.55 * fw - 40)[:3]
        top = fy + 0.101 * fh + 28
        s.shape((fx + 24, top, fx + 24 + 0.55 * fw, top + 20 + 20 * len(lines)), 12, "#151515ed", FRAME, 1)
        for i, line in enumerate(lines):
            s.text(fx + 44, top + 24 + 20 * i, line, "segoe-bold", 14, "#ffb3a6")

    banner(s, m, "PS2 KOF XI RECOMP", 0.8 * fw, m.banner_text)
    frame.order = ["play", "options", "iso", "music"]
    return frame


# ---------------------------------------------------------------------------------------------------------------
# Options and Configure Controls

def _footer(m: Metrics, s: Surface, state, ui: UiView, frame: Frame, controls_view: bool) -> None:
    fx, fy, fw, fh = m.field
    top = fy + fh - 63
    s.fill((fx, top, fx + fw, fy + fh), "#17141485")
    s.fill((fx, top, fx + fw, top + 1), LINE)
    cy = top + 63 / 2
    # buttons, right to left: Back/Exit flush right, Save, Restore defaults
    bh = m.back_height
    bw = max(clamp(100, 18 * m.vw, 220), text_width("EXIT", "black", clamp(21, 3.1 * m.vw, 38)) + 20)
    back_rect = (fx + fw - bw, cy - bh / 2, fx + fw, cy + bh / 2)
    back_id = "back" if controls_view else "exit"
    hovered = ui.hover == back_id
    s.shape(back_rect, (99, 0, 0, 99), ORANGE if hovered else "#242223ed", "#0b0b0a", 3)
    s.text((back_rect[0] + back_rect[2]) / 2, cy, "BACK" if controls_view else "EXIT", "black", clamp(21, 3.1 * m.vw, 38), "#ffffff", "c")
    if ui.focus == back_id:
        _ring(s, back_rect, (99, 0, 0, 99))
    frame.hits.append(Hit(back_id, back_rect))
    x = back_rect[0] - 12
    save_w = _quiet_width("Save", 88)
    _quiet_button(s, frame.hits, ui, "save", (x - save_w, cy - 18, x, cy + 18), "Save")
    x -= save_w + 12
    order = ["save", back_id]
    if controls_view:
        rw = _quiet_width("Restore defaults")
        _quiet_button(s, frame.hits, ui, "restore", (x - rw, cy - 18, x, cy + 18), "Restore defaults")
        x -= rw + 12
        order = ["restore", "save", back_id]
    # status text on the left, wrapped to what is left
    text = state.status
    if text:
        lines = wrap(text, "bold" if state.status_is_error else "segoe-bold", 14, x - (fx + 0.04 * fw) - 8)[:2]
        color = "#ffb3a6" if state.status_is_error else "#ffffff"
        ly = cy - (len(lines) - 1) * 10
        for line in lines:
            s.text(fx + 0.04 * fw, ly, line, "segoe-bold", 14, color)
            ly += 20
    frame.order_tail = order


def _logs(m: Metrics, s: Surface, state, ui: UiView) -> float:
    """The game log pane docked above the footer. Returns its top edge."""
    fx, fy, fw, fh = m.field
    height = 101
    bottom = fy + fh - 63 - 10
    top = bottom - height
    s.shape((fx + 20, top, fx + fw - 20, bottom), 8, "#273519")
    s.text(fx + 35, top + 17, "Game logs", "bold", 14, "#edf3c8")
    s.text(fx + fw - 35, top + 17, "Live" if state.boot is not None else ("Last start" if state.last_logs else "Waiting"),
           "arial", 12, "#d0dda4", "r")
    lines = list(state.boot.log_lines if state.boot is not None else state.last_logs)[-4:]
    if not lines:
        lines = [LOG_PLACEHOLDER]
    y = top + 42
    for line in lines:
        s.text(fx + 35, y, fit(line, "mono", 12, fw - 90), "mono", 12, "#edf3c8")
        y += 16
    return top


def _scroll_area(m: Metrics, s: Surface, ui: UiView, frame: Frame, content: Surface, content_h: float,
                 viewport: Rect, content_x: float) -> None:
    x0, y0, x1, y1 = viewport
    view_h = y1 - y0
    frame.viewport = viewport
    frame.content_height = content_h
    frame.max_scroll = max(0.0, content_h - view_h)
    frame.scroll = clamp(0, ui.scroll, frame.max_scroll)
    sc = round(frame.scroll)
    crop = content.img.crop((0, sc, content.img.width, sc + round(view_h)))
    composite(s.img, crop, round(content_x), round(y0))
    if frame.max_scroll > 0:  # the scrollbar: #242020 track, #ffb151 thumb
        s.fill((x1 - 12, y0, x1, y1), "#242020")
        thumb_h = max(30.0, view_h * view_h / content_h)
        thumb_y = y0 + (view_h - thumb_h) * (frame.scroll / frame.max_scroll)
        s.shape((x1 - 10, thumb_y + 1, x1 - 2, thumb_y + thumb_h - 1), 4, FRAME)


def _finish_scroll_hits(frame: Frame, ui: UiView) -> None:
    """Move the hits of the scrolling content into window coordinates and drop those scrolled out of view."""
    if frame.viewport is None:
        return
    x0, y0, x1, y1 = frame.viewport
    for hit in frame.hits:
        r = frame.content_hits.get(hit.id)
        if r is None:
            continue
        top, bottom = y0 + r[1] - frame.scroll, y0 + r[3] - frame.scroll
        visible = bottom > y0 and top < y1
        hit.rect = (x0 + r[0], max(top, y0), x0 + r[2], min(bottom, y1)) if visible else (0, 0, 0, 0)
        if not visible:
            hit.enabled = False


def _settings_shell(m: Metrics, state, ui: UiView, title: str, banner_w: float, controls_view: bool):
    """Banner, footer and the scroll viewport that both settings screens share."""
    s = Surface((m.width, m.height))
    frame = Frame(s)
    fx, fy, fw, fh = m.field
    _footer(m, s, state, ui, frame, controls_view)
    bottom = fy + fh - 63
    if ui.show_logs:
        bottom = _logs(m, s, state, ui) - 6
    pad = clamp(15, 0.04 * fw, 44)
    viewport = (fx, fy + m.header_height, fx + fw, bottom)
    return s, frame, viewport, pad


def draw_options(m: Metrics, state, ui: UiView) -> Frame:
    fx, fy, fw, fh = m.field
    s, frame, viewport, pad = _settings_shell(m, state, ui, "OPTIONS", min(0.65 * fw, 670), False)
    footer_hits = list(frame.hits)
    content = None
    for reserve in (0.0, 12.0):
        frame.hits = list(footer_hits)
        frame.content_hits = {}
        cw = fw - 2 * pad - reserve
        content, height = _options_content(m, state, ui, frame, cw, pad)
        if height <= viewport[3] - viewport[1] or reserve:
            break
    _scroll_area(m, s, ui, frame, content, height, viewport, fx)
    _finish_scroll_hits(frame, ui)
    banner(s, m, "OPTIONS", min(0.65 * fw, 670), m.title_text)
    frame.order = ["controls_open", "show_logs"] + frame.order_tail
    return frame


def _options_content(m: Metrics, state, ui: UiView, frame: Frame, cw: float, pad: float):
    c = Surface((round(cw + 2 * pad), 1500))
    gap = clamp(14, 3.7 * m.vw, 48)
    colw = (cw - gap) / 2
    lx, rx = pad, pad + colw + gap
    h2 = m.heading_text
    lh = h2 * 1.15

    # -- left: video
    y = 0.0
    _label(c, lx, y + lh / 2, "Video", h2, heading=True)
    y += lh + 7 + 4 + 4
    _label(c, lx, y + 11, "Widescreen presentation", 16)
    _chip(c, lx + text_width("WIDESCREEN PRESENTATION", "black", 16) + 6 + 4, y + 11)
    y += 22 + 8
    tiles = [("Soft gradient", "Planned default", "gradient", True), ("Black bars", "", "bars", False),
             ("Gallery art", "Uses art from your own disc", "gallery", False),
             ("Stretch to 16:9", "Distorts the original image", "stretch", False)]
    tw = (colw - 8) / 2
    for row in range(2):
        heights = []
        for name, note, kind, _ in tiles[row * 2:row * 2 + 2]:
            n = len(wrap(note, "segoe-bold", 14, tw - 6 - 48 - 10 - 6 - 19)) if note else 0
            heights.append(max(55, 12 + 20 + n * 19.6))
        th = max(heights)
        for col in range(2):
            name, note, kind, checked = tiles[row * 2 + col]
            x = lx + col * (tw + 8)
            c.shape((x, y, x + tw, y + th), 7, "#253c37" if checked else SETTINGS_PANEL, FRAME if checked else "#ffffff99", 1, 0.8)
            _screen_icon(c, (x + 6, y + th / 2 - 15), kind)
            tx = x + 6 + 48 + 10
            ty = y + th / 2 - (10 + (len(wrap(note, "segoe-bold", 14, tw - 89)) * 9.8 if note else 0))
            c.ellipse((tx, ty - 6, tx + 13, ty + 7), "#ffffff" if not checked else FRAME, "#ffffff99", 1)
            c.text(tx + 19, ty, name, "bold", 15, CYAN)
            for i, line in enumerate(wrap(note, "segoe-bold", 14, tw - 89) if note else []):
                c.text(tx + 19, ty + 22 + i * 19.6, line, "segoe-bold", 14, "#ffffff")
        y += th + 8
    y += 8 + 8
    ly = y
    ly = _select_row(c, lx, ly, colw, "Resolution", "1920 × 1080")
    ly = _select_row(c, lx, ly, colw, "Window mode", "Windowed")

    # -- right: controls and game
    y = 0.0
    _label(c, rx, y + lh / 2, "Controls", h2, heading=True)
    y += lh + 7
    c.fill((rx, y, rx + colw, y + 1), LINE)
    cy = y + 24
    _label(c, rx, cy, "Keyboard · Player 1", 16)
    bw = _quiet_width("Configure controls")
    rect = (rx + colw - bw, cy - 18, rx + colw, cy + 18)
    _content_button(c, frame, ui, "controls_open", rect, "Configure controls", pad)
    y += 48
    y += 17
    _label(c, rx, y + lh / 2, "Game", h2, heading=True)
    y += lh + 7
    for title, note, checked in (("Skip memory card prompt", "Skips only when the game can load a save.", True),
                                 ("Unlock all characters", "Makes the full roster available.", False)):
        c.fill((rx, y, rx + colw, y + 1), LINE)
        _label(c, rx, y + 22, title, 16)
        c.text(rx, y + 44, note, "segoe-bold", 14, "#ffffff")
        right = rx + colw
        chip_w = text_width("Coming soon", "black", 12) + 16
        _chip(c, right - chip_w, y + 31.5)
        _checkbox(c, (right - chip_w - 12 - 16, y + 23.5, right - chip_w - 12, y + 39.5), checked, "#ffb151", "#ffffff99", False)
        y += 63
    c.fill((rx, y, rx + colw, y + 1), LINE)
    _label(c, rx, y + 24, "Show game logs", 16)
    box = (rx + colw - 16, y + 16, rx + colw, y + 32)
    _checkbox(c, box, ui.show_logs, "#ffb151", "#ffffff99")
    if ui.focus == "show_logs":
        c.shape(_inset(box, 3), 3, None, FOCUS, 2)
    frame.hits.append(Hit("show_logs", box))
    frame.content_hits["show_logs"] = (rx, y + 4, rx + colw, y + 44)
    frame.hits[-1].rect = frame.content_hits["show_logs"]
    y += 48
    return c, max(y, ly) + 14


def _content_button(c: Surface, frame: Frame, ui: UiView, id: str, rect: Rect, label: str, pad: float) -> None:
    _quiet_button(c, frame.hits, ui, id, rect, label)
    frame.content_hits[id] = rect


def _select_row(c: Surface, x: float, y: float, w: float, label: str, value: str) -> float:
    c.fill((x, y, x + w, y + 1), LINE)
    cy = y + 24
    _label(c, x, cy, label, 16)
    chip_w = text_width("Coming soon", "black", 12) + 16
    _chip(c, x + w - chip_w, cy)
    sw = max(95.0, text_width(value, "bold", 15) + 14 + 24)
    sx = x + w - chip_w - 12 - sw
    c.shape((sx, cy - 15, sx + sw, cy + 15), 6, SETTINGS_PANEL, "#ffffff99", 1, 0.55)
    c.text(sx + 8, cy, value, "bold", 15, CYAN, opacity=0.6)
    c.polygon([(sx + sw - 16, cy - 2), (sx + sw - 8, cy - 2), (sx + sw - 12, cy + 3)], "#d1fffa99")
    return y + 48


def _screen_icon(c: Surface, origin, kind: str) -> None:
    x, y = origin
    c.shape((x, y, x + 48, y + 30), 3, "#202611", "#667347", 1)
    if kind == "gradient":
        for i in range(46):  # side gradient #7ca544 -> #d9e59a -> #7ca544
            f = abs(i / 45 * 2 - 1)
            col = "#%02x%02x%02x" % (round(0xd9 + (0x7c - 0xd9) * f), round(0xe5 + (0xa5 - 0xe5) * f), round(0x9a + (0x44 - 0x9a) * f))
            c.fill((x + 1 + i, y + 1, x + 2 + i, y + 29), col)
        c.fill((x + 7, y + 1, x + 41, y + 29), "#aab874")
    elif kind == "gallery":
        for i in range(46):
            col = ("#b85e3c", "#dfb878", "#71975a")[((i + 2) // 4) % 3]
            c.fill((x + 1 + i, y + 1, x + 2 + i, y + 29), col)
        c.fill((x + 7, y + 1, x + 41, y + 29), "#aab874")
    elif kind == "stretch":
        c.fill((x + 1, y + 1, x + 47, y + 29), "#aab874")
    else:
        c.fill((x + 7, y + 1, x + 41, y + 29), "#aab874")


_diagram_cache: Dict[Tuple[int, int], Image.Image] = {}


def _diagram(width: int) -> Image.Image:
    height = round(width * 300 / 480)
    key = (width, height)
    if key not in _diagram_cache:
        _diagram_cache.clear()
        _diagram_cache[key] = render_svg(ASSETS / "controller-layout.svg", width, height)
    return _diagram_cache[key]


def draw_controls(m: Metrics, state, ui: UiView) -> Frame:
    fx, fy, fw, fh = m.field
    banner_w = min(0.78 * fw, 790)
    s, frame, viewport, pad = _settings_shell(m, state, ui, "CONFIGURE CONTROLS", banner_w, True)
    footer_hits = list(frame.hits)
    content = None
    for reserve in (0.0, 12.0):
        frame.hits = list(footer_hits)
        frame.content_hits = {}
        cw = fw - 2 * pad - reserve
        content, height, slot_ids = _controls_content(m, state, ui, frame, cw, pad)
        if height <= viewport[3] - viewport[1] or reserve:
            break
    _scroll_area(m, s, ui, frame, content, height, viewport, fx)
    _finish_scroll_hits(frame, ui)
    banner(s, m, "CONFIGURE CONTROLS", banner_w, min(m.title_text, 52))
    frame.order = slot_ids + frame.order_tail
    return frame


def _controls_content(m: Metrics, state, ui: UiView, frame: Frame, cw: float, pad: float):
    c = Surface((round(cw + 2 * pad), 1000))
    x = pad
    y = 0.0
    # strip: current device and the unavailable one
    cur_w = text_width("Keyboard · Player 1", "bold", 15) + 22
    c.shape((x, y, x + cur_w, y + 31), 99, "#1c5250")
    c.text(x + cur_w / 2, y + 15.5, "Keyboard · Player 1", "bold", 15, "#ffffff", "c")
    jx = x + cur_w + 8
    jw = text_width("Joystick", "bold", 15) + 8 + text_width("Coming soon", "black", 12) + 14 + 22
    c.shape((jx, y, jx + jw, y + 31), 99, SETTINGS_PANEL, "#ffffff99", 1, 0.7)
    c.text(jx + 10, y + 15.5, "Joystick", "bold", 15, CYAN, opacity=0.7)
    _chip(c, jx + 10 + text_width("Joystick", "bold", 15) + 8, y + 15.5)
    y += 31 + 8
    for line in wrap(HINT, "segoe-bold", 14, cw):
        c.text(x, y + 10, line, "segoe-bold", 14, "#ffffff")
        y += 19.6
    y += 5 + 16
    # three columns: left keys, controller diagram, right keys
    inner = cw - 36
    side = max(220.0, inner / 3.45)
    mid = max(230.0, inner - 2 * side)
    lx, dx, rx = x, x + side + 18, x + side + 18 + mid + 18
    head_h, row_h = 28.0, 39.0
    block_h = head_h + 8 * row_h
    diagram = _diagram(max(100, round(mid)))
    c.paste(diagram, dx, y + (block_h - diagram.height) / 2)
    slot_ids: List[str] = []
    for gx, keys in ((lx, LEFT_KEYS), (rx, RIGHT_KEYS)):
        c.fill((gx, y, gx + side, y + 1), "#ffffff75")
        total = side - 10
        w0, w1 = total / 2.8, total * 0.9 / 2.8
        for i, title in enumerate(("Action", "Keyboard 1", "Keyboard 2")):
            if i == 0:
                c.text(gx, y + 14, title, "black", 12, "#d6fdf7")
            else:
                cx = gx + w0 + 5 + (i - 1) * (w1 + 5) + w1 / 2
                c.text(cx, y + 14, title, "black", 12, "#d6fdf7", "c")
        ry = y + head_h
        for key, name in keys:
            codes = state.bindings.get(key, [])
            cy = ry + row_h / 2
            _label(c, gx, cy, name, 15)
            for slot in (0, 1):
                kx = gx + w0 + 5 + slot * (w1 + 5)
                rect = (kx, cy - 15, kx + w1, cy + 15)
                id = f"key:{key}:{slot}"
                capturing = state.capture == (key, slot)
                hovered = ui.hover == id
                if capturing:
                    c.shape(rect, 99, FRAME, "#ffffff", 1)
                    c.text((rect[0] + rect[2]) / 2, cy, "Press a key…", "black", 14, "#171311", "c")
                else:
                    c.shape(rect, 99, "#345253" if hovered else SETTINGS_PANEL, "#ffffff99", 1)
                    label = controls.key_name(codes[slot]) if slot < len(codes) else None
                    c.text((rect[0] + rect[2]) / 2, cy, fit(label or "—", "black", 14, w1 - 14), "black", 14, CYAN, "c")
                if ui.focus == id:
                    c.shape(_inset(rect, 2), 99, None, FOCUS, 2)
                frame.hits.append(Hit(id, rect))
                frame.content_hits[id] = rect
                slot_ids.append(id)
            c.fill((gx, ry + row_h - 1, gx + side, ry + row_h), LINE)
            ry += row_h
    y += block_h
    # the left and right groups are listed in DOM order: all left keys, then all right keys
    return c, y + 14, sorted(slot_ids, key=lambda i: (i.split(":")[1] not in dict(LEFT_KEYS), 0))


# ---------------------------------------------------------------------------------------------------------------
# Starting the game

def draw_boot(m: Metrics, state, ui: UiView) -> Frame:
    from ..boot import STAGES  # local import: the screens stay importable without the runner code
    s = Surface((m.width, m.height))
    frame = Frame(s)
    fx, fy, fw, fh = m.field
    session = state.boot
    progress = session.progress if session is not None else None
    running = session is not None and session.state == "running"
    failed = bool(state.boot_failure)
    elapsed = int(session.elapsed) if session is not None else 0

    # elapsed clock, upper right
    clock = "%02d:%02d" % (elapsed // 60, elapsed % 60)
    cw_ = text_width(clock, "black", 14) + 22
    rx = fx + fw - 0.024 * fw
    top = fy + 16
    s.shape((rx - cw_, top, rx, top + 28), 99, "#121212d9", FRAME, 1)
    s.text(rx - cw_ / 2, top + 14, clock, "black", 14, "#ffffff", "c")

    # progress panel, lower centre
    pw = min(fw - 2 * 0.024 * fw, 760)
    px = fx + (fw - pw) / 2
    ph = 164
    py = fy + fh - 0.024 * fw - ph
    s.shape((px, py, px + pw, py + ph), 12, "#151515ed", FRAME, 1)
    ix, iw = px + 23, pw - 46
    head = "STARTING THE GAME" if running else ("COULD NOT START THE GAME" if failed else "GAME STARTED")
    hs = clamp(16, 2.5 * m.vw, 30)
    s.text(ix, py + 19 + 18, head, "black", hs, "#ffffff")
    button_id = "boot_button"
    label = "CANCEL" if running else "BACK"
    bw = text_width(label, "bold", 14) + 30
    brect = (ix + iw - bw, py + 19, ix + iw, py + 19 + 36)
    hovered = ui.hover == button_id
    s.shape(brect, 99, "#443125" if hovered else "#262323", FRAME, 1)
    s.text((brect[0] + brect[2]) / 2, py + 19 + 18, label, "bold", 14, "#ffffff", "c")
    if ui.focus == button_id:
        _ring(s, brect, 99)
    frame.hits.append(Hit(button_id, brect))
    frame.order = [button_id]
    cy = py + 19 + 36 + 14 + 8.5
    caption = state.boot_failure if failed else (progress.label if progress else "Preparing to start")
    percent = ui.progress_shown
    s.text(ix, cy, fit(caption, "bold", 14, iw - 60), "bold", 14, "#ffb3a6" if failed else "#ffffff")
    s.text(ix + iw, cy, "%d%%" % round(percent), "bold", 14, "#ffffff", "r")
    ty = cy + 8.5 + 5
    track = (ix, ty, ix + iw, ty + 19)
    s.shape(track, 99, "#3c3530", "#936a46", 1)
    fill_w = (iw - 2) * clamp(0, percent, 100) / 100
    if fill_w >= 2:
        s.stripes((ix + 1, ty + 1, ix + 1 + fill_w, ty + 18), 8.5, "#ffad4f", "#f4962e")
    # stages
    weights = [1, 1.25, 0.95, 0.88]
    unit = (iw - 3 * 7) / sum(weights)
    sx = ix
    sy = ty + 19 + 17 + 8
    current = progress.stage if progress else -1
    for index, (name, wgt) in enumerate(zip(STAGES, weights)):
        done = index < current
        active = index == current
        light = (sx, sy - 4.5, sx + 9, sy + 4.5)
        if done:
            s.ellipse(light, FRAME, FRAME, 1)
        elif active:
            s.ellipse(light, "#f69a37", "#b4621c", 1)
        else:
            s.ellipse(light, None, "#d7b187", 1)
        s.text(sx + 14, sy, name, "bold" if active else "arial", 13, "#ffffff" if active else "#f3e8dc")
        sx += unit * wgt + 7

    banner(s, m, "PS2 KOF XI RECOMP", 0.8 * fw, m.banner_text)
    return frame
