# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""System fonts for the launcher: Arial Black, Arial and Segoe UI (no font file is shipped)."""

import functools
from pathlib import Path

from PIL import ImageFont

_WINDOWS = Path("C:/Windows/Fonts")
_CANDIDATES = {
    "black": ["ariblk.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "bold": ["arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "arial": ["arial.ttf", "DejaVuSans.ttf"],
    "segoe": ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"],
    "segoe-bold": ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "mono": ["consola.ttf", "DejaVuSansMono.ttf"],
}
_SEARCH = [_WINDOWS, Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/dejavu"), Path("/Library/Fonts")]


@functools.lru_cache(maxsize=256)
def font(kind: str, size: float):
    """A font of the family `kind` ("black", "bold", "arial", "segoe", "segoe-bold", "mono") at `size` pixels."""
    size = max(1, round(size))
    for name in _CANDIDATES[kind]:
        for folder in _SEARCH:
            path = folder / name
            if path.is_file():
                return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)
