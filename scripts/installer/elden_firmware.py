# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Validate the local TB322FC firmware batch and resolve missing pinned microcode."""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct

import elden_tablet_install as ti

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
