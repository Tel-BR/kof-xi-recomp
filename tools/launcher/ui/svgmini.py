# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""A small SVG renderer for the two plain vector assets (menu background and controller diagram).

It handles what those files use: g, rect, circle, polygon, path (M m L l H h V v C c Z z), solid colours, linear and radial
gradients, opacity and dashed circles. CSS animation is ignored (the drift the background has in the browser is a still
here). The disc is not drawn from this: its animated layers live in disc.py.
"""

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageDraw

NS = "{http://www.w3.org/2000/svg}"
DRIFT_START = {"anim-drift-a": (-28, -12), "anim-drift-b": (18, -12), "anim-drift-c": (-28, 18)}  # first keyframe of the drift


def _color(value: str) -> Tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _num(value: Optional[str], default: float = 0.0) -> float:
    if value is None:
        return default
    value = value.strip()
    return float(value[:-1]) / 100 if value.endswith("%") else float(value)


def _path_points(d: str) -> List[List[Tuple[float, float]]]:
    """Sub-paths of a path as point lists (curves flattened)."""
    tokens = re.findall(r"[MmLlHhVvCcZz]|-?\d*\.?\d+(?:e-?\d+)?", d)
    subpaths: List[List[Tuple[float, float]]] = []
    cur: List[Tuple[float, float]] = []
    x = y = sx = sy = 0.0
    i = 0
    cmd = ""

    def number():
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        if re.match(r"[A-Za-z]", tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                if cur:
                    cur.append((sx, sy))
                    subpaths.append(cur)
                    cur = []
                x, y = sx, sy
                continue
        rel = cmd.islower()
        c = cmd.upper()
        if c == "M":
            nx, ny = number(), number()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            if cur:
                subpaths.append(cur)
            cur = [(x, y)]
            sx, sy = x, y
            cmd = "l" if rel else "L"
        elif c == "L":
            nx, ny = number(), number()
            x, y = (x + nx, y + ny) if rel else (nx, ny)
            cur.append((x, y))
        elif c == "H":
            nx = number()
            x = x + nx if rel else nx
            cur.append((x, y))
        elif c == "V":
            ny = number()
            y = y + ny if rel else ny
            cur.append((x, y))
        elif c == "C":
            pts = [number() for _ in range(6)]
            if rel:
                pts = [pts[0] + x, pts[1] + y, pts[2] + x, pts[3] + y, pts[4] + x, pts[5] + y]
            x0, y0 = x, y
            for step in range(1, 17):
                t = step / 16
                mt = 1 - t
                cur.append((mt ** 3 * x0 + 3 * mt * mt * t * pts[0] + 3 * mt * t * t * pts[2] + t ** 3 * pts[4],
                            mt ** 3 * y0 + 3 * mt * mt * t * pts[1] + 3 * mt * t * t * pts[3] + t ** 3 * pts[5]))
            x, y = pts[4], pts[5]
    if cur:
        subpaths.append(cur)
    return subpaths


class _Renderer:
    def __init__(self, root, width: int, height: int, ss: int, fit: str):
        vb = [float(v) for v in root.get("viewBox").split()]
        self.vb = vb
        sx, sy = width * ss / vb[2], height * ss / vb[3]
        s = max(sx, sy) if fit == "slice" else min(sx, sy)
        self.k = s
        self.ox = (width * ss - vb[2] * s) / 2 - vb[0] * s
        self.oy = (height * ss - vb[3] * s) / 2 - vb[1] * s
        self.size = (width * ss, height * ss)
        self.out = Image.new("RGBA", self.size)
        self.gradients: Dict[str, ET.Element] = {}
        for g in root.iter():
            if g.tag in (NS + "linearGradient", NS + "radialGradient") and g.get("id"):
                self.gradients[g.get("id")] = g

    def pt(self, x, y):
        return x * self.k + self.ox, y * self.k + self.oy

    def paint(self, value: Optional[str], bbox, opacity: float) -> Optional[Image.Image]:
        if value is None or value == "none":
            return None
        if value.startswith("url("):
            node = self.gradients.get(value[5:-1])
            return self._gradient(node, bbox, opacity) if node is not None else None
        return Image.new("RGBA", self.size, _color(value) + (round(255 * opacity),))

    def _stops(self, node):
        stops = []
        for s in node.findall(NS + "stop"):
            style = dict(p.split(":") for p in (s.get("style") or "").split(";") if ":" in p)
            offset = _num(s.get("offset"), 0)
            alpha = float(s.get("stop-opacity", style.get("stop-opacity", 1)))
            stops.append((offset, _color(s.get("stop-color", style.get("stop-color", "#000"))) + (255 * alpha,)))
        return stops

    def _gradient(self, node, bbox, opacity) -> Image.Image:
        from .disc import linear_gradient, radial_gradient  # same gradient helpers as the disc
        stops = self._stops(node)
        x0, y0, x1, y1 = bbox
        w, h = x1 - x0, y1 - y0
        if node.tag == NS + "radialGradient":
            r = max(w, h) / 2
            cx, cy = self.pt((x0 + x1) / 2, (y0 + y1) / 2)
            d = max(2, round(2 * r * self.k))
            grad = radial_gradient(d, stops)
            layer = Image.new("RGBA", self.size)
            layer.paste(grad, (round(cx - d / 2), round(cy - d / 2)))
        else:
            a = self.pt(x0 + _num(node.get("x1"), 0) * w, y0 + _num(node.get("y1"), 0) * h)
            b = self.pt(x0 + _num(node.get("x2"), 1) * w, y0 + _num(node.get("y2"), 0) * h)
            layer = linear_gradient(max(self.size), a, b, stops).crop((0, 0) + self.size)
        if opacity < 1:
            r_, g_, b_, a_ = layer.split()
            layer = Image.merge("RGBA", (r_, g_, b_, a_.point(lambda v: round(v * opacity))))
        return layer

    def fill_mask(self, mask: Image.Image, paint: Optional[Image.Image]):
        if paint is None:
            return
        paint = paint.copy()
        paint.putalpha(ImageChops.multiply(paint.getchannel("A"), mask))
        self.out.alpha_composite(paint)

    def draw(self, el, inherited: Dict[str, str], group_opacity: float, offset=(0.0, 0.0)):
        tag = el.tag.replace(NS, "")
        props = dict(inherited)
        for name in ("fill", "stroke", "stroke-width", "fill-opacity", "stroke-opacity", "stroke-linecap", "stroke-dasharray"):
            if el.get(name) is not None:
                props[name] = el.get(name)
        opacity = group_opacity * float(el.get("opacity", 1))
        dx, dy = offset
        if tag in ("g", "svg"):
            cls = (el.get("class") or "").split()
            for c in cls:
                if c in DRIFT_START:
                    dx, dy = dx + DRIFT_START[c][0], dy + DRIFT_START[c][1]
            for child in el:
                self.draw(child, props, opacity, (dx, dy))
            return
        shape = self._shape(tag, el, dx, dy)
        if shape is None:
            return
        kind, data, bbox = shape
        fill = props.get("fill", "#000")
        stroke = props.get("stroke")
        fill_paint = self.paint(fill if "fill" in props or tag != "path" else fill, bbox, opacity * float(props.get("fill-opacity", 1)))
        mask = Image.new("L", self.size, 0)
        d = ImageDraw.Draw(mask)
        if kind == "polys":
            for pts in data:
                if len(pts) >= 3:
                    d.polygon([self.pt(x, y) for x, y in pts], fill=255)
        elif kind == "ellipse":
            x0, y0, x1, y1 = data
            (a, b), (c, e) = self.pt(x0, y0), self.pt(x1, y1)
            d.ellipse((a, b, c, e), fill=255)
        elif kind == "rrect":
            x0, y0, x1, y1, rx = data
            (a, b), (c, e) = self.pt(x0, y0), self.pt(x1, y1)
            d.rounded_rectangle((a, b, c, e), radius=rx * self.k, fill=255)
        if fill != "none":
            self.fill_mask(mask, fill_paint)
        if stroke and stroke != "none":
            width = float(props.get("stroke-width", 1)) * self.k
            smask = Image.new("L", self.size, 0)
            sd = ImageDraw.Draw(smask)
            if kind == "polys":
                for pts in data:
                    sd.line([self.pt(x, y) for x, y in pts], fill=255, width=max(1, round(width)), joint="curve")
            elif kind == "ellipse":
                x0, y0, x1, y1 = data
                dash = props.get("stroke-dasharray")
                if dash and dash != "none":
                    self._dashed_circle(sd, (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, width, dash)
                else:
                    (a, b), (c, e) = self.pt(x0, y0), self.pt(x1, y1)
                    sd.ellipse((a, b, c, e), outline=255, width=max(1, round(width)))
            elif kind == "rrect":
                x0, y0, x1, y1, rx = data
                (a, b), (c, e) = self.pt(x0, y0), self.pt(x1, y1)
                sd.rounded_rectangle((a, b, c, e), radius=rx * self.k, outline=255, width=max(1, round(width)))
            self.fill_mask(smask, self.paint(stroke, bbox, opacity * float(props.get("stroke-opacity", 1))))

    def _dashed_circle(self, draw, cx, cy, r, width, dash):
        lengths = [float(v) for v in re.split(r"[ ,]+", dash.strip())]
        if len(lengths) % 2:
            lengths *= 2
        circumference = 2 * math.pi * r
        (a, b), (c, e) = self.pt(cx - r, cy - r), self.pt(cx + r, cy + r)
        pos, i = 0.0, 0
        while pos < circumference:
            length = lengths[i % len(lengths)]
            if i % 2 == 0:
                draw.arc((a, b, c, e), 360 * pos / circumference, 360 * min(pos + length, circumference) / circumference,
                         fill=255, width=max(1, round(width)))
            pos += length
            i += 1

    def _shape(self, tag, el, dx, dy):
        if tag == "rect":
            x, y, w, h = (_num(el.get(n)) for n in ("x", "y", "width", "height"))
            x, y = x + dx, y + dy
            return "rrect", (x, y, x + w, y + h, _num(el.get("rx"))), (x, y, x + w, y + h)
        if tag == "circle":
            cx, cy, r = _num(el.get("cx")) + dx, _num(el.get("cy")) + dy, _num(el.get("r"))
            return "ellipse", (cx - r, cy - r, cx + r, cy + r), (cx - r, cy - r, cx + r, cy + r)
        if tag == "polygon":
            nums = [float(v) for v in re.findall(r"-?\d*\.?\d+", el.get("points"))]
            pts = [(nums[i] + dx, nums[i + 1] + dy) for i in range(0, len(nums), 2)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            return "polys", [pts], (min(xs), min(ys), max(xs), max(ys))
        if tag == "path":
            subs = [[(x + dx, y + dy) for x, y in sp] for sp in _path_points(el.get("d"))]
            if not subs:
                return None
            xs = [p[0] for sp in subs for p in sp]
            ys = [p[1] for sp in subs for p in sp]
            return "polys", subs, (min(xs), min(ys), max(xs), max(ys))
        return None


def render_svg(path: Path, width: int, height: int, fit: str = "contain", ss: int = 2) -> Image.Image:
    """Rasterise a simple SVG to a width x height RGBA image ("contain" keeps it whole, "slice" fills and crops)."""
    root = ET.parse(path).getroot()
    r = _Renderer(root, width, height, ss, fit)
    r.draw(root, {}, 1.0)
    return r.out.resize((width, height), Image.LANCZOS) if ss > 1 else r.out
