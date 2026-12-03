# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Startup progress of the launcher: runner output in, stage and percent out."""

import sys
import tempfile
import time
import unittest
from pathlib import Path

from tools.launcher.boot import STAGES, BootSession, LogTailer, ProgressTracker
from tools.launcher.runtime import RuntimeLayout

IRX = "[ps2xIOP] [IOP] loaded IRX id={} entry=0x103c4 base=0x10000 start=0 argc=1"
READ = "[cd] EE read lbn=236376 sectors=480 bytes=983040"


def feed(tracker, *lines):
    for line in lines:
        tracker.feed(line)
    return tracker.progress


class ProgressTrackerTests(unittest.TestCase):
    def test_it_starts_at_zero_with_no_stage_active(self):
        p = ProgressTracker().progress
        self.assertEqual((p.stage, p.percent), (-1, 0))

    def test_graphics_engine_signals_fill_the_first_stage(self):
        t = ProgressTracker()
        seen = []
        for line in ("INFO: Initializing raylib 5.5", "[vu1] microVU recompiler", "[pcsx2-gs] renderer: PCSX2 GS",
                     "[display] Direct3D child is the sole presenter", "[gamepad] SDL 2.30.9 ready"):
            t.feed(line)
            seen.append(t.progress.percent)
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(len(set(seen)), 5)
        self.assertEqual(t.progress.stage, 0)
        self.assertLess(seen[-1], 34)

    def test_loading_the_seven_modules_moves_to_the_second_stage(self):
        t = ProgressTracker()
        p = feed(t, "[gamepad] SDL ready", IRX.format(1))
        self.assertEqual(p.stage, 1)
        p = feed(t, *[IRX.format(i) for i in range(2, 8)])
        self.assertEqual(p.stage, 1)
        self.assertGreater(p.percent, 50)
        self.assertLess(p.percent, 72)

    def test_disc_reads_are_activity_and_never_reach_the_main_menu_stage(self):
        t = ProgressTracker()
        feed(t, *[IRX.format(i) for i in range(1, 8)])
        percents = []
        for _ in range(500):
            t.feed(READ)
            percents.append(t.progress.percent)
        self.assertEqual(t.progress.stage, 2)
        self.assertEqual(percents, sorted(percents))
        self.assertLess(percents[-1], 100)
        self.assertLessEqual(percents[-1], 90)

    def test_progress_never_goes_back(self):
        t = ProgressTracker()
        feed(t, IRX.format(5))
        before = t.progress.percent
        feed(t, "[vu1] late line", IRX.format(2), "INFO: Initializing raylib 5.5")
        self.assertGreaterEqual(t.progress.percent, before)
        self.assertEqual(t.progress.stage, 1)

    def test_a_warm_start_that_skips_lines_still_advances(self):
        t = ProgressTracker()
        p = feed(t, IRX.format(7), READ)
        self.assertEqual(p.stage, 2)

    def test_unknown_lines_change_nothing(self):
        t = ProgressTracker()
        self.assertFalse(t.feed("something unrelated"))
        self.assertEqual(t.progress.percent, 0)

    def test_without_a_validated_signal_the_menu_never_completes(self):
        t = ProgressTracker()
        feed(t, *[IRX.format(i) for i in range(1, 8)], *[READ] * 50, "Main menu ready")
        self.assertFalse(t.ready)
        self.assertLess(t.progress.percent, 100)

    def test_a_configured_menu_signal_completes_all_stages(self):
        t = ProgressTracker(menu_ready=r"^\[menu\] ready$")
        p = feed(t, IRX.format(1), "[menu] ready")
        self.assertTrue(t.ready)
        self.assertEqual((p.stage, p.percent), (len(STAGES), 100))

    def test_labels_name_the_active_stage(self):
        t = ProgressTracker()
        self.assertEqual(t.progress.label, "Preparing to start")
        feed(t, "[vu1] x")
        self.assertEqual(t.progress.label, STAGES[0])
        feed(t, IRX.format(1))
        self.assertEqual(t.progress.label, STAGES[1])


class LogTailerTests(unittest.TestCase):
    def test_it_returns_only_complete_new_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.txt"
            path.write_bytes(b"one\r\ntwo\npartial")
            tail = LogTailer(path)
            self.assertEqual(tail.read_lines(), ["one", "two"])
            self.assertEqual(tail.read_lines(), [])
            with open(path, "ab") as f:
                f.write(b" line\nthree\n")
            self.assertEqual(tail.read_lines(), ["partial line", "three"])

    def test_a_missing_file_is_empty_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(LogTailer(Path(tmp) / "later.txt").read_lines(), [])

    def test_undecodable_bytes_do_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.txt"
            path.write_bytes(b"ok \xff\xfe bytes\n")
            self.assertEqual(len(LogTailer(path).read_lines()), 1)


RUNNER = """
import sys, time
print("INFO: Initializing raylib 5.5", flush=True)
print("[vu1] microVU recompiler", file=sys.stderr, flush=True)
for i in range(1, 8):
    print("[ps2xIOP] [IOP] loaded IRX id=%d entry=0x1" % i, file=sys.stderr, flush=True)
time.sleep({sleep})
sys.exit({code})
"""


class BootSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.layout = RuntimeLayout(folder, folder / "ps2EntryRunner.exe", folder / "game.ini")
        self.logs = folder / "logs"

    def session(self, sleep=30, code=0, **kw):
        return BootSession(self.layout, self.logs, command=[sys.executable, "-c", RUNNER.format(sleep=sleep, code=code)], **kw)

    def wait_for(self, session, predicate, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            session.poll()
            if predicate(session):
                return True
            time.sleep(0.05)
        return False

    def test_progress_follows_what_the_runner_prints_and_logs_are_kept(self):
        s = self.session()
        self.addCleanup(s.cancel)
        s.start()
        self.assertTrue(self.wait_for(s, lambda s: s.progress.stage == 1 and s.progress.percent > 50))
        self.assertEqual(s.state, "running")
        self.assertIn("raylib", (self.logs / "play_out.txt").read_text())
        self.assertIn("[vu1]", (self.logs / "play_err.txt").read_text())
        self.assertTrue(any("[vu1]" in line for line in s.log_lines))

    def test_a_runner_that_exits_before_the_menu_is_a_failure_with_its_code(self):
        s = self.session(sleep=0.3, code=3)
        s.start()
        self.assertTrue(self.wait_for(s, lambda s: s.state != "running"))
        self.assertEqual(s.state, "failed")
        self.assertIn("3", s.message)

    def test_cancel_stops_the_runner_and_reports_canceled(self):
        s = self.session()
        s.start()
        self.wait_for(s, lambda s: s.progress.percent > 0)
        s.cancel()
        self.assertEqual(s.state, "canceled")
        self.assertIsNotNone(s.process.poll())
        s.poll()
        self.assertEqual(s.state, "canceled")

    def test_cancel_after_the_runner_already_exited_is_harmless(self):
        s = self.session(sleep=0, code=0)
        s.start()
        self.wait_for(s, lambda s: s.state != "running")
        s.cancel()
        self.assertIn(s.state, ("failed", "canceled"))

    def test_cancel_never_touches_a_game_that_is_already_ready(self):
        script = RUNNER.format(sleep=30, code=0).replace("time.sleep(30)", "print('[menu] ready', file=sys.stderr, flush=True); time.sleep(30)")
        s = BootSession(self.layout, self.logs, command=[sys.executable, "-c", script], menu_ready=r"^\[menu\] ready$")
        self.addCleanup(lambda: s.process.kill())
        s.start()
        self.assertTrue(self.wait_for(s, lambda s: s.state == "ready"))
        s.cancel()
        self.assertEqual(s.state, "ready")
        self.assertIsNone(s.process.poll())

    def test_a_runner_that_cannot_start_fails_cleanly(self):
        s = BootSession(self.layout, self.logs, command=[str(Path(self.tmp.name) / "missing.exe")])
        s.start()
        self.assertEqual(s.state, "failed")
        self.assertTrue(s.message)

    def test_a_validated_menu_signal_makes_the_session_ready_and_leaves_the_runner_alone(self):
        script = RUNNER.format(sleep=30, code=0).replace("time.sleep(30)", "print('[menu] ready', file=sys.stderr, flush=True); time.sleep(30)")
        s = BootSession(self.layout, self.logs, command=[sys.executable, "-c", script], menu_ready=r"^\[menu\] ready$")
        self.addCleanup(lambda: s.process.kill())
        s.start()
        self.assertTrue(self.wait_for(s, lambda s: s.state == "ready"))
        self.assertEqual(s.progress.percent, 100)
        self.assertIsNone(s.process.poll())  # the game keeps running when the launcher lets go

    def test_elapsed_time_counts_while_running_and_stops_at_the_end(self):
        now = [10.0]
        s = self.session(sleep=30, clock=lambda: now[0])
        self.addCleanup(s.cancel)
        self.assertEqual(s.elapsed, 0)
        s.start()
        now[0] = 12.5
        self.assertEqual(s.elapsed, 2.5)
        s.cancel()
        now[0] = 99.0
        self.assertEqual(s.elapsed, 2.5)


if __name__ == "__main__":
    unittest.main()
