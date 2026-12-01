"""Pinned inputs for a clean GPU runtime setup (issue #4).

The disc image stays the only source of game code and assets. The recompiler profile and the
function symbol map in tools/setup/templates hold addresses and symbol names only; they are
committed at the owner's decision so a fresh checkout feeds the generator the same inputs as the
installed runner (see docs/runtime.md, issue #4).

_PT-BR: Entradas fixadas para montar o runtime GPU do zero (issue #4). O disco continua sendo
a única fonte de código e assets do jogo. O perfil do recompilador e o mapa de símbolos em
tools/setup/templates têm só endereços e nomes de símbolos; ficam no git por decisão do dono,
para que um checkout novo dê ao gerador as mesmas entradas do runner instalado (veja
docs/runtime.md, issue #4)._
"""

FIXER_REPO = "https://github.com/w1284603830/PS2Recomp-Fixer.git"
FIXER_COMMIT = "c5a71482dd99f1351bd1ac9d9549098645ddf12c"

# Applied to the Fixer root in this order, after examples/generic_runner/main.cpp is copied
# to the runner directory. See docs/agents/gpu-runtime-milestone.md.
PATCH_ORDER = (
    "gpu-port",
    "replay",
    "dma-scratchpad",
    "libvu0-matrix-and-vf0",
    "limit-24bit-depth",
    "vu1-usage",
    "gs-display-and-trace",
    "field-mode-display",
    "frame-input",
)


def patch_files():
    return [f"ps2recomp-fixer-{name}.patch" for name in PATCH_ORDER]


# The symbol map behind the installed runner, committed byte for byte at the owner's decision
# (issue #4): private/symbols.csv from the 2026-11-21 export plus the 66 code-tail entries
# (0x280830-0x282000) merged for the black-screen fix. A fresh headless Ghidra export does not
# reproduce it.
SYMBOLS_TEMPLATE = "symbols.csv"
SYMBOLS_SHA256 = "f85abd45e2146b793fa1607494c4cb1ae12abcf5dcca31d8f726a2f58ee883ea"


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

# Play configuration: logs, aggressive logs and IOP RPC trace disabled for performance.
PS2RECOMP_PLAY_OPTIONS = (
    *PS2RECOMP_OPTIONS,
    "-DPS2X_ENABLE_RUNTIME_LOGS=OFF",
    "-DPS2X_ENABLE_IOP_RPC_TRACE=OFF",
    "-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF",
)

# Diagnostic configuration: verbose runtime logs and IOP RPC trace enabled.
PS2RECOMP_DIAGNOSTIC_OPTIONS = (
    *PS2RECOMP_OPTIONS,
    "-DPS2X_ENABLE_RUNTIME_LOGS=ON",
    "-DPS2X_ENABLE_IOP_RPC_TRACE=ON",
    "-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF",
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
