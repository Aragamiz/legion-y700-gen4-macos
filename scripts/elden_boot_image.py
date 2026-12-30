# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Identify boot contents for the desktop wizard and the on-device installer."""
from __future__ import annotations

from pathlib import Path
import struct
import zlib

BOOT_PARTITION_BYTES = 100_663_296


def boot_image_kind(path: Path) -> str:
    """Classify the declared kernel, excluding partition padding and AVB metadata."""
    with path.open("rb") as stream:
        header = stream.read(4096)
        if len(header) != 4096 or header[:8] != b"ANDROID!":
            return "invalid"
        if b"erhai.installer=1" in header[44:1580]:
            return "elden_installer"
        size = struct.unpack_from("<I", header, 8)[0]
        if not 0 < size <= BOOT_PARTITION_BYTES - len(header):
            return "invalid"
        kernel = stream.read(size)
    if len(kernel) != size:
        return "invalid"
    if kernel.startswith(b"\x1f\x8b"):
        try:
            kernel = zlib.decompress(kernel, wbits=31)
        except zlib.error:
            return "invalid"
    if b"erhai.installer=1" in kernel or b"-elden-inst" in kernel:
        return "elden_installer"
    if struct.unpack_from("<I", header, 40)[0] != 4 or struct.unpack_from("<I", header, 20)[0] != 1584:
        return "invalid"
    if kernel[56:60] != b"ARMd":
        return "invalid"
    from multiboot.boot_hook_elden import try_unhook_kernel

    try:
        hooked = try_unhook_kernel(kernel)
    except ValueError:
        return "invalid"
    if hooked is not None:
        return "multiboot_with_android" if hooked["have_android"] else "macos_single_uefi"
    if b"UEFI SHIM armed" in kernel or b"_FVH" in kernel[:2 << 20]:
        return "macos_single_uefi"
    return "stock_android"
