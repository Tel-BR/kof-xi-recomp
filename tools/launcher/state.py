# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""What the launcher window shows and does, with no window code (so it can be tested)."""

from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import controls
from .boot import BootSession
from .controls import Issue
from .iso_check import IsoResult, IsoStatus
from .music import MusicPlayer
from .runtime import RuntimeLayout, SaveResult, StartResult, default_log_dir, load_settings, save_bindings, start_game

ISO_TEXT = {
    IsoStatus.MISSING: "ORIGINAL GAME ISO NOT FOUND",
    IsoStatus.CHECKING: "CHECKING ORIGINAL GAME ISO",
    IsoStatus.INVALID: "ORIGINAL GAME ISO INVALID",
    IsoStatus.VALID: "ORIGINAL GAME ISO OK",
}


def _default_session(layout: RuntimeLayout) -> BootSession:
    return BootSession(layout, default_log_dir(layout))


class LauncherState:
    def __init__(self, layout: Optional[RuntimeLayout], locate_error: str = "", keep_open: bool = False,
                 music: Optional[MusicPlayer] = None,
                 session_factory: Callable[[RuntimeLayout], BootSession] = _default_session):
        self.layout = layout
        self.locate_error = locate_error
        self.keep_open = keep_open
        self.music = music if music is not None else MusicPlayer()
        self._session_factory = session_factory
        self.bindings: Dict[str, List[int]] = controls.default_bindings()
        self.saved: Dict[str, List[int]] = controls.default_bindings()
        self.load_issues: List[Issue] = []
        self.capture: Optional[Tuple[str, int]] = None  # (game.ini key, slot) waiting for a key press
        self.status = ""
        self.status_is_error = False
        self.view = "home"               # home | options | controls | boot
        self.focus_request: Optional[str] = None  # what the window should focus after a screen change
        self.iso_status = IsoStatus.MISSING
        self.iso_serial = 0
        self.iso_path: Optional[Path] = None
        self.boot: Optional[BootSession] = None
        self.boot_failure = ""
        self.last_logs: List[str] = []  # the game log lines of the last start, for the Options log pane
        self.should_close = False
        if layout is not None:
            self.reload()

    # -- reading ---------------------------------------------------------------------------

    def reload(self) -> None:
        self.bindings, self.load_issues = load_settings(self.layout)
        self.saved = {k: list(v) for k, v in self.bindings.items()}

    def problems(self) -> List[Issue]:
        """What stops Save and Play right now."""
        return controls.validate(self.bindings)

    def needs_save(self) -> bool:
        """The file needs rewriting when the player changed something or the file itself had problems."""
        if self.bindings != self.saved or controls.has_errors(self.load_issues):
            return True
        # A known button that is missing or defined twice: saving makes the file say one clear thing.
        return any(i.severity == "warning" and i.key in controls.LABELS for i in self.load_issues)

    # -- screens ---------------------------------------------------------------------------

    def _go(self, view: str, focus: Optional[str]) -> None:
        self.capture = None
        self.view = view
        self.focus_request = focus

    def open_options(self) -> None:
        self._go("options", "title")

    def open_controls(self) -> None:
        self._go("controls", "title")

    def go_back(self) -> None:
        """Back from Configure Controls to Options, Exit from Options to Home."""
        if self.view == "controls":
            self._go("options", "configure_controls")
        elif self.view == "options":
            self._go("home", "options_button")

    # -- editing ---------------------------------------------------------------------------

    def begin_capture(self, key: str, slot: int) -> None:
        keys = self.bindings[key]
        if slot > len(keys):  # the second slot opens only after the first has a key
            return
        self.capture = (key, slot)
        self.say(f"Waiting for a key for {controls.LABELS[key]}. Esc cancels.", False)

    def cancel_capture(self) -> None:
        self.capture = None
        self.say("", False)

    def press(self, glfw_code: int) -> None:
        """A key was pressed while waiting for a new one. A key the game cannot use, or one that is
        already taken, is reported and the previous setting stays (capture keeps waiting)."""
        if self.capture is None:
            return
        key, slot = self.capture
        keys = self.bindings[key]
        if glfw_code == 0 or controls.key_name(glfw_code) is None:
            self.say("That key cannot be used in the game. Try another (Esc cancels).", True)
            return
        if slot < len(keys) and keys[slot] == glfw_code:  # the key this slot already has
            self.capture = None
            self.say("", False)
            return
        for other, codes in self.bindings.items():
            if glfw_code in codes and not (other == key and codes.index(glfw_code) == slot):
                owner = "this button" if other == key else controls.LABELS[other]
                self.say(f"The key {controls.key_name(glfw_code)} is already on {owner}. Pick a different key.", True)
                return
        if slot < len(keys):
            keys[slot] = glfw_code
        else:
            keys.append(glfw_code)
        self.capture = None
        self.say("", False)

    def clear_slot(self, key: str, slot: int) -> None:
        keys = self.bindings[key]
        if slot < len(keys):
            del keys[slot]
        self.capture = None

    def clear_secondary(self, key: str) -> bool:
        """Backspace on a focused second key. The first key is required, so it is never cleared here."""
        if self.capture is not None or len(self.bindings[key]) < 2:
            return False
        del self.bindings[key][1]
        self.say(f"Second key removed from {controls.LABELS[key]}.", False)
        return True

    def restore_defaults(self) -> None:
        self.bindings = controls.default_bindings()
        self.capture = None
        self.say("Default keys restored. Save to keep them.", False)

    # -- original game ISO -------------------------------------------------------------------

    @property
    def iso_text(self) -> str:
        return ISO_TEXT[self.iso_status]

    @property
    def iso_checked(self) -> bool:
        return self.iso_status == IsoStatus.VALID

    def begin_iso_check(self, path: Optional[Path]) -> int:
        """A new image was selected: returns the serial its result must carry. No path (the picker was
        cancelled) keeps whatever was shown before."""
        if path is None:
            return self.iso_serial
        self.iso_serial += 1
        self.iso_path = Path(path)
        self.iso_status = IsoStatus.CHECKING
        return self.iso_serial

    def finish_iso_check(self, serial: int, result: IsoResult) -> bool:
        """Store a result unless the player has selected another image since. Returns whether it was used."""
        if serial != self.iso_serial:
            return False
        self.iso_status = IsoStatus.VALID if result.status == IsoStatus.VALID else IsoStatus.INVALID
        return True

    # -- saving and starting ---------------------------------------------------------------

    def say(self, text: str, is_error: bool) -> None:
        self.status = text
        self.status_is_error = is_error

    def save(self) -> bool:
        result: SaveResult = save_bindings(self.layout, self.bindings)
        if not result.ok:
            self.say("Nothing was saved.\n" + "\n".join("- " + i.message for i in result.issues), True)
            return False
        replaced = controls.has_errors(self.load_issues)
        self.reload()
        text = f"Saved to {self.layout.game_ini} (the previous copy is game.ini.bak)."
        if replaced:
            text += " Lines with errors were replaced by the keys shown in the window."
        self.say(text, False)
        return True

    def prepare_launch(self) -> bool:
        """Everything that must hold before the game starts: usable keys, saved to game.ini."""
        if self.layout is None or controls.has_errors(self.problems()):
            return False
        return not self.needs_save() or self.save()

    def play(self, starter: Callable[[RuntimeLayout], StartResult] = start_game) -> bool:
        """Save if needed, then start the game. Returns True when the launcher should close."""
        if not self.prepare_launch():
            return False
        result = starter(self.layout)
        if not result.started:
            self.say(result.message, True)
            return False
        if self.keep_open:
            self.say("Game started.", False)
            return False
        return True

    # -- startup view ----------------------------------------------------------------------

    def start_boot(self) -> bool:
        """Play Offline: save pending valid changes, pause the launcher music, start the runner and
        show the startup view. Returns False (and stays where it is) when the start was refused."""
        if self.boot is not None and self.boot.state == "running":
            return False
        if not self.prepare_launch():
            return False
        self.capture = None
        self.boot_failure = ""
        self.music.set_suspended(True)
        self.boot = self._session_factory(self.layout)
        self.boot.start()
        self.view = "boot"
        self.focus_request = "title"
        self.poll_boot()
        return True

    def poll_boot(self) -> None:
        session = self.boot
        if session is None:
            return
        session.poll()
        if session.state == "failed":
            self.boot_failure = session.message
        elif session.state == "ready" and not self.keep_open:
            self.should_close = True

    def cancel_boot(self) -> None:
        """Cancel during startup: stop the runner, go back to Home and resume music if it is still on."""
        if self.boot is not None:
            self.boot.cancel()
        self.leave_boot()

    def leave_boot(self) -> None:
        """Back to the launcher once startup is over (canceled, failed, or finished with keep-open)."""
        if self.boot is not None:
            self.last_logs = list(self.boot.log_lines)
        self.boot = None
        self.boot_failure = ""
        self.music.set_suspended(False)
        self._go("home", "play")
