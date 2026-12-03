# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Launcher music: a short original loop synthesized here (no song or audio file is shipped).

A track can replace the synthesized loop without touching the code: put a 16-bit PCM WAV at
private/launcher-music/loop.wav (private/ is not in git, so no song is distributed with the repo). Convert
other formats first, e.g.  ffmpeg -i track.ogg -ac 1 -ar 22050 private/launcher-music/loop.wav

Off by default. Playing and silencing follow the player's choice; the game's own audio is a
separate thing and is never touched. The loop is paused while the game starts.
"""

import functools
import io
import math
import struct
import wave
from pathlib import Path
from typing import Optional

SAMPLE_RATE = 22050
STEP = 0.36
MELODY = [62, 69, 74, None, 65, 72, 77, None, 60, 67, 72, None, 57, 64, 69, None]
BASS = [38, 41, 36, 33]
LAUNCHER_LOOP_SECONDS = len(MELODY) * STEP


CUSTOM_LOOP = Path(__file__).resolve().parents[2] / "private" / "launcher-music" / "loop.wav"


def load_custom_loop(path: Path = CUSTOM_LOOP) -> Optional[bytes]:
    """The player's own WAV when there is a valid one (16-bit PCM, at most 20 MB), otherwise None."""
    try:
        if not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
            return None
        data = path.read_bytes()
        with wave.open(io.BytesIO(data)) as w:
            if w.getsampwidth() != 2 or w.getnframes() == 0:
                return None
        return data
    except (OSError, wave.Error, EOFError):
        return None


def launcher_loop(custom_path: Path = CUSTOM_LOOP) -> bytes:
    """What the music toggle plays: the custom track if present, else the synthesized loop."""
    return load_custom_loop(custom_path) or render_loop()


@functools.lru_cache(maxsize=1)
def render_loop() -> bytes:
    """The loop as a 16-bit mono WAV (same notes and levels as the V2 reference)."""
    length = round(len(MELODY) * STEP * SAMPLE_RATE)
    samples = [0.0] * length

    def add(note, start, duration, volume, overtone):
        first, count = round(start * SAMPLE_RATE), round(duration * SAMPLE_RATE)
        frequency = 440 * 2 ** ((note - 69) / 12)
        for i in range(min(count, length - first)):
            t = i / SAMPLE_RATE
            envelope = min(1.0, t / 0.028) * (1 - t / duration) ** 2
            angle = 2 * math.pi * frequency * t
            samples[first + i] += volume * envelope * (math.sin(angle) + overtone * math.sin(2 * angle))

    for i, note in enumerate(MELODY):
        if note is not None:
            add(note, i * STEP, STEP, 0.065, 0.22)
    for i, note in enumerate(BASS):
        add(note, i * STEP * 4, STEP * 3.9, 0.055, 0.16)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, round(s * 32767)))) for s in samples))
    return buffer.getvalue()


class WinsoundBackend:
    """Plays the loop through the Windows sound API (standard library). Elsewhere it is unavailable."""

    def __init__(self):
        try:
            import winsound
        except ImportError:
            winsound = None
        self._winsound = winsound
        self.available = winsound is not None

    def play(self, wav: bytes) -> None:
        w = self._winsound
        w.PlaySound(wav, w.SND_MEMORY | w.SND_ASYNC | w.SND_LOOP)

    def stop(self) -> None:
        self._winsound.PlaySound(None, self._winsound.SND_PURGE)


class MusicPlayer:
    def __init__(self, backend=None):
        self._backend = backend if backend is not None else WinsoundBackend()
        self._wav: Optional[bytes] = None
        self._enabled = False
        self._suspended = False
        self._playing = False
        self.error = ""

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def playing(self) -> bool:
        return self._playing

    def set_enabled(self, enabled: bool) -> None:
        self.error = ""
        if enabled and not self._backend.available:
            self.error = "Launcher music needs Windows sound playback, which is not available here."
            enabled = False
        self._enabled = enabled
        self._sync()

    def set_suspended(self, suspended: bool) -> None:
        self._suspended = suspended
        self._sync()

    def _sync(self) -> None:
        want = self._enabled and not self._suspended
        if want == self._playing:
            return
        try:
            if want:
                if self._wav is None:
                    self._wav = launcher_loop()
                self._backend.play(self._wav)
            else:
                self._backend.stop()
            self._playing = want
        except Exception as exc:  # the sound device is the player's business: never take the launcher down
            self._enabled = self._playing = False
            self.error = f"Launcher music could not play: {exc}"
