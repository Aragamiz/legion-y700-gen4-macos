#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# macOS 双击启动器：默认打开图形化分步向导（加 --cli 可切换终端文字向导）。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 python3，请先安装 Xcode Command Line Tools：xcode-select --install"
  read -r -p "按回车键退出..."
  exit 1
fi

if [[ "${1:-}" == "--cli" ]]; then
  shift
  python3 "$REPO_ROOT/elden.py" "$@"
else
  python3 "$REPO_ROOT/elden_gui.py" "$@"
fi
rc=$?
echo ""
read -r -p "按回车键关闭窗口..."
exit "$rc"
