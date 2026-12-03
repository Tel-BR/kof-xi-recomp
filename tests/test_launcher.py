# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.launcher import controls, runtime
from tools.launcher.controls import Issue, default_bindings, has_errors, key_name, load_bindings, validate, write_bindings
from tools.launcher.ini import IniDocument
from tools.launcher.runtime import (
    StartResult, locate_runtime, load_settings, make_launch_plan, save_bindings, start_game,
)
from tools.launcher.state import LauncherState

# The text the setup writes for a new install (tools/setup/templates/game.ini.in), paths filled in.
TEMPLATE = """# KOF XI on the PS2Recomp-Fixer base
elf = C:/k/private/extracted/GAME.ELF
iso = C:/k/private/ps2/game.iso
title = KOF XI
window = 1280x960
renderer = pcsx2
gs_scale = 1
vu1 = microvu

# Player 1: WASD, Space for Up, and number row or numpad for buttons.
key_up = 87, 32
key_down = 83, 264
key_left = 65, 263
key_right = 68, 262
key_cross = 321, 49
key_circle = 322, 50
key_square = 324, 52
key_triangle = 325, 53
key_l1 = 327, 55
key_l2 = 328, 56
key_r1 = 326, 54
key_r2 = 323, 51
key_l3 = 320, 48
key_r3 = 330, 46
key_start = 334, 257
key_select = 333, 258
"""


def mentions(issues, severity, needle):
    return any(i.severity == severity and (needle in i.message or i.key == needle) for i in issues)


class LoadingTests(unittest.TestCase):
    def test_the_shipped_template_loads_clean_and_equals_the_defaults(self):
        bindings, issues = load_bindings(IniDocument.parse(TEMPLATE))
        self.assertEqual(issues, [])
        self.assertEqual(bindings, default_bindings())
        self.assertEqual(bindings["key_up"], [87, 32])
        self.assertEqual(bindings["key_select"], [333, 258])

    def test_the_defaults_match_the_real_template_file(self):
        real = (Path(__file__).resolve().parents[1] / "tools/setup/templates/game.ini.in").read_text(encoding="ascii")
        bindings, issues = load_bindings(IniDocument.parse(real))
        self.assertEqual(issues, [])
        self.assertEqual(bindings, default_bindings())

    def test_a_single_key_is_accepted(self):
        ini = IniDocument.parse(TEMPLATE)
        ini.set("key_cross", "90")
        bindings, issues = load_bindings(ini)
        self.assertEqual(issues, [])
        self.assertEqual(bindings["key_cross"], [90])

    def test_a_missing_button_falls_back_to_its_default_with_a_warning(self):
        bindings, issues = load_bindings(IniDocument.parse(TEMPLATE.replace("key_circle = 322, 50\n", "")))
        self.assertEqual(bindings["key_circle"], [322, 50])
        self.assertTrue(mentions(issues, "warning", "key_circle"))
        self.assertFalse(has_errors(issues))

    def test_a_non_numeric_value_is_an_error_naming_the_line_and_the_text(self):
        bindings, issues = load_bindings(IniDocument.parse(TEMPLATE.replace("key_up = 87, 32", "key_up = W, 32")))
        found = [i for i in issues if i.key == "key_up" and i.severity == "error"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].line, 11)
        self.assertIn("'W'", found[0].message)
        self.assertEqual(bindings["key_up"], [87, 32])  # default kept

    def test_an_unsupported_code_is_an_error(self):
        _, issues = load_bindings(IniDocument.parse(TEMPLATE.replace("key_up = 87, 32", "key_up = 999, 32")))
        self.assertTrue(mentions(issues, "error", "999"))

    def test_more_than_two_keys_or_no_keys_is_an_error(self):
        _, many = load_bindings(IniDocument.parse(TEMPLATE.replace("key_up = 87, 32", "key_up = 87, 32, 65")))
        self.assertTrue(has_errors(many))
        _, none = load_bindings(IniDocument.parse(TEMPLATE.replace("key_up = 87, 32", "key_up =")))
        self.assertTrue(has_errors(none))

    def test_a_key_used_by_two_buttons_in_the_file_is_reported_as_a_conflict(self):
        _, issues = load_bindings(IniDocument.parse(TEMPLATE.replace("key_left = 65, 263", "key_left = 87, 263")))
        self.assertTrue(has_errors(issues))
        self.assertTrue(mentions(issues, "error", "W"))

    def test_a_repeated_key_on_one_button_is_a_warning_and_kept_once(self):
        bindings, issues = load_bindings(IniDocument.parse(TEMPLATE.replace("key_up = 87, 32", "key_up = 87, 87")))
        self.assertEqual(bindings["key_up"], [87])
        self.assertTrue(mentions(issues, "warning", "key_up"))

    def test_a_button_defined_twice_uses_the_last_line_and_warns(self):
        bindings, issues = load_bindings(IniDocument.parse(TEMPLATE + "key_cross = 90\n"))
        self.assertEqual(bindings["key_cross"], [90])
        self.assertTrue(mentions(issues, "warning", "key_cross"))

    def test_an_unknown_key_entry_is_a_warning_and_survives_saving(self):
        ini = IniDocument.parse(TEMPLATE + "key_turbo = 70\n")
        bindings, issues = load_bindings(ini)
        self.assertTrue(mentions(issues, "warning", "key_turbo"))
        self.assertFalse(has_errors(issues))
        write_bindings(ini, bindings)
        self.assertIn("key_turbo = 70\n", ini.text())


class ValidationTests(unittest.TestCase):
    def test_the_defaults_are_valid(self):
        self.assertEqual(validate(default_bindings()), [])

    def test_a_button_without_keys_is_rejected(self):
        b = default_bindings()
        b["key_start"] = []
        issues = validate(b)
        self.assertTrue(has_errors(issues))
        self.assertTrue(mentions(issues, "error", "key_start"))

    def test_a_shared_key_names_both_buttons(self):
        b = default_bindings()
        b["key_circle"] = [49]  # '1' belongs to Cross
        issues = validate(b)
        self.assertTrue(any(controls.LABELS["key_circle"] in i.message and controls.LABELS["key_cross"] in i.message
                            and "1" in i.message for i in issues))

    def test_same_key_twice_unsupported_codes_and_too_many_keys_are_rejected(self):
        for bad in ([87, 87], [5], [87, 32, 65]):
            b = default_bindings()
            b["key_up"] = bad
            self.assertTrue(has_errors(validate(b)), bad)

    def test_key_names_cover_what_the_template_uses(self):
        for codes in controls.DEFAULTS.values():
            for c in codes:
                self.assertIsNotNone(key_name(c), c)
        self.assertIsNone(key_name(5))
        self.assertEqual(key_name(87), "W")
        self.assertEqual(key_name(32), "Space")
        self.assertEqual(key_name(334), "Num +")


class WritingTests(unittest.TestCase):
    def test_writing_the_defaults_into_the_template_changes_nothing(self):
        ini = IniDocument.parse(TEMPLATE)
        write_bindings(ini, default_bindings())
        self.assertEqual(ini.text(), TEMPLATE)

    def test_changed_keys_replace_only_their_own_lines_and_keep_the_file_style(self):
        crlf = TEMPLATE.replace("\n", "\r\n")
        ini = IniDocument.parse(crlf)
        b = default_bindings()
        b["key_cross"] = [90, 74]
        write_bindings(ini, b)
        self.assertEqual(ini.text(), crlf.replace("key_cross = 321, 49\r\n", "key_cross = 90, 74\r\n"))

    def test_missing_key_lines_are_appended(self):
        ini = IniDocument.parse("title = KOF XI\n")
        write_bindings(ini, default_bindings())
        text = ini.text()
        self.assertTrue(text.startswith("title = KOF XI\n"))
        self.assertIn("key_select = 333, 258\n", text)
        self.assertEqual(load_bindings(IniDocument.parse(text))[1], [])

    def test_a_duplicated_button_line_is_collapsed_to_one_with_the_new_value(self):
        ini = IniDocument.parse(TEMPLATE + "key_up = 70\n")
        b = default_bindings()
        b["key_up"] = [90]
        write_bindings(ini, b)
        self.assertEqual(ini.text().count("key_up"), 1)
        self.assertIn("key_up = 90\n", ini.text())
        self.assertEqual(load_bindings(IniDocument.parse(ini.text()))[1], [])

    def test_a_file_without_a_final_newline_is_still_valid_after_appending(self):
        ini = IniDocument.parse("title = KOF XI")
        ini.set("key_up", "87")
        self.assertEqual(ini.text(), "title = KOF XI\nkey_up = 87\n")


class WindowKeyTests(unittest.TestCase):
    def test_letters_digits_and_function_keys(self):
        self.assertEqual(controls.glfw_from_windows_key(0x57), 87)   # W
        self.assertEqual(controls.glfw_from_windows_key(0x31), 49)   # 1
        self.assertEqual(controls.glfw_from_windows_key(0x70), 290)  # F1
        self.assertEqual(controls.glfw_from_windows_key(0x7B), 301)  # F12

    def test_numpad_and_navigation_keys(self):
        self.assertEqual(controls.glfw_from_windows_key(0x61), 321)  # Num 1
        self.assertEqual(controls.glfw_from_windows_key(0x60), 320)  # Num 0
        self.assertEqual(controls.glfw_from_windows_key(107), 334)   # Num +
        self.assertEqual(controls.glfw_from_windows_key(109), 333)   # Num -
        self.assertEqual(controls.glfw_from_windows_key(110), 330)   # Num .
        self.assertEqual(controls.glfw_from_windows_key(38), 265)    # Up
        self.assertEqual(controls.glfw_from_windows_key(40), 264)    # Down
        self.assertEqual(controls.glfw_from_windows_key(13), 257)    # Enter
        self.assertEqual(controls.glfw_from_windows_key(9), 258)     # Tab
        self.assertEqual(controls.glfw_from_windows_key(32), 32)     # Space

    def test_the_numpad_enter_is_told_apart_by_its_keysym(self):
        self.assertEqual(controls.glfw_from_windows_key(13, "KP_Enter"), 335)
        self.assertEqual(controls.glfw_from_windows_key(13, "Return"), 257)

    def test_left_and_right_modifiers_come_from_the_keysym(self):
        self.assertEqual(controls.glfw_from_windows_key(16, "Shift_L"), 340)
        self.assertEqual(controls.glfw_from_windows_key(16, "Shift_R"), 344)
        self.assertEqual(controls.glfw_from_windows_key(17, "Control_R"), 345)

    def test_unknown_keys_give_zero_and_every_result_is_a_supported_key(self):
        self.assertEqual(controls.glfw_from_windows_key(0xFF), 0)
        for vk in range(256):
            code = controls.glfw_from_windows_key(vk)
            self.assertTrue(code == 0 or key_name(code) is not None, vk)


def make_runtime(directory: Path, with_ini=True) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "ps2EntryRunner.exe").write_bytes(b"exe")
    if with_ini:
        (directory / "game.ini").write_bytes(TEMPLATE.encode("utf-8"))
    return directory


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def layout(self, name="game"):
        make_runtime(self.root / name)
        return locate_runtime(self.root / name, self.root / name).layout

    def test_runtime_next_to_the_launcher_is_found(self):
        make_runtime(self.root / "game")
        r = locate_runtime(self.root / "game")
        self.assertEqual(r.layout.game_ini, self.root / "game" / "game.ini")

    def test_an_explicit_folder_wins_and_a_wrong_one_is_an_error_not_a_fallback(self):
        make_runtime(self.root / "game")
        make_runtime(self.root / "other")
        self.assertEqual(locate_runtime(self.root / "game", self.root / "other").layout.dir, self.root / "other")
        bad = locate_runtime(self.root / "game", self.root / "missing")
        self.assertIsNone(bad.layout)
        self.assertIn("missing", bad.error)

    def test_the_development_layout_is_found_walking_up_and_play_wins_over_diagnostic(self):
        base = self.root / "repo/private/tools/PS2Recomp-Fixer/build"
        make_runtime(base / "ps2recomp/ps2xRuntime/Release")
        launcher_dir = self.root / "repo/tools/launcher"
        launcher_dir.mkdir(parents=True)
        self.assertEqual(locate_runtime(launcher_dir).layout.dir, base / "ps2recomp/ps2xRuntime/Release")
        make_runtime(base / "ps2recomp-play/ps2xRuntime/Release")
        self.assertEqual(locate_runtime(launcher_dir).layout.dir, base / "ps2recomp-play/ps2xRuntime/Release")

    def test_no_runtime_gives_a_clear_message_that_points_to_setup(self):
        (self.root / "empty").mkdir()
        r = locate_runtime(self.root / "empty")
        self.assertIsNone(r.layout)
        self.assertIn("ps2EntryRunner.exe", r.error)
        self.assertIn("setup.bat", r.error)

    def test_a_runtime_folder_without_game_ini_is_not_usable(self):
        make_runtime(self.root / "game", with_ini=False)
        r = locate_runtime(self.root / "game", self.root / "game")
        self.assertIsNone(r.layout)
        self.assertIn("game.ini", r.error)

    def test_settings_survive_a_save_and_a_fresh_load_and_other_lines_are_untouched(self):
        layout = self.layout()
        b, _ = load_settings(layout)
        b["key_cross"] = [90]
        b["key_up"] = [265, 87]
        self.assertTrue(save_bindings(layout, b).ok)

        again, issues = load_settings(layout)
        self.assertEqual(issues, [])
        self.assertEqual(again["key_cross"], [90])
        self.assertEqual(again["key_up"], [265, 87])
        text = layout.game_ini.read_text()
        for line in ("elf = C:/k/private/extracted/GAME.ELF", "window = 1280x960", "# Player 1:"):
            self.assertIn(line, text)

    def test_saving_invalid_settings_is_refused_and_writes_nothing(self):
        layout = self.layout()
        b = default_bindings()
        b["key_circle"] = [49]
        result = save_bindings(layout, b)
        self.assertFalse(result.ok)
        self.assertTrue(has_errors(result.issues))
        self.assertEqual(layout.game_ini.read_text(), TEMPLATE)
        self.assertFalse(layout.game_ini.with_name("game.ini.bak").exists())

    def test_the_previous_file_is_kept_as_a_backup_and_no_temp_file_remains(self):
        layout = self.layout()
        b = default_bindings()
        b["key_cross"] = [90]
        self.assertTrue(save_bindings(layout, b).ok)
        self.assertEqual(layout.game_ini.with_name("game.ini.bak").read_text(), TEMPLATE)
        self.assertFalse(layout.game_ini.with_name("game.ini.tmp").exists())

    def test_loading_reports_a_game_ini_that_disappeared(self):
        layout = self.layout()
        layout.game_ini.unlink()
        bindings, issues = load_settings(layout)
        self.assertEqual(bindings, default_bindings())
        self.assertTrue(mentions(issues, "error", "game.ini"))
        self.assertFalse(save_bindings(layout, default_bindings()).ok)

    def test_a_game_ini_that_is_not_utf8_is_saved_byte_for_byte_apart_from_the_keys(self):
        layout = self.layout()
        raw = TEMPLATE.encode("utf-8").replace(b"title = KOF XI", b"title = KOF XI \xe7\xe3o")  # cp1252 bytes
        layout.game_ini.write_bytes(raw)
        b, issues = load_settings(layout)
        self.assertEqual(issues, [])
        b["key_cross"] = [90]
        self.assertTrue(save_bindings(layout, b).ok)
        self.assertEqual(layout.game_ini.read_bytes(), raw.replace(b"key_cross = 321, 49", b"key_cross = 90"))

    def test_a_launch_plan_matches_run_game_bat(self):
        layout = self.layout()
        plan = make_launch_plan(layout)
        self.assertEqual(plan.exe, layout.runner)
        self.assertEqual(plan.working_dir, layout.dir)
        self.assertEqual(plan.env, {"KOF_VBLANK_WAKE1": "1", "KOF_GS_DISPFIX": "1", "DOD_FPS": "1"})


class StartGameTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        make_runtime(Path(self._tmp.name))
        self.layout = locate_runtime(Path(self._tmp.name), Path(self._tmp.name)).layout

    def test_a_runner_that_keeps_running_counts_as_started_and_gets_the_runner_environment(self):
        process = mock.Mock()
        process.wait.side_effect = subprocess.TimeoutExpired("runner", 2.5)
        with mock.patch.object(runtime.subprocess, "Popen", return_value=process) as popen:
            self.assertTrue(start_game(self.layout).started)
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [str(self.layout.runner)])
        self.assertEqual(kwargs["cwd"], str(self.layout.dir))
        self.assertEqual(kwargs["env"]["DOD_FPS"], "1")

    def test_the_mute_switch_is_cleared_like_run_game_bat_does(self):
        process = mock.Mock()
        process.wait.side_effect = subprocess.TimeoutExpired("runner", 2.5)
        with mock.patch.dict("os.environ", {"DOD_MUTE": "1"}), \
                mock.patch.object(runtime.subprocess, "Popen", return_value=process) as popen:
            start_game(self.layout)
        self.assertNotIn("DOD_MUTE", popen.call_args[1]["env"])

    def test_a_runner_that_exits_at_once_is_reported_with_its_exit_code(self):
        process = mock.Mock()
        process.wait.return_value = 3
        with mock.patch.object(runtime.subprocess, "Popen", return_value=process):
            result = start_game(self.layout)
        self.assertFalse(result.started)
        self.assertIn("exit code 3", result.message)

    def test_a_runner_that_cannot_be_started_is_reported(self):
        with mock.patch.object(runtime.subprocess, "Popen", side_effect=FileNotFoundError("nope")):
            result = start_game(self.layout)
        self.assertFalse(result.started)
        self.assertIn("ps2EntryRunner.exe", result.message)


class LauncherStateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        make_runtime(Path(self._tmp.name))
        self.layout = locate_runtime(Path(self._tmp.name), Path(self._tmp.name)).layout
        self.state = LauncherState(self.layout)

    def rebind(self, key, slot, code):
        self.state.begin_capture(key, slot)
        self.state.press(code)

    def test_a_clean_file_needs_no_save_and_a_change_does(self):
        self.assertFalse(self.state.needs_save())
        self.rebind("key_cross", 0, 90)
        self.assertEqual(self.state.bindings["key_cross"], [90, 49])
        self.assertTrue(self.state.needs_save())

    def test_a_file_with_problems_needs_a_save_even_if_the_player_changes_nothing(self):
        self.layout.game_ini.write_text(TEMPLATE.replace("key_up = 87, 32", "key_up = W"))
        state = LauncherState(self.layout)
        self.assertTrue(has_errors(state.load_issues))
        self.assertTrue(state.needs_save())
        self.assertEqual(state.problems(), [])  # defaults were substituted, so saving is allowed
        self.assertTrue(state.save())
        self.assertIn("key_up = 87, 32", self.layout.game_ini.read_text())
        self.assertFalse(LauncherState(self.layout).needs_save())

    def test_a_duplicated_button_line_is_repaired_by_saving_and_the_player_is_told_about_bad_lines(self):
        self.layout.game_ini.write_text(TEMPLATE + "key_up = 70\n")
        state = LauncherState(self.layout)
        self.assertTrue(state.needs_save())
        self.assertTrue(state.save())
        self.assertEqual(self.layout.game_ini.read_text().count("key_up"), 1)
        self.assertIn("key_up = 70\n", self.layout.game_ini.read_text())  # the value that was in force is kept
        self.assertFalse(LauncherState(self.layout).needs_save())
        self.layout.game_ini.write_text(TEMPLATE.replace("key_up = 87, 32", "key_up = W"))
        broken = LauncherState(self.layout)
        broken.save()
        self.assertIn("Lines with errors", broken.status)

    def test_an_unknown_key_line_alone_does_not_force_a_rewrite(self):
        self.layout.game_ini.write_text(TEMPLATE + "key_turbo = 70\n")
        self.assertFalse(LauncherState(self.layout).needs_save())

    def test_the_second_slot_opens_only_after_the_first_has_a_key(self):
        self.state.clear_slot("key_start", 1)
        self.state.clear_slot("key_start", 0)
        self.state.begin_capture("key_start", 1)
        self.assertIsNone(self.state.capture)
        self.rebind("key_start", 0, 257)
        self.rebind("key_start", 1, 334)
        self.assertEqual(self.state.bindings["key_start"], [257, 334])

    def test_an_unusable_key_keeps_waiting_and_says_so(self):
        self.state.begin_capture("key_up", 0)
        self.state.press(0)
        self.assertEqual(self.state.capture, ("key_up", 0))
        self.assertTrue(self.state.status_is_error)
        self.assertEqual(self.state.bindings["key_up"], [87, 32])

    def test_a_key_already_taken_is_refused_at_capture_and_the_old_setting_stays(self):
        self.rebind("key_circle", 0, 49)
        self.assertEqual(self.state.bindings["key_circle"], [322, 50])
        self.assertTrue(self.state.status_is_error)

    def test_a_conflict_blocks_saving_and_playing_and_nothing_is_started(self):
        # The conflict can still come from the file itself, so it is set directly here.
        self.state.bindings["key_circle"][0] = 49
        self.assertTrue(has_errors(self.state.problems()))
        started = []
        self.assertFalse(self.state.play(lambda layout: started.append(layout) or StartResult(True)))
        self.assertEqual(started, [])
        self.assertEqual(self.layout.game_ini.read_text(), TEMPLATE)

    def test_play_saves_first_then_starts_and_closes_the_launcher(self):
        self.rebind("key_cross", 0, 90)
        order = []
        def starter(layout):
            order.append(layout.game_ini.read_text())
            return StartResult(True)
        self.assertTrue(self.state.play(starter))
        self.assertIn("key_cross = 90, 49", order[0])  # the file was already saved when the game started

    def test_keep_open_stays_open_and_a_failed_start_shows_the_reason(self):
        state = LauncherState(self.layout, keep_open=True)
        self.assertFalse(state.play(lambda layout: StartResult(True)))
        self.assertFalse(state.status_is_error)
        self.assertFalse(self.state.play(lambda layout: StartResult(False, "The game closed right after opening (exit code 3).")))
        self.assertTrue(self.state.status_is_error)
        self.assertIn("exit code 3", self.state.status)

    def test_without_a_runtime_nothing_can_be_played(self):
        state = LauncherState(None, "Could not find ps2EntryRunner.exe.")
        self.assertFalse(state.play(lambda layout: StartResult(True)))
        self.assertIn("ps2EntryRunner.exe", state.locate_error)

    def test_restore_defaults_and_clear(self):
        self.rebind("key_cross", 0, 90)
        self.state.restore_defaults()
        self.assertEqual(self.state.bindings, default_bindings())
        self.state.clear_slot("key_up", 0)
        self.assertEqual(self.state.bindings["key_up"], [32])


if __name__ == "__main__":
    unittest.main()
