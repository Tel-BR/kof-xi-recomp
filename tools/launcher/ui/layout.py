# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Window geometry shared by the screens: the stage, the framed field and the viewport-based sizes of the V2 CSS."""

from dataclasses import dataclass
from typing import Tuple

from .draw import clamp

MIN_WIDTH, MIN_HEIGHT = 861, 610   # desktop layouts only; below 861 px the reference switches to stacked layouts


@dataclass(frozen=True)
class Metrics:
    """Sizes for a window of `width` x `height` pixels. `vw`/`vh` are the CSS viewport units (1% of the window)."""
    width: int
    height: int

    @property
    def vw(self) -> float:
        return self.width / 100.0

    @property
    def vh(self) -> float:
        return self.height / 100.0

    @property
    def stage(self) -> Tuple[float, float, float, float]:
        """x, y, w, h of the stage: up to 1180 px wide, `clamp(610px, 100dvh - 40px, 920px)` high, centred."""
        w = min(1180.0, self.width - 40.0)
        h = clamp(610.0, self.height - 40.0, 920.0)
        return (self.width - w) / 2, (self.height - h) / 2, w, h

    @property
    def field(self) -> Tuple[float, float, float, float]:
        """x, y, w, h of the white inset field: 4.8% from the top and bottom, 3.75% from the sides of the stage."""
        sx, sy, sw, sh = self.stage
        return sx + 0.0375 * sw, sy + 0.048 * sh, sw * (1 - 0.075), sh * (1 - 0.096)

    @property
    def small_text(self) -> float:      # ISO and music rows: clamp(12px, 1.45vw, 17px)
        return clamp(12, 1.45 * self.vw, 17)

    @property
    def action_height(self) -> float:   # clamp(40px, 6.8vh, 61px)
        return clamp(40, 6.8 * self.vh, 61)

    @property
    def action_text(self) -> float:     # clamp(17px, 3.9vw, 50px)
        return clamp(17, 3.9 * self.vw, 50)

    @property
    def banner_text(self) -> float:     # clamp(17px, 4.65vw, 61px)
        return clamp(17, 4.65 * self.vw, 61)

    @property
    def title_text(self) -> float:      # Options and controls banners: clamp(18px, 4.15vw, 52px)
        return clamp(18, 4.15 * self.vw, 52)

    @property
    def heading_text(self) -> float:    # clamp(19px, 2.55vw, 31px)
        return clamp(19, 2.55 * self.vw, 31)

    @property
    def header_height(self) -> float:   # clamp(82px, 16vh, 148px)
        return clamp(82, 16 * self.vh, 148)

    @property
    def back_height(self) -> float:     # clamp(36px, 6vh, 58px)
        return clamp(36, 6 * self.vh, 58)
