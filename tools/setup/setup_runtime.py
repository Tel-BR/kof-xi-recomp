#!/usr/bin/env python3
"""Set up the GPU runtime from a fresh checkout and the user's own disc (issue #4).

Run `setup.bat` (or `python -m tools.setup.setup_runtime`) from the repository root, then
`build_runtime.bat`. Every step is idempotent: a finished step is skipped on the next run.
Everything this script creates lives under `private/`, which git ignores.

_PT-BR: Monta o runtime GPU a partir de um checkout novo e do disco do próprio usuário
(issue #4). Rode `setup.bat` na raiz do repositório e depois `build_runtime.bat`. Cada etapa
pode ser repetida: o que já terminou é pulado. Tudo o que o script cria fica em `private/`,
que o git ignora._
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence

from tools.setup import manifest

REPO_ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER = re.compile(r"@([A-Z_]+)@")
VS_GENERATOR = ("-G", "Visual Studio 17 2022", "-A", "x64")


class SetupError(RuntimeError):
    pass


# --- Pure helpers (unit-tested) -------------------------------------------------------------

def render_template(text: str, values: Mapping[str, Path]) -> str:
    """Replace @NAME@ placeholders with absolute forward-slash paths; all must match exactly."""
    used = set(PLACEHOLDER.findall(text))
    missing = sorted(used - set(values))
    if missing:
        raise SetupError("No value for template placeholders: " + ", ".join(f"@{m}@" for m in missing))
    unused = sorted(set(values) - used)
    if unused:
        raise SetupError("Template does not use: " + ", ".join(f"@{u}@" for u in unused))
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]).replace("\\", "/"), text)


def verify_sha256(path: Path, expected: str) -> None:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    actual = digest.hexdigest()
    if actual != expected.lower():
        raise SetupError(f"{path.name}: SHA-256 {actual}, expected {expected.lower()}")


def _set_launch_property(text: str, key: str, value: Path) -> str:
    newline = "\r\n" if "\r\n" in text else "\n"
    line = key + str(value).replace("\\", "/")
    pattern = re.compile("^" + re.escape(key) + r"[^\r\n]*", re.MULTILINE)
    if pattern.search(text):
        return pattern.sub(lambda _: line, text, count=1)
    if text and not text.endswith(newline):
        text += newline
    return text + line + newline


def ghidra_launch_properties(text: str, jdk: Path, settings_dir: Path) -> str:
    """Pin headless Ghidra to the private JDK and a private settings folder.

    Without the JDK override, a fresh machine has no saved JDK choice and headless Ghidra fails
    with "Failed to find a supported JDK". Without the settings folder, it shares
    %APPDATA%\\ghidra (and its OSGi cache) with any other Ghidra on the machine.
    """
    text = _set_launch_property(text, "JAVA_HOME_OVERRIDE=", jdk)
    return _set_launch_property(text, "VMARGS=-Dapplication.settingsdir=", settings_dir)


def find_iso(iso: Optional[Path], private: Path) -> Path:
    if iso is not None:
        if not iso.is_file():
            raise SetupError(f"Disc image not found: {iso}")
        return iso.resolve()
    candidates = sorted((private / "ps2").glob("*.iso")) if (private / "ps2").is_dir() else []
    if len(candidates) != 1:
        raise SetupError(
            "Pass your KOF XI (SLUS-21687) disc image with --iso, or put exactly one .iso in private/ps2/. "
            f"Found {len(candidates)}."
        )
    return candidates[0].resolve()


def require_private(path: Path, private: Path) -> Path:
    resolved = Path(os.path.abspath(path))
    root = Path(os.path.abspath(private))
    if resolved != root and root not in resolved.parents:
        raise SetupError(f"Refusing to write outside private/: {resolved}")
    return resolved


# --- Layout -------------------------------------------------------------------------------

class Layout:
    def __init__(self, repo: Path):
        self.repo = repo
        self.private = repo / "private"
        self.logs = self.private / "setup-logs"
        self.tools = self.private / "tools"
        self.downloads = self.tools / "downloads"
        self.extracted = self.private / "extracted"
        self.elf = self.extracted / "SLUS_216.87"
        self.symbols_csv = self.private / "symbols.csv"
        self.fixer_port = self.private / "fixer-port"
        self.profile = self.fixer_port / "recomp_fixer.toml"
        self.game_ini = self.fixer_port / "game.ini"
        self.fixer = self.tools / "PS2Recomp-Fixer"
        self.patch_marker = self.fixer / ".kof-xi-patches"
        self.src = self.fixer / "third_party" / "src"
        self.pcsx2_src = self.fixer / "third_party" / "_downloads" / "pcsx2_646df006a4"
        self.runner_src = self.src / "PS2Recomp" / "ps2xRuntime" / "src" / "runner"
        self.build = self.fixer / "build"
        self.kzvu_lib = self.build / "kzvu" / "Release" / "kzvu.lib"
        self.gs_release = self.build / "pcsx2gs" / "Release"
        self.native = self.build / "ps2recomp"
        self.recompiler = self.native / "ps2xRecomp" / "Release" / "ps2_recomp.exe"
        self.release = self.native / "ps2xRuntime" / "Release"
        self.generated_marker = self.fixer_port / ".generated-profile.sha256"


# --- Process helpers ----------------------------------------------------------------------

def log(message: str) -> None:
    print(message, flush=True)


def run(cmd: Sequence[str], layout: Layout, log_name: str, cwd: Optional[Path] = None,
        env: Optional[Dict[str, str]] = None, append: bool = False) -> str:
    log_path = require_private(layout.logs / f"{log_name}.log", layout.private)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a" if append else "w", encoding="utf-8", errors="replace") as out:
        out.write("$ " + subprocess.list2cmdline([str(c) for c in cmd]) + "\n")
        out.flush()
        result = subprocess.run([str(c) for c in cmd], cwd=str(cwd or layout.repo), env=env,
                                stdout=out, stderr=subprocess.STDOUT)
    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
        raise SetupError(f"{log_name} failed (exit {result.returncode}); see {log_path}\n" + "\n".join(tail))
    return log_path.read_text(encoding="utf-8", errors="replace")


def find_cmake() -> str:
    found = shutil.which("cmake")
    if found:
        return found
    for edition in ("Community", "Professional", "Enterprise", "BuildTools"):
        for base in (r"C:\Program Files\Microsoft Visual Studio\2022", r"C:\Program Files (x86)\Microsoft Visual Studio\2022"):
            candidate = Path(base, edition, r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe")
            if candidate.is_file():
                return str(candidate)
    raise SetupError("CMake 3.24+ not found. Install Visual Studio 2022 with the C++ CMake tools.")


# --- Steps --------------------------------------------------------------------------------

def check_prerequisites(layout: Layout) -> str:
    if os.name != "nt":
        raise SetupError("The GPU runtime builds on Windows x64 only.")
    if sys.version_info < (3, 9):
        raise SetupError("Python 3.9 or later is required.")
    if not shutil.which("git"):
        raise SetupError("Git not found on PATH.")
    cmake = find_cmake()
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                   r"Microsoft Visual Studio\Installer\vswhere.exe")
    if not vswhere.is_file():
        raise SetupError("Visual Studio 2022 with the C++ workload is required (vswhere.exe not found).")
    vs = subprocess.run([str(vswhere), "-version", "[17,18)", "-products", "*", "-requires",
                         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                        capture_output=True, text=True).stdout.strip()
    if not vs:
        raise SetupError("Visual Studio 2022 with the C++ x64 tools is required.")
    return cmake


def extract_disc(layout: Layout, iso: Optional[Path]) -> None:
    from tools.setup.extract_iso import EXPECTED_SLUS_SHA1, IsoExtractor

    if layout.elf.is_file() and hashlib.sha1(layout.elf.read_bytes()).hexdigest() == EXPECTED_SLUS_SHA1:
        log("[disc] SLUS_216.87 already extracted and verified")
        return
    image = find_iso(iso, layout.private)
    log(f"[disc] extracting {image.name} into private/extracted")
    extractor = IsoExtractor(str(image))
    extractor.validate_pvd()
    summary = extractor.extract_all(str(require_private(layout.extracted, layout.private)))
    if not summary["is_valid"]:
        raise SetupError("This disc is not KOF XI US v1.00 (SLUS-21687): SLUS_216.87 SHA-1 does not match.")


def _download(item: manifest.Download, layout: Layout) -> Path:
    target = require_private(layout.downloads / item.file, layout.private)
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(target.suffix + ".part")
        log(f"[tools] downloading {item.url}")
        with urllib.request.urlopen(item.url) as response, open(partial, "wb") as out:
            shutil.copyfileobj(response, out, 1 << 20)
        partial.replace(target)
    verify_sha256(target, item.sha256)
    return target


def _extract_single_top_folder(archive: Path, dest: Path, layout: Layout) -> None:
    staging = require_private(dest.with_name(dest.name + ".extracting"), layout.private)
    if staging.exists():
        shutil.rmtree(staging)
    with zipfile.ZipFile(archive) as z:
        z.extractall(staging)
    tops = list(staging.iterdir())
    if len(tops) != 1 or not tops[0].is_dir():
        raise SetupError(f"Unexpected layout in {archive.name}")
    tops[0].rename(dest)
    staging.rmdir()


def fetch_tools(layout: Layout) -> None:
    jdk, ghidra, ee = manifest.DOWNLOADS
    java = layout.tools / jdk.name / "bin" / "java.exe"
    headless = layout.tools / ghidra.name / "support" / "analyzeHeadless.bat"
    extensions = layout.tools / ghidra.name / "Ghidra" / "Extensions"
    if java.is_file() and headless.is_file() and (extensions / ee.name).is_dir():
        log("[tools] JDK 21, Ghidra and the Emotion Engine extension already present")
        return
    for item in (jdk, ghidra):
        archive = _download(item, layout)
        dest = layout.tools / item.name
        if not dest.exists():
            log(f"[tools] extracting {item.file}")
            _extract_single_top_folder(archive, dest, layout)
    archive = _download(ee, layout)
    if not (extensions / ee.name).is_dir():
        with zipfile.ZipFile(archive) as z:
            z.extractall(require_private(extensions, layout.private))


def isolate_ghidra_settings(layout: Layout) -> None:
    launch = require_private(layout.tools / "ghidra" / "support" / "launch.properties", layout.private)
    text = launch.read_text(encoding="utf-8")
    updated = ghidra_launch_properties(text, (layout.tools / manifest.DOWNLOADS[0].name).resolve(),
                                       (layout.tools / "ghidra_settings").resolve())
    if updated != text:
        launch.write_text(updated, encoding="utf-8", newline="")
        log("[tools] Ghidra pinned to private/tools/jdk21 and private/tools/ghidra_settings")


def _patch_state() -> str:
    lines = [manifest.FIXER_COMMIT]
    for name in manifest.patch_files():
        data = (REPO_ROOT / "tools" / "runtime" / "patches" / name).read_bytes()
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    return "\n".join(lines) + "\n"


def prepare_fixer(layout: Layout) -> None:
    state = _patch_state()
    if layout.patch_marker.is_file() and layout.patch_marker.read_text() == state:
        log("[fixer] PS2Recomp-Fixer already pinned and patched")
        return
    fixer = require_private(layout.fixer, layout.private)
    if not fixer.exists():
        log(f"[fixer] cloning PS2Recomp-Fixer at {manifest.FIXER_COMMIT[:10]}")
        run(["git", "clone", "--no-checkout", "-c", "core.autocrlf=true", manifest.FIXER_REPO, fixer],
            layout, "fixer-clone")
        run(["git", "-C", fixer, "checkout", "-q", manifest.FIXER_COMMIT], layout, "fixer-clone", append=True)
    head = subprocess.run(["git", "-C", str(fixer), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(fixer), "status", "--porcelain", "--untracked-files=no"],
                           capture_output=True, text=True).stdout.strip()
    if head != manifest.FIXER_COMMIT or dirty:
        raise SetupError(
            f"{fixer} is not a clean checkout of {manifest.FIXER_COMMIT}. Move it aside to set up from scratch."
        )
    log("[fixer] fetching pinned dependencies (fetch_deps.ps1)")
    run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", fixer / "fetch_deps.ps1"],
        layout, "fixer-deps", cwd=fixer)
    layout.runner_src.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(fixer / "examples" / "generic_runner" / "main.cpp", layout.runner_src / "main.cpp")
    # One git apply call applies the series atomically: if any patch fails, none is applied.
    log("[fixer] applying " + ", ".join(manifest.patch_files()))
    patches = [REPO_ROOT / "tools" / "runtime" / "patches" / name for name in manifest.patch_files()]
    run(["git", "-C", fixer, "apply", "--whitespace=nowarn", *patches], layout, "fixer-patches")
    layout.patch_marker.write_text(state)


def build_tools(layout: Layout, cmake: str) -> None:
    if not layout.kzvu_lib.is_file():
        log("[build] PCSX2 microVU library (kzvu)")
        run([cmake, "-S", layout.src / "kzvu", "-B", layout.build / "kzvu", *VS_GENERATOR,
             f"-DKZVU_PCSX2_DIR={layout.pcsx2_src}", "-DKZVU_BUILD_TEST=OFF"], layout, "build-kzvu")
        run([cmake, "--build", layout.build / "kzvu", "--config", "Release", "--target", "kzvu", "--parallel"],
            layout, "build-kzvu", append=True)
    if not (layout.gs_release / "pcsx2gs.dll").is_file():
        log("[build] PCSX2 hardware GS (pcsx2gs.dll)")
        run([cmake, "-S", layout.src / "pcsx2gs" / "pcsx2-gs", "-B", layout.build / "pcsx2gs", *VS_GENERATOR],
            layout, "build-gs")
        run([cmake, "--build", layout.build / "pcsx2gs", "--config", "Release", "--target", "pcsx2gs", "--parallel"],
            layout, "build-gs", append=True)
    if not (layout.native / "CMakeCache.txt").is_file():
        log("[build] configuring the GPU runtime build")
        sources = [f"-DFETCHCONTENT_SOURCE_DIR_{key}={layout.src / folder}"
                   for key, folder in manifest.FETCHCONTENT_SOURCES]
        run([cmake, "-S", layout.src / "PS2Recomp", "-B", layout.native, *VS_GENERATOR,
             *manifest.PS2RECOMP_OPTIONS, *sources, f"-DDOD_KZVU_LIB={layout.kzvu_lib}"],
            layout, "build-configure")
    if not layout.recompiler.is_file():
        log("[build] recompiler (ps2_recomp)")
        run([cmake, "--build", layout.native, "--config", "Release", "--target", "ps2_recomp", "--parallel"],
            layout, "build-recompiler")


def export_symbols(layout: Layout) -> None:
    verify = [sys.executable, "-m", "tools.symbols.export_symbols", "--verify-only"]
    if layout.symbols_csv.is_file():
        try:
            run(verify, layout, "symbols-verify")
            log("[symbols] private/symbols.csv already exported and valid")
            return
        except SetupError:
            log("[symbols] existing export is invalid; exporting again")
    log("[symbols] exporting function symbols with headless Ghidra (this takes a while)")
    run([sys.executable, "-m", "tools.symbols.export_symbols"], layout, "symbols-export")
    run(verify, layout, "symbols-verify")


def generate_runner(layout: Layout) -> None:
    template = (REPO_ROOT / "tools" / "setup" / "templates" / "recomp_fixer.toml.in").read_text(encoding="ascii")
    profile = render_template(template, {
        "ELF": layout.elf.resolve(),
        "SYMBOLS_CSV": layout.symbols_csv.resolve(),
        "RUNNER_DIR": layout.runner_src.resolve(),
    })
    state = hashlib.sha256((profile + _patch_state()).encode()).hexdigest()
    if layout.generated_marker.is_file() and layout.generated_marker.read_text().strip() == state:
        log("[generate] runner sources already generated from this profile")
        return
    path = require_private(layout.profile, layout.private)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(profile, encoding="ascii", newline="\n")
    log("[generate] recompiling SLUS_216.87 into private runner sources")
    output = run([layout.recompiler, path], layout, "generate")
    if not re.search(r"^Unhandled instructions: 0$", output, re.MULTILINE):
        raise SetupError(f"The recompiler reported unhandled instructions; see {layout.logs / 'generate.log'}")
    layout.generated_marker.write_text(state + "\n")


def stage_runtime(layout: Layout, iso: Optional[Path]) -> None:
    release = require_private(layout.release, layout.private)
    release.mkdir(parents=True, exist_ok=True)
    shutil.copy2(layout.gs_release / "pcsx2gs.dll", release / "pcsx2gs.dll")
    shutil.copytree(layout.gs_release / "resources", release / "resources", dirs_exist_ok=True)
    shutil.copy2(layout.src / "SDL2-2.30.9" / "lib" / "x64" / "SDL2.dll", release / "SDL2.dll")
    if not layout.game_ini.is_file():
        template = (REPO_ROOT / "tools" / "setup" / "templates" / "game.ini.in").read_text(encoding="ascii")
        ini = render_template(template, {"ELF": layout.elf.resolve(), "ISO": find_iso(iso, layout.private)})
        require_private(layout.game_ini, layout.private).write_text(ini, encoding="ascii", newline="\n")
        log("[stage] wrote private/fixer-port/game.ini")
    if not (release / "game.ini").is_file():
        shutil.copy2(layout.game_ini, release / "game.ini")
    log("[stage] GS DLL, SDL2 and game.ini are next to the runner")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Set up the KOF XI GPU runtime from your own disc (issue #4).")
    parser.add_argument("--iso", type=Path, help="your KOF XI US (SLUS-21687) disc image; default: the .iso in private/ps2/")
    args = parser.parse_args(argv)
    layout = Layout(REPO_ROOT)
    try:
        cmake = check_prerequisites(layout)
        extract_disc(layout, args.iso)
        fetch_tools(layout)
        isolate_ghidra_settings(layout)
        prepare_fixer(layout)
        build_tools(layout, cmake)
        export_symbols(layout)
        generate_runner(layout)
        stage_runtime(layout, args.iso)
    except SetupError as error:
        print(f"\nSetup failed: {error}", file=sys.stderr)
        return 1
    log("\nSetup complete. Run build_runtime.bat to build the runtime.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
