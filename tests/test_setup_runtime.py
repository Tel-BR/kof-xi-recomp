# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
import hashlib
import tempfile
import unittest
from pathlib import Path

from tools.setup import manifest
from tools.setup.setup_runtime import (
    GENERATED_HEADERS,
    REPO_ROOT,
    Layout,
    SetupError,
    copy_generated_headers,
    find_iso,
    render_template,
    require_private,
    install_symbols,
    verify_sha256,
)

TEMPLATES = REPO_ROOT / "tools" / "setup" / "templates"
PATCH_DIR = REPO_ROOT / "tools" / "runtime" / "patches"


class RenderTemplateTests(unittest.TestCase):
    def test_replaces_every_placeholder_with_forward_slash_paths(self):
        text = 'input = "@ELF@"\noutput = "@RUNNER_DIR@/"\n'
        rendered = render_template(
            text, {"ELF": Path(r"C:\k\private\extracted\SLUS_216.87"), "RUNNER_DIR": Path(r"C:\k\runner")}
        )
        self.assertEqual(rendered, 'input = "C:/k/private/extracted/SLUS_216.87"\noutput = "C:/k/runner/"\n')

    def test_rejects_a_placeholder_without_a_value(self):
        with self.assertRaises(SetupError) as ctx:
            render_template('input = "@ELF@"\niso = @ISO@\n', {"ELF": Path("x")})
        self.assertIn("@ISO@", str(ctx.exception))

    def test_rejects_a_value_the_template_does_not_use(self):
        with self.assertRaises(SetupError):
            render_template('input = "@ELF@"\n', {"ELF": Path("x"), "ISO": Path("y")})


class CommittedTemplateTests(unittest.TestCase):
    def setUp(self):
        self.profile = (TEMPLATES / "recomp_fixer.toml.in").read_text(encoding="ascii")

    def test_profile_uses_only_the_three_path_placeholders(self):
        rendered = render_template(
            self.profile, {"ELF": Path("e"), "SYMBOLS_CSV": Path("s"), "RUNNER_DIR": Path("r")}
        )
        self.assertIn('input = "e"', rendered)
        self.assertIn('ghidra_output = "s"', rendered)
        self.assertIn('output = "r/"', rendered)

    def test_profile_contains_no_machine_specific_path(self):
        for marker in ("C:/", "C:\\", "Users/", "Admin"):
            self.assertNotIn(marker, self.profile)

    def test_profile_keeps_the_issue_11_vsprintf_binding(self):
        self.assertIn('"vsprintf@0x00122DD0"', self.profile)

    def test_profile_binds_cd_layer_search_file_to_host_search_file_stub(self):
        # 0x00114290 (sceCdLayerSearchFile, called by sceCdSearchFile at 0x00114590) spins
        # waiting for IOP server 0x80000597 unless bound to ps2_stubs::sceCdSearchFile.
        stubs_section = self.profile.split("stubs = [", 1)[1].split("]", 1)[0]
        self.assertIn('"sceCdSearchFile@0x00114290"', stubs_section)
        self.assertNotIn("sceCdLayerSearchFile@0x00114290", self.profile)

    def test_profile_exposes_indirect_call_entry_0x1fc9d8(self):
        # 0x001FC9D8 is a leaf delay helper inside FUN_001e8928's span, materialized at
        # 0x1fcef4 and called via JALR at 0x1f6200 during boot.
        entries_section = self.profile.split("entry_points = [", 1)[1].split("]", 1)[0]
        self.assertIn('"entry_001fc9d8@0x001FC9D8"', entries_section)

    def test_profile_lets_the_ee_sdk_reach_the_sdrdrv_service(self):
        for name in ("sceSdRemoteInit@", "sceSdTransToIOP@", "sceSdRemote@"):
            self.assertNotIn(f'"{name}', self.profile)

    def test_game_ini_uses_the_pcsx2_renderer_and_microvu(self):
        ini = (TEMPLATES / "game.ini.in").read_text(encoding="ascii")
        self.assertIn("renderer = pcsx2", ini)
        self.assertIn("vu1 = microvu", ini)
        rendered = render_template(ini, {"ELF": Path("e"), "ISO": Path("i")})
        self.assertNotIn("@", rendered)


class ManifestTests(unittest.TestCase):
    def test_every_runtime_patch_is_applied_exactly_once(self):
        on_disk = sorted(p.name for p in PATCH_DIR.glob("*.patch"))
        self.assertEqual(sorted(manifest.patch_files()), on_disk)
        self.assertEqual(len(set(manifest.PATCH_ORDER)), len(manifest.PATCH_ORDER))

    def test_gpu_patch_precedes_replay_patch(self):
        order = list(manifest.PATCH_ORDER)
        self.assertLess(order.index("gpu-port"), order.index("replay"))

    def test_display_fix_patch_follows_the_patches_it_builds_on(self):
        order = list(manifest.PATCH_ORDER)
        # field-mode-display (#20) edits the libgraph display stubs that gs-display-and-trace sets up.
        self.assertEqual(order[-3:-1], ["gs-display-and-trace", "field-mode-display"])

    def test_frame_input_patch_is_last_and_follows_replay(self):
        order = list(manifest.PATCH_ORDER)
        # frame-input (#31) edits EeScheduler.cpp, Pad.cpp and ps2_pad.cpp as the other patches leave them.
        self.assertEqual(order[-1], "frame-input")
        self.assertLess(order.index("replay"), order.index("frame-input"))

    def test_fixer_is_pinned_to_a_full_commit(self):
        self.assertRegex(manifest.FIXER_COMMIT, r"^[0-9a-f]{40}$")

    def test_play_and_diagnostic_options_differ_in_logs_and_rpc_trace(self):
        self.assertIn("-DPS2X_ENABLE_RUNTIME_LOGS=OFF", manifest.PS2RECOMP_PLAY_OPTIONS)
        self.assertIn("-DPS2X_ENABLE_IOP_RPC_TRACE=OFF", manifest.PS2RECOMP_PLAY_OPTIONS)
        self.assertIn("-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF", manifest.PS2RECOMP_PLAY_OPTIONS)
        self.assertIn("-DPS2X_ENABLE_RUNTIME_LOGS=ON", manifest.PS2RECOMP_DIAGNOSTIC_OPTIONS)
        self.assertIn("-DPS2X_ENABLE_IOP_RPC_TRACE=ON", manifest.PS2RECOMP_DIAGNOSTIC_OPTIONS)
        self.assertIn("-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF", manifest.PS2RECOMP_DIAGNOSTIC_OPTIONS)


class SymbolsTemplateTests(unittest.TestCase):
    def setUp(self):
        self.template = TEMPLATES / manifest.SYMBOLS_TEMPLATE

    def test_committed_symbols_match_the_pinned_hash(self):
        verify_sha256(self.template, manifest.SYMBOLS_SHA256)

    def test_symbols_keep_the_former_frame_439_stall_target(self):
        lines = self.template.read_bytes().split(b"\r\n")
        self.assertEqual(lines[0], b"Name,Start,End,Size")
        self.assertTrue(any(b",0x001FB188," in line for line in lines))

    def test_symbols_cover_the_code_tail_called_every_frame(self):
        # 0x280830 runs every frame from the main loop; without it the port shows a black screen.
        self.assertIn(b"FUN_00280830,0x00280830,", self.template.read_bytes())

    def test_install_copies_once_and_refuses_a_different_existing_file(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            private.mkdir()
            target = private / "symbols.csv"
            install_symbols(self.template, target, manifest.SYMBOLS_SHA256, private)
            self.assertEqual(target.read_bytes(), self.template.read_bytes())
            install_symbols(self.template, target, manifest.SYMBOLS_SHA256, private)  # unchanged: no error
            target.write_bytes(b"Name,Start,End,Size\r\n")
            with self.assertRaises(SetupError) as ctx:
                install_symbols(self.template, target, manifest.SYMBOLS_SHA256, private)
            self.assertIn("symbols.csv", str(ctx.exception))


class VerifySha256Tests(unittest.TestCase):
    def test_accepts_matching_and_rejects_different_content(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "tool.zip"
            f.write_bytes(b"pinned tool")
            good = hashlib.sha256(b"pinned tool").hexdigest()
            verify_sha256(f, good)
            verify_sha256(f, good.upper())
            with self.assertRaises(SetupError) as ctx:
                verify_sha256(f, "0" * 64)
            self.assertIn("tool.zip", str(ctx.exception))


class FindIsoTests(unittest.TestCase):
    def test_explicit_path_wins_and_must_exist(self):
        with tempfile.TemporaryDirectory() as d:
            iso = Path(d) / "mine.iso"
            iso.write_bytes(b"x")
            self.assertEqual(find_iso(iso, Path(d) / "private"), iso.resolve())
            with self.assertRaises(SetupError):
                find_iso(Path(d) / "missing.iso", Path(d) / "private")

    def test_uses_the_single_iso_under_private_ps2(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            (private / "ps2").mkdir(parents=True)
            iso = private / "ps2" / "KOF XI.iso"
            iso.write_bytes(b"x")
            self.assertEqual(find_iso(None, private), iso.resolve())

    def test_asks_for_a_path_when_the_choice_is_not_unique(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            (private / "ps2").mkdir(parents=True)
            with self.assertRaises(SetupError):
                find_iso(None, private)
            (private / "ps2" / "a.iso").write_bytes(b"x")
            (private / "ps2" / "b.iso").write_bytes(b"x")
            with self.assertRaises(SetupError):
                find_iso(None, private)


class GeneratedHeadersTests(unittest.TestCase):
    def test_copies_both_generated_headers_to_the_runtime_include_dir(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            runner, include = private / "runner", private / "include"
            runner.mkdir(parents=True)
            include.mkdir()
            for name in GENERATED_HEADERS:
                (runner / name).write_text(f"// {name}\n")
            copy_generated_headers(runner, include, private)
            for name in GENERATED_HEADERS:
                self.assertEqual((include / name).read_text(), f"// {name}\n")

    def test_skips_rewriting_identical_headers(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            runner, include = private / "runner", private / "include"
            runner.mkdir(parents=True)
            include.mkdir()
            for name in GENERATED_HEADERS:
                (runner / name).write_text(f"// {name}\n")
                (include / name).write_text(f"// {name}\n")
                os.utime(include / name, (1000.0, 1000.0))
            copy_generated_headers(runner, include, private)
            for name in GENERATED_HEADERS:
                self.assertEqual((include / name).stat().st_mtime, 1000.0)

    def test_reports_a_missing_header(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            (private / "runner").mkdir(parents=True)
            with self.assertRaises(SetupError) as ctx:
                copy_generated_headers(private / "runner", private / "include", private)
            self.assertIn("ps2_recompiled_functions.h", str(ctx.exception))


class RequirePrivateTests(unittest.TestCase):
    def test_allows_paths_inside_private_only(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            self.assertEqual(require_private(private / "fixer-port" / "game.ini", private),
                             (private / "fixer-port" / "game.ini").resolve())
            for outside in (Path(d) / "tools" / "x.toml", private / ".." / "docs" / "y.md"):
                with self.assertRaises(SetupError):
                    require_private(outside, private)


class LayoutTests(unittest.TestCase):
    def test_default_config_is_play(self):
        layout = Layout(REPO_ROOT)
        self.assertEqual(layout.config, "play")
        self.assertEqual(layout.native.name, "ps2recomp-play")

    def test_diagnostic_config_selects_ps2recomp(self):
        layout = Layout(REPO_ROOT, config="diagnostic")
        self.assertEqual(layout.config, "diagnostic")
        self.assertEqual(layout.native.name, "ps2recomp")


if __name__ == "__main__":
    unittest.main()
