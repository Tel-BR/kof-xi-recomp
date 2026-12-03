# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Drawing primitives for the launcher UI: anti-aliased pills and rounded rectangles, text with a stroke behind the
fill, white halos, and the helpers the screens need to place text. Everything draws on a transparent RGBA Surface that
the scene stacks over the disc."""

import functools
import math
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .fonts import font

Rect = Tuple[float, float, float, float]
SS = 4  # supersampling for shape masks


def rgba(value: str, opacity: float = 1.0) -> Tuple[int, int, int, int]:
    """'#rgb', '#rrggbb' or '#rrggbbaa' to a tuple; `opacity` scales the alpha."""
    v = value.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    a = int(v[6:8], 16) if len(v) == 8 else 255
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), round(a * opacity)


def clamp(low: float, value: float, high: float) -> float:
    return max(low, min(high, value))


def composite(dst: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """alpha_composite that tolerates a layer that hangs over the edges."""
    w, h = layer.size
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.width, x + w), min(dst.height, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    if (x0, y0, x1, y1) != (x, y, x + w, y + h):
        layer = layer.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    dst.alpha_composite(layer, (x0, y0))


def _tinted(mask: Image.Image, color: Tuple[int, int, int, int]) -> Image.Image:
    layer = Image.new("RGBA", mask.size, color[:3] + (255,))
    alpha = mask if color[3] == 255 else mask.point(lambda v: v * color[3] // 255)
    layer.putalpha(alpha)
    return layer


@functools.lru_cache(maxsize=512)
def _shape_mask(w: int, h: int, radii: Tuple[float, float, float, float]) -> Image.Image:
    """Anti-aliased mask of a w x h rounded rectangle; radii are (top-left, top-right, bottom-right, bottom-left)."""
    big = Image.new("L", (w * SS, h * SS), 0)
    d = ImageDraw.Draw(big)
    d.rectangle((0, 0, w * SS - 1, h * SS - 1), fill=255)
    limit = min(w, h) / 2
    corners = [(0, 0, 180), (1, 0, 270), (1, 1, 0), (0, 1, 90)]
    for (cx, cy, start), radius in zip(corners, radii):
        r = round(min(radius, limit) * SS)
        if r <= 0:
            continue
        x0 = 0 if cx == 0 else w * SS - r
        y0 = 0 if cy == 0 else h * SS - r
        d.rectangle((x0, y0, x0 + r - 1, y0 + r - 1), fill=0)
        circle_x = 0 if cx == 0 else w * SS - 2 * r
        circle_y = 0 if cy == 0 else h * SS - 2 * r
        d.pieslice((circle_x, circle_y, circle_x + 2 * r - 1, circle_y + 2 * r - 1), start, start + 90, fill=255)
    return big.resize((w, h), Image.LANCZOS)


@functools.lru_cache(maxsize=1024)
def text_mask(text: str, kind: str, size: float, stroke: int = 0):
    """(mask, left, top): the glyphs of `text` as an L mask and the offset of the mask from the pen origin on the
    baseline (the stroke grows the glyphs by `stroke` pixels on every side)."""
    f = font(kind, size)
    left, top, right, bottom = f.getbbox(text, anchor="ls", stroke_width=stroke)
    w, h = max(1, int(math.ceil(right - left)) + 2), max(1, int(math.ceil(bottom - top)) + 2)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((-left + 1, -top + 1), text, font=f, fill=255, anchor="ls", stroke_width=stroke)
    return mask, left - 1, top - 1


def text_width(text: str, kind: str, size: float) -> float:
    return font(kind, size).getlength(text)


def line_height(kind: str, size: float) -> float:
    ascent, descent = font(kind, size).getmetrics()
    return ascent + descent


def wrap(text: str, kind: str, size: float, width: float) -> List[str]:
    """Greedy word wrap."""
    f = font(kind, size)
    lines: List[str] = []
    line = ""
    for word in text.split():
        trial = word if not line else line + " " + word
        if line and f.getlength(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines or [""]


def fit(text: str, kind: str, size: float, width: float) -> str:
    """Shorten `text` with an ellipsis so that it fits `width`."""
    f = font(kind, size)
    if f.getlength(text) <= width:
        return text
    while text and f.getlength(text + "…") > width:
        text = text[:-1]
    return text + "…"


@functools.lru_cache(maxsize=8)
def _stripe_pattern(height: int, color_a: str, color_b: str, period: int) -> Image.Image:
    """The 135 degree stripes (`period` px along the gradient line), 1600 px wide, built once per bar height."""
    width = 1600
    out = Image.new("RGBA", (width, height))
    px = out.load()
    a, b = rgba(color_a), rgba(color_b)
    for y in range(height):
        for x in range(width):
            px[x, y] = a if int((x + y) / math.sqrt(2) // period) % 2 == 0 else b
    return out


class Surface:
    """A transparent RGBA layer with the shapes and text the launcher uses."""

    def __init__(self, size: Tuple[int, int]):
        self.img = Image.new("RGBA", size)

    @property
    def size(self):
        return self.img.size

    # -- shapes ---------------------------------------------------------------------------

    def fill(self, rect: Rect, color: str, opacity: float = 1.0) -> None:
        x0, y0, x1, y1 = (round(v) for v in rect)
        if x1 <= x0 or y1 <= y0:
            return
        composite(self.img, Image.new("RGBA", (x1 - x0, y1 - y0), rgba(color, opacity)), x0, y0)

    def shape(self, rect: Rect, radii, fill: Optional[str] = None, border: Optional[str] = None, border_w: float = 0,
              opacity: float = 1.0) -> None:
        """A rounded rectangle. `radii` is one number or four (tl, tr, br, bl). The fill runs under the border, like a
        CSS background, so a translucent fill shows through it."""
        x0, y0, x1, y1 = rect
        w, h = max(1, round(x1 - x0)), max(1, round(y1 - y0))
        px, py = round(x0), round(y0)
        if isinstance(radii, (int, float)):
            radii = (radii,) * 4
        radii = tuple(float(r) for r in radii)
        outer = _shape_mask(w, h, radii)
        if fill:
            composite(self.img, _tinted(outer, rgba(fill, opacity)), px, py)
        if border and border_w > 0:
            bw = max(1, round(border_w))
            iw, ih = w - 2 * bw, h - 2 * bw
            if iw > 0 and ih > 0:
                inner = Image.new("L", (w, h), 0)
                inner.paste(_shape_mask(iw, ih, tuple(max(0.0, r - bw) for r in radii)), (bw, bw))
                ring = ImageChops.subtract(outer, inner)
            else:
                ring = outer
            composite(self.img, _tinted(ring, rgba(border, opacity)), px, py)

    def ellipse(self, rect: Rect, fill: Optional[str] = None, border: Optional[str] = None, border_w: float = 1) -> None:
        self.shape(rect, (rect[2] - rect[0]) / 2, fill, border, border_w)

    def polygon(self, points: Sequence[Tuple[float, float]], color: str) -> None:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        x0, y0 = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
        w, h = math.ceil(max(xs)) - x0 + 2, math.ceil(max(ys)) - y0 + 2
        big = Image.new("L", (w * SS, h * SS), 0)
        ImageDraw.Draw(big).polygon([((x - x0) * SS, (y - y0) * SS) for x, y in points], fill=255)
        composite(self.img, _tinted(big.resize((w, h), Image.LANCZOS), rgba(color)), x0, y0)

    def tick(self, rect: Rect, color: str, width: float = 2.0) -> None:
        """A check mark inside `rect`."""
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        big = Image.new("L", (round(w * SS), round(h * SS)), 0)
        ImageDraw.Draw(big).line([(0.12 * w * SS, 0.52 * h * SS), (0.40 * w * SS, 0.80 * h * SS), (0.88 * w * SS, 0.22 * h * SS)],
                                 fill=255, width=round(width * SS), joint="curve")
        composite(self.img, _tinted(big.resize((round(w), round(h)), Image.LANCZOS), rgba(color)), round(x0), round(y0))

    # -- text -----------------------------------------------------------------------------

    def text(self, x: float, y: float, text: str, kind: str, size: float, color: str, align: str = "l",
             stroke: float = 0.0, stroke_color: str = "#ffffff", halo: bool = False, opacity: float = 1.0) -> float:
        """Draw `text` with the middle of its line at `y` and its left, centre or right at `x`. `stroke` is a CSS
        -webkit-text-stroke width painted behind the fill. Returns the advance width."""
        f = font(kind, size)
        ascent, descent = f.getmetrics()
        baseline = y + (ascent - descent) / 2
        advance = f.getlength(text)
        ox = {"l": x, "c": x - advance / 2, "r": x - advance}[align]
        fill_mask, fl, ft = text_mask(text, kind, size, 0)
        if halo:
            pad = 14
            canvas = Image.new("L", (fill_mask.width + 2 * pad, fill_mask.height + 2 * pad), 0)
            canvas.paste(fill_mask, (pad, pad))
            for radius in (2.5, 5.0):
                glow = canvas.filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * 1.6)))
                composite(self.img, _tinted(glow, rgba("#ffffff", opacity)), round(ox + fl) - pad, round(baseline + ft) - pad)
        if stroke:
            sw = max(1, int(round(stroke / 2 + 0.01)))
            outline, sl, st = text_mask(text, kind, size, sw)
            composite(self.img, _tinted(outline, rgba(stroke_color, opacity)), round(ox + sl), round(baseline + st))
        composite(self.img, _tinted(fill_mask, rgba(color, opacity)), round(ox + fl), round(baseline + ft))
        return advance

    # -- progress -------------------------------------------------------------------------

    def stripes(self, rect: Rect, radius: float, color_a: str, color_b: str, period: int = 9) -> None:
        """The striped fill of the progress bar, clipped to a rounded rectangle."""
        x0, y0, x1, y1 = rect
        w, h = max(1, round(x1 - x0)), max(1, round(y1 - y0))
        pattern = _stripe_pattern(h, color_a, color_b, period).crop((0, 0, min(w, 1600), h))
        if pattern.width < w:
            pattern = pattern.resize((w, h))
        pattern = pattern.copy()
        pattern.putalpha(_shape_mask(w, h, (radius,) * 4))
        composite(self.img, pattern, round(x0), round(y0))

    def paste(self, image: Image.Image, x: float, y: float) -> None:
        composite(self.img, image, round(x), round(y))
