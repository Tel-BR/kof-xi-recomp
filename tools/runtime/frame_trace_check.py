#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Acceptance run for the frame boundary and input latch (ticket #31, parent #6).

Runs the real runtime several times on the same power-on ``.p2m2`` replay, each time with
``DOD_FRAME_TRACE`` pointing at a fresh file, and compares ``digest_runtime_trace`` across the runs.
Equal digests mean the injected input and the pad reads per frame repeated exactly.

It starts the game window, so take ``private/locks/runtime.lock`` first (docs/agents/parallel-work.md).
``DOD_FRAME_DETERMINISTIC=1`` is set by default: without it the wall-clock catch-up in the scheduler moves
the cycle of each vsync with host speed and the read counts differ between runs
(docs/agents/frame-boundary-input-contract.md). Pass ``--normal`` to measure that default behaviour.

Usage: python -m tools.runtime.frame_trace_check --replay private/tools/pcsx2/<file>.p2m2 --frames 3000
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from tools.runtime.frame_input import digest_runtime_trace

REPO = Path(__file__).resolve().parents[2]
RUN_NATIVE = REPO / "tools/runtime/run_native.py"


def compare(digests):
    """Return (all_equal, text). ``digests`` is a list of hex strings in run order."""
    if len(digests) < 2:
        return False, "need at least two runs to compare"
    equal = len(set(digests)) == 1
    lines = [f"run {i + 1}: {d}" for i, d in enumerate(digests)]
    lines.append("MATCH: identical digests" if equal else "MISMATCH: the runs differ")
    return equal, "\n".join(lines)


def run_once(replay, frames, trace, deterministic, timeout):
    trace.parent.mkdir(parents=True, exist_ok=True)
    if trace.exists():
        trace.unlink()
    env = dict(os.environ, DOD_FRAME_TRACE=str(trace))
    if deterministic:
        env["DOD_FRAME_DETERMINISTIC"] = "1"
    else:
        env.pop("DOD_FRAME_DETERMINISTIC", None)
    command = [sys.executable, str(RUN_NATIVE), "--replay", str(replay), "--max-frames", str(frames),
               "--timeout", str(timeout)]
    code = subprocess.run(command, cwd=REPO, env=env).returncode
    if code != 0:
        raise SystemExit(f"runtime exited with code {code}")
    return digest_runtime_trace(trace)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", type=Path, required=True, help="power-on PCSX2 .p2m2 recording")
    parser.add_argument("--frames", type=int, default=3000, help="simulated frames per run (default 3000)")
    parser.add_argument("--runs", type=int, default=2, help="independent runs to compare (default 2)")
    parser.add_argument("--out", type=Path, default=Path("private/scratch/frame_trace"),
                        help="folder for the trace files, relative to the repo (default private/scratch/frame_trace)")
    parser.add_argument("--normal", action="store_true", help="do not set DOD_FRAME_DETERMINISTIC")
    parser.add_argument("--timeout", type=float, default=600, help="host seconds allowed per run")
    args = parser.parse_args(argv)
    if args.frames < 1 or args.runs < 2:
        parser.error("--frames must be positive and --runs at least 2")
    out = (REPO / args.out).resolve()
    digests = [run_once(args.replay, args.frames, out / f"trace_run{i + 1}.bin", not args.normal, args.timeout)
               for i in range(args.runs)]
    equal, text = compare(digests)
    print(text)
    return 0 if equal else 1


if __name__ == "__main__":
    sys.exit(main())
