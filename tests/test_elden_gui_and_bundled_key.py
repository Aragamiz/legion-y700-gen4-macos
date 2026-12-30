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
from firehose_fixture import make_loader

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import elden as wiz  # noqa: E402
import elden_gui as gui  # noqa: E402
from elden_wizard import edl  # noqa: E402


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
        from test_multiboot_toolkit import make_synthetic_android_v4_boot

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Synthetic stock Android v4 boot image
            stock, _ = make_synthetic_android_v4_boot()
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
            uefi[4224:4239] = b"UEFI SHIM armed"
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
            "Elden一键向导.command",
        ):
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing native shell file: {rel}")
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("傻瓜式", txt)
        swift_txt = (REPO_ROOT / "tools/EldenWizard/EldenWizard.swift").read_text(encoding="utf-8")
        self.assertIn("NSVisualEffectView", swift_txt)
        self.assertIn("WKWebView", swift_txt)
        self.assertIn("ELDEN_GUI_READY ", swift_txt)
        # Regression guard: macOS EldenWizard.app must prioritize bundled Python 3.14 and probe `import tomllib`
        # so Apple CLT /usr/bin/python3 (3.9.6) can never crash elden_gui.py with ModuleNotFoundError: tomllib.
        self.assertIn("python/bin/python3", swift_txt)
        self.assertIn("import tomllib", swift_txt)
        self.assertIn("pythonSupportsTomllib", swift_txt)
        self.assertIn("PYTHONNOUSERSITE", swift_txt)
        self.assertIn("未找到 Python 3.11+ 运行环境", swift_txt)

        wf_txt = (REPO_ROOT / ".github/workflows/build-wizard-apps.yml").read_text(encoding="utf-8")
        self.assertIn("scripts/elden_runtime.py ensure", wf_txt)
        self.assertIn("Contents/Resources/python", wf_txt)
        self.assertIn("MAC_BUNDLE_SMOKE_OK", wf_txt)
        self.assertIn("patches/v1.0.0-elden", wf_txt)
        self.assertIn("tools/EldenOta/elden-self-update.py", wf_txt)
        self.assertIn("ensure_patched_upstream", wf_txt)
        secret = "sample password ' $"
        command = gui.macos_assembly_command(["python3", "--password", secret], {})
        self.assertIn("with administrator privileges", command[2])
        self.assertEqual(command[-1], secret)
        self.assertNotIn(secret, wiz.display_command(command))
        job = gui.JobRecord("test", "pc_install")
        job.run_subproc(command, dry_run=True)
        self.assertNotIn(secret, "".join(job.lines))
        self.assertIn("codesign --verify --deep --strict", wf_txt)

        cmd_txt = (REPO_ROOT / "Elden一键向导.command").read_text(encoding="utf-8")
        self.assertIn("resolve_python311", cmd_txt)
        self.assertIn("import tomllib", cmd_txt)
        self.assertIn("scripts/elden_runtime.py", cmd_txt)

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
            import elden_restore
            stock = Path(td) / "stock.img"
            with stock.open("wb") as stream:
                stream.truncate(96 << 20)
            xml_p = elden_restore.stage_plan(Path(td), "a", stock, None, None, None)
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
        from test_multiboot_toolkit import make_synthetic_android_v4_boot

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Case A: Extracted 9008 ROM folder (nested under images/)
            rom_dir = root / "lenovo_9008_rom"
            (rom_dir / "images").mkdir(parents=True)
            (rom_dir / "prog_firehose_ddr.elf").write_bytes(make_loader())
            stock, _ = make_synthetic_android_v4_boot()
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

    def test_layout_inspection_reports_broken_slot_and_mismatched_tail(self):
        from test_multiboot_toolkit import make_synthetic_stock_lun0_gpt
        from test_on_device_installer import make_gpt4
        import elden_gpt_carve as gpt
        from elden_wizard import backup

        paths = {key: self.work_dir / f"{key}.bin" for key in ("gpt_main0", "gpt_backup0", "gpt_main4")}
        payload = {key: str(path) for key, path in paths.items()}
        pair = gpt.carve_lun0_gpt(make_synthetic_stock_lun0_gpt())
        paths["gpt_main0"].write_bytes(pair["primary_blob"])
        paths["gpt_backup0"].write_bytes(pair["backup_blob"])
        table = paths["gpt_main4"]
        make_gpt4(table, "a", unbootable=True)
        code, result = self._post("/api/inspect", {**payload, "slot": "a"}, token=self.token)
        self.assertEqual(code, 200)
        self.assertTrue(result["gpt"]["backup_checked"])
        self.assertEqual(result["gpt"]["existing_systems"], ["macos"])
        self.assertFalse(result["lun4"]["ok"])
        self.assertTrue(result["lun4"]["slots"]["boot_a"]["unbootable"])
        self.assertEqual(result["lun4"]["slots"]["boot_a"]["retries"], 6)
        with self.assertRaisesRegex(ValueError, "unbootable"):
            backup.check_install_backups("a", table)
        make_gpt4(table, "b")
        with self.assertRaisesRegex(ValueError, "B 槽"):
            backup.check_install_backups("a", table)
        paths["gpt_backup0"].write_bytes(bytes(gpt.BACKUP_GPT_BYTES))
        code, result = self._post("/api/inspect", {**payload, "slot": "b"}, token=self.token)
        self.assertFalse(result["gpt"]["ok"])
        self.assertTrue(result["lun4"]["ok"])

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
            ("update_macos", {"ota_channel": "dbg3", "ssh_host": "user@tablet.local"}),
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
            if action == "update_macos":
                push, = [line for line in final["lines"] if "ota_push.sh" in line]
                self.assertIn("--host user@tablet.local --dbg3 --reboot", push)
            if action == "backup_9008":
                # Every read-only backup qdl call MUST pass -R (--skip-reset) so tablet stays in 9008!
                qdl_lines = [ln for ln in final["lines"] if "qdl" in ln]
                self.assertEqual(len(qdl_lines), 2)
                for ln in qdl_lines:
                    self.assertIn(" -R ", ln, f"Backup qdl command missing -R (--skip-reset): {ln}")

    def _run_job_to_completion(self, action: str, config: dict) -> dict:
        code, started = self._post("/api/job/start", {"action": action, "config": config}, token=self.token)
        self.assertEqual(code, 200, f"failed to start {action}: {started}")
        jid = started["job_id"]
        deadline = time.time() + 10.0
        while time.time() < deadline:
            sc, body = self._get(f"/api/job/status?id={jid}&since=0")
            self.assertEqual(sc, 200)
            st = json.loads(body)
            if st["status"] != "running":
                return st
            time.sleep(0.05)
        self.fail(f"job {action} timed out")

    def test_firehose_selection_and_job_start_reject_renamed_abl(self) -> None:
        from test_avb_downgrade_diag import _build_synthetic_abl_pe

        loader = self.work_dir / "prog_firehose_ddr.elf"
        cfg = {"firehose_path": str(loader)}
        loader.write_bytes(make_loader())
        code, result = self._post("/api/inspect", cfg, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(result["firehose"], {"ok": True, "size": loader.stat().st_size, "pinned": False})

        compressed, _ = _build_synthetic_abl_pe(False, False)
        loader.write_bytes(make_loader(b"_FVH" + compressed))
        code, result = self._post("/api/inspect", cfg, token=self.token)
        self.assertEqual(code, 200)
        self.assertFalse(result["firehose"]["ok"])
        self.assertIn("LinuxLoader", result["firehose"]["error"])
        before = self.ctrl.state.firehose_path
        for action in ("backup_9008", "pc_install", "tablet_installer", "restore_android"):
            with self.subTest(action=action):
                code, result = self._post("/api/job/start", {"action": action, "config": cfg}, token=self.token)
                self.assertEqual(code, 400, result)
                self.assertIn("prog_firehose_ddr.elf", result["error"])
                self.assertEqual(self.ctrl.jobs, {})
                self.assertEqual(self.ctrl.state.firehose_path, before)

        job = self._run_job_to_completion("update_macos", dict(cfg, dry_run=True, ota_channel="local_only"))
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(self.ctrl.state.firehose_path, before)

    def test_firehose_discovery_skips_invalid_first_candidate(self) -> None:
        bad = self.work_dir / "prog_firehose_ddr.elf"
        bad.write_bytes(make_loader(b"LinuxLoader"))
        self.assertNotIn("firehose_path", gui.scan_rom_directory(self.work_dir)["found"])
        good = self.work_dir / "xbl_s_devprg_ns.melf"
        good.write_bytes(make_loader(elf64=True))
        self.assertEqual(wiz.auto_discover_firehose([self.work_dir]), good.resolve())
        code, result = self._post("/api/scan-rom-dir", {"path": str(self.work_dir)}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(result["found"]["firehose_path"], str(good.resolve()))

    def test_unlocked_bl_tablet_installer_with_and_without_firehose(self) -> None:
        # 1. Unlocked BL + Firehose provided -> MUST use --unlocked-9008 and proceed to qdl dry-run/flash!
        fake_fh = self.work_dir / "prog_firehose_ddr.elf"
        fake_fh.write_bytes(make_loader())
        st_9008 = self._run_job_to_completion(
            "tablet_installer",
            {"slot": "a", "unlocked_bl": True, "firehose_path": str(fake_fh), "dry_run": True},
        )
        self.assertEqual(st_9008["status"], "done", st_9008)
        joined_9008 = "\n".join(st_9008["lines"])
        self.assertIn("--unlocked-9008", joined_9008)
        self.assertNotIn("--inspect-only", joined_9008)
        # Ensure qdl dry-run / flash commands are emitted (not early-returned!)
        if self.ctrl.env["tools"].get("qdl") or Path(gui._resolve_qdl_executable()).is_file():
            self.assertIn("flash_installer_boot_a.xml", joined_9008)

        # 2. Unlocked BL WITHOUT Firehose and WITHOUT stock_boot -> still emits AVB-signed 96 MiB image for Fastboot
        st_fb = self._run_job_to_completion(
            "tablet_installer",
            {"slot": "a", "unlocked_bl": True, "firehose_path": "", "stock_boot": "", "dry_run": True},
        )
        self.assertEqual(st_fb["status"], "done", st_fb)
        joined_fb = "\n".join(st_fb["lines"])
        self.assertIn("--unlocked-9008", joined_fb)
        self.assertIn("--image-only", joined_fb)
        self.assertIn("未选取高通 9008 引导文件", st_fb["summary"])
        self.assertIn("fastboot boot", st_fb["summary"])
        self.assertIn("elden-installer-unlocked.img", st_fb["summary"])

    def test_unlocked_9008_prep_emits_exact_96mib_avb_signed_gki_v4_and_lun4_only_xml(self) -> None:
        import importlib.util
        import struct
        import tomllib
        import xml.etree.ElementTree as ET

        prep_spec = importlib.util.spec_from_file_location("elden_installer_prep_t", REPO_ROOT / "scripts/elden-installer-prep.py")
        prep = importlib.util.module_from_spec(prep_spec)
        sys.modules["elden_installer_prep_t"] = prep
        prep_spec.loader.exec_module(prep)

        sign_spec = importlib.util.spec_from_file_location("elden_sign_boot_t", REPO_ROOT / "scripts/elden-sign-boot.py")
        sign_mod = importlib.util.module_from_spec(sign_spec)
        sys.modules["elden_sign_boot_t"] = sign_mod
        sign_spec.loader.exec_module(sign_mod)

        # Build a minimal valid GKI v4 installer image (header_version=4, header_size=1584, ARMd @ +0x38)
        kernel = bytearray(8192)
        kernel[56:60] = b"ARMd"
        hdr = bytearray(4096)
        struct.pack_into("<8sIIII16sI", hdr, 0, b"ANDROID!", len(kernel), 0, 0, 1584, b"\x00" * 16, 4)
        inst_path = self.work_dir / "elden-installer-gki-v4.img"
        inst_path.write_bytes(bytes(hdr) + bytes(kernel))

        cfg = tomllib.loads((REPO_ROOT / "config/elden_config.toml").read_text(encoding="utf-8"))
        out_dir = self.work_dir / "prep-unlocked-a"
        fastboot = prep.prepare_unlocked_bl_installer(inst_path, out_dir, cfg=cfg, slot="b", image_only=True)
        self.assertIsNone(fastboot["qdl_xml"])
        self.assertEqual(Path(fastboot["signed_image"]).stat().st_size, 96 << 20)
        res = prep.prepare_unlocked_bl_installer(inst_path, out_dir, cfg=cfg, slot="a")
        self.assertEqual(res["route"], "unlocked_bl_9008")
        self.assertTrue(res["avb_signed"])
        out_img = Path(res["signed_image"])
        self.assertEqual(out_img.stat().st_size, 100_663_296)
        # MUST carry a valid AVB0/AVBf footer so TB322FC unlocked ABL does not fail with Load Error
        avb_rep = sign_mod.inspect_avb_boot(out_img, expected_rollback_index=0)
        self.assertTrue(avb_rep["passed"], avb_rep)
        self.assertTrue(avb_rep["pubkey_matches_aosp_testkey"])

        # Also verify inheriting a custom ROM rollback_index (e.g. y700-hyper 1769904000) even if ref fails key check
        ref_boot = self.work_dir / "ref_y700_hyper_boot.img"
        raw_ref = bytearray(out_img.read_bytes())
        vb_off = avb_rep["vbmeta_offset"]
        struct.pack_into(">Q", raw_ref, vb_off + 112, 1769904000)
        ref_boot.write_bytes(bytes(raw_ref))
        out_dir_ref = self.work_dir / "prep-unlocked-ref"
        res_ref = prep.prepare_unlocked_bl_installer(inst_path, out_dir_ref, cfg=cfg, stock_boot=ref_boot, slot="a")
        self.assertEqual(res_ref["rollback_index"], 1769904000)
        self.assertTrue(sign_mod.inspect_avb_boot(Path(res_ref["signed_image"]), expected_rollback_index=1769904000)["passed"])

        # XML must strictly target LUN4 boot_a ONLY (zero LUN0 writes)
        root = ET.parse(res["qdl_xml"]).getroot()
        progs = list(root.iter("program"))
        self.assertEqual(len(progs), 1)
        self.assertEqual(progs[0].attrib["physical_partition_number"], "4")
        self.assertEqual(progs[0].attrib["label"], "boot_a")
        self.assertEqual(progs[0].attrib["filename"], "elden-installer-unlocked.img")

        # Also verify build_installer_prep_cmd preserves --gpt4 on Slot A when seeding inactive boot_b
        cmd_a_seed = wiz.build_installer_prep_cmd(
            installer_img=inst_path,
            out_dir=out_dir,
            stock_boot=self.work_dir / "boot_a.img",
            unlocked_bl=True,
            flash_via_9008=True,
            slot="a",
            gpt4=self.work_dir / "gpt_main4.bin",
            seed_inactive_boot=True,
        )
        self.assertIn("--unlocked-9008", cmd_a_seed)
        self.assertIn("--gpt4", cmd_a_seed)
        self.assertIn("--seed-inactive-boot", cmd_a_seed)
        self.assertIn("--stock-boot", cmd_a_seed)

    def test_subproc_decodes_gbk_chinese_output_and_stages_ascii_firehose(self) -> None:
        # 1. Regression for Chinese Windows GBK path output ('刷机匣高通资源包-2025.11.9' has 0xbb in '机')
        gbk_line = "qdl: open C:\\Users\\Administrator\\Downloads\\Y700\\刷机匣高通资源包-2025.11.9\\devprg\n".encode("gbk")
        decoded = gui._decode_subproc_line(gbk_line)
        self.assertIn("刷机匣高通资源包-2025.11.9", decoded)
        self.assertEqual(gui._decode_subproc_line(b"\xff\xfe\xbb"), "\ufffd\ufffd\ufffd")

        # 2. Live subprocess emitting raw GBK bytes must NEVER crash run_subproc with UnicodeDecodeError
        job = gui.JobRecord("gbk-test", "tablet_installer")
        py_code = (
            "import sys; "
            "sys.stdout.buffer.write(b'WARN: qdl: unable to open USB device\\n'); "
            "sys.stdout.buffer.write('path=刷机匣高通资源包-2025.11.9\\n'.encode('gbk')); "
            "sys.stdout.buffer.flush()"
        )
        job.run_subproc([sys.executable, "-c", py_code])
        joined = "\n".join(job.lines)
        self.assertIn("unable to open USB device", joined)
        self.assertIn("刷机匣高通资源包-2025.11.9", joined)

        # 3. Firehose loader inside a Chinese directory must be staged to an ASCII relative name
        cn_dir = self.work_dir / "刷机匣高通资源包-2025.11.9"
        cn_dir.mkdir(parents=True, exist_ok=True)
        cn_fh = cn_dir / "Legion_Y700-4_devprg"
        cn_fh.write_bytes(make_loader())
        stage_dir = self.work_dir / "qdl-stage"
        rel_name = gui._stage_firehose_for_qdl(cn_fh, stage_dir, dry_run=False)
        self.assertTrue(rel_name.isascii())
        self.assertEqual((stage_dir / rel_name).read_bytes(), make_loader())

        # 4. One-click WinUSB switch script must prefer direct WHQL qcserlib.inf via pnputil (NO /force!)
        #    and invoke official newdev.dll UpdateDriverForPlugAndPlayDevicesW
        staged_inf = self.work_dir / "qcserlib" / "qcserlib.inf"
        ps1 = edl._build_windows_winusb_switch_ps1(
            self.work_dir / "qcom_usb_userspace_drivers_x64.exe",
            self.work_dir / "switch.log",
            staged_inf_path=staged_inf,
        )
        self.assertIn("newdev.dll", ps1)
        self.assertIn("UpdateDriverForPlugAndPlayDevicesW", ps1)
        self.assertIn("USB\\VID_05C6&PID_9008", ps1)
        self.assertIn("qcserlib.inf", ps1)
        self.assertIn("DEVPKEY_Device_HardwareIds", ps1)
        self.assertIn('pnputil.exe /add-driver "$stagedInf" /install', ps1)
        self.assertNotIn("/add-driver \"$stagedInf\" /install /force", ps1)
        self.assertIn("pnputil.exe /scan-devices", ps1)

        # 5. One-click COM revert script must be locale-independent (no hardcoded oemXX.inf) & handle offline tablet
        rev_ps1 = edl._build_windows_com_revert_ps1(self.work_dir / "revert.log")
        self.assertIn("qcwdfser.inf_*", rev_ps1)
        self.assertIn("qcusbser.inf_*", rev_ps1)
        self.assertIn("pnputil.exe /enum-drivers", rev_ps1)
        self.assertIn("pnputil.exe /delete-driver", rev_ps1)
        self.assertIn("pnputil.exe /scan-devices", rev_ps1)
        self.assertIn("UpdateDriverForPlugAndPlayDevicesW", rev_ps1)
        self.assertNotIn("Published Name", rev_ps1)  # Must NOT rely on English-only pnputil labels

        # 6. Windows WebView2 shell must prompt to revert COM driver on exit ONLY when switchedFromCom is true
        win_cs = (REPO_ROOT / "tools/EldenWizardWin/Program.cs").read_text(encoding="utf-8")
        self.assertIn("winDriverState", win_cs)
        self.assertIn("/api/revert-win-driver", win_cs)
        self.assertIn("OnWizardFormClosing", win_cs)

    def test_pitfall131_windows_whql_qcserlib_direct_extract_qusb_bulk_and_uac_quoting(self) -> None:
        import io
        import zipfile

        # 1. Direct extraction of WHQL qcserlib.inf + qcserlib.cat from a signed self-extracting .exe payload
        #    (even with PE prefix + trailing Authenticode signature bytes after ZIP EOCD)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "drivers\\qcserlib.inf",
                "[Version]\nCatalogFile = qcserlib.cat\n[libusb_Install]\nInclude = winusb.inf\n"
                "%QcomDevice90080% = libusb_Install, USB\\VID_05C6&PID_9008\n",
            )
            zf.writestr("drivers\\qcserlib.cat", b"FAKE_WHQL_CATALOG_DER_BYTES")
            zf.writestr("drivers\\qcfilter.inf", "[Version]\n; must NOT be extracted\n")
        fake_exe = self.work_dir / "qcom_usb_userspace_drivers_x64.exe"
        fake_exe.write_bytes(b"MZ" + b"\x00" * 128 + buf.getvalue() + b"AUTHENTICODE_SIG_TAIL" * 8)

        out_dir = self.work_dir / "extracted_qcserlib"
        extracted_inf = edl._extract_qcserlib_from_qcom_exe(fake_exe, out_dir)
        self.assertEqual(extracted_inf, out_dir / "qcserlib.inf")
        self.assertTrue((out_dir / "qcserlib.cat").is_file())
        self.assertFalse((out_dir / "qcfilter.inf").exists())

        # 2. Driverless QUSB_BULK 9008 device (SPDRP_SERVICE == "") MUST require WinUSB and NEVER turn green
        self.assertEqual(edl._classify_windows_9008_driver("QUSB_BULK_CID:045A_SN:BD22DCAA", ""), (True, True))
        self.assertEqual(edl._classify_windows_9008_driver("Qualcomm HS-USB QDLoader 9008 (COM3)", "qcusbser"), (True, False))
        self.assertEqual(edl._classify_windows_9008_driver("Qualcomm HS-USB QDLoader 9008 (COM3)", ""), (True, False))
        self.assertEqual(edl._classify_windows_9008_driver("Qualcomm HS-USB QDLoader 9008", "WinUSB"), (False, False))
        self.assertEqual(edl._classify_windows_9008_driver("Qualcomm HS-USB QDLoader 9008", "libusbK"), (False, False))

        parsed_bulk = edl._parse_windows_usb_enum_text(
            "Instance ID: USB\\VID_05C6&PID_9008\\5&1234\nDevice Description: QUSB_BULK_CID:045A_SN:BD22DCAA\n"
        )
        self.assertTrue(parsed_bulk["connected"])
        self.assertTrue(parsed_bulk["needs_winusb"])
        self.assertTrue(parsed_bulk["driver_missing"])

        parsed_com = edl._parse_windows_usb_enum_text(
            "Instance ID: USB\\VID_05C6&PID_9008\\5&1234\nDevice Description: Qualcomm HS-USB QDLoader 9008 (COM6)\n"
        )
        self.assertTrue(parsed_com["connected"])
        self.assertTrue(parsed_com["needs_winusb"])
        self.assertFalse(parsed_com["driver_missing"])

        # 3. Elevated Start-Process wrapper must double-quote paths with spaces and map zh-CN/en-US UAC cancel to 1223
        spaced_ps1 = Path(r"C:\Users\My Name\AppData\Local\Temp\elden-win-drv\switch_9008_winusb.ps1")
        runas_cmd = edl._build_elevated_ps1_runas_cmd(spaced_ps1)
        self.assertIn(f'\'"{spaced_ps1}"\'', runas_cmd)
        self.assertIn("NativeErrorCode", runas_cmd)
        self.assertIn("exit 1223", runas_cmd)
        self.assertTrue(edl._is_windows_uac_cancelled(1223, ""))
        self.assertTrue(edl._is_windows_uac_cancelled(1, "Start-Process : 操作已被用户取消。"))
        self.assertTrue(edl._is_windows_uac_cancelled(1, "The operation was canceled by the user"))
        self.assertFalse(edl._is_windows_uac_cancelled(1, "Access denied"))


if __name__ == "__main__":
    unittest.main()
