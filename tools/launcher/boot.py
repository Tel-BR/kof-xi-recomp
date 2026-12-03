# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Starting the runner and following its startup from what it prints.

The runner's output goes to two log files (like run_game.bat does), not to pipes, so the game keeps
logging after the launcher lets go. The launcher reads those files as they grow and turns the lines
it recognises into a stage and a percentage.

Signals seen in real runner traces (private/fixer-port/play_out.txt and play_err.txt):
  stdout   "Initializing raylib"
  stderr   "[vu1]", "[pcsx2-gs] renderer", "[display]", "[gamepad]", "[ps2xIOP] ... loaded IRX id=1..7",
           "[cd] EE read ..." (repeated for the whole boot)
Disc reads only show that the game is busy. There is no validated "main menu is up" line yet, so
MENU_READY is None: progress holds below 100% until a verified signal is set (issue #22).
"""

import os
import re
import subprocess
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Deque, List, Optional

from .runtime import RuntimeLayout, make_launch_plan

STAGES = ["Graphics engine", "System modules", "Game disc", "Main menu"]
MENU_READY: Optional[str] = None  # regex for the validated main-menu line; None until it is observed

_ENGINE = [  # (line contains, percent)
    ("Initializing raylib", 8), ("[vu1]", 15), ("[pcsx2-gs] renderer", 21), ("[display]", 25), ("[gamepad]", 29),
]
_IRX = re.compile(r"loaded IRX id=(\d+)")
_DISC_START, _DISC_STEP, _DISC_CAP = 72.0, 0.15, 90


@dataclass(frozen=True)
class BootProgress:
    stage: int      # -1 nothing yet, 0..3 the active stage, 4 when everything is done
    percent: int
    label: str


def _label(stage: int) -> str:
    if stage < 0:
        return "Preparing to start"
    return "Main menu ready" if stage >= len(STAGES) else STAGES[stage]


class ProgressTracker:
    def __init__(self, menu_ready: Optional[str] = MENU_READY):
        self._menu = re.compile(menu_ready) if menu_ready else None
        self._stage = -1
        self._percent = 0.0
        self._reads = 0
        self.ready = False

    @property
    def progress(self) -> BootProgress:
        return BootProgress(self._stage, int(self._percent), _label(self._stage))

    def _reach(self, stage: int, percent: float) -> None:
        self._stage = max(self._stage, stage)
        self._percent = max(self._percent, percent)

    def feed(self, line: str) -> bool:
        """Take one runner line. Returns True when the stage or percentage changed."""
        before = (self._stage, int(self._percent))
        text = line.strip()
        if self._menu is not None and self._menu.search(text):
            self.ready = True
            self._reach(len(STAGES), 100)
        elif "[cd] EE read" in text:
            self._reads += 1
            self._reach(2, min(_DISC_CAP, _DISC_START + _DISC_STEP * self._reads))
        else:
            match = _IRX.search(text)
            if match and 1 <= int(match.group(1)) <= 7:
                self._reach(1, 34 + 4 * (int(match.group(1)) - 1))
            else:
                for needle, percent in _ENGINE:
                    if needle in text:
                        self._reach(0, percent)
                        break
        return (self._stage, int(self._percent)) != before


class LogTailer:
    """Complete new lines of a growing file. A missing file is just empty for now."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._offset = 0
        self._partial = b""

    def read_lines(self) -> List[str]:
        try:
            with open(self.path, "rb") as f:
                f.seek(self._offset)
                data = f.read()
        except OSError:
            return []
        self._offset += len(data)
        pieces = (self._partial + data).split(b"\n")
        self._partial = pieces.pop()
        return [p.rstrip(b"\r").decode("utf-8", errors="replace") for p in pieces]


def _kill_tree(process) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass  # nothing more to do; the state still moves on so the window does not hang


class BootSession:
    """One start of the game. Call start(), then poll() on a timer; cancel() when the player gives up.

    state: "idle" -> "running" -> "ready" | "failed" | "canceled". A game that reached "ready" is
    never touched again, so the launcher can close and leave it running (ADR-0007 point 4).
    """

    def __init__(self, layout: RuntimeLayout, log_dir: Path, command: Optional[List[str]] = None,
                 menu_ready: Optional[str] = MENU_READY, popen: Callable = subprocess.Popen,
                 clock: Callable[[], float] = time.monotonic, max_lines: int = 500):
        self.layout = layout
        self.log_dir = Path(log_dir)
        self._command = command
        self._popen = popen
        self._clock = clock
        self._tracker = ProgressTracker(menu_ready)
        self._tails: List[LogTailer] = []
        self._started = 0.0
        self._ended: Optional[float] = None
        self.process = None
        self.state = "idle"
        self.message = ""  # for the player, set when the start fails
        self.log_lines: Deque[str] = deque(maxlen=max_lines)

    @property
    def progress(self) -> BootProgress:
        return self._tracker.progress

    @property
    def elapsed(self) -> float:
        if self.state == "idle":
            return 0.0
        return (self._ended if self._ended is not None else self._clock()) - self._started

    def _finish(self, state: str, message: str = "") -> None:
        self.state, self.message = state, message
        self._ended = self._clock()

    def start(self) -> None:
        plan = make_launch_plan(self.layout)
        env = dict(os.environ, **plan.env)
        env.pop("DOD_MUTE", None)  # run_game.bat clears it so the game always has sound
        self._started = self._clock()
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            out_path, err_path = self.log_dir / "play_out.txt", self.log_dir / "play_err.txt"
            with open(out_path, "wb") as out, open(err_path, "wb") as err:
                self.process = self._popen(self._command or [str(plan.exe)], cwd=str(plan.working_dir), env=env,
                                           stdout=out, stderr=err)
        except OSError as exc:
            self._finish("failed", f"Could not start the game: {exc}")
            return
        self._tails = [LogTailer(out_path), LogTailer(err_path)]
        self.state = "running"

    def _read(self) -> None:
        for tail in self._tails:
            for line in tail.read_lines():
                self.log_lines.append(line)
                if self.state == "running":
                    self._tracker.feed(line)

    def poll(self) -> None:
        if self.state != "running":
            return
        self._read()
        if self._tracker.ready:
            self._finish("ready")
            return
        code = self.process.poll()
        if code is not None:
            self._read()
            if self._tracker.ready:
                self._finish("ready")
            else:
                self._finish("failed", f"The game closed during startup (exit code {code}). Run run_game.bat "
                                       "to see the full logs in private\\fixer-port.")

    def cancel(self) -> None:
        if self.state != "running":
            return  # failed, canceled or ready: a ready game is never touched again
        if self.process is not None:
            _kill_tree(self.process)
        self._finish("canceled")
