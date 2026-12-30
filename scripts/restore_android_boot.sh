#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Safely restore verified stock Android/ZUXOS boot_a (LUN4: 113318+24576) with post-flash readback check.
# Supports default ZUXOS 1.5.10.096 (rb=0, AOSP testkey), ZUXOS 1.1.11.073 (--expected-rollback-index 1738713600),
# and OEM-signed ZUXOS 1.5.10.259/.358 backups (--allow-stock-oem, when tablet vbmeta_a/super match or BL is unlocked).
# Optionally also restore your original LUN0 GPT backup (LBA 0..5 + backup GPT only; LBA 6+ untouched).
#
# Usage:
#   ./scripts/restore_android_boot.sh --boot-img /path/to/stock_boot_a.img --dry-run
#   ./scripts/restore_android_boot.sh --boot-img /path/to/stock_boot_a.img [--expected-rollback-index 1738713600] [--allow-stock-oem]
#   ./scripts/restore_android_boot.sh --boot-img /path/to/stock_boot_b.img --slot b --gpt4 /path/to/gpt_main4.bin [--allow-stock-oem]
#   ./scripts/restore_android_boot.sh --boot-img /path/to/stock_boot_a.img --restore-gpt /path/to/gpt_main0.bin [--gpt-backup /path/to/gpt_backup0.bin]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/elden_restore.py" "$@"
