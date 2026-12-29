#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""TB322FC (`elden`) complete end-to-end on-device macOS installation & update engine (Plan B).

Orchestrates all 3 on-device modes (`update`, `reinstall-macos`, `install`) inside the zero-proprietary-firmware
Linux RAM installer (`7.4.0-rc6-elden-inst` with `apfs.ko`, `mkapfs`, `apfsck`, `macho-inventory`, `liblzfse.so.1`,
`cryptography`, `zstd`, `mkfs.fat`, `losetup`):

  1. `check`     : Power redline (>=50% or charger), local RO 14/14 TB322FC firmware verification (blocks OnePlus),
                   LUN0 `sda1..sda15` redline verification, LUN4 `boot_a` 96 MiB & AVB reference verification, and
                   `PREBUILT-SHA256SUMS` verification.
  2. `partition` : (`install` / `reinstall-macos` only; skipped in `update`)
                   - `install`: computes safe LUN0 GPT carve (`sda1..sda15` byte-locked; `macos_esp >= LBA 6,000,000`),
                     writes ONLY LBA 0..5 + 5-sector backup GPT with full readback, formats `macos_esp` FAT32, zeroes
                     8 MiB `macos_nvram`, and saves GPT + `boot_a_ref.img` backups onto `macos_esp`.
                   - `reinstall-macos`: verifies existing `macos_esp`/`macos_nvram`/`macos` partitions without altering
                     LUN0 GPT or Android `userdata`, preserves backup metadata, reformats `macos_esp`, zeroes `macos_nvram`.
  3. `download`  : Downloads Plan A compliant prebuilt archives (`elden-prebuilt-{boot,kernel,userland}.tar.zst` +
                   `prebuilt-manifest.json`), verifies SHA-256 & zero-vendor-FW compliance audit, hydrates them, and
                   fetches pinned Apple macOS 27.3 (26C62) members (`KernelCache` only for `update`; OS + Cryptexes +
                   TrustCaches + KernelCache for `install`/`reinstall-macos`).
  4. `assemble`  : Stages tablet's OWN 14/14 local RO stock firmware + hydrated Plan A userland into TB322FC recipe,
                   builds containerless APFS `project.img` + `DBRDISK1` `scratch-project.img` via Linux `mkapfs` +
                   `apfs.ko`, builds/updates `macos` APFS container & `graphics.trustcache` (`macho-inventory` +
                   `apfsck`), links `kernelcollection-persistent.bin` (`ERHAI_BOARD=elden`, `ELDEN_AUDIO_AW88461=1`),
                   packs `BOOT.BIN` + `boot-elden-esp-raw.img`, converts `boot-elden-esp-raw.img` to TB322FC GKI v4
                   (Pitfall #70) + verifies elden ramoops `0xC2000000` (Pitfall #71), and runs `verify_release.py`.
  5. `boot`      : Atomically installs `UniXNU.efi`, `BOOT.BIN`, `VERSION`, and `scan/*` onto `macos_esp` (with
                   automatic rollback on error), AVB-signs `boot-elden-esp-raw.img` with public AOSP `testkey`
                   inheriting stock `props` & `rollback_index` (`.096` rb=0 / `.073` rb=1738713600), flashes LUN4
                   `boot_a` with full 96 MiB SHA-256 readback, marks slot A successful (`boot_slot.py`), and re-locks
                   `/dev/sda` read-only.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

THIS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = THIS_DIR.parent
REPO_ROOT = SCRIPTS_DIR.parent
for _p in (str(THIS_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import elden_tablet_install as ti  # noqa: E402
from elden_gpt_carve import scan_disk_bytes, set_scan_disk_size  # noqa: E402

DEFAULT_PROFILE = "gpu_touch_wifi_usb_v017_dpuflip"
SCAN_REL = Path("EFI/DARWIN/scan")
BACKUP_REL = Path("EFI/elden-installer/backup")
DEFAULT_AOSP_TESTKEY = Path("/opt/erhai/keys/aosp_testkey_rsa4096.pem")
DEFAULT_ABL_CMDLINE = Path("/run/erhai/abl-cmdline")
# Upstream boot_slot.py reserves /run/installer-hold for a damaged GPT.
DEFAULT_INSTALLER_HOLD = Path("/run/elden-installer-busy")
DEFAULT_INSTALLER_ACTIVE = Path("/run/installer-active")
DEFAULT_UPSTREAM_ADRENO_RAW = (
    "https://raw.githubusercontent.com/yzddmr6/onepluspad-2pro-macos/v0.17.0/firmware/vendor/erhai/Adreno830"
)

# Kernel-driver compiled-in SHA-256 whitelist files (driver refuses to load if unregistered).
KERNEL_PINNED_FW = (
    ("zap_mbn_sha256", "zap_mbn_alt_sha256", "gen80000_zap.mbn", "Library/Firmware/Adreno830/gen80000_zap.mbn", "zap_mbn_bytes"),
    ("vpu35_mbn_sha256", "vpu35_mbn_alt_sha256", "vpu35_4v.mbn", "Library/Firmware/Sm8750Video-elden/vpu35_4v.mbn", "vpu35_mbn_bytes"),
    ("aw88461_acf_sha256", None, "aw882xx_acf.bin", "Library/Firmware/EldenAudio/aw882xx_acf.bin", "aw88461_acf_bytes"),
)
# Non-kernel-pinned TB322FC stock firmware (accepts any non-banned TB322FC ZUXOS batch to avoid false blocks on OTAs).
FLEXIBLE_TB322FC_FW = (
    ("touch_fw_sha256", "novatek_ts_csot_3k_fw.bin", "Library/Firmware/novatek/novatek_ts_csot_3k_fw.bin", 16384),
    ("wifi_amss_sha256", "amss20.bin", "Library/Firmware/WCN7860/amss20.bin", 1_000_000),
    ("wifi_phy_ucode_sha256", "phy_ucode20.elf", "Library/Firmware/WCN7860/phy_ucode20.elf", 4096),
    ("wifi_aux_ucode_sha256", "aux_ucode20.elf", "Library/Firmware/WCN7860/aux_ucode20.elf", 4096),
    ("wifi_bdwlan_sha256", "bdwlan.elf", "Library/Firmware/WCN7860/bdwlan.elf", 16384),
    ("wifi_regdb_sha256", "regdb.bin", "Library/Firmware/WCN7860/regdb.bin", 1024),
    ("wifi_qdss_sha256", "qdss_trace_config_v2.cfg", "Library/Firmware/WCN7860/qdss_trace_config_v2.cfg", 64),
)
# Adreno 830 microcode files pinned in Sm8750Gpu/StockFirmware.h (GMU matches Lenovo stock; SQE/AQE fetched if absent).
ADRENO_MICROCODE_SPECS = (
    ("gmu_bin_sha256", "gen80000_gmu.bin", "Library/Firmware/Adreno830/gen80000_gmu.bin"),
    ("sqe_fw_sha256", "gen80000_sqe.fw", "Library/Firmware/Adreno830/gen80000_sqe.fw"),
    ("aqe_fw_sha256", "gen80000_aqe.fw", "Library/Firmware/Adreno830/gen80000_aqe.fw"),
)


INSTALLER_BOOT_MARKERS = (b"erhai.installer=1", b"-elden-inst")


def is_installer_boot_image(path: Path) -> bool:
    """Return True if `path` is an Elden on-device installer boot image (raw v2/v4 or Stage-0-hooked installer)."""
    if not (path.is_file() or path.is_block_device()):
        return False
    try:
        with path.open("rb") as f:
            hdr = f.read(4096)
            if len(hdr) < 64 or hdr[:8] != b"ANDROID!":
                return False
            if b"erhai.installer=1" in hdr[64:576]:
                return True
            ksize = struct.unpack_from("<I", hdr, 8)[0]
            scan_limit = min(max(ksize, 0), 96 * 1024 * 1024)
            rem = scan_limit
            tail = b""
            while rem > 0:
                chunk = f.read(min(2 * 1024 * 1024, rem))
                if not chunk:
                    break
                rem -= len(chunk)
                buf = tail + chunk
                for marker in INSTALLER_BOOT_MARKERS:
                    if marker in buf:
                        return True
                tail = buf[-64:]
    except OSError:
        return False
    return False


def _is_valid_android_gki_boot(path: Path) -> bool:
    """Return True if `path` holds a genuine non-installer Android GKI v4 boot image with an ARM64 kernel."""
    if not (path.is_file() or path.is_block_device()):
        return False
    try:
        with path.open("rb") as f:
            hdr = f.read(4096)
            if len(hdr) < 64 or hdr[:8] != b"ANDROID!":
                return False
            ksize = struct.unpack_from("<I", hdr, 8)[0]
            hver = struct.unpack_from("<I", hdr, 40)[0]
            if hver != 4 or ksize < 4096 or ksize > 96 * 1024 * 1024:
                return False
            khead = f.read(64)
            if len(khead) < 64 or (khead[56:60] != b"ARMd" and khead[:2] != b"\x1f\x8b"):
                return False
    except OSError:
        return False
    return not is_installer_boot_image(path)


def _copy_boot_image_bounded(src: Path, dst: Path, max_bytes: int = ti.BOOT_PARTITION_BYTES) -> Path:
    """Copy a boot partition or file (up to 96 MiB) into RAM work storage."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    copied = 0
    with src.open("rb") as fin, tmp.open("wb") as fout:
        while copied < max_bytes:
            chunk = fin.read(min(1 << 20, max_bytes - copied))
            if not chunk:
                break
            fout.write(chunk)
            copied += len(chunk)
    os.replace(tmp, dst)
    return dst


def resolve_android_boot_source(
    *,
    active_slot: str,
    active_boot_ref: Path | None,
    active_boot_dev: Path,
    partlabel_dir: Path,
    ram_backup_dir: Path,
    esp_backup_ref: Path | None = None,
) -> tuple[Path | None, str]:
    """Locate a genuine non-installer stock Android GKI v4 boot image for Stage 0 hooking.

    When booted via Plan B (6-second 9008 flash of `elden-installer-gki-v4.img` onto active
    `boot_{slot}`), active `boot_{slot}` contains the installer kernel — NEVER hook it as Android!
    Precedence:
      1. Saved `macos_esp/EFI/elden-installer/backup/boot_a_ref.img` (if valid & non-installer)
      2. Active slot `active_boot_ref` / `active_boot_dev` (if valid & non-installer)
      3. Inactive A/B slot `boot_{other_slot}` (e.g. `boot_b` when active is `a`)
    """
    if esp_backup_ref is not None and _is_valid_android_gki_boot(esp_backup_ref):
        return esp_backup_ref, "esp_backup"
    if active_boot_ref is not None and _is_valid_android_gki_boot(active_boot_ref):
        return active_boot_ref, f"boot_{active_slot}_ref"
    if _is_valid_android_gki_boot(active_boot_dev):
        dst = ram_backup_dir / f"android_boot_{active_slot}.img"
        return _copy_boot_image_bounded(active_boot_dev, dst), f"boot_{active_slot}_dev"
    other_slot = "b" if active_slot == "a" else "a"
    other_dev = partlabel_dir / f"boot_{other_slot}"
    if _is_valid_android_gki_boot(other_dev):
        dst = ram_backup_dir / f"android_boot_{other_slot}.img"
        return _copy_boot_image_bounded(other_dev, dst), f"boot_{other_slot}"
    return None, "missing"


def _detect_slot_from_lun4_gpt(lun4_dev: Path, sector_size: int = 4096) -> str | None:
    """Read LUN4 GPT boot_a / boot_b A/B attribute bits (48..55) to determine active hardware slot."""
    try:
        with lun4_dev.open("rb") as f:
            data = f.read(6 * sector_size)
    except OSError:
        return None
    if len(data) < 2 * sector_size or data[sector_size : sector_size + 8] != b"EFI PART":
        return None
    entries_lba = struct.unpack_from("<Q", data, sector_size + 72)[0]
    num_entries, entry_sz = struct.unpack_from("<II", data, sector_size + 80)
    base = entries_lba * sector_size
    if base + entry_sz > len(data):
        return None
    scores: dict[str, tuple[int, int]] = {}
    for i in range(min(num_entries, 128)):
        off = base + i * entry_sz
        if off + 128 > len(data):
            break
        if data[off : off + 16] == b"\x00" * 16:
            continue
        name = data[off + 56 : off + 128].decode("utf-16-le", "replace").rstrip("\x00")
        if name in ("boot_a", "boot_b"):
            attrs = struct.unpack_from("<Q", data, off + 48)[0]
            slot_byte = (attrs >> 48) & 0xFF
            # Qualcomm GPT A/B flags: bits 48..49 priority (0..3), bit 50 active, bit 54 successful
            prio = slot_byte & 0x03
            active = 1 if (slot_byte & 0x04) else 0
            scores[name[-1]] = (active, prio)
    if "a" in scores and "b" in scores and scores["a"] != scores["b"]:
        return "b" if scores["b"] > scores["a"] else "a"
    return None


def detect_active_slot(
    cmdline_path: Path = DEFAULT_ABL_CMDLINE,
    *,
    partlabel_dir: Path | None = None,
    lun4_dev: Path | None = None,
) -> str:
    """Detect active Android A/B slot ('a' or 'b') from ABL cmdline, bootconfig, installer partition, or LUN4 GPT."""
    sources = [cmdline_path]
    if cmdline_path == DEFAULT_ABL_CMDLINE:
        sources.append(Path("/proc/bootconfig"))
    for src in sources:
        if src.is_file():
            txt = src.read_text(errors="ignore")
            m = re.search(r"(?:^|[\s,])androidboot\.slot_suffix\s*=\s*\"?_([ab])\"?(?:[\s,]|$)", txt)
            if m:
                return m.group(1)

    pdir = partlabel_dir if partlabel_dir is not None else (Path("/dev/disk/by-partlabel") if cmdline_path == DEFAULT_ABL_CMDLINE else None)
    if pdir is not None and pdir.is_dir():
        ba = pdir / "boot_a"
        bb = pdir / "boot_b"
        if ba.exists() and bb.exists():
            a_inst = is_installer_boot_image(ba)
            b_inst = is_installer_boot_image(bb)
            if b_inst and not a_inst:
                return "b"
            if a_inst and not b_inst:
                return "a"

    l4 = lun4_dev if lun4_dev is not None else (Path("/dev/sde") if cmdline_path == DEFAULT_ABL_CMDLINE else None)
    if l4 is not None and l4.exists():
        gpt_slot = _detect_slot_from_lun4_gpt(l4)
        if gpt_slot in ("a", "b"):
            return gpt_slot
    return "a"


def detect_bootloader_unlocked(
    cmdline_path: Path = DEFAULT_ABL_CMDLINE,
    *,
    boot_dev: Path | None = None,
    probe_boot_dev: bool = False,
) -> bool:
    """Return True when booted on an unlocked Bootloader (Route 2).

    Handles Android 15/16 GKI v4 tablets where ABL places `androidboot.verifiedbootstate=orange`
    in bootconfig rather than `/chosen/bootargs`: on live hardware, if active `boot_{slot}` does
    not carry a valid AOSP-testkey signature (e.g. `fastboot boot` over stock .259 OEM boot or
    unsigned installer flash), the running installer is mathematical proof of an unlocked BL.
    """
    sources = [cmdline_path]
    if cmdline_path == DEFAULT_ABL_CMDLINE:
        sources.append(Path("/proc/bootconfig"))
    for src in sources:
        if src.is_file():
            txt = src.read_text(errors="ignore")
            if re.search(r"androidboot\.verifiedbootstate\s*=\s*\"?orange\"?", txt) or re.search(
                r"androidboot\.flash\.locked\s*=\s*\"?0\"?", txt
            ):
                return True
            if re.search(r"androidboot\.verifiedbootstate\s*=\s*\"?green\"?", txt) or re.search(
                r"androidboot\.flash\.locked\s*=\s*\"?1\"?", txt
            ):
                return False

    if boot_dev is not None and boot_dev.exists() and (probe_boot_dev or boot_dev.is_block_device()):
        try:
            sign_mod = _load_mod("elden_sign_boot_probe", REPO_ROOT / "scripts/elden-sign-boot.py")
            info = sign_mod.inspect_avb_boot(boot_dev, expected_rollback_index=None)
            if not info.get("passed"):
                return True
        except Exception:
            pass
    return False


OPLUS_VPU35_HEAD4K_SHA256 = "9231e54078454ae02725b54268ef421ab6669c88d5f922d0085304c00be18b15"


def _crc8_maxim(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc >> 1) ^ 0x8C) if (crc & 1) else (crc >> 1)
    return crc


def _verify_unlisted_aw88461_acf_file(path: Path) -> tuple[bool, str]:
    """Validate an unlisted Lenovo TB322FC AW88461 ACF v1 file matching Aw88461.cpp::parseAcfProfile."""
    data = path.read_bytes()
    nlen = len(data)
    if nlen < 68 or nlen > 65536:
        return False, f"文件大小 {nlen} B 超出 AW88461 ACF 合理范围"
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic != 0x0A15F908:
        return False, f"ACF 魔数不匹配 ({magic:#x} != 0x0a15f908)"
    dir_size, count, start, version = struct.unpack_from("<4I", data, 52)
    if version != 1 or count == 0 or count > 256:
        return False, f"不支持的 ACF 版本/条目数 (ver={version}, count={count})"
    if dir_size != count * 64 or start > nlen or dir_size > nlen - start:
        return False, "ACF 目录表越界"

    seen = [False, False]
    for i in range(count):
        ent = data[start + i * 64 : start + (i + 1) * 64]
        channel = struct.unpack_from("<H", ent, 20)[0]
        prof_mode = struct.unpack_from("<H", ent, 26)[0]
        kind, length, offset = struct.unpack_from("<3I", ent, 28)
        if kind != 4 or prof_mode != 0:
            continue
        if channel >= 2 or seen[channel]:
            return False, f"AW88461 通道索引异常 (channel={channel})"
        if ent[4:12] != b"aw88461\x00":
            chip = ent[4:12].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            return False, f"非联想 TB322FC AW88461 芯片配置 (chip={chip!r})"
        if length < 68 or offset > nlen or length > nlen - offset:
            return False, f"通道 {channel} 数据段越界"
        sec = data[offset : offset + length]
        if struct.unpack_from("<I", ent, 40)[0] != _crc8_maxim(sec):
            return False, f"通道 {channel} CRC-8/MAXIM 校验失败"
        if struct.unpack_from("<I", sec, 0)[0] != (sum(sec[4:]) & 0xFFFFFFFF):
            return False, f"通道 {channel} 字节和校验失败"
        n_regs = struct.unpack_from("<I", sec, 60)[0]
        if n_regs != 75 or 64 + 4 * n_regs != length:
            return False, f"通道 {channel} 寄存器条目数异常 ({n_regs} != 75)"
        regs_raw = sec[64:]
        sent_r, sent_v = struct.unpack_from("<2H", regs_raw, 4 * 74)
        if sent_r != 0x00FF or sent_v != 0:
            return False, f"通道 {channel} 缺少末尾哨兵 (0xff, 0)"
        saw_sysctrl = saw_sysctrl2 = False
        sysctrl = sysctrl2 = 0
        for k in range(74):
            r, v = struct.unpack_from("<2H", regs_raw, 4 * k)
            if not (0x03 <= r <= 0x6D):
                return False, f"通道 {channel} 寄存器 {r:#x} 超出安全范围 0x03..0x6d"
            if r == 0x04:
                sysctrl, saw_sysctrl = v, True
            elif r == 0x05:
                sysctrl2, saw_sysctrl2 = v, True
        if not saw_sysctrl or sysctrl != 0xF240 or not saw_sysctrl2 or sysctrl2 != 11:
            return False, f"通道 {channel} 安全寄存器不匹配 (SYSCTRL={sysctrl:#x}, SYSCTRL2={sysctrl2})"
        seen[channel] = True
    if not (seen[0] and seen[1]):
        return False, "缺少双声道 AW88461 (ch0/ch1) Music 配置"
    return True, f"联想 TB322FC 双声道 AW88461 ACF 结构校验通过 ({nlen:,} B)"


def _verify_unlisted_lenovo_pil_file(path: Path, fname: str) -> tuple[bool, str]:
    """Validate an unlisted ZUXOS TB322FC Qualcomm PIL ELF via 32-bit LE ELF + Elden CA1 cert chain (v0.17.0+ 3-tier auth)."""
    data = path.read_bytes()
    size = len(data)
    if fname == "gen80000_zap.mbn":
        lo, hi = 4096, 65536
    elif fname == "vpu35_4v.mbn":
        lo, hi = 1048576, 4194304
    else:
        return False, "非高通 PIL .mbn 固件"
    if not (lo <= size <= hi):
        return False, f"文件大小 {size} B 超出联想 PIL 合理范围 {lo}..{hi} B"
    if size < 16 or data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        return False, "缺少 32 位小端 ELF 头部"
    if fname == "vpu35_4v.mbn" and size >= 4096:
        if hashlib.sha256(data[:4096]).hexdigest() == OPLUS_VPU35_HEAD4K_SHA256:
            return False, "命中禁止的一加(erhai) vpu35_4v.mbn 头部"
    if b"Elden Attestation CA1" not in data or b"Elden Root CA1" not in data:
        return False, "缺少联想 Elden Attestation CA1 / Elden Root CA1 证书链"
    return True, f"联想 TB322FC 原厂证书链已核验 ({size:,} B)"


def resolve_tb322fc_firmware(
    fw_dir: Path,
    upstream_repo: Path,
    downloads_dir: Path,
    elden_cfg: dict,
    *,
    upstream_adreno_source: str | Path = DEFAULT_UPSTREAM_ADRENO_RAW,
) -> tuple[dict[str, Path], list[str]]:
    """Resolve & verify TB322FC firmware for on-device assembly without false-blocking valid ZUXOS batches.

    - Unconditionally rejects banned OnePlus (erhai) firmware hashes.
    - Matches v0.17.0+ 3-tier Lenovo PIL auth for ZAP / VPU35: accepts registered ZUXOS hashes AND any
      unlisted Lenovo TB322FC PIL ELF carrying a valid 32-bit LE ELF + Elden Attestation CA1 / Elden Root CA1
      certificate chain (QTEE PAS verifies the hardware signature at boot).
    - Accepts any non-banned TB322FC ZUXOS version for touch & WCN7851 Wi-Fi 6 files (recording warnings).
    - Auto-fetches upstream-pinned Adreno SQE/AQE microcode (111 KB + 25 KB) with exact SHA-256 verification
      if absent locally (keeps zero proprietary firmware inside elden-installer.img).
    """
    fw_cfg = elden_cfg["firmware"]
    banned = {
        fw_cfg.get("oplus_zap_sha256_banned", ""),
        fw_cfg.get("oplus_amss_sha256_banned", ""),
        fw_cfg.get("oplus_vpu35_sha256_banned", ""),
        fw_cfg.get("oplus_touch_fw_sha256_banned", ""),
        fw_cfg.get("oplus_aw88261_acf_sha256_banned", ""),
    } - {""}
    oplus_amss_bytes = int(fw_cfg.get("oplus_amss_bytes_banned", 6840384))

    index: dict[str, list[Path]] = {}
    if fw_dir.is_dir():
        for p in sorted(fw_dir.rglob("*")):
            if p.is_file():
                index.setdefault(p.name, []).append(p)

    verified: dict[str, Path] = {}
    warnings: list[str] = []
    errors: list[str] = []

    # 1. Kernel-driver firmware (ZAP & VPU35 use v0.17.0 3-tier Lenovo PIL auth; AW88461 ACF uses pin)
    for sha_key, alt_key, fname, proj_rel, size_key in KERNEL_PINNED_FW:
        want_hashes = [fw_cfg[sha_key]]
        if alt_key:
            for extra in fw_cfg.get(alt_key, ()):
                if extra and extra not in want_hashes:
                    want_hashes.append(extra)
        want_sz = int(fw_cfg[size_key]) if size_key and size_key in fw_cfg else None
        cands = index.get(fname, [])
        if not cands:
            errors.append(f"缺少本机原厂固件 {fname} (目录 {fw_dir})")
            continue
        matched = None
        last_sha = ""
        last_sz = 0
        last_pil_reason = ""
        for cand in cands:
            got = ti.sha256_file(cand)
            last_sha = got
            last_sz = cand.stat().st_size
            if got in banned:
                errors.append(f"检测到禁止的一加(erhai)固件 {fname} ({got[:12]}...)，已硬拦截")
                matched = None
                break
            if got in want_hashes and (want_sz is None or last_sz == want_sz):
                matched = cand
                break
            if fname in ("gen80000_zap.mbn", "vpu35_4v.mbn"):
                pil_ok, pil_msg = _verify_unlisted_lenovo_pil_file(cand, fname)
                if pil_ok:
                    warnings.append(f"{fname} 为未登记的新版 ZUXOS 批次 ({got[:12]}...)，{pil_msg}，已自动放行")
                    matched = cand
                    break
                last_pil_reason = pil_msg
            elif fname == "aw882xx_acf.bin":
                acf_ok, acf_msg = _verify_unlisted_aw88461_acf_file(cand)
                if acf_ok:
                    warnings.append(f"{fname} 为未登记的 TB322FC 批次 ({got[:12]}...)，{acf_msg}，已自动放行")
                    matched = cand
                    break
                last_pil_reason = acf_msg
        if matched is None and not any(fname in e for e in errors):
            detail = f"（{last_pil_reason}）" if last_pil_reason else ""
            errors.append(
                f"本机 {fname} (sha256={last_sha[:16]}..., {last_sz} B) 未通过预构建内核驱动白名单或联想证书链核验{detail}"
                "（请确认是从本机 TB322FC 原厂分区提取的完整文件，或提 Issue 协助核对）"
            )
        elif matched is not None:
            verified[proj_rel] = matched

    # 2. Non-kernel-pinned TB322FC touch + WCN7851 Wi-Fi 6 files (ban-checked + min-size checked)
    for sha_key, fname, proj_rel, min_bytes in FLEXIBLE_TB322FC_FW:
        cands = index.get(fname, [])
        if not cands:
            errors.append(f"缺少本机原厂固件 {fname} (目录 {fw_dir})")
            continue
        cand = cands[0]
        got = ti.sha256_file(cand)
        if got in banned or (fname == "amss20.bin" and cand.stat().st_size == oplus_amss_bytes):
            errors.append(f"检测到禁止的一加(erhai)固件 {fname} ({got[:12]}...)，已硬拦截")
            continue
        if cand.stat().st_size < min_bytes:
            errors.append(f"本机固件 {fname} 长度异常 ({cand.stat().st_size} B < {min_bytes} B)")
            continue
        want = fw_cfg.get(sha_key)
        alt_touches = list(fw_cfg.get("touch_fw_alt_sha256", ())) if fname == "novatek_ts_csot_3k_fw.bin" else []
        if fname == "novatek_ts_csot_3k_fw.bin" and got != want and got not in alt_touches:
            # Pitfall #76: validate NT36536 header structure on unlisted ZUXOS touch firmware
            tdata = cand.read_bytes()
            tsize = len(tdata)
            valid_hdr = (
                0x250 <= tsize <= 512 * 1024
                and tdata[0:0x20] == tdata[0x100:0x120]
            )
            if valid_hdr:
                p0_off, p0_addr, p0_szm1, p1_off, p1_addr, p1_szm1, p0_crc, p1_crc = struct.unpack_from("<8I", tdata, 0)
                p0_sz, p1_sz = p0_szm1 + 1, p1_szm1 + 1
                valid_hdr = (
                    p0_addr == 0 and p0_off == 0x250 and p0_sz >= 0x1000 and p0_crc != 0
                    and p1_addr == 0x100000 and p1_sz >= 0x1000 and p1_crc != 0
                    and p1_off >= p0_off + p0_sz and p1_off + p1_sz <= tsize
                )
            if not valid_hdr:
                errors.append(
                    f"本机触控固件 {fname} ({got[:12]}..., {tsize} B) 未通过 NT36536 动态头部结构校验 (Pitfall #76)"
                )
                continue
            warnings.append(f"{fname} 为未登记的新版 ZUXOS 触控固件 ({got[:12]}...)，已通过 NT36536 头部校验并放行")
        elif want and got != want and got not in alt_touches:
            warnings.append(f"{fname} 为其他 ZUXOS 版本 ({got[:12]}... != .096 {want[:12]}...)，非黑名单已放行")
        verified[proj_rel] = cand

    # 3. Adreno 830 microcode (GMU matches Lenovo stock; SQE/AQE fetched from upstream public repo if absent)
    ucode_cache = downloads_dir / "adreno-ucode"
    src_base = str(upstream_adreno_source).rstrip("/")
    is_http = src_base.startswith(("http://", "https://"))
    for sha_key, fname, proj_rel in ADRENO_MICROCODE_SPECS:
        want = fw_cfg[sha_key]
        cands = list(index.get(fname, []))
        up_cand = upstream_repo / "firmware/vendor/erhai/Adreno830" / fname
        if up_cand.is_file():
            cands.append(up_cand)
        cached_cand = ucode_cache / fname
        if cached_cand.is_file():
            cands.append(cached_cand)
        matched = next((c for c in cands if ti.sha256_file(c) == want), None)
        if matched is None and fname in ("gen80000_gmu.bin", "gen80000_sqe.fw", "gen80000_aqe.fw"):
            src = f"{src_base}/{fname}" if is_http else str(Path(src_base) / fname)
            try:
                matched = ti.download_file_verified(src, cached_cand, want)
            except Exception as exc:
                errors.append(
                    f"无法获取驱动所需 Adreno 微码 {fname} (pin={want[:12]}...): {exc}"
                )
                continue
        if matched is None:
            errors.append(f"缺少匹配驱动校验的 Adreno 微码 {fname} (期望 {want[:12]}...)")
        else:
            verified[proj_rel] = matched

    if errors:
        raise ValueError("TB322FC 固件校验未通过:\n  - " + "\n  - ".join(errors))
    return verified, warnings


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Cannot load module {name} from {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _format_toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def render_user_recipe_toml(region: str, account: dict | None, *, clean_setup: bool = False) -> str:
    """Render a deterministic recipe.toml for build_elden_recipe_files() / upstream desktop.py."""
    if clean_setup:
        return "[settings]\nskip_setup = false\n"
    user = (account or {}).get("user") or "erhai"
    password = (account or {}).get("password") or "yzddmr6"
    lines = [
        "[settings]",
        f"user = {_format_toml_str(user)}",
        f"password = {_format_toml_str(password)}",
        f"region = {_format_toml_str(region or 'zh_CN')}",
        "auto_login = true",
        "accessibility_keyboard = true",
        "skip_setup = true",
    ]
    return "\n".join(lines) + "\n"


def userdata_gib_for_layout(layout_id: str, disk_gb: int) -> int:
    """Translate UI layout choice ('macos', 'android-macos', or 'android-linux-macos') into LUN0 userdata_gib (>= 1 GiB)."""
    if layout_id == "macos":
        # Maximize macOS APFS space while keeping >= 1 GiB Android userdata (macos_esp >= LBA 6,000,000)
        return 1
    usable = max(120, int(disk_gb) - 26)
    if layout_id == "android-linux-macos":
        # Reserve balanced Android + Linux + macOS split across 256 GB / 512 GB / 1 TB SKUs
        if disk_gb <= 256:
            return 64
        if disk_gb >= 900:
            return 256
        return 128
    # Balanced Android + macOS split: 64 GiB macOS on 256 GB, 128 GiB on 512 GB, 256 GiB on 1 TB SKU
    if disk_gb <= 256:
        mac_gib = 64
    elif disk_gb >= 900:
        mac_gib = 256
    else:
        mac_gib = 128
    return max(32, usable - mac_gib - 2)


def systems_for_layout(layout_id: str) -> tuple[str, ...]:
    """Return canonical multi-OS system list for an on-device installer layout."""
    if layout_id == "macos":
        return ("macos",)
    if layout_id == "android-linux-macos":
        return ("macos", "linux", "android")
    return ("macos", "android")


def _touch_installer_active(active_path: Path) -> None:
    """Refresh /run/installer-active with monotonic uptime seconds for /init SESSION_SECONDS guard."""
    if not active_path.parent.is_dir():
        return
    try:
        uptime_p = Path("/proc/uptime")
        if uptime_p.is_file():
            secs = uptime_p.read_text(encoding="ascii").split()[0].split(".")[0]
        else:
            secs = str(int(time.monotonic()))
        active_path.write_text(f"{secs}\n", encoding="ascii")
    except OSError:
        pass


@contextmanager
def installer_session_hold(
    hold_path: Path = DEFAULT_INSTALLER_HOLD,
    active_path: Path = DEFAULT_INSTALLER_ACTIVE,
    *,
    heartbeat_interval_s: float = 30.0,
):
    """Keep /run/elden-installer-busy and refresh /run/installer-active during active installs.

    Prevents /init's SESSION_SECONDS (default 1800 s) idle timeout watchdog from issuing a mid-flash
    `sync; reboot -f` while downloading/decrypting the ~15 GiB Apple OS payload over slow Wi-Fi (Pitfall #78).
    """
    created_hold = False
    if hold_path.parent.is_dir() and not hold_path.exists():
        try:
            hold_path.write_text(f"{os.getpid()}\n", encoding="ascii")
            created_hold = True
        except OSError:
            created_hold = False
    _touch_installer_active(active_path)

    stop_ev = threading.Event()

    def _heartbeat() -> None:
        while not stop_ev.wait(max(0.05, heartbeat_interval_s)):
            _touch_installer_active(active_path)

    hb = threading.Thread(target=_heartbeat, daemon=True)
    hb.start()
    try:
        yield hold_path
    finally:
        stop_ev.set()
        hb.join(timeout=2.0)
        _touch_installer_active(active_path)
        if created_hold:
            try:
                hold_path.unlink(missing_ok=True)
            except OSError:
                pass


@dataclass
class EngineConfig:
    mode: str = "update"  # "update" | "reinstall-macos" | "install"
    layout: str = "android-macos"
    android_gib: int | None = None
    linux_gib: int | None = None
    region: str = "zh_CN"
    account: dict | None = None
    release_source: str = ""
    linux_release_source: str = ""
    linux_archive: Path | None = None
    apple_mirror: Path | None = None
    upstream_adreno_source: str | Path = DEFAULT_UPSTREAM_ADRENO_RAW
    profile: str = DEFAULT_PROFILE
    dry_run: bool = False
    slot: str | None = None      # None -> auto-detect from abl-cmdline ('a' or 'b')
    unlocked: bool | None = None  # None -> auto-detect from abl-cmdline

    # Hardware / runtime paths (all overridable for synthetic E2E tests!)
    lun0_dev: Path = Path("/dev/sda")
    boot_a_dev: Path | None = None  # None -> /dev/disk/by-partlabel/boot_{slot}
    userdata_dev: Path = Path("/dev/disk/by-partlabel/userdata")
    esp_dev: Path = Path("/dev/disk/by-partlabel/macos_esp")
    nvram_dev: Path = Path("/dev/disk/by-partlabel/macos_nvram")
    macos_dev: Path = Path("/dev/disk/by-partlabel/macos")
    linux_dev: Path = Path("/dev/disk/by-partlabel/linux_rootfs")
    partlabel_dir: Path = Path("/dev/disk/by-partlabel")
    cmdline_path: Path = DEFAULT_ABL_CMDLINE
    power_sysfs: Path = Path("/sys/class/power_supply")
    fw_dir: Path = Path("/run/elden-fw")
    linux_fw_dir: Path = Path("/lib/firmware")
    fw_report: Path = Path("/run/erhai/fw-extract.json")
    prebuilt_sums: Path = Path("/opt/erhai/prebuilt.sha256")
    aosp_testkey: Path = DEFAULT_AOSP_TESTKEY
    elden_repo: Path = REPO_ROOT
    upstream_repo: Path = Path("/opt/erhai/src")
    programs_dir: Path = Path("/opt/erhai/bin")
    apfs_ko: Path = Path("/lib/modules/apfs.ko")
    work_root: Path = Path("/run/elden-install-work")
    installer_hold_path: Path = DEFAULT_INSTALLER_HOLD
    installer_active_path: Path = DEFAULT_INSTALLER_ACTIVE

    def resolved_slot(self) -> str:
        if self.slot in ("a", "b"):
            return self.slot
        return detect_active_slot(self.cmdline_path, partlabel_dir=self.partlabel_dir)

    def resolved_unlocked(self) -> bool:
        if self.unlocked is not None:
            return self.unlocked
        return detect_bootloader_unlocked(self.cmdline_path, boot_dev=self.resolved_boot_dev())

    def resolved_boot_dev(self) -> Path:
        if self.boot_a_dev is not None:
            return self.boot_a_dev
        return self.partlabel_dir / f"boot_{self.resolved_slot()}"


class DeviceOps:
    """Isolates Linux mount/format/blockdev/assembly primitives so tests can inject synthetic backends."""

    def __init__(self, cfg: EngineConfig):
        self.cfg = cfg

    def check_assembly(self) -> None:
        """Resolve the packaged assembly dependencies before any partition changes."""
        upstream = self.cfg.upstream_repo
        release = json.loads((upstream.parent / "release.json").read_text())
        os.environ["ERHAI_BOARD"] = "elden"
        os.environ["BOARD_DIR"] = str(upstream / "boards/elden")
        os.environ["PROJECT_REVISION"] = release["revision"]
        for folder in (upstream / "image", upstream / "tools/build-support"):
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))

        import tablet

        if self.cfg.mode != "update" and (
            not callable(getattr(tablet, "clear_store_header", None))
            or not callable(getattr(tablet.system_disk, "write_metadata", None))
        ):
            raise RuntimeError("Rebuild the installer with the Elden system disk metadata patches.")

        identity = runpy.run_path(str(upstream / "tools/project_identity.py"))
        with tempfile.TemporaryDirectory() as tmp:
            identity["stage"](Path(tmp) / "identity")
        self.version = identity["version"]()
        record = self.version_record([], 0, b"")
        if record["macos"] != release["macos"]:
            raise ValueError(f"Installer expects {release['macos']}, got {record['macos']}")
        pins = tomllib.loads((upstream / "pins/kernel-build.lock.toml").read_text())
        tablet.apple_members(pins["desktop_collection"]["build"])

    def version_record(self, roots: list, disk_bytes: int, project: bytes) -> dict:
        import macos_release

        return macos_release.version_record(self.version, roots, disk_bytes, project)

    def set_lun0_ro(self, readonly: bool) -> None:
        if not self.cfg.lun0_dev.is_block_device():
            return
        flag = "--setro" if readonly else "--setrw"
        subprocess.run(["blockdev", flag, str(self.cfg.lun0_dev)], check=False)
        if not readonly:
            # Unlock ONLY carved target partitions (never sda1..sda15) so reinstall/update can write ESP/NVRAM/macOS
            for part in (self.cfg.esp_dev, self.cfg.nvram_dev, self.cfg.macos_dev, self.cfg.linux_dev):
                if part.is_block_device():
                    subprocess.run(["blockdev", "--setrw", str(part)], check=False)

    def refresh_partlabels(self) -> None:
        if not self.cfg.lun0_dev.is_block_device():
            return
        subprocess.run(["blockdev", "--rereadpt", str(self.cfg.lun0_dev)], check=False)
        for entry in sorted(Path("/sys/class/block").glob("*/uevent")):
            txt = entry.read_text(errors="ignore")
            pname = ""
            dname = ""
            for line in txt.splitlines():
                if line.startswith("PARTNAME="):
                    pname = line.split("=", 1)[1].strip()
                elif line.startswith("DEVNAME="):
                    dname = line.split("=", 1)[1].strip()
            if pname and dname:
                link = self.cfg.partlabel_dir / pname
                link.parent.mkdir(parents=True, exist_ok=True)
                if link.is_symlink() or link.exists():
                    link.unlink()
                link.symlink_to(f"/dev/{dname}")

    def format_esp_fat32(self) -> None:
        if self.cfg.lun0_dev.is_block_device():
            subprocess.run(["blockdev", "--setrw", str(self.cfg.lun0_dev)], check=False)
        if self.cfg.esp_dev.is_block_device():
            subprocess.run(["blockdev", "--setrw", str(self.cfg.esp_dev)], check=False)
        subprocess.run(["mkfs.fat", "-F", "32", "-n", "MACOS_ESP", str(self.cfg.esp_dev)], check=True)

    def zero_nvram(self) -> None:
        # Clear 8 MiB macos_nvram so stale boot-guard counters never trigger false rollback
        size = 8 * 1024 * 1024
        if self.cfg.nvram_dev.is_block_device():
            if self.cfg.lun0_dev.is_block_device():
                subprocess.run(["blockdev", "--setrw", str(self.cfg.lun0_dev)], check=False)
            subprocess.run(["blockdev", "--setrw", str(self.cfg.nvram_dev)], check=False)
            size = min(size, int(subprocess.check_output(["blockdev", "--getsize64", str(self.cfg.nvram_dev)], text=True).strip()))
        elif self.cfg.nvram_dev.is_file():
            size = min(size, self.cfg.nvram_dev.stat().st_size)
        with self.cfg.nvram_dev.open("r+b") as f:
            rem = size
            zeros = b"\x00" * (1 << 20)
            while rem > 0:
                n = min(rem, len(zeros))
                f.write(zeros[:n])
                rem -= n
            f.flush()
            os.fsync(f.fileno())

    def wipe_userdata_header(self, wipe_bytes: int = 16 * 1024 * 1024) -> bool:
        """Zero the first 16 MiB of shrunk userdata (sda16, outside protected sda1..sda15).

        Clears stale oversized F2FS/ext4 superblocks so Android's native Recovery prompts for a clean
        F2FS + FBE metadata rebuild on first boot, preventing out-of-bounds F2FS corruption without
        ever touching protected sda1..sda15 (including misc/metadata).
        """
        dev = self.cfg.userdata_dev
        if not (dev.is_block_device() or dev.is_file()):
            return False
        if dev.is_block_device():
            if self.cfg.lun0_dev.is_block_device():
                subprocess.run(["blockdev", "--setrw", str(self.cfg.lun0_dev)], check=False)
            subprocess.run(["blockdev", "--setrw", str(dev)], check=False)
            size = min(wipe_bytes, int(subprocess.check_output(["blockdev", "--getsize64", str(dev)], text=True).strip()))
        else:
            size = min(wipe_bytes, dev.stat().st_size)
        if size <= 0:
            return False
        with dev.open("r+b") as f:
            rem = size
            zeros = b"\x00" * (1 << 20)
            while rem > 0:
                n = min(rem, len(zeros))
                f.write(zeros[:n])
                rem -= n
            f.flush()
            os.fsync(f.fileno())
        return True

    @contextmanager
    def mount_esp(self, *, writable: bool = False):
        mp = self.cfg.work_root / ("mnt-esp-rw" if writable else "mnt-esp-ro")
        mp.mkdir(parents=True, exist_ok=True)
        if writable:
            if self.cfg.lun0_dev.is_block_device():
                subprocess.run(["blockdev", "--setrw", str(self.cfg.lun0_dev)], check=False)
            if self.cfg.esp_dev.is_block_device():
                subprocess.run(["blockdev", "--setrw", str(self.cfg.esp_dev)], check=False)
        opts = "rw" if writable else "ro"
        subprocess.run(["mount", "-t", "vfat", "-o", opts, str(self.cfg.esp_dev), str(mp)], check=True)
        try:
            yield mp
        finally:
            subprocess.run(["umount", str(mp)], check=False)

    def install_linux(self, *, progress_cb=None) -> dict:
        """Install zero-FW Mainline Linux onto linux_rootfs + inject tablet's own RO-extracted firmware."""
        if self.cfg.dry_run:
            return {"ok": True, "dry_run": True, "partlabel": "linux_rootfs"}
        scripts_dir = str(self.cfg.elden_repo / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from multiboot.linux_packager import install_linux_to_block_device  # noqa: E402

        src = self.cfg.linux_release_source or self.cfg.release_source
        return install_linux_to_block_device(
            linux_dev=self.cfg.linux_dev,
            archive_path=self.cfg.linux_archive,
            release_source=src,
            partlabel="linux_rootfs",
            work_dir=self.cfg.work_root / "linux-install",
            fw_dir=self.cfg.fw_dir,
            linux_fw_src=self.cfg.linux_fw_dir if self.cfg.linux_fw_dir.is_dir() else None,
            config_path=self.cfg.elden_repo / "config/elden_config.toml",
            progress_cb=progress_cb,
        )

    def build_project_and_system(
        self,
        *,
        mode: str,
        hydrated_out: Path,
        verified_fw: dict[str, Path],
        recipe_toml: Path,
        downloads_dir: Path,
        work_dir: Path,
        esp_scan_dir: Path | None,
        progress_cb,
    ) -> dict:
        """Execute Linux arm64 APFS + Mach-O inventory + KC + BOOT.BIN + GKI v4 raw boot assembly."""
        def _emit(pct: int, eta_s: int, stage_pct: int = -1, detail: str = "") -> None:
            if progress_cb is not None:
                try:
                    progress_cb(3, pct, eta_s, stage_pct, detail)
                except TypeError:
                    progress_cb(3, pct, eta_s)

        def _make_rate_cb(label: str, pct_lo: int, pct_hi: int, total_hint: int):
            t0 = time.monotonic()
            last_t = [0.0]

            def _cb(_step: str, done_b: int, total_b: int) -> None:
                tot = total_b if total_b > 0 else total_hint
                now = time.monotonic()
                frac = min(1.0, done_b / float(tot)) if tot > 0 else 0.0
                if done_b < tot and (now - last_t[0]) < 0.35:
                    return
                last_t[0] = now
                elapsed = max(0.05, now - t0)
                mb_s = (done_b / 1_000_000.0) / elapsed
                rem_s = int(max(1.0, (tot - done_b) / max(1.0, done_b / elapsed))) if done_b > 0 and tot > done_b else 15
                ov = pct_lo + int(frac * (pct_hi - pct_lo))
                st_pct = int(frac * 100)
                detail = f"{label} · {done_b / (1 << 20):,.0f} / {tot / (1 << 20):,.0f} MiB · {mb_s:.1f} MB/s"
                _emit(ov, rem_s, st_pct, detail)

            return _cb

        # Clean stale assembly artifacts from any prior failed attempt in the same RAM session:
        # upstream build_volumes.empty() ('xb'), build_volumes.overlay() ('x'), and packed_ramdisk.pack() ('xb')
        # open outputs exclusively and fail with [Errno 17] File exists if proj-build/ or asm-work/ is reused.
        stale_scratch_mnt = work_dir / "ufs-scratch"
        if stale_scratch_mnt.exists() and os.path.ismount(stale_scratch_mnt):
            subprocess.run(["umount", "-l", str(stale_scratch_mnt)], check=False)
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)

        upstream = self.cfg.upstream_repo
        elden_repo = self.cfg.elden_repo
        cfg_toml = tomllib.loads((elden_repo / "config/elden_config.toml").read_text(encoding="utf-8"))
        asm_mod = _load_mod("elden_assemble_macos", elden_repo / "scripts/elden-assemble-macos.py")
        boot_args, mods, allow_aw, hidpi_portrait = asm_mod.compute_boot_args(cfg_toml, self.cfg.profile, False)

        # check_assembly initialized this installer process with the embedded board and revision.
        import apfs_vm  # type: ignore
        import build_volumes  # type: ignore
        import packed_ramdisk  # type: ignore
        import system_disk  # type: ignore
        import tablet as up_tablet  # type: ignore
        import trust_gate  # type: ignore

        settings, recipe_files, project_mounts = asm_mod.build_elden_recipe_files(
            upstream=upstream,
            hydrated_out=hydrated_out,
            verified_fw=verified_fw,
            work=work_dir / "recipe-work",
            hidpi_portrait=hidpi_portrait,
            user_recipe=recipe_toml,
        )
        # Materialize recipe TOML compatible with upstream build_volumes.project() / build_volumes.system()
        profile_dict = {
            "base": work_dir,
            "settings": settings,
            "file": recipe_files,
            "project_mounts": project_mounts,
        }
        tools = apfs_vm.Local(work_dir / "apfs-tools-work", str(self.cfg.apfs_ko), str(self.cfg.programs_dir))
        scanner = self.cfg.programs_dir / "macho-inventory"
        mirror_str = str(self.cfg.apple_mirror) if self.cfg.apple_mirror else None

        # Fetch pinned Apple 27.3 (26C62) members
        if mirror_str is None and time.time() < ti.MIN_VALID_CLOCK_EPOCH:
            ti.sync_system_clock(force=True)
        kbuild_pin = tomllib.loads((upstream / "pins/kernel-build.lock.toml").read_text(encoding="utf-8"))
        build_ver = kbuild_pin["desktop_collection"]["build"]
        ipsw_src, members = up_tablet.apple_members(build_ver)
        kc_member = members["KernelCache"]
        kc_archive = up_tablet.download_member(
            ipsw_src,
            kc_member,
            downloads_dir,
            up_tablet.Progress(_make_rate_cb("下载苹果内核缓存", 52, 55, kc_member["compressed"]), "download", kc_member["compressed"]),
            mirror_str,
        )
        _emit(55, 180, 100, "内核缓存就绪，正在构建驱动包 project.img…")

        # Build containerless APFS project.img + DBRDISK1 scratch-project.img
        proj_tmp = work_dir / "proj-build"
        if proj_tmp.exists():
            shutil.rmtree(proj_tmp)
        proj_tmp.mkdir(parents=True, exist_ok=True)
        proj_img = proj_tmp / "project.img"
        scratch_proj = work_dir / "scratch-project.img"
        scratch_proj.unlink(missing_ok=True)
        try:
            build_volumes.empty(proj_img, max(256, build_volumes.project_size_mib(profile_dict)) << 20)
            apfs_vm.run([tools.mkapfs(), "-L", "Project", "-u", build_volumes.UUID["Project"], proj_img])
            build_volumes.project(tools, proj_img, proj_tmp, profile_dict)
            packed_ramdisk.pack(proj_img, scratch_proj)
        finally:
            # Release the ~256+ MiB uncompressed project.img from RAM tmpfs immediately
            shutil.rmtree(proj_tmp, ignore_errors=True)
        _emit(68, 120)

        anchor = work_dir / "disk.json"
        seed = work_dir / "scratch-disk.img"
        apple_tc_path = work_dir / "apple.trustcache"
        scan_outputs: dict[str, Path] = {}

        if mode == "update":
            if esp_scan_dir is None or not (esp_scan_dir / "disk.json").is_file():
                raise RuntimeError("Existing macos_esp is missing EFI/DARWIN/scan/disk.json; use Reinstall macOS instead.")
            for name in ("disk.json", "root-inventory.json", "apple.trustcache"):
                src = esp_scan_dir / name
                if not src.is_file():
                    raise RuntimeError(f"Existing macos_esp missing {SCAN_REL / name}")
                shutil.copyfile(src, work_dir / name)
            layout_record = json.loads(anchor.read_text(encoding="utf-8"))
            installed_ver_path = esp_scan_dir.parent / "VERSION"
            if installed_ver_path.is_file():
                disk_bytes = json.loads(installed_ver_path.read_text(encoding="utf-8"))["disk_bytes"]
            else:
                disk_bytes = scan_disk_bytes(layout_record)
            set_scan_disk_size(layout_record, disk_bytes)
            anchor.write_text(json.dumps(layout_record, indent=2) + "\n", encoding="utf-8")
            up_tablet.bind(work_dir / "root-inventory.json", anchor)
            system_disk.empty_seed(seed, disk_bytes)
            inventory = trust_gate.scan(
                anchor,
                seed,
                work_dir,
                scanner,
                root_inventory=work_dir / "root-inventory.json",
                project_image=scratch_proj,
                tools=tools,
            )
            scan_outputs = {
                "disk.json": anchor,
                "root-inventory.json": work_dir / "root-inventory.json",
                "apple.trustcache": apple_tc_path,
                "recipe.toml": recipe_toml,
            }
        else:
            # Full install / reinstall-macos: use a temporary ext4 scratch filesystem on the tail of
            # the `macos` (sda19) partition (matching upstream tablet.py::assemble()) so 23+ GiB of
            # Apple OS + Cryptexes NEVER exhaust 12 GB / 16 GB RAM tmpfs!
            partition = self.cfg.macos_dev
            partition_bytes = system_disk.size_of(partition)
            pages = system_disk.store_pages(partition_bytes)
            logical = pages * up_tablet.PAGE
            first = 1 + system_disk.bitmap_blocks(pages)
            workspace = min(up_tablet.WORKSPACE, logical) // up_tablet.PAGE
            _, main_geom = system_disk.geometry(logical)
            grown = (workspace * up_tablet.PAGE - main_geom[0]) // up_tablet.CHUNK * up_tablet.CHUNK
            tail = partition_bytes - (first + workspace) * up_tablet.PAGE
            if tail < up_tablet.SCRATCH:
                raise RuntimeError(
                    f"macos 分区容量不足 ({partition_bytes // (1 << 30)} GiB)，尾部仅剩 {tail // (1 << 30)} GiB 临时空间"
                )
            if partition.is_block_device():
                subprocess.run(["blockdev", "--setrw", str(partition)], check=True)
            up_tablet.clear_store_header(partition)
            up_tablet.zero(partition, first * up_tablet.PAGE, workspace * up_tablet.PAGE)
            disk_loop = up_tablet.loop(partition, first * up_tablet.PAGE, logical)
            scratch_loop = up_tablet.loop(partition, (first + workspace) * up_tablet.PAGE, tail)
            scratch_mnt = work_dir / "ufs-scratch"
            scratch_mnt.mkdir(parents=True, exist_ok=True)
            scratch_mounted = False
            try:
                up_tablet.mount_scratch(
                    scratch_loop,
                    scratch_mnt,
                    dict(offset=(first + workspace) * up_tablet.PAGE, bytes=tail, macos=build_ver),
                )
                scratch_mounted = True
                ufs_cache = scratch_mnt / "apple"
                ufs_work = scratch_mnt / "work"
                ufs_cache.mkdir(parents=True, exist_ok=True)
                # Always start ufs_work fresh on reused scratch ext4 (build_volumes.original_settings/overlay use 'xb'/'x')
                if ufs_work.exists():
                    shutil.rmtree(ufs_work)
                ufs_work.mkdir(parents=True, exist_ok=True)
                ufs_tools = apfs_vm.Local(ufs_work, str(self.cfg.apfs_ko), str(self.cfg.programs_dir))

                apple_tc_comps = ("StaticTrustCache", "Cryptex1,SystemTrustCache", "Cryptex1,AppTrustCache")
                for comp in apple_tc_comps:
                    up_tablet.download_member(
                        ipsw_src, members[comp], ufs_cache,
                        up_tablet.Progress(None, "download", members[comp]["compressed"]), mirror_str,
                    )
                apple_bundle = runpy.run_path(str(upstream / "image/apple_trust.py"))["apple_bundle"](
                    ufs_cache, [members[c] for c in apple_tc_comps]
                )
                apple_tc_path.write_bytes(apple_bundle)

                # Stream-decrypt encrypted Apple OS/Cryptex (.aea) and pass plain .dmg (e.g. Cryptex1,AppOS) directly
                images: dict[str, Path] = {}
                comp_meta = {
                    "OS": ("下载 macOS 主镜像", "解密写入 macOS 系统盘", 56, 66, 66, 72),
                    "Cryptex1,SystemOS": ("下载系统 Cryptex 镜像", "解密系统 Cryptex", 72, 75, 75, 77),
                    "Cryptex1,AppOS": ("下载应用 Cryptex 镜像", "校验应用 Cryptex", 77, 78, 78, 79),
                }
                for comp in ("OS", "Cryptex1,SystemOS", "Cryptex1,AppOS"):
                    m = members[comp]
                    dl_lbl, dec_lbl, dl_lo, dl_hi, dec_lo, dec_hi = comp_meta[comp]
                    plain = ufs_cache / m["plain"] if comp != "OS" and m.get("plain") else None
                    if plain is not None and up_tablet._have(plain, m["plain_bytes"], m["plain_sha256"]):
                        images[comp] = plain
                        _emit(dec_hi, 80, 100, f"{dl_lbl}已命中本地缓存")
                        continue
                    arc = up_tablet.download_member(
                        ipsw_src, m, ufs_cache,
                        up_tablet.Progress(_make_rate_cb(dl_lbl, dl_lo, dl_hi, m["compressed"]), "download", m["compressed"]),
                        mirror_str,
                    )
                    # Plain unencrypted .dmg member (e.g. Cryptex1,AppOS has no `plain` AEA key) — use directly!
                    if comp != "OS" and plain is None:
                        images[comp] = arc
                        _emit(dec_hi, 75, 100, f"{dl_lbl}校验通过")
                        continue
                    key = up_tablet.decryption_key(m, arc, mirror_str)
                    if comp == "OS":
                        up_tablet.decrypt(
                            m, arc, key, disk_loop, main_geom[0],
                            up_tablet.Progress(_make_rate_cb(dec_lbl, dec_lo, dec_hi, m["plain_bytes"]), "assemble", m["plain_bytes"]),
                        )
                    else:
                        assert plain is not None
                        plain.unlink(missing_ok=True)
                        up_tablet.decrypt(
                            m, arc, key, plain, 0,
                            up_tablet.Progress(_make_rate_cb(dec_lbl, dec_lo, dec_hi, m["plain_bytes"]), "assemble", m["plain_bytes"]),
                        )
                        arc.unlink(missing_ok=True)
                        images[comp] = plain
                _emit(79, 70, 20, "正在构建 APFS 系统卷与合并驱动…")

                disk_bytes = logical
                layout_record = build_volumes.system(
                    ufs_tools, Path(disk_loop), logical, images.get, profile_dict, False, tmp=ufs_work, grown=grown
                )
                anchor.write_text(json.dumps(layout_record, indent=2) + "\n", encoding="utf-8")
                _emit(81, 55, 50, "正在扫描系统可执行文件清单 (TrustCache)…")
                system_disk.empty_seed(seed, logical)
                inventory = trust_gate.scan(
                    disk_loop, seed, work_dir, scanner, project_image=scratch_proj, tools=ufs_tools, layout=layout_record
                )
                # Tear down UFS ext4 scratch BEFORE growing APFS container across full partition
                (scratch_mnt / up_tablet.MARKER).unlink(missing_ok=True)
                subprocess.run(["umount", str(scratch_mnt)], check=True)
                scratch_mounted = False
                up_tablet.detach(scratch_loop)
                scratch_loop = None

                _emit(83, 40, 75, "正在扩展 APFS 容器并执行 apfsck 完整性校验…")
                written = system_disk.finish(disk_loop, tools.mkapfs())
                final_layout = system_disk.volumes(disk_loop, tools.mkapfs())
                final_layout["size_mib"] = logical >> 20
                anchor.write_text(json.dumps(final_layout, indent=2) + "\n", encoding="utf-8")
                # The final layout replaces disk.json. Bind both inventories to that exact file.
                up_tablet.bind(work_dir / "root-inventory.json", anchor)
                inventory = up_tablet.bind(work_dir / "inventory.json", anchor)
                apfsck_work = work_dir / "apfsck-work"
                apfsck_work.mkdir(parents=True, exist_ok=True)
                build_volumes.check(tools, disk_loop, final_layout, apfsck_work)
                up_tablet.detach(disk_loop)
                disk_loop = None
                up_tablet.store_commit(partition, pages, (workspace, {p for p in written if p >= workspace}))
                _emit(85, 30, 90, "APFS 校验通过，正在打包 BOOT.BIN…")
                layout_record = final_layout
                scan_outputs = {
                    "disk.json": anchor,
                    "root-inventory.json": work_dir / "root-inventory.json",
                    "apple.trustcache": apple_tc_path,
                    "recipe.toml": recipe_toml,
                }
            finally:
                if scratch_mounted:
                    subprocess.run(["umount", "-l", str(scratch_mnt)], check=False)
                for dev in (scratch_loop, disk_loop):
                    if dev:
                        up_tablet.detach(dev)

        graphics_tc = work_dir / "graphics.trustcache"
        graphics_tc.write_bytes(trust_gate.make_trust(inventory["records"], apple_tc_path.read_bytes()))
        _emit(82, 60)

        # Decompress KernelCache -> desktop_collection.bin & link elden kernelcollection-persistent.bin
        up_tablet.base_collection(kc_archive, hydrated_out)
        kc_archive.unlink(missing_ok=True)
        # Align link order with boards/elden/modules.toml when present (Sm8750Thermal before NativeUfs).
        modules_toml = elden_repo / "boards/elden/modules.toml"
        if modules_toml.is_file():
            mod_order = {m: i for i, m in enumerate(tomllib.loads(modules_toml.read_text(encoding="utf-8")).get("modules", []))}
            mods = sorted(mods, key=lambda m: mod_order.get(m, len(mod_order)))
        elif "Sm8750Thermal" in mods and "NativeUfs" in mods:
            ti_idx, ui_idx = mods.index("Sm8750Thermal"), mods.index("NativeUfs")
            if ti_idx > ui_idx:
                mods.pop(ti_idx)
                mods.insert(ui_idx, "Sm8750Thermal")
        link_env = dict(
            os.environ,
            ERHAI_BOARD="elden",
            ELDEN_AUDIO_AW88461="1" if allow_aw else "0",
            ELDEN_MODULES=",".join(mods),
            PYTHONDONTWRITEBYTECODE="1",
        )
        subprocess.run(
            [sys.executable, str(upstream / "tools/build-support/collection.py"), str(hydrated_out), "--persistent-data"],
            cwd=str(upstream),
            env=link_env,
            check=True,
        )
        kc_bin = hydrated_out / "kernelcollection-persistent.bin"
        root_uuid = next(v["uuid"] for v in layout_record["main"]["volumes"] if v["role"] == 1)

        out_dir = work_dir / "assembled"
        out_dir.mkdir(parents=True, exist_ok=True)
        raw_esp_boot = out_dir / "boot-elden-esp-raw.img"
        boot_bin = out_dir / "BOOT.BIN"
        abl_dtb = hydrated_out / "boot-inputs/erhai-abl.dtb"
        kc_cmd = [
            sys.executable,
            str(upstream / "tools/boot-build-kc.py"),
            "--kc", str(kc_bin),
            "--fd", str(hydrated_out / "erhai-esp.fd"),
        ]
        if abl_dtb.is_file():
            kc_cmd.extend(["--dtb", str(abl_dtb)])
        kc_cmd.extend([
            "--abl-splash-region",
            "--board-config", str(elden_repo / "boards/elden/board.toml"),
            "--shim", str(hydrated_out / "boot-inputs/esp-shim.bin"),
            "--board-dtb", str(hydrated_out / "boot-inputs/erhai-hw.dtb"),
            "--root-image", str(anchor),
            "--trust-inventory", str(work_dir / "inventory.json"),
            "--root-volume-uuid", root_uuid,
            "--data-seed", str(seed),
            "--trust-cache", str(graphics_tc),
            "--project-image", str(scratch_proj),
            "--boot-args", boot_args,
            "--output", str(raw_esp_boot),
            "--esp-bundle", str(boot_bin),
        ])
        subprocess.run(
            kc_cmd,
            cwd=str(upstream),
            env=link_env,
            check=True,
        )
        # Mandatory Pitfall #70 & #71 gate: normalize to TB322FC GKI v4 & verify elden ramoops 0xC2000000
        sign_mod = _load_mod("elden_sign_boot", elden_repo / "scripts/elden-sign-boot.py")
        v4_bytes, _ = sign_mod.repack_v2_to_gki_v4(raw_esp_boot.read_bytes())
        shim_issues = sign_mod.check_elden_boot_shim_payload(v4_bytes)
        if shim_issues:
            raise ValueError(f"Pitfall #71 boot shim gate FAILED: {shim_issues[0]['message']}")
        raw_esp_boot.write_bytes(v4_bytes)

        # Mandatory verify_release.py gate on BOOT.BIN + scratch-project.img BEFORE touching ESP or boot_{slot}
        subprocess.run(
            [
                sys.executable,
                str(elden_repo / "scripts/verify_release.py"),
                "--config", str(elden_repo / "config/elden_config.toml"),
                "--profile", self.cfg.profile,
                "--boot-bin", str(boot_bin),
                "--project-img", str(scratch_proj),
                "--allow-unlisted-lenovo-mbn",
            ],
            check=True,
        )

        roots = json.loads((work_dir / "root-inventory.json").read_text(encoding="utf-8"))["records"]
        version_rec = self.version_record(roots, disk_bytes, scratch_proj.read_bytes())
        version_file = out_dir / "VERSION"
        version_file.write_text(json.dumps(version_rec, sort_keys=True) + "\n", encoding="utf-8")

        return {
            "boot_bin": boot_bin,
            "raw_esp_boot": raw_esp_boot,
            "unixnu_efi": hydrated_out / "UniXNU.efi",
            "version_file": version_file,
            "scan_files": scan_outputs,
        }


def _atomic_write_esp_payload(esp_root: Path, assembled: dict) -> None:
    """Install UniXNU.efi, BOOT.BIN, VERSION, optional touch.bin/unixnu.toml/Ext4Dxe.efi/erhai-sensors.pack, and scan/* onto macos_esp with backup & rollback on failure."""
    targets = [
        (assembled["unixnu_efi"], esp_root / "EFI/BOOT/BOOTAA64.EFI"),
        (assembled["unixnu_efi"], esp_root / "EFI/UniXNU/UniXNU.efi"),
        (assembled["boot_bin"], esp_root / "EFI/DARWIN/BOOT.BIN"),
        (assembled["version_file"], esp_root / "EFI/DARWIN/VERSION"),
    ]
    if assembled.get("unixnu_toml"):
        targets.append((Path(assembled["unixnu_toml"]), esp_root / "EFI/UniXNU/unixnu.toml"))
    if assembled.get("ext4_dxe"):
        targets.append((Path(assembled["ext4_dxe"]), esp_root / "EFI/UniXNU/Ext4Dxe.efi"))
    if assembled.get("touch_fw"):
        targets.append((Path(assembled["touch_fw"]), esp_root / "EFI/UniXNU/touch.bin"))
    if assembled.get("sensors_pack"):
        targets.append((Path(assembled["sensors_pack"]), esp_root / "EFI/DARWIN/erhai-sensors.pack"))
    for name, src in sorted(assembled.get("scan_files", {}).items()):
        targets.append((Path(src), esp_root / SCAN_REL / name))

    backups: list[tuple[Path, Path | None]] = []
    bak_dir = esp_root / BACKUP_REL / "esp-prev"
    bak_dir.mkdir(parents=True, exist_ok=True)
    try:
        for src, dst in targets:
            dst.parent.mkdir(parents=True, exist_ok=True)
            bak: Path | None = None
            if dst.is_file():
                bak = bak_dir / (dst.relative_to(esp_root).as_posix().replace("/", "__"))
                shutil.copyfile(dst, bak)
            backups.append((dst, bak))
            tmp = dst.with_name(dst.name + ".tmp")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
    except Exception:
        for dst, bak in reversed(backups):
            if bak is not None and bak.is_file():
                shutil.copyfile(bak, dst)
        raise


def run_on_device_install(
    cfg: EngineConfig,
    *,
    progress_cb=None,
    ops: DeviceOps | None = None,
) -> dict:
    """Execute complete end-to-end TB322FC installation/update transaction.

    Returns a structured JSON-serializable summary dict with SHA-256 digests and rollback_index.
    """
    if cfg.mode not in ("update", "reinstall-macos", "install"):
        raise ValueError(f"Unsupported install mode: {cfg.mode!r}")

    ops = ops or DeviceOps(cfg)
    elden_cfg = tomllib.loads((cfg.elden_repo / "config/elden_config.toml").read_text(encoding="utf-8"))
    board_toml = cfg.elden_repo / "boards/elden/board.toml"
    pack_mod = _load_mod("elden_pack_prebuilt", cfg.elden_repo / "scripts/builder/elden-pack-prebuilt.py")
    active_slot = cfg.resolved_slot()
    unlocked = cfg.resolved_unlocked()
    boot_dev = cfg.resolved_boot_dev()

    def emit(step_idx: int, pct: int, eta_s: int, stage_pct: int = -1, detail: str = "") -> None:
        if progress_cb:
            try:
                progress_cb(step_idx, pct, eta_s, stage_pct, detail)
            except TypeError:
                progress_cb(step_idx, pct, eta_s)

    target_systems_early = systems_for_layout(cfg.layout)
    if cfg.mode == "update":
        steps_map = {"check": 0, "download": 1, "assemble": 1, "boot": 2}
    elif cfg.mode == "install" and "linux" in target_systems_early:
        steps_map = {"check": 0, "partition": 1, "download": 2, "linux": 3, "assemble": 4, "boot": 5}
    else:
        steps_map = {"check": 0, "partition": 1, "download": 2, "assemble": 3, "boot": 4}

    cfg.work_root.mkdir(parents=True, exist_ok=True)
    downloads_dir = cfg.work_root / "downloads"
    prebuilt_dir = downloads_dir / "prebuilt"
    hydrated_out = cfg.work_root / "hydrated-out"
    ram_backup_dir = cfg.work_root / "ram-backup"
    for d in (downloads_dir, prebuilt_dir, ram_backup_dir):
        d.mkdir(parents=True, exist_ok=True)

    hold_stack = ExitStack()
    try:
        hold_stack.enter_context(
            installer_session_hold(cfg.installer_hold_path, cfg.installer_active_path)
        )
        # ---- STAGE 1: CHECK ----
        emit(steps_map["check"], 5, 300 if cfg.mode != "update" else 120)
        pwr = ti.read_linux_power_status(cfg.power_sysfs)
        if not pwr.safe_to_flash:
            raise RuntimeError(
                f"Battery too low ({pwr.battery_pct}%, charger unplugged); connect charger or charge >= 50%."
            )
        if not cfg.fw_report.is_file():
            raise RuntimeError(f"Missing local stock firmware extraction report: {cfg.fw_report}")
        fw_rep = json.loads(cfg.fw_report.read_text(encoding="utf-8"))
        if not fw_rep.get("ok"):
            raise RuntimeError(f"Local stock firmware extraction incomplete: {fw_rep.get('errors')}")

        verified_fw, fw_warnings = resolve_tb322fc_firmware(
            cfg.fw_dir,
            cfg.upstream_repo,
            downloads_dir,
            elden_cfg,
            upstream_adreno_source=cfg.upstream_adreno_source,
        )
        if not cfg.prebuilt_sums.is_file():
            raise RuntimeError(f"Missing embedded PREBUILT-SHA256SUMS: {cfg.prebuilt_sums}")
        ti.parse_prebuilt_sums(cfg.prebuilt_sums)

        if not unlocked and not cfg.aosp_testkey.is_file():
            raise RuntimeError(
                f"Missing public AOSP testkey at {cfg.aosp_testkey}; cannot sign Route 1 locked-BL boot_{active_slot}."
            )

        ops.check_assembly()

        # Verify LUN0 GPT sda1..sda15 redlines and back up verified 96 MiB reference boot_{slot} into RAM first
        plan_check = ti.plan_lun0_carve_from_device(cfg.lun0_dev, board_toml=board_toml, android_userdata_gib=1)
        ref_boot = ti.ensure_reference_boot_a(boot_dev, ram_backup_dir, allow_non_aosp=unlocked)
        emit(steps_map["check"], 12, 260 if cfg.mode != "update" else 100)

        # ---- STAGE 2: PARTITION (install / reinstall-macos only) ----
        carve_layout = plan_check["layout"]
        if cfg.mode == "install":
            emit(steps_map["partition"], 18, 240)
            if cfg.android_gib is not None:
                ud_gib = 1 if cfg.layout == "macos" else max(16, int(cfg.android_gib))
            else:
                ud_gib = userdata_gib_for_layout(cfg.layout, int(plan_check["disk_gib"]))
            if cfg.layout == "android-linux-macos":
                scripts_dir = str(cfg.elden_repo / "scripts")
                if scripts_dir not in sys.path:
                    sys.path.insert(0, scripts_dir)
                from multiboot.gpt_planner import MultiBootSizing, carve_multiboot_gpt  # noqa: E402

                mb_carved = carve_multiboot_gpt(
                    plan_check["original_primary_gpt_bytes"],
                    ("macos", "linux", "android"),
                    board_toml=board_toml,
                    sizing=MultiBootSizing(android_gib=ud_gib, linux_gib=cfg.linux_gib),
                    boot_slot=active_slot,
                )
                plan = {
                    "primary_gpt_bytes": mb_carved["primary_blob"],
                    "backup_gpt_bytes": mb_carved["backup_blob"],
                    "backup_start_lba": mb_carved["layout"]["backup_gpt_start_lba"],
                    "original_primary_gpt_bytes": plan_check["original_primary_gpt_bytes"],
                    "layout": mb_carved["layout"],
                }
            else:
                plan = ti.plan_lun0_carve_from_device(
                    cfg.lun0_dev, board_toml=board_toml, android_userdata_gib=ud_gib
                )
            carve_layout = plan["layout"]
            gpt_orig_backup = ram_backup_dir / "gpt_primary_orig.bin"
            if not gpt_orig_backup.is_file():
                gpt_orig_backup.write_bytes(plan["original_primary_gpt_bytes"])
            # Determine if userdata (sda16) actually shrank compared to pre-carve GPT
            carve_mod = _load_mod("elden_gpt_carve_ud_check", cfg.elden_repo / "scripts/elden_gpt_carve.py")
            orig_info = carve_mod.inspect_lun0_gpt(plan["original_primary_gpt_bytes"], board_toml=board_toml)
            old_ud_sectors = next((int(p["num_sectors"]) for p in orig_info.get("partitions", []) if p.get("name") == "userdata"), 0)
            new_ud_sectors = 0
            if isinstance(carve_layout.get("userdata"), dict) and "num_sectors" in carve_layout["userdata"]:
                new_ud_sectors = int(carve_layout["userdata"]["num_sectors"])
            else:
                new_ud_sectors = next((int(p["num_sectors"]) for p in carve_layout.get("partitions", []) if p.get("name") == "userdata"), 0)
            ti.apply_carved_gpt(cfg.lun0_dev, plan, dry_run=cfg.dry_run)
            if not cfg.dry_run:
                ops.refresh_partlabels()
                if old_ud_sectors > 0 and 0 < new_ud_sectors < old_ud_sectors:
                    emit(steps_map["partition"], 22, 225, 60, "检测到安卓分区缩容，正在清零旧数据头以触发首次原生格式化…")
                    ops.wipe_userdata_header()
                ops.set_lun0_ro(False)
                ops.format_esp_fat32()
                ops.zero_nvram()
                with ops.mount_esp(writable=True) as esp_root:
                    bdir = esp_root / BACKUP_REL
                    bdir.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ram_backup_dir / "gpt_primary_orig.bin", bdir / "gpt_primary_orig.bin")
                    if ref_boot is not None and not is_installer_boot_image(ref_boot):
                        shutil.copyfile(ref_boot, bdir / "boot_a_ref.img")
                    ti.save_resumable_state(
                        esp_root,
                        {"board": "elden", "mode": cfg.mode, "layout": cfg.layout, "slot": active_slot, "completed": ["check", "partition"]},
                    )
            emit(steps_map["partition"], 25, 220)
        elif cfg.mode == "reinstall-macos":
            emit(steps_map["partition"], 18, 220)
            if not plan_check["already_carved"]:
                raise RuntimeError("No existing macOS partition layout found on LUN0; choose Clean Install instead.")
            if not cfg.dry_run:
                # Preserve existing ESP backup folder and erhai-sensors.pack across ESP reformat
                saved_bak = cfg.work_root / "saved-esp-backup"
                saved_sensors_pack = cfg.work_root / "saved-erhai-sensors.pack"
                if saved_bak.exists():
                    shutil.rmtree(saved_bak)
                saved_sensors_pack.unlink(missing_ok=True)
                with ops.mount_esp(writable=False) as esp_ro:
                    if (esp_ro / BACKUP_REL).is_dir():
                        shutil.copytree(esp_ro / BACKUP_REL, saved_bak)
                    if (esp_ro / "EFI/DARWIN/erhai-sensors.pack").is_file():
                        shutil.copyfile(esp_ro / "EFI/DARWIN/erhai-sensors.pack", saved_sensors_pack)
                ops.set_lun0_ro(False)
                ops.format_esp_fat32()
                ops.zero_nvram()
                with ops.mount_esp(writable=True) as esp_rw:
                    bdir = esp_rw / BACKUP_REL
                    if saved_bak.is_dir():
                        shutil.copytree(saved_bak, bdir, dirs_exist_ok=True)
                    bdir.mkdir(parents=True, exist_ok=True)
                    if saved_sensors_pack.is_file():
                        (esp_rw / "EFI/DARWIN").mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(saved_sensors_pack, esp_rw / "EFI/DARWIN/erhai-sensors.pack")
                    if ref_boot is not None and not (bdir / "boot_a_ref.img").is_file():
                        shutil.copyfile(ref_boot, bdir / "boot_a_ref.img")
                    ti.save_resumable_state(
                        esp_rw,
                        {"board": "elden", "mode": cfg.mode, "layout": cfg.layout, "slot": active_slot, "completed": ["check", "partition"]},
                    )
            emit(steps_map["partition"], 25, 200)

        # ---- STAGE 3: DOWNLOAD & COMPLIANCE AUDIT ----
        emit(steps_map["download"], 30, 180 if cfg.mode != "update" else 80, 0, "正在校时并获取预编译引导与内核包…")
        if not cfg.release_source:
            raise RuntimeError("Missing Plan A prebuilt release_source URL/path in /opt/erhai/release.json.")
        if str(cfg.release_source).startswith(("http://", "https://")) and time.time() < ti.MIN_VALID_CLOCK_EPOCH:
            ti.sync_system_clock()

        dl_t0 = [time.monotonic()]
        dl_last_idx = [-1]
        dl_last_emit = [0.0]

        def _dl_prog(fname: str, idx: int, count: int, done_b: int, tot_b: int) -> None:
            now = time.monotonic()
            if idx != dl_last_idx[0]:
                dl_last_idx[0] = idx
                dl_t0[0] = now
            if tot_b > 0 and done_b < tot_b and (now - dl_last_emit[0]) < 0.35:
                return
            dl_last_emit[0] = now
            sub_frac = min(1.0, done_b / float(tot_b)) if tot_b > 0 else 1.0
            overall_frac = (idx + sub_frac) / max(1, count)
            pct = 30 + int(overall_frac * 18)
            mb_s = (done_b / 1_000_000.0) / max(0.05, now - dl_t0[0])
            det = f"{fname} ({idx + 1}/{count}) · {done_b / (1 << 20):.1f}/{tot_b / (1 << 20):.1f} MiB · {mb_s:.1f} MB/s" if tot_b > 0 else f"正在校验 {fname}…"
            emit(steps_map["download"], min(48, pct), 150 if cfg.mode != "update" else 60, int(overall_frac * 100), det)

        ti.download_and_verify_prebuilt(
            cfg.release_source, cfg.prebuilt_sums, prebuilt_dir, elden_cfg, progress_cb=_dl_prog
        )
        if hydrated_out.exists():
            shutil.rmtree(hydrated_out)
        pack_mod.hydrate_prebuilt(prebuilt_dir, hydrated_out, elden_cfg)
        emit(steps_map["download"], 48, 160 if cfg.mode != "update" else 50, 100, "预编译包核验与解压完成")

        # ---- STAGE 3.5: MAINLINE LINUX DEPLOYMENT (triple-boot install only) ----
        linux_result: dict | None = None
        if cfg.mode == "install" and "linux" in target_systems_early:
            emit(steps_map["linux"], 50, 150, 0, "正在格式化 linux_rootfs 并下载 Mainline Linux…")
            lin_t0 = time.monotonic()
            lin_last_emit = [0.0]

            def _lin_prog(done_b: int, total_b: int) -> None:
                if total_b > 0:
                    now = time.monotonic()
                    if done_b < total_b and (now - lin_last_emit[0]) < 0.35:
                        return
                    lin_last_emit[0] = now
                    frac = min(1.0, done_b / float(total_b))
                    mb_s = (done_b / 1_000_000.0) / max(0.05, now - lin_t0)
                    det = f"下载 Linux 7.3.6 · {done_b / (1 << 20):,.0f} / {total_b / (1 << 20):,.0f} MiB · {mb_s:.1f} MB/s"
                    emit(steps_map["linux"], 50 + int(frac * 8), 140, int(frac * 100), det)

            linux_result = ops.install_linux(progress_cb=_lin_prog)
            emit(steps_map["linux"], 58, 130, 100, "Mainline Linux 7.3.6 与本机固件注入完成")

        # ---- STAGE 4: ASSEMBLE ----
        emit(steps_map["assemble"], 60 if linux_result else 52, 130 if cfg.mode != "update" else 45)
        recipe_toml = cfg.work_root / "user-recipe.toml"
        recipe_toml.write_text(render_user_recipe_toml(cfg.region, cfg.account), encoding="utf-8")

        esp_scan_copy: Path | None = None
        esp_backup_ref: Path | None = None
        if cfg.mode in ("update", "reinstall-macos") and not cfg.dry_run:
            with ops.mount_esp(writable=False) as esp_ro:
                if (esp_ro / BACKUP_REL / "boot_a_ref.img").is_file():
                    cand_esp_ref = ram_backup_dir / "esp_boot_a_ref.img"
                    shutil.copyfile(esp_ro / BACKUP_REL / "boot_a_ref.img", cand_esp_ref)
                    if not is_installer_boot_image(cand_esp_ref):
                        esp_backup_ref = cand_esp_ref
                if cfg.mode == "update":
                    esp_scan_copy = cfg.work_root / "esp-scan-ro"
                    if esp_scan_copy.exists():
                        shutil.rmtree(esp_scan_copy)
                    if (esp_ro / SCAN_REL).is_dir():
                        shutil.copytree(esp_ro / SCAN_REL, esp_scan_copy)
                    if (esp_ro / "EFI/DARWIN/VERSION").is_file():
                        shutil.copyfile(esp_ro / "EFI/DARWIN/VERSION", esp_scan_copy.parent / "VERSION")
                    if esp_backup_ref is not None and (ref_boot is None or is_installer_boot_image(ref_boot)):
                        if ref_boot is None:
                            ref_boot = ram_backup_dir / "boot_a_ref.img"
                        shutil.copyfile(esp_backup_ref, ref_boot)
        elif cfg.mode == "update":
            esp_scan_copy = cfg.work_root / "esp-scan-ro"
            if esp_scan_copy.exists():
                shutil.rmtree(esp_scan_copy)
            with ops.mount_esp(writable=False) as esp_ro:
                if (esp_ro / SCAN_REL).is_dir():
                    shutil.copytree(esp_ro / SCAN_REL, esp_scan_copy)
                if (esp_ro / "EFI/DARWIN/VERSION").is_file():
                    shutil.copyfile(esp_ro / "EFI/DARWIN/VERSION", esp_scan_copy.parent / "VERSION")
                if (esp_ro / BACKUP_REL / "boot_a_ref.img").is_file():
                    cand_esp_ref = ram_backup_dir / "esp_boot_a_ref.img"
                    shutil.copyfile(esp_ro / BACKUP_REL / "boot_a_ref.img", cand_esp_ref)
                    if not is_installer_boot_image(cand_esp_ref):
                        esp_backup_ref = cand_esp_ref
                    if ref_boot is None:
                        ref_boot = ram_backup_dir / "boot_a_ref.img"
                    if not is_installer_boot_image(cand_esp_ref):
                        shutil.copyfile(cand_esp_ref, ref_boot)

        assembled = ops.build_project_and_system(
            mode=cfg.mode,
            hydrated_out=hydrated_out,
            verified_fw=verified_fw,
            recipe_toml=recipe_toml,
            downloads_dir=downloads_dir,
            work_dir=cfg.work_root / "asm-work",
            esp_scan_dir=esp_scan_copy,
            progress_cb=lambda _step, pct, eta, sp=-1, det="": emit(steps_map["assemble"], pct, eta, sp, det),
        )
        # Stage locally extracted erhai-sensors.pack (Pitfall #82: auto-rotation + ALS) if present and valid
        sensors_pack_sha: str | None = None
        local_sensors_pack = cfg.fw_dir / "erhai-sensors.pack"
        if local_sensors_pack.is_file():
            sp_mod = _load_mod("elden_sensor_pack", cfg.elden_repo / "scripts/elden_sensor_pack.py")
            sp_info = sp_mod.inspect_sensor_pack(local_sensors_pack)
            if not sp_info["ok"]:
                raise RuntimeError("Invalid local erhai-sensors.pack: " + "; ".join(sp_info["errors"]))
            assembled["sensors_pack"] = local_sensors_pack
            sensors_pack_sha = sp_info["sha256"]

        # Stage local TB322FC touch FW to EFI/UniXNU/touch.bin for 3K rotated graphical picker touch input
        touch_fw_src = (
            verified_fw.get("Library/Firmware/novatek/novatek_ts_csot_3k_fw.bin")
            or verified_fw.get("touch")
        )
        if touch_fw_src is not None and Path(touch_fw_src).is_file():
            assembled["touch_fw"] = Path(touch_fw_src)

        # Stage multi-OS UniXNU picker configuration (theme="picker", EN/ZH) and optional Ext4Dxe.efi
        target_systems = systems_for_layout(cfg.layout)
        multiboot_stage0_used = False
        if len(target_systems) > 1:
            scripts_dir = str(cfg.elden_repo / "scripts")
            if scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
            from multiboot.menu_builder import generate_multiboot_unixnu_toml  # noqa: E402

            mb_lang = "zh" if (cfg.region or "").lower().startswith("zh") else "en"
            toml_text = generate_multiboot_unixnu_toml(
                target_systems,
                default="macos",
                theme="picker",
                lang=mb_lang,
            )
            unixnu_toml_out = cfg.work_root / "unixnu.toml"
            unixnu_toml_out.write_text(toml_text, encoding="utf-8")
            assembled["unixnu_toml"] = unixnu_toml_out
            if "linux" in target_systems and (hydrated_out / "Ext4Dxe.efi").is_file():
                assembled["ext4_dxe"] = hydrated_out / "Ext4Dxe.efi"
        emit(steps_map["assemble"], 86, 30)

        # ---- STAGE 5: ATOMIC ESP + LOCKED-BL GREEN-SIGNED (OR UNLOCKED RAW GKI v4) BOOT + READBACK ----
        emit(steps_map["boot"], 90, 20)
        final_boot = cfg.work_root / "boot-elden-esp-final.img"
        stage0_bin = hydrated_out / "stage0.bin"
        esp_shim_bin = hydrated_out / "boot-inputs/esp-shim.bin"
        esp_fd_bin = hydrated_out / "erhai-esp.fd"
        android_boot_for_hook: Path | None = None
        android_boot_source = "none"
        can_hook_stage0 = (
            "android" in target_systems
            and stage0_bin.is_file()
            and esp_shim_bin.is_file()
            and esp_fd_bin.is_file()
            and (ref_boot is not None or unlocked)
        )
        if can_hook_stage0:
            android_boot_for_hook, android_boot_source = resolve_android_boot_source(
                active_slot=active_slot,
                active_boot_ref=ref_boot,
                active_boot_dev=boot_dev,
                partlabel_dir=cfg.partlabel_dir,
                ram_backup_dir=ram_backup_dir,
                esp_backup_ref=esp_backup_ref,
            )
            if android_boot_for_hook is None:
                other_slot = "b" if active_slot == "a" else "a"
                raise RuntimeError(
                    f"未找到原厂安卓内核（当前 boot_{active_slot} 为安装器镜像，且备用槽位 boot_{other_slot} "
                    f"与 ESP 备份中均无有效 Android GKI v4 内核）。请先用电脑向导恢复原厂 boot 或改选纯 macOS 方案。"
                )
            scripts_dir = str(cfg.elden_repo / "scripts")
            if scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
            from multiboot.boot_hook_elden import (  # noqa: E402
                build_multiboot_boot_a,
                compose_bootshim_uefi,
            )

            use_avb_key = cfg.aosp_testkey if (not unlocked and cfg.aosp_testkey.is_file()) else None
            mb_rep = build_multiboot_boot_a(
                stage0_bytes=stage0_bin.read_bytes(),
                bootshim_uefi_bytes=compose_bootshim_uefi(esp_shim_bin.read_bytes(), esp_fd_bin.read_bytes()),
                out_path=final_boot,
                android_boot_path=android_boot_for_hook,
                board_toml=board_toml,
                avb_key_path=use_avb_key,
                reference_boot_path=ref_boot or android_boot_for_hook,
                match_reference_rollback=True,
                unsigned_avb=(use_avb_key is None and unlocked),
                raw_only=False,
            )
            rb_out = int(mb_rep.get("rollback_index") or 0)
            hv_out = int(mb_rep.get("boot_header_version") or 4)
            boot_signed = use_avb_key is not None
            multiboot_stage0_used = True
        elif ref_boot is not None and cfg.aosp_testkey.is_file():
            sign_ver = ti.sign_and_verify_final_boot_a(
                assembled["raw_esp_boot"],
                ref_boot,
                final_boot,
                key_path=cfg.aosp_testkey,
            )
            rb_out = int(sign_ver["rollback_index"])
            hv_out = int(sign_ver["boot_header_version"])
            boot_signed = True
        elif unlocked:
            ti.pad_raw_boot_to_partition(assembled["raw_esp_boot"], final_boot)
            rb_out = 0
            hv_out = 4
            boot_signed = False
        else:
            raise RuntimeError(
                f"Locked bootloader requires an AOSP testkey reference boot_{active_slot} and key ({cfg.aosp_testkey})."
            )
        emit(steps_map["boot"], 94, 10)

        if not cfg.dry_run:
            with ops.mount_esp(writable=True) as esp_rw:
                _atomic_write_esp_payload(esp_rw, assembled)
                bdir = esp_rw / BACKUP_REL
                bdir.mkdir(parents=True, exist_ok=True)
                esp_ref_dst = bdir / "boot_a_ref.img"
                best_ref = android_boot_for_hook if android_boot_for_hook is not None else ref_boot
                if best_ref is not None and (not esp_ref_dst.is_file() or is_installer_boot_image(esp_ref_dst)):
                    if not is_installer_boot_image(best_ref):
                        shutil.copyfile(best_ref, esp_ref_dst)
                    elif not esp_ref_dst.is_file():
                        shutil.copyfile(best_ref, esp_ref_dst)

        boot_sha = ti.flash_boot_a_with_readback(boot_dev, final_boot, dry_run=cfg.dry_run)
        slot_marked = False
        if not cfg.dry_run:
            if active_slot == "a":
                slot_marked = ti.mark_boot_slot_a_successful(cfg.esp_dev, cfg.upstream_repo)
            with ops.mount_esp(writable=True) as esp_rw:
                ti.save_resumable_state(
                    esp_rw,
                    {
                        "board": "elden",
                        "mode": cfg.mode,
                        "layout": cfg.layout,
                        "slot": active_slot,
                        "unlocked": unlocked,
                        "boot_signed": boot_signed,
                        "completed": ["check", "partition", "download", "assemble", "boot"],
                        "boot_a_sha256": boot_sha,
                        "rollback_index": rb_out,
                        "slot_marked": slot_marked,
                        "android_boot_source": android_boot_source,
                    },
                )
        emit(steps_map["boot"], 100, 0)
        return {
            "ok": True,
            "mode": cfg.mode,
            "layout": cfg.layout,
            "slot": active_slot,
            "unlocked": unlocked,
            "boot_signed": boot_signed,
            "dry_run": cfg.dry_run,
            "boot_a_sha256": boot_sha,
            "rollback_index": rb_out,
            "boot_header_version": hv_out,
            "slot_marked": slot_marked,
            "sensors_pack_installed": bool(sensors_pack_sha),
            "sensors_pack_sha256": sensors_pack_sha,
            "multiboot_stage0_used": multiboot_stage0_used,
            "android_boot_source": android_boot_source,
            "linux_installed": bool(linux_result and linux_result.get("ok")),
            "linux_result": linux_result,
            "touch_fw_staged": bool(assembled.get("touch_fw")),
            "fw_warnings": fw_warnings,
            "carve_layout": carve_layout,
        }
    finally:
        # Always release session hold & re-lock LUN0 read-only on exit (success or error)
        hold_stack.close()
        ops.set_lun0_ro(True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="TB322FC on-device macOS installation & update engine")
    ap.add_argument("--self-test", action="store_true", help="Run pure-Python self-test inside initramfs and exit 0")
    ap.add_argument("--mode", choices=("update", "reinstall-macos", "install"), default="update")
    ap.add_argument("--layout", default="android-macos")
    ap.add_argument("--region", default="zh_CN")
    ap.add_argument("--release-source", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        # Fast pure-Python verification safe inside QEMU aarch64 smoke gate
        txt = render_user_recipe_toml("zh_CN", {"user": "alice", "password": "secret"})
        parsed = tomllib.loads(txt)
        assert parsed["settings"]["user"] == "alice"
        assert parsed["settings"]["region"] == "zh_CN"
        assert userdata_gib_for_layout("macos", 512) == 1
        assert userdata_gib_for_layout("android-macos", 512) >= 300
        assert userdata_gib_for_layout("android-macos", 256) >= 150
        print("ELDEN_ON_DEVICE_ENGINE_SELF_TEST_OK")
        return 0

    cfg = EngineConfig(
        mode=args.mode,
        layout=args.layout,
        region=args.region,
        release_source=args.release_source,
        dry_run=args.dry_run,
    )
    res = run_on_device_install(cfg)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
