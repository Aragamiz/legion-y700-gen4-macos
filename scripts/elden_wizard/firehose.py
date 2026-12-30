# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Recognize 9008 programmers and stage exactly the bytes checked for qdl."""
from __future__ import annotations

from collections.abc import Iterable
import hashlib
from pathlib import Path
import struct
import tempfile
import tomllib

from .state import DEFAULT_CONFIG

FIREHOSE_CANDIDATES = (
    "prog_firehose_ddr.elf",
    "xbl_s_devprg_ns.melf",
    "prog_firehose_y700g4.melf",
)
_PICK_LOADER = "请改选线刷包里的 prog_firehose_ddr.elf 或 xbl_s_devprg_ns.melf。"


def _has_loadable_entry(data: bytes) -> bool:
    """Check the outer ELF only. A multi-image programmer has additional data after its segments."""
    if len(data) < 52 or data[5:7] != b"\x01\x01":
        return False
    if data[4] == 1:
        entry, offset = struct.unpack_from("<II", data, 24)
        header_size, stride, count = struct.unpack_from("<HHH", data, 40)
        segment = struct.Struct("<IIIIIIII")
    elif data[4] == 2 and len(data) >= 64:
        entry, offset = struct.unpack_from("<QQ", data, 24)
        header_size, stride, count = struct.unpack_from("<HHH", data, 52)
        segment = struct.Struct("<IIQQQQQQ")
    else:
        return False
    if header_size != (52 if data[4] == 1 else 64) or offset < header_size:
        return False
    if stride != segment.size or offset + count * stride > len(data):
        return False

    found = False
    for pos in range(offset, offset + count * stride, stride):
        fields = segment.unpack_from(data, pos)
        if fields[0] != 1:  # PT_LOAD
            continue
        file_offset, vaddr, paddr, length, mem_size = fields[1:6] if data[4] == 1 else fields[2:7]
        if length > mem_size or (length and file_offset + length > len(data)):
            return False
        if vaddr <= entry < vaddr + length or paddr <= entry < paddr + length:
            found = True
    return found


def read_firehose(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError(f"找不到 9008 引导文件 {path.name}。{_PICK_LOADER}")
    with path.open("rb") as stream:
        magic = stream.read(4)
        if magic != b"\x7fELF":
            raise ValueError(f"{path.name} 缺少 ELF 文件头。{_PICK_LOADER}")
        data = magic + stream.read()

    lower = data.lower()
    if b"linuxloader" in lower or "linuxloader".encode("utf-16le") in lower or _contains_abl(data):
        raise ValueError(f"选中的是安卓开机引导（abl / LinuxLoader）。{_PICK_LOADER}")
    if not _has_loadable_entry(data):
        raise ValueError(f"{path.name} 的 ELF 入口或加载段无效。{_PICK_LOADER}")
    # TB322FC MELF files carry the Firehose XML vocabulary in an embedded image.
    if b"maxpayloadsizetotargetinbytes" not in lower or not any(
        tag in lower for tag in (b"getstorageinfo", b"rawmode", b"devprg")
    ):
        raise ValueError(f"{path.name} 中未找到 Firehose 协议标记。{_PICK_LOADER}")
    return data


def _contains_abl(data: bytes) -> bool:
    if b"_FVH" not in data:
        return False
    from elden_avb_downgrade_diag import _load_linuxloader_pe

    return _load_linuxloader_pe(data) is not None


def check_firehose_selection(path: Path, *, dry_run: bool) -> None:
    """Only command previews may use a placeholder path."""
    if not dry_run or path.exists():
        read_firehose(path)


def inspect_firehose(path: Path) -> dict:
    try:
        data = read_firehose(path)
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    digest = hashlib.sha256(data).hexdigest()
    pin = tomllib.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))["avb_redlines"]["firehose_sha256"]
    return {"ok": True, "size": len(data), "pinned": digest == pin}


def first_valid_firehose(candidates: Iterable[Path]) -> Path | None:
    for path in candidates:
        if path.is_file() and inspect_firehose(path)["ok"]:
            return path.resolve()
    return None


def stage_firehose_for_qdl(path: Path, stage_dir: Path, *, dry_run: bool) -> str:
    """Keep simulated commands usable with placeholders. Real qdl receives an ASCII basename."""
    if dry_run:
        check_firehose_selection(path, dry_run=True)
        return str(path)
    data = read_firehose(path)
    stage_dir.mkdir(parents=True, exist_ok=True)
    staged = stage_dir / "prog_firehose_staged.elf"
    if path.resolve() != staged.resolve():
        with tempfile.TemporaryDirectory(dir=stage_dir) as tmp:
            candidate = Path(tmp) / staged.name
            candidate.write_bytes(data)
            candidate.replace(staged)
    return staged.name
