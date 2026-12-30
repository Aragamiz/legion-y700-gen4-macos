# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Small synthetic ELF files for the offline 9008 wizard tests."""
import struct


def make_loader(payload: bytes = b"MaxPayloadSizeToTargetInBytes\0getstorageinfo\0rawmode", *,
                elf64: bool = False, entry: int = 0x1000) -> bytes:
    ident = b"\x7fELF" + bytes([2 if elf64 else 1, 1, 1]) + bytes(9)
    size = len(payload)
    if elf64:
        header = struct.pack("<16sHHIQQQIHHHHHH", ident, 2, 183, 1, entry, 64, 0, 0, 64, 56, 1, 0, 0, 0)
        segment = struct.pack("<IIQQQQQQ", 1, 5, 120, 0x1000, 0x1000, size, size, 1)
    else:
        header = struct.pack("<16sHHIIIIIHHHHHH", ident, 2, 243, 1, entry, 52, 0, 0, 52, 32, 1, 0, 0, 0)
        segment = struct.pack("<IIIIIIII", 1, 84, 0x1000, 0x1000, size, size, 5, 1)
    return header + segment + payload
