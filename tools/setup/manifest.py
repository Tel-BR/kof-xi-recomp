"""Pinned inputs for a clean GPU runtime setup (issue #4).

Nothing here comes from the game. The user's disc is the only game input.

_PT-BR: Entradas fixadas para montar o runtime GPU do zero (issue #4). Nada aqui vem do
jogo; o disco do usuário é a única entrada do jogo._
"""

from dataclasses import dataclass

FIXER_REPO = "https://github.com/w1284603830/PS2Recomp-Fixer.git"
FIXER_COMMIT = "c5a71482dd99f1351bd1ac9d9549098645ddf12c"

# Applied to the Fixer root in this order, after examples/generic_runner/main.cpp is copied
# to the runner directory. See docs/agents/gpu-runtime-milestone.md.
PATCH_ORDER = (
    "gpu-port",
    "replay",
    "dma-scratchpad",
    "libvu0-matrix-and-vf0",
    "gs-display-and-trace",
)


def patch_files():
    return [f"ps2recomp-fixer-{name}.patch" for name in PATCH_ORDER]


@dataclass(frozen=True)
class Download:
    name: str  # folder under private/tools
    file: str  # archive name under private/tools/downloads
    url: str
    sha256: str


DOWNLOADS = (
    Download(
        name="jdk21",
        file="jdk21.zip",
        url="https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13%2B9/"
        "OpenJDK21U-jdk_x64_windows_hotspot_21.0.13_9.zip",
        sha256="a4dbaa05fca4bd89d84584e58c459bd732efebb1722af80ab13c6516832004f9",
    ),
    Download(
        name="ghidra",
        file="ghidra.zip",
        url="https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/"
        "ghidra_12.2_PUBLIC_20261016.zip",
        sha256="2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67",
    ),
    Download(
        name="ghidra-emotionengine-reloaded",
        file="ee.zip",
        url="https://github.com/chaoticgd/ghidra-emotionengine-reloaded/releases/download/v2.1.39/"
        "ghidra_12.2_PUBLIC_20261029_ghidra-emotionengine-reloaded.zip",
        sha256="68a5657c54252ebd6075ebeb26d7bdec1881d18da4d053f62d9a040cb1de70c6",
    ),
)

# CMake options of the installed GPU build (private/tools/PS2Recomp-Fixer/build/ps2recomp).
PS2RECOMP_OPTIONS = (
    "-DPS2X_BUILD_RECOMP=ON",
    "-DPS2X_BUILD_ANALYZER=ON",
    "-DPS2X_BUILD_RUNTIME=ON",
    "-DPS2X_BUILD_TEST=ON",
    "-DPS2X_BUILD_STUDIO=OFF",
    "-DPS2X_ENABLE_FFMPEG=ON",
    "-DPS2X_ENABLE_DEBUG_UI=OFF",
    "-DPS2X_ENABLE_SCCACHE=OFF",
    "-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF",
    "-DPS2X_ENABLE_CHEAT_MENU=OFF",
    "-DPS2X_ENABLE_TRAINER=OFF",
    "-DPS2X_IOP_BUILD_TESTS=ON",
    "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
    "-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /MP /bigobj /utf-8",
    "-DCMAKE_C_FLAGS=/DWIN32 /D_WINDOWS /MP /utf-8",
)

FETCHCONTENT_SOURCES = (
    ("RAYLIB", "raylib"),
    ("ELFIO", "elfio"),
    ("TOML11", "toml11"),
    ("FMT", "fmt"),
    ("LIBDWARF", "libdwarf"),
    ("RABBITIZER", "rabbitizer"),
    ("NLOHMANN_JSON", "nlohmann_json"),
)
