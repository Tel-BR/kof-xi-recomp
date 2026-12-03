# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Lossless reader/writer for the runner's game.ini.

The launcher edits only the keys it owns. Every other line (paths, comments, options the
launcher does not know yet) is kept byte for byte, and so is the file's line-ending style.
"""

from dataclasses import dataclass
from typing import List


@dataclass
class IniEntry:
    line: int  # 1-based line number in the text that was parsed
    key: str
    value: str


class _Line:
    __slots__ = ("raw", "is_entry", "key", "value")

    def __init__(self, raw, is_entry=False, key="", value=""):
        self.raw = raw
        self.is_entry = is_entry
        self.key = key
        self.value = value


class IniDocument:
    def __init__(self, lines: List[_Line], eol: str):
        self._lines = lines
        self._eol = eol

    @classmethod
    def parse(cls, text: str) -> "IniDocument":
        crlf = text.count("\r\n")
        lf = text.count("\n") - crlf
        eol = "\r\n" if crlf > lf else "\n"

        pieces = text.split("\n")
        if pieces and pieces[-1] == "":
            pieces.pop()
        lines = []
        for raw in pieces:
            if raw.endswith("\r"):
                raw = raw[:-1]
            body = raw.strip()
            eq = body.find("=")
            if body and body[0] not in "#;[" and eq != -1:
                key = body[:eq].strip()
                lines.append(_Line(raw, bool(key), key, body[eq + 1:].strip()))
            else:
                lines.append(_Line(raw))
        return cls(lines, eol)

    def entries(self) -> List[IniEntry]:
        """Every `key = value` line, in file order. Comments and blank lines are not entries."""
        return [IniEntry(i + 1, l.key, l.value) for i, l in enumerate(self._lines) if l.is_entry]

    def set(self, key: str, value: str) -> None:
        """Give `key` this value on its last line and drop earlier duplicates of it (a stale
        duplicate must not be left to win), or append a new line when there is none."""
        matches = [i for i, l in enumerate(self._lines) if l.is_entry and l.key == key]
        if not matches:
            self._lines.append(_Line(f"{key} = {value}", True, key, value))
            return
        last = self._lines[matches[-1]]
        indent = last.raw[: len(last.raw) - len(last.raw.lstrip(" \t"))]
        last.value = value
        last.raw = f"{indent}{key} = {value}"
        for i in reversed(matches[:-1]):
            del self._lines[i]

    def text(self) -> str:
        return "".join(l.raw + self._eol for l in self._lines)
