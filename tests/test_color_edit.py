#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""
tests/test_color_edit.py

Automated unit tests for KOF XI PS2 Color Edit lifecycle, checksum calculation,
slot offset mathematics, character select resolution, JSON import/export, and
malformed input rejection.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
from tools.customization.color_edit import (
    ColorEditSave,
    SAVE_FILE_SIZE,
    CLUT_BYTES,
    CLUT_ENTRIES,
    NUM_CHARACTERS,
    SLOTS_PER_CHARACTER,
    EDIT_SLOTS_OFFSET,
    EDIT_SLOT_SIZE,
    compute_ps2_checksum,
    verify_ps2_checksum,
    get_slot_offset,
    rgba8888_to_psmct16,
    psmct16_to_rgba8888,
    create_synthetic_save,
)


def test_save_size_and_checksum_verification():
    save_buf = create_synthetic_save()
    assert len(save_buf) == SAVE_FILE_SIZE
    assert verify_ps2_checksum(save_buf) is True

    # Corrupt a single byte in the payload
    corrupted = bytearray(save_buf)
    corrupted[1000] ^= 0x55
    assert verify_ps2_checksum(corrupted) is False

    # Corrupting file length must fail
    assert verify_ps2_checksum(save_buf[:-1]) is False


def test_slot_offset_math():
    # Slot 0 (Char 0, Slot 1)
    assert get_slot_offset(0, 1) == EDIT_SLOTS_OFFSET
    # Slot 1 (Char 0, Slot 2)
    assert get_slot_offset(0, 2) == EDIT_SLOTS_OFFSET + EDIT_SLOT_SIZE
    # Last slot (Char 47, Slot 2)
    last_slot_idx = NUM_CHARACTERS * SLOTS_PER_CHARACTER - 1
    expected_last_offset = EDIT_SLOTS_OFFSET + last_slot_idx * EDIT_SLOT_SIZE
    assert get_slot_offset(47, 2) == expected_last_offset

    # Bounds checking
    with pytest.raises(ValueError):
        get_slot_offset(-1, 1)
    with pytest.raises(ValueError):
        get_slot_offset(48, 1)
    with pytest.raises(ValueError):
        get_slot_offset(0, 0)
    with pytest.raises(ValueError):
        get_slot_offset(0, 3)


def test_psmct16_color_conversion():
    # Black
    assert rgba8888_to_psmct16(0, 0, 0, 0) == 0x0000
    # Opaque white
    assert rgba8888_to_psmct16(255, 255, 255, 255) == 0xFFFF
    # Pure red opaque
    red16 = rgba8888_to_psmct16(255, 0, 0, 255)
    assert red16 == (0x1F | (1 << 15))

    # Round trip
    r, g, b, a = psmct16_to_rgba8888(red16)
    assert r == 255
    assert g == 0
    assert b == 0
    assert a == 255


def test_color_edit_lifecycle_and_character_select():
    save = ColorEditSave()
    char_id = 5
    slot_id = 2

    # Set custom color
    test_palette = [(128, 64, 32, 255)] * 256
    save.set_custom_palette(char_id, slot_id, test_palette)
    assert save.is_valid_checksum() is True

    # Character select resolution
    clut_default = save.resolve_fight_clut(char_id, "LP")
    clut_edit = save.resolve_fight_clut(char_id, "R2")

    assert len(clut_default) == CLUT_BYTES
    assert len(clut_edit) == CLUT_BYTES

    # Verify custom color in extracted fight CLUT
    val16 = int.from_bytes(clut_edit[:2], "little")
    r, g, b, a = psmct16_to_rgba8888(val16)
    assert abs(r - 128) < 8
    assert abs(g - 64) < 8
    assert abs(b - 32) < 8
    assert a == 255


def test_kofcol_json_export_and_import():
    save = ColorEditSave()
    char_id = 10
    slot_id = 1

    json_doc = save.export_to_kofcol_json(char_id, slot_id, "TestChar", "Tester")
    assert '"format": "kofcol"' in json_doc
    assert f'"character_id": {char_id}' in json_doc

    # Import back into another slot
    imported_char, imported_slot = save.import_from_kofcol_json(json_doc)
    assert imported_char == char_id
    assert imported_slot == slot_id
    assert save.is_valid_checksum() is True


def test_rejection_of_bad_customization_files():
    save = ColorEditSave()
    initial_buf = bytes(save.buffer)

    bad_payloads = [
        "",
        "null",
        '{"format": "wrong"}',
        '{"format": "kofcol", "character_id": -5}',
        '{"format": "kofcol", "character_id": 48}',
        '{"format": "kofcol", "character_id": 0, "target_slot": "slot_5"}',
        '{"format": "kofcol", "character_id": 0, "target_slot": "edit_1", "palette": []}',
        '{"format": "kofcol", "character_id": 0, "target_slot": "edit_1", "palette": ["not_a_hex"]}',
    ]

    for payload in bad_payloads:
        with pytest.raises(ValueError):
            save.import_from_kofcol_json(payload)
        # Buffer must be untouched
        assert bytes(save.buffer) == initial_buf
