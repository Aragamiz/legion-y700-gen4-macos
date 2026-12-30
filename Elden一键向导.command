#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# macOS 双击启动器：默认打开原生 macOS 应用窗口（EldenWizard.app）；
# 加 --web 用浏览器打开，加 --cli 切换终端文字向导。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_ROOT"

resolve_python311() {
  local cand
  for cand in \
    "$REPO_ROOT/tools/EldenWizard/build/EldenWizard.app/Contents/Resources/python/bin/python3" \
    "/opt/elden/python/bin/python3" \
    "$HOME/Library/Application Support/Elden/runtime/python/bin/python3" \
    "/opt/homebrew/bin/python3.14" \
    "/opt/homebrew/bin/python3.13" \
    "/opt/homebrew/bin/python3.12" \
    "/opt/homebrew/bin/python3.11" \
    "/opt/homebrew/bin/python3" \
    "/usr/local/bin/python3.14" \
    "/usr/local/bin/python3.13" \
    "/usr/local/bin/python3.12" \
    "/usr/local/bin/python3.11" \
    "/usr/local/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3" \
    "$(command -v python3 2>/dev/null || true)"; do
    if [[ -n "$cand" && -x "$cand" ]] && "$cand" -c 'import tomllib' >/dev/null 2>&1; then
      printf '%s\n' "$cand"
      return 0
    fi
  done

  if [[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] && command -v python3 >/dev/null 2>&1; then
    echo "未检测到 Python 3.11+（系统默认 Python 3.9 缺少 tomllib），正在自动安装内置独立 Python 3.14 运行时..." >&2
    if cand="$(python3 "$REPO_ROOT/scripts/elden_runtime.py" ensure)"; then
      if [[ -n "$cand" && -x "$cand" ]]; then
        printf '%s\n' "$cand"
        return 0
      fi
    fi
  fi
  return 1
}

if [[ "${1:-}" == "--cli" ]]; then
  shift
  PY311="$(resolve_python311)" || {
    echo "未检测到 Python 3.11+，请先运行 brew install python 或 python3 scripts/elden_runtime.py ensure"
    exit 1
  }
  "$PY311" "$REPO_ROOT/elden.py" "$@"
  exit $?
fi

if [[ "${1:-}" == "--web" ]]; then
  shift
  PY311="$(resolve_python311)" || {
    echo "未检测到 Python 3.11+，请先运行 brew install python 或 python3 scripts/elden_runtime.py ensure"
    exit 1
  }
  "$PY311" "$REPO_ROOT/elden_gui.py" "$@"
  exit $?
fi

APP_PATH="$REPO_ROOT/tools/EldenWizard/build/EldenWizard.app"
BUILD_SH="$REPO_ROOT/tools/EldenWizard/build_elden_wizard.sh"
SWIFT_SRC="$REPO_ROOT/tools/EldenWizard/EldenWizard.swift"

if [[ "$(uname -s)" == "Darwin" && -f "$BUILD_SH" && -f "$SWIFT_SRC" ]] && command -v swiftc >/dev/null 2>&1; then
  if [[ ! -d "$APP_PATH" || "$SWIFT_SRC" -nt "$APP_PATH/Contents/MacOS/EldenWizard" ]]; then
    echo "正在构建原生 macOS 窗口应用（首次约 2 秒）..."
    bash "$BUILD_SH"
  fi
  # Ensure a Python 3.11+ runtime is available before opening local non-bundled .app
  resolve_python311 >/dev/null || true
  echo "正在打开原生应用窗口：Y700 四代安装向导"
  ELDEN_REPO_ROOT="$REPO_ROOT" open -n "$APP_PATH"
  exit 0
fi

PY311="$(resolve_python311)" || {
  echo "未检测到 Python 3.11+，请先安装 Homebrew Python（brew install python）或下载最新版 EldenWizard-macOS-arm64.zip。"
  read -r -p "按回车键退出..."
  exit 1
}

"$PY311" "$REPO_ROOT/elden_gui.py" --app-window "$@"
rc=$?
echo ""
read -r -p "按回车键关闭窗口..."
exit "$rc"
