# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""Original-game-ISO check of the launcher (ADR-0003, V2 handoff). Images are built in memory from
invented bytes: no game data is used here."""

import hashlib
import struct
import tempfile
import unittest
from pathlib import Path

from tools.launcher.iso_check import IsoStatus, check_iso

SECTOR = 2048
BOOT = b"BOOT2 = cdrom0:\\SLUS_216.87;1\r\nVER = 1.00\r\nVMODE = NTSC\r\n"
EXECUTABLE = b"invented executable bytes " * 40


def record(name: bytes, lba: int, size: int, flags: int = 0) -> bytes:
    length = 33 + len(name)
    length += length % 2
    rec = bytearray(length)
    rec[0] = length
    struct.pack_into("<I", rec, 2, lba)
    struct.pack_into("<I", rec, 10, size)
    rec[25] = flags
    rec[32] = len(name)
    rec[33:33 + len(name)] = name
    return bytes(rec)


def build_iso(system=BOOT, executable=EXECUTABLE, names=(b"SYSTEM.CNF;1", b"SLUS_216.87;1"), magic=b"CD001"):
    """Sector 16 descriptor, sector 17 root directory, then one extent per file."""
    system_lba, exe_lba = 18, 20
    root = record(b"\x00", 17, SECTOR, 2) + record(b"\x01", 17, SECTOR, 2)
    root += record(names[0], system_lba, len(system)) + record(names[1], exe_lba, len(executable))
    image = bytearray(SECTOR * 40)
    pvd = bytearray(SECTOR)
    pvd[0] = 1
    pvd[1:6] = magic
    pvd[156:156 + 34] = record(b"\x00", 17, SECTOR, 2)[:34]
    image[16 * SECTOR:17 * SECTOR] = pvd
    image[17 * SECTOR:17 * SECTOR + len(root)] = root
    image[system_lba * SECTOR:system_lba * SECTOR + len(system)] = system
    image[exe_lba * SECTOR:exe_lba * SECTOR + len(executable)] = executable
    return bytes(image)


class IsoCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sha1 = hashlib.sha1(EXECUTABLE).hexdigest()

    def write(self, data: bytes) -> Path:
        path = Path(self.tmp.name) / "disc.iso"
        path.write_bytes(data)
        return path

    def test_a_matching_image_is_valid(self):
        result = check_iso(self.write(build_iso()), expected_sha1=self.sha1)
        self.assertEqual(result.status, IsoStatus.VALID)

    def test_a_different_executable_is_invalid(self):
        iso = build_iso(executable=b"another executable " * 30)
        self.assertEqual(check_iso(self.write(iso), expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_a_missing_file_is_invalid_not_a_crash(self):
        self.assertEqual(check_iso(Path(self.tmp.name) / "nope.iso", expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_a_file_that_is_not_iso9660_is_invalid(self):
        self.assertEqual(check_iso(self.write(b"\0" * 5000), expected_sha1=self.sha1).status, IsoStatus.INVALID)
        self.assertEqual(check_iso(self.write(build_iso(magic=b"XXXXX")), expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_a_truncated_image_is_invalid(self):
        self.assertEqual(check_iso(self.write(build_iso()[:19 * SECTOR]), expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_the_boot_target_must_name_the_us_executable(self):
        iso = build_iso(system=b"BOOT2 = cdrom0:\\SLES_123.45;1\r\n")
        self.assertEqual(check_iso(self.write(iso), expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_the_boot_line_accepts_the_usual_spellings(self):
        for line in (b"BOOT2=cdrom0:\\SLUS_216.87;1\n", b"boot2 = cdrom0:SLUS_216.87\r\n", b"BOOT2 = cdrom0:\\SLUS_216.87"):
            with self.subTest(line=line):
                self.assertEqual(check_iso(self.write(build_iso(system=line)), expected_sha1=self.sha1).status, IsoStatus.VALID)

    def test_missing_files_are_invalid(self):
        iso = build_iso(names=(b"README.TXT;1", b"SLUS_216.87;1"))
        self.assertEqual(check_iso(self.write(iso), expected_sha1=self.sha1).status, IsoStatus.INVALID)

    def test_an_executable_larger_than_the_limit_is_refused_without_reading_it(self):
        result = check_iso(self.write(build_iso()), expected_sha1=self.sha1, max_executable=100)
        self.assertEqual(result.status, IsoStatus.INVALID)

    def test_only_the_needed_ranges_are_read(self):
        reads = []

        class Spy:
            def __init__(self, path):
                self.f = open(path, "rb")

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.f.close()

            def seek(self, pos):
                self.pos = pos
                self.f.seek(pos)

            def read(self, n):
                reads.append((self.pos, n))
                data = self.f.read(n)
                self.pos += len(data)
                return data

        iso = build_iso() + bytes(SECTOR * 5000)  # a long, empty tail that must never be read
        check_iso(self.write(iso), expected_sha1=self.sha1, opener=Spy)
        self.assertTrue(reads)
        self.assertLess(max(pos + n for pos, n in reads), 25 * SECTOR)

    def test_a_cancelled_check_reports_nothing_valid(self):
        result = check_iso(self.write(build_iso()), expected_sha1=self.sha1, cancelled=lambda: True)
        self.assertEqual(result.status, IsoStatus.INVALID)


if __name__ == "__main__":
    unittest.main()
