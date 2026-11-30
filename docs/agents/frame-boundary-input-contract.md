# Frame boundary and per-frame input latch contract

_PT-BR: contrato do limite de quadro e do retrato de entrada por quadro (#31, pai #6). Arquivo operacional para agentes, só em inglês._

Status: reference model and tests done in the repo; the runtime patch is **not** done. Executable spec: `tools/runtime/frame_input.py`, tests in `tests/test_frame_input.py` (`python -m unittest tests.test_frame_input`). Decision source: `docs/adr/0002-iop-rollback-and-subsystems.md`.

## Contract the runtime patch must satisfy

1. **Frame boundary.** One simulated frame ends when all guest threads are parked. A hook list fires once per frame, in registration order, after the park, with the frame index and the latched snapshots. Nothing in guest code runs while hooks fire.
2. **Latch.** At the start of frame N the boundary reads the input source exactly once per port and stores two 18-byte snapshots (or "no pad"). This is the only place the host input source is read.
3. **Reads.** Every `scePadRead` inside frame N returns the latched snapshot of its port, however many times it is called. A read outside a frame is a bug and must fail loudly.
4. **Snapshot layout.** 18 bytes per port, the same as one port of a `.p2m2` frame: 2 button bytes, 4 stick bytes, 12 pressure bytes. An all-zero packet means no pad, matching `P2m2Replay::sample`.
5. **Offline injection.** The input source is a function `(frame, port) -> snapshot`. A recorded stream is read by frame index only, never by host time. Exhausted streams give "no pad" by default and an error in strict mode.
6. **Repeatability.** Identical streams give an identical trace of frame indices, latched snapshots and pad reads, summarised by `trace_digest`. The runtime test should compare this digest across two independent runs.

## Where this lands in the runtime (proposed, not verified)

Read from the existing patches, not tested against a build:

- The frame boundary is the per-vsync step in `EeScheduler.cpp` (the `++m_vsyncTick` site); latching goes at its start and the hook list at its end.
- The input source maps onto `ps2x::run_control::replayPadState` (`ps2_replay_input.h`), which the native pad stubs already consult. `scePadRead` must stop calling the live provider on every call and read the latch instead.
- The `DOD_PAD_SCRIPT` path is host-time open-loop (`menu-input-loop.md`, pitfall 1) and cannot be the injection interface.
- Coordinate with #10, which owns the native pad stubs and the removal of SIO2MAN, PADMAN, MCMAN and MCSERV. Both tickets touch the same read path; #10 should call the latch, not duplicate it.

## Still open for the runtime agent

- Guest thread parking itself (items 1 and 3 above) and the acceptance test on a real fight, which need `private/locks/runtime.lock`.
- Whether the latch point sits before or after the odd/even field CSR update next to `++m_vsyncTick` in `EeScheduler.cpp`; the model does not decide this.
