# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""The launcher picture: geometry, the screens' clickable regions, scrolling and a render of every view.

These run without a window: the screens draw on Pillow layers. The disc uses a small texture here to stay fast."""

import math
import unittest

from tools.launcher import controls
from tools.launcher.ui import draw
from tools.launcher.ui.disc import CENTER, DiscArt, bead_positions, plane_beads
from tools.launcher.ui.layout import MIN_HEIGHT, MIN_WIDTH, Metrics
from tools.launcher.ui.motion import DiscMotion
from tools.launcher.ui.scene import Scene
from tools.launcher.ui.screens import UiView, draw_controls, draw_home, draw_options
from tools.launcher.ui.svgmini import render_svg
from tools.launcher.ui.scene import ASSETS


class FakeMusic:
    enabled = False


class FakeBoot:
    state = "running"
    elapsed = 75.0
    message = ""
    log_lines = ["[vu1] Ready"]

    class progress:
        stage = 1
        percent = 40
        label = "System modules"


class FakeState:
    """The parts of LauncherState the screens read."""

    def __init__(self, view="home", layout=True):
        self.view = view
        self.layout = object() if layout else None
        self.locate_error = "" if layout else "ps2EntryRunner.exe was not found."
        self.bindings = controls.default_bindings()
        self.capture = None
        self.status = ""
        self.status_is_error = False
        self.iso_text = "ORIGINAL GAME ISO NOT FOUND"
        self.iso_checked = False
        self.music = FakeMusic()
        self.boot = None
        self.boot_failure = ""
        self.last_logs = []


def ids(frame):
    return [h.id for h in frame.hits]


class MetricsTests(unittest.TestCase):
    def test_stage_is_limited_to_1180_by_920_and_centred(self):
        m = Metrics(1920, 1200)
        x, y, w, h = m.stage
        self.assertEqual((w, h), (1180, 920))
        self.assertEqual((x, y), (370, 140))

    def test_field_insets_match_the_reference(self):
        m = Metrics(1280, 800)
        sx, sy, sw, sh = m.stage
        fx, fy, fw, fh = m.field
        self.assertAlmostEqual(fx - sx, 0.0375 * sw)
        self.assertAlmostEqual(fy - sy, 0.048 * sh)
        self.assertAlmostEqual(fw, sw * 0.925)
        self.assertAlmostEqual(fh, sh * 0.904)

    def test_viewport_clamps(self):
        self.assertEqual(Metrics(1280, 800).action_height, 54.4)
        self.assertEqual(Metrics(1280, 1400).action_height, 61)
        self.assertEqual(Metrics(MIN_WIDTH, MIN_HEIGHT).action_height, 41.48)
        self.assertEqual(Metrics(2000, 1000).banner_text, 61)


class DrawTests(unittest.TestCase):
    def test_wrap_and_fit(self):
        lines = draw.wrap("one two three four five six", "arial", 14, 70)
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines), "one two three four five six")
        self.assertTrue(draw.fit("a very long label that cannot fit", "arial", 14, 60).endswith("…"))

    def test_rounded_shape_leaves_square_corners_empty(self):
        s = draw.Surface((60, 30))
        s.shape((0, 0, 60, 30), (0, 99, 99, 0), "#ff0000")
        self.assertEqual(s.img.getpixel((1, 1))[3], 255)        # left corners are square
        self.assertEqual(s.img.getpixel((58, 1))[3], 0)         # right corners are round
        self.assertEqual(s.img.getpixel((30, 15)), (255, 0, 0, 255))

    def test_border_is_painted_over_a_translucent_fill(self):
        s = draw.Surface((40, 20))
        s.shape((0, 0, 40, 20), 0, "#00000080", "#ffb151", 3)
        self.assertEqual(s.img.getpixel((1, 10))[:3], (255, 177, 81))
        self.assertEqual(s.img.getpixel((20, 10))[3], 128)

    def test_text_stroke_is_painted_behind_the_fill(self):
        s = draw.Surface((200, 50))
        s.text(10, 25, "VIDEO", "black", 30, "#d76f1d", stroke=2.2)
        pixels = [s.img.getpixel((x, y)) for x in range(200) for y in range(50)]
        self.assertTrue(any(p[:3] == (255, 255, 255) and p[3] == 255 for p in pixels))   # the white outline
        self.assertTrue(any(p[:3] == (0xd7, 0x6f, 0x1d) and p[3] == 255 for p in pixels))  # the orange fill


class AssetTests(unittest.TestCase):
    def test_controller_diagram_renders_with_content(self):
        img = render_svg(ASSETS / "controller-layout.svg", 240, 150)
        self.assertEqual(img.size, (240, 150))
        self.assertGreater(img.getchannel("A").getbbox()[2], 100)

    def test_background_renders(self):
        img = render_svg(ASSETS / "kof-menu-bg.svg", 200, 120, "slice", ss=1)
        self.assertEqual(img.size, (200, 120))


class BeadTests(unittest.TestCase):
    def test_spin_is_undone_so_beads_ignore_the_turning_face(self):
        """After the plane is turned by `spin` (clockwise positive) a bead sits where the roll puts it."""
        for spin in (0.0, 37.0, 200.0):
            plain = bead_positions(1.3, 0.4)
            laid = plane_beads(1.3, 3.0, -4.0, spin, frozen_downhill=0.4)
            a = math.radians(spin)
            for (x, y, r), (u, v, r2) in zip(plain, laid):
                du, dv = u - CENTER, v - CENTER
                rx, ry = du * math.cos(a) - dv * math.sin(a), du * math.sin(a) + dv * math.cos(a)
                self.assertAlmostEqual(rx, x - CENTER, places=6)
                self.assertAlmostEqual(ry, y - CENTER, places=6)
                self.assertEqual(r, r2)

    def test_beads_are_drawn_into_the_disc_texture(self):
        art = DiscArt(px=160)
        without = art.flat(1.0)
        with_beads = art.flat(1.0, plane_beads(1.0, 3.0, -4.0, 0.0))
        self.assertNotEqual(without.tobytes(), with_beads.tobytes())


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.m = Metrics(1280, 800)
        self.ui = UiView()

    def test_home_has_the_four_actions_and_two_rows(self):
        frame = draw_home(self.m, FakeState(), self.ui)
        self.assertEqual(set(ids(frame)), {"play", "online", "options", "color_edit", "iso", "music"})
        enabled = {h.id for h in frame.hits if h.enabled}
        self.assertEqual(enabled, {"play", "options", "iso", "music"})
        self.assertEqual(frame.order, ["play", "options", "iso", "music"])
        tips = {h.id: h.tip for h in frame.hits}
        self.assertEqual(tips["online"], "Coming soon")
        self.assertEqual(tips["color_edit"], "Coming soon")

    def test_home_actions_follow_the_reference_geometry(self):
        frame = draw_home(self.m, FakeState(), self.ui)
        hits = {h.id: h.rect for h in frame.hits}
        fx, fy, fw, fh = self.m.field
        h = self.m.action_height
        self.assertAlmostEqual(hits["play"][0], fx)
        self.assertAlmostEqual(hits["options"][3], fy + fh - 0.051 * fh)
        self.assertAlmostEqual(hits["play"][3] - hits["play"][1], h)
        # the group is 67.5% of the field wide; the Online pill spans it, 9 px in and 7 px down
        self.assertAlmostEqual(hits["online"][2], fx + 0.675 * fw)
        self.assertAlmostEqual(hits["online"][0], fx + 9)
        self.assertAlmostEqual(hits["online"][1], hits["play"][1] + 7)
        self.assertAlmostEqual(hits["play"][2] - fx, 0.675 * fw * 1.94 / 2.94)

    def test_play_and_options_are_off_when_the_runner_is_missing(self):
        frame = draw_home(self.m, FakeState(layout=False), self.ui)
        enabled = {h.id for h in frame.hits if h.enabled}
        self.assertEqual(enabled, {"iso", "music"})

    def test_options_lists_its_controls_and_footer(self):
        frame = draw_options(self.m, FakeState("options"), self.ui)
        self.assertEqual(frame.order, ["controls_open", "show_logs", "save", "exit"])
        self.assertTrue(set(frame.order) <= set(ids(frame)))

    def test_controls_has_both_slots_for_all_sixteen_actions(self):
        frame = draw_controls(self.m, FakeState("controls"), self.ui)
        slots = [i for i in ids(frame) if i.startswith("key:")]
        self.assertEqual(len(slots), 32)
        self.assertEqual({i.split(":")[1] for i in slots}, set(controls.DEFAULTS))
        self.assertEqual(frame.order[-3:], ["restore", "save", "back"])
        # left group first (L2, L1, Up...), then the right one
        self.assertEqual(frame.order[0], "key:key_l2:0")
        self.assertEqual(frame.order[16], "key:key_r2:0")

    def test_capture_draws_the_capture_pill(self):
        state = FakeState("controls")
        plain = draw_controls(self.m, state, self.ui)
        state.capture = ("key_up", 0)
        capturing = draw_controls(self.m, state, self.ui)
        rect = next(h.rect for h in capturing.hits if h.id == "key:key_up:0")
        x, y = int((rect[0] + rect[2]) / 2), int(rect[1] + 5)
        self.assertNotEqual(plain.layer.img.getpixel((x, y)), capturing.layer.img.getpixel((x, y)))

    def test_small_window_scrolls_controls_and_moves_the_hits(self):
        m = Metrics(MIN_WIDTH, MIN_HEIGHT)
        state = FakeState("controls")
        top = draw_controls(m, state, UiView(scroll=0))
        self.assertGreater(top.max_scroll, 0)
        scrolled = draw_controls(m, state, UiView(scroll=top.max_scroll))
        def hit(frame, id):
            return next(h for h in frame.hits if h.id == id)
        # the first row moves up by the scroll distance; the last row, out of view at the top, comes into view
        self.assertAlmostEqual(hit(top, "key:key_l2:0").rect[1] - hit(scrolled, "key:key_l2:0").rect[1], top.max_scroll, places=1)
        # the last row is reachable once scrolled to the end; whether it is also visible at the top depends on the font
        # metrics of the machine, so only the end state and the visible/enabled consistency are asserted
        self.assertTrue(hit(scrolled, "key:key_select:0").enabled)
        for frame in (top, scrolled):
            y0, y1 = frame.viewport[1], frame.viewport[3]
            for h in frame.hits:
                if h.id.startswith("key:"):
                    self.assertEqual(h.enabled, h.rect[3] > y0 and h.rect[1] < y1 and h.rect != (0, 0, 0, 0), h.id)

    def test_log_pane_shows_the_last_start_after_startup_is_over(self):
        state = FakeState("options")
        state.last_logs = ["[raylib] window ready"]
        shown = draw_options(self.m, state, UiView(show_logs=True))
        empty = draw_options(self.m, FakeState("options"), UiView(show_logs=True))
        self.assertNotEqual(shown.layer.img.tobytes(), empty.layer.img.tobytes())

    def test_a_refused_play_is_visible_on_home(self):
        state = FakeState("home")
        quiet = draw_home(self.m, state, self.ui)
        state.status, state.status_is_error = "game.ini could not be saved.", True
        loud = draw_home(self.m, state, self.ui)
        self.assertNotEqual(quiet.layer.img.tobytes(), loud.layer.img.tobytes())

    def test_large_window_needs_no_scroll(self):
        self.assertEqual(draw_controls(Metrics(1280, 800), FakeState("controls"), self.ui).max_scroll, 0)


class SceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = DiscArt(px=160)

    def render(self, view, size=(1000, 700), boot=False):
        state = FakeState(view)
        if boot:
            state.boot = FakeBoot()
        scene = Scene(self.art)
        motion = DiscMotion()
        motion.advance(0.5, 0.5)
        m = Metrics(*size)
        ui = UiView(progress_shown=40.0)
        return scene, scene.render(m, state, ui, motion, None, 1.0), state, ui, m

    def test_every_view_renders_a_window_sized_picture(self):
        for view in ("home", "options", "controls", "boot"):
            scene, image, *_ = self.render(view, boot=(view == "boot"))
            self.assertEqual(image.size, (1000, 700))
            self.assertEqual(image.mode, "RGB")
            self.assertIsNotNone(scene.frame)

    def test_shell_surrounds_the_white_field(self):
        scene, image, state, ui, m = self.render("home")
        self.assertEqual(image.getpixel((2, 2)), (8, 8, 8))   # black #080808 outside the stage
        fx, fy, fw, fh = m.field
        self.assertEqual(image.getpixel((round(fx + 8), round(fy + fh - 8)))[0] > 200, True)  # white inset

    def test_settings_shade_darkens_the_field(self):
        _, home, *_ = self.render("home")
        _, options, _, _, m = self.render("options")
        fx, fy, fw, fh = m.field
        point = (round(fx + 20), round(fy + fh / 2))
        self.assertLess(sum(options.getpixel(point)), sum(home.getpixel(point)))

    def test_lower_quality_keeps_the_picture_size_and_layout(self):
        state = FakeState("home")
        scene = Scene(self.art)
        scene.quality = 0.5
        motion = DiscMotion()
        image = scene.render(Metrics(1000, 700), state, UiView(), motion, None, 1.0)
        self.assertEqual(image.size, (1000, 700))
        hit = next(h for h in scene.frame.hits if h.id == "play")
        self.assertEqual(image.getpixel((round(hit.rect[0] + 4), round((hit.rect[1] + hit.rect[3]) / 2)))[:3], (215, 111, 29))

    def test_disc_hit_finds_the_printed_ring_but_not_the_hole(self):
        scene, image, state, ui, m = self.render("home")
        fx, fy, fw, fh = m.field
        self.assertFalse(scene.disc_hit(3, 3))
        found = any(scene.disc_hit(fx + fw * f, fy + fh * g) for f in (0.7, 0.8, 0.9) for g in (0.2, 0.35, 0.5))
        self.assertTrue(found)

    def test_tooltip_for_a_disabled_action(self):
        state = FakeState("home")
        scene = Scene(self.art)
        motion = DiscMotion()
        m = Metrics(1000, 700)
        plain = scene.render(m, state, UiView(), motion, None, 1.0)
        frame = scene.frame
        online = next(h for h in frame.hits if h.id == "online")
        ui = UiView(hover="online", pointer=(int(online.rect[0] + 20), int(online.rect[1] + 10)))
        hovered = scene.render(m, state, ui, motion, None, 1.0)
        self.assertNotEqual(plain.tobytes(), hovered.tobytes())


if __name__ == "__main__":
    unittest.main()
