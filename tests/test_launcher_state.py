# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""What the V2 launcher window does, with no window code: screens, key capture, ISO, music, startup."""

import tempfile
import unittest
from pathlib import Path

from tools.launcher import controls
from tools.launcher.boot import BootProgress
from tools.launcher.iso_check import IsoResult, IsoStatus
from tools.launcher.runtime import RuntimeLayout, default_log_dir
from tools.launcher.state import LauncherState
from tests.test_launcher import TEMPLATE


class FakeMusicBackend:
    available = True

    def __init__(self):
        self.calls = []

    def play(self, wav):
        self.calls.append("play")

    def stop(self):
        self.calls.append("stop")


class FakeSession:
    def __init__(self, layout=None, *args, **kwargs):
        self.state = "idle"
        self.message = ""
        self.progress = BootProgress(-1, 0, "Preparing to start")
        self.elapsed = 0.0
        self.log_lines = []
        self.canceled = False

    def start(self):
        self.state = "running"

    def poll(self):
        pass

    def cancel(self):
        self.canceled = True
        if self.state == "running":
            self.state = "canceled"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        (folder / "game.ini").write_text(TEMPLATE)
        (folder / "ps2EntryRunner.exe").write_bytes(b"")
        self.layout = RuntimeLayout(folder, folder / "ps2EntryRunner.exe", folder / "game.ini")
        self.backend = FakeMusicBackend()
        self.sessions = []

        def factory(layout):
            session = FakeSession(layout)
            self.sessions.append(session)
            return session

        from tools.launcher.music import MusicPlayer
        self.state = LauncherState(self.layout, music=MusicPlayer(self.backend), session_factory=factory)


class NavigationTests(Base):
    def test_it_opens_on_home(self):
        self.assertEqual(self.state.view, "home")

    def test_options_opens_with_its_title_focused(self):
        self.state.open_options()
        self.assertEqual((self.state.view, self.state.focus_request), ("options", "title"))

    def test_configure_controls_opens_the_remapper(self):
        self.state.open_options()
        self.state.open_controls()
        self.assertEqual((self.state.view, self.state.focus_request), ("controls", "title"))

    def test_back_returns_to_options_focusing_configure_controls_and_exit_returns_home_focusing_options(self):
        self.state.open_options()
        self.state.open_controls()
        self.state.go_back()
        self.assertEqual((self.state.view, self.state.focus_request), ("options", "configure_controls"))
        self.state.go_back()
        self.assertEqual((self.state.view, self.state.focus_request), ("home", "options_button"))

    def test_edits_survive_moving_between_screens(self):
        self.state.open_options()
        self.state.open_controls()
        self.state.begin_capture("key_cross", 0)
        self.state.press(90)
        self.state.go_back()
        self.state.open_controls()
        self.assertEqual(self.state.bindings["key_cross"][0], 90)

    def test_leaving_the_remapper_ends_a_capture(self):
        self.state.open_options()
        self.state.open_controls()
        self.state.begin_capture("key_cross", 0)
        self.state.go_back()
        self.assertIsNone(self.state.capture)


class CaptureTests(Base):
    def test_a_free_key_is_accepted(self):
        self.state.begin_capture("key_cross", 0)
        self.state.press(90)
        self.assertEqual(self.state.bindings["key_cross"], [90, 49])
        self.assertIsNone(self.state.capture)

    def test_a_key_used_by_another_button_is_refused_and_names_it(self):
        before = {k: list(v) for k, v in self.state.bindings.items()}
        self.state.begin_capture("key_cross", 0)
        self.state.press(controls.DEFAULTS["key_circle"][0])
        self.assertEqual(self.state.bindings, before)
        self.assertTrue(self.state.status_is_error)
        self.assertIn(controls.LABELS["key_circle"], self.state.status)
        self.assertEqual(self.state.capture, ("key_cross", 0))  # still waiting for a usable key

    def test_the_same_key_twice_on_one_button_is_refused(self):
        self.state.begin_capture("key_cross", 1)
        self.state.press(controls.DEFAULTS["key_cross"][0])
        self.assertEqual(self.state.bindings["key_cross"], controls.DEFAULTS["key_cross"])
        self.assertTrue(self.state.status_is_error)

    def test_pressing_the_key_a_slot_already_has_changes_nothing_and_ends_capture(self):
        self.state.begin_capture("key_cross", 0)
        self.state.press(controls.DEFAULTS["key_cross"][0])
        self.assertEqual(self.state.bindings["key_cross"], controls.DEFAULTS["key_cross"])
        self.assertIsNone(self.state.capture)
        self.assertFalse(self.state.status_is_error)

    def test_an_unsupported_key_is_reported_and_keeps_the_old_setting(self):
        self.state.begin_capture("key_cross", 0)
        self.state.press(0)
        self.assertEqual(self.state.bindings["key_cross"], controls.DEFAULTS["key_cross"])
        self.assertTrue(self.state.status_is_error)
        self.assertEqual(self.state.capture, ("key_cross", 0))

    def test_escape_cancels_capture(self):
        self.state.begin_capture("key_cross", 0)
        self.state.cancel_capture()
        self.assertIsNone(self.state.capture)

    def test_backspace_clears_only_a_focused_secondary_key(self):
        self.assertTrue(self.state.clear_secondary("key_cross"))
        self.assertEqual(self.state.bindings["key_cross"], [controls.DEFAULTS["key_cross"][0]])
        self.assertFalse(self.state.clear_secondary("key_cross"))  # nothing left to clear
        self.assertEqual(len(self.state.bindings["key_cross"]), 1)  # the first key is required

    def test_backspace_does_nothing_during_capture(self):
        self.state.begin_capture("key_cross", 1)
        self.assertFalse(self.state.clear_secondary("key_cross"))
        self.assertEqual(self.state.bindings["key_cross"], controls.DEFAULTS["key_cross"])

    def test_an_edit_makes_the_state_dirty_and_restore_defaults_resets_it(self):
        self.state.begin_capture("key_cross", 0)
        self.state.press(90)
        self.assertTrue(self.state.needs_save())
        self.state.restore_defaults()
        self.assertEqual(self.state.bindings, controls.default_bindings())
        self.assertFalse(self.state.needs_save())


class IsoTests(Base):
    def test_it_starts_missing_with_the_reference_copy(self):
        self.assertEqual(self.state.iso_status, IsoStatus.MISSING)
        self.assertEqual(self.state.iso_text, "ORIGINAL GAME ISO NOT FOUND")

    def test_selecting_an_image_starts_checking(self):
        serial = self.state.begin_iso_check(Path("a.iso"))
        self.assertEqual(self.state.iso_status, IsoStatus.CHECKING)
        self.assertEqual(self.state.iso_text, "CHECKING ORIGINAL GAME ISO")
        self.assertEqual(serial, self.state.iso_serial)

    def test_results_are_shown_with_the_reference_copy(self):
        serial = self.state.begin_iso_check(Path("a.iso"))
        self.assertTrue(self.state.finish_iso_check(serial, IsoResult(IsoStatus.VALID)))
        self.assertEqual(self.state.iso_text, "ORIGINAL GAME ISO OK")
        serial = self.state.begin_iso_check(Path("b.iso"))
        self.state.finish_iso_check(serial, IsoResult(IsoStatus.INVALID))
        self.assertEqual(self.state.iso_text, "ORIGINAL GAME ISO INVALID")

    def test_a_late_result_for_an_older_selection_is_discarded(self):
        first = self.state.begin_iso_check(Path("a.iso"))
        second = self.state.begin_iso_check(Path("b.iso"))
        self.assertFalse(self.state.finish_iso_check(first, IsoResult(IsoStatus.VALID)))
        self.assertEqual(self.state.iso_status, IsoStatus.CHECKING)
        self.assertTrue(self.state.finish_iso_check(second, IsoResult(IsoStatus.INVALID)))
        self.assertEqual(self.state.iso_status, IsoStatus.INVALID)

    def test_the_mark_is_checked_only_after_a_successful_validation(self):
        serial = self.state.begin_iso_check(Path("a.iso"))
        self.assertFalse(self.state.iso_checked)
        self.state.finish_iso_check(serial, IsoResult(IsoStatus.VALID))
        self.assertTrue(self.state.iso_checked)
        self.state.begin_iso_check(Path("b.iso"))
        self.assertFalse(self.state.iso_checked)

    def test_cancelling_the_picker_keeps_the_previous_result(self):
        serial = self.state.begin_iso_check(Path("a.iso"))
        self.state.finish_iso_check(serial, IsoResult(IsoStatus.VALID))
        self.state.begin_iso_check(None)
        self.assertEqual(self.state.iso_status, IsoStatus.VALID)


class StartupTests(Base):
    def test_play_saves_pending_changes_then_starts_and_shows_the_startup_view(self):
        self.state.begin_capture("key_cross", 0)
        self.state.press(90)
        self.assertTrue(self.state.start_boot())
        self.assertIn("key_cross = 90, 49", self.layout.game_ini.read_text())
        self.assertEqual(self.state.view, "boot")
        self.assertEqual(self.sessions[0].state, "running")

    def test_play_is_refused_while_the_bindings_have_problems(self):
        self.state.bindings["key_up"] = []
        self.assertFalse(self.state.start_boot())
        self.assertEqual(self.state.view, "home")
        self.assertEqual(self.sessions, [])

    def test_music_pauses_during_startup_and_resumes_on_cancel_if_still_enabled(self):
        self.state.music.set_enabled(True)
        self.state.start_boot()
        self.assertFalse(self.state.music.playing)
        self.state.cancel_boot()
        self.assertTrue(self.state.music.playing)
        self.assertEqual(self.state.view, "home")
        self.assertTrue(self.sessions[0].canceled)

    def test_music_stays_off_after_cancel_when_the_player_turned_it_off(self):
        self.state.start_boot()
        self.state.cancel_boot()
        self.assertFalse(self.state.music.playing)

    def test_a_failed_start_stays_on_the_startup_view_with_the_reason(self):
        self.state.start_boot()
        session = self.sessions[0]
        session.state, session.message = "failed", "The game closed during startup (exit code 3)."
        self.state.poll_boot()
        self.assertEqual(self.state.view, "boot")
        self.assertEqual(self.state.boot_failure, "The game closed during startup (exit code 3).")
        self.state.leave_boot()
        self.assertEqual(self.state.view, "home")

    def test_the_launcher_closes_when_the_game_is_ready_unless_kept_open(self):
        self.state.start_boot()
        self.sessions[0].state = "ready"
        self.state.poll_boot()
        self.assertTrue(self.state.should_close)

    def test_keep_open_leaves_the_launcher_on_screen_when_ready(self):
        self.state.keep_open = True
        self.state.start_boot()
        self.sessions[0].state = "ready"
        self.state.poll_boot()
        self.assertFalse(self.state.should_close)
        self.assertEqual(self.state.view, "boot")

    def test_the_last_start_log_lines_stay_for_the_options_log_pane(self):
        self.state.start_boot()
        self.sessions[0].log_lines.extend(["[raylib] ok", "[vu1] ok"])
        self.state.leave_boot()
        self.assertEqual(self.state.last_logs, ["[raylib] ok", "[vu1] ok"])

    def test_leaving_startup_after_the_game_failed_restores_the_music_choice(self):
        self.state.music.set_enabled(True)
        self.state.start_boot()
        self.sessions[0].state = "failed"
        self.sessions[0].message = "x"
        self.state.poll_boot()
        self.state.leave_boot()
        self.assertTrue(self.state.music.playing)


class LogDirTests(unittest.TestCase):
    def test_the_development_layout_logs_where_run_game_bat_does(self):
        root = Path("C:/repo/private/tools/PS2Recomp-Fixer/build/ps2recomp-play/ps2xRuntime/Release")
        layout = RuntimeLayout(root, root / "ps2EntryRunner.exe", root / "game.ini")
        self.assertEqual(default_log_dir(layout), Path("C:/repo/private/fixer-port"))

    def test_a_packaged_game_logs_in_a_logs_folder_beside_the_runner(self):
        root = Path("C:/Games/KOFXI")
        layout = RuntimeLayout(root, root / "ps2EntryRunner.exe", root / "game.ini")
        self.assertEqual(default_log_dir(layout), root / "logs")


if __name__ == "__main__":
    unittest.main()
