# Public AOSP AVB Test Key (`aosp_testkey_rsa4096.pem`)

This directory contains **only** the publicly published Android Open Source Project (AOSP) AVB RSA-4096 test key:

- **Upstream provenance**: AOSP `platform/external/avb` — `test/data/testkey_rsa4096.pem`
- **License**: Apache-2.0 (Android Open Source Project)
- **Public key SHA-1**: `2597c218aae470a130f61162feaae70afd97f011`

## Why it is bundled

Lenovo Legion Y700 Gen 4 (`TB322FC` / `elden`) stock ZUXOS `.096` / `.073` / `.063` firmware verifies `boot_a`/`boot_b` against this standard public AOSP test key in AVB Route 1 (locked Bootloader green boot). Bundling this single public test key removes an unnecessary download step for end users while `tests/test_verify_release.py` strictly blocks all other `.pem`/`.key` files and cryptographically asserts that `keys/aosp_testkey_rsa4096.pem` matches SHA-1 `2597c218aae470a130f61162feaae70afd97f011`.
