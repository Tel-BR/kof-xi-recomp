# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Launcher music: an original synthesized loop, off by default, paused while the game starts."""

import io
import unittest
import wave

from tools.launcher.music import LAUNCHER_LOOP_SECONDS, MusicPlayer, launcher_loop, load_custom_loop, render_loop


class FakeBackend:
    available = True

    def __init__(self):
        self.calls = []

    def play(self, wav):
        self.calls.append("play")

    def stop(self):
        self.calls.append("stop")


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.data = render_loop()
        self.wav = wave.open(io.BytesIO(self.data))

    def test_it_is_a_mono_16_bit_wav_of_the_loop_length(self):
        self.assertEqual((self.wav.getnchannels(), self.wav.getsampwidth()), (1, 2))
        seconds = self.wav.getnframes() / self.wav.getframerate()
        self.assertAlmostEqual(seconds, LAUNCHER_LOOP_SECONDS, delta=0.01)

    def test_it_is_quiet_and_not_silent(self):
        import array
        samples = array.array("h", self.wav.readframes(self.wav.getnframes()))
        peak = max(abs(s) for s in samples)
        self.assertGreater(peak, 500)
        self.assertLess(peak, 32767 * 0.3)

    def test_the_loop_point_has_no_click(self):
        import array
        samples = array.array("h", self.wav.readframes(self.wav.getnframes()))
        self.assertLess(abs(samples[0]), 800)
        self.assertLess(abs(samples[-1]), 800)

    def test_it_is_deterministic(self):
        self.assertEqual(render_loop(), self.data)


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.player = MusicPlayer(self.backend)

    def test_it_is_off_by_default_and_plays_nothing(self):
        self.assertFalse(self.player.enabled)
        self.assertFalse(self.player.playing)
        self.assertEqual(self.backend.calls, [])

    def test_toggling_on_plays_and_off_silences(self):
        self.player.set_enabled(True)
        self.assertTrue(self.player.playing)
        self.player.set_enabled(False)
        self.assertFalse(self.player.playing)
        self.assertEqual(self.backend.calls, ["play", "stop"])

    def test_it_does_not_restart_when_nothing_changed(self):
        self.player.set_enabled(True)
        self.player.set_enabled(True)
        self.assertEqual(self.backend.calls, ["play"])

    def test_suspending_for_startup_silences_and_resuming_restores_it_only_if_enabled(self):
        self.player.set_enabled(True)
        self.player.set_suspended(True)
        self.assertFalse(self.player.playing)
        self.player.set_suspended(False)
        self.assertTrue(self.player.playing)
        self.assertEqual(self.backend.calls, ["play", "stop", "play"])

        self.player.set_enabled(False)
        self.player.set_suspended(True)
        self.player.set_suspended(False)
        self.assertFalse(self.player.playing)

    def test_an_unavailable_backend_leaves_music_off_and_says_so(self):
        self.backend.available = False
        self.player.set_enabled(True)
        self.assertFalse(self.player.enabled)
        self.assertTrue(self.player.error)
        self.assertEqual(self.backend.calls, [])

    def test_a_backend_that_fails_turns_music_off_with_a_message(self):
        def boom(wav):
            raise RuntimeError("no sound device")
        self.backend.play = boom
        self.player.set_enabled(True)
        self.assertFalse(self.player.enabled)
        self.assertIn("no sound device", self.player.error)




class CustomLoopTests(unittest.TestCase):
    def _wav(self, path, width=2, frames=100):
        import wave
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(width)
            w.setframerate(22050)
            w.writeframes(b"\x00" * width * frames)

    def test_valid_wav_replaces_the_synthesized_loop(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "loop.wav"
            self._wav(path)
            self.assertEqual(launcher_loop(path), path.read_bytes())

    def test_missing_or_unusable_file_falls_back(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "none.wav"
            self.assertIsNone(load_custom_loop(missing))
            self.assertEqual(launcher_loop(missing), render_loop())
            bad = Path(folder) / "bad.wav"
            bad.write_bytes(b"not a wav")
            self.assertIsNone(load_custom_loop(bad))
            eight_bit = Path(folder) / "eight.wav"
            self._wav(eight_bit, width=1)
            self.assertIsNone(load_custom_loop(eight_bit))


if __name__ == "__main__":
    unittest.main()
