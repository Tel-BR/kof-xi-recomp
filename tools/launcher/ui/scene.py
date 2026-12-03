# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Stacks the launcher picture: neutral background, disc, shade and frame, then the screen on top."""

import math
import threading
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

from PIL import Image

from . import screens
from .disc import DiscArt, UNITS, draw_plane, plane_beads, to_source
from .draw import Surface, rgba
from .layout import Metrics
from .motion import BootMotion, DiscMotion, FACE_SHARE
from .screens import Frame, UiView
from .svgmini import render_svg

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def _tooltip(layer: Surface, ui: UiView, hit) -> None:
    from .draw import text_width
    text = hit.tip
    w = text_width(text, "bold", 12) + 16
    x = min(ui.pointer[0] + 14, layer.size[0] - w - 4)
    y = ui.pointer[1] + 20
    layer.shape((x, y, x + w, y + 22), 4, "#151515f2", "#ffb151", 1)
    layer.text(x + w / 2, y + 11, text, "bold", 12, "#ffffff", "c")


class TextureWorker:
    """Builds the disc texture (DiscArt.flat) on a second thread, so the frame loop only has to place the latest one.

    Pillow does its pixel work outside the interpreter lock, so this really runs beside the drawing of the frame.
    The texture changes slowly (colour cycle, sheen, etched lines), which is why a late texture is not noticeable;
    the tilt and the spin are applied per frame by the plane transform."""

    MIN_INTERVAL = 0.066

    def __init__(self, art: DiscArt):
        self.art = art
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._job = None
        self._result: Optional[Image.Image] = None
        self._alive = True
        threading.Thread(target=self._run, daemon=True).start()

    def request(self, t: float, pitch: float, yaw: float, spin: float) -> None:
        with self._lock:
            self._job = (t, pitch, yaw, spin)
        self._wake.set()

    def latest(self) -> Optional[Image.Image]:
        with self._lock:
            return self._result

    def stop(self) -> None:
        self._alive = False
        self._wake.set()

    def _run(self) -> None:
        while self._alive:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                job, self._job = self._job, None
            if job is None:
                continue
            t, pitch, yaw, spin = job
            began = time.perf_counter()
            flat = self.art.flat(t, plane_beads(t, pitch, yaw, spin))
            with self._lock:
                self._result = flat
            # leave the processor to the frame loop between textures: about 15 textures a second is plenty
            rest = self.MIN_INTERVAL - (time.perf_counter() - began)
            if rest > 0:
                time.sleep(rest)


class Scene:
    """Renders frames. Heavy, size-dependent layers are cached and rebuilt only when their inputs change.

    The disc is drawn at a fraction `quality` of the window size and scaled up (it is a soft picture); the fraction
    follows the time the frames take, so slow computers keep a smooth motion."""

    def __init__(self, art: Optional[DiscArt] = None, threaded: bool = False):
        self.art = art
        self.threaded = threaded
        self._worker: Optional[TextureWorker] = None
        self.quality = 1.0
        self._spent = 0.0
        self._frames = 0
        self._overlay_key = None
        self._overlay: Optional[Image.Image] = None
        self._small: Dict[Tuple[int, int, float], Image.Image] = {}
        self._drawn_at = 1.0
        self._base: Dict[Tuple[int, int], Image.Image] = {}
        self._mid: Dict[Tuple[int, int, bool], Image.Image] = {}
        self._ui_key = None
        self._ui_frame: Optional[Frame] = None
        self.frame: Optional[Frame] = None
        self._coeffs = None
        self.disc_size = 640

    # -- cached layers ----------------------------------------------------------------------

    def base(self, m: Metrics) -> Image.Image:
        key = (m.width, m.height)
        if key not in self._base:
            self._base.clear()
            sx, sy, sw, sh = m.stage
            fx, fy, fw, fh = m.field
            img = Image.new("RGBA", key, (8, 8, 8, 255))                       # shell black #080808
            field = Image.new("RGBA", (round(fw), round(fh)), (255, 255, 255, 255))  # white inset
            art = render_svg(ASSETS / "kof-menu-bg.svg", round(sw), round(sh), "slice", ss=1)
            art = art.crop((round(fx - sx), round(fy - sy), round(fx - sx + fw), round(fy - sy + fh)))
            art.putalpha(art.getchannel("A").point(lambda v: round(v * 0.72)))   # .window-art opacity
            field.alpha_composite(art)
            img.alpha_composite(field, (round(fx), round(fy)))
            self._base[key] = img
        return self._base[key]

    def mid(self, m: Metrics, settings: bool) -> Image.Image:
        """Black 50% between the stage and the frame, the 2 px #ffb151 border, the 66% shade inside the frame on the settings
        screens, and the shell around the stage (opaque, so the disc is clipped to the stage like in the reference)."""
        key = (m.width, m.height, settings)
        if key not in self._mid:
            for old in [k for k in self._mid if k[:2] != key[:2]]:
                del self._mid[old]
            fx, fy, fw, fh = (round(v) for v in m.field)
            sx, sy, sw, sh = (round(v) for v in m.stage)
            layer = Image.new("RGBA", (m.width, m.height), (8, 8, 8, 255))               # the shell is not part of the stage
            layer.paste(Image.new("RGBA", (sw, sh), rgba("#00000080")), (sx, sy))        # outside the frame: black 50%
            inside = Image.new("RGBA", (fw, fh), rgba("#000000a8") if settings else (0, 0, 0, 0))
            layer.paste(inside, (fx, fy))
            s = Surface((m.width, m.height))
            s.shape((fx, fy, fx + fw, fy + fh), 0, None, "#ffb151", 2)
            layer.alpha_composite(s.img)
            self._mid[key] = layer
        return self._mid[key]

    # -- the screen layer ---------------------------------------------------------------------

    def screen(self, m: Metrics, state, ui: UiView) -> Frame:
        """The UI frame for the current view; rebuilt only when what it shows changed."""
        key = self._key(m, state, ui)
        if key != self._ui_key or self._ui_frame is None:
            draw = {"home": screens.draw_home, "options": screens.draw_options,
                    "controls": screens.draw_controls, "boot": screens.draw_boot}[state.view]
            self._ui_frame = draw(m, state, ui)
            self._ui_key = key
        return self._ui_frame

    @staticmethod
    def _key(m: Metrics, state, ui: UiView):
        bindings = tuple((k, tuple(v)) for k, v in sorted(state.bindings.items())) if state.view == "controls" else ()
        boot = state.boot
        return (m.width, m.height, state.view, ui.hover, ui.focus, ui.scroll, ui.show_logs, bindings, state.capture,
                state.iso_text, state.music.enabled, state.status, state.status_is_error, state.boot_failure,
                round(ui.progress_shown), int(boot.elapsed) if boot is not None else -1,
                boot.progress.stage if boot is not None else -2,
                boot.progress.label if boot is not None else "", boot.state if boot is not None else "",
                len(boot.log_lines) if (boot is not None and ui.show_logs) else 0)

    # -- one frame ------------------------------------------------------------------------------

    def scaled_base(self, m: Metrics, q: float) -> Image.Image:
        """The background at the disc quality (cached): the disc is composed at this size, then scaled to the window."""
        if q >= 0.999:
            return self.base(m)
        key = (m.width, m.height, round(q, 2))
        if key not in self._small:
            self._small.clear()
            self._small[key] = self.base(m).resize((max(2, round(m.width * q)), max(2, round(m.height * q))), Image.BILINEAR)
        return self._small[key]

    def render(self, m: Metrics, state, ui: UiView, motion: DiscMotion, boot: Optional[BootMotion], t: float) -> Image.Image:
        q = self.quality if self.art is not None else 1.0
        canvas = self.scaled_base(m, q).copy()
        if self.art is not None:
            self._draw_disc(canvas, m, state, motion, boot, t, q)
        image = canvas.convert("RGB")           # the picture below the screen is opaque: no alpha work from here on
        if q < 0.999:
            image = image.resize((m.width, m.height), Image.BILINEAR)
        frame = self.screen(m, state, ui)
        self.frame = frame
        settings = state.view in ("options", "controls")
        key = (id(frame), settings, m.width, m.height)
        if key != self._overlay_key:  # shade, frame and screen are one picture until the screen changes
            self._overlay = self.mid(m, settings).copy()
            self._overlay.alpha_composite(frame.layer.img)
            self._overlay_key = key
        image.paste(self._overlay, (0, 0), self._overlay)
        hovered = next((h for h in reversed(frame.hits) if h.id == ui.hover), None)
        if hovered is not None and not hovered.enabled and hovered.tip:
            tip = Surface((m.width, m.height))
            _tooltip(tip, ui, hovered)
            image.paste(tip.img, (0, 0), tip.img)
        return image

    def render_timed(self, *args) -> Image.Image:
        """render() plus the quality control: a frame that takes long lowers the disc resolution, a quick one raises it."""
        start = time.perf_counter()
        image = self.render(*args)
        self._spent += time.perf_counter() - start
        self._frames += 1
        if self._frames >= 20:
            average = self._spent / self._frames
            if average > 0.045 and self.quality > 0.45:
                self.quality = max(0.45, self.quality - 0.1)
            elif average < 0.026 and self.quality < 1.0:
                self.quality = min(1.0, self.quality + 0.05)
            self._spent, self._frames = 0.0, 0
        return image

    def close(self) -> None:
        if self._worker is not None:
            self._worker.stop()

    def _texture(self, t, pitch, yaw, spin) -> Image.Image:
        if not self.threaded:
            return self.art.flat(t, plane_beads(t, pitch, yaw, spin))
        if self._worker is None or self._worker.art is not self.art:
            self._worker = TextureWorker(self.art)
        self._worker.request(t, pitch, yaw, spin)
        flat = self._worker.latest()
        if flat is None:  # the first frame has nothing to show yet: build it here once
            flat = self.art.flat(t, plane_beads(t, pitch, yaw, spin))
        return flat

    def _draw_disc(self, canvas: Image.Image, m: Metrics, state, motion: DiscMotion, boot: Optional[BootMotion],
                   t: float, q: float) -> None:
        sx, sy, sw, sh = m.stage
        fx, fy, fw, fh = m.field
        self._drawn_at = q
        if state.view == "boot" and boot is not None:
            g = boot.geometry(sw, sh)
            if not g["visible"]:
                self._coeffs = None
                return
            pitch, yaw, spin = g["pitch"], g["yaw"], boot.spin
            center = (sx + g["x"], sy + g["y"])
            face, scale, depth = g["width"], g["scale"], g["depth"]
        else:
            cx, cy, width = motion.scene_state()
            pitch, yaw, spin = motion.pose()
            center = (fx + cx * fw, fy + cy * fh)
            face, scale, depth = FACE_SHARE * width * fw, 1.0, 17.0
        flat = self._texture(t, pitch, yaw, spin)
        # every length (face, offsets, perspective distance, face height) scales with q, so the picture is the same
        self._coeffs = draw_plane(canvas, flat, face * q, (center[0] * q, center[1] * q), pitch, yaw, spin, depth * q,
                                  scale, 1650.0 * q)

    def disc_hit(self, x: float, y: float) -> bool:
        """Whether a window point is on the printed ring of the disc (not the hole): where the Home drag starts."""
        if self._coeffs is None or self.art is None:
            return False
        q = self._drawn_at
        u, v = to_source(self._coeffs, x * q, y * q)
        c = self.art.px / 2
        r = math.hypot(u - c, v - c) / (self.art.px / UNITS)
        return 42.0 < r < 280.0
