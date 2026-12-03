#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Tests for the frame boundary and per-frame input latch model (ticket #31, parent #6)."""

import struct
import tempfile
import unittest
from pathlib import Path

from tools.runtime.frame_trace_check import compare
from tools.runtime.frame_input import (
    P2M2_FRAME_COUNT_OFFSET, P2M2_HEADER_BYTES, PORT_BYTES, FrameBoundaryError, FrameLoop,
    InjectedInput, digest_runtime_trace, run_stream, trace_digest, trace_preimage)


def pad(button_low, stick=0x80):
    """An 18-byte port packet with one button byte set and the sticks centred."""
    return bytes([button_low, 0xFF, stick, stick, stick, stick]) + bytes(12)


def recording(frames=120):
    return [[pad(i % 251 + 1), pad((i * 7) % 251 + 1) if i % 5 else None] for i in range(frames)]


def polling_guest(loop):
    """A guest that polls both ports several times per frame, like a game's pad loop."""
    for _ in range(3):
        loop.read_pad(0)
        loop.read_pad(1)


class TestLatch(unittest.TestCase):

    def test_every_read_in_a_frame_returns_the_one_latched_snapshot(self):
        source = InjectedInput(recording(4))
        loop = FrameLoop(source.sample)
        rec = loop.run_frame(polling_guest)
        self.assertEqual(len(rec.reads), 6)
        for read in rec.reads:
            self.assertEqual(read.data, rec.latched[read.port])

    def test_source_is_sampled_once_per_port_per_frame(self):
        calls = []
        source = InjectedInput(recording(3))

        def counting(frame, port):
            calls.append((frame, port))
            return source.sample(frame, port)

        loop = FrameLoop(counting)
        for _ in range(3):
            loop.run_frame(polling_guest)
        self.assertEqual(calls, [(f, p) for f in range(3) for p in (0, 1)])

    def test_ports_are_independent(self):
        loop = FrameLoop(InjectedInput([[pad(1), pad(2)]]).sample)
        rec = loop.run_frame(polling_guest)
        self.assertNotEqual(rec.latched[0], rec.latched[1])

    def test_all_zero_packet_means_no_pad(self):
        loop = FrameLoop(InjectedInput([[bytes(PORT_BYTES), pad(1)]]).sample)
        self.assertIsNone(loop.run_frame(polling_guest).latched[0])

    def test_wrong_size_is_rejected(self):
        with self.assertRaises(FrameBoundaryError):
            InjectedInput([[b"\x01", None]])


class TestBoundary(unittest.TestCase):

    def test_reads_while_parked_fail(self):
        loop = FrameLoop(InjectedInput(recording(2)).sample)
        with self.assertRaises(FrameBoundaryError):
            loop.read_pad(0)
        loop.run_frame(polling_guest)
        with self.assertRaises(FrameBoundaryError):
            loop.read_pad(0)

    def test_guest_error_parks_the_guest_and_does_not_advance(self):
        loop = FrameLoop(InjectedInput(recording(2)).sample)

        def failing(l):
            l.read_pad(0)
            raise ValueError("guest crashed")

        with self.assertRaises(ValueError):
            loop.run_frame(failing)
        self.assertEqual(loop.next_frame, 0)
        with self.assertRaises(FrameBoundaryError):
            loop.read_pad(0)

    def test_run_frame_cannot_be_re_entered(self):
        loop = FrameLoop(InjectedInput(recording(2)).sample)
        with self.assertRaises(FrameBoundaryError):
            loop.run_frame(lambda l: l.run_frame(polling_guest))

    def test_hooks_fire_once_per_frame_after_the_guest_parks(self):
        events = []
        loop = FrameLoop(InjectedInput(recording(3)).sample)
        loop.add_boundary_hook(lambda f, latched: events.append(("a", f, loop._latched is None)))
        loop.add_boundary_hook(lambda f, latched: events.append(("b", f, latched[0])))
        for _ in range(2):
            loop.run_frame(polling_guest)
        self.assertEqual([e[:2] for e in events], [("a", 0), ("b", 0), ("a", 1), ("b", 1)])
        self.assertTrue(events[0][2])

    def test_bad_port_is_rejected(self):
        loop = FrameLoop(InjectedInput(recording(1)).sample)
        with self.assertRaises(FrameBoundaryError):
            loop.run_frame(lambda l: l.read_pad(2))

    def test_exhausted_stream_is_absent_or_error_as_configured(self):
        loop = FrameLoop(InjectedInput(recording(1)).sample)
        loop.run_frame(polling_guest)
        self.assertEqual(loop.run_frame(polling_guest).latched, (None, None))
        strict = FrameLoop(InjectedInput(recording(1), on_exhausted="error").sample)
        strict.run_frame(polling_guest)
        with self.assertRaises(FrameBoundaryError):
            strict.run_frame(polling_guest)


class TestRepeatability(unittest.TestCase):

    def test_identical_input_gives_bit_identical_trace_across_independent_runs(self):
        digests = {trace_digest(run_stream(InjectedInput(recording()), 120, polling_guest).trace)
                   for _ in range(5)}
        self.assertEqual(len(digests), 1)

    def test_frame_boundary_timing_is_the_frame_index_sequence(self):
        loop = run_stream(InjectedInput(recording()), 50, polling_guest)
        self.assertEqual([r.frame for r in loop.trace], list(range(50)))

    def test_one_changed_input_changes_the_digest(self):
        base = recording()
        changed = [list(p) for p in base]
        changed[60][0] = pad(0xAA)
        self.assertNotEqual(trace_digest(run_stream(InjectedInput(base), 120, polling_guest).trace),
                            trace_digest(run_stream(InjectedInput(changed), 120, polling_guest).trace))

    def test_read_count_differences_change_the_digest(self):
        once = lambda l: l.read_pad(0)
        twice = lambda l: (l.read_pad(0), l.read_pad(0))
        self.assertNotEqual(trace_digest(run_stream(InjectedInput(recording()), 5, once).trace),
                            trace_digest(run_stream(InjectedInput(recording()), 5, twice).trace))


class TestP2m2(unittest.TestCase):

    def write(self, frames, version=1, savestate=0, count=None):
        header = bytearray(P2M2_HEADER_BYTES)
        header[0] = version
        header[569] = savestate
        struct.pack_into("<I", header, P2M2_FRAME_COUNT_OFFSET, len(frames) if count is None else count)
        body = b"".join(a + b for a, b in frames)
        path = Path(tempfile.mkdtemp()) / "t.p2m2"
        path.write_bytes(bytes(header) + body)
        return path

    def test_loads_frames_and_zero_packets_are_absent(self):
        path = self.write([(pad(1), bytes(PORT_BYTES)), (pad(2), pad(3))])
        source = InjectedInput.from_p2m2(path)
        self.assertEqual(source.frames, 2)
        self.assertEqual(source.sample(0, 0), pad(1))
        self.assertIsNone(source.sample(0, 1))
        self.assertEqual(source.sample(1, 1), pad(3))

    def test_rejects_the_same_files_the_runner_rejects(self):
        for kwargs in ({"version": 2}, {"savestate": 1}, {"count": 3}):
            with self.assertRaises(FrameBoundaryError, msg=str(kwargs)):
                InjectedInput.from_p2m2(self.write([(pad(1), pad(2))], **kwargs))


if __name__ == "__main__":
    unittest.main()


class TestRuntimeTraceFile(unittest.TestCase):
    """The runtime (DOD_FRAME_TRACE) writes the exact byte stream that trace_digest hashes."""

    def test_preimage_hashes_to_trace_digest(self):
        import hashlib
        loop = run_stream(InjectedInput(recording(30)), 30, polling_guest)
        self.assertEqual(hashlib.sha256(trace_preimage(loop.trace)).hexdigest(), trace_digest(loop.trace))

    def test_digest_of_a_runtime_trace_file_matches_the_model(self):
        loop = run_stream(InjectedInput(recording(30)), 30, polling_guest)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frame_trace.bin"
            path.write_bytes(trace_preimage(loop.trace))
            self.assertEqual(digest_runtime_trace(path), trace_digest(loop.trace))

    def test_a_missing_or_empty_trace_file_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FrameBoundaryError):
                digest_runtime_trace(Path(tmp) / "absent.bin")
            empty = Path(tmp) / "empty.bin"
            empty.write_bytes(b"")
            with self.assertRaises(FrameBoundaryError):
                digest_runtime_trace(empty)

    def test_a_truncated_trace_file_is_an_error(self):
        loop = run_stream(InjectedInput(recording(5)), 5, polling_guest)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cut.bin"
            path.write_bytes(trace_preimage(loop.trace)[:-3])
            with self.assertRaises(FrameBoundaryError):
                digest_runtime_trace(path)


class TestAcceptanceCompare(unittest.TestCase):
    """The comparison step of tools/runtime/frame_trace_check.py (the runs themselves need the game)."""

    def test_equal_digests_match(self):
        equal, text = compare(["ab" * 32] * 3)
        self.assertTrue(equal)
        self.assertIn("MATCH", text)

    def test_one_different_digest_is_a_mismatch(self):
        equal, text = compare(["ab" * 32, "cd" * 32])
        self.assertFalse(equal)
        self.assertIn("MISMATCH", text)

    def test_a_single_run_cannot_prove_repeatability(self):
        equal, _ = compare(["ab" * 32])
        self.assertFalse(equal)
