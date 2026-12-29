#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# macOS 双击启动器：默认打开原生 macOS 应用窗口（EldenWizard.app）；
# 加 --web 用浏览器打开，加 --cli 切换终端文字向导。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

if [[ "${1:-}" == "--cli" ]]; then
  shift
  python3 "$REPO_ROOT/elden.py" "$@"
  exit $?
fi

if [[ "${1:-}" == "--web" ]]; then
  shift
  python3 "$REPO_ROOT/elden_gui.py" "$@"
  exit $?
fi

APP_PATH="$REPO_ROOT/tools/EldenWizard/build/EldenWizard.app"
BUILD_SH="$REPO_ROOT/tools/EldenWizard/build_elden_wizard.sh"
SWIFT_SRC="$REPO_ROOT/tools/EldenWizard/EldenWizard.swift"

if [[ "$(uname -s)" == "Darwin" ]] && command -v swiftc >/dev/null 2>&1; then
  if [[ ! -d "$APP_PATH" || "$SWIFT_SRC" -nt "$APP_PATH/Contents/MacOS/EldenWizard" ]]; then
    echo "正在构建原生 macOS 窗口应用（首次约 2 秒）..."
    bash "$BUILD_SH"
  fi
  echo "正在打开原生应用窗口：Y700 四代安装向导"
  ELDEN_REPO_ROOT="$REPO_ROOT" open -n "$APP_PATH"
  exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 python3，请先安装 Xcode Command Line Tools：xcode-select --install"
  read -r -p "按回车键退出..."
  exit 1
fi

python3 "$REPO_ROOT/elden_gui.py" --app-window "$@"
rc=$?
echo ""
read -r -p "按回车键关闭窗口..."
exit "$rc"
