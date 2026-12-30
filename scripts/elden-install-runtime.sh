#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Bootstrap the packaged updater without Homebrew or Command Line Tools.
set -euo pipefail
archive_dir="$1"
prefix="$2"
probe='import tomllib, compression.zstd, ssl'
if [ -x "$prefix/python/bin/python3" ] && "$prefix/python/bin/python3" -IB -c "$probe"; then
    exit 0
fi
cd "$archive_dir"
/usr/bin/shasum -a 256 -c runtime.sha256
mkdir -p "$prefix"
stage="$(mktemp -d "$prefix/.runtime.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
/usr/bin/tar -xzf runtime.tar.gz -C "$stage"
"$stage/python/bin/python3" -IB -c "$probe"
if [ -e "$prefix/python" ] || [ -L "$prefix/python" ]; then
    mv "$prefix/python" "$stage/previous"
fi
if ! mv "$stage/python" "$prefix/python"; then
    if [ -e "$stage/previous" ]; then mv "$stage/previous" "$prefix/python"; fi
    exit 1
fi
