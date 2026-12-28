# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Exercise the device assembly entry against the same patched upstream tree used in CI."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/installer"))
import elden_on_device_engine as engine


class InstallerAssemblyTest(unittest.TestCase):
    def test_real_assembly_entry(self):
        builder = runpy.run_path(str(ROOT / "scripts/builder/elden-installer-build.py"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            builder["stage_assembly_sources"](root, upstream, ROOT)
            src = root / "opt/erhai/src"
            (src.parent / "release.json").write_text(json.dumps({"revision": "4c19514fc784", "macos": "27.3 (26C62)"}))
            self.assertEqual(builder["audit_initramfs_compliance"](root), [])
            ops = engine.DeviceOps(engine.EngineConfig(upstream_repo=src, work_root=root))
            ops.check_assembly()
            self.assertEqual(ops.version_record([], 4096, b"project")["project_sha256"], hashlib.sha256(b"project").hexdigest())

            import tablet
            self.assertTrue(Path(tablet.__file__).is_relative_to(src))
            recipe = root / "recipe.toml"
            recipe.write_text(engine.render_user_recipe_toml("zh_CN", None))
            hydrated = root / "hydrated"
            (hydrated / "graphics").mkdir(parents=True)
            for helper in ("adreno-firmware", "erhai-metal-probe"):
                (hydrated / "graphics" / helper).touch()

            for mode in ("install", "reinstall-macos", "update"):
                with self.subTest(mode=mode), patch.object(tablet, "download_member", side_effect=InterruptedError("offline")) as fetch:
                    with self.assertRaisesRegex(InterruptedError, "offline"):
                        ops.build_project_and_system(
                            mode=mode, hydrated_out=hydrated, verified_fw={}, recipe_toml=recipe,
                            downloads_dir=root, work_dir=root / mode, esp_scan_dir=None, progress_cb=None,
                        )
                    self.assertEqual(fetch.call_args.args[1]["file"], "kernelcache.release.mac17j")
                    self.assertTrue((root / mode / "recipe-work/display-override.plist").is_file())


if __name__ == "__main__":
    upstream = Path(sys.argv.pop(1)).resolve()
    unittest.main()
