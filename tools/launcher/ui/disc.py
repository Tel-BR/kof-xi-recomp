# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""The launcher disc, drawn with Pillow from the numbers of the original artwork (reference/launcher-disc.svg).

DiscArt.flat(t) is the disc face in its own plane at time t (colour cycle, sheen, reflections, etched lines).
`plane_coeffs` then puts that plane on screen with perspective, tilt, spin and zoom in one step, and
`plane_beads` gives the little spheres that roll along the grooves; they are drawn into the plane, under the sheen.
"""

import math
from typing import Dict, List, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw

from .fonts import font
from .motion import EASE_IN_OUT

UNITS = 560.0
CENTER = 280.0
HOLE_RADIUS = 42.0
TEXT = "THE KING OF FIGHTERS XI RECOMPILATION - PLAYSTATION 2 EDITION"

Color = Tuple[int, int, int]


def _hex(value: str) -> Color:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _lerp(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _stops_color(stops, t):
    """stops: [(offset, (r,g,b,a))] -> colour at t, clamped to the ends."""
    if t <= stops[0][0]:
        return stops[0][1]
    for (o0, c0), (o1, c1) in zip(stops, stops[1:]):
        if t <= o1:
            return _lerp(c0, c1, (t - o0) / (o1 - o0) if o1 > o0 else 1.0)
    return stops[-1][1]


def _rgba(color: str, alpha: float = 1.0):
    r, g, b = _hex(color)
    return (r, g, b, alpha * 255)


# ---- gradients -----------------------------------------------------------------------------

def linear_gradient(size: int, p0, p1, stops) -> Image.Image:
    """RGBA gradient from p0 to p1 (pixel coordinates), clamped beyond both ends."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    pad = int(size * 1.5) + 2
    steps = int(length) + 2 * pad
    strip = Image.new("RGBA", (steps, 1))
    px = strip.load()
    for i in range(steps):
        t = (i - pad) / max(length, 1e-6)
        px[i, 0] = tuple(round(c) for c in _stops_color(stops, t))
    ux, uy = dx / length, dy / length
    # output (x, y) -> strip x = pad + ((x - p0x) ux + (y - p0y) uy)
    c = pad - (p0[0] * ux + p0[1] * uy)
    return strip.transform((size, size), Image.AFFINE, (ux, uy, c, 0, 0, 0.5), Image.BILINEAR)


def radial_gradient(diameter: int, stops) -> Image.Image:
    """RGBA radial gradient filling a square, offset 0 at the centre and 1 at the edge of the circle."""
    base = Image.radial_gradient("L").resize((diameter, diameter), Image.BILINEAR)  # 0 centre .. 255 edge
    channels = []
    for ch in range(4):
        lut = [round(_stops_color(stops, v / 255.0)[ch]) for v in range(256)]
        channels.append(base.point(lut))
    out = Image.merge("RGBA", channels)
    return out


def _scale_alpha(img: Image.Image, factor: float) -> Image.Image:
    r, g, b, a = img.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: round(v * factor))))


def screen_over(base: Image.Image, layer: Image.Image, opacity: float = 1.0) -> Image.Image:
    """CSS mix-blend-mode: screen of `layer` over `base` (both RGBA); the base keeps its own alpha."""
    base_rgb = base.convert("RGB")
    mix = ImageChops.screen(base_rgb, layer.convert("RGB"))
    mask = layer.getchannel("A").point(lambda v: round(v * opacity))
    out = Image.composite(mix, base_rgb, mask).convert("RGBA")
    out.putalpha(base.getchannel("A"))
    return out


# ---- the art, layer by layer ---------------------------------------------------------------

PALETTES = [  # (light, mid, dark) at 0%, 33% and 66% of the 18 s colour cycle
    ("#edffab", "#a7e935", "#63c827"),
    ("#b8f7ff", "#46cfff", "#448ef5"),
    ("#ffe3a9", "#ffae45", "#ff763d"),
]
SPECTRUM = [(0.0, _rgba("#6d78e8", 0)), (.3, _rgba("#66e3ff", .78)), (.52, _rgba("#d9fff1", .94)),
            (.7, _rgba("#ffed7c", .85)), (.86, _rgba("#ffa8ae", .82)), (1.0, _rgba("#e898ff", .65))]


class _Canvas:
    """Draws in art units on a square RGBA image, supersampled."""

    def __init__(self, px: int, ss: int):
        self.px, self.ss = px, ss
        self.k = px * ss / UNITS
        self.img = Image.new("RGBA", (px * ss, px * ss))

    def u(self, v):
        return v * self.k

    def pt(self, x, y):
        return x * self.k, y * self.k

    def result(self) -> Image.Image:
        return self.img.resize((self.px, self.px), Image.LANCZOS) if self.ss > 1 else self.img


def _circle_mask(px: int, radius: float, hole: float = 0.0, ss: int = 3) -> Image.Image:
    size = px * ss
    k = size / UNITS
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    c = CENTER * k
    d.ellipse((c - radius * k, c - radius * k, c + radius * k, c + radius * k), fill=255)
    if hole:
        d.ellipse((c - hole * k, c - hole * k, c + hole * k, c + hole * k), fill=0)
    return m.resize((px, px), Image.LANCZOS)


def _dashed_ring(cv: _Canvas, radius, width, color, dashes: Sequence[float], start_deg=0.0):
    """A circle stroked with an SVG dash array (lengths in art units along the circumference)."""
    d = ImageDraw.Draw(cv.img)
    c = CENTER * cv.k
    r = radius * cv.k
    box = (c - r, c - r, c + r, c + r)
    circumference = 2 * math.pi * radius
    pos, i = 0.0, 0
    while pos < circumference:
        length = dashes[i % len(dashes)]
        if i % 2 == 0:
            a0 = start_deg + 360.0 * pos / circumference
            a1 = start_deg + 360.0 * min(pos + length, circumference) / circumference
            d.arc(box, a0, a1, fill=color, width=max(1, round(width * cv.k)))
        pos += length
        i += 1


def _ring(cv: _Canvas, radius, width, color):
    d = ImageDraw.Draw(cv.img)
    c = CENTER * cv.k
    r = radius * cv.k
    d.ellipse((c - r, c - r, c + r, c + r), outline=color, width=max(1, round(width * cv.k)))


def _polygon_layer(px: int, ss: int, points, fill: Image.Image, opacity: float, rotate: float = 0.0) -> Image.Image:
    """`fill` (an RGBA image the size of the canvas) clipped to a polygon of art-unit points."""
    size = px * ss
    k = size / UNITS
    pts = []
    for x, y in points:
        if rotate:
            a = math.radians(rotate)
            dx, dy = x - CENTER, y - CENTER
            x, y = CENTER + dx * math.cos(a) - dy * math.sin(a), CENTER + dx * math.sin(a) + dy * math.cos(a)
        pts.append((x * k, y * k))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=round(255 * opacity))
    out = fill.copy()
    out.putalpha(ImageChops.multiply(out.getchannel("A"), mask))
    return out


class DiscArt:
    def __init__(self, px: int = 640, ss: int = 2):
        self.px, self.ss = px, ss
        self._face = [self._build_face(p) for p in PALETTES]
        self._silver = self._build_silver()
        self._sheen, self._sheen_center = self._build_sheen()
        self._etched = self._build_etched()
        self._top = self._build_top()

    # -- static layers -------------------------------------------------------------------------

    def _spectrum(self, size):
        k = size / UNITS
        return linear_gradient(size, (280 * k, 240 * k), (550 * k, 330 * k), SPECTRUM)

    def _build_face(self, palette) -> Image.Image:
        px, ss = self.px, self.ss
        size = px * ss
        k = size / UNITS
        light, mid, dark = (_hex(c) + (255,) for c in palette)
        stops = [(0.0, light), (.39, mid), (.72, dark), (1.0, _hex("#f5f8fd") + (255,))]
        # the gradient runs corner to corner of the circle's box (x 3..557)
        face = linear_gradient(size, (3 * k, 3 * k), (557 * k, 557 * k), stops)
        d = ImageDraw.Draw(face)
        c, r = CENTER * k, 277 * k
        edge = Image.new("L", (size, size), 0)
        ImageDraw.Draw(edge).ellipse((c - r, c - r, c + r, c + r), fill=255)
        ring = Image.new("L", (size, size), 0)
        rd = ImageDraw.Draw(ring)
        rd.ellipse((c - 279 * k, c - 279 * k, c + 279 * k, c + 279 * k), fill=255)
        rd.ellipse((c - 275 * k, c - 275 * k, c + 275 * k, c + 275 * k), fill=0)
        face.putalpha(edge)
        face.paste(Image.new("RGBA", (size, size), _hex("#f4f8ff") + (255,)), (0, 0), ring)
        clip = _circle_mask(size, 276, ss=1)
        wedges = [
            ([(280, 280), (109, -30), (330, -30)], _solid(size, "#f8fdff"), .65, False),
            ([(280, 280), (580, 181), (580, 421)], _solid(size, "#d9f5ff"), .33, True),
            ([(280, 280), (218, 590), (21, 590)], _solid(size, "#fbf9ff"), .55, False),
            ([(280, 280), (585, 243), (585, 262)], _solid(size, "#fff9cc"), .64, False),
        ]
        spec = self._spectrum(size)
        wedges += [
            ([(280, 280), (585, 178), (585, 222)], spec, .85, False),
            ([(280, 280), (585, 225), (585, 237)], spec, .53, False),
        ]
        for points, fill, opacity, screen in wedges:
            layer = _polygon_layer(px, ss, points, fill, opacity)
            layer.putalpha(ImageChops.multiply(layer.getchannel("A"), clip))
            face = screen_over(face, layer) if screen else _over(face, layer)
        last = _polygon_layer(px, ss, [(280, 280), (585, 178), (585, 206)], spec, .43, rotate=174)
        last.putalpha(ImageChops.multiply(last.getchannel("A"), clip))
        face = _over(face, last)
        hole = _circle_mask(size, 282, HOLE_RADIUS, ss=1)
        face.putalpha(ImageChops.multiply(face.getchannel("A"), hole))
        return face.resize((px, px), Image.LANCZOS)

    def _build_silver(self) -> Image.Image:
        px = self.px
        k = px / UNITS
        stops = [(0.0, _rgba("#ffffff", 0)), (.27, _rgba("#ffffff", 0)), (.56, _rgba("#e6f3ff", .59)),
                 (.62, _rgba("#ffffff", .18)), (.86, _rgba("#f5faff", .46)), (.975, _rgba("#ffffff", 0)),
                 (1.0, _rgba("#ffffff", .75))]
        grad = radial_gradient(round(2 * 276 * k), stops)
        layer = Image.new("RGBA", (px, px))
        layer.paste(grad, (round((CENTER - 276) * k), round((CENTER - 276) * k)))
        mask = _circle_mask(px, 276, 138)
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        return layer

    def _build_sheen(self):
        """The diffraction fans and flare that sway (the 'sheen' group) on their own canvas, plus its turning centre."""
        px, ss = self.px, self.ss
        size = px * ss
        k = size / UNITS
        spec = self._spectrum(size)
        out = Image.new("RGBA", (size, size))
        # flare: an ellipse (rx 135, ry 79) turned -24 degrees about (457, 193)
        flare_stops = [(0.0, _rgba("#ffffff", .98)), (.23, _rgba("#f2fbff", .86)), (.63, _rgba("#a4e8ff", .27)),
                       (1.0, _rgba("#def7ff", 0))]
        w, h = round(2 * 135 * k), round(2 * 79 * k)
        flare = radial_gradient(max(w, h), flare_stops).resize((w, h), Image.BILINEAR)
        flare = flare.rotate(24, expand=True, resample=Image.BICUBIC)  # SVG rotate(-24) is counterclockwise on screen
        out.alpha_composite(flare, (round(457 * k - flare.width / 2), round(193 * k - flare.height / 2)))
        for pts, fill, op, rot in [
            ([(280, 280), (585, 119), (585, 229)], spec, 1.0, 0),
            ([(280, 280), (585, 237), (585, 246)], _solid(size, "#ffffff"), .78, 0),
            ([(280, 280), (585, 102), (585, 192)], spec, .72, 162),
        ]:
            out = _over(out, _polygon_layer(px, ss, pts, fill, op, rot))
        mask = _circle_mask(size, 276, 138, ss=1)
        out.putalpha(ImageChops.multiply(out.getchannel("A"), mask))
        # centre of the group's box, as the SVG's transform-box: fill-box turns it
        xs, ys = [], []
        for pts, rot in [([(280, 280), (585, 119), (585, 229), (585, 237), (585, 246)], 0),
                         ([(280, 280), (585, 102), (585, 192)], 162)]:
            for x, y in pts:
                if rot:
                    a = math.radians(rot)
                    dx, dy = x - 280, y - 280
                    x, y = 280 + dx * math.cos(a) - dy * math.sin(a), 280 + dx * math.sin(a) + dy * math.cos(a)
                xs.append(x)
                ys.append(y)
        a = math.radians(24)
        ex = math.hypot(135 * math.cos(a), 79 * math.sin(a))
        ey = math.hypot(135 * math.sin(a), 79 * math.cos(a))
        xs += [457 - ex, 457 + ex]
        ys += [193 - ey, 193 + ey]
        k1 = px / UNITS  # the animated layers are kept at output size: turning them every frame must be cheap
        center = ((min(xs) + max(xs)) / 2 * k1, (min(ys) + max(ys)) / 2 * k1)
        return out.resize((px, px), Image.LANCZOS), center

    def _build_etched(self) -> Image.Image:
        cv = _Canvas(self.px, self.ss)
        line = _hex("#e4f4ff")

        def c(alpha):
            return line + (round(255 * alpha),)

        _ring(cv, 264, 2, c(.65))
        _dashed_ring(cv, 252, 5, c(.4), [1, 6])
        _ring(cv, 236, 2, c(.62))
        _dashed_ring(cv, 221, 14, c(.5), [135, 25, 57, 41, 87, 117])
        _ring(cv, 197, 1, c(.33))
        _ring(cv, 189, 1, c(.49))
        _ring(cv, 209, 63, c(.15))
        _ring(cv, 240, 2, c(.76))
        _ring(cv, 177, 2, c(.72))
        _dashed_ring(cv, 177, 3, c(.4), [4, 9])
        _ring(cv, 152, 2, c(.41))
        _ring(cv, 144, 1, c(.38))
        return cv.result()

    def _build_top(self) -> Image.Image:
        """Everything that does not move: the orange and lime marks, the hub and the lettering."""
        px, ss = self.px, self.ss
        cv = _Canvas(px, ss)
        _dashed_ring(cv, 246, 10, _hex("#ffb451") + (255,), [131, 1415], start_deg=-90)
        _dashed_ring(cv, 165, 7, _hex("#f2feb0") + (255,), [5, 5, 5, 5, 109, 650])
        top = cv.result()
        hub = _Canvas(px, ss)
        k = hub.k
        d = ImageDraw.Draw(hub.img)
        c = CENTER * k
        r = 111 * k
        grad = linear_gradient(px * ss, (0, (CENTER - 111) * k), (0, (CENTER + 111) * k),
                               [(0.0, _hex("#eff6fb") + (255,)), (.52, _hex("#d8e7ee") + (255,)), (1.0, _hex("#a4bed0") + (255,))])
        disc_mask = Image.new("L", (px * ss, px * ss), 0)
        ImageDraw.Draw(disc_mask).ellipse((c - r, c - r, c + r, c + r), fill=255)
        hub.img.paste(grad, (0, 0), disc_mask)
        _ring(hub, 111, 2, _hex("#e6f0a1") + (255,))
        _ring(hub, 93, 2, _hex("#f4fcff") + (255,))
        _dashed_ring(hub, 77, 3, _hex("#eaf1b0") + (round(255 * .7),), [2, 7])
        r59 = 59 * k
        d.ellipse((c - r59, c - r59, c + r59, c + r59), fill=_hex("#a3becf") + (255,))
        _ring(hub, 59, 7, _hex("#dbeef7") + (255,))
        _ring(hub, 43, 2, _hex("#e1eff4") + (255,))
        hub_img = hub.result()
        hole = _circle_mask(px, 282, HOLE_RADIUS)
        hub_img.putalpha(ImageChops.multiply(hub_img.getchannel("A"), hole))
        top = _over(top, hub_img)
        return _over(top, self._lettering())

    def _lettering(self) -> Image.Image:
        px, ss = self.px, self.ss
        size = px * ss
        k = size / UNITS
        out = Image.new("RGBA", (size, size))
        f = font("segoe-bold", 16 * k)
        advances = [f.getlength(ch) for ch in TEXT]
        natural = sum(advances) / k
        spacing = (728.0 - natural) / len(TEXT)
        radius = 124.0
        circumference = 2 * math.pi * radius
        pos = circumference / 2 - 728.0 / 2          # text is centred on the path
        tile = round(40 * k)
        for ch, adv in zip(TEXT, advances):
            glyph_len = adv / k
            if ch != " ":
                mid = pos + glyph_len / 2
                theta = math.pi / 2 + mid / radius   # path starts at the bottom and runs clockwise
                gx, gy = (CENTER + radius * math.cos(theta)) * k, (CENTER + radius * math.sin(theta)) * k
                t = Image.new("RGBA", (tile, tile))
                ImageDraw.Draw(t).text((tile / 2, tile / 2), ch, font=f, fill=_hex("#202734") + (255,), anchor="ms")
                t = t.rotate(-math.degrees(theta + math.pi / 2), resample=Image.BICUBIC)
                out.alpha_composite(t, (round(gx - tile / 2), round(gy - tile / 2)))
            pos += glyph_len + spacing
        return out.resize((px, px), Image.LANCZOS)

    # -- per frame -----------------------------------------------------------------------------

    def flat(self, t: float, beads=None) -> Image.Image:
        """The disc face in its own plane at time `t` seconds (before spin and perspective).

        `beads` is a list of (x, y, radius) in art units, in this plane (see `plane_beads`). They sit inside the disc:
        under the diffraction sheen, the etched lines and the printed top layer, so the reflections pass over them."""
        px = self.px
        # colour cycle: three 6 s legs, each eased
        phase = (t % 18.0) / 18.0
        leg = min(2, int(phase * 3))
        f = EASE_IN_OUT(phase * 3 - leg)
        face = Image.blend(self._face[leg], self._face[(leg + 1) % 3], f)
        disc = _over(face, self._silver)
        if beads:
            k = px / UNITS
            for x, y, r in beads:
                sprite = _bead_sprite(max(2, round(r * k)))
                disc.alpha_composite(sprite, (round(x * k - sprite.width / 2), round(y * k - sprite.height / 2)))
        # diffraction: the whole group turns once every 8 s counterclockwise, the sheen sways inside it
        shimmer = (t % 5.4) / 5.4
        if shimmer < .45:
            e = EASE_IN_OUT(shimmer / .45)
            angle, opacity = -12 + 28 * e, .48 + .46 * e
        else:
            e = EASE_IN_OUT((shimmer - .45) / .55)
            angle, opacity = 16 - 28 * e, .94 - .46 * e
        group = _turn_twice(self._sheen, -angle, self._sheen_center, 360.0 * (t % 8.0) / 8.0, (px / 2, px / 2))
        disc = screen_over(disc, group, opacity)
        # etched lines pulse in 6 s
        pulse = (t % 6.0) / 6.0
        if pulse < .46:
            e = .68 + (.91 - .68) * EASE_IN_OUT(pulse / .46)
        elif pulse < .62:
            e = .91 + (.56 - .91) * EASE_IN_OUT((pulse - .46) / .16)
        else:
            e = .56 + (.68 - .56) * EASE_IN_OUT((pulse - .62) / .38)
        disc = screen_over(disc, self._etched, e)
        return _over(disc, self._top)


def _turn_twice(img: Image.Image, first: float, first_center, second: float, second_center) -> Image.Image:
    """img.rotate(first, first_center).rotate(second, second_center) in a single pass (angles counterclockwise degrees)."""
    def inverse(angle, c):  # output -> input as (a, b, c, d, e, f)
        r = math.radians(angle)
        cs, sn = math.cos(r), math.sin(r)
        return (cs, -sn, c[0] - cs * c[0] + sn * c[1], sn, cs, c[1] - sn * c[0] - cs * c[1])

    a2, b2, c2, d2, e2, f2 = inverse(second, second_center)  # group: output -> intermediate
    a1, b1, c1, d1, e1, f1 = inverse(first, first_center)    # sheen: intermediate -> source
    coeffs = (a1 * a2 + b1 * d2, a1 * b2 + b1 * e2, a1 * c2 + b1 * f2 + c1,
              d1 * a2 + e1 * d2, d1 * b2 + e1 * e2, d1 * c2 + e1 * f2 + f1)
    return img.transform(img.size, Image.AFFINE, coeffs, Image.BILINEAR)


def _solid(size: int, color: str) -> Image.Image:
    return Image.new("RGBA", (size, size), _hex(color) + (255,))


def _over(base: Image.Image, layer: Image.Image) -> Image.Image:
    out = base.copy()
    out.alpha_composite(layer)
    return out


# ---- putting the plane on screen -----------------------------------------------------------

def _solve(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col and m[col][col]:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] for i in range(n)]


def project(x: float, y: float, z: float, pitch: float, yaw: float, scale: float, persp: float):
    """A point of the disc plane (relative to its centre) to screen offsets: rotateX(pitch) rotateY(yaw), then the
    zoom on x and y, then CSS perspective."""
    p, q = math.radians(pitch), math.radians(yaw)
    x1, y1, z1 = x * math.cos(q) + z * math.sin(q), y, -x * math.sin(q) + z * math.cos(q)
    y2, z2 = y1 * math.cos(p) - z1 * math.sin(p), y1 * math.sin(p) + z1 * math.cos(p)
    f = persp / max(persp - z2, 1e-6)
    return x1 * scale * f, y2 * scale * f, f


def plane_coeffs(src_size: int, face_width: float, center: Tuple[float, float], pitch: float, yaw: float,
                 spin: float = 0.0, z: float = 17.0, scale: float = 1.0, persp: float = 1650.0,
                 origin: Tuple[float, float] = (0.0, 0.0)):
    """PIL PERSPECTIVE coefficients that draw a square source image (the disc plane, `face_width` pixels across on
    screen before tilt) at `center`, with tilt, face spin (degrees, clockwise positive), height `z` of the face above the
    tilt plane, zoom `scale` and perspective. Screen positions are given relative to `origin`."""
    a = math.radians(spin)
    pairs = []
    for sx, sy in [(0, 0), (src_size, 0), (src_size, src_size), (0, src_size)]:
        u = (sx / src_size - 0.5) * face_width
        v = (sy / src_size - 0.5) * face_width
        ux, uy = u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)
        dx, dy, _ = project(ux, uy, z, pitch, yaw, scale, persp)
        pairs.append(((center[0] + dx - origin[0], center[1] + dy - origin[1]), (sx, sy)))
    rows, rhs = [], []
    for (X, Y), (sx, sy) in pairs:  # screen -> source
        rows.append([X, Y, 1, 0, 0, 0, -X * sx, -Y * sx]); rhs.append(sx)
        rows.append([0, 0, 0, X, Y, 1, -X * sy, -Y * sy]); rhs.append(sy)
    return tuple(_solve(rows, rhs)), [p[0] for p in pairs]


def to_source(coeffs, x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f, g, h = coeffs
    w = g * x + h * y + 1
    return (a * x + b * y + c) / w, (d * x + e * y + f) / w


def draw_plane(canvas: Image.Image, src: Image.Image, face_width: float, center, pitch, yaw, spin=0.0, z=17.0,
               scale=1.0, persp=1650.0) -> Tuple:
    """Draw the plane onto `canvas` (RGBA, alpha-composited). Returns the coefficients used (screen -> source)."""
    W, H = canvas.size
    coeffs, corners = plane_coeffs(src.width, face_width, center, pitch, yaw, spin, z, scale, persp)
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, y0 = max(0, int(math.floor(min(xs)))), max(0, int(math.floor(min(ys))))
    x1, y1 = min(W, int(math.ceil(max(xs)))), min(H, int(math.ceil(max(ys))))
    if x1 <= x0 or y1 <= y0:
        return coeffs
    local, _ = plane_coeffs(src.width, face_width, center, pitch, yaw, spin, z, scale, persp, origin=(x0, y0))
    patch = src.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, local, Image.BILINEAR)
    canvas.alpha_composite(patch, (x0, y0))
    return coeffs


# ---- beads ---------------------------------------------------------------------------------

LANES = [197, 216, 205, 224, 194, 213, 203]
CYCLE_SECONDS = 4.8
FALL_SHARE = 0.34


def _travel_angle(phase: float) -> float:
    if phase < FALL_SHARE:
        fall = phase / FALL_SHARE
        return math.pi * (0.22 * fall + 0.78 * fall ** 1.85)
    lift = (phase - FALL_SHARE) / (1 - FALL_SHARE)
    return math.pi * (2 - (1 - lift) ** 1.6)


def bead_positions(t: float, downhill: float) -> List[Tuple[float, float, float]]:
    """(x, y, radius) of each bead in art units."""
    out = []
    for index, lane in enumerate(LANES):
        phase = (t / CYCLE_SECONDS + index / len(LANES)) % 1
        angle = downhill - math.pi + _travel_angle(phase)
        out.append((CENTER + math.cos(angle) * lane, CENTER + math.sin(angle) * lane, 5.5 + (index % 3) * 0.9))
    return out


def downhill_angle(pitch: float, yaw: float) -> float:
    """Which way is down on the tilted disc, as the reference derives it from the tilt matrix."""
    p, q = math.radians(pitch), math.radians(yaw)
    return math.atan2(math.cos(p), math.sin(p) * math.sin(q))


_sprite_cache: Dict[int, Image.Image] = {}


def _bead_sprite(radius_px: int) -> Image.Image:
    if radius_px in _sprite_cache:
        return _sprite_cache[radius_px]
    ss = 4
    r = radius_px * ss
    size = (radius_px * 2 + 6) * ss
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    c = size / 2
    sh = (c + 1.5 * ss * radius_px / 5.5, c + 2 * ss * radius_px / 5.5)
    d.ellipse((sh[0] - r - ss, sh[1] - r - ss, sh[0] + r + ss, sh[1] + r + ss), fill=(0x68, 0x89, 0xa3, 0x62))
    shine = radial_gradient(2 * r, [(0.0, _rgba("#ffffff")), (.32, _rgba("#e4f3f7")), (.7, _rgba("#94a2b3")), (1.0, _rgba("#66839b"))])
    shine = shine.resize((2 * r, 2 * r))
    # light comes from the upper left: shift the highlight by moving the gradient inside the circle
    big = Image.new("RGBA", (2 * r, 2 * r))
    big.paste(shine, (round(-0.35 * r * 0.5), round(-0.4 * r * 0.5)))
    mask = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
    img.paste(big, (round(c - r), round(c - r)), mask)
    img = img.resize((size // ss, size // ss), Image.LANCZOS)
    _sprite_cache[radius_px] = img
    return img


def plane_beads(t: float, pitch: float, yaw: float, spin: float, frozen_downhill=None) -> List[Tuple[float, float, float]]:
    """Bead (x, y, radius) in the disc plane, in art units, for `DiscArt.flat(t, beads)`.

    The beads roll on the tilted disc and do not turn with the printed face, so their positions are turned back by the
    face spin (degrees, clockwise positive, as `draw_plane` takes it): once the plane is spun they land where the roll
    puts them. Perspective and tilt then come from the same plane transform as the face, which keeps them inside the disc."""
    down = frozen_downhill if frozen_downhill is not None else downhill_angle(pitch, yaw)
    a = math.radians(spin)
    out = []
    for x, y, r in bead_positions(t, down):
        dx, dy = x - CENTER, y - CENTER
        out.append((CENTER + dx * math.cos(a) + dy * math.sin(a), CENTER - dx * math.sin(a) + dy * math.cos(a), r))
    return out
