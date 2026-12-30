#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -eu
export ELDEN_REPO_ROOT=/opt/elden/repo
export PATH="/opt/elden/bin:/opt/elden/python/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for py in /opt/elden/python/bin/python3 \
          "$HOME/Library/Application Support/Elden/runtime/python/bin/python3" \
          /opt/homebrew/bin/python3.14 /usr/bin/python3; do
    if [ -x "$py" ]; then
        exec "$py" -B "$ELDEN_REPO_ROOT/tools/EldenOta/elden-self-update.py" "$@"
    fi
done
echo "找不到 Python，请先安装 Elden 运行环境。" >&2
exit 1
