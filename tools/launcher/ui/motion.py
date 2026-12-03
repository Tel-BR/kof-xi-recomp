# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Timing and motion of the launcher disc, ported from the V2 reference (disc-motion.js, boot-disc.js and the CSS
transitions). Pure math: no drawing. Every value follows elapsed time, never the number of frames drawn."""

import math
from typing import Callable, Optional, Tuple


def cubic_bezier(x1: float, y1: float, x2: float, y2: float) -> Callable[[float], float]:
    """CSS cubic-bezier(x1, y1, x2, y2) as a function of progress."""
    def coord(t, a, b):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3

    def ease(x: float) -> float:
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(32):
            mid = (lo + hi) / 2
            if coord(mid, x1, x2) < x:
                lo = mid
            else:
                hi = mid
        return coord((lo + hi) / 2, y1, y2)
    return ease


EASE_SCENE = cubic_bezier(.65, 0, .35, 1)   # disc position and width, 900 ms
EASE_POSE = cubic_bezier(.42, 0, .3, 1)     # tilt blend, 1050 ms
EASE_IN_OUT = cubic_bezier(.42, 0, .58, 1)  # CSS ease-in-out
SCENE_MS, POSE_MS = 900, 1050

HOME_SCENE = (0.845, 0.275, 1.39)           # centre x, centre y (of the field), width (of the field)
HOME_SCENE_COMPACT = (0.79, 0.35, 1.57)     # windows up to 620 px wide
OPTIONS_SCENE = (0.5, 0.5, 0.845)
OPTIONS_POSE = (60.0, -4.0)                 # pitch, yaw
FACE_SHARE = 0.95                           # the disc face is 95% of the scene width


def smooth(phase: float) -> float:
    phase = min(1.0, max(0.0, phase))
    return phase * phase * (3 - 2 * phase)


class Tween:
    """A value that moves to a new target over a fixed time; a new target starts from where it is now."""

    def __init__(self, value: float, duration_ms: float, ease: Callable[[float], float]):
        self._from = self._to = value
        self._start = 0.0
        self._ms = duration_ms
        self._ease = ease

    def value(self, now: float) -> float:
        if self._ms <= 0:
            return self._to
        done = (now - self._start) * 1000 / self._ms
        if done >= 1:
            return self._to
        return self._from + (self._to - self._from) * self._ease(done)

    def to(self, target: float, now: float) -> None:
        if target != self._to:
            self._from, self._start, self._to = self.value(now), now, target

    @property
    def target(self) -> float:
        return self._to

    def jump(self, value: float) -> None:
        self._from = self._to = value


def idle_pose(clock: float) -> Tuple[float, float]:
    """Home tilt (pitch, yaw) in degrees: 10 s ease-in-out legs through 3/-4, 7/5 and -1/-1, back and forth."""
    phase = (clock % 20.0) / 10.0
    if phase > 1:
        phase = 2 - phase
    keys = [(0.0, 3.0, -4.0), (0.55, 7.0, 5.0), (1.0, -1.0, -1.0)]
    for (p0, a0, b0), (p1, a1, b1) in zip(keys, keys[1:]):
        if phase <= p1:
            f = EASE_IN_OUT((phase - p0) / (p1 - p0))
            return a0 + (a1 - a0) * f, b0 + (b1 - b0) * f
    return keys[-1][1], keys[-1][2]


class DiscMotion:
    """The live menu disc: idle tilt and spin, drag, and the move to the centre behind the settings screens."""

    def __init__(self, compact: bool = False, reduced: bool = False):
        self.compact = compact
        self.reduced = reduced
        self.pose_clock = 0.0     # idle tilt time; stops while the disc is held
        self.spin = 0.0           # degrees; the face turns counterclockwise (negative) every 8 s
        self.drag_pitch = 0.0
        self.drag_yaw = 0.0
        self.drag_spin = 0.0
        self._drag: Optional[dict] = None
        self.options = Tween(0.0, POSE_MS, EASE_POSE)    # blend of the full home pose into the settings pose
        self.scene = Tween(0.0, SCENE_MS, EASE_SCENE)    # 0 home .. 1 settings position
        self.now = 0.0

    @property
    def dragging(self) -> bool:
        return self._drag is not None

    def set_settings(self, showing: bool, now: float) -> None:
        target = 1.0 if showing else 0.0
        if self.reduced:  # no travel: settle at once
            self.options.jump(target)
            self.scene.jump(target)
        else:
            self.options.to(target, now)
            self.scene.to(target, now)

    def advance(self, dt: float, now: float) -> None:
        self.now = now
        if self._drag is None and not self.reduced:
            self.pose_clock += dt
            self.spin = (self.spin - 45.0 * dt) % 360.0  # 360 degrees in 8 s

    def scene_state(self):
        """(centre x, centre y, scene width) as fractions of the field."""
        home = HOME_SCENE_COMPACT if self.compact else HOME_SCENE
        f = self.scene.value(self.now)
        return tuple(h + (o - h) * f for h, o in zip(home, OPTIONS_SCENE))

    def pose(self) -> Tuple[float, float, float]:
        """(pitch, yaw, face spin) in degrees."""
        mix = self.options.value(self.now)
        pitch, yaw = idle_pose(0.0 if self.reduced else self.pose_clock)
        home = 1 - mix
        pitch = (pitch + self.drag_pitch) * home + OPTIONS_POSE[0] * mix
        yaw = (yaw + self.drag_yaw) * home + OPTIONS_POSE[1] * mix
        return pitch, yaw, self.spin + self.drag_spin

    # -- drag (Home only) ------------------------------------------------------------------

    def begin_drag(self, x: float, y: float) -> None:
        self._drag = dict(x=x, y=y, pitch=self.drag_pitch, yaw=self.drag_yaw, spin=self.drag_spin)

    def drag_to(self, x: float, y: float) -> None:
        if self._drag is None:
            return
        d = self._drag
        dx, dy = x - d["x"], y - d["y"]
        self.drag_pitch = min(24.0, max(-30.0, d["pitch"] - dy * 0.21))
        self.drag_yaw = min(30.0, max(-30.0, d["yaw"] + dx * 0.13))
        self.drag_spin = (d["spin"] + dx * 0.65) % 360.0

    def end_drag(self) -> None:
        self._drag = None


# ---- Startup (Play Offline) -----------------------------------------------------------------

SEATED_PITCH, SEATED_YAW = 60.0, -4.0
INTRO_MS = 1150
APERTURE_RATIO = 84 / 560   # the aperture is 42 units across a 560 unit face


def aperture_foreshortening() -> float:
    return math.cos(math.radians(SEATED_PITCH)) * math.cos(math.radians(SEATED_YAW))


def boot_geometry(position: float, intro: float, width: float, height: float, initial: dict) -> dict:
    """Where the startup disc is for a given progress `position` (0..1) and `intro` phase (0..1).
    `initial` has the Home pose it starts from: x, y (fractions of the window), width (fraction), pitch, yaw."""
    centre = smooth(min(1.0, intro / 0.74))
    initial_width = width * initial["width"]
    seated_width = min(width * 0.78, height * 0.97)
    disc_width = initial_width + (seated_width - initial_width) * centre
    projected = seated_width * APERTURE_RATIO
    coverage = 1.05 / aperture_foreshortening()
    final_scale = coverage * math.hypot(width, height) / projected
    scale = final_scale ** (position ** 1.55)
    tilt = smooth(min(1.0, intro / 0.64))  # tilt reaches the seated pose by 64% of the intro and keeps it
    return dict(
        x=(initial["x"] + (0.5 - initial["x"]) * centre) * width,
        y=(initial["y"] + (0.5 - initial["y"]) * centre) * height,
        width=disc_width,
        scale=scale,
        pitch=initial["pitch"] + (SEATED_PITCH - initial["pitch"]) * tilt,
        yaw=initial["yaw"] + (SEATED_YAW - initial["yaw"]) * tilt,
        depth=17.0 * (1 - centre),   # the face offset goes away as the disc seats, so the zoom follows the hole
        visible=position < 1.0,
    )


class BootMotion:
    """Progress-driven startup motion: eases toward the measured progress and spins faster as it nears 100%."""

    FIRST_SPEED = 135.0
    TOP_SPEED = 1262.5

    def __init__(self, initial: dict, start_angle: float = 0.0, reduced: bool = False):
        self.initial = initial
        self.reduced = reduced
        self.target = 0.0      # measured progress, 0..1
        self.position = 0.0    # eased progress
        self.spin = start_angle
        self.elapsed = 0.0

    def set_progress(self, percent: float) -> None:
        self.target = max(self.target, min(1.0, percent / 100.0))

    def advance(self, dt: float) -> None:
        dt = min(dt, 0.12)
        self.elapsed += dt
        if self.reduced:  # no travel, no spinning, no zoom: the state shows in the progress panel
            self.position = 0.0
            return
        intro = min(1.0, self.elapsed * 1000 / INTRO_MS)
        engagement = smooth(max(0.0, (intro - 0.66) / 0.34))
        desired = self.target * engagement
        self.position += (desired - self.position) * (1 - math.exp(-8 * dt))
        if abs(desired - self.position) < 0.0005:
            self.position = desired
        settling = 45.0 - 23.0 * smooth(min(1.0, intro / 0.66))
        running = self.FIRST_SPEED + (self.TOP_SPEED - self.FIRST_SPEED) * self.position ** 2.55
        speed = settling + (running - settling) * engagement
        self.spin = (self.spin - speed * dt) % 360.0

    def geometry(self, width: float, height: float) -> dict:
        if self.reduced:
            seated = dict(self.initial, pitch=SEATED_PITCH, yaw=SEATED_YAW)
            g = boot_geometry(0.0, 1.0, width, height, seated)
            g["visible"] = self.target < 1.0
            return g
        intro = min(1.0, self.elapsed * 1000 / INTRO_MS)
        return boot_geometry(self.position, intro, width, height, self.initial)
