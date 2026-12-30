# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Command logging and terminal output shared by the wizard and updater."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import subprocess
import sys


def _use_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _use_color() else text


def c_bold(t: str) -> str:
    return _c(t, "1")


def c_green(t: str) -> str:
    return _c(t, "32")


def c_yellow(t: str) -> str:
    return _c(t, "33")


def c_red(t: str) -> str:
    return _c(t, "31")


def c_cyan(t: str) -> str:
    return _c(t, "36")


def print_banner(title: str) -> None:
    bar = "=" * 68
    print(f"\n{c_cyan(bar)}")
    print(c_bold(f"  {title}"))
    print(f"{c_cyan(bar)}")


def display_command(cmd: list[str]) -> str:
    return shlex.join([
        "******" if i and cmd[i - 1] == "--password" else str(value)
        for i, value in enumerate(cmd)
    ])


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    dry_run: bool = False,
    capture: bool = False,
) -> subprocess.CompletedProcess:
    rendered = display_command(cmd)
    if dry_run:
        print(c_cyan(f"  [DRY-RUN] {rendered}"))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    print(c_cyan(f"  $ {rendered}"))
    if capture:
        return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, text=True, capture_output=True, check=True)
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, check=True)
