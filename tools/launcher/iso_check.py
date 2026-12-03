# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Check that a player-selected disc image is the original US release (ADR-0003).

Only the ranges that are needed are read: the ISO 9660 descriptor, the root directory, SYSTEM.CNF
and the SLUS_216.87 executable (hashed in chunks). Nothing is copied or extracted. The result
describes the selected image only; it says nothing about whether the game is installed.
This is plain blocking code: call it from a worker thread, never from the window's thread.
"""

import hashlib
import re
import struct
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, Tuple

from tools.setup.extract_iso import EXPECTED_SLUS_SHA1

SECTOR = 2048
PVD_SECTOR = 16
EXECUTABLE_NAME = "SLUS_216.87"
MAX_DIRECTORY = 4 * 1024 * 1024
MAX_SYSTEM_CNF = 64 * 1024
MAX_EXECUTABLE = 64 * 1024 * 1024
_BOOT2 = re.compile(rb"^\s*BOOT2\s*=\s*cdrom0:\s*\\?SLUS_216\.87(?:;1)?\s*$", re.IGNORECASE | re.MULTILINE)


class IsoStatus(str, Enum):
    MISSING = "missing"    # nothing selected yet
    CHECKING = "checking"
    INVALID = "invalid"
    VALID = "valid"


@dataclass
class IsoResult:
    status: IsoStatus
    reason: str = ""  # for logs and tests, not for the player


class _Invalid(Exception):
    pass


def _open_binary(path: Path):
    return open(path, "rb")


def _read_extent(f, lba: int, size: int, limit: int) -> bytes:
    if size == 0 or size > limit:
        raise _Invalid("extent size out of range")
    f.seek(lba * SECTOR)
    data = f.read(size)
    if len(data) != size:
        raise _Invalid("extent is past the end of the image")
    return data


def _root_files(f) -> Dict[str, Tuple[int, int]]:
    descriptor = _read_extent(f, PVD_SECTOR, SECTOR, SECTOR)
    if descriptor[0] != 1 or descriptor[1:6] != b"CD001" or descriptor[156] < 34:
        raise _Invalid("not an ISO 9660 descriptor")
    root_lba, = struct.unpack_from("<I", descriptor, 158)
    root_size, = struct.unpack_from("<I", descriptor, 166)
    data = _read_extent(f, root_lba, root_size, MAX_DIRECTORY)
    files: Dict[str, Tuple[int, int]] = {}
    offset = 0
    while offset < len(data):
        length = data[offset]
        if length == 0:  # records do not cross a sector: continue at the next one
            offset = (offset // SECTOR + 1) * SECTOR
            continue
        if length < 34 or offset + length > len(data):
            raise _Invalid("bad directory record")
        name_length = data[offset + 32]
        if 33 + name_length > length:
            raise _Invalid("bad file name")
        if not data[offset + 25] & 2:  # not a directory
            name = data[offset + 33:offset + 33 + name_length].decode("ascii", errors="replace").split(";")[0].upper()
            lba, = struct.unpack_from("<I", data, offset + 2)
            size, = struct.unpack_from("<I", data, offset + 10)
            files[name] = (lba, size)
        offset += length
    return files


def check_iso(path: Path, expected_sha1: str = EXPECTED_SLUS_SHA1, cancelled: Callable[[], bool] = lambda: False,
              max_executable: int = MAX_EXECUTABLE, opener: Callable = _open_binary) -> IsoResult:
    """Return VALID only for the original US release. Every failure is INVALID, never an exception."""
    try:
        with opener(Path(path)) as f:
            files = _root_files(f)
            if "SYSTEM.CNF" not in files or EXECUTABLE_NAME not in files:
                raise _Invalid("not the expected game edition")
            if cancelled():
                raise _Invalid("cancelled")
            config = _read_extent(f, *files["SYSTEM.CNF"], MAX_SYSTEM_CNF)
            if not _BOOT2.search(config):
                raise _Invalid("unexpected PS2 boot target")
            lba, size = files[EXECUTABLE_NAME]
            if size == 0 or size > max_executable:
                raise _Invalid("executable size out of range")
            digest = hashlib.sha1()
            f.seek(lba * SECTOR)
            remaining = size
            while remaining:
                if cancelled():
                    raise _Invalid("cancelled")
                chunk = f.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise _Invalid("executable is past the end of the image")
                digest.update(chunk)
                remaining -= len(chunk)
            if digest.hexdigest().lower() != expected_sha1.lower():
                raise _Invalid("executable checksum differs from the original release")
    except _Invalid as exc:
        return IsoResult(IsoStatus.INVALID, str(exc))
    except (OSError, struct.error, ValueError) as exc:
        return IsoResult(IsoStatus.INVALID, f"could not read the image: {exc}")
    return IsoResult(IsoStatus.VALID)
