#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Tests for the runtime speed and audio report (ticket 13 feedback loop)."""

import unittest

from tools.runtime.speed_report import GREEN_THRESHOLD, summarize


def heartbeat(tick, threads):
    lines = [f"[heartbeat] vsyncTick={tick} threads={threads}"]
    lines += [f"  [th {i}] status=2 wait=1 pc=0x0 ra=0x0 sp=0x0" for i in range(1, threads + 1)]
    return "\n".join(lines)


def log(*beats):
    return "\n".join(heartbeat(t, n) for t, n in beats) + "\n"


class TestSummarize(unittest.TestCase):

    def test_median_counts_only_seconds_after_the_game_threads_start(self):
        out = log((60, 1), (120, 1), (180, 5), (205, 5), (231, 5), (256, 5))
        report = summarize(out)
        self.assertEqual(report.in_game_seconds, 3)
        self.assertEqual(report.median_vsyncs_per_second, 25)
        self.assertEqual(report.verdict, "RED")

    def test_full_speed_is_green(self):
        out = log((100, 5), (160, 5), (219, 5), (279, 5))
        report = summarize(out)
        self.assertEqual(report.median_vsyncs_per_second, 60)
        self.assertGreaterEqual(report.median_vsyncs_per_second, GREEN_THRESHOLD)
        self.assertEqual(report.verdict, "GREEN")

    def test_no_in_game_seconds_gives_no_data(self):
        report = summarize(log((60, 1), (120, 1)))
        self.assertEqual(report.in_game_seconds, 0)
        self.assertIsNone(report.median_vsyncs_per_second)
        self.assertEqual(report.verdict, "NO DATA")

    def test_a_stalled_game_reports_zero(self):
        report = summarize(log((500, 5), (520, 5), (520, 5), (520, 5)))
        self.assertEqual(report.median_vsyncs_per_second, 0)

    def test_min_threads_is_configurable(self):
        out = log((0, 1), (30, 1), (60, 1))
        self.assertEqual(summarize(out, min_threads=1).median_vsyncs_per_second, 30)

    def test_counts_adx_output_failures_in_stderr(self):
        err = (
            "[ps2xIOP] [IOP printf] E0110120: ioprna_create_rmt: can't create PSM\n"
            "vfprintf error: Invalid file handle\n"
            "[ps2xIOP] [IOP printf] E0110120: ioprna_create_rmt: can't create PSM\n"
        )
        report = summarize(log((0, 5), (20, 5)), err)
        self.assertEqual(report.adx_output_failures, 2)

    def test_without_stderr_the_audio_signal_is_unknown_not_zero(self):
        report = summarize(log((0, 5), (26, 5)))
        self.assertIsNone(report.adx_output_failures)
        self.assertIn("adx output failures=-", report.format("run"))

    def test_format_is_one_line_with_the_verdict(self):
        text = summarize(log((0, 5), (26, 5), (52, 5)), "").format("probe")
        self.assertEqual(
            text,
            "[probe] in-game seconds=2 median vsyncs/s=26 adx output failures=0 verdict=RED",
        )


def fps(field, fields_per_second, game_frames=29.9):
    return (f"[fps] field {field}: {game_frames:.1f} game frames/s, {fields_per_second:.1f} fields/s, "
            f"EE clock 294.9 MHz (real 294.9)\n")


def fps_log(*rates):
    return "".join(fps(300 * (i + 1), rate) for i, rate in enumerate(rates))


class TestGpuFpsLines(unittest.TestCase):
    """The GPU runner has no [heartbeat]; it prints "[fps] field N: ... F fields/s" on stderr every 300 fields."""

    def test_median_comes_from_fields_per_second_after_the_warmup_intervals(self):
        err = fps_log(3.0, 55.0, 59.9, 60.0, 60.1)
        report = summarize("", err, skip_intervals=1)
        self.assertEqual(report.in_game_seconds, 20)
        self.assertEqual(report.median_vsyncs_per_second, 60)
        self.assertEqual(report.verdict, "GREEN")

    def test_a_slow_gpu_run_is_red(self):
        report = summarize("", fps_log(2.0, 17.0, 18.0, 17.4), skip_intervals=1)
        self.assertEqual(report.median_vsyncs_per_second, 17)
        self.assertEqual(report.verdict, "RED")

    def test_game_frames_do_not_count_as_speed(self):
        # The game itself may draw 30 frames/s while the console runs at 60 fields/s.
        err = fps(300, 60.0, game_frames=29.9) + fps(600, 59.9, game_frames=30.0)
        self.assertEqual(summarize("", err, skip_intervals=0).median_vsyncs_per_second, 60)

    def test_stdout_is_searched_too(self):
        self.assertEqual(summarize(fps_log(60.0, 60.0), None, skip_intervals=0).median_vsyncs_per_second, 60)

    def test_default_skips_two_boot_intervals(self):
        report = summarize("", fps_log(0.0, 10.0, 60.0, 60.0, 60.0))
        self.assertEqual(report.median_vsyncs_per_second, 60)
        self.assertEqual(report.in_game_seconds, 15)

    def test_heartbeat_lines_win_when_both_are_present(self):
        out = log((0, 5), (26, 5), (52, 5))
        self.assertEqual(summarize(out, fps_log(60.0) * 3).median_vsyncs_per_second, 26)

    def test_no_fps_lines_and_no_heartbeat_is_no_data(self):
        self.assertEqual(summarize("", "[vu1] microVU recompiler\n").verdict, "NO DATA")

    def test_adx_failures_are_still_counted_with_fps_lines(self):
        err = fps_log(60.0, 60.0) + "E0110120: ioprna_create_rmt: can't create PSM\n"
        self.assertEqual(summarize("", err, skip_intervals=0).adx_output_failures, 1)


if __name__ == "__main__":
    unittest.main()
