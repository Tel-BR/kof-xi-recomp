# Frame boundary and per-frame input latch contract

_PT-BR: contrato do limite de quadro e do retrato de entrada por quadro (#31, pai #6). Arquivo operacional para agentes, só em inglês._

Status: reference model, tests and the runtime patch are in the repo; the acceptance runs are recorded in `ROADMAP.html` (#31). Executable spec: `tools/runtime/frame_input.py`, tests in `tests/test_frame_input.py` (`python -m unittest tests.test_frame_input`). Runtime patch: `tools/runtime/patches/ps2recomp-fixer-frame-input.patch` (last in `tools/setup/manifest.py` `PATCH_ORDER`). Decision source: `docs/adr/0002-iop-rollback-and-subsystems.md`.

## Contract the runtime patch must satisfy

1. **Frame boundary.** One simulated frame ends when all guest threads are parked. A hook list fires once per frame, in registration order, after the park, with the frame index and the latched snapshots. Nothing in guest code runs while hooks fire.
2. **Latch.** At the start of frame N the boundary reads the input source exactly once per port and stores two 18-byte snapshots (or "no pad"). This is the only place the host input source is read.
3. **Reads.** Every `scePadRead` inside frame N returns the latched snapshot of its port, however many times it is called. A read outside a frame is a bug and must fail loudly.
4. **Snapshot layout.** 18 bytes per port, the same as one port of a `.p2m2` frame: 2 button bytes, 4 stick bytes, 12 pressure bytes. An all-zero packet means no pad, matching `P2m2Replay::sample`.
5. **Offline injection.** The input source is a function `(frame, port) -> snapshot`. A recorded stream is read by frame index only, never by host time. Exhausted streams give "no pad" by default and an error in strict mode.
6. **Repeatability.** Identical streams give an identical trace of frame indices, latched snapshots and pad reads, summarised by `trace_digest`. The runtime test should compare this digest across two independent runs.

## Where this lands in the runtime (implemented)

Header `ps2_frame_input.h` (new, header-only, executor thread only) holds the latch, the read log, the boundary hooks and the trace writer.

- **Frame boundary** is the `VBlankStart` case of `EeScheduler::processEvent`. The EE runs every guest thread on one executor, so no guest code runs inside `processEvent`: that is the park, and no extra thread-parking mechanism is needed. At the top of the case `frame_input::endFrame()` closes frame N-1 (trace record, then the hooks). After `++m_vsyncTick` and the `stopAtVSync` check, `beginFrame(m_vsyncTick)` latches frame N. Frame 0 is latched by `arm()` in `EeScheduler::reset()`, so the frame index equals `m_vsyncTick` and matches the index `P2m2Replay::sample` already used.
- **Sampler** is `dodLatchPadState` (`ps2_pad.cpp`): the `replayPadState` packet for the current tick (false when the recorded packet is all zero, like `P2m2Replay::sample`), else `readHostPadSnapshot(consume=true)`. It is a free function so `ps2_pad.h`, which every generated file includes, stays unchanged and does not trigger a full rebuild.
- **Reads**: `readPadPortData` (`Stubs/Pad.cpp`) takes the 32-byte packet from `frame_input::read()` and builds the libpad data from it as before. While the latch is not armed (tests that call the stub without a scheduler) it falls back to `PSPadBackend::readState`. After a requested stop (`stopAtVSync`) the latch is disarmed, so a late read in the same slice does not abort. Armed and outside a frame, a read prints `[frame-input] FATAL` and aborts.
- **Trace**: `DOD_FRAME_TRACE=<file>` writes, one `fwrite` per frame, the exact byte stream `trace_digest` hashes (`trace_preimage()` in the model). `digest_runtime_trace(path)` checks the structure (whole frames numbered from 0) and returns the SHA-256, so two runs compare with one call. The pad read record holds the latched snapshot returned to the guest, not the libpad bytes after `fillPadStatus`.
- **Repeatability needs `DOD_FRAME_DETERMINISTIC=1`.** The latched snapshots are identical across independent runs either way. The number of `scePadRead` calls per frame is not: `EeScheduler::accountCycles` jumps the EE cycle count up to the next event when the host clock is late (wall-clock catch-up), so the cycle at which a vsync fires depends on host speed. Two real runs of 3000 frames without the variable differed in 218 frames; with it, three runs gave the same `trace_digest`. The variable only disables the catch-up. The default is unchanged, and other host-timed sources (events posted by other threads, `forgiveGsWait`) are not covered yet.
- **Run**: `python -m tools.runtime.frame_trace_check --replay <power-on .p2m2> --frames 3000` (needs `runtime.lock`; opens the game window). It sets `DOD_FRAME_DETERMINISTIC=1` and `DOD_FRAME_TRACE`, runs the runtime twice and compares `digest_runtime_trace` of the files; `--normal` leaves the catch-up on.
- **Limit**: `arm()` runs in `EeScheduler::reset()` and opens the trace file once per process. A second `reset()` in the same process would restart the frame index inside the same file, and `digest_runtime_trace` would reject it.
- **Decided**: the latch point is after `++m_vsyncTick` and before the odd/even CSR update; the CSR update does not feed any pad read, so the order cannot change a read.
- **Not covered**: the IOP SIO2 pad path (`g_dodPadStateProvider`) still reads the provider on its own. #10 removes it together with SIO2MAN and PADMAN; until then it is a second reader of the live source.

## Still open

- #10: stop loading SIO2MAN, PADMAN, MCMAN and MCSERV, so the latch is the only reader of the host input source.
- The `DOD_PAD_SCRIPT` host-time path (`menu-input-loop.md`, pitfall 1) is not an injection interface and was not changed.
