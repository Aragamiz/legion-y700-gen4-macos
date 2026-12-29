#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Unit tests for the bundled public AOSP testkey and cross-platform GUI wizard (elden_gui.py)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import elden as wiz  # noqa: E402
import elden_gui as gui  # noqa: E402


class TestBundledPublicAospTestkey(unittest.TestCase):
    def test_bundled_key_exists_and_matches_exact_aosp_sha1(self) -> None:
        status = gui.get_bundled_aosp_key_status()
        self.assertTrue(status["present"], "keys/aosp_testkey_rsa4096.pem must be bundled")
        self.assertTrue(status["sha1_ok"], "bundled key must match AOSP public testkey SHA-1")
        self.assertEqual(status["sha1_prefix"], wiz.AOSP_TESTKEY_PUB_SHA1[:12])

    def test_ensure_aosp_testkey_uses_bundled_key_offline_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = wiz.WizardState(work_dir=td, mirror_mode="offline")
            resolved = wiz.ensure_aosp_testkey(st, dry_run=False)
            self.assertEqual(resolved, wiz.BUNDLED_AOSP_TESTKEY.resolve())
            self.assertEqual(st.avb_key_path, str(wiz.BUNDLED_AOSP_TESTKEY.resolve()))

    def test_no_disliked_wording_in_wizard_sources(self) -> None:
        for rel in ("elden.py", "elden_gui.py", "scripts/gui_assets.py"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("傻瓜式", txt, f"Disallowed wording found in {rel}")


class TestEldenGuiServerAndApi(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.work_dir = Path(self._td.name)
        self.httpd, self.token, self.ctrl = gui.create_gui_server(work_dir=self.work_dir, port=0)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self._td.cleanup()

    def _get(self, path: str) -> tuple[int, str]:
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post(self, path: str, payload: dict, *, token: str | None = None, origin: str | None = None) -> tuple[int, dict]:
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-Elden-Token"] = token
        if origin is not None:
            headers["Origin"] = origin
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_index_html_modern_web_standards_and_accessibility(self) -> None:
        code, html = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn('<meta name="color-scheme" content="light dark">', html)
        self.assertIn("color-scheme: light dark;", html)
        self.assertIn("overscroll-behavior: contain;", html)
        self.assertIn('<dialog id="dlg-confirm"', html)
        self.assertIn('id="android-resize-note"', html)
        self.assertIn("Recovery 执行 Format data", html)
        self.assertIn('id="btn-dlg-cancel" autofocus', html)
        self.assertIn("公开 AOSP 绿锁密钥已内置", html)
        self.assertIn("#007aff", html)  # Authentic Apple macOS System Blue
        self.assertIn("native-mac", html)
        self.assertIn("eldenNative", html)
        self.assertIn("action-stack", html)
        self.assertIn("cardPopIn", html)
        self.assertIn("slideInRight", html)
        self.assertIn("prefers-reduced-motion", html)
        self.assertIn("coach-prep", html)
        self.assertIn('class="progress-timeline"', html)
        self.assertIn("pointer-events: none;", html)
        self.assertIn('id="btn-top-back"', html)
        self.assertIn('id="boot-rescue-box"', html)
        self.assertIn('id="btn-clean-cache"', html)
        self.assertIn('id="btn-import-rom-dir"', html)
        self.assertIn('id="edl-radar-prep"', html)
        self.assertIn('id="edl-radar-run"', html)
        self.assertIn("updateRunGate", html)
        self.assertIn("1139398175", html)
        self.assertNotIn("step-chip", html)  # Sidebar progress timeline must NOT be clickable jump tabs
        self.assertEqual(html.count('class="action-card'), 4)
        self.assertIn(self.token, html)

    def test_boot_image_classifier_and_cache_cleanup_preserves_backups(self) -> None:
        import struct
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Synthetic stock Android v4 boot image
            stock = bytearray(16384)
            stock[:8] = b"ANDROID!"
            struct.pack_into("<I", stock, 8, 4096)   # kernel_size
            struct.pack_into("<I", stock, 40, 4)     # header_version = 4
            stock[4096:4128] = b"Linux version 6.6.30-android15"
            p_stock = root / "stock_boot_a.img"
            p_stock.write_bytes(stock)
            c_stock = gui.classify_boot_image_content(p_stock)
            self.assertEqual(c_stock["kind"], "stock_android")
            self.assertTrue(c_stock["has_android_kernel"])

            # 2. Synthetic on-device installer boot image
            inst = bytearray(stock)
            inst[44:62] = b"erhai.installer=1\x00"
            p_inst = root / "installer_boot.img"
            p_inst.write_bytes(inst)
            c_inst = gui.classify_boot_image_content(p_inst)
            self.assertEqual(c_inst["kind"], "elden_installer")
            self.assertFalse(c_inst["has_android_kernel"])

            # 3. Synthetic single-OS macOS UEFI boot image
            uefi = bytearray(stock)
            uefi[4096:4111] = b"UEFI SHIM armed"
            p_uefi = root / "macos_single.img"
            p_uefi.write_bytes(uefi)
            c_uefi = gui.classify_boot_image_content(p_uefi)
            self.assertEqual(c_uefi["kind"], "macos_single_uefi")
            self.assertFalse(c_uefi["has_android_kernel"])

        # 4. /api/clean-cache wipes build caches while strictly preserving backups/
        (self.work_dir / "backups/20261229").mkdir(parents=True)
        (self.work_dir / "backups/20261229/boot_a.img").write_bytes(b"precious-backup")
        (self.work_dir / "installer-img/v1.0.2-elden").mkdir(parents=True)
        (self.work_dir / "installer-img/v1.0.2-elden/old.img").write_bytes(b"0" * 1024)
        code, res = self._post("/api/clean-cache", {}, token=self.token)
        self.assertEqual(code, 200)
        self.assertIn("installer-img", res["removed"])
        self.assertIn("backups", res["preserved"])
        self.assertTrue((self.work_dir / "backups/20261229/boot_a.img").is_file())
        self.assertFalse((self.work_dir / "installer-img").exists())

    def test_native_macos_shell_sources_present_and_clean(self) -> None:
        for rel in (
            "tools/EldenWizard/EldenWizard.swift",
            "tools/EldenWizard/WizardIcon.swift",
            "tools/EldenWizard/build_elden_wizard.sh",
        ):
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing native shell file: {rel}")
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("傻瓜式", txt)
        swift_txt = (REPO_ROOT / "tools/EldenWizard/EldenWizard.swift").read_text(encoding="utf-8")
        self.assertIn("NSVisualEffectView", swift_txt)
        self.assertIn("WKWebView", swift_txt)
        self.assertIn("ELDEN_GUI_READY ", swift_txt)

    def test_windows_webview2_shell_icon_and_pure_python_restore_xml(self) -> None:
        for rel in (
            "tools/EldenWizardWin/EldenWizardWin.csproj",
            "tools/EldenWizardWin/Program.cs",
            "tools/EldenWizardWin/gen_win_icon.py",
            ".github/workflows/build-wizard-apps.yml",
        ):
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing Windows/CI file: {rel}")
            self.assertNotIn("傻瓜式", p.read_text(encoding="utf-8"))

        # Verify pure-Python .ico generator produces valid PNG-in-ICO
        import importlib.util
        spec = importlib.util.spec_from_file_location("gen_win_icon", REPO_ROOT / "tools/EldenWizardWin/gen_win_icon.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            ico = Path(td) / "EldenWizard.ico"
            mod.write_ico(ico)
            raw = ico.read_bytes()
            self.assertEqual(raw[:6], b"\x00\x00\x01\x00\x01\x00")
            self.assertEqual(raw[22:30], b"\x89PNG\r\n\x1a\n")

            # Verify pure-Python Windows restore boot XML passes verify_release.py redline gate
            xml_p = Path(td) / "restore_boot_a.xml"
            gui._write_pure_python_restore_boot_xml(
                xml_p,
                boot_filename="boot_a.img",
                boot_start_sector=113318,
                slot="a",
            )
            import subprocess
            res = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts/verify_release.py"),
                    "--config", str(REPO_ROOT / "config/elden_config.toml"),
                    "--xml", str(xml_p),
                    "--allow-boot-a",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"Pure-Python restore XML failed gate: {res.stdout}\n{res.stderr}")

    def test_scan_rom_directory_auto_imports_9008_and_guides_third_party_ports(self) -> None:
        import struct
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Case A: Extracted 9008 ROM folder (nested under images/)
            rom_dir = root / "lenovo_9008_rom"
            (rom_dir / "images").mkdir(parents=True)
            (rom_dir / "prog_firehose_ddr.elf").write_bytes(b"\x7fELF" + b"\x00" * 64)
            stock = bytearray(16384)
            stock[:8] = b"ANDROID!"
            struct.pack_into("<I", stock, 8, 4096)
            struct.pack_into("<I", stock, 40, 4)
            stock[4096:4128] = b"Linux version 6.6.30-android15"
            (rom_dir / "images/boot.img").write_bytes(stock)
            (rom_dir / "images/gpt_main0.bin").write_bytes(b"\x00" * 24576)
            (rom_dir / "images/gpt_backup0.bin").write_bytes(b"\x00" * 20480)
            (rom_dir / "images/gpt_main4.bin").write_bytes(b"\x00" * 24576)

            code, res = self._post("/api/scan-rom-dir", {"path": str(rom_dir), "slot": "a"}, token=self.token)
            self.assertEqual(code, 200)
            self.assertFalse(res["is_third_party_or_fastboot_rom"])
            self.assertEqual(res["found_count"], 5)
            self.assertTrue(res["found"]["firehose_path"].endswith("prog_firehose_ddr.elf"))
            self.assertTrue(res["found"]["stock_boot"].endswith("boot.img"))
            self.assertTrue(res["found"]["gpt_main0"].endswith("gpt_main0.bin"))

            # Case B: Third-party OriginOS / ColorOS Fastboot/Recovery port package
            port_dir = root / "originos_port"
            port_dir.mkdir()
            (port_dir / "payload.bin").write_bytes(b"CrAU")
            (port_dir / "flash_all.bat").write_text("fastboot flash super super.img\n", encoding="utf-8")
            code2, res2 = self._post("/api/scan-rom-dir", {"path": str(port_dir), "slot": "a"}, token=self.token)
            self.assertEqual(code2, 200)
            self.assertTrue(res2["is_third_party_or_fastboot_rom"])
            self.assertIn("橘子 / ColorOS", res2["note"])

    def test_bootstrap_reports_bundled_key_and_mirrors(self) -> None:
        code, body = self._get("/api/bootstrap")
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertTrue(data["bundled_key"]["sha1_ok"])
        self.assertIn("ghproxy_org", data["mirrors"])
        self.assertIn("env", data)

    def test_csrf_and_origin_enforcement(self) -> None:
        code1, _ = self._post("/api/layout-preview", {"sku_gb": 512, "preset": "android-macos"})
        self.assertEqual(code1, 403)
        code2, _ = self._post(
            "/api/layout-preview",
            {"sku_gb": 512, "preset": "android-macos"},
            token=self.token,
            origin="https://evil.example",
        )
        self.assertEqual(code2, 403)

    def test_layout_preview_clamps_and_sums_to_100_percent(self) -> None:
        for sku in (256, 512, 1024):
            for preset in ("macos-only", "android-macos", "android-linux-macos"):
                code, res = self._post(
                    "/api/layout-preview",
                    {"sku_gb": sku, "preset": preset, "android_gib": 9999, "linux_gib": 9999, "shared_gib": 500},
                    token=self.token,
                )
                self.assertEqual(code, 200)
                self.assertGreaterEqual(res["macos_gib"], 64)
                self.assertEqual(
                    res["android_gib"] + res["linux_gib"] + res["shared_gib"] + res["macos_gib"],
                    res["usable_gib"],
                )
                self.assertEqual(sum(res["pct"].values()), 100)

    def test_dry_run_jobs_complete_cleanly(self) -> None:
        for action, extra in (
            ("backup_9008", {"slot": "a"}),
            ("tablet_installer", {"slot": "a", "unlocked_bl": False}),
            ("pc_install", {"preset": "android-linux-macos", "android_gib": 128, "linux_gib": 96, "include_linux_rootfs": True}),
            ("restore_android", {"slot": "a", "restore_gpt": True}),
        ):
            code, started = self._post(
                "/api/job/start",
                {"action": action, "config": dict(extra, dry_run=True)},
                token=self.token,
            )
            self.assertEqual(code, 200, f"failed to start {action}: {started}")
            jid = started["job_id"]
            deadline = time.time() + 10.0
            final = None
            while time.time() < deadline:
                sc, body = self._get(f"/api/job/status?id={jid}&since=0")
                self.assertEqual(sc, 200)
                st = json.loads(body)
                if st["status"] != "running":
                    final = st
                    break
                time.sleep(0.05)
            self.assertIsNotNone(final, f"job {action} timed out")
            self.assertEqual(final["status"], "done", f"job {action} failed: {final}")
            self.assertEqual(final["percent"], 100)
            self.assertTrue(len(final["lines"]) >= 1, f"job {action} produced no log lines")
            if action == "backup_9008":
                # Every read-only backup qdl call MUST pass -R (--skip-reset) so tablet stays in 9008!
                qdl_lines = [ln for ln in final["lines"] if "qdl" in ln]
                self.assertEqual(len(qdl_lines), 2)
                for ln in qdl_lines:
                    self.assertIn(" -R ", ln, f"Backup qdl command missing -R (--skip-reset): {ln}")


if __name__ == "__main__":
    unittest.main()
