# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Host prerequisites and Firehose discovery."""
from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import sys
from typing import Any

from .firehose import FIREHOSE_CANDIDATES, first_valid_firehose
from .state import DEFAULT_WORK_ROOT, REPO_ROOT, SCRIPTS_DIR


def detect_host_environment() -> dict[str, Any]:
    """Inspect host OS, architecture, WSL2/KVM availability, and required CLI tools."""
    sys_name = platform.system()
    machine = platform.machine().lower()
    is_wsl = False
    if sys_name == "Linux":
        try:
            ver = Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
            is_wsl = "microsoft" in ver or "wsl" in ver
        except OSError:
            pass
    has_kvm = os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.R_OK | os.W_OK)

    qdl_path = shutil.which("qdl")
    if not qdl_path:
        qdl_names = ("qdl.exe", "qdl") if sys_name == "Windows" else ("qdl",)
        for base in (
            REPO_ROOT.parent / "bin",
            REPO_ROOT / "bin",
            Path(sys.executable).resolve().parent.parent / "bin",
        ):
            for name in qdl_names:
                cand = base / name
                if cand.is_file():
                    qdl_path = str(cand)
                    break
            if qdl_path:
                break

    tools = {
        "git": shutil.which("git"),
        "zstd": shutil.which("zstd"),
        "mmd": shutil.which("mmd"),
        "mcopy": shutil.which("mcopy"),
        "mke2fs": (
            shutil.which("mke2fs")
            or shutil.which("mkfs.ext4")
            or ("/opt/homebrew/opt/e2fsprogs/sbin/mke2fs" if Path("/opt/homebrew/opt/e2fsprogs/sbin/mke2fs").is_file() else None)
            or ("/usr/local/opt/e2fsprogs/sbin/mke2fs" if Path("/usr/local/opt/e2fsprogs/sbin/mke2fs").is_file() else None)
        ),
        "qdl": qdl_path,
        "clang": shutil.which("clang"),
        "ssh": shutil.which("ssh"),
        "scp": shutil.which("scp"),
    }
    missing_assemble = [t for t in ("git", "zstd") if not tools.get(t)]
    if sys_name == "Linux":
        for tool in ("gcc", "make", "qemu-system-x86_64", "busybox", "cpio"):
            tools[tool] = shutil.which(tool)
            if not tools[tool]:
                missing_assemble.append(tool)
    missing_pack = [t for t in ("mmd", "mcopy") if not tools.get(t)]
    missing_flash = [t for t in ("qdl",) if not tools.get(t)]

    if sys_name == "Darwin":
        assembler_script = SCRIPTS_DIR / "elden-assemble-macos.py"
        install_hint = "brew install zstd mtools"
    elif sys_name == "Linux":
        assembler_script = SCRIPTS_DIR / "elden-assemble-linux.py"
        install_hint = (
            "sudo apt install -y git zstd mtools dosfstools qemu-system-x86 busybox-static cpio "
            "build-essential liblzfse1 python3-cryptography"
        )
    else:
        assembler_script = None
        install_hint = "Windows 用户请直接使用主菜单 [2]「平板机内触控安装器」（6 秒 9008 刷入，免 Linux/Mac/WSL2），或在 WSL2(KVM) 中运行本向导。"

    return {
        "os": sys_name,
        "arch": machine,
        "is_wsl": is_wsl,
        "has_kvm": has_kvm,
        "python_version": platform.python_version(),
        "tools": tools,
        "missing_assemble": missing_assemble,
        "missing_pack": missing_pack,
        "missing_flash": missing_flash,
        "assembler_script": str(assembler_script) if assembler_script else None,
        "install_hint": install_hint,
        "supported_host": sys_name in ("Darwin", "Linux"),
    }


def auto_discover_firehose(extra_dirs: list[Path] | None = None) -> Path | None:
    """Search common local directories for a Lenovo/Qualcomm TB322FC Firehose loader."""
    search_dirs: list[Path] = []
    for d in (extra_dirs or []):
        if d and d.is_dir():
            search_dirs.append(d)
    for d in (
        DEFAULT_WORK_ROOT,
        REPO_ROOT,
        REPO_ROOT.parent,
        REPO_ROOT.parent / "elden-9008",
        Path.home() / "Downloads",
        Path.home() / "Desktop",
    ):
        if d.is_dir() and d not in search_dirs:
            search_dirs.append(d)
    return first_valid_firehose(d / name for d in search_dirs for name in FIREHOSE_CANDIDATES)
