#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""联想拯救者 Y700 四代（TB322FC / elden）跨平台图形化分步安装向导。

纯 Python 3 标准库实现（零第三方依赖），在本地 127.0.0.1 随机空闲端口启动安全 HTTP 服务，
自动打开浏览器进入中文分步图形界面，复用 elden.py 与所有底层门禁脚本：
  - 内置公开 AOSP 测试密钥（keys/aosp_testkey_rsa4096.pem），免下载自动核验公钥 SHA-1
  - 实时高通 9008 USB 检测 + 图示 3 步引导 + 一键只读备份
  - 可视化滑块自定义 Android / Linux / 共享盘 / macOS 分配比例
  - 原生系统文件/文件夹弹窗选择、一键镜像测速、模拟试跑、实时步骤进度与日志流
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import platform
import secrets
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from typing import Any
from urllib.parse import parse_qs, urlparse
import uuid
import webbrowser
import zlib

REPO_ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import elden as wiz  # noqa: E402
from gui_assets import render_gui_html  # noqa: E402


# ---------------------------------------------------------------------------
# Pure helper functions (unit-tested offline)
# ---------------------------------------------------------------------------

def _resolve_qdl_executable() -> str:
    """Locate bundled qdl/qdl.exe beside portable bundle or on PATH."""
    exe_names = ("qdl.exe", "qdl") if platform.system() == "Windows" else ("qdl",)
    for base in (REPO_ROOT.parent / "bin", REPO_ROOT / "bin"):
        for name in exe_names:
            cand = base / name
            if cand.is_file():
                return str(cand)
    return shutil.which("qdl") or ("qdl.exe" if platform.system() == "Windows" else "qdl")


def _write_pure_python_restore_boot_xml(
    xml_path: Path,
    *,
    boot_filename: str,
    boot_start_sector: int,
    slot: str,
) -> Path:
    """Emit a boot-only QDL XML (LUN4 boot_a/boot_b) for verify_release.py + qdl -n gate."""
    xml_path.write_text(
        '<?xml version="1.0" ?>\n'
        "<data>\n"
        f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" '
        f'filename="{boot_filename}" label="boot_{slot}" '
        f'num_partition_sectors="24576" physical_partition_number="4" '
        f'start_sector="{boot_start_sector}"/>\n'
        "</data>\n",
        encoding="utf-8",
    )
    return xml_path


def get_bundled_aosp_key_status() -> dict[str, Any]:
    """Verify the bundled public AOSP testkey_rsa4096.pem inside keys/."""
    p = wiz.BUNDLED_AOSP_TESTKEY
    if not p.is_file():
        return {"present": False, "path": str(p), "sha1_ok": False, "sha1_prefix": ""}
    try:
        ok = wiz.verify_aosp_testkey_pem(p.read_bytes())
    except OSError:
        ok = False
    return {
        "present": True,
        "path": str(p),
        "sha1_ok": ok,
        "sha1_prefix": wiz.AOSP_TESTKEY_PUB_SHA1[:12] if ok else "",
    }


def classify_boot_image_content(boot_path: Path) -> dict[str, Any]:
    """Deterministically inspect whether a boot_a/b image holds a stock Android kernel,
    a previously hooked multi-OS Stage 0 image (with embedded Android), an on-device installer,
    or a single-OS macOS UEFI shim."""
    try:
        raw = boot_path.read_bytes()
    except OSError as exc:
        return {
            "kind": "invalid",
            "has_android_kernel": False,
            "label": "无法读取引导文件",
            "advice": str(exc),
        }

    if len(raw) < 4096 or raw[:8] != b"ANDROID!":
        return {
            "kind": "invalid",
            "has_android_kernel": False,
            "label": "非标准 Android boot 镜像",
            "advice": "文件头缺少 ANDROID! 标识，请确认选中的是 96 MiB 的 boot_a.img / boot_b.img。",
        }

    ksz = struct.unpack_from("<I", raw, 8)[0]
    hv = struct.unpack_from("<I", raw, 40)[0]
    page_size = 4096 if hv >= 3 else (struct.unpack_from("<I", raw, 36)[0] or 4096)
    cmdline_slice = raw[44:1580] if hv >= 3 else raw[64:576]

    if b"erhai.installer=1" in cmdline_slice or b"erhai.installer=1" in raw[: min(len(raw), 65536)]:
        return {
            "kind": "elden_installer",
            "has_android_kernel": False,
            "label": "这是平板 3K 触控安装器镜像（非原厂安卓内核）",
            "advice": "检测到该文件是之前刷入的安装器而非原厂安卓 boot_a。装纯单系统没影响，但装双/三系统保留安卓必须换回最初的原厂 boot_a.img 备份（或官方线刷包里的 boot.img）。",
        }

    kernel = raw[page_size : page_size + ksz] if (page_size + ksz <= len(raw) and ksz > 0) else b""
    if kernel[:2] == b"\x1f\x8b":
        try:
            kernel = zlib.decompress(kernel, wbits=31)
        except zlib.error:
            pass

    if b"-elden-inst" in kernel or b"erhai.installer=1" in kernel:
        return {
            "kind": "elden_installer",
            "has_android_kernel": False,
            "label": "这是平板 3K 触控安装器镜像（非原厂安卓内核）",
            "advice": "检测到该文件是之前刷入的安装器而非原厂安卓 boot_a。装双/三系统保留安卓必须换回最初的原厂 boot_a.img 备份（或官方线刷包里的 boot.img）。",
        }

    try:
        from multiboot.boot_hook_elden import try_unhook_kernel  # noqa: E402
        unhooked = try_unhook_kernel(kernel)
    except Exception:
        unhooked = None

    if unhooked is not None:
        if unhooked.get("have_android"):
            return {
                "kind": "multiboot_with_android",
                "has_android_kernel": True,
                "label": "已装过多系统引导（内部保留了原厂安卓内核）",
                "advice": "该镜像已包含多系统 Stage 0，且原厂安卓内核仍在其中；继续重装或提取原厂内核都安全。",
            }
        return {
            "kind": "macos_single_uefi",
            "has_android_kernel": False,
            "label": "这是单系统 macOS 引导（不含原厂安卓内核）",
            "advice": "装纯单系统可继续，但若要装双/三系统保留原厂安卓，请换回最初备份的原厂 boot_a.img。",
        }

    if b"UEFI SHIM armed" in kernel or b"_FVH" in kernel[: min(len(kernel), 2 * 1024 * 1024)]:
        return {
            "kind": "macos_single_uefi",
            "has_android_kernel": False,
            "label": "这是单系统 macOS UEFI 引导（不含原厂安卓内核）",
            "advice": "该 boot_a 已经是 macOS 引导，不含原厂安卓内核。若要保留安卓装双/三系统，请改选最初备份的原厂 boot_a.img。",
        }

    return {
        "kind": "stock_android",
        "has_android_kernel": True,
        "label": "纯原厂安卓引导（完整包含原厂内核）",
        "advice": "支持单系统、Android+macOS 双系统及 Android+Linux+macOS 三系统。",
    }


def find_local_stock_android_boot(work_dir: Path, *, exclude: Path | None = None) -> Path | None:
    """Search local backup directories for an intact stock Android boot_a/b.img (~96 MiB)."""
    excl = exclude.resolve() if exclude and exclude.exists() else None
    roots = [
        work_dir / "backups",
        REPO_ROOT.parent / "elden-9008",
        REPO_ROOT.parent / "elden-9008/stage2b",
        Path.home() / "Downloads",
        Path.home() / "Desktop",
    ]
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        patterns = ("boot*.img", "*boot_a*.img", "*boot_b*.img", "*stock*boot*.img")
        for pat in patterns:
            for cand in list(root.glob(pat)) + list(root.glob(f"*/{pat}")):
                if not cand.is_file():
                    continue
                rc = cand.resolve()
                if rc in seen or (excl is not None and rc == excl):
                    continue
                seen.add(rc)
                try:
                    sz = rc.stat().st_size
                    if not (32 * 1024 * 1024 <= sz <= 110 * 1024 * 1024):
                        continue
                except OSError:
                    continue
                cls = classify_boot_image_content(rc)
                if cls["kind"] == "stock_android":
                    return rc
    return None


def scan_rom_directory(dir_path: Path, *, slot: str = "a") -> dict[str, Any]:
    """Scan an extracted 9008 ROM or backup folder (root + 1 level) and auto-discover wizard inputs.

    Also detects third-party Fastboot/Recovery port packages (e.g. OriginOS / ColorOS) that lack a
    9008 Firehose loader and returns clear user guidance instead of attempting unsafe third-party flashes.
    """
    root = dir_path.expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"找不到文件夹：{root}")

    files: list[Path] = []
    for p in root.iterdir():
        if p.is_file():
            files.append(p)
        elif p.is_dir() and not p.name.startswith("."):
            try:
                for sub in p.iterdir():
                    if sub.is_file():
                        files.append(sub)
            except OSError:
                continue

    by_lower: dict[str, list[Path]] = {}
    for f in files:
        by_lower.setdefault(f.name.lower(), []).append(f)

    def _pick_first(names: tuple[str, ...]) -> Path | None:
        for nm in names:
            hits = by_lower.get(nm.lower())
            if hits:
                return hits[0]
        return None

    found: dict[str, str] = {}

    # 1. Firehose loader
    fh = _pick_first(wiz.FIREHOSE_CANDIDATES)
    if fh is None:
        for f in files:
            ln = f.name.lower()
            if "firehose" in ln and ln.endswith((".elf", ".melf")):
                fh = f
                break
    if fh is not None:
        found["firehose_path"] = str(fh)

    # 2. Boot image (prefer stock Android kernel matching active slot)
    boot_names = (
        (f"boot_{slot}.img", f"stock_boot_{slot}.img", "boot.img", "boot_a.img", "boot_b.img")
        if slot in ("a", "b")
        else ("boot_a.img", "boot.img")
    )
    boot_cands: list[Path] = []
    for nm in boot_names:
        boot_cands.extend(by_lower.get(nm.lower(), []))
    chosen_boot: Path | None = None
    for cand in boot_cands:
        try:
            sz = cand.stat().st_size
            if not (4096 <= sz <= 115 * 1024 * 1024):
                continue
        except OSError:
            continue
        cls = classify_boot_image_content(cand)
        if cls["kind"] == "stock_android":
            chosen_boot = cand
            break
        if chosen_boot is None and cls["kind"] != "invalid":
            chosen_boot = cand
    if chosen_boot is not None:
        found["stock_boot"] = str(chosen_boot)

    # 3. GPT backups (LUN0 primary/backup + LUN4 primary)
    gpt0 = _pick_first(("gpt_main0.bin", "live_gpt0_primary.bin"))
    if gpt0 is not None:
        found["gpt_main0"] = str(gpt0)
    gpt0_bak = _pick_first(("gpt_backup0.bin", "live_gpt0_backup.bin"))
    if gpt0_bak is not None:
        found["gpt_backup0"] = str(gpt0_bak)
    gpt4 = _pick_first(("gpt_main4.bin", "live_gpt4_primary.bin"))
    if gpt4 is not None:
        found["gpt_main4"] = str(gpt4)

    # 4. Bonus: vbmeta, verified AOSP-testkey abl, firmware dir & sensors pack if present
    vb = _pick_first((f"vbmeta_{slot}.img", "vbmeta_a.img", "vbmeta.img"))
    if vb is not None:
        found["stock_vbmeta"] = str(vb)
    testkey_abl = _find_local_testkey_abl([root])
    if testkey_abl is not None:
        found["testkey_abl"] = str(testkey_abl)
    sensors = _pick_first(("erhai-sensors.pack",))
    if sensors is not None:
        found["sensors_pack"] = str(sensors)
    if by_lower.get("gen80000_zap.mbn") and by_lower.get("amss20.bin"):
        found["fw_dir"] = str(by_lower["gen80000_zap.mbn"][0].parent)

    # 5. Detect third-party Fastboot / Recovery port ROM (e.g. OriginOS / ColorOS)
    has_payload = bool(by_lower.get("payload.bin"))
    has_fastboot_script = any(
        f.name.lower().endswith((".bat", ".sh")) and any(k in f.name.lower() for k in ("flash", "fastboot", "install", "刷"))
        for f in files
    )
    has_meta_inf = (root / "META-INF").is_dir()
    is_port_or_fastboot = (has_payload or has_meta_inf or has_fastboot_script) and ("firehose_path" not in found)

    note = ""
    if is_port_or_fastboot:
        note = (
            "检测到这更像是一个第三方移植包 / Fastboot 或卡刷包（如橘子 / ColorOS）。"
            "本向导不代刷第三方安卓包：请先按移植包作者说明刷好并正常开机进桌面，"
            "然后回到本向导进入 9008 点「一键只读备份」即可自动接管后续 macOS 双系统安装！"
        )
    elif not found:
        note = "该文件夹中未找到常见的 9008 线刷文件（prog_firehose_ddr.elf / boot.img / gpt_main0.bin），请确认是否已先解压压缩包。"

    return {
        "dir": str(root),
        "found": found,
        "found_count": len(found),
        "is_third_party_or_fastboot_rom": is_port_or_fastboot,
        "note": note,
    }


def clean_wizard_cache(work_dir: Path) -> dict[str, Any]:
    """Remove temporary build/download caches inside work_dir while strictly preserving backups/."""
    removed: list[str] = []
    preserved: list[str] = []
    if not work_dir.is_dir():
        return {"removed": removed, "preserved": preserved, "freed_mib": 0.0}

    freed_bytes = 0
    keep_names = {"backups", "wizard_state.json", "keys"}
    for child in sorted(work_dir.iterdir()):
        if child.name in keep_names:
            preserved.append(child.name)
            continue
        try:
            if child.is_dir():
                for f in child.rglob("*"):
                    if f.is_file():
                        freed_bytes += f.stat().st_size
                shutil.rmtree(child)
            else:
                freed_bytes += child.stat().st_size
                child.unlink(missing_ok=True)
            removed.append(child.name)
        except OSError:
            continue
    return {
        "removed": removed,
        "preserved": preserved,
        "freed_mib": round(freed_bytes / (1024 * 1024), 1),
    }


def _load_script_mod(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS_DIR / filename)
    if not spec or not spec.loader:
        raise RuntimeError(f"Cannot load {filename}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _find_local_testkey_abl(search_dirs: list[Path]) -> Path | None:
    """Locate a verified AOSP-testkey abl (pubkey 2597c218...) in common user folders, regardless of filename."""
    try:
        diag_mod = _load_script_mod("elden_avb_diag_gui", "elden_avb_downgrade_diag.py")
    except Exception:
        return None
    seen: set[Path] = set()
    skip_tokens = ("firehose", "devprg", "xbl", "vbmeta", "dtbo", "boot", "recovery", "persist", "gpt_")

    def _iter_candidates(base: Path) -> list[Path]:
        raw_files: list[Path] = []
        try:
            for item in sorted(base.iterdir()):
                if item.is_file():
                    raw_files.append(item)
                elif item.is_dir() and not item.name.startswith("."):
                    try:
                        for sub in sorted(item.iterdir()):
                            if sub.is_file():
                                raw_files.append(sub)
                    except OSError:
                        continue
        except OSError:
            return []
        preferred: list[Path] = []
        fallback: list[Path] = []
        for f in raw_files:
            ln = f.name.lower()
            if ln.endswith(".x") or any(tok in ln for tok in skip_tokens):
                continue
            if not ln.endswith((".elf", ".img", ".bin", ".mbn", ".melf")):
                continue
            try:
                sz = f.stat().st_size
                if not (64 * 1024 <= sz <= 8 * 1024 * 1024):
                    continue
                with f.open("rb") as fh:
                    magic = fh.read(4)
                if magic != b"\x7fELF" and magic[:2] != b"MZ":
                    continue
            except OSError:
                continue
            if "abl" in ln:
                preferred.append(f)
            else:
                fallback.append(f)
        return preferred + fallback

    for base in search_dirs:
        if not base or not base.is_dir():
            continue
        for cand in _iter_candidates(base):
            rc = cand.resolve()
            if rc in seen:
                continue
            seen.add(rc)
            try:
                info = diag_mod.inspect_abl_image(cand)
                if info.get("linuxloader_found") and info.get("avb_key_sha1") == wiz.AOSP_TESTKEY_PUB_SHA1:
                    return cand
            except Exception:
                continue
    return None


def _extract_lun4_part_lba(gpt4: Path, label: str, sector_bytes: int = 4096) -> tuple[int, int] | None:
    """Look up (start_sector, num_sectors) for a LUN4 partition label from gpt_main4.bin."""
    try:
        data = gpt4.read_bytes()
        if len(data) < sector_bytes * 2 or data[sector_bytes : sector_bytes + 8] != b"EFI PART":
            return None
        num_entries, entry_sz = struct.unpack_from("<II", data, sector_bytes + 80)
        entries_lba = struct.unpack_from("<Q", data, sector_bytes + 72)[0]
        base = entries_lba * sector_bytes
        for i in range(num_entries):
            off = base + i * entry_sz
            if off + 128 > len(data):
                break
            if data[off : off + 16] == b"\x00" * 16:
                continue
            name = data[off + 56 : off + 128].decode("utf-16-le", "replace").rstrip("\x00")
            if name == label:
                first_lba, last_lba = struct.unpack_from("<QQ", data, off + 32)
                return first_lba, last_lba - first_lba + 1
    except OSError:
        return None
    return None


def inspect_files_oem_resign_helper(
    stock_boot: Path,
    *,
    slot: str,
    work_dir: Path,
    firehose_path: str = "",
    stock_vbmeta_raw: str = "",
    testkey_abl_raw: str = "",
) -> dict[str, Any]:
    """Resolve and validate vbmeta_{slot} and AOSP-testkey abl.elf for .259/.358 zero-downgrade resign."""
    vb_path = Path(stock_vbmeta_raw).expanduser() if stock_vbmeta_raw else None
    if not (vb_path and vb_path.is_file()):
        meta_p = stock_boot.parent / "backup_meta.json"
        if meta_p.is_file():
            try:
                m = json.loads(meta_p.read_text(encoding="utf-8"))
                cand = Path(m.get("stock_vbmeta", ""))
                if cand.is_file():
                    vb_path = cand
            except Exception:
                pass
        if not (vb_path and vb_path.is_file()):
            for nm in (f"vbmeta_{slot}.img", "vbmeta_a.img", "vbmeta.img"):
                c = stock_boot.parent / nm
                if c.is_file():
                    vb_path = c
                    break

    abl_path = Path(testkey_abl_raw).expanduser() if testkey_abl_raw else None
    auto_abl: Path | None = None
    if not (abl_path and abl_path.is_file()):
        dirs = [stock_boot.parent, work_dir]
        if firehose_path:
            dirs.insert(0, Path(firehose_path).expanduser().parent)
        auto_abl = _find_local_testkey_abl(dirs)
        if auto_abl is not None:
            abl_path = auto_abl

    abl_ok = False
    abl_msg = ""
    if abl_path and abl_path.is_file():
        try:
            diag_mod = _load_script_mod("elden_avb_diag_gui", "elden_avb_downgrade_diag.py")
            info = diag_mod.inspect_abl_image(abl_path)
            key_sha1 = info.get("avb_key_sha1")
            ln = abl_path.name.lower()
            if info.get("linuxloader_found") and key_sha1 == wiz.AOSP_TESTKEY_PUB_SHA1:
                abl_ok = True
                abl_msg = f"绿锁引导核验通过（{abl_path.name} · AOSP testkey {wiz.AOSP_TESTKEY_PUB_SHA1[:12]}…）"
            elif ln.endswith(".x"):
                abl_msg = (
                    "所选文件是联想加密的 .x 固件，不能直接改名使用；"
                    "请选用未加密的旧版 .073/.096/.138 绿锁 abl.elf / abl.img（约 1 MB）。"
                )
            elif not info.get("linuxloader_found"):
                if (
                    "firehose" in ln
                    or "devprg" in ln
                    or str(info.get("sha256") or "").startswith("a3899380")
                ):
                    abl_msg = (
                        "你选成了 9008 线刷协议引导（prog_firehose_ddr.elf / xbl_s_devprg_ns.melf），它不是开机引导 abl！"
                        "请改选旧版 .073/.096/.138 的 1 MB 绿锁 abl.elf / abl.img。"
                    )
                else:
                    abl_msg = (
                        f"所选文件（{abl_path.name}）不是有效的安卓启动引导（未找到 LinuxLoader，"
                        "可能选成了 9008 Firehose 或加密文件）；请改选旧版 .073/.096/.138 的 1 MB abl.elf / abl.img。"
                    )
            elif key_sha1 == getattr(diag_mod, "LENOVO_OEM_KEY_SHA1", "8fcb864f11f53ed11284615fb67685522085d3a2"):
                abl_msg = (
                    f"所选 {abl_path.name} 是新版 .259/.358 联想正式签名 abl（公钥 {key_sha1[:12]}…），"
                    "不能用于绿锁替换；请改选旧版 .073/.096/.138 的 AOSP testkey 版 abl.elf / abl.img。"
                )
            else:
                abl_msg = (
                    f"所选 {abl_path.name} 不是旧版绿锁引导（公钥={key_sha1 or '未知'}，"
                    f"需要 .073/.096/.138 的 AOSP testkey 版 abl.elf / abl.img）"
                )
        except Exception as exc:
            abl_msg = f"abl 校验失败：{exc}"

    return {
        "needed": True,
        "stock_vbmeta": str(vb_path) if (vb_path and vb_path.is_file()) else "",
        "testkey_abl": str(abl_path) if (abl_path and abl_path.is_file()) else "",
        "auto_found_abl": str(auto_abl) if auto_abl else "",
        "abl_ok": abl_ok,
        "abl_msg": abl_msg,
    }


def _parse_windows_usb_enum_text(text: str) -> dict[str, Any]:
    """Parse Windows pnputil / PowerShell USB enumeration output for 05c6:9008 and Lenovo 17ef:*."""
    upper = text.upper()
    if "VID_05C6&PID_9008" in upper or "VID_05C6&amp;PID_9008" in upper:
        details = "Qualcomm EDL 05c6:9008"
        for line in text.splitlines():
            ls = line.strip()
            if "9008" in ls or "QDLoader" in ls or "QUSB_BULK" in ls:
                if ":" in ls and "VID_05C6" not in ls.upper():
                    val = ls.split(":", 1)[1].strip()
                    if val:
                        details = val
                        break
        return {"connected": True, "details": details, "lenovo_normal": False}
    lenovo = "VID_17EF" in upper
    return {"connected": False, "details": "", "lenovo_normal": lenovo}


def _detect_9008_windows_setupapi() -> dict[str, Any] | None:
    """Fast (<2ms), zero-subprocess Win32 SetupAPI USB check (works with WinUSB/Zadig, libusbK, and Qualcomm COM)."""
    import ctypes
    from ctypes import wintypes

    DIGCF_PRESENT = 0x00000002
    DIGCF_ALLCLASSES = 0x00000004
    SPDRP_DEVICEDESC = 0x00000000
    SPDRP_SERVICE = 0x00000004
    SPDRP_FRIENDLYNAME = 0x0000000C
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("ClassGuid", ctypes.c_ubyte * 16),
            ("DevInst", ctypes.c_uint32),
            ("Reserved", ctypes.c_size_t),
        ]

    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiEnumDeviceInfo.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiEnumDeviceInfo.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInstanceIdW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(SP_DEVINFO_DATA),
        wintypes.LPWSTR,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    setupapi.SetupDiGetDeviceInstanceIdW.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(SP_DEVINFO_DATA),
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    setupapi.SetupDiGetDeviceRegistryPropertyW.restype = wintypes.BOOL
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

    hdev = setupapi.SetupDiGetClassDevsW(None, "USB", None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
    if not hdev or hdev == INVALID_HANDLE_VALUE:
        return None

    lenovo_normal = False
    try:
        idx = 0
        id_buf = ctypes.create_unicode_buffer(512)
        prop_buf = ctypes.create_unicode_buffer(512)
        while True:
            info = SP_DEVINFO_DATA()
            info.cbSize = ctypes.sizeof(info)
            if not setupapi.SetupDiEnumDeviceInfo(hdev, idx, ctypes.byref(info)):
                break
            idx += 1
            if not setupapi.SetupDiGetDeviceInstanceIdW(hdev, ctypes.byref(info), id_buf, len(id_buf), None):
                continue
            inst = id_buf.value.upper()
            if "VID_05C6&PID_9008" in inst:
                label = ""
                for prop_id in (SPDRP_FRIENDLYNAME, SPDRP_DEVICEDESC):
                    if setupapi.SetupDiGetDeviceRegistryPropertyW(
                        hdev,
                        ctypes.byref(info),
                        prop_id,
                        None,
                        prop_buf,
                        ctypes.sizeof(prop_buf),
                        None,
                    ):
                        val = prop_buf.value.strip()
                        if val:
                            label = val
                            break
                svc = ""
                if setupapi.SetupDiGetDeviceRegistryPropertyW(
                    hdev,
                    ctypes.byref(info),
                    SPDRP_SERVICE,
                    None,
                    prop_buf,
                    ctypes.sizeof(prop_buf),
                    None,
                ):
                    svc = prop_buf.value.strip()
                svc_l = svc.lower()
                is_winusb = svc_l in ("winusb", "libusbk", "libusb0", "usbdk")
                is_com_label = "(com" in label.lower()
                needs_winusb = (not is_winusb) if svc_l else is_com_label
                return {
                    "connected": True,
                    "details": label or "Qualcomm EDL 05c6:9008",
                    "lenovo_normal": False,
                    "driver_service": svc,
                    "needs_winusb": needs_winusb,
                }
            if "VID_17EF" in inst:
                lenovo_normal = True
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return {"connected": False, "details": "", "lenovo_normal": lenovo_normal}


def detect_9008_device() -> dict[str, Any]:
    """Read-only per-device check for Qualcomm 9008 (05c6:9008) and Lenovo normal USB (17ef:*)."""
    sys_name = platform.system()
    lenovo_normal = False
    try:
        if sys_name == "Darwin":
            res = subprocess.run(
                ["ioreg", "-p", "IOUSB", "-l", "-w", "0"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            for block in res.stdout.split("+-o "):
                bl = block.lower()
                is_qcom_vid = ('"idvendor" = 1478' in bl) or ("0x5c6" in bl)
                is_9008_pid = ('"idproduct" = 36872' in bl) or ("0x9008" in bl)
                if is_qcom_vid and is_9008_pid:
                    return {"connected": True, "details": "Qualcomm EDL 05c6:9008", "lenovo_normal": False}
                if '"idvendor" = 6127' in bl or "0x17ef" in bl:
                    lenovo_normal = True
            return {"connected": False, "details": "", "lenovo_normal": lenovo_normal}

        if sys_name == "Linux":
            usb_root = Path("/sys/bus/usb/devices")
            if usb_root.is_dir():
                for dev in usb_root.iterdir():
                    vid_f = dev / "idVendor"
                    pid_f = dev / "idProduct"
                    if vid_f.is_file() and pid_f.is_file():
                        vid = vid_f.read_text(encoding="utf-8", errors="ignore").strip().lower()
                        pid = pid_f.read_text(encoding="utf-8", errors="ignore").strip().lower()
                        if vid == "05c6" and pid == "9008":
                            return {"connected": True, "details": f"Qualcomm EDL 05c6:9008 ({dev.name})", "lenovo_normal": False}
                        if vid == "17ef":
                            lenovo_normal = True
            return {"connected": False, "details": "", "lenovo_normal": lenovo_normal}

        if sys_name == "Windows":
            # 1. Primary: native Win32 SetupAPI (<2ms, zero subprocess, works with WinUSB/Zadig & Qualcomm COM)
            try:
                api_res = _detect_9008_windows_setupapi()
                if api_res is not None:
                    return api_res
            except Exception:
                pass

            no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

            # 2. Fallback 1: native pnputil.exe (~80ms, no PowerShell cold start)
            try:
                res = subprocess.run(
                    ["pnputil", "/enum-devices", "/connected"],
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=6,
                    creationflags=no_win,
                )
                if res.returncode == 0 and res.stdout:
                    return _parse_windows_usb_enum_text(res.stdout)
            except Exception:
                pass

            # 3. Fallback 2: PowerShell (checks InstanceId directly; never fails on null FriendlyName)
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "$d = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_05C6&PID_9008' } | Select-Object -First 1; "
                    "if ($d) { $n = if ($d.FriendlyName) { $d.FriendlyName } elseif ($d.Name) { $d.Name } else { $d.InstanceId }; Write-Output ('EDL:' + $n) } else { "
                    "$l = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_17EF' } | Select-Object -First 1; "
                    "if ($l) { Write-Output 'LENOVO' } }",
                ],
                capture_output=True,
                text=True,
                errors="replace",
                timeout=8,
                creationflags=no_win,
            )
            out = res.stdout.strip()
            if out.startswith("EDL:"):
                return {"connected": True, "details": out[4:].strip() or "Qualcomm EDL 05c6:9008", "lenovo_normal": False}
            if out == "LENOVO":
                lenovo_normal = True
            return {"connected": False, "details": "", "lenovo_normal": lenovo_normal}
    except Exception:
        pass
    return {"connected": False, "details": "", "lenovo_normal": False}


def _find_bundled_windows_qcom_driver() -> Path | None:
    """Locate bundled Qualcomm WHQL-signed WinUSB 9008 driver installer inside EldenWizard-Windows-x64."""
    names = ("qcom_usb_userspace_drivers_x64.exe", "qcom_usb_userspace_drivers_arm64.exe")
    for base in (
        REPO_ROOT.parent / "drivers",
        REPO_ROOT / "drivers",
        Path(sys.executable).resolve().parent.parent / "drivers",
    ):
        if not base.is_dir():
            continue
        for nm in names:
            cand = base / nm
            if cand.is_file():
                return cand
    return None


def detect_windows_qcom_driver() -> dict[str, Any]:
    """Fast (<2ms) read-only check for Qualcomm 9008 WinUSB (qcserlib.inf) driver on Windows.

    Note: qdl.exe uses libusb/WinUSB (`qcserlib.inf` or Zadig WinUSB) and CANNOT open a 9008 device
    bound to legacy Qualcomm COM serial port drivers (`qcwdfser.inf` / `qcusbser.sys`).
    """
    if platform.system() != "Windows":
        return {"applicable": False, "installed": True, "infs": [], "legacy_com_infs": [], "bundled_installer": ""}
    bundled = _find_bundled_windows_qcom_driver()
    found_infs: list[str] = []
    legacy_infs: list[str] = []
    sys_root = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    repo_dir = sys_root / "System32" / "DriverStore" / "FileRepository"
    if repo_dir.is_dir():
        try:
            if any(repo_dir.glob("qcserlib.inf_*")):
                found_infs.append("qcserlib.inf")
        except OSError:
            pass
        for inf in ("qcwdfser.inf", "qcser.inf", "qcusbser.inf"):
            try:
                if any(repo_dir.glob(f"{inf}_*")):
                    legacy_infs.append(inf)
            except OSError:
                continue
    return {
        "applicable": True,
        "installed": bool(found_infs),
        "infs": found_infs,
        "legacy_com_infs": legacy_infs,
        "can_revert_to_com": bool(found_infs and legacy_infs),
        "bundled_installer": str(bundled) if bundled else "",
    }


def _build_windows_winusb_switch_ps1(exe_path: Path | None, log_path: Path) -> str:
    """Generate a single-UAC elevated PowerShell script that installs Qualcomm WHQL qcserlib.inf
    (if missing) and force-binds any live USB\\VID_05C6&PID_9008 device from legacy COM (qcusbser/qcwdfser)
    to WinUSB via official Win32 newdev.dll::UpdateDriverForPlugAndPlayDevicesW(INSTALLFLAG_FORCE).
    """
    exe_s = str(exe_path).replace("'", "''") if exe_path else ""
    log_s = str(log_path).replace("'", "''")
    return f"""$ErrorActionPreference = 'Continue'
$exe = '{exe_s}'
$logPath = '{log_s}'
function Write-Log([string]$m) {{ Add-Content -Path $logPath -Value $m -Encoding UTF8 }}

function Find-QcSerLibInf {{
  $repo = Join-Path $env:SystemRoot 'System32\\DriverStore\\FileRepository'
  $hit = Get-ChildItem -Path $repo -Directory -Filter 'qcserlib.inf_*' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    ForEach-Object {{ Join-Path $_.FullName 'qcserlib.inf' }} |
    Where-Object {{ Test-Path $_ }} |
    Select-Object -First 1
  if ($hit) {{ return $hit }}
  $qRoot = Join-Path $env:ProgramFiles 'Qualcomm'
  if (Test-Path $qRoot) {{
    $pfHit = Get-ChildItem -Path $qRoot -Recurse -File -Filter 'qcserlib.inf' -ErrorAction SilentlyContinue |
      Sort-Object LastWriteTime -Descending |
      Select-Object -First 1
    if ($pfHit) {{ return $pfHit.FullName }}
  }}
  return $null
}}

$inf = Find-QcSerLibInf
if (-not $inf -and $exe -and (Test-Path $exe)) {{
  Write-Log 'Installing bundled Qualcomm WHQL WinUSB 9008 driver...'
  $p = Start-Process -FilePath $exe -Wait -PassThru
  Write-Log ("Installer exit=" + $p.ExitCode)
  $inf = Find-QcSerLibInf
  if (-not $inf) {{
    $qRoot = Join-Path $env:ProgramFiles 'Qualcomm'
    $pfHit = if (Test-Path $qRoot) {{ Get-ChildItem -Path $qRoot -Recurse -File -Filter 'qcserlib.inf' -ErrorAction SilentlyContinue | Select-Object -First 1 }} else {{ $null }}
    if ($pfHit) {{
      Write-Log ("Fallback pnputil /add-driver " + $pfHit.FullName)
      & pnputil.exe /add-driver "$($pfHit.FullName)" /install 2>&1 | ForEach-Object {{ Write-Log $_ }}
      $inf = Find-QcSerLibInf
    }}
  }}
}}

if (-not $inf) {{
  Write-Log 'ERROR: qcserlib.inf not found after installation'
  exit 3
}}

if ($inf -notlike '*DriverStore*') {{
  & pnputil.exe /add-driver "$inf" /install 2>&1 | ForEach-Object {{ Write-Log $_ }}
  $ds = Find-QcSerLibInf
  if ($ds) {{ $inf = $ds }}
}}
Write-Log ("Using INF: " + $inf)

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class EldenNewDev {{
    [DllImport("newdev.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool UpdateDriverForPlugAndPlayDevicesW(
        IntPtr hwndParent,
        string HardwareId,
        string FullInfPath,
        uint InstallFlags,
        out bool bRebootRequired
    );
}}
"@

$reboot = $false
$ok = [EldenNewDev]::UpdateDriverForPlugAndPlayDevicesW([IntPtr]::Zero, 'USB\\VID_05C6&PID_9008', $inf, 1, [ref]$reboot)
$err = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error()
$errHex = ([BitConverter]::ToUInt32([BitConverter]::GetBytes([int]$err), 0)).ToString('X8')
Write-Log ("ForceBind USB\\VID_05C6&PID_9008 ok=$ok err=0x$errHex reboot=$reboot")

if (-not $ok -and $errHex -ne 'E000020B') {{
  $dev = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
    Where-Object {{ $_.InstanceId -match 'VID_05C6&PID_9008' }} |
    Select-Object -First 1
  if ($dev) {{
    $hwids = (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName 'DEVPKEY_Device_HardwareIds' -ErrorAction SilentlyContinue).Data
    foreach ($hid in @($hwids)) {{
      if ($hid -and ($hid -match 'VID_05C6&PID_9008')) {{
        $ok2 = [EldenNewDev]::UpdateDriverForPlugAndPlayDevicesW([IntPtr]::Zero, [string]$hid, $inf, 1, [ref]$reboot)
        $err2 = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error()
        $err2Hex = ([BitConverter]::ToUInt32([BitConverter]::GetBytes([int]$err2), 0)).ToString('X8')
        Write-Log ("Retry HWID=$hid ok=$ok2 err=0x$err2Hex")
        if ($ok2) {{ $ok = $true; break }}
      }}
    }}
  }}
}}
exit 0
"""


def _build_windows_com_revert_ps1(log_path: Path) -> str:
    """Generate a single-UAC elevated PowerShell script that reverts USB\\VID_05C6&PID_9008 from WinUSB
    (qcserlib.inf) back to the user's existing legacy COM 9008 driver (qcwdfser.inf / qcusbser.inf).

    Uses locale-independent blank-line block matching on `pnputil /enum-drivers` (never hardcodes oemXX.inf
    or English-only labels) and removes ONLY qcserlib.inf from DriverStore so even if the tablet has already
    rebooted/disconnected, the next 9008 connection automatically binds the original COM driver.
    """
    log_s = str(log_path).replace("'", "''")
    return f"""$ErrorActionPreference = 'Continue'
$logPath = '{log_s}'
function Write-Log([string]$m) {{ Add-Content -Path $logPath -Value $m -Encoding UTF8 }}

function Find-LegacyComInf {{
  $repo = Join-Path $env:SystemRoot 'System32\\DriverStore\\FileRepository'
  foreach ($pat in @('qcwdfser.inf_*', 'qcser.inf_*', 'qcusbser.inf_*')) {{
    $hit = Get-ChildItem -Path $repo -Directory -Filter $pat -ErrorAction SilentlyContinue |
      Sort-Object LastWriteTime -Descending |
      ForEach-Object {{ Get-ChildItem -Path $_.FullName -File -Filter '*.inf' -ErrorAction SilentlyContinue }} |
      Select-Object -First 1
    if ($hit) {{ return $hit.FullName }}
  }}
  return $null
}}

$comInf = Find-LegacyComInf
if ($comInf) {{
  Write-Log ("Found legacy COM INF: " + $comInf)
}} else {{
  Write-Log 'No named qc*ser INF matched; will remove qcserlib.inf and trigger pnputil /scan-devices for OS re-bind'
}}

# 1. Locale-independently locate all published oemXX.inf entries for qcserlib.inf and remove them
$enumText = (& pnputil.exe /enum-drivers 2>&1 | Out-String)
$blocks = ($enumText -replace "`r`n", "`n") -split "`n`n+"
$removed = 0
foreach ($blk in $blocks) {{
  if ($blk -match '(?i)\\bqcserlib\\.inf\\b' -and $blk -match '(?i)\\b(oem\\d+\\.inf)\\b') {{
    $oemName = $Matches[1]
    Write-Log ("Deleting published WinUSB driver: " + $oemName)
    & pnputil.exe /delete-driver $oemName /uninstall /force 2>&1 | ForEach-Object {{ Write-Log $_ }}
    $removed++
  }}
}}
Write-Log ("Removed qcserlib published count=" + $removed)

# 2. If a 9008 tablet is currently plugged in and legacy COM INF was located, force-bind it immediately
if ($comInf) {{
  Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class EldenRevertNewDev {{
    [DllImport("newdev.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool UpdateDriverForPlugAndPlayDevicesW(
        IntPtr hwndParent,
        string HardwareId,
        string FullInfPath,
        uint InstallFlags,
        out bool bRebootRequired
    );
}}
"@
  $reboot = $false
  $ok = [EldenRevertNewDev]::UpdateDriverForPlugAndPlayDevicesW([IntPtr]::Zero, 'USB\\VID_05C6&PID_9008', $comInf, 1, [ref]$reboot)
  $err = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error()
  $errHex = ([BitConverter]::ToUInt32([BitConverter]::GetBytes([int]$err), 0)).ToString('X8')
  Write-Log ("ForceBind COM ok=$ok err=0x$errHex reboot=$reboot")
}}

& pnputil.exe /scan-devices 2>&1 | ForEach-Object {{ Write-Log $_ }}
exit 0
"""


def revert_windows_qcom_driver(*, allow_without_named_inf: bool = False) -> dict[str, Any]:
    """One-click revert 9008 WinUSB (qcserlib.inf) back to the PC's existing Qualcomm COM driver (for 刷机匣/QFIL)."""
    if platform.system() != "Windows":
        raise RuntimeError("仅 Windows 系统需要切换 9008 驱动。")
    drv_before = detect_windows_qcom_driver()
    if not drv_before.get("legacy_com_infs") and not allow_without_named_inf:
        raise RuntimeError("未在本机检测到原有 COM 串口 9008 驱动（qcwdfser/qcser/qcusbser），无需回退。")
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    with tempfile.TemporaryDirectory(prefix="elden-win-revert-") as td:
        td_p = Path(td)
        ps1 = td_p / "revert_9008_com.ps1"
        log_p = td_p / "revert_9008_com.log"
        ps1.write_text(_build_windows_com_revert_ps1(log_p), encoding="utf-8-sig")
        ps1_s = str(ps1).replace("'", "''")
        run_ps = (
            f"$p = Start-Process -FilePath 'powershell.exe' "
            f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File','{ps1_s}' "
            f"-Verb RunAs -Wait -PassThru; exit $p.ExitCode"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", run_ps],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
            creationflags=no_win,
        )
        diag_log = log_p.read_text(encoding="utf-8", errors="replace").strip() if log_p.is_file() else ""

    if res.returncode == 1223 or "canceled by the user" in (res.stderr or "").lower():
        raise RuntimeError("已取消管理员授权，保留当前 WinUSB 驱动。")
    if res.returncode != 0:
        detail = diag_log.splitlines()[-1] if diag_log else res.stderr.strip()
        raise RuntimeError(f"切回 COM 9008 驱动未成功（退出码 {res.returncode}）。{detail}")

    status = detect_windows_qcom_driver()
    edl_after = detect_9008_device()
    return {
        "ok": True,
        "driver": status,
        "edl": edl_after,
        "diag": diag_log,
        "message": "已切回原传统 COM 9008 驱动！即使平板已重启拔线，下次进入 9008 时刷机匣/QFIL 等工具也会自动识别 COM 口。",
    }


def install_windows_qcom_driver() -> dict[str, Any]:
    """One-click install Qualcomm WHQL WinUSB 9008 driver AND force-switch any live COM 9008 device to WinUSB in one UAC prompt."""
    if platform.system() != "Windows":
        raise RuntimeError("仅 Windows 系统需要安装高通 9008 驱动。")
    status_before = detect_windows_qcom_driver()
    edl_before = detect_9008_device()
    had_com_before = (
        bool(edl_before.get("connected") and edl_before.get("needs_winusb"))
        or (bool(status_before.get("legacy_com_infs")) and not status_before.get("installed"))
    )
    exe = _find_bundled_windows_qcom_driver()
    if not status_before["installed"] and (exe is None or not exe.is_file()):
        raise FileNotFoundError(
            "未找到内置的高通官方 9008 驱动安装包（drivers/qcom_usb_userspace_drivers_x64.exe）。"
            "请下载最新版 EldenWizard-Windows-x64.zip 完整解压后重试。"
        )
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    # 1. Verify Qualcomm Authenticode signature whenever installer will be used
    if not status_before["installed"] and exe is not None:
        exe_s = str(exe).replace("'", "''")
        sig_ps = (
            f"$s = Get-AuthenticodeSignature -FilePath '{exe_s}'; "
            "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Qualcomm') { "
            "Write-Error ('Invalid signature: ' + $s.Status); exit 2 }"
        )
        chk = subprocess.run(
            ["powershell", "-NoProfile", "-Command", sig_ps],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
            creationflags=no_win,
        )
        if chk.returncode != 0:
            raise RuntimeError(f"高通驱动数字签名校验未通过：{chk.stderr.strip() or chk.stdout.strip()}")

    # 2. Run single-UAC elevated script: install qcserlib.inf (if needed) + force-bind live 9008 to WinUSB
    with tempfile.TemporaryDirectory(prefix="elden-win-drv-") as td:
        td_p = Path(td)
        ps1 = td_p / "switch_9008_winusb.ps1"
        log_p = td_p / "switch_9008_winusb.log"
        ps1.write_text(_build_windows_winusb_switch_ps1(exe, log_p), encoding="utf-8-sig")
        ps1_s = str(ps1).replace("'", "''")
        run_ps = (
            f"$p = Start-Process -FilePath 'powershell.exe' "
            f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File','{ps1_s}' "
            f"-Verb RunAs -Wait -PassThru; exit $p.ExitCode"
        )
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", run_ps],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=180,
            creationflags=no_win,
        )
        diag_log = log_p.read_text(encoding="utf-8", errors="replace").strip() if log_p.is_file() else ""

    if res.returncode == 1223 or "canceled by the user" in (res.stderr or "").lower():
        raise RuntimeError("已取消管理员授权，未切换驱动。")

    status = detect_windows_qcom_driver()
    edl_after = detect_9008_device()
    if not status["installed"]:
        detail = diag_log.splitlines()[-1] if diag_log else res.stderr.strip()
        raise RuntimeError(f"高通官方 WinUSB 驱动安装未成功（退出码 {res.returncode}）。{detail}")

    if edl_after.get("connected") and not edl_after.get("needs_winusb"):
        msg = "一键切换成功！平板 9008 已切换为高通官方 WinUSB 驱动（未删除原刷机匣驱动，无需拔线），现在直接继续刷入即可！"
    elif edl_after.get("connected") and edl_after.get("needs_winusb"):
        svc = edl_after.get("driver_service") or "COM"
        msg = (
            f"高通 WinUSB 驱动已就绪，但当前 9008 设备仍被系统锁定在 {svc} 驱动。"
            "请先关闭刷机匣/QFIL 等软件，拔掉数据线重进一次 9008 再点本按钮即可完成切换。"
        )
    else:
        msg = "高通官方 WHQL WinUSB 9008 驱动已安装完成！让平板进入 9008 连线后即可直接备份和刷入。"
    return {
        "ok": True,
        "driver": status,
        "edl": edl_after,
        "switched_from_com": had_com_before,
        "diag": diag_log,
        "message": msg,
    }


def compute_layout_preview(
    *,
    sku_gb: int,
    preset: str,
    android_gib: int = 128,
    linux_gib: int = 96,
    shared_gib: int = 0,
) -> dict[str, Any]:
    """Clamp & calculate deterministic multi-OS storage breakdown for live GUI sliders."""
    usable = 926 if sku_gb >= 900 else (448 if sku_gb >= 512 else 210)
    min_macos = 64

    if preset == "macos-only":
        return {
            "usable_gib": usable,
            "android_gib": 0,
            "linux_gib": 0,
            "shared_gib": 0,
            "macos_gib": usable,
            "pct": {"android": 0, "linux": 0, "shared": 0, "macos": 100},
            "limits": {"android_max": 0, "linux_max": 0, "shared_max": 0},
        }

    has_linux = preset == "android-linux-macos"
    min_android = 16
    min_linux = 32 if has_linux else 0

    and_max = max(min_android, usable - min_macos - min_linux)
    and_val = max(min_android, min(int(android_gib), and_max))

    if has_linux:
        lin_max = max(min_linux, usable - min_macos - and_val)
        lin_val = max(min_linux, min(int(linux_gib), lin_max))
    else:
        lin_max = 0
        lin_val = 0

    sh_max = max(0, min(256, usable - min_macos - and_val - lin_val))
    sh_val = max(0, min(int(shared_gib), sh_max))
    mac_val = max(min_macos, usable - and_val - lin_val - sh_val)

    def _pct(v: int) -> int:
        return round(v * 100 / usable) if usable > 0 else 0

    p_and = _pct(and_val)
    p_lin = _pct(lin_val)
    p_sh = _pct(sh_val)
    p_mac = max(0, 100 - p_and - p_lin - p_sh)

    return {
        "usable_gib": usable,
        "android_gib": and_val,
        "linux_gib": lin_val,
        "shared_gib": sh_val,
        "macos_gib": mac_val,
        "pct": {"android": p_and, "linux": p_lin, "shared": p_sh, "macos": p_mac},
        "limits": {"android_max": and_max, "linux_max": lin_max, "shared_max": sh_max},
    }


def open_native_path_picker(kind: str = "file") -> dict[str, Any]:
    """Open an OS-native file or directory chooser dialog without third-party GUI toolkits."""
    sys_name = platform.system()
    try:
        if sys_name == "Darwin":
            script = (
                'POSIX path of (choose folder with prompt "请选择文件夹")'
                if kind == "dir"
                else 'POSIX path of (choose file with prompt "请选择文件")'
            )
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=120)
            if res.returncode == 0 and res.stdout.strip():
                return {"path": res.stdout.strip().rstrip("/"), "cancelled": False}
            return {"path": "", "cancelled": True}

        if sys_name == "Windows":
            if kind == "dir":
                ps = (
                    "Add-Type -AssemblyName System.Windows.Forms;"
                    "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
                    "if($d.ShowDialog() -eq 'OK'){Write-Output $d.SelectedPath}"
                )
            else:
                ps = (
                    "Add-Type -AssemblyName System.Windows.Forms;"
                    "$d = New-Object System.Windows.Forms.OpenFileDialog;"
                    "if($d.ShowDialog() -eq 'OK'){Write-Output $d.FileName}"
                )
            res = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True, timeout=120)
            if res.returncode == 0 and res.stdout.strip():
                return {"path": res.stdout.strip(), "cancelled": False}
            return {"path": "", "cancelled": True}

        if sys_name == "Linux":
            if shutil.which("zenity"):
                cmd = ["zenity", "--file-selection"] + (["--directory"] if kind == "dir" else [])
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                if res.returncode == 0 and res.stdout.strip():
                    return {"path": res.stdout.strip(), "cancelled": False}
                return {"path": "", "cancelled": True}
            if shutil.which("kdialog"):
                cmd = ["kdialog", "--getexistingdirectory" if kind == "dir" else "--getopenfilename", str(Path.home())]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                if res.returncode == 0 and res.stdout.strip():
                    return {"path": res.stdout.strip(), "cancelled": False}
                return {"path": "", "cancelled": True}
            return {"path": "", "cancelled": True, "unsupported": True}
    except Exception:
        return {"path": "", "cancelled": True, "unsupported": True}
    return {"path": "", "cancelled": True, "unsupported": True}


def open_folder_in_os(path_str: str) -> bool:
    p = Path(path_str).expanduser()
    if not p.exists():
        return False
    target = p if p.is_dir() else p.parent
    sys_name = platform.system()
    if sys_name == "Darwin":
        subprocess.Popen(["open", str(target)])
        return True
    if sys_name == "Windows":
        subprocess.Popen(["explorer", str(target)])
        return True
    if shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", str(target)])
        return True
    return False


# ---------------------------------------------------------------------------
# Background Job Runner (streams real CLI output cleanly to the GUI)
# ---------------------------------------------------------------------------

def _decode_subproc_line(raw: bytes) -> str:
    """Decode subprocess output line safely across UTF-8 and Windows GBK/GB18030 locales."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for enc in ("gb18030", "mbcs"):
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _stage_firehose_for_qdl(fh: Path, stage_dir: Path, *, dry_run: bool) -> str:
    """Copy Firehose loader to a pure-ASCII filename inside `stage_dir` so native qdl.exe never hits Chinese/ANSI path bugs."""
    if dry_run:
        return str(fh)
    stage_dir.mkdir(parents=True, exist_ok=True)
    staged = stage_dir / "prog_firehose_staged.elf"
    if fh.resolve() != staged.resolve():
        shutil.copyfile(fh, staged)
    return staged.name


class JobRecord:
    def __init__(self, job_id: str, action: str) -> None:
        self.job_id = job_id
        self.action = action
        self.status = "running"  # running | done | error | cancelled
        self.step_label = "正在初始化…"
        self.percent = 0
        self.lines: list[str] = []
        self.summary = ""
        self.error = ""
        self.out_dir = ""
        self.cancelled = False
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()

    def log(self, line: str) -> None:
        with self.lock:
            self.lines.append(line.rstrip("\r\n"))
            if len(self.lines) > 4000:
                self.lines = self.lines[-3000:]

    def set_progress(self, percent: int, label: str) -> None:
        with self.lock:
            self.percent = max(0, min(100, int(percent)))
            self.step_label = label

    def run_subproc(
        self,
        cmd: list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        dry_run: bool = False,
    ) -> None:
        rendered = " ".join(shlex.quote(str(x)) for x in cmd)
        if dry_run:
            self.log(f"[预演] {rendered}")
            return
        if self.cancelled:
            raise InterruptedError("任务已中止")
        self.log(f"$ {rendered}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        with self.lock:
            self.proc = proc
        assert proc.stdout is not None
        try:
            for raw_line in iter(proc.stdout.readline, b""):
                self.log(_decode_subproc_line(raw_line))
        finally:
            try:
                proc.stdout.close()
            except OSError:
                pass
            rc = proc.wait()
            with self.lock:
                self.proc = None
        if self.cancelled:
            raise InterruptedError("任务已中止")
        if rc != 0:
            if platform.system() == "Windows" and "qdl" in Path(str(cmd[0])).name.lower():
                with self.lock:
                    recent = "\n".join(self.lines[-30:]).lower()
                if (
                    "unable to open usb device" in recent
                    or "failed to claim usb interface" in recent
                    or "cannot open usb" in recent
                ):
                    raise RuntimeError(
                        "Windows 无法通过 WinUSB 打开高通 9008 设备（通常是因为电脑装过刷机匣/QFIL 等传统 9008 串口 COM 驱动，或被其它刷机软件占用）。"
                        "请先关闭刷机匣/QFIL 等软件，直接点上方「一键切换 WinUSB 驱动」（单次授权自动切到高通官方 WinUSB，不删原驱动、免 Zadig）后再点刷入！"
                    )
            raise RuntimeError(f"命令执行失败（退出码 {rc}）：{cmd[0]}")

    def cancel(self) -> None:
        with self.lock:
            self.cancelled = True
            proc = self.proc
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass


class WizardController:
    """Thread-safe state & job coordinator for the local GUI server."""

    def __init__(self, work_dir: Path) -> None:
        self.work_dir = work_dir.expanduser().resolve()
        self.state = wiz.WizardState.load(self.work_dir)
        self.env = wiz.detect_host_environment()
        if not self.state.firehose_path:
            fh = wiz.auto_discover_firehose()
            if fh:
                self.state.firehose_path = str(fh)
        self.jobs: dict[str, JobRecord] = {}
        self.active_job_id: str | None = None
        self.win_driver_switched_from_com: bool = False
        self.lock = threading.Lock()

    def bootstrap_payload(self) -> dict[str, Any]:
        self.env = wiz.detect_host_environment()
        win_drv = detect_windows_qcom_driver()
        win_drv["switched_from_com"] = self.win_driver_switched_from_com
        return {
            "env": self.env,
            "win_driver": win_drv,
            "state": asdict(self.state),
            "bundled_key": get_bundled_aosp_key_status(),
            "mirrors": wiz.MIRROR_PRESETS,
            "mirror_label": wiz.mirror_status_label(self.state),
            "release_tag": wiz.DEFAULT_RELEASE_TAG,
        }

    def update_state(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "slot", "unlocked_bl", "firehose_path", "stock_boot", "gpt_main0",
            "gpt_backup0", "gpt_main4", "fw_dir", "sensors_pack", "disk_img",
            "root_inventory", "tablet_ssh_host", "mirror_mode",
            "custom_mirror_prefix", "proxy_url",
        }
        with self.lock:
            for k, v in patch.items():
                if k in allowed:
                    if k == "custom_mirror_prefix":
                        v = wiz.normalize_mirror_prefix(str(v))
                    setattr(self.state, k, v)
            self.state.save()
        return asdict(self.state)

    def inspect_files(self, payload: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        gpt_raw = str(payload.get("gpt_main0") or "").strip()
        if gpt_raw:
            p = Path(gpt_raw).expanduser()
            if p.is_file():
                try:
                    ginfo = wiz.inspect_gpt_sku(p)
                    parts = ginfo.get("partitions", [])
                    names = {str(pt.get("name", "")) for pt in parts}
                    already_carved = ("macos" in names) or ("macos_esp" in names)
                    existing_systems = ["android"]
                    if "macos" in names:
                        existing_systems.append("macos")
                    if "linux_rootfs" in names:
                        existing_systems.append("linux")
                    out["gpt"] = {
                        "ok": True,
                        "sku_gb": wiz.sku_gb_from_gpt_info(ginfo),
                        "usable_gib": ginfo.get("usable_after_protected_gib"),
                        "already_carved": already_carved,
                        "existing_systems": existing_systems,
                    }
                except Exception as exc:
                    out["gpt"] = {"ok": False, "error": str(exc)}
            else:
                out["gpt"] = {"ok": False, "error": f"找不到文件：{p}"}

        boot_raw = str(payload.get("stock_boot") or "").strip()
        if boot_raw:
            p = Path(boot_raw).expanduser()
            if p.is_file():
                try:
                    rep = wiz.inspect_stock_boot(p)
                    content = classify_boot_image_content(p)
                    rescue = None
                    if not content.get("has_android_kernel"):
                        found = find_local_stock_android_boot(self.work_dir, exclude=p)
                        if found:
                            rescue = str(found)
                    out["boot"] = {
                        "ok": True,
                        "route": wiz.classify_boot_avb_route(rep),
                        "content": content,
                        "auto_found_stock_boot": rescue,
                    }
                    if out["boot"]["route"].get("needs_oem_resign"):
                        out["oem_resign"] = inspect_files_oem_resign_helper(
                            p,
                            slot=str(payload.get("slot") or self.state.slot or "a"),
                            work_dir=self.work_dir,
                            firehose_path=str(payload.get("firehose_path") or self.state.firehose_path or ""),
                            stock_vbmeta_raw=str(payload.get("stock_vbmeta") or ""),
                            testkey_abl_raw=str(payload.get("testkey_abl") or ""),
                        )
                except Exception as exc:
                    out["boot"] = {"ok": False, "error": str(exc)}
            else:
                out["boot"] = {"ok": False, "error": f"找不到文件：{p}"}

        fw_raw = str(payload.get("fw_dir") or "").strip()
        if fw_raw:
            p = Path(fw_raw).expanduser()
            if p.is_dir():
                res = subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPTS_DIR / "check_firmware_pins.py"),
                        "--fw-root", str(p),
                        "--require-video", "--require-audio",
                    ],
                    capture_output=True,
                    text=True,
                )
                sensors = p / "erhai-sensors.pack"
                if res.returncode == 0:
                    out["fw"] = {"ok": True, "sensors_pack": str(sensors) if sensors.is_file() else ""}
                else:
                    msg = (res.stderr or res.stdout).strip().splitlines()[-1:] or ["固件校验未通过"]
                    out["fw"] = {"ok": False, "error": msg[0]}
            else:
                out["fw"] = {"ok": False, "error": f"找不到目录：{p}"}
        return out

    def start_job(self, action: str, cfg: dict[str, Any]) -> str:
        with self.lock:
            if self.active_job_id and self.jobs[self.active_job_id].status == "running":
                raise RuntimeError("当前已有任务正在执行，请等待完成或先点击中止。")
            job_id = uuid.uuid4().hex[:12]
            job = JobRecord(job_id, action)
            self.jobs[job_id] = job
            self.active_job_id = job_id

        # Persist user-entered paths into WizardState
        self.update_state({
            "slot": cfg.get("slot", self.state.slot),
            "unlocked_bl": bool(cfg.get("unlocked_bl", self.state.unlocked_bl)),
            "firehose_path": cfg.get("firehose_path", self.state.firehose_path),
            "stock_boot": cfg.get("stock_boot", self.state.stock_boot),
            "gpt_main0": cfg.get("gpt_main0", self.state.gpt_main0),
            "gpt_backup0": cfg.get("gpt_backup0", self.state.gpt_backup0),
            "gpt_main4": cfg.get("gpt_main4", self.state.gpt_main4),
            "fw_dir": cfg.get("fw_dir", self.state.fw_dir),
            "sensors_pack": cfg.get("sensors_pack", self.state.sensors_pack),
            "disk_img": cfg.get("disk_img", self.state.disk_img),
            "root_inventory": cfg.get("root_inventory", self.state.root_inventory),
            "tablet_ssh_host": cfg.get("ssh_host", self.state.tablet_ssh_host),
        })

        t = threading.Thread(target=self._run_job_thread, args=(job, cfg), daemon=True)
        t.start()
        return job_id

    def _run_job_thread(self, job: JobRecord, cfg: dict[str, Any]) -> None:
        dry_run = bool(cfg.get("dry_run", False))
        try:
            if job.action == "backup_9008":
                self._exec_backup_9008(job, cfg, dry_run=dry_run)
            elif job.action == "tablet_installer":
                self._exec_tablet_installer(job, cfg, dry_run=dry_run)
            elif job.action == "pc_install":
                self._exec_pc_install(job, cfg, dry_run=dry_run)
            elif job.action == "update_macos":
                self._exec_update_macos(job, cfg, dry_run=dry_run)
            elif job.action == "restore_android":
                self._exec_restore_android(job, cfg, dry_run=dry_run)
            elif job.action == "sync_toolkit":
                self._exec_sync_toolkit(job, cfg, dry_run=dry_run)
            elif job.action == "blackbox_logs":
                self._exec_blackbox_logs(job, cfg, dry_run=dry_run)
            else:
                raise ValueError(f"未知任务类型：{job.action}")
            job.set_progress(100, "全部步骤已完成")
            job.status = "done"
        except InterruptedError:
            job.status = "cancelled"
        except Exception as exc:
            job.error = str(exc)
            job.log(f"ERROR: {exc}")
            job.status = "error"

    def _require_path(self, raw: str, label: str, *, dry_run: bool, is_dir: bool = False) -> Path:
        if not raw:
            if dry_run:
                return Path(f"/tmp/dry-run-{label}")
            raise ValueError(f"请先指定{label}。")
        p = Path(raw).expanduser().resolve()
        if not dry_run:
            if is_dir and not p.is_dir():
                raise FileNotFoundError(f"找不到{label}目录：{p}")
            if not is_dir and not p.is_file():
                raise FileNotFoundError(f"找不到{label}文件：{p}")
        return p

    def _exec_backup_9008(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        fh = self._require_path(cfg.get("firehose_path", ""), "Firehose 引导文件", dry_run=dry_run)
        slot = cfg.get("slot", "a")
        ts = time.strftime("%Y%m%d-%H%M%S")
        bdir = self.work_dir / "backups" / ts
        if not dry_run:
            bdir.mkdir(parents=True, exist_ok=True)
        gpt0 = bdir / "gpt_main0.bin"
        gpt4 = bdir / "gpt_main4.bin"
        gpt0_bak = bdir / "gpt_backup0.bin"
        boot_dst = bdir / f"boot_{slot}.img"

        qdl_bin = _resolve_qdl_executable()
        fh_arg = _stage_firehose_for_qdl(fh, bdir, dry_run=dry_run)
        qdl_cwd = None if dry_run else bdir
        job.set_progress(25, "步骤 1/2：只读备份 LUN0 与 LUN4 主分区表…")
        try:
            job.run_subproc(
                [qdl_bin, "-R", "-s", "ufs", fh_arg, "read", "0/0+6", gpt0.name if qdl_cwd else str(gpt0), "read", "4/0+6", gpt4.name if qdl_cwd else str(gpt4)],
                cwd=qdl_cwd,
                dry_run=dry_run,
            )

            file_cfg = tomllib.loads(wiz.DEFAULT_CONFIG.read_text(encoding="utf-8"))
            boot_lba = int(file_cfg["partitions"]["allowed_targets"]["boot_a"]["start_sector"])
            boot_cnt = int(file_cfg["partitions"]["allowed_targets"]["boot_a"]["num_sectors"])
            bak_lba = 123871227
            other_slot = "b" if slot == "a" else "a"
            other_boot_lba: int | None = None
            other_head = bdir / f"boot_{other_slot}_head.bin"
            vbmeta_geom: tuple[int, int] | None = None
            abl_geom: tuple[int, int] | None = None
            vbmeta_dst = bdir / f"vbmeta_{slot}.img"
            abl_dst = bdir / f"stock_abl_{slot}.elf"
            if not dry_run and gpt0.is_file():
                ginfo = wiz.inspect_gpt_sku(gpt0)
                bak_lba = int(ginfo["backup_lba"]) - 4
                if gpt4.is_file():
                    prep_spec = importlib.util.spec_from_file_location("elden_installer_prep_gui", SCRIPTS_DIR / "elden-installer-prep.py")
                    if prep_spec and prep_spec.loader:
                        prep_mod = importlib.util.module_from_spec(prep_spec)
                        prep_spec.loader.exec_module(prep_mod)
                        try:
                            detected_slot = prep_mod.detect_active_boot_slot_from_gpt4(gpt4)
                            if detected_slot != slot:
                                job.log(f"检测到平板当前活动槽位为 _{detected_slot}（而非 _{slot}），已自动切换备份与刷写目标为 boot_{detected_slot}。")
                                slot = detected_slot
                                other_slot = "b" if slot == "a" else "a"
                                boot_dst = bdir / f"boot_{slot}.img"
                                other_head = bdir / f"boot_{other_slot}_head.bin"
                                vbmeta_dst = bdir / f"vbmeta_{slot}.img"
                                abl_dst = bdir / f"stock_abl_{slot}.elf"
                            _, _, boot_lba, boot_cnt = prep_mod._resolve_boot_slot_geometry(file_cfg, slot=slot, gpt4=gpt4)
                            _, _, other_boot_lba, _ = prep_mod._resolve_boot_slot_geometry(file_cfg, slot=other_slot, gpt4=gpt4)
                        except Exception as exc:
                            job.log(f"LUN4 槽位自动识别回退至 boot_{slot}：{exc}")
                    vbmeta_geom = _extract_lun4_part_lba(gpt4, f"vbmeta_{slot}")
                    abl_geom = _extract_lun4_part_lba(gpt4, f"abl_{slot}")

            job.set_progress(65, f"步骤 2/2：只读备份尾部分区表、boot_{slot}.img 与校验分区（保持 9008 不重启）…")
            read2_cmd = [
                qdl_bin, "-R", "-s", "ufs", fh_arg,
                "read", f"0/{bak_lba}+5", gpt0_bak.name if qdl_cwd else str(gpt0_bak),
                "read", f"4/{boot_lba}+{boot_cnt}", boot_dst.name if qdl_cwd else str(boot_dst),
            ]
            if not dry_run and other_boot_lba is not None:
                read2_cmd.extend(["read", f"4/{other_boot_lba}+1", other_head.name])
            if not dry_run and vbmeta_geom is not None:
                read2_cmd.extend(["read", f"4/{vbmeta_geom[0]}+{vbmeta_geom[1]}", vbmeta_dst.name])
            if not dry_run and abl_geom is not None:
                read2_cmd.extend(["read", f"4/{abl_geom[0]}+{abl_geom[1]}", abl_dst.name])
            job.run_subproc(read2_cmd, cwd=qdl_cwd, dry_run=dry_run)
        finally:
            if not dry_run:
                (bdir / "prog_firehose_staged.elf").unlink(missing_ok=True)
        if not dry_run:
            inactive_empty = False
            if other_head.is_file():
                hdr = other_head.read_bytes()
                ksize = struct.unpack_from("<I", hdr, 8)[0] if len(hdr) >= 16 else 0
                inactive_empty = not (len(hdr) >= 64 and hdr[:8] == b"ANDROID!" and ksize > 0)
                if inactive_empty:
                    job.log(f"检测到备用槽位 boot_{other_slot} 为空（全新未 OTA 机型常见）；后续 6 秒刷入将自动补种原厂安卓内核至 boot_{other_slot} 以保障双/三系统。")
            (bdir / "backup_meta.json").write_text(
                json.dumps(
                    {
                        "active_slot": slot,
                        "other_slot": other_slot,
                        "inactive_boot_empty": inactive_empty,
                        "stock_vbmeta": str(vbmeta_dst) if vbmeta_dst.is_file() else "",
                        "stock_abl": str(abl_dst) if abl_dst.is_file() else "",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            self.update_state({
                "gpt_main0": str(gpt0),
                "gpt_backup0": str(gpt0_bak),
                "gpt_main4": str(gpt4),
                "stock_boot": str(boot_dst),
                "slot": slot,
            })
            self.state.backup_dir = str(bdir)
            self.state.mark_step("backup_done")
        job.out_dir = str(bdir)
        job.summary = f"{'[预演] ' if dry_run else ''}原厂关键备份已保存并自动填入表单：{bdir}"

    def _exec_tablet_installer(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        slot = cfg.get("slot", "a")
        unlocked = bool(cfg.get("unlocked_bl", False))
        gpt4 = Path(cfg["gpt_main4"]).expanduser().resolve() if cfg.get("gpt_main4") else None
        raw_fh = str(cfg.get("firehose_path", "") or "").strip()
        fh = self._require_path(raw_fh, "Firehose 引导文件", dry_run=dry_run) if raw_fh else None
        use_9008_unlocked = unlocked and fh is not None

        raw_boot = str(cfg.get("stock_boot", "") or "").strip()
        if unlocked and not raw_boot:
            stock_boot: Path | None = None
        else:
            stock_boot = self._require_path(raw_boot, f"原厂 boot_{slot}.img", dry_run=dry_run)

        # Auto-detect whether inactive LUN4 boot slot was empty (brand-new never-OTA'd factory tablet).
        # Applies to BOTH locked BL and unlocked BL when flashing active boot_{slot} via 9008!
        seed_inactive = False
        if (
            not dry_run
            and (not unlocked or use_9008_unlocked)
            and gpt4 is not None
            and gpt4.is_file()
            and stock_boot is not None
            and stock_boot.is_file()
        ):
            meta_p = stock_boot.parent / "backup_meta.json"
            if meta_p.is_file():
                try:
                    bmeta = json.loads(meta_p.read_text(encoding="utf-8"))
                    if bmeta.get("inactive_boot_empty") and classify_boot_image_content(stock_boot).get("kind") == "stock_android":
                        seed_inactive = True
                        job.log(f"备用槽位为空，本次 6 秒刷入将同步把原厂安卓内核写入备用槽位 boot_{bmeta.get('other_slot', 'b')}。")
                except Exception:
                    pass

        job.set_progress(20, "步骤 1/4：获取并校验平板 3K 触控安装器镜像…")
        installer_img = wiz.ensure_on_device_installer_image(self.state, dry_run=dry_run)
        job.log(f"安装器镜像就绪：{installer_img}")

        if unlocked:
            job.set_progress(40, "步骤 2/4：校验内置公开 AOSP 密钥（TB322FC 解锁 BL 同样需要标准 AVB 页脚）…")
            avb_key = wiz.ensure_aosp_testkey(self.state, dry_run=dry_run)
            if avb_key:
                job.log(f"已解锁 BL 将补齐标准 AVB 页脚（使用内置公开 AOSP 密钥：{avb_key}）")
        else:
            job.set_progress(40, "步骤 2/4：校验内置公开 AOSP 绿锁密钥…")
            avb_key = wiz.ensure_aosp_testkey(self.state, dry_run=dry_run)
            if avb_key:
                job.log(f"使用公开 AOSP 密钥：{avb_key}")

        prep_dir = self.work_dir / f"installer-prep-{slot}"
        needs_oem_resign = False
        if not dry_run and not unlocked and stock_boot is not None and stock_boot.is_file():
            try:
                boot_route = wiz.classify_boot_avb_route(wiz.inspect_stock_boot(stock_boot))
                needs_oem_resign = bool(boot_route.get("needs_oem_resign"))
            except Exception:
                needs_oem_resign = False

        if needs_oem_resign:
            assert stock_boot is not None
            job.set_progress(55, "步骤 3/4：检测到 ZUXOS .259/.358 联想签名，正在自动生成免降级三分区绿锁替换链…")
            oem_info = inspect_files_oem_resign_helper(
                stock_boot,
                slot=slot,
                work_dir=self.work_dir,
                firehose_path=str(fh) if fh else "",
                stock_vbmeta_raw=str(cfg.get("stock_vbmeta") or ""),
                testkey_abl_raw=str(cfg.get("testkey_abl") or ""),
            )
            if not oem_info["stock_vbmeta"]:
                raise ValueError("未找到本机 vbmeta 备份（请先在步骤 2 执行一次「一键只读备份」，或手动选取 vbmeta_a.img）。")
            if not oem_info["testkey_abl"] or not oem_info["abl_ok"]:
                raise ValueError(oem_info["abl_msg"] or "请先在步骤 2 选取旧版绿锁引导 abl.elf（来自 .073/.096/.138，QQ 群文件可下）。")
            if gpt4 is None or not gpt4.is_file():
                raise ValueError("免降级替换签名链需要 gpt_main4.bin（步骤 2 一键备份会自动生成）。")
            resign_mod = _load_script_mod("elden_resign_chain_gui", "elden_resign_testkey_chain.py")
            prep_dir.mkdir(parents=True, exist_ok=True)
            manifest = resign_mod.build_testkey_chain_bundle(
                stock_vbmeta=Path(oem_info["stock_vbmeta"]),
                stock_boot=stock_boot,
                testkey_abl=Path(oem_info["testkey_abl"]),
                avb_key=avb_key,
                out_dir=prep_dir,
                raw_esp_boot=installer_img,
                gpt4=gpt4,
                slot=slot,
            )
            # Stage original backups beside restore_stock_lun4.xml for instant 1-click rollback
            shutil.copyfile(stock_boot, prep_dir / f"stock_boot_{slot}.img")
            shutil.copyfile(Path(oem_info["stock_vbmeta"]), prep_dir / f"stock_vbmeta_{slot}.img")
            meta_p = stock_boot.parent / "backup_meta.json"
            if meta_p.is_file():
                try:
                    s_abl = Path(json.loads(meta_p.read_text(encoding="utf-8")).get("stock_abl", ""))
                    if s_abl.is_file():
                        shutil.copyfile(s_abl, prep_dir / f"stock_abl_{slot}.elf")
                except Exception:
                    pass
            xml_name = manifest["qdl_xml"]["flash_xml"]
            # If inactive slot was blank, also seed stock Android kernel into inactive slot before abl_{slot}
            if seed_inactive:
                other_slot = "b" if slot == "a" else "a"
                o_geom = _extract_lun4_part_lba(gpt4, f"boot_{other_slot}")
                if o_geom is not None and o_geom[1] == 24576:
                    seed_fn = f"stock_boot_{other_slot}_seed.img"
                    shutil.copyfile(stock_boot, prep_dir / seed_fn)
                    xml_p = prep_dir / xml_name
                    seed_line = (
                        f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" '
                        f'filename="{seed_fn}" label="boot_{other_slot}" num_partition_sectors="24576" '
                        f'physical_partition_number="4" sparse="false" start_sector="{o_geom[0]}"/>\n'
                    )
                    txt = xml_p.read_text(encoding="utf-8")
                    idx = txt.find(f'label="abl_{slot}"')
                    if idx > 0:
                        line_start = txt.rfind("\n", 0, idx) + 1
                        xml_p.write_text(txt[:line_start] + seed_line + txt[line_start:], encoding="utf-8")
            job.log(f"免降级三分区绿锁替换链生成并通过核验（含回退清单 restore_stock_lun4.xml）：{prep_dir}")
            job.out_dir = str(prep_dir)
        else:
            if use_9008_unlocked:
                job.set_progress(60, "步骤 3/4：为已解锁 BL 生成带标准 AVB 页脚的 96 MB 安装器与单分区刷机清单…")
            elif unlocked:
                job.set_progress(60, "步骤 3/4：生成带标准 AVB 页脚的 96 MB 安装器镜像（未选 9008 引导，不写入平板）…")
            else:
                job.set_progress(60, "步骤 3/4：为触控安装器生成绿锁签名与单分区刷机清单…")
            prep_cmd = wiz.build_installer_prep_cmd(
                installer_img=installer_img,
                out_dir=prep_dir,
                stock_boot=stock_boot,
                avb_key=avb_key,
                unlocked_bl=unlocked,
                flash_via_9008=unlocked,
                slot=slot,
                gpt4=gpt4 if (slot == "b" or seed_inactive) else None,
                seed_inactive_boot=seed_inactive,
            )
            job.run_subproc(prep_cmd, dry_run=dry_run)

            if unlocked and not use_9008_unlocked:
                signed_unlocked = prep_dir / "elden-installer-unlocked.img"
                job.out_dir = str(prep_dir)
                job.summary = (
                    "未选取高通 9008 引导文件，已为你生成带标准 AVB 页脚的 96 MB 安装器镜像（尚未写入平板）。"
                    "如需在向导内一键 6 秒直刷，请返回上一步选取 prog_firehose_ddr.elf 并连接 9008；"
                    f"或手动让平板进入 Fastboot 模式执行：fastboot set_active {slot} && fastboot boot \"{signed_unlocked}\" "
                    f"（或 fastboot flash boot_{slot} \"{signed_unlocked}\" && fastboot reboot）。"
                )
                return

            job.out_dir = str(prep_dir)
            xml_name = f"flash_installer_boot_{slot}.xml"
            if not dry_run and not (prep_dir / xml_name).is_file():
                xml_name = "flash_installer_boot_a.xml"

        qdl_bin = _resolve_qdl_executable()
        if fh is None or (not self.env["tools"].get("qdl") and not Path(qdl_bin).is_file()):
            job.summary = f"安装器与刷机 XML 已备妥在 {prep_dir}（本机未检测到 qdl 或 Firehose，未执行刷写）。"
            return

        job.set_progress(80, "步骤 4/4：执行 9008 模拟干跑（qdl -n）与 6 秒刷入…")
        fh_arg = _stage_firehose_for_qdl(fh, prep_dir, dry_run=dry_run)
        job.run_subproc([qdl_bin, "-n", "-s", "ufs", fh_arg, xml_name], cwd=prep_dir, dry_run=dry_run)
        if dry_run:
            job.run_subproc([qdl_bin, "-s", "ufs", fh_arg, xml_name], cwd=prep_dir, dry_run=True)
            job.summary = "[预演完成] 全流程参数与命令校验通过，未对平板写入任何数据。"
            return

        if not cfg.get("confirm_flash"):
            job.summary = f"模拟干跑通过！触控安装器与刷机清单保存在：{prep_dir}"
            return

        job.run_subproc([qdl_bin, "-s", "ufs", fh_arg, xml_name], cwd=prep_dir, dry_run=False)
        job.summary = "刷入完成！平板重启约 16 秒后将直接进入 3K 触控安装界面，在屏幕上选择系统组合与比例、连 Wi-Fi 即可全自动完成安装。"

    def _exec_pc_install(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        if not self.env["supported_host"] and not dry_run:
            raise RuntimeError("电脑端全量组装仅支持 Mac 或 Linux/WSL2；Windows 用户请回到第 1 步选择「平板 3K 触控安装器（6 秒刷入）」。")
        missing = list(self.env["missing_pack"])
        if self.env["os"] == "Linux":
            missing.extend(self.env["missing_assemble"])
        if missing and not dry_run:
            raise RuntimeError(f"缺少组装或打包工具 {', '.join(missing)}。请先执行 {self.env['install_hint']}")

        preset = cfg.get("preset", "android-macos")
        is_mb = preset != "macos-only"
        slot = cfg.get("slot", "a")
        unlocked = bool(cfg.get("unlocked_bl", False))
        gpt_main0 = self._require_path(cfg.get("gpt_main0", ""), "gpt_main0.bin", dry_run=dry_run)
        stock_boot = self._require_path(cfg.get("stock_boot", ""), f"boot_{slot}.img", dry_run=dry_run)
        fw_dir = self._require_path(cfg.get("fw_dir", ""), "本机 10 固件目录", dry_run=dry_run, is_dir=True)
        gpt4 = Path(cfg["gpt_main4"]).expanduser().resolve() if (slot == "b" and cfg.get("gpt_main4")) else None
        sensors = Path(cfg["sensors_pack"]).expanduser().resolve() if cfg.get("sensors_pack") else None
        fh = Path(cfg["firehose_path"]).expanduser().resolve() if cfg.get("firehose_path") else None

        job.set_progress(10, "步骤 1/6：校验固件与准备预构建包/内置密钥…")
        if not dry_run:
            job.run_subproc([
                sys.executable, str(SCRIPTS_DIR / "check_firmware_pins.py"),
                "--fw-root", str(fw_dir), "--require-video", "--require-audio",
            ])
        prebuilt_dir = wiz.ensure_prebuilt_archives(self.state, dry_run=dry_run)
        upstream_dir = wiz.ensure_patched_upstream(self.state, dry_run=dry_run)
        avb_key = None if unlocked else wiz.ensure_aosp_testkey(self.state, dry_run=dry_run)

        job.set_progress(25, "步骤 2/6：按自定义比例规划安全分区表…")
        plan_dir = self.work_dir / f"plan-{preset}"
        if not dry_run:
            plan_dir.mkdir(parents=True, exist_ok=True)
        android_gib = int(cfg.get("android_gib", 128)) if is_mb else None
        linux_gib = int(cfg.get("linux_gib", 96)) if preset == "android-linux-macos" else None
        shared_gib = int(cfg.get("shared_gib", 0)) if is_mb else 0

        if is_mb:
            plan_cmd = [
                sys.executable, str(SCRIPTS_DIR / "elden_multiboot.py"), "plan",
                "--preset", preset, "--gpt-main", str(gpt_main0), "--slot", slot, "--out-dir", str(plan_dir),
            ]
            if android_gib is not None:
                plan_cmd.extend(["--android-gib", str(android_gib)])
            if linux_gib is not None:
                plan_cmd.extend(["--linux-gib", str(linux_gib)])
            if shared_gib > 0:
                plan_cmd.extend(["--shared-gib", str(shared_gib)])
            if gpt4:
                plan_cmd.extend(["--gpt4", str(gpt4)])
            job.run_subproc(plan_cmd, dry_run=dry_run)
        else:
            carve_cmd = [
                sys.executable, str(SCRIPTS_DIR / "elden_gpt_carve.py"),
                "--gpt-main", str(gpt_main0), "--userdata-gib", "1", "--slot", slot, "--out-dir", str(plan_dir),
            ]
            if gpt4:
                carve_cmd.extend(["--gpt4", str(gpt4)])
            job.run_subproc(carve_cmd, dry_run=dry_run)

        sku_gb = int(cfg.get("sku_gb", 512))
        disk_size_mib = 458472 if sku_gb == 512 else (946609 if sku_gb >= 900 else 214415)
        part_sectors: int | None = None
        layout_json = plan_dir / "layout_summary.json"
        if not dry_run and layout_json.is_file():
            lay = json.loads(layout_json.read_text(encoding="utf-8"))
            mac_part = lay.get("by_name", {}).get("macos") or lay.get("macos") or {}
            if mac_part.get("macos_disk_size_mib"):
                disk_size_mib = int(mac_part["macos_disk_size_mib"])
            if mac_part.get("num_sectors"):
                part_sectors = int(mac_part["num_sectors"])

        job.set_progress(45, "步骤 3/6：组装 macOS 系统盘与 BOOT.BIN…")
        asm_work = self.work_dir / f"assemble-{preset}"
        asm_cmd = wiz.build_assemble_cmd(
            host_os=self.env["os"],
            prebuilt_dir=prebuilt_dir,
            upstream_dir=upstream_dir,
            fw_dir=fw_dir,
            work_dir=asm_work,
            profile=self.state.profile,
            disk_size_mib=disk_size_mib,
            sensors_pack=sensors,
            user=cfg.get("mac_user", "y700"),
            password=cfg.get("mac_pass", "123456"),
            gpu_ws_reserve_mib=1024 if str(cfg.get("ram_gb")) == "12" else None,
            use_sudo=False,
            dry_run=dry_run,
        )
        job.run_subproc(asm_cmd, env=wiz.build_network_env(self.state), dry_run=dry_run)

        disk_img = asm_work / "volumes/disk.img"
        boot_bin = asm_work / "release/BOOT.BIN"
        raw_esp_boot = asm_work / "release/boot-elden-esp-raw.img"
        unixnu_efi = asm_work / "out/UniXNU.efi"

        job.set_progress(68, "步骤 4/6：打包 Stage 2B 稀疏镜像与多系统引导…")
        sparse_dir = self.work_dir / f"stage2b-{preset}"
        s2b_cmd = wiz.build_stage2b_cmd(
            work_dir=sparse_dir,
            boot_bin=boot_bin,
            unixnu_efi=unixnu_efi,
            profile=self.state.profile,
            disk_img=disk_img,
            partition_sectors=part_sectors,
            raw_esp_boot=None if is_mb else raw_esp_boot,
            stock_boot=None if is_mb else stock_boot,
            avb_key=None if is_mb else avb_key,
            unlocked_bl=unlocked,
            sensors_pack=sensors,
        )
        job.run_subproc(s2b_cmd, dry_run=dry_run)

        if is_mb:
            bundle_dir = self.work_dir / f"bundle-{preset}"
            touch_fw = next((c for c in (fw_dir / "novatek_ts_csot_3k_fw.bin", fw_dir / "novatek/novatek_ts_csot_3k_fw.bin") if c.is_file()), None)
            mb_cmd = wiz.build_multiboot_stage_cmd(
                preset=preset,
                gpt_main0=gpt_main0,
                prebuilt_boot_archive=prebuilt_dir / "elden-prebuilt-boot.tar.zst",
                out_dir=bundle_dir,
                android_boot=stock_boot,
                avb_key=avb_key,
                unlocked_bl=unlocked,
                boot_bin=boot_bin,
                identity_bin=sparse_dir / "IDENTITY.BIN",
                sensors_pack=sensors,
                touch_fw=touch_fw,
                android_gib=android_gib,
                linux_gib=linux_gib,
                shared_gib=shared_gib,
                slot=slot,
                gpt4=gpt4,
                lang="zh",
                build_esp_fat=True,
            )
            if not dry_run:
                wiz.copy_multiboot_store(sparse_dir, bundle_dir)
            job.run_subproc(mb_cmd, dry_run=dry_run)
            flash_xmls = ["flash_gpt0_multiboot.xml", "flash_stage2b_multiboot.xml"]
            if preset == "android-linux-macos" and cfg.get("include_linux_rootfs", True):
                job.set_progress(80, "步骤 5/6：注入本机固件并打包 Linux 直刷镜像…")
                linux_arc = wiz.ensure_linux_prebuilt_archive(self.state, dry_run=dry_run)
                if dry_run:
                    job.log(f"[预演] 将打包 Linux 镜像：{linux_arc} -> {bundle_dir / 'linux_rootfs.sparse'}")
                else:
                    from multiboot.linux_packager import build_linux_ext4_sparse  # noqa: E402
                    lay_mb = json.loads((bundle_dir / "layout_summary.json").read_text(encoding="utf-8"))
                    lin_part = lay_mb["by_name"]["linux_rootfs"]
                    build_linux_ext4_sparse(
                        archive_path=linux_arc,
                        partition_sectors=int(lin_part["num_sectors"]),
                        out_sparse=bundle_dir / "linux_rootfs.sparse",
                        work_dir=self.work_dir / f"linux-stage-{preset}",
                        partlabel=str(lin_part["name"]),
                        fw_dir=fw_dir,
                        downloads_dir=self.work_dir / "downloads",
                        config_path=wiz.DEFAULT_CONFIG,
                        mirror_rewrite=lambda u: wiz.rewrite_github_url(u, self.state.mirror_mode, self.state.custom_mirror_prefix),
                    )
                flash_xmls.append("flash_linux_rootfs.xml")
            job.run_subproc(
                [sys.executable, str(SCRIPTS_DIR / "elden_multiboot.py"), "doctor", "--bundle", str(bundle_dir), "--require-user-payloads"],
                dry_run=dry_run,
            )
        else:
            bundle_dir = sparse_dir
            if not dry_run:
                for fn in ("gpt0_carved_primary.bin", "gpt0_carved_backup.bin", "flash_gpt0_carved.xml", "flash_stage2b_full.xml"):
                    src = plan_dir / fn
                    if src.is_file():
                        shutil.copy2(src, bundle_dir / fn)
            flash_xmls = ["flash_gpt0_carved.xml", "flash_stage2b_full.xml"]

        job.out_dir = str(bundle_dir)
        job.set_progress(90, "步骤 6/6：执行 9008 模拟干跑与刷写…")
        if fh is None or not self.env["tools"].get("qdl"):
            job.summary = f"离线刷机包已打包并通过体检：{bundle_dir}（本机未检测到 qdl 或 Firehose）。"
            return

        job.run_subproc(["qdl", "-n", "-s", "ufs", str(fh), *flash_xmls], cwd=bundle_dir, dry_run=dry_run)
        if dry_run or not cfg.get("confirm_flash"):
            job.run_subproc(["qdl", "-s", "ufs", str(fh), *flash_xmls], cwd=bundle_dir, dry_run=True)
            job.summary = f"[预演完成] 全量打包与干跑命令校验通过，输出目录：{bundle_dir}"
            return

        job.run_subproc(["qdl", "-s", "ufs", str(fh), *flash_xmls], cwd=bundle_dir, dry_run=False)
        job.summary = f"全部系统刷写完成！平板将自动重启进入新系统（刷机包留存于 {bundle_dir}）。"
        if is_mb:
            job.summary += "安卓分区缩小后，首次进入安卓前请先在 Recovery 执行 Format data。"

    def _exec_update_macos(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        fw_dir = self._require_path(cfg.get("fw_dir", ""), "本机固件目录", dry_run=dry_run, is_dir=True)
        disk_img = self._require_path(cfg.get("disk_img", ""), "缓存 disk.img", dry_run=dry_run)
        root_inv = self._require_path(cfg.get("root_inventory", ""), "root-inventory.json", dry_run=dry_run)

        job.set_progress(25, "步骤 1/3：获取最新预编译包与上游代码树…")
        prebuilt_dir = wiz.ensure_prebuilt_archives(self.state, dry_run=dry_run)
        upstream_dir = wiz.ensure_patched_upstream(self.state, dry_run=dry_run)

        job.set_progress(55, "步骤 2/3：增量重拼新版 BOOT.BIN（约 1 分钟）…")
        upd_work = self.work_dir / f"ota-update-{self.state.prebuilt_tag or 'latest'}"
        asm_cmd = wiz.build_assemble_cmd(
            host_os=self.env["os"],
            prebuilt_dir=prebuilt_dir,
            upstream_dir=upstream_dir,
            fw_dir=fw_dir,
            work_dir=upd_work,
            profile=self.state.profile,
            existing_disk=disk_img,
            existing_root_inventory=root_inv,
            existing_apple_trustcache=Path(self.state.apple_trustcache) if self.state.apple_trustcache else None,
            existing_desktop_collection=Path(self.state.desktop_collection) if self.state.desktop_collection else None,
            use_sudo=False,
            dry_run=dry_run,
        )
        job.run_subproc(asm_cmd, env=wiz.build_network_env(self.state), dry_run=dry_run)
        boot_bin = upd_work / "release/BOOT.BIN"
        job.out_dir = str(upd_work / "release")

        channel = cfg.get("ota_channel", "ssh")
        if channel == "local_only":
            job.summary = f"新版 BOOT.BIN 已在本地生成并通过体检：{boot_bin}"
            return

        job.set_progress(85, "步骤 3/3：推送新版到平板并写入双槽安全回滚…")
        ota_cmd = ["bash", str(SCRIPTS_DIR / "ota_push.sh"), "--profile", self.state.profile, "--boot-bin", str(boot_bin)]
        if channel == "ssh":
            ota_cmd.extend(["--host", cfg.get("ssh_host", self.state.tablet_ssh_host)])
        else:
            ota_cmd.append("--dbg3")
        if cfg.get("ota_reboot", True):
            ota_cmd.append("--reboot")
        job.run_subproc(ota_cmd, dry_run=dry_run)
        job.summary = f"{'[预演] ' if dry_run else ''}无损 OTA 更新完成（旧版自动保留，异常启动自动回滚）。"

    def _exec_restore_android(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        slot = cfg.get("slot", "a")
        stock_boot = self._require_path(cfg.get("stock_boot", ""), f"原厂 boot_{slot}.img", dry_run=dry_run)
        restore_gpt = bool(cfg.get("restore_gpt", True))
        gpt_main0 = self._require_path(cfg.get("gpt_main0", ""), "gpt_main0.bin", dry_run=dry_run) if restore_gpt else None
        gpt_bak0 = Path(cfg["gpt_backup0"]).expanduser().resolve() if (restore_gpt and cfg.get("gpt_backup0")) else None
        gpt4 = Path(cfg["gpt_main4"]).expanduser().resolve() if (slot == "b" and cfg.get("gpt_main4")) else None
        fh = self._require_path(cfg.get("firehose_path", ""), "Firehose 引导文件", dry_run=dry_run)

        if platform.system() == "Windows" or not shutil.which("bash"):
            self._exec_restore_android_python(
                job,
                slot=slot,
                stock_boot=stock_boot,
                restore_gpt=restore_gpt,
                gpt_main0=gpt_main0,
                gpt_bak0=gpt_bak0,
                gpt4=gpt4,
                fh=fh,
                dry_run=dry_run,
                confirm_flash=bool(cfg.get("confirm_flash")),
            )
            return

        allow_oem = False
        if not dry_run and stock_boot.is_file():
            route = wiz.classify_boot_avb_route(wiz.inspect_stock_boot(stock_boot))
            allow_oem = bool(route["needs_oem_resign"])

        job.set_progress(40, "步骤 1/2：执行还原模拟干跑与文件体检…")
        cmd_dry = wiz.build_restore_cmd(
            stock_boot=stock_boot,
            gpt_main0=gpt_main0,
            gpt_backup0=gpt_bak0,
            slot=slot,
            gpt4=gpt4,
            firehose=fh,
            allow_stock_oem=allow_oem,
            dry_run=True,
        )
        job.run_subproc(cmd_dry, dry_run=dry_run)
        if dry_run or not cfg.get("confirm_flash"):
            job.summary = "[预演完成] 原厂还原参数与干跑校验通过，未对平板写入任何数据。"
            return

        job.set_progress(75, "步骤 2/2：写回原厂引导与分区表并逐字节回读校验…")
        cmd_real = wiz.build_restore_cmd(
            stock_boot=stock_boot,
            gpt_main0=gpt_main0,
            gpt_backup0=gpt_bak0,
            slot=slot,
            gpt4=gpt4,
            firehose=fh,
            allow_stock_oem=allow_oem,
            dry_run=False,
        )
        job.run_subproc(cmd_real, dry_run=False)
        job.summary = "原厂安卓引导与分区表已逐字节回读校验恢复成功！平板将重启回到原厂系统。"

    def _exec_restore_android_python(
        self,
        job: JobRecord,
        *,
        slot: str,
        stock_boot: Path,
        restore_gpt: bool,
        gpt_main0: Path | None,
        gpt_bak0: Path | None,
        gpt4: Path | None,
        fh: Path,
        dry_run: bool,
        confirm_flash: bool,
    ) -> None:
        """Pure-Python + qdl cross-platform stock Android restore (zero bash dependency for Windows)."""
        qdl_bin = _resolve_qdl_executable()
        stage_dir = self.work_dir / f"restore-stage-{slot}"
        if not dry_run:
            stage_dir.mkdir(parents=True, exist_ok=True)

        boot_start = 113318
        if slot == "b":
            if gpt4 is None or (not dry_run and not gpt4.is_file()):
                raise ValueError("B 槽还原必须提供原厂 LUN4 分区表（gpt_main4.bin）。")
            if not dry_run:
                import elden_gpt_carve as egc  # noqa: E402
                binfo = egc.resolve_lun4_boot_target(slot="b", gpt4_path=gpt4)
                boot_start = int(binfo["start_sector"])

        job.set_progress(25, "步骤 1/3：校验原厂引导与分区表安全红线…")
        bak_start_lba: int | None = None
        if not dry_run:
            rep = wiz.inspect_stock_boot(stock_boot)
            if not rep.get("signature_valid") or not rep.get("payload_hash_valid"):
                raise ValueError("原厂 boot 镜像未通过 AVB 签名或载荷哈希校验，已中止还原。")
            shutil.copy2(stock_boot, stage_dir / f"boot_{slot}.img")
            if restore_gpt and gpt_main0 is not None:
                ginfo = wiz.inspect_gpt_sku(gpt_main0)
                if gpt_main0.stat().st_size < 24576:
                    raise ValueError(f"gpt_main0.bin 体积异常（{gpt_main0.stat().st_size} B < 24576 B）。")
                (stage_dir / "gpt_main0.bin").write_bytes(gpt_main0.read_bytes()[:24576])
                if gpt_bak0 is not None and gpt_bak0.is_file():
                    if gpt_bak0.stat().st_size != 20480:
                        raise ValueError(f"gpt_backup0.bin 必须为精确 20480 B（当前 {gpt_bak0.stat().st_size} B）。")
                    bak_start_lba = int(ginfo["backup_lba"]) - 4
                    shutil.copy2(gpt_bak0, stage_dir / "gpt_backup0.bin")

        xml_path = stage_dir / f"restore_boot_{slot}.xml"
        if not dry_run:
            _write_pure_python_restore_boot_xml(
                xml_path,
                boot_filename=f"boot_{slot}.img",
                boot_start_sector=boot_start,
                slot=slot,
            )
            job.run_subproc(
                [sys.executable, str(SCRIPTS_DIR / "verify_release.py"), "--config", str(wiz.DEFAULT_CONFIG), "--xml", str(xml_path), "--allow-boot-a"]
            )

        job.set_progress(55, "步骤 2/3：执行 9008 模拟干跑（qdl -n）…")
        fh_arg = _stage_firehose_for_qdl(fh, stage_dir, dry_run=dry_run)
        job.run_subproc([qdl_bin, "-n", "-s", "ufs", fh_arg, str(xml_path.name)], cwd=stage_dir, dry_run=dry_run)
        if dry_run or not confirm_flash:
            job.summary = "[预演完成] Windows 纯 Python 原厂还原校验与模拟干跑通过，未写入平板。"
            return

        job.set_progress(80, "步骤 3/3：写回原厂引导与分区表并逐字节回读校验…")
        rb_boot = stage_dir / "readback_boot.img"
        qdl_ops = ["write", f"4/{boot_start}", f"boot_{slot}.img", "read", f"4/{boot_start}+24576", rb_boot.name]
        rb_gpt_main = stage_dir / "readback_gpt_main0.bin"
        rb_gpt_bak = stage_dir / "readback_gpt_backup0.bin"
        if restore_gpt and gpt_main0 is not None:
            qdl_ops.extend(["write", "0/0", "gpt_main0.bin", "read", "0/0+6", rb_gpt_main.name])
            if bak_start_lba is not None:
                qdl_ops.extend(["write", f"0/{bak_start_lba}", "gpt_backup0.bin", "read", f"0/{bak_start_lba}+5", rb_gpt_bak.name])
        job.run_subproc([qdl_bin, "-s", "ufs", fh_arg, *qdl_ops], cwd=stage_dir, dry_run=False)
        if wiz._sha256_file(rb_boot) != wiz._sha256_file(stage_dir / f"boot_{slot}.img"):
            raise RuntimeError("写回 boot 回读 SHA-256 校验不一致！")
        if restore_gpt and gpt_main0 is not None and wiz._sha256_file(rb_gpt_main) != wiz._sha256_file(stage_dir / "gpt_main0.bin"):
            raise RuntimeError("写回主分区表回读 SHA-256 校验不一致！")
        if bak_start_lba is not None and wiz._sha256_file(rb_gpt_bak) != wiz._sha256_file(stage_dir / "gpt_backup0.bin"):
            raise RuntimeError("写回尾部分区表回读 SHA-256 校验不一致！")
        job.out_dir = str(stage_dir)
        job.summary = "原厂安卓引导与分区表已通过逐字节回读校验恢复成功！"

    def _exec_sync_toolkit(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        host = cfg.get("ssh_host") or self.state.tablet_ssh_host
        job.set_progress(35, "步骤 1/2：传输配套工具脚本到平板…")
        job.run_subproc(["scp", "-q", str(REPO_ROOT / "tools/install_elden_toolkit.sh"), f"{host}:/tmp/install_elden_toolkit.sh"], dry_run=dry_run)
        app_bundle = REPO_ROOT / "tools/EldenStatus/build/EldenStatus.app"
        if app_bundle.is_dir():
            job.set_progress(75, "步骤 2/2：同步 EldenStatus.app 到平板 /Applications/…")
            job.run_subproc(["rsync", "-a", "--delete", str(app_bundle) + "/", f"{host}:/Applications/EldenStatus.app/"], dry_run=dry_run)
        job.summary = f"已将配套工具同步至 {host}。"

    def _exec_blackbox_logs(self, job: JobRecord, cfg: dict[str, Any], *, dry_run: bool) -> None:
        host = cfg.get("ssh_host") or self.state.tablet_ssh_host
        out_dir = Path.home() / "Desktop" / f"elden-blackbox-{time.strftime('%Y%m%d-%H%M%S')}"
        job.set_progress(30, "步骤 1/3：上传日志采集脚本到平板…")
        try:
            job.run_subproc(["scp", "-q", str(SCRIPTS_DIR / "collect_blackbox_logs.sh"), f"{host}:/tmp/collect_blackbox_logs.sh"], dry_run=dry_run)
        except RuntimeError as exc:
            raise RuntimeError(
                f"无法通过 SSH 连接平板（{host}）。「拉取黑匣子日志」仅用于已装好 macOS 且平板开机连上同一 Wi-Fi 后排错；"
                "如果你当前正在 9008 刷机或尚未装好 macOS，无需使用此功能，请点左下角「返回上一步」继续刷机。"
                f"（原始错误：{exc}）"
            ) from exc
        job.set_progress(65, "步骤 2/3：在平板上打包黑匣子排错日志…")
        job.run_subproc(["ssh", host, "sudo bash /tmp/collect_blackbox_logs.sh /tmp/elden-blackbox.tar.gz"], dry_run=dry_run)
        if not dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
        job.set_progress(90, "步骤 3/3：拉回日志压缩包到桌面…")
        job.run_subproc(["scp", "-q", f"{host}:/tmp/elden-blackbox.tar.gz", str(out_dir / "elden-blackbox.tar.gz")], dry_run=dry_run)
        job.out_dir = str(out_dir)
        job.summary = f"黑匣子排错日志已保存到：{out_dir / 'elden-blackbox.tar.gz'}"


# ---------------------------------------------------------------------------
# Localhost-only HTTP Server with CSRF Token & Origin Check
# ---------------------------------------------------------------------------

def create_gui_server(
    *,
    work_dir: Path,
    host: str = "127.0.0.1",
    port: int = 0,
    session_token: str | None = None,
) -> tuple[ThreadingHTTPServer, str, WizardController]:
    """Create a bound localhost ThreadingHTTPServer ready to serve the graphical wizard."""
    token = session_token or secrets.token_urlsafe(32)
    ctrl = WizardController(work_dir)
    html_bytes = render_gui_html(session_token=token, release_tag=wiz.DEFAULT_RELEASE_TAG).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # quiet stdout
            return

        def _send_json(self, obj: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _check_csrf_and_origin(self) -> bool:
            if self.headers.get("X-Elden-Token") != token:
                self._send_json({"error": "Invalid or missing X-Elden-Token"}, HTTPStatus.FORBIDDEN)
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.hostname not in ("127.0.0.1", "localhost"):
                    self._send_json({"error": "Cross-origin request blocked"}, HTTPStatus.FORBIDDEN)
                    return False
            return True

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 2 * 1024 * 1024:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
                return
            if parsed.path == "/api/bootstrap":
                self._send_json(ctrl.bootstrap_payload())
                return
            if parsed.path == "/api/edl":
                self._send_json(detect_9008_device())
                return
            if parsed.path == "/api/job/status":
                qs = parse_qs(parsed.query)
                jid = (qs.get("id") or [""])[0]
                since = int((qs.get("since") or ["0"])[0])
                job = ctrl.jobs.get(jid)
                if job is None:
                    self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
                    return
                with job.lock:
                    slice_lines = job.lines[since:]
                    next_idx = len(job.lines)
                    payload = {
                        "job_id": job.job_id,
                        "status": job.status,
                        "step_label": job.step_label,
                        "percent": job.percent,
                        "lines": slice_lines,
                        "next_idx": next_idx,
                        "summary": job.summary,
                        "error": job.error,
                        "out_dir": job.out_dir,
                    }
                self._send_json(payload)
                return
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if not self._check_csrf_and_origin():
                return
            parsed = urlparse(self.path)
            try:
                body = self._read_json_body()
                if parsed.path == "/api/state":
                    self._send_json({"state": ctrl.update_state(body)})
                    return
                if parsed.path == "/api/pick-path":
                    self._send_json(open_native_path_picker(str(body.get("kind", "file"))))
                    return
                if parsed.path == "/api/inspect":
                    self._send_json(ctrl.inspect_files(body))
                    return
                if parsed.path == "/api/scan-rom-dir":
                    res = scan_rom_directory(
                        Path(str(body.get("path", ""))),
                        slot=str(body.get("slot", ctrl.state.slot or "a")),
                    )
                    if res["found"]:
                        ctrl.update_state(res["found"])
                    self._send_json(res)
                    return
                if parsed.path == "/api/layout-preview":
                    res = compute_layout_preview(
                        sku_gb=int(body.get("sku_gb", 512)),
                        preset=str(body.get("preset", "android-macos")),
                        android_gib=int(body.get("android_gib", 128)),
                        linux_gib=int(body.get("linux_gib", 96)),
                        shared_gib=int(body.get("shared_gib", 0)),
                    )
                    self._send_json(res)
                    return
                if parsed.path == "/api/probe-mirrors":
                    results = wiz.probe_mirrors(
                        custom_prefix=str(body.get("custom_prefix", "")),
                        proxy_url=str(body.get("proxy_url", "")),
                    )
                    fastest = next((r["mode"] for r in results if r.get("ok")), None)
                    self._send_json({"results": results, "fastest": fastest})
                    return
                if parsed.path == "/api/job/start":
                    jid = ctrl.start_job(str(body.get("action", "")), dict(body.get("config") or {}))
                    self._send_json({"job_id": jid})
                    return
                if parsed.path == "/api/job/cancel":
                    jid = str(body.get("job_id", ""))
                    job = ctrl.jobs.get(jid)
                    if job:
                        job.cancel()
                    self._send_json({"ok": True})
                    return
                if parsed.path == "/api/open-folder":
                    ok = open_folder_in_os(str(body.get("path", "")))
                    self._send_json({"ok": ok})
                    return
                if parsed.path == "/api/install-win-driver":
                    res = install_windows_qcom_driver()
                    if res.get("switched_from_com"):
                        ctrl.win_driver_switched_from_com = True
                    self._send_json(res)
                    return
                if parsed.path == "/api/revert-win-driver":
                    res = revert_windows_qcom_driver(allow_without_named_inf=ctrl.win_driver_switched_from_com)
                    ctrl.win_driver_switched_from_com = False
                    self._send_json(res)
                    return
                if parsed.path == "/api/clean-cache":
                    res = clean_wizard_cache(ctrl.work_dir)
                    # Clear stale cached artifact pointers in WizardState while keeping backups intact
                    ctrl.state.installer_img_path = ""
                    ctrl.state.prebuilt_dir = ""
                    ctrl.state.linux_prebuilt_dir = ""
                    ctrl.state.upstream_dir = ""
                    ctrl.state.save()
                    self._send_json(res)
                    return
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    httpd = ThreadingHTTPServer((host, port), Handler)
    return httpd, token, ctrl


def open_app_window(url: str) -> bool:
    """Try to open a clean chromeless desktop app window (Edge/Chrome --app), else fallback to default browser."""
    sys_name = platform.system()
    candidates: list[str] = []
    if sys_name == "Windows":
        for p in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if Path(p).is_file():
                candidates.append(p)
        for name in ("msedge", "chrome"):
            w = shutil.which(name)
            if w and w not in candidates:
                candidates.append(w)
    elif sys_name == "Linux":
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            w = shutil.which(name)
            if w:
                candidates.append(w)
    elif sys_name == "Darwin":
        for p in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ):
            if Path(p).is_file():
                candidates.append(p)

    for exe in candidates:
        try:
            subprocess.Popen(
                [exe, f"--app={url}", "--window-size=1080,740"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except OSError:
            continue
    return webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="联想拯救者 Y700 四代图形化分步安装向导")
    ap.add_argument("--work-dir", type=Path, default=Path(os.environ.get("ELDEN_WIZARD_WORK", str(wiz.DEFAULT_WORK_ROOT))))
    ap.add_argument("--port", type=int, default=0, help="指定本地监听端口（默认自动选择空闲端口）")
    ap.add_argument("--no-browser", action="store_true", help="仅打印地址，不自动打开浏览器")
    ap.add_argument("--ready-line", action="store_true", help="为原生窗口壳输出单行就绪握手 ELDEN_GUI_READY <url>")
    ap.add_argument("--app-window", action="store_true", help="优先以无地址栏独立应用窗口打开（Edge/Chrome --app 模式）")
    args = ap.parse_args(argv)

    httpd, _token, _ctrl = create_gui_server(work_dir=args.work_dir, port=args.port)
    actual_port = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    if args.ready_line:
        parent_pid = os.getppid()
        def _watch_parent() -> None:
            while True:
                time.sleep(1.0)
                if os.getppid() != parent_pid:
                    httpd.shutdown()
                    return
        threading.Thread(target=_watch_parent, daemon=True).start()
        print(f"ELDEN_GUI_READY {url}", flush=True)
    else:
        print("=" * 64)
        print("  联想拯救者 Y700 四代 · 图形化安装向导已启动")
        print(f"  打开地址：{url}")
        print("  （保持本窗口开启；安装完成后按 Ctrl+C 关闭）")
        print("=" * 64, flush=True)
    if not args.no_browser:
        opener = (lambda: open_app_window(url)) if args.app_window else (lambda: webbrowser.open(url))
        threading.Timer(0.30, opener).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        if not args.ready_line:
            print("\n已关闭图形化向导。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
