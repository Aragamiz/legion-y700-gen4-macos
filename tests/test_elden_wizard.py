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

            # 3. Dry-run restore Android (isolate from host ../elden-9008 to match clean CI runners)
            res_answers = iter([
                "",                         # reuse stock_boot
                "y",                        # restore GPT
                "",                         # reuse gpt_main0
                "",                         # skip backup gpt
                "",                         # reuse dry-run firehose from state
            ])
            buf3 = io.StringIO()
            with (
                mock.patch.object(wiz, "auto_discover_firehose", return_value=None),
                mock.patch("builtins.input", side_effect=lambda _p="": next(res_answers)),
                redirect_stdout(buf3),
            ):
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

        for fpath in (
            REPO_ROOT / "elden.py",
            REPO_ROOT / "Elden一键向导.command",
            REPO_ROOT / "scripts/elden_runtime.py",
            REPO_ROOT / "tools/EldenOta/elden-self-update.py",
            Path(__file__),
        ):
            txt = fpath.read_text(encoding="utf-8")
            self.assertIn("SPDX-License-Identifier: BSD-2-Clause-Patent", txt, f"Missing SPDX in {fpath}")
            for pat, desc in cdp.PRIVACY_GENERIC_PATTERNS:
                self.assertIsNone(pat.search(txt), f"Privacy leak ({desc}) in {fpath}")
            for tok in set(re.findall(r"[A-Za-z0-9_./:-]{3,}", txt)):
                h = hashlib.sha256(tok.encode("utf-8")).hexdigest()[:16]
                self.assertNotIn(h, cdp.PRIVACY_TOKEN_SHA256_PREFIXES, f"Redlined token in {fpath}")

    def test_tablet_self_updater_firmware_collection_and_diskless_cmd(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "elden_self_update", REPO_ROOT / "tools/EldenOta/elden-self-update.py"
        )
        assert spec and spec.loader
        su = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(su)

        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            fw_root = tdir / "Library/Firmware"
            for fname, rels in su.TABLET_FW_LAYOUT.items():
                p = fw_root / rels[0]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"FW-" + fname.encode())
            out_fw = tdir / "staged"
            got = su.collect_local_tablet_firmware(fw_root, out_fw)
            self.assertEqual(len(got), 10)
            self.assertTrue((out_fw / "novatek_ts_csot_3k_fw.bin").is_file())
            self.assertTrue((out_fw / "aw882xx_acf.bin").is_file())

            scan_dir = tdir / "scan"
            scan_dir.mkdir()
            (scan_dir / "disk.json").write_text("{}\n", encoding="utf-8")
            (scan_dir / "root-inventory.json").write_text("{}\n", encoding="utf-8")
            (scan_dir / "apple.trustcache").write_bytes(b"TC")
            cmd = su.build_diskless_assemble_cmd(
                prebuilt_dir=tdir / "pb",
                upstream_dir=tdir / "up",
                fw_dir=out_fw,
                work_dir=tdir / "w",
                scan_dir=scan_dir,
                apple_cache=tdir / "ac",
            )
            self.assertIn("--existing-disk-json", cmd)
            self.assertIn("--existing-root-inventory", cmd)
            self.assertIn("--existing-apple-trustcache", cmd)
            self.assertNotIn("--existing-disk", cmd)

            # Live store-seed calibration: Linux-style disk.json (no size_mib, 142290 MiB -> d300e221)
            # auto-calibrates to 512GB live tablet (458472 MiB -> 2cf08905) and rejects mismatched root UUID.
            self.assertEqual(su.shngseed2_prefix(458472 << 20), "2cf08905")
            self.assertEqual(su.shngseed2_prefix(142290 << 20), "d300e221")
            (scan_dir / "disk.json").write_text(
                json.dumps(
                    {
                        "main": {
                            "offset": 1074790400,
                            "size": (142289 << 20) - 1074790400,
                            "volumes": [{"role": 1, "uuid": "A1F403C5-3F35-493E-9265-223E2549ECF9"}],
                        }
                    }
                ),
                encoding="utf-8",
            )
            cal_dir = su.calibrate_scan_dir_for_live_tablet(
                scan_dir,
                tdir / "scan-cal",
                {
                    "total_bytes": 458472 << 20,
                    "size_mib": 458472,
                    "root_uuid": "A1F403C5-3F35-493E-9265-223E2549ECF9",
                    "seed": "2cf08905",
                },
            )
            cal_json = json.loads((cal_dir / "disk.json").read_text(encoding="utf-8"))
            self.assertEqual(cal_json["size_mib"], 458472)
            self.assertEqual(cal_json["main"]["offset"] + cal_json["main"]["size"], 458471 << 20)
            with self.assertRaises(ValueError):
                su.calibrate_scan_dir_for_live_tablet(
                    scan_dir,
                    tdir / "scan-bad-uuid",
                    {
                        "total_bytes": 458472 << 20,
                        "size_mib": 458472,
                        "root_uuid": "00000000-0000-0000-0000-000000000000",
                        "seed": "2cf08905",
                    },
                )

    def test_pitfall120_legacy_scan_and_old_calibration_keep_backup_gpt(self):
        import runpy
        from elden_gpt_carve import scan_disk_bytes

        updater = runpy.run_path(str(REPO_ROOT / "tools/EldenOta/elden-self-update.py"))
        calibrate = updater["calibrate_scan_dir_for_live_tablet"]
        disk_bytes = 197353 << 20
        main = {"offset": 1074790400, "size": 205863780352}
        live = {"total_bytes": disk_bytes, "size_mib": 197353, "root_uuid": "", "seed": "5bb7dfa7"}
        self.assertEqual(scan_disk_bytes({"main": main}), disk_bytes)
        self.assertEqual(updater["shngseed2_prefix"](disk_bytes), live["seed"])
        expected = {"size_mib": 197353, "main": main}
        overgrown = {**main, "size": main["size"] + (1 << 20)}
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "scan"
            out = Path(td) / "calibrated"
            src.mkdir()
            for idx, layout in enumerate(({"main": main}, {"size_mib": 197353, "main": overgrown})):
                (src / "disk.json").write_text(json.dumps(layout))
                (src / "root-inventory.json").write_text(json.dumps({"id": idx}))
                self.assertEqual(calibrate(src, out, live), out)
                self.assertEqual(json.loads((src / "disk.json").read_text()), layout)
                self.assertEqual(json.loads((out / "disk.json").read_text()), expected)
                self.assertEqual(json.loads((out / "root-inventory.json").read_text()), {"id": idx})
                self.assertEqual(calibrate(out, Path(td) / "unused", live), out)

    def test_linux_wizard_detects_missing_cpio(self):
        with mock.patch.object(wiz.platform, "system", return_value="Linux"), mock.patch.object(
            wiz.shutil, "which", side_effect=lambda tool: None if tool == "cpio" else "/usr/bin/" + tool
        ):
            env = wiz.detect_host_environment()
        self.assertEqual(env["missing_assemble"], ["cpio"])
        self.assertIn("cpio", env["install_hint"].split())

    def test_builtin_runtime_zstd_and_zero_clang_zero_git_fallbacks(self):
        import importlib.util
        import struct
        import subprocess
        import tarfile

        def _load(name: str, rel: str):
            spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod

        rt = _load("elden_runtime_test", "scripts/elden_runtime.py")
        asm = _load("elden_asm_test", "scripts/elden-assemble-macos.py")
        pb = _load("elden_pb_test", "scripts/builder/elden-pack-prebuilt.py")

        # 1. Runtime mirror rewrite + pinned SHA-256 verification
        arm_url = str(rt.PBS_SPECS["arm64"]["url"])
        self.assertTrue(
            rt.rewrite_url(arm_url, "ghproxy_org").startswith("https://gh-proxy.org/https://github.com/")
        )
        self.assertEqual(rt.rewrite_url(arm_url, "direct"), arm_url)
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "tampered.tar.gz"
            bad.write_bytes(b"not-a-valid-python-archive")
            with self.assertRaises(ValueError):
                rt.ensure_runtime_archive(local_archive=bad, arch="arm64")

            # Safe tar extraction blocks path traversal
            evil_tar = Path(td) / "evil.tar.gz"
            with tarfile.open(evil_tar, "w:gz") as tf:
                ti = tarfile.TarInfo("../escape.txt")
                ti.size = 2
                tf.addfile(ti, io.BytesIO(b"hi"))
            with self.assertRaises(ValueError):
                rt._safe_extract_runtime_tarball(evil_tar, Path(td) / "dest")

            # 2. Pure-Python macho_inventory fallback parses minimal arm64 Mach-O cleanly
            m_dir = Path(td) / "macho_scan"
            m_dir.mkdir()
            # Minimal valid 64-bit arm64 Mach-O header with 0 load commands
            (m_dir / "tiny_bin").write_bytes(
                struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 2, 0, 0, 0, 0)
            )
            (m_dir / "readme.txt").write_text("not macho", encoding="utf-8")
            inv_out = Path(td) / "tiny.inv"
            asm.scan_macho_inventory_python(m_dir, inv_out)
            blob = inv_out.read_bytes()
            self.assertTrue(blob.startswith(b"MACHINV1"))
            plen, cpu, sub, ftype, slen = struct.unpack_from("<5I", blob, 8)
            self.assertEqual(cpu, 0x0100000C)
            self.assertEqual(ftype, 2)
            self.assertEqual(slen, 0)
            self.assertTrue(blob[28 : 28 + plen].endswith(b"/tiny_bin"))

            # 3. compile_native_macho_inventory prefers explicit prebuilt Mach-O over clang
            fake_pre = Path(td) / "prebuilt-mi"
            fake_pre.write_bytes(struct.pack("<8I", 0xFEEDFACF, 0x0100000C, 0, 2, 0, 0, 0, 0))
            fake_pre.chmod(0o755)
            chosen = asm.compile_native_macho_inventory(Path(td), Path(td), prebuilt_hint=fake_pre)
            self.assertEqual(chosen, fake_pre.resolve())

            # 4. build_assemble_cmd includes --bundle-runtime on fresh macOS installs only
            fresh_cmd = wiz.build_assemble_cmd(
                host_os="Darwin",
                prebuilt_dir=Path(td) / "pb",
                upstream_dir=Path(td) / "up",
                fw_dir=Path(td) / "fw",
                work_dir=Path(td) / "w",
                disk_size_mib=214415,
                runtime_mirror="ghproxy_org",
            )
            self.assertIn("--bundle-runtime", fresh_cmd)
            self.assertIn("--runtime-mirror", fresh_cmd)

            # 5. Zero-git fallback dry-run uses tarball URL
            st = wiz.WizardState(work_dir=str(Path(td) / "wiz"), mirror_mode="ghproxy_org")
            buf = io.StringIO()
            with mock.patch.object(wiz, "_has_working_git", return_value=False), redirect_stdout(buf):
                wiz.ensure_patched_upstream(st, dry_run=True)
            self.assertIn("免 git tarball+patch", buf.getvalue())
            self.assertIn(".tar.gz", buf.getvalue())

            # 6. Prebuilt zstd fallback helper uses stdlib/module when zstd binary is absent
            fake_zstd_mod = mock.MagicMock()
            with mock.patch.object(pb.shutil, "which", return_value=None):
                with mock.patch.object(pb, "_import_zstd_module", return_value=("stdlib", fake_zstd_mod)):
                    src_f = Path(td) / "a.tar"
                    src_f.write_bytes(b"hello-zstd")
                    dst_f = Path(td) / "a.tar.zst"
                    cm = mock.MagicMock()
                    cm.__enter__.return_value = io.BytesIO()
                    cm.__exit__.return_value = False
                    fake_zstd_mod.open.return_value = cm
                    pb._zstd_compress(src_f, dst_f)
                    fake_zstd_mod.open.assert_called_once()

            # 7. elden-sign-boot.py imports & repack-v4 work with zero third-party 'cryptography'
            res_sb = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import sys; sys.modules['cryptography'] = None; "
                        "import importlib.util; "
                        f"s = importlib.util.spec_from_file_location('sb', {str(REPO_ROOT / 'scripts/elden-sign-boot.py')!r}); "
                        "m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                        "assert hasattr(m, 'repack_v2_to_gki_v4') and hasattr(m, '_verify_rsa4096_sha256_pkcs1v15')"
                    ),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_sb.returncode, 0, res_sb.stderr)

    def test_installer_image_cache_auto_refreshes_on_remote_sha256_change(self) -> None:
        """Online ensure_on_device_installer_image() must re-download a stale cached image when
        the remote .sha256 changes, reuse an up-to-date cache without re-downloading, and
        preserve offline mode + external user-supplied paths."""
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            wd = Path(td) / "work"
            st = wiz.WizardState.load(wd)
            st.mirror_mode = "direct"

            old_bytes = b"OLD_INSTALLER_V1"
            new_bytes = b"NEW_INSTALLER_V2_FIXED"
            new_sha = hashlib.sha256(new_bytes).hexdigest()

            cache_dir = wd / "installer-img" / wiz.DEFAULT_RELEASE_TAG
            cache_dir.mkdir(parents=True)
            img_dst = cache_dir / wiz.INSTALLER_IMG_NAME
            img_dst.write_bytes(old_bytes)
            # Simulate a previous wizard run that saved the cached image path
            st.installer_img_path = str(img_dst.resolve())

            downloaded: list[str] = []

            def fake_dl(url: str, dst: Path, *, state=None):
                downloaded.append(dst.name)
                if dst.name == wiz.INSTALLER_SHA_NAME:
                    dst.write_text(f"{new_sha}  {wiz.INSTALLER_IMG_NAME}\n", encoding="utf-8")
                else:
                    dst.write_bytes(new_bytes)

            with mock.patch.object(wiz, "_download_with_progress", side_effect=fake_dl):
                # 1. Stale cached image must be refreshed automatically
                out1 = wiz.ensure_on_device_installer_image(st, dry_run=False)
                self.assertEqual(out1, img_dst.resolve())
                self.assertEqual(img_dst.read_bytes(), new_bytes)
                self.assertEqual(downloaded, [wiz.INSTALLER_SHA_NAME, wiz.INSTALLER_IMG_NAME])

                # 2. Second run with matching SHA-256 reuses cache without re-downloading the .img
                downloaded.clear()
                out2 = wiz.ensure_on_device_installer_image(st, dry_run=False)
                self.assertEqual(out2, img_dst.resolve())
                self.assertEqual(downloaded, [wiz.INSTALLER_SHA_NAME])

                # 3. Offline mode returns cached image without touching network
                downloaded.clear()
                st.mirror_mode = "offline"
                out3 = wiz.ensure_on_device_installer_image(st, dry_run=False)
                self.assertEqual(out3, img_dst.resolve())
                self.assertEqual(downloaded, [])

    def test_pitfall119_self_update_default_mirror_and_download_fallback(self) -> None:
        """Pitfall #119: fresh on-tablet elden-self-update defaults to ghproxy_org (matching
        built-in Python bootstrap), and GitHub downloads automatically fail over across mirrors
        on timeout / corrupt payload without aborting mid-update."""
        import importlib.util
        import urllib.error

        spec = importlib.util.spec_from_file_location(
            "elden_self_update_p119", REPO_ROOT / "tools/EldenOta/elden-self-update.py"
        )
        assert spec and spec.loader
        su = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(su)

        with tempfile.TemporaryDirectory() as td:
            wd = Path(td) / "self-update-cache"
            # 1. Fresh state aligns with ghproxy_org instead of direct
            st_fresh = su.init_self_update_state(wd, persist=True)
            self.assertEqual(st_fresh.mirror_mode, "ghproxy_org")
            self.assertEqual(wiz.WizardState.load(wd).mirror_mode, "ghproxy_org")

            # 2. Explicit --mirror direct is still respected and persisted
            st_direct = su.init_self_update_state(wd, mirror="direct", persist=True)
            self.assertEqual(st_direct.mirror_mode, "direct")
            self.assertEqual(su.init_self_update_state(wd, persist=True).mirror_mode, "direct")

            # 3. Reproduce exact screenshot failure: direct succeeds for small metadata files,
            #    times out on elden-prebuilt-boot.tar.zst -> auto-failover to ghproxy_org!
            payloads = {
                "prebuilt-manifest.json": b'{"profile":"test"}\n',
                "elden-prebuilt-boot.tar.zst": b"BOOT_ARCHIVE_BYTES",
                "elden-prebuilt-kernel.tar.zst": b"KERNEL_ARCHIVE_BYTES",
                "elden-prebuilt-userland.tar.zst": b"USERLAND_ARCHIVE_BYTES",
            }
            sums_lines = [
                f"{hashlib.sha256(data).hexdigest()}  {name}"
                for name, data in payloads.items()
            ]
            sums_bytes = ("\n".join(sums_lines) + "\n").encode("utf-8")

            seen_urls: list[tuple[str, str]] = []

            def fake_dl(url: str, dst: Path, *, state=None):
                seen_urls.append((dst.name, url))
                is_direct = not url.startswith("https://gh-proxy.org/") and not url.startswith("https://wget.la/")
                if dst.name == "PREBUILT-SHA256SUMS":
                    dst.write_bytes(sums_bytes)
                    return dst
                if is_direct and dst.name == "elden-prebuilt-boot.tar.zst":
                    raise urllib.error.URLError("timed out")
                # Also verify bad SHA-256 from ghproxy_org on kernel falls back to wget_la
                if url.startswith("https://gh-proxy.org/") and dst.name == "elden-prebuilt-kernel.tar.zst":
                    dst.write_bytes(b"CORRUPTED_KERNEL")
                    return dst
                dst.write_bytes(payloads[dst.name])
                return dst

            with (
                mock.patch.object(wiz, "_download_with_progress", side_effect=fake_dl),
                mock.patch.object(wiz, "run_cmd"),
            ):
                out_dir = wiz.ensure_prebuilt_archives(st_direct, tag="v1.0.2-elden", dry_run=False)
                self.assertTrue((out_dir / "elden-prebuilt-boot.tar.zst").is_file())
                self.assertEqual(
                    (out_dir / "elden-prebuilt-kernel.tar.zst").read_bytes(),
                    payloads["elden-prebuilt-kernel.tar.zst"],
                )
                # Final mirror persisted after kernel failover should be wget_la
                self.assertEqual(st_direct.mirror_mode, "wget_la")
                self.assertEqual(wiz.WizardState.load(wd).mirror_mode, "wget_la")
                # Boot archive was retried via gh-proxy.org after direct timed out
                boot_urls = [u for n, u in seen_urls if n == "elden-prebuilt-boot.tar.zst"]
                self.assertEqual(len(boot_urls), 2)
                self.assertTrue(boot_urls[0].startswith("https://github.com/"))
                self.assertTrue(boot_urls[1].startswith("https://gh-proxy.org/https://github.com/"))

            # 4. Explicit proxy / custom modes do NOT silently bypass to public mirrors
            st_proxy = wiz.WizardState(work_dir=str(wd), mirror_mode="proxy", proxy_url="http://127.0.0.1:7890")
            self.assertEqual(wiz.candidate_mirror_modes(st_proxy), ["proxy"])
            st_custom = wiz.WizardState(work_dir=str(wd), mirror_mode="custom", custom_mirror_prefix="https://my.mirror/")
            self.assertEqual(wiz.candidate_mirror_modes(st_custom), ["custom"])


if __name__ == "__main__":
    unittest.main()
