# GPU runtime milestone · 2026-11-26

The owner confirmed working graphics, keyboard controls and audible playback from the GPU runner. This branch records the launchers, runtime patches and generated-source repair tools. Private inputs, private build state and captures are intentionally local.

## Local rebuild

The installed build uses PS2Recomp-Fixer at `c5a71482dd99f1351bd1ac9d9549098645ddf12c`. Given the configured private checkout, keep `game.ini` alongside the Release runner and build `ps2EntryRunner` with `build_runtime.bat`.

For a new checkout, run `setup.bat --iso <disc>` and then `build_runtime.bat`; see `docs/runtime.md`. `tools/setup/setup_runtime.py` pins the Fixer commit, copies `examples/generic_runner/main.cpp` to `third_party/src/PS2Recomp/ps2xRuntime/src/runner/main.cpp` and applies the five patches from `tools/runtime/patches/` in the order of `tools/setup/manifest.py`. `gpu-port` comes before `replay`. The GPU patch carries the GS changes and the opt-in scheduler workaround. The replay patch carries the runner's keyboard configuration, the .p2m2 reader, the VSync execution limit, and replay input for both libpad and SIO2. The DMA and VU patches are independent of the replay. `gs-display-and-trace` comes last: it carries the `KOF_GS_DISPFIX` DISPLAY rewrite that `run_native.py` enables and the `DOD_IMAGE_TRACE` diagnostics. After generation, setup copies `ps2_recompiled_functions.h` and `ps2_recompiled_stubs.h` into `ps2xRuntime/include`.

At the owner's decision, the recompiler profile (`tools/setup/templates/recomp_fixer.toml.in`) and the symbol map (`tools/setup/templates/symbols.csv`) are committed; they hold addresses and symbol names only. Generated code, function registration tables, captures and the disc stay under `private/`. If `private/symbols.csv` differs from the committed map (the installed checkout's copy lacks the 66 code-tail entries), setup stops instead of overwriting it.

The installed milestone was originally built incrementally, and a fresh checkout now reproduces both the build pipeline and the game behaviour from scratch (`setup.bat --iso <disc>` followed by `build_runtime.bat`; issue #4, 2026-11-29). The committed profile binds `sceCdSearchFile@0x00114290` (`sceCdLayerSearchFile`) to the host `sceCdSearchFile` stub and exposes `entry_001fc9d8@0x001FC9D8` for the indirect `JALR` at `0x1f6200`, allowing the regenerated runner to reach the title screen, main menu, character select and fight on the issue #11 recording.

## Audio from local generation

- Configure the generator with the local symbol boundaries. Remove stubs for `sceSdRemoteInit`, `sceSdTransToIOP` and `sceSdRemote` so the EE SDK can bind and call the actual SDRDRV IOP service. When updating an older generated runner incrementally, install all three regenerated bodies and check that the scheduler continuation at `0x112320` is registered.
- Keep `sceSifAllocIopHeap` and `sceSifFreeIopHeap` paired through the host stub allocator. Remove confirmed speculative analyzer NOP patches for real data stores. In the installed build the CRI reply destination store at `0x201474`, work-size store at `0x1fcf48`, and teardown store at `0x1fd574` were restored. The latter must be restored in all generated copies. `tools/runtime/restore_ee_stores.py ELF RUNNER 0x201474 0x1fcf48 0x1fd574` reads the store encodings from the user's local ELF when repairing stale generated output.
- The current generator reads the correct COP1 `SQRT.S` source. Run `tools/runtime/upgrade_stale_runner.py` after importing older generated code. This fixes the wrong floating-point operand that destabilized the ADX predictor.

The corrected streaming PCM reached a raw correlation above 0.999999 on two channels against an independent ADX decode. The early track in the final mixer correlated at 0.985–0.990 across four measured stereo segments against the PCSX2 recording. The closed-loop mixer measured 47/47 active seconds against the 85% gate. The actual launcher cleared inherited mute and delivered 12 consecutive seconds to the Windows session before the owner confirmed listening.

## Guest string formatting

The game's `vsprintf` at `0x122DD0` formats through a string FILE on the guest stack and calls `vfprintf` at `0x121580`. The host `vfprintf` stub accepts only host file handles, so every call failed and left the fight HUD's stage-number text empty. Keep `vsprintf@0x00122DD0` in the private profile's `stubs`. When updating older generated output, run `python -m tools.runtime.bind_host_stub <runner dir> 0x122dd0 vsprintf`; `--check` reports a missing binding with exit code 1. Issue #11's current-build recording then ran with no `vfprintf` or `vsprintf` errors. See `docs/runtime.md`.

## Replay integration evidence

The first replay implementation reached the requested end field but supplied input only to SIO2. The active KOF XI build uses the EE `scePadRead` stub and the native pad backend. The installed replay source supplies the same packets to that backend as well. The runtime trace records the emulated field used when each controller word changes. The main-menu, character-selection and fight checks use private presentation captures. The 1,000-field replay is an input and end-of-file smoke test. It ends early in boot.

The full Reference Scenario reached a fight and completed at VSync 11,782. All 726 controller-word transitions emitted in the trace matched the recording at their logged field and port. A late portion of the run logged guest `vfprintf` warnings. No full state-hash or frame-exact comparison with the Reference Emulator was performed. Four malformed or incompatible replay headers were rejected before opening a game window.

`build_runtime.bat` rebuilt the configured GPU checkout. The short replay finished at VSync 1,000 when launched through `run_replay.bat`. A synthetic two-port recording verified independent buttons, pressure values, a disconnected packet and end-of-file. The consolidated `run_game.bat` cleared an inherited mute and produced 12 consecutive seconds of Windows audio with a lowest one-second median of 0.215. The Python suite passed all 52 tests. All four runtime patches were applied to source copies from the pinned Fixer revision for a patch consistency check.
