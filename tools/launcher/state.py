"""What the launcher window shows and does, with no window code (so it can be tested)."""

from typing import Callable, Dict, List, Optional, Tuple

from . import controls
from .controls import Issue
from .runtime import RuntimeLayout, SaveResult, StartResult, load_settings, save_bindings, start_game


class LauncherState:
    def __init__(self, layout: Optional[RuntimeLayout], locate_error: str = "", keep_open: bool = False):
        self.layout = layout
        self.locate_error = locate_error
        self.keep_open = keep_open
        self.bindings: Dict[str, List[int]] = controls.default_bindings()
        self.saved: Dict[str, List[int]] = controls.default_bindings()
        self.load_issues: List[Issue] = []
        self.capture: Optional[Tuple[str, int]] = None  # (game.ini key, slot) waiting for a key press
        self.status = ""
        self.status_is_error = False
        if layout is not None:
            self.reload()

    # -- reading ---------------------------------------------------------------------------

    def reload(self) -> None:
        self.bindings, self.load_issues = load_settings(self.layout)
        self.saved = {k: list(v) for k, v in self.bindings.items()}

    def problems(self) -> List[Issue]:
        """What stops Save and Play right now."""
        return controls.validate(self.bindings)

    def needs_save(self) -> bool:
        """The file needs rewriting when the player changed something or the file itself had problems."""
        if self.bindings != self.saved or controls.has_errors(self.load_issues):
            return True
        # A known button that is missing or defined twice: saving makes the file say one clear thing.
        return any(i.severity == "warning" and i.key in controls.LABELS for i in self.load_issues)

    # -- editing ---------------------------------------------------------------------------

    def begin_capture(self, key: str, slot: int) -> None:
        keys = self.bindings[key]
        if slot > len(keys):  # the second slot opens only after the first has a key
            return
        self.capture = (key, slot)

    def cancel_capture(self) -> None:
        self.capture = None

    def press(self, glfw_code: int) -> None:
        """A key was pressed while waiting for a new one."""
        if self.capture is None:
            return
        if glfw_code == 0 or controls.key_name(glfw_code) is None:
            self.say("Essa tecla não pode ser usada no jogo. Tente outra (Esc cancela).", True)
            return
        key, slot = self.capture
        keys = self.bindings[key]
        if slot < len(keys):
            keys[slot] = glfw_code
        else:
            keys.append(glfw_code)
        self.capture = None
        self.say("", False)

    def clear_slot(self, key: str, slot: int) -> None:
        keys = self.bindings[key]
        if slot < len(keys):
            del keys[slot]
        self.capture = None

    def restore_defaults(self) -> None:
        self.bindings = controls.default_bindings()
        self.capture = None

    # -- saving and starting ---------------------------------------------------------------

    def say(self, text: str, is_error: bool) -> None:
        self.status = text
        self.status_is_error = is_error

    def save(self) -> bool:
        result: SaveResult = save_bindings(self.layout, self.bindings)
        if not result.ok:
            self.say("Não salvei nada.\n" + "\n".join("- " + i.message for i in result.issues), True)
            return False
        replaced = controls.has_errors(self.load_issues)
        self.reload()
        text = f"Salvo em {self.layout.game_ini} (cópia anterior em game.ini.bak)."
        if replaced:
            text += " As linhas com erro foram trocadas pelas teclas mostradas na janela."
        self.say(text, False)
        return True

    def play(self, starter: Callable[[RuntimeLayout], StartResult] = start_game) -> bool:
        """Save if needed, then start the game. Returns True when the launcher should close."""
        if self.layout is None or controls.has_errors(self.problems()):
            return False
        if self.needs_save() and not self.save():
            return False
        result = starter(self.layout)
        if not result.started:
            self.say(result.message, True)
            return False
        if self.keep_open:
            self.say("Jogo iniciado.", False)
            return False
        return True
