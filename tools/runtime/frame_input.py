#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Reference model of the frame boundary and per-frame input latch (ticket #31, parent #6).

This is the executable specification the runtime patch must match. It contains no game data
and no host timing: a frame is advanced only by calling ``FrameLoop.run_frame``.

Contract (see docs/agents/frame-boundary-input-contract.md):

1. At the start of simulated frame N, the boundary latches exactly one 18-byte snapshot per
   port from the input source (the live pad provider, or an injected recording).
2. While guest code runs, every ``scePadRead`` returns the latched snapshot of that port.
   Reads outside a frame, or before the latch, are errors, never silent fallbacks.
3. When the guest reaches the end of frame N, all guest threads are parked and the boundary
   hooks fire once, in registration order, with the frame index and the latched snapshots.
4. The same input stream always yields the same frame trace (``trace_digest``).

An 18-byte port snapshot is the layout of one port in a ``.p2m2`` replay frame: 2 button bytes,
4 stick bytes and 12 pressure bytes. ``None`` means "no pad present this frame".
"""

import hashlib
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Sequence

PORTS = 2
PORT_BYTES = 18
P2M2_HEADER_BYTES = 606
P2M2_FRAME_COUNT_OFFSET = 561

Snapshot = Optional[bytes]


class FrameBoundaryError(RuntimeError):
    """The frame protocol was violated (read outside a frame, double latch, bad input)."""


def check_port(port):
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port < PORTS:
        raise FrameBoundaryError(f"port must be 0 or 1, got {port!r}")


def normalize_snapshot(snapshot):
    """Return a snapshot as immutable bytes, or None. An all-zero packet means no pad (as in .p2m2)."""
    if snapshot is None:
        return None
    data = bytes(snapshot)
    if len(data) != PORT_BYTES:
        raise FrameBoundaryError(f"port snapshot must be {PORT_BYTES} bytes, got {len(data)}")
    return data if any(data) else None


class InjectedInput:
    """Offline input source: one recorded snapshot pair per frame, read by frame index only."""

    def __init__(self, frames: Sequence[Sequence[Snapshot]], on_exhausted: str = "absent"):
        if on_exhausted not in ("absent", "error"):
            raise ValueError("on_exhausted must be 'absent' or 'error'")
        self._frames = []
        for index, pair in enumerate(frames):
            if len(pair) != PORTS:
                raise FrameBoundaryError(f"frame {index} must hold {PORTS} ports, got {len(pair)}")
            self._frames.append(tuple(normalize_snapshot(s) for s in pair))
        self._on_exhausted = on_exhausted

    @property
    def frames(self) -> int:
        return len(self._frames)

    def sample(self, frame: int, port: int) -> Snapshot:
        check_port(port)
        if frame < 0:
            raise FrameBoundaryError(f"frame must not be negative, got {frame}")
        if frame >= len(self._frames):
            if self._on_exhausted == "error":
                raise FrameBoundaryError(f"input stream exhausted at frame {frame}")
            return None
        return self._frames[frame][port]

    @classmethod
    def from_p2m2(cls, path, on_exhausted: str = "absent"):
        """Load a power-on ``.p2m2`` recording the same way the runner does (header 606 bytes)."""
        raw = Path(path).read_bytes()
        if len(raw) < P2M2_HEADER_BYTES:
            raise FrameBoundaryError("truncated replay header")
        if raw[0] != 1:
            raise FrameBoundaryError("unsupported .p2m2 version")
        if raw[569] != 0:
            raise FrameBoundaryError("savestate-based replays are not supported")
        (count,) = struct.unpack_from("<I", raw, P2M2_FRAME_COUNT_OFFSET)
        frame_bytes = PORTS * PORT_BYTES
        if count == 0 or len(raw) != P2M2_HEADER_BYTES + count * frame_bytes:
            raise FrameBoundaryError("replay length does not match its frame count")
        frames = []
        for i in range(count):
            base = P2M2_HEADER_BYTES + i * frame_bytes
            frames.append([raw[base + p * PORT_BYTES: base + (p + 1) * PORT_BYTES] for p in range(PORTS)])
        return cls(frames, on_exhausted)


@dataclass(frozen=True)
class PadRead:
    port: int
    data: Snapshot


@dataclass(frozen=True)
class FrameRecord:
    frame: int
    latched: tuple          # (Snapshot, Snapshot), what the boundary latched
    reads: tuple            # PadRead in call order, what the guest was given


@dataclass
class FrameLoop:
    """Drives frames: latch, run guest, park, fire boundary hooks."""

    source: Callable[[int, int], Snapshot]      # (frame, port) -> snapshot; e.g. InjectedInput.sample
    next_frame: int = 0
    hooks: List[Callable[[int, tuple], None]] = field(default_factory=list)
    trace: List[FrameRecord] = field(default_factory=list)
    _latched: Optional[tuple] = field(default=None, init=False, repr=False)
    _reads: Optional[list] = field(default=None, init=False, repr=False)

    def add_boundary_hook(self, hook: Callable[[int, tuple], None]) -> None:
        self.hooks.append(hook)

    def read_pad(self, port: int) -> Snapshot:
        """What ``scePadRead`` returns. Only valid while the guest is running a frame."""
        check_port(port)
        if self._latched is None:
            raise FrameBoundaryError("scePadRead outside a frame: the guest is parked")
        data = self._latched[port]
        self._reads.append(PadRead(port, data))
        return data

    def run_frame(self, guest: Callable[["FrameLoop"], None]) -> FrameRecord:
        """Run one simulated frame. ``guest`` stands for all guest threads until they park."""
        if self._latched is not None:
            raise FrameBoundaryError("run_frame re-entered while a frame is running")
        frame = self.next_frame
        latched = tuple(normalize_snapshot(self.source(frame, p)) for p in range(PORTS))
        self._latched, self._reads = latched, []
        try:
            guest(self)
        finally:
            reads = tuple(self._reads)
            self._latched = self._reads = None      # guest is parked; later reads must fail
        record = FrameRecord(frame, latched, reads)
        self.trace.append(record)
        self.next_frame = frame + 1
        for hook in self.hooks:
            hook(frame, latched)
        return record


def trace_preimage(trace: Sequence[FrameRecord]) -> bytes:
    """The byte stream ``trace_digest`` hashes: frame index, latched snapshots and every pad read, in order.

    Per frame: u64 index, then for each port ``00`` (no pad) or ``01`` + 18 bytes, then u32 read count, then per
    read u8 port and ``00`` or ``01`` + 18 bytes (all little endian). The runtime writes this same layout to the
    file named by ``DOD_FRAME_TRACE`` (one frame per write), so its digest is ``digest_runtime_trace(path)``.
    """
    out = bytearray()
    for rec in trace:
        out += struct.pack("<Q", rec.frame)
        for snap in rec.latched:
            out += b"\x00" if snap is None else b"\x01" + snap
        out += struct.pack("<I", len(rec.reads))
        for read in rec.reads:
            out += struct.pack("<B", read.port)
            out += b"\x00" if read.data is None else b"\x01" + read.data
    return bytes(out)


def trace_digest(trace: Sequence[FrameRecord]) -> str:
    """SHA-256 over frame indices, latched snapshots and every pad read, in order."""
    return hashlib.sha256(trace_preimage(trace)).hexdigest()


def digest_runtime_trace(path) -> str:
    """SHA-256 of a trace file written by the runtime (``DOD_FRAME_TRACE``), after checking its structure.

    The file must hold whole frames numbered 0, 1, 2, ... so a cut-off or reordered file is an error, not a
    digest that happens to differ. Equal files from two independent runs give equal digests.
    """
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise FrameBoundaryError(f"cannot read frame trace: {exc}") from exc
    if not raw:
        raise FrameBoundaryError("frame trace is empty")
    pos, frame = 0, 0

    def take(count):
        nonlocal pos
        if pos + count > len(raw):
            raise FrameBoundaryError(f"frame trace is truncated inside frame {frame}")
        chunk = raw[pos:pos + count]
        pos += count
        return chunk

    def take_snapshot():
        flag = take(1)[0]
        if flag == 0:
            return
        if flag != 1:
            raise FrameBoundaryError(f"bad snapshot flag {flag} in frame {frame}")
        take(PORT_BYTES)

    while pos < len(raw):
        (index,) = struct.unpack("<Q", take(8))
        if index != frame:
            raise FrameBoundaryError(f"frame trace jumps from {frame - 1} to {index}")
        for _ in range(PORTS):
            take_snapshot()
        (reads,) = struct.unpack("<I", take(4))
        for _ in range(reads):
            if take(1)[0] >= PORTS:
                raise FrameBoundaryError(f"bad port in a pad read of frame {frame}")
            take_snapshot()
        frame += 1
    return hashlib.sha256(raw).hexdigest()


def run_stream(source, frames: int, guest: Callable[[FrameLoop], None]) -> FrameLoop:
    """Convenience: a fresh loop over ``frames`` frames, as an independent run."""
    loop = FrameLoop(source.sample if hasattr(source, "sample") else source)
    for _ in range(frames):
        loop.run_frame(guest)
    return loop
