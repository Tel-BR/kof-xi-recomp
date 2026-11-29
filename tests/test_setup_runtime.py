import hashlib
import tempfile
import unittest
from pathlib import Path

from tools.setup import manifest
from tools.setup.setup_runtime import (
    REPO_ROOT,
    SetupError,
    find_iso,
    render_template,
    require_private,
    verify_sha256,
    ghidra_launch_properties,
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
        self.assertEqual(order[-1], "gs-display-and-trace")

    def test_downloads_are_pinned(self):
        self.assertEqual(len(manifest.FIXER_COMMIT), 40)
        for item in manifest.DOWNLOADS:
            self.assertTrue(item.url.startswith("https://"), item.url)
            self.assertNotIn("latest", item.url)
            self.assertRegex(item.sha256, r"^[0-9a-f]{64}$")


    def test_jdk_meets_ghidra_12_2_minimum_and_matches_the_exporter(self):
        from tools.symbols.export_symbols import DEFAULT_JDK_DIR

        jdk = manifest.DOWNLOADS[0]
        self.assertEqual(jdk.name, "jdk25")  # Ghidra 12.2: application.java.min=25
        self.assertIn("/jdk-25.", jdk.url)
        self.assertEqual(DEFAULT_JDK_DIR.name, jdk.name)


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


class GhidraLaunchPropertiesTests(unittest.TestCase):
    JDK = Path(r"C:\k\private\tools\jdk25")
    SETTINGS = Path(r"C:\k\private\tools\ghidra_settings")

    def test_pins_the_private_jdk_and_settings_dir_once(self):
        text = "JAVA_HOME_OVERRIDE=\r\nMAXMEM=4G\r\nVMARGS=-Djava.awt.headless=true\r\n"
        once = ghidra_launch_properties(text, self.JDK, self.SETTINGS)
        self.assertIn("JAVA_HOME_OVERRIDE=C:/k/private/tools/jdk25\r\nMAXMEM=4G\r\n", once)
        self.assertIn("VMARGS=-Dapplication.settingsdir=C:/k/private/tools/ghidra_settings\r\n", once)
        self.assertIn("VMARGS=-Djava.awt.headless=true\r\n", once)
        self.assertEqual(ghidra_launch_properties(once, self.JDK, self.SETTINGS), once)

    def test_replaces_values_from_another_checkout(self):
        text = ("JAVA_HOME_OVERRIDE=C:/old/private/tools/jdk-other\n"
                "VMARGS=-Dapplication.settingsdir=C:/old/private/tools/ghidra_settings\n")
        result = ghidra_launch_properties(text, self.JDK, self.SETTINGS)
        self.assertEqual(result, "JAVA_HOME_OVERRIDE=C:/k/private/tools/jdk25\n"
                                 "VMARGS=-Dapplication.settingsdir=C:/k/private/tools/ghidra_settings\n")


class RequirePrivateTests(unittest.TestCase):
    def test_allows_paths_inside_private_only(self):
        with tempfile.TemporaryDirectory() as d:
            private = Path(d) / "private"
            self.assertEqual(require_private(private / "fixer-port" / "game.ini", private),
                             (private / "fixer-port" / "game.ini").resolve())
            for outside in (Path(d) / "tools" / "x.toml", private / ".." / "docs" / "y.md"):
                with self.assertRaises(SetupError):
                    require_private(outside, private)


if __name__ == "__main__":
    unittest.main()
