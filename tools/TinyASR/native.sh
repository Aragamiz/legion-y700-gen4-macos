# SPDX-License-Identifier: BSD-2-Clause-Patent
# Source from builds and tests to keep the compiler inputs identical.
tiny_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tiny_src="$(bash "$tiny_dir/build.sh")"
tiny_flags=(-import-objc-header "$tiny_dir/Bridge.h" -I "$tiny_src/include"
    "$tiny_src/target/aarch64-apple-darwin/release/libtinyasr.a" -lz
    "$tiny_dir/Catalog.swift" "$tiny_dir/Packs.swift" "$tiny_dir/Recognition.swift" "$tiny_dir/Dictation.swift")
