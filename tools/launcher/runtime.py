# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Finding the runner, saving settings next to it and describing how to start it."""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import controls
from .controls import Issue
from .ini import IniDocument

RUNNER_NAME = "ps2EntryRunner.exe"

# Same preference as tools/runtime/run_native.py: play build first, then the diagnostic build.
_DEV_RELATIVE = (
    "private/tools/PS2Recomp-Fixer/build/ps2recomp-play/ps2xRuntime/Release",
    "private/tools/PS2Recomp-Fixer/build/ps2recomp/ps2xRuntime/Release",
)

# Seconds a started runner must stay alive to count as started.
STARTUP_GRACE = 2.5


@dataclass
class RuntimeLayout:
    dir: Path        # folder that holds the runner and its game.ini
    runner: Path     # ps2EntryRunner.exe
    game_ini: Path   # settings file read by the runner


@dataclass
class LocateResult:
    layout: Optional[RuntimeLayout] = None
    error: str = ""  # set when `layout` is None


def default_log_dir(layout: RuntimeLayout) -> Path:
    """Where the runner's logs go: private/fixer-port in the development layout (like run_game.bat),
    else a logs folder beside the runner."""
    for parent in layout.dir.parents:
        if parent.name == "private":
            return parent / "fixer-port"
    return layout.dir / "logs"


def _accept(directory: Path) -> LocateResult:
    layout = RuntimeLayout(directory, directory / RUNNER_NAME, directory / "game.ini")
    if not layout.game_ini.is_file():
        return LocateResult(error=f"The game was found in {directory}, but game.ini is missing next to "
                                  f"{RUNNER_NAME}. Run setup.bat again to recreate it.")
    return LocateResult(layout=layout)


def locate_runtime(launcher_dir: Path, explicit_dir: Optional[Path] = None) -> LocateResult:
    """Look for the runner: `explicit_dir` (only that, when given), then `launcher_dir`, then the
    development layout under private/ found by walking up from `launcher_dir`."""
    if explicit_dir is not None:
        if (explicit_dir / RUNNER_NAME).is_file():
            return _accept(explicit_dir)
        return LocateResult(error=f"Could not find {RUNNER_NAME} in {explicit_dir} "
                                  "(the folder given with --runtime-dir). Check the path.")
    if (launcher_dir / RUNNER_NAME).is_file():
        return _accept(launcher_dir)

    here = launcher_dir
    for _ in range(8):
        for rel in _DEV_RELATIVE:
            candidate = here / rel
            if (candidate / RUNNER_NAME).is_file():
                return _accept(candidate)
        if here.parent == here:
            break
        here = here.parent
    return LocateResult(error=f"Could not find {RUNNER_NAME}. Looked in {launcher_dir} and in the development folder "
                              "(private/tools/PS2Recomp-Fixer/build). Run setup.bat to install the game, then open the launcher again.")


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_bytes().decode("utf-8", errors="surrogateescape")
    except OSError:
        return None


def load_settings(layout: RuntimeLayout):
    """Read game.ini from the runner folder. Returns (bindings, issues); an unreadable file is an error."""
    text = _read_text(layout.game_ini)
    if text is None:
        return controls.default_bindings(), [Issue(
            "error", f"Could not read game.ini in {layout.game_ini}. Showing the default controls; "
                     "saving is off until the file is back (run setup.bat).", "game.ini")]
    return controls.load_bindings(IniDocument.parse(text))


@dataclass
class SaveResult:
    ok: bool = False
    issues: List[Issue] = field(default_factory=list)  # why it was refused or failed


def save_bindings(layout: RuntimeLayout, bindings: Dict[str, List[int]]) -> SaveResult:
    """Validate, then rewrite only the key_* lines of game.ini. Nothing is written when validation
    fails. The previous file is kept as game.ini.bak."""
    issues = controls.validate(bindings)
    if controls.has_errors(issues):
        return SaveResult(False, issues)

    current = _read_text(layout.game_ini)
    if current is None:
        return SaveResult(False, [Issue("error", f"Could not read game.ini in {layout.game_ini}; nothing was saved.", "game.ini")])

    doc = IniDocument.parse(current)
    controls.write_bindings(doc, bindings)

    tmp = layout.game_ini.with_name(layout.game_ini.name + ".tmp")
    bak = layout.game_ini.with_name(layout.game_ini.name + ".bak")
    try:
        tmp.write_bytes(doc.text().encode("utf-8", errors="surrogateescape"))
        bak.write_bytes(layout.game_ini.read_bytes())
        os.replace(tmp, layout.game_ini)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        return SaveResult(False, [Issue("error", f"Could not update game.ini ({exc}); nothing was saved.", "game.ini")])
    return SaveResult(True, [])


@dataclass
class LaunchPlan:
    exe: Path
    working_dir: Path
    env: Dict[str, str]  # added to the launcher's environment


def make_launch_plan(layout: RuntimeLayout) -> LaunchPlan:
    """Same start as run_game.bat / tools/runtime/run_native.py (which add these to the environment)."""
    return LaunchPlan(layout.runner, layout.dir,
                      {"KOF_VBLANK_WAKE1": "1", "KOF_GS_DISPFIX": "1", "DOD_FPS": "1"})


@dataclass
class StartResult:
    started: bool
    message: str = ""  # why it failed, empty on success


def start_game(layout: RuntimeLayout, grace: float = STARTUP_GRACE) -> StartResult:
    """Start the runner. A runner that dies within `grace` seconds is reported as a failure."""
    plan = make_launch_plan(layout)
    env = dict(os.environ, **plan.env)
    env.pop("DOD_MUTE", None)  # run_game.bat clears it so the game always has sound
    try:
        process = subprocess.Popen([str(plan.exe)], cwd=str(plan.working_dir), env=env)
    except OSError as exc:
        return StartResult(False, f"Could not start {plan.exe}: {exc}")
    try:
        code = process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        return StartResult(True)
    return StartResult(False, f"The game closed right after opening (exit code {code}). Check game.ini and your disc image; "
                              "to see why, open the game with run_game.bat, which writes its logs to private\\fixer-port.")
