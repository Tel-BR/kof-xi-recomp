"""Finding the runner, saving settings next to it and describing how to start it."""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import controls
from .controls import Issue
from .ini import IniDocument

RUNNER_NAME = "ps2EntryRunner.exe"

# Same preference as tools/runtime/run_native.py: play build first, then the diagnostic build.
_DEV_RELATIVE = (
    "private/tools/PS2Recomp-Fixer/build/ps2recomp-play/ps2xRuntime/Release",
    "private/tools/PS2Recomp-Fixer/build/ps2recomp/ps2xRuntime/Release",
)

# Seconds a started runner must stay alive to count as started.
STARTUP_GRACE = 2.5


@dataclass
class RuntimeLayout:
    dir: Path        # folder that holds the runner and its game.ini
    runner: Path     # ps2EntryRunner.exe
    game_ini: Path   # settings file read by the runner


@dataclass
class LocateResult:
    layout: Optional[RuntimeLayout] = None
    error: str = ""  # pt-BR, set when `layout` is None


def _accept(directory: Path) -> LocateResult:
    layout = RuntimeLayout(directory, directory / RUNNER_NAME, directory / "game.ini")
    if not layout.game_ini.is_file():
        return LocateResult(error=f"O jogo foi encontrado em {directory}, mas falta o game.ini ao lado de "
                                  f"{RUNNER_NAME}. Rode setup.bat de novo para recriá-lo.")
    return LocateResult(layout=layout)


def locate_runtime(launcher_dir: Path, explicit_dir: Optional[Path] = None) -> LocateResult:
    """Look for the runner: `explicit_dir` (only that, when given), then `launcher_dir`, then the
    development layout under private/ found by walking up from `launcher_dir`."""
    if explicit_dir is not None:
        if (explicit_dir / RUNNER_NAME).is_file():
            return _accept(explicit_dir)
        return LocateResult(error=f"Não encontrei {RUNNER_NAME} em {explicit_dir} "
                                  "(pasta indicada com --runtime-dir). Confira o caminho.")
    if (launcher_dir / RUNNER_NAME).is_file():
        return _accept(launcher_dir)

    here = launcher_dir
    for _ in range(8):
        for rel in _DEV_RELATIVE:
            candidate = here / rel
            if (candidate / RUNNER_NAME).is_file():
                return _accept(candidate)
        if here.parent == here:
            break
        here = here.parent
    return LocateResult(error=f"Não encontrei {RUNNER_NAME}. Procurei em {launcher_dir} e na pasta de desenvolvimento "
                              "(private/tools/PS2Recomp-Fixer/build). Rode setup.bat para instalar o jogo e abra o launcher de novo.")


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_bytes().decode("utf-8", errors="surrogateescape")
    except OSError:
        return None


def load_settings(layout: RuntimeLayout):
    """Read game.ini from the runner folder. Returns (bindings, issues); an unreadable file is an error."""
    text = _read_text(layout.game_ini)
    if text is None:
        return controls.default_bindings(), [Issue(
            "error", f"Não consegui ler o game.ini em {layout.game_ini}. Mostrando os controles padrão; "
                     "não dá para salvar até o arquivo voltar (rode setup.bat).", "game.ini")]
    return controls.load_bindings(IniDocument.parse(text))


@dataclass
class SaveResult:
    ok: bool = False
    issues: List[Issue] = field(default_factory=list)  # why it was refused or failed


def save_bindings(layout: RuntimeLayout, bindings: Dict[str, List[int]]) -> SaveResult:
    """Validate, then rewrite only the key_* lines of game.ini. Nothing is written when validation
    fails. The previous file is kept as game.ini.bak."""
    issues = controls.validate(bindings)
    if controls.has_errors(issues):
        return SaveResult(False, issues)

    current = _read_text(layout.game_ini)
    if current is None:
        return SaveResult(False, [Issue("error", f"Não consegui ler o game.ini em {layout.game_ini}; nada foi salvo.", "game.ini")])

    doc = IniDocument.parse(current)
    controls.write_bindings(doc, bindings)

    tmp = layout.game_ini.with_name(layout.game_ini.name + ".tmp")
    bak = layout.game_ini.with_name(layout.game_ini.name + ".bak")
    try:
        tmp.write_bytes(doc.text().encode("utf-8", errors="surrogateescape"))
        bak.write_bytes(layout.game_ini.read_bytes())
        os.replace(tmp, layout.game_ini)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        return SaveResult(False, [Issue("error", f"Não consegui atualizar o game.ini ({exc}); nada foi salvo.", "game.ini")])
    return SaveResult(True, [])


@dataclass
class LaunchPlan:
    exe: Path
    working_dir: Path
    env: Dict[str, str]  # added to the launcher's environment


def make_launch_plan(layout: RuntimeLayout) -> LaunchPlan:
    """Same start as run_game.bat / tools/runtime/run_native.py (which add these to the environment)."""
    return LaunchPlan(layout.runner, layout.dir,
                      {"KOF_VBLANK_WAKE1": "1", "KOF_GS_DISPFIX": "1", "DOD_FPS": "1"})


@dataclass
class StartResult:
    started: bool
    message: str = ""  # pt-BR; why it failed, empty on success


def start_game(layout: RuntimeLayout, grace: float = STARTUP_GRACE) -> StartResult:
    """Start the runner. A runner that dies within `grace` seconds is reported as a failure."""
    plan = make_launch_plan(layout)
    env = dict(os.environ, **plan.env)
    env.pop("DOD_MUTE", None)  # run_game.bat clears it so the game always has sound
    try:
        process = subprocess.Popen([str(plan.exe)], cwd=str(plan.working_dir), env=env)
    except OSError as exc:
        return StartResult(False, f"Não consegui iniciar {plan.exe}: {exc}")
    try:
        code = process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        return StartResult(True)
    return StartResult(False, f"O jogo fechou logo depois de abrir (código {code}). Confira o game.ini e a disco do usuário; "
                              "para ver o motivo, abra o jogo por run_game.bat, que grava os logs em private\\fixer-port.")
