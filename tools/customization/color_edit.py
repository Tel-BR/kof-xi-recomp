#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""
tools/customization/color_edit.py

KOF XI (PS2 SLUS-21687) Color Edit & Save File Management Library.
Provides exact binary serialization, PS2 checksum calculation, character select
slot resolution, fight CLUT generation, and validation for external customization.

Does NOT contain copyrighted game data; operates on buffers, synthetic templates,
or private dumps supplied by the user.
"""

import json
import struct
from typing import Dict, List, Optional, Tuple, Union

# Constants for PS2 SLUS-21687 Memory Card Save File (BASLUS-21687SYS)
SAVE_FILE_SIZE = 169400
CHECKSUM_SIZE = 4
HEADER_FLAGS_SIZE = 2
HEADER_SIZE = CHECKSUM_SIZE + HEADER_FLAGS_SIZE  # 6 bytes (0x0000..0x0005)

DEFAULT_PAL_OFFSET = 0x0006
DEFAULT_PAL_SIZE = 49152  # 48 characters * 1024 bytes (Palette A: 512B, Palette B: 512B)
DEFAULT_PAL_END = DEFAULT_PAL_OFFSET + DEFAULT_PAL_SIZE  # 0xC006

ALIGNMENT_GAP_OFFSET = 0xC006
ALIGNMENT_GAP_SIZE = 1360  # 0x550 bytes padding
ALIGNMENT_GAP_END = ALIGNMENT_GAP_OFFSET + ALIGNMENT_GAP_SIZE  # 0xC556

EDIT_SLOTS_OFFSET = 0xC556
NUM_CHARACTERS = 48
SLOTS_PER_CHARACTER = 2  # Edit 1 and Edit 2
TOTAL_EDIT_SLOTS = NUM_CHARACTERS * SLOTS_PER_CHARACTER  # 96 slots
EDIT_SLOT_SIZE = 1202  # 0x4B2 bytes
EDIT_SLOTS_SIZE = TOTAL_EDIT_SLOTS * EDIT_SLOT_SIZE  # 115,392 bytes (0x1C2C0)
EDIT_SLOTS_END = EDIT_SLOTS_OFFSET + EDIT_SLOTS_SIZE  # 0x28816

SYSTEM_SETTINGS_OFFSET = 0x28816
SYSTEM_SETTINGS_SIZE = 2580
SYSTEM_SETTINGS_END = SYSTEM_SETTINGS_OFFSET + SYSTEM_SETTINGS_SIZE  # 0x2922A

RECORDS_OFFSET = 0x2922A
RECORDS_SIZE = 708
RECORDS_END = RECORDS_OFFSET + RECORDS_SIZE  # 0x294EE

TRAILING_PADDING_OFFSET = 0x294EE
TRAILING_PADDING_SIZE = 202

# Checksum chunk size: (169,400 - 4) / 4 = 169,396 / 4 = 42,349 bytes (0xA56D)
CHECKSUM_CHUNK_SIZE = 42349

# CLUT Specifications
CLUT_ENTRIES = 256
CLUT_BYTES = CLUT_ENTRIES * 2  # 512 bytes (16-bit PSMCT16 RGBA1555)


def compute_ps2_checksum(data: bytes) -> bytes:
    """
    Computes the 4-byte checksum used by the PS2 release of KOF XI (FUN_0020f010).
    The algorithm divides the remaining 169,396 bytes into 4 quarters of 42,349 bytes,
    computing the 8-bit sum (modulo 256) of each quarter.
    """
    if len(data) != SAVE_FILE_SIZE:
        raise ValueError(f"Invalid save data size {len(data)}, expected {SAVE_FILE_SIZE}")

    csum = bytearray(4)
    for i in range(4):
        start = 4 + i * CHECKSUM_CHUNK_SIZE
        end = start + CHECKSUM_CHUNK_SIZE
        chunk = data[start:end]
        csum[i] = sum(chunk) & 0xFF
    return bytes(csum)


def verify_ps2_checksum(data: bytes) -> bool:
    """
    Verifies that data[:4] matches the computed PS2 checksum (FUN_0020f200).
    """
    if len(data) != SAVE_FILE_SIZE:
        return False
    return bytes(data[:4]) == compute_ps2_checksum(data)


def rgba8888_to_psmct16(r: int, g: int, b: int, a: int = 255) -> int:
    """
    Converts 8-bit RGBA components to 16-bit PS2 GS PSMCT16 (RGBA1555) little-endian value.
    Bits 0..4:   Red (5 bits)
    Bits 5..9:   Green (5 bits)
    Bits 10..14: Blue (5 bits)
    Bit 15:      Alpha (1 bit: 1 = opaque, 0 = transparent)
    """
    r5 = (r >> 3) & 0x1F
    g5 = (g >> 3) & 0x1F
    b5 = (b >> 3) & 0x1F
    a1 = 1 if a >= 128 else 0
    return r5 | (g5 << 5) | (b5 << 10) | (a1 << 15)


def psmct16_to_rgba8888(v: int) -> Tuple[int, int, int, int]:
    """
    Converts a 16-bit PSMCT16 value into 8-bit (R, G, B, A).
    """
    r5 = v & 0x1F
    g5 = (v >> 5) & 0x1F
    b5 = (v >> 10) & 0x1F
    a1 = (v >> 15) & 0x1

    r8 = (r5 << 3) | (r5 >> 2)
    g8 = (g5 << 3) | (g5 >> 2)
    b8 = (b5 << 3) | (b5 >> 2)
    a8 = 255 if a1 else 0
    return (r8, g8, b8, a8)


def get_slot_offset(character_id: int, slot_id: int) -> int:
    """
    Calculates byte offset in save file for a given character ID (0..47) and slot ID (1..2).
    """
    if not (0 <= character_id < NUM_CHARACTERS):
        raise ValueError(f"Character ID {character_id} out of bounds (0..{NUM_CHARACTERS-1})")
    if slot_id not in (1, 2):
        raise ValueError(f"Slot ID {slot_id} invalid (must be 1 or 2)")

    slot_index = character_id * SLOTS_PER_CHARACTER + (slot_id - 1)
    return EDIT_SLOTS_OFFSET + slot_index * EDIT_SLOT_SIZE


def create_synthetic_save() -> bytearray:
    """
    Generates an empty, properly sized and checksummed synthetic save file (169,400 bytes).
    Contains no copyrighted assets; sets default headers, clean slots, and valid checksum.
    """
    buf = bytearray(SAVE_FILE_SIZE)
    # Set default header status flags (0x0080 at offset 4)
    buf[4] = 0x80
    buf[5] = 0x00

    # Initialize edit slots with base template markers
    for char_id in range(NUM_CHARACTERS):
        for slot in (1, 2):
            off = get_slot_offset(char_id, slot)
            # Default marker bytes
            buf[off] = 0x01 if slot == 1 else 0x00
            buf[off + 1] = 0x46 if slot == 1 else 0x70

    # Calculate and store valid checksum
    csum = compute_ps2_checksum(buf)
    buf[:4] = csum
    return buf


class ColorEditSave:
    """
    High-level manager for KOF XI save files and color customization.
    """
    def __init__(self, data: Optional[Union[bytes, bytearray]] = None):
        if data is None:
            self._buffer = create_synthetic_save()
        else:
            if len(data) != SAVE_FILE_SIZE:
                raise ValueError(f"Invalid save size {len(data)}, expected {SAVE_FILE_SIZE}")
            self._buffer = bytearray(data)

    @property
    def buffer(self) -> bytes:
        return bytes(self._buffer)

    def is_valid_checksum(self) -> bool:
        return verify_ps2_checksum(self._buffer)

    def update_checksum(self) -> None:
        self._buffer[:4] = compute_ps2_checksum(self._buffer)

    def read_edit_slot(self, character_id: int, slot_id: int) -> bytes:
        """
        Reads raw 1,202-byte edit descriptor for a character and slot.
        """
        off = get_slot_offset(character_id, slot_id)
        return bytes(self._buffer[off : off + EDIT_SLOT_SIZE])

    def write_edit_slot(self, character_id: int, slot_id: int, slot_data: bytes) -> None:
        """
        Writes raw 1,202-byte edit descriptor and updates checksum.
        """
        if len(slot_data) != EDIT_SLOT_SIZE:
            raise ValueError(f"Invalid slot data size {len(slot_data)}, expected {EDIT_SLOT_SIZE}")
        off = get_slot_offset(character_id, slot_id)
        self._buffer[off : off + EDIT_SLOT_SIZE] = slot_data
        self.update_checksum()

    def set_custom_palette(
        self,
        character_id: int,
        slot_id: int,
        palette_rgba: List[Tuple[int, int, int, int]]
    ) -> None:
        """
        Synthesizes an edit slot from a list of RGBA tuples (up to 256 entries).
        Encodes entries into 16-bit PSMCT16 format.
        """
        if len(palette_rgba) > CLUT_ENTRIES:
            raise ValueError(f"Too many palette entries ({len(palette_rgba)} > {CLUT_ENTRIES})")

        slot_buf = bytearray(EDIT_SLOT_SIZE)
        # Write up to 256 colors as 16-bit PSMCT16 (512 bytes)
        for i, (r, g, b, a) in enumerate(palette_rgba):
            val16 = rgba8888_to_psmct16(r, g, b, a)
            struct.pack_into("<H", slot_buf, i * 2, val16)

        # Retain slot header / editor marker
        slot_buf[512] = 0x01 if slot_id == 1 else 0x00
        slot_buf[513] = 0x46 if slot_id == 1 else 0x70

        self.write_edit_slot(character_id, slot_id, bytes(slot_buf))

    def resolve_fight_clut(
        self,
        character_id: int,
        button_or_slot: str
    ) -> bytes:
        """
        Simulates character select button resolution and fight CLUT generation:
        - 'A' / 'LP': Default Palette A (from DEF.PAL region, 512 bytes)
        - 'B' / 'LK': Default Palette B (from DEF.PAL region, 512 bytes)
        - 'EDIT_1' / 'R1': Custom Edit Slot 1 (synthesized 512-byte CLUT)
        - 'EDIT_2' / 'R2': Custom Edit Slot 2 (synthesized 512-byte CLUT)
        """
        if not (0 <= character_id < NUM_CHARACTERS):
            raise ValueError(f"Character ID {character_id} out of bounds")

        btn = button_or_slot.upper()
        if btn in ("A", "LP"):
            # Default Palette A
            off = DEFAULT_PAL_OFFSET + character_id * 1024
            return bytes(self._buffer[off : off + CLUT_BYTES])
        elif btn in ("B", "LK"):
            # Default Palette B
            off = DEFAULT_PAL_OFFSET + character_id * 1024 + CLUT_BYTES
            return bytes(self._buffer[off : off + CLUT_BYTES])
        elif btn in ("EDIT_1", "R1", "SLOT_1"):
            # Custom Edit Slot 1
            off = get_slot_offset(character_id, 1)
            return bytes(self._buffer[off : off + CLUT_BYTES])
        elif btn in ("EDIT_2", "R2", "SLOT_2"):
            # Custom Edit Slot 2
            off = get_slot_offset(character_id, 2)
            return bytes(self._buffer[off : off + CLUT_BYTES])
        else:
            raise ValueError(f"Unsupported button/slot selection '{button_or_slot}'")

    def export_to_kofcol_json(
        self,
        character_id: int,
        slot_id: int,
        character_name: str = "Unknown",
        author: str = "Author"
    ) -> str:
        """
        Exports an edit slot to the candidate .kofcol JSON format for Issue #24.
        """
        slot = self.read_edit_slot(character_id, slot_id)
        clut_bytes = slot[:CLUT_BYTES]
        colors = []
        for i in range(CLUT_ENTRIES):
            val16 = struct.unpack_from("<H", clut_bytes, i * 2)[0]
            r, g, b, a = psmct16_to_rgba8888(val16)
            colors.append(f"#{r:02X}{g:02X}{b:02X}")

        doc = {
            "format": "kofcol",
            "format_version": 1,
            "character_id": character_id,
            "character_name": character_name,
            "target_slot": f"edit_{slot_id}",
            "author": author,
            "palette": colors
        }
        return json.dumps(doc, indent=2)

    def import_from_kofcol_json(self, json_str: str) -> Tuple[int, int]:
        """
        Imports customization from .kofcol JSON, validates schema and ranges,
        and applies to the target character and slot without corrupting other data.
        Returns (character_id, slot_id).
        """
        try:
            doc = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"Malformed JSON: {e}")

        if not isinstance(doc, dict):
            raise ValueError("Root JSON must be an object")

        if doc.get("format") != "kofcol":
            raise ValueError("Invalid format identifier (expected 'kofcol')")

        char_id = doc.get("character_id")
        if char_id is None or not (0 <= char_id < NUM_CHARACTERS):
            raise ValueError(f"Invalid character_id: {char_id}")

        target_slot_str = str(doc.get("target_slot", "edit_1")).lower()
        if target_slot_str in ("edit_1", "1", "slot_1"):
            slot_id = 1
        elif target_slot_str in ("edit_2", "2", "slot_2"):
            slot_id = 2
        else:
            raise ValueError(f"Invalid target_slot: {target_slot_str}")

        palette_list = doc.get("palette")
        if not isinstance(palette_list, list) or len(palette_list) == 0:
            raise ValueError("Palette must be a non-empty list of hex colors")
        if len(palette_list) > CLUT_ENTRIES:
            raise ValueError(f"Palette exceeds {CLUT_ENTRIES} entries")

        rgba_list = []
        for c in palette_list:
            if not isinstance(c, str) or not c.startswith("#") or len(c) not in (7, 9):
                raise ValueError(f"Invalid hex color string: {c}")
            r = int(c[1:3], 16)
            g = int(c[3:5], 16)
            b = int(c[5:7], 16)
            a = int(c[7:9], 16) if len(c) == 9 else 255
            rgba_list.append((r, g, b, a))

        # Pad to 256 entries if necessary
        while len(rgba_list) < CLUT_ENTRIES:
            rgba_list.append((0, 0, 0, 0))

        self.set_custom_palette(char_id, slot_id, rgba_list)
        return (char_id, slot_id)
