#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""
Same-moment comparison of port menu captures against Reference Emulator (PCSX2).
Validates both palette phase (blue/cyan vs green/lime) and layer object order
(ensuring 3D fan does not overwrite the emblem text ring due to depth ties).

Usage:
    python tools/runtime/check_menu_parity.py [--port-frame <path_to_present_N.bmp>]
"""

import argparse
import sys
from pathlib import Path
import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
REF_PATH = REPO / "private/tools/pcsx2/snaps/The King of Fighters XI_SLUS-21687_20261113231233.png"

def as_rgb_frame(image):
    if isinstance(image, (str, Path)):
        image = Image.open(image)
    return np.asarray(image.convert("RGB").resize((640, 448)), dtype=np.uint8)

def check_parity(port_frame_path, ref_frame_path=REF_PATH):
    if not Path(port_frame_path).is_file():
        print(f"RED setup: port frame {port_frame_path} not found")
        return 2
    if not Path(ref_frame_path).is_file():
        print(f"RED setup: reference frame {ref_frame_path} not found")
        return 2

    ref = as_rgb_frame(ref_frame_path)
    port = as_rgb_frame(port_frame_path)

    # 1. Palette phase check in fan region (y:200-300, x:350-450)
    ref_fan_rgb = ref[200:300, 350:450].mean(axis=(0, 1))
    port_fan_rgb = port[200:300, 350:450].mean(axis=(0, 1))

    ref_phase = "CYAN/BLUE" if ref_fan_rgb[2] > ref_fan_rgb[0] else "GREEN/LIME"
    port_phase = "CYAN/BLUE" if port_fan_rgb[2] > port_fan_rgb[0] else "GREEN/LIME"

    if ref_phase != port_phase:
        print(f"RED PALETTE_PHASE: port phase {port_phase} != reference {ref_phase}")
        print(f"  port fan RGB: {port_fan_rgb.round(1)} vs ref: {ref_fan_rgb.round(1)}")
        return 1

    # 2. Layer object order check: Text ring vs 3D fan
    # In reference, text ring is in front of the fan.
    # At coordinates (460..474, 90), reference has text ring border (dark grey, < 150).
    # When fan overwrites text ring due to depth precision tie, pixels become white fan (> 240, > 240, > 240).
    ring_overlap_ref = ref[90, 460:475]
    ring_overlap_port = port[90, 460:475]

    overwritten = (np.all(ring_overlap_port > 240, axis=-1) & np.any(ring_overlap_ref < 150, axis=-1)).sum()

    if overwritten > 0:
        print(f"RED LAYER_ORDER: text ring covered by 3D fan ({overwritten} text ring pixels overwritten by fan)")
        print(f"  sample port pixel (460, 90): {[int(x) for x in ring_overlap_port[0]]} (expected text ring <= 150)")
        print(f"  sample ref pixel  (460, 90): {[int(x) for x in ring_overlap_ref[0]]}")
        return 1

    print("GREEN menu parity: palette phase matches reference AND layer object order preserved")
    print(f"  palette: {port_phase} (RGB {port_fan_rgb.round(1)})")
    print("  layer order: text ring visible in front of fan (0 overwritten pixels)")
    return 0

def find_latest_menu_frame():
    # Look under private/scratch/diag and private/scratch/i12 for latest loop_*
    roots = [REPO / "private/scratch/diag", REPO / "private/scratch/i12"]
    loop_dirs = []
    for r in roots:
        if r.is_dir():
            loop_dirs.extend([d for d in r.glob("loop_*") if d.is_dir()])
    loop_dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    for ld in loop_dirs:
        for f in [248, 247, 249, 246, 250]:
            p = ld / f"present_{f}.bmp"
            if p.is_file():
                return p
        for c in sorted(ld.glob("present_*.bmp"), key=lambda p: int(p.stem.split("_")[1])):
            im = Image.open(c)
            arr = np.asarray(im)
            if arr.shape[0] >= 448 and arr.shape[1] >= 640:
                orange = (arr[6:56, 14:318, 0] > 200) & (arr[6:56, 14:318, 1] > 110) & (arr[6:56, 14:318, 2] < 120)
                if orange.sum() > 2500:
                    return c
    return None

def main():
    parser = argparse.ArgumentParser(description="Check menu parity against reference PCSX2 capture")
    parser.add_argument("--port-frame", type=Path, default=None, help="Path to port present_N.bmp frame")
    parser.add_argument("--ref-frame", type=Path, default=REF_PATH, help="Path to reference PNG frame")
    args = parser.parse_args()

    port_frame = args.port_frame
    if port_frame is None:
        port_frame = find_latest_menu_frame()

    if port_frame is None or not Path(port_frame).is_file():
        print("RED setup: no port menu frame found")
        return 2

    return check_parity(port_frame, args.ref_frame)

if __name__ == "__main__":
    sys.exit(main())
