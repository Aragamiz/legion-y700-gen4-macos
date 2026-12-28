#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Offline unit & dry-run E2E tests for unified one-click wizard (elden.py)."""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import elden as wiz  # noqa: E402


class TestEldenWizardCore(unittest.TestCase):
    def test_clean_dragged_path(self):
        self.assertIsNone(wiz.clean_dragged_path("   "))
        with tempfile.TemporaryDirectory() as td:
            spaced = Path(td) / "My Backup Dir"
            spaced.mkdir()
            escaped = str(spaced).replace(" ", r"\ ")
            self.assertEqual(wiz.clean_dragged_path(escaped), spaced.resolve())
            self.assertEqual(wiz.clean_dragged_path(f"'{spaced}'"), spaced.resolve())
            self.assertEqual(wiz.clean_dragged_path(f'"{spaced}"'), spaced.resolve())

    def test_wizard_state_persistence_and_resume(self):
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td)
            st = wiz.WizardState.load(wd)
            st.slot = "b"
            st.last_os_preset = "android-linux-macos"
            st.mark_step("backup_done")
            st.mark_step("backup_done")  # idempotent
            st.mark_step("assemble_done")

            reloaded = wiz.WizardState.load(wd)
            self.assertEqual(reloaded.slot, "b")
            self.assertEqual(reloaded.last_os_preset, "android-linux-macos")
            self.assertEqual(reloaded.completed_steps, ["backup_done", "assemble_done"])

            # Corrupt JSON falls back cleanly without crashing
            (wd / "wizard_state.json").write_text("{corrupt", encoding="utf-8")
            recovered = wiz.WizardState.load(wd)
            self.assertEqual(recovered.slot, "a")

    def test_avb_route_classification(self):
        r0 = wiz.classify_boot_avb_route({"pubkey_sha1": wiz.AOSP_TESTKEY_PUB_SHA1, "rollback_index": 0, "passed": True})
        self.assertEqual(r0["route"], "route1_aosp_rb0")
        self.assertTrue(r0["locked_bl_direct"])
        self.assertFalse(r0["needs_oem_resign"])

        r73 = wiz.classify_boot_avb_route({"pubkey_sha1": wiz.AOSP_TESTKEY_PUB_SHA1, "rollback_index": 1738713600, "passed": True})
        self.assertEqual(r73["route"], "route1_aosp_nonzero_rb")
        self.assertTrue(r73["locked_bl_direct"])

        r259 = wiz.classify_boot_avb_route({"pubkey_sha1": "8fcb864f" + "0" * 32, "rollback_index": 1738713600, "passed": False})
        self.assertEqual(r259["route"], "oem_key_259_or_358")
        self.assertTrue(r259["needs_oem_resign"])

    def test_select_prebuilt_release_assets(self):
        rel = {
            "tag_name": "v1.0.0-elden",
            "assets": [
                {"name": n, "browser_download_url": f"https://example.invalid/{n}"}
                for n in wiz.PREBUILT_REQUIRED_FILES
            ],
        }
        picked = wiz.select_prebuilt_release_assets(rel)
        self.assertEqual(set(picked.keys()), set(wiz.PREBUILT_REQUIRED_FILES))

        rel_bad = {"tag_name": "v1.0.0-elden", "assets": [{"name": "PREBUILT-SHA256SUMS", "browser_download_url": "x"}]}
        with self.assertRaises(RuntimeError):
            wiz.select_prebuilt_release_assets(rel_bad)

    def test_mirror_url_rewriting_proxy_env_and_sku_helper(self):
        raw_url = "https://github.com/chenyuhao0628/legion-y700-gen4-macos/releases/download/v1.0.0-elden/PREBUILT-SHA256SUMS"
        self.assertEqual(wiz.rewrite_github_url(raw_url, "direct"), raw_url)
        self.assertEqual(wiz.rewrite_github_url(raw_url, "ghproxy_org"), "https://gh-proxy.org/" + raw_url)
        self.assertEqual(wiz.rewrite_github_url(raw_url, "wget_la"), "https://wget.la/" + raw_url)
        self.assertEqual(wiz.rewrite_github_url(raw_url, "hk_ghproxy"), "https://hk.gh-proxy.org/" + raw_url)
        self.assertEqual(
            wiz.rewrite_github_url(raw_url, "custom", "gh.example.com"),
            "https://gh.example.com/" + raw_url,
        )
        # Non-GitHub URLs are left untouched
        other = "https://updates.cdn-apple.com/test.ipsw"
        self.assertEqual(wiz.rewrite_github_url(other, "ghproxy_org"), other)

        with tempfile.TemporaryDirectory() as td:
            st = wiz.WizardState.load(Path(td))
            st.mirror_mode = "proxy"
            st.proxy_url = "http://127.0.0.1:7890"
            env = wiz.build_network_env(st)
            self.assertEqual(env["HTTPS_PROXY"], "http://127.0.0.1:7890")
            self.assertEqual(env["HTTP_PROXY"], "http://127.0.0.1:7890")

        self.assertEqual(wiz.sku_gb_from_gpt_info({"total_sectors": 123871232}), 512)
        self.assertEqual(wiz.sku_gb_from_gpt_info({"total_sectors": 61935616}), 256)
        self.assertEqual(wiz.sku_gb_from_gpt_info({"total_sectors": 247742464}), 1024)
        self.assertFalse(wiz.verify_aosp_testkey_pem(b"not a pem key"))

    def test_command_builders_match_real_cli_contracts(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            # 1. Fresh macOS assemble command
            cmd_mac = wiz.build_assemble_cmd(
                host_os="Darwin",
                prebuilt_dir=p / "pb",
                upstream_dir=p / "up",
                fw_dir=p / "fw",
                work_dir=p / "w",
                disk_size_mib=320000,
                user="y700",
                password="pw",
                gpu_ws_reserve_mib=1024,
                use_sudo=False,
            )
            self.assertIn("elden-assemble-macos.py", " ".join(cmd_mac))
            self.assertIn("--disk-size-mib", cmd_mac)
            self.assertIn("320000", cmd_mac)
            self.assertIn("--gpu-ws-reserve-mib", cmd_mac)

            # 2. Fast incremental OTA update assemble command (Linux host)
            cmd_upd = wiz.build_assemble_cmd(
                host_os="Linux",
                prebuilt_dir=p / "pb",
                upstream_dir=p / "up",
                fw_dir=p / "fw",
                work_dir=p / "w",
                existing_disk=p / "disk.img",
                existing_root_inventory=p / "root-inventory.json",
            )
            self.assertIn("elden-assemble-linux.py", " ".join(cmd_upd))
            self.assertIn("--existing-disk", cmd_upd)
            self.assertIn("--existing-root-inventory", cmd_upd)
            self.assertNotIn("--disk-size-mib", cmd_upd)

            # 3. Multiboot stage command (with 3K picker + touch.bin + B-slot)
            cmd_mb = wiz.build_multiboot_stage_cmd(
                preset="android-linux-macos",
                gpt_main0=p / "gpt0.bin",
                prebuilt_boot_archive=p / "elden-prebuilt-boot.tar.zst",
                out_dir=p / "bundle",
                android_boot=p / "boot_b.img",
                avb_key=p / "testkey.pem",
                boot_bin=p / "BOOT.BIN",
                touch_fw=p / "novatek_ts_csot_3k_fw.bin",
                android_gib=128,
                linux_gib=96,
                shared_gib=32,
                slot="b",
                gpt4=p / "gpt4.bin",
            )
            self.assertIn("--theme", cmd_mb)
            self.assertIn("picker", cmd_mb)
            self.assertIn("--touch-fw", cmd_mb)
            self.assertIn("--slot", cmd_mb)
            self.assertIn("b", cmd_mb)
            self.assertIn("--gpt4", cmd_mb)
            self.assertIn("--shared-gib", cmd_mb)

            # 4. Restore Android command with OEM flag
            cmd_res = wiz.build_restore_cmd(
                stock_boot=p / "boot_a.img",
                gpt_main0=p / "gpt0.bin",
                gpt_backup0=p / "gpt0_bak.bin",
                allow_stock_oem=True,
                dry_run=True,
            )
            self.assertIn("--allow-stock-oem", cmd_res)
            self.assertIn("--dry-run", cmd_res)
            self.assertIn("--restore-gpt", cmd_res)

    def test_dry_run_interactive_install_update_and_restore(self):
        with tempfile.TemporaryDirectory() as td:
            wd = Path(td) / "work"
            st = wiz.WizardState.load(wd)
            fake_env = {
                "os": "Darwin",
                "arch": "arm64",
                "is_wsl": False,
                "has_kvm": False,
                "python_version": "3.12.0",
                "tools": {"git": "/usr/bin/git", "zstd": "/opt/bin/zstd", "mmd": "/opt/bin/mmd", "mcopy": "/opt/bin/mcopy", "qdl": "/opt/bin/qdl", "clang": "/usr/bin/clang"},
                "missing_assemble": [],
                "missing_pack": [],
                "missing_flash": [],
                "assembler_script": str(REPO_ROOT / "scripts/elden-assemble-macos.py"),
                "install_hint": "brew install zstd mtools",
                "supported_host": True,
            }

            # 1. Dry-run dual-boot install
            install_answers = iter([
                "1",                        # preset: android-macos
                "1",                        # slot: a
                str(wd / "prog_firehose_ddr.elf"),
                "y",                        # already backed up
                str(wd / "gpt_main0.bin"),
                str(wd / "boot_a.img"),
                str(wd / "fw"),
                "",                         # skip sensors_pack
                "1",                        # 16 GB RAM
                "128",                      # android_gib
                "n",                        # no shared partition
                "y700",                     # macOS user
                "123456",                   # macOS password
            ])
            buf = io.StringIO()
            with mock.patch("builtins.input", side_effect=lambda _p="": next(install_answers)), redirect_stdout(buf):
                rc = wiz.flow_first_install(st, fake_env, dry_run=True)
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("elden_multiboot.py", out)
            self.assertIn("elden-assemble-macos.py", out)
            self.assertIn("prepare_stage2b.py", out)
            self.assertIn("qdl -n -s ufs", out)

            # 2. Dry-run one-click OTA update
            upd_answers = iter([
                "",                         # reuse fw_dir
                "",                         # reuse disk_img
                "",                         # reuse root_inventory
                "1",                        # Wi-Fi SSH
                "y700@tablet.local",        # host
                "y",                        # reboot after apply
            ])
            buf2 = io.StringIO()
            with mock.patch("builtins.input", side_effect=lambda _p="": next(upd_answers)), redirect_stdout(buf2):
                rc2 = wiz.flow_one_click_update(st, fake_env, dry_run=True)
            self.assertEqual(rc2, 0)
            out2 = buf2.getvalue()
            self.assertIn("--existing-disk", out2)
            self.assertIn("ota_push.sh", out2)
            self.assertIn("--reboot", out2)

            # 3. Dry-run restore Android
            res_answers = iter([
                "",                         # reuse stock_boot
                "y",                        # restore GPT
                "",                         # reuse gpt_main0
                "",                         # skip backup gpt
                "",                         # reuse firehose
            ])
            buf3 = io.StringIO()
            with mock.patch("builtins.input", side_effect=lambda _p="": next(res_answers)), redirect_stdout(buf3):
                rc3 = wiz.flow_restore_android(st, dry_run=True)
            self.assertEqual(rc3, 0)
            self.assertIn("restore_android_boot.sh", buf3.getvalue())

    def test_check_env_cli_and_privacy_spdx(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = wiz.main(["--check-env"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertIn("os", parsed)
        self.assertIn("tools", parsed)

        import check_docs_and_pitfalls as cdp

        for fpath in (REPO_ROOT / "elden.py", REPO_ROOT / "Elden一键向导.command", Path(__file__)):
            txt = fpath.read_text(encoding="utf-8")
            self.assertIn("SPDX-License-Identifier: BSD-2-Clause-Patent", txt, f"Missing SPDX in {fpath}")
            for pat, desc in cdp.PRIVACY_GENERIC_PATTERNS:
                self.assertIsNone(pat.search(txt), f"Privacy leak ({desc}) in {fpath}")
            for tok in set(re.findall(r"[A-Za-z0-9_./:-]{3,}", txt)):
                h = hashlib.sha256(tok.encode("utf-8")).hexdigest()[:16]
                self.assertNotIn(h, cdp.PRIVACY_TOKEN_SHA256_PREFIXES, f"Redlined token in {fpath}")


if __name__ == "__main__":
    unittest.main()
