#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Bind one recompiled guest function in private runner sources to an existing host stub."""

import argparse
from pathlib import Path
import sys

# Byte-for-byte what the PS2Recomp-Fixer generator (c5a7148) writes for a function listed in the
# profile's `stubs`, including the space after the call, so a later regeneration leaves the file unchanged.
STUB_TEMPLATE = (
    '#include "ps2_runtime.h"\r\n'
    '#include "ps2_syscalls.h"\r\n'
    '#include "ps2_stubs.h"\r\n'
    "#ifdef _DEBUG\r\n"
    '#include "ps2_log.h"\r\n'
    "#endif\r\n"
    "\r\n"
    "void {name}(uint8_t* rdram, R5900Context* ctx, PS2Runtime *runtime) {{\r\n"
    "#ifdef _DEBUG\r\n"
    '    PS_LOG_ENTRY("{name}");\r\n'
    "#endif\r\n"
    "    ctx->pc = getRegU32(ctx, 31);\r\n"
    "    ps2_stubs::{stub}(rdram, ctx, runtime); \r\n"
    "}}\r\n"
)


def bind_host_stub(runner, address, stub, check=False):
    """Return True if the function was not yet bound (and, unless check, bind it now)."""
    matches = sorted(Path(runner).glob(f"*_0x{address:x}.cpp"))
    if len(matches) != 1:
        raise ValueError(f"expected one generated function at {address:#x}, found {len(matches)}")
    path = matches[0]
    wrapper = STUB_TEMPLATE.format(name=path.stem, stub=stub).encode("ascii")
    if path.read_bytes() == wrapper:
        return False
    if not check:
        path.write_bytes(wrapper)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report only; exit 1 if the binding is missing")
    parser.add_argument("runner", type=Path, help="directory of generated runner sources (under private/)")
    parser.add_argument("address", type=lambda text: int(text, 0), help="guest function address, e.g. 0x122dd0")
    parser.add_argument("stub", help="ps2_stubs handler name, e.g. vsprintf")
    args = parser.parse_args(argv)
    private = Path(__file__).resolve().parents[2] / "private"
    if not args.runner.resolve().is_relative_to(private):
        parser.error("runner sources must be under the ignored private directory")
    try:
        pending = bind_host_stub(args.runner, args.address, args.stub, check=args.check)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if not pending:
        state = "already bound"
    elif args.check:
        state = "needs binding"
    else:
        state = "bound"
    print(f"{args.address:#x} -> ps2_stubs::{args.stub}: {state}")
    return 1 if args.check and pending else 0


if __name__ == "__main__":
    sys.exit(main())
