# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Bake the launcher disc into PNG layers for the native (C++/OpenGL) launcher.

The disc art is drawn by `tools/launcher/ui/disc.py` from the numbers of the original vector artwork. The native
launcher does not run Python: it loads these layers once and lets the graphics card combine, tilt and spin them every
frame. Nothing here comes from the game disc.

    python tools/launcher-native/bake_disc.py <output folder> [--px 2048]
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.launcher.ui.disc import DiscArt  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--px", type=int, default=2048, help="side of each layer in pixels (default 2048)")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    art = DiscArt(px=args.px, ss=2)
    layers = {f"face{i}": img for i, img in enumerate(art._face)}
    layers.update(silver=art._silver, sheen=art._sheen, etched=art._etched, top=art._top)
    for name, img in layers.items():
        img.save(args.out / f"{name}.png", compress_level=3)
    meta = {"px": args.px, "units": 560.0, "sheen_center": [art._sheen_center[0] / args.px, art._sheen_center[1] / args.px]}
    (args.out / "disc.json").write_text(json.dumps(meta, indent=2))
    print(f"baked {len(layers)} layers of {args.px} px into {args.out} in {time.perf_counter() - start:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
