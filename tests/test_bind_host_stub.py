# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from tools.runtime.bind_host_stub import bind_host_stub, main

PRIVATE = Path(__file__).resolve().parents[1] / "private"

GENERATED = (
    b"#include <stdexcept>\r\n"
    b'#include "ps2_runtime_macros.h"\r\n'
    b"void FUN_00122dd0_0x122dd0(uint8_t* rdram, R5900Context* ctx, PS2Runtime *runtime) {\r\n"
    b"    // synthetic recompiled body\r\n"
    b"}\r\n"
)

# The PS2Recomp-Fixer generator's output for a function listed in the profile's `stubs`.
EXPECTED_STUB = (
    b'#include "ps2_runtime.h"\r\n'
    b'#include "ps2_syscalls.h"\r\n'
    b'#include "ps2_stubs.h"\r\n'
    b"#ifdef _DEBUG\r\n"
    b'#include "ps2_log.h"\r\n'
    b"#endif\r\n"
    b"\r\n"
    b"void FUN_00122dd0_0x122dd0(uint8_t* rdram, R5900Context* ctx, PS2Runtime *runtime) {\r\n"
    b"#ifdef _DEBUG\r\n"
    b'    PS_LOG_ENTRY("FUN_00122dd0_0x122dd0");\r\n'
    b"#endif\r\n"
    b"    ctx->pc = getRegU32(ctx, 31);\r\n"
    b"    ps2_stubs::vsprintf(rdram, ctx, runtime); \r\n"
    b"}\r\n"
)


class BindHostStubTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.runner = Path(self._tmp.name)
        self.source = self.runner / "FUN_00122dd0_0x122dd0.cpp"
        self.source.write_bytes(GENERATED)

    def tearDown(self):
        self._tmp.cleanup()

    def test_replaces_recompiled_body_with_generator_stub_wrapper(self):
        self.assertTrue(bind_host_stub(self.runner, 0x122DD0, "vsprintf"))
        self.assertEqual(self.source.read_bytes(), EXPECTED_STUB)

    def test_second_run_reports_no_change(self):
        bind_host_stub(self.runner, 0x122DD0, "vsprintf")
        self.assertFalse(bind_host_stub(self.runner, 0x122DD0, "vsprintf"))
        self.assertEqual(self.source.read_bytes(), EXPECTED_STUB)

    def test_refuses_address_without_generated_function(self):
        with self.assertRaisesRegex(ValueError, "0x122e10"):
            bind_host_stub(self.runner, 0x122E10, "vsprintf")
        self.assertEqual(self.source.read_bytes(), GENERATED)

    def test_command_line_refuses_runner_outside_private(self):
        with self.assertRaises(SystemExit) as refused, contextlib.redirect_stderr(io.StringIO()):
            main([str(self.runner), "0x122dd0", "vsprintf"])
        self.assertEqual(refused.exception.code, 2)
        self.assertEqual(self.source.read_bytes(), GENERATED)

    def test_check_reports_pending_binding_without_writing(self):
        PRIVATE.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=PRIVATE) as tmp:
            source = Path(tmp) / self.source.name
            source.write_bytes(GENERATED)
            args = [tmp, "0x122dd0", "vsprintf"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--check", *args]), 1)
                self.assertEqual(source.read_bytes(), GENERATED)
                self.assertEqual(main(args), 0)
                self.assertEqual(main(["--check", *args]), 0)
