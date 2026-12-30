# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Incremental macOS assembly and OTA delivery shared by the CLI and GUI."""
from __future__ import annotations

from pathlib import Path
import sys

from .commands import build_assemble_cmd
from .network import build_network_env
from .releases import ensure_prebuilt_archives
from .state import SCRIPTS_DIR, WizardState
from .upstream import ensure_patched_upstream


def assemble_update(
    state: WizardState, *, host_os: str, fw_dir: Path, disk_img: Path, root_inventory: Path,
    run, dry_run: bool, progress=None,
) -> Path:
    if progress:
        progress(25, "获取预编译包与上游代码树…")
    prebuilt = ensure_prebuilt_archives(state, dry_run=dry_run)
    upstream = ensure_patched_upstream(state, dry_run=dry_run)
    if progress:
        progress(55, "使用本地系统盘重新组装 BOOT.BIN…")
    work = Path(state.work_dir) / f"ota-update-{state.prebuilt_tag or 'latest'}"
    cmd = build_assemble_cmd(
        host_os=host_os,
        prebuilt_dir=prebuilt,
        upstream_dir=upstream,
        fw_dir=fw_dir,
        work_dir=work,
        profile=state.profile,
        existing_disk=disk_img,
        existing_root_inventory=root_inventory,
        existing_apple_trustcache=Path(state.apple_trustcache) if state.apple_trustcache else None,
        existing_desktop_collection=Path(state.desktop_collection) if state.desktop_collection else None,
        dry_run=dry_run,
    )
    run(cmd, env=build_network_env(state), dry_run=dry_run)
    return work / "release/BOOT.BIN"


def push_update(
    state: WizardState, boot: Path, *, channel: str, host: str, reboot: bool, run, dry_run: bool,
) -> None:
    # Both channels transfer the image with scp. DBG3 only changes how apply runs.
    if channel not in ("ssh", "dbg3"):
        raise ValueError(f"未知的更新方式：{channel}")
    cmd = [
        "bash", str(SCRIPTS_DIR / "ota_push.sh"), "--profile", state.profile,
        "--boot-bin", str(boot), "--host", host,
    ]
    if channel == "dbg3":
        cmd.append("--dbg3")
    if reboot:
        cmd.append("--reboot")
    env = build_network_env(state)
    env["ELDEN_PYTHON"] = sys.executable
    run(cmd, env=env, dry_run=dry_run)
