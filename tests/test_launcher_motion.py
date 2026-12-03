# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Disc timing and startup motion (ported from the V2 reference scripts)."""

import math
import unittest

from tools.launcher.ui import motion as m


class EasingTests(unittest.TestCase):
    def test_bezier_hits_its_ends_and_is_monotonic(self):
        for ease in (m.EASE_SCENE, m.EASE_POSE, m.EASE_IN_OUT):
            self.assertEqual((ease(0), ease(1)), (0.0, 1.0))
            values = [ease(i / 50) for i in range(51)]
            self.assertEqual(values, sorted(values))

    def test_the_scene_curve_is_symmetric_about_the_middle(self):
        self.assertAlmostEqual(m.EASE_SCENE(0.5), 0.5, places=6)

    def test_a_tween_reverses_from_where_it_is(self):
        t = m.Tween(0.0, 1000, lambda x: x)
        t.to(1.0, 0.0)
        self.assertAlmostEqual(t.value(0.4), 0.4)
        t.to(0.0, 0.4)
        self.assertAlmostEqual(t.value(0.4), 0.4)
        self.assertLess(t.value(0.8), 0.4)
        self.assertEqual(t.value(5.0), 0.0)


class IdlePoseTests(unittest.TestCase):
    def test_it_starts_at_3_and_minus_4_and_passes_through_the_keyframes(self):
        self.assertEqual(m.idle_pose(0), (3.0, -4.0))
        self.assertEqual(m.idle_pose(5.5), (7.0, 5.0))
        self.assertEqual(m.idle_pose(10), (-1.0, -1.0))

    def test_it_alternates_back_over_the_next_leg_and_repeats_every_20_seconds(self):
        self.assertEqual(m.idle_pose(20), (3.0, -4.0))
        a, b = m.idle_pose(14.5), m.idle_pose(5.5)
        self.assertAlmostEqual(a[0], b[0])
        self.assertAlmostEqual(a[1], b[1])


class DiscMotionTests(unittest.TestCase):
    def test_spin_is_counterclockwise_and_takes_8_seconds_per_turn(self):
        d = m.DiscMotion()
        for _ in range(80):
            d.advance(0.1, 0)
        self.assertAlmostEqual(d.spin % 360, 0.0, places=6)
        d.advance(1.0, 0)
        self.assertAlmostEqual(d.spin, 360 - 45)

    def test_the_result_does_not_depend_on_the_frame_rate(self):
        slow, fast = m.DiscMotion(), m.DiscMotion()
        for _ in range(10):
            slow.advance(0.5, 0)
        for _ in range(100):
            fast.advance(0.05, 0)
        self.assertAlmostEqual(slow.spin, fast.spin, places=6)
        self.assertAlmostEqual(slow.pose_clock, fast.pose_clock, places=6)

    def test_dragging_pauses_automatic_motion_and_moves_the_pose_within_limits(self):
        d = m.DiscMotion()
        d.begin_drag(100, 100)
        d.drag_to(100 + 100, 100 + 100)
        self.assertAlmostEqual(d.drag_yaw, 13.0)
        self.assertAlmostEqual(d.drag_pitch, -21.0)
        self.assertAlmostEqual(d.drag_spin, 65.0)
        before = (d.spin, d.pose_clock)
        d.advance(1.0, 0)
        self.assertEqual((d.spin, d.pose_clock), before)
        d.drag_to(100 + 5000, 100 - 5000)
        self.assertEqual((d.drag_yaw, d.drag_pitch), (30.0, 24.0))

    def test_after_release_it_resumes_from_the_modified_pose(self):
        d = m.DiscMotion()
        d.begin_drag(0, 0)
        d.drag_to(50, 0)
        d.end_drag()
        yaw_dragged = d.pose()[1]
        d.advance(0.0, 0)
        self.assertEqual(d.pose()[1], yaw_dragged)
        d.advance(1.0, 0)
        self.assertNotEqual(d.spin, 0.0)

    def test_the_settings_pose_is_60_degrees_pitch_and_minus_4_yaw_and_ignores_the_drag(self):
        d = m.DiscMotion()
        d.begin_drag(0, 0)
        d.drag_to(50, -50)
        d.end_drag()
        d.set_settings(True, 0.0)
        d.advance(0, 5.0)
        pitch, yaw, _ = d.pose()
        self.assertAlmostEqual(pitch, 60.0)
        self.assertAlmostEqual(yaw, -4.0)
        self.assertEqual(d.scene_state(), m.OPTIONS_SCENE)

    def test_the_move_takes_900_ms_for_position_and_1050_ms_for_tilt(self):
        d = m.DiscMotion()
        d.set_settings(True, 0.0)
        d.advance(0, 0.95)
        self.assertEqual(d.scene_state(), m.OPTIONS_SCENE)
        self.assertLess(d.options.value(0.95), 1.0)
        d.advance(0, 1.06)
        self.assertEqual(d.options.value(1.06), 1.0)

    def test_the_disc_keeps_spinning_in_settings(self):
        d = m.DiscMotion()
        d.set_settings(True, 0.0)
        d.advance(1.0, 1.0)
        self.assertNotEqual(d.spin, 0.0)

    def test_reduced_motion_settles_at_once_and_holds_still(self):
        d = m.DiscMotion(reduced=True)
        d.set_settings(True, 0.0)
        d.advance(0.5, 0.0)
        self.assertEqual(d.scene_state(), m.OPTIONS_SCENE)
        self.assertEqual(d.spin, 0.0)


INITIAL = dict(x=0.845, y=0.275, width=1.32, pitch=3.0, yaw=-4.0)


class BootMotionTests(unittest.TestCase):
    W, H = 1180, 920

    def test_the_intro_moves_the_disc_to_the_middle_and_seats_the_tilt(self):
        start = m.boot_geometry(0, 0, self.W, self.H, INITIAL)
        end = m.boot_geometry(0, 1, self.W, self.H, INITIAL)
        self.assertAlmostEqual(start["x"], 0.845 * self.W)
        self.assertAlmostEqual(end["x"], self.W / 2)
        self.assertAlmostEqual(end["y"], self.H / 2)
        self.assertAlmostEqual(end["width"], min(self.W * 0.78, self.H * 0.97))
        self.assertEqual((round(end["pitch"], 6), round(end["yaw"], 6)), (60.0, -4.0))
        self.assertEqual(end["depth"], 0.0)
        self.assertEqual(start["depth"], 17.0)

    def test_the_tilt_is_seated_by_64_percent_of_the_intro(self):
        g = m.boot_geometry(0, 0.64, self.W, self.H, INITIAL)
        self.assertEqual((round(g["pitch"], 6), round(g["yaw"], 6)), (60.0, -4.0))

    def test_zoom_grows_with_progress_and_the_disc_leaves_at_100_percent(self):
        scales = [m.boot_geometry(p / 10, 1, self.W, self.H, INITIAL)["scale"] for p in range(11)]
        self.assertEqual(scales[0], 1.0)
        self.assertEqual(scales, sorted(scales))
        full = m.boot_geometry(1.0, 1, self.W, self.H, INITIAL)
        self.assertFalse(full["visible"])
        # at 100% the projected aperture covers the whole window
        aperture = min(self.W * 0.78, self.H * 0.97) * m.APERTURE_RATIO * m.aperture_foreshortening()
        self.assertGreater(aperture * full["scale"], math.hypot(self.W, self.H))

    def test_progress_is_smoothed_toward_the_measured_value_and_never_runs_backward(self):
        b = m.BootMotion(INITIAL)
        b.set_progress(50)
        last = 0
        for _ in range(200):
            b.advance(1 / 60)
            self.assertGreaterEqual(b.position, last)
            last = b.position
        self.assertAlmostEqual(b.position, 0.5, places=2)
        b.set_progress(20)
        self.assertEqual(b.target, 0.5)

    def test_spin_slows_to_seat_then_speeds_up_with_progress(self):
        b = m.BootMotion(INITIAL)
        start = b.spin
        b.advance(0.1)
        self.assertAlmostEqual((start - b.spin) % 360, 4.5, delta=0.3)  # about 45 degrees a second at first
        seated = m.BootMotion(INITIAL)
        for _ in range(100):
            seated.advance(0.02)
        before = seated.spin
        seated.advance(0.1)
        slow = (before - seated.spin) % 360
        fast = m.BootMotion(INITIAL)
        fast.set_progress(100)
        for _ in range(400):
            fast.advance(0.02)
        before = fast.spin
        fast.advance(0.01)
        quick = (before - fast.spin) % 360
        self.assertGreater(quick / 0.01, slow / 0.1 * 5)

    def test_long_frames_are_capped_so_a_stall_does_not_jump(self):
        b = m.BootMotion(INITIAL)
        b.advance(5.0)
        self.assertLessEqual(b.elapsed, 0.12 + 1e-9)

    def test_reduced_motion_shows_a_seated_static_disc_without_zoom_or_spin(self):
        b = m.BootMotion(INITIAL, reduced=True)
        b.set_progress(60)
        b.advance(1.0)
        g = b.geometry(self.W, self.H)
        self.assertEqual(g["scale"], 1.0)
        self.assertEqual(b.spin, 0.0)
        self.assertAlmostEqual(g["x"], self.W / 2)
        self.assertTrue(g["visible"])
        b.set_progress(100)
        self.assertFalse(b.geometry(self.W, self.H)["visible"])


if __name__ == "__main__":
    unittest.main()
