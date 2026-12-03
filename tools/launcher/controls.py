# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Keyboard controls as the runner reads them from game.ini:

    key_cross = 321, 49        (up to two GLFW key codes per button; Player 1)

Messages are written for the player (English).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from .ini import IniDocument

MAX_KEYS_PER_ACTION = 2

# (game.ini key, label shown in the launcher). Order matches tools/setup/templates/game.ini.in.
ACTIONS = [
    ("key_up", "Up"), ("key_down", "Down"), ("key_left", "Left"), ("key_right", "Right"),
    ("key_cross", "Cross (X)"), ("key_circle", "Circle (O)"), ("key_square", "Square"), ("key_triangle", "Triangle"),
    ("key_l1", "L1"), ("key_l2", "L2"), ("key_r1", "R1"), ("key_r2", "R2"),
    ("key_l3", "L3"), ("key_r3", "R3"), ("key_start", "Start"), ("key_select", "Select"),
]
LABELS: Dict[str, str] = dict(ACTIONS)

# Same as the template: WASD + Space, number row or numpad for the buttons.
DEFAULTS: Dict[str, List[int]] = {
    "key_up": [87, 32], "key_down": [83, 264], "key_left": [65, 263], "key_right": [68, 262],
    "key_cross": [321, 49], "key_circle": [322, 50], "key_square": [324, 52], "key_triangle": [325, 53],
    "key_l1": [327, 55], "key_l2": [328, 56], "key_r1": [326, 54], "key_r2": [323, 51],
    "key_l3": [320, 48], "key_r3": [330, 46], "key_start": [334, 257], "key_select": [333, 258],
}


def _build_key_names() -> Dict[int, str]:
    names = {
        32: "Space", 39: "'", 44: ",", 45: "-", 46: ".", 47: "/", 59: ";", 61: "=",
        91: "[", 92: "\\", 93: "]", 96: "`",
        256: "Esc", 257: "Enter", 258: "Tab", 259: "Backspace", 260: "Insert", 261: "Delete",
        262: "Right", 263: "Left", 264: "Down", 265: "Up", 266: "PageUp", 267: "PageDown",
        268: "Home", 269: "End", 280: "CapsLock", 281: "ScrollLock", 282: "NumLock",
        283: "PrintScreen", 284: "Pause",
        330: "Num .", 331: "Num /", 332: "Num *", 333: "Num -", 334: "Num +", 335: "Num Enter", 336: "Num =",
        340: "LShift", 341: "LCtrl", 342: "LAlt", 343: "LSuper",
        344: "RShift", 345: "RCtrl", 346: "RAlt", 347: "RSuper", 348: "Menu",
    }
    for c in range(ord("0"), ord("9") + 1):
        names[c] = chr(c)
    for c in range(ord("A"), ord("Z") + 1):
        names[c] = chr(c)
    for i in range(1, 26):
        names[289 + i] = f"F{i}"
    for i in range(10):
        names[320 + i] = f"Num {i}"
    return names


# GLFW key codes (the runner polls the keyboard through GLFW). Names are for display only.
KEY_NAMES = _build_key_names()


def key_name(code: int) -> Optional[str]:
    """Display name of a GLFW key code, or None when the runner cannot use that code."""
    return KEY_NAMES.get(code)


@dataclass
class Issue:
    severity: str  # "error" or "warning"
    message: str   # ready to show to the player
    key: str = ""  # game.ini key involved, e.g. "key_up"
    line: int = 0  # line in game.ini, 0 when not tied to one line


def has_errors(issues) -> bool:
    return any(i.severity == "error" for i in issues)


def default_bindings() -> Dict[str, List[int]]:
    return {k: list(v) for k, v in DEFAULTS.items()}


def describe(codes) -> str:
    return ", ".join(key_name(c) or str(c) for c in codes)


def validate(bindings: Dict[str, List[int]]) -> List[Issue]:
    """Problems that must be fixed before the bindings are saved or the game is started."""
    issues: List[Issue] = []
    owners: Dict[int, List[str]] = {}
    for key, label in ACTIONS:
        codes = bindings.get(key, [])
        if not codes:
            issues.append(Issue("error", f'"{label}" has no key. Choose at least one.', key))
            continue
        if len(codes) > MAX_KEYS_PER_ACTION:
            issues.append(Issue("error", f'"{label}" has {len(codes)} keys; the most is {MAX_KEYS_PER_ACTION}.', key))
        seen = set()
        for c in codes:
            if key_name(c) is None:
                issues.append(Issue("error", f'"{label}": code {c} is not a supported key.', key))
                continue
            if c in seen:
                issues.append(Issue("error", f'"{label}" uses the key {key_name(c)} twice.', key))
                continue
            seen.add(c)
            owners.setdefault(c, []).append(key)
    for code, who in owners.items():
        if len(who) < 2:
            continue
        labels = [f'"{LABELS[k]}"' for k in who]
        names = ", ".join(labels[:-1]) + " and " + labels[-1]
        issues.append(Issue("error", f"The key {key_name(code)} is on {names}. Each key can serve only one button.", who[0]))
    return issues


def load_bindings(ini: IniDocument):
    """Read the controls from game.ini. A button that is missing or unusable falls back to its
    default and is reported; nothing here raises. Returns (bindings, issues)."""
    bindings = default_bindings()
    issues: List[Issue] = []
    entries = ini.entries()
    known = {k for k, _ in ACTIONS}

    for e in entries:
        if e.key.startswith("key_") and e.key not in known:
            issues.append(Issue("warning",
                                f'Line {e.line}: "{e.key}" is not a known button; it was kept in the file and ignored.',
                                e.key, e.line))

    for key, _label in ACTIONS:
        defs = [e for e in entries if e.key == key]
        if not defs:
            issues.append(Issue("warning", f'"{key}" is not in game.ini; using the default ({describe(DEFAULTS[key])}).', key))
            continue
        d = defs[-1]
        if len(defs) > 1:
            issues.append(Issue("warning", f'"{key}" appears {len(defs)} times; the last one counts (line {d.line}).', key, d.line))
        where = f"Line {d.line} ({key}): "

        if not d.value:
            issues.append(Issue("error", where + "no key set; using the default.", key, d.line))
            continue
        parts = [p.strip() for p in d.value.split(",")]
        if len(parts) > MAX_KEYS_PER_ACTION:
            issues.append(Issue("error", where + f"it lists {len(parts)} keys; the most is {MAX_KEYS_PER_ACTION}; using the default.", key, d.line))
            continue

        codes: List[int] = []
        ok = True
        for p in parts:
            if not (p.isascii() and p.isdigit()) or len(p) > 4:
                issues.append(Issue("error", where + f"'{p}' is not a numeric key code; using the default.", key, d.line))
                ok = False
                break
            code = int(p)
            if key_name(code) is None:
                issues.append(Issue("error", where + f"code {p} is not a supported key; using the default.", key, d.line))
                ok = False
                break
            if code in codes:
                issues.append(Issue("warning", where + f"the key {key_name(code)} is repeated; kept once.", key, d.line))
                continue
            codes.append(code)
        if ok:
            bindings[key] = codes

    issues.extend(validate(bindings))
    return bindings, issues


def write_bindings(ini: IniDocument, bindings: Dict[str, List[int]]) -> None:
    """Write every key_* line (existing lines are replaced in place, missing ones appended)."""
    for key, _label in ACTIONS:
        ini.set(key, ", ".join(str(c) for c in bindings[key]))


# --- Keys pressed in the launcher window -----------------------------------------------------

_VK_TO_GLFW = {
    8: 259, 9: 258, 13: 257, 19: 284, 20: 280, 27: 256, 32: 32, 33: 266, 34: 267, 35: 269, 36: 268,
    37: 263, 38: 265, 39: 262, 40: 264, 44: 283, 45: 260, 46: 261, 93: 348, 144: 282, 145: 281,
    106: 332, 107: 334, 109: 333, 110: 330, 111: 331,
    186: 59, 187: 61, 188: 44, 189: 45, 190: 46, 191: 47, 192: 96, 219: 91, 220: 92, 221: 93, 222: 39,
}
_KEYSYM_TO_GLFW = {
    "KP_Enter": 335,
    "Shift_L": 340, "Control_L": 341, "Alt_L": 342, "Super_L": 343,
    "Shift_R": 344, "Control_R": 345, "Alt_R": 346, "Super_R": 347,
}


def glfw_from_windows_key(vk: int, keysym: str = "") -> int:
    """Translate a Windows virtual-key code (what Tk reports as event.keycode) to a GLFW key code.
    Returns 0 for keys the runner cannot use. Left/right modifiers are told apart by Tk's keysym.
    The numpad Enter reports the same code as Enter, so Tk's keysym tells them apart."""
    if keysym in _KEYSYM_TO_GLFW:
        return _KEYSYM_TO_GLFW[keysym]
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return vk
    if 0x60 <= vk <= 0x69:  # numpad 0-9
        return 320 + (vk - 0x60)
    if 0x70 <= vk <= 0x87:  # F1-F24
        return 290 + (vk - 0x70)
    return _VK_TO_GLFW.get(vk, 0)
