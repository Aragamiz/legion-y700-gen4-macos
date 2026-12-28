# SPDX-License-Identifier: BSD-2-Clause-Patent
import importlib.util
import json
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.EldenMetalNPU.runtime.driver import build
from tools.EldenMetalNPU.native.relink import install_objects

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class NPURelease(unittest.TestCase):
    def test_v1_power_votes_have_a_distinct_owner(self):
        hw = (ROOT / 'tools/EldenMetalNPU/native/CdspHardware.inc').read_text()
        self.assertIn('sm8750_rpmh_proxy_arc(uint32_t voter, uint32_t addr, uint32_t level)', hw)
        self.assertIn('sm8750_rpmh_proxy_arc(kPasCdsp, resource.address, index)', hw)
        self.assertIn('sm8750_rpmh_proxy_arc(kPasCdsp, gArcAddrs[i], 0)', hw)

    def test_no_trial_families(self):
        for extra in (dict(reference=True), dict(simdgroup_trial=True)):
            with self.assertRaisesRegex(ValueError, 'trial capabilities'):
                build(None, None, None, None, release_npu=True, **extra)

    def test_release_needs_verified_prebuilt(self):
        with tempfile.TemporaryDirectory() as d:
            result = subprocess.run(['bash', ROOT / 'scripts/package_toolkit_release.sh',
                                     '--out', d, '--npu', '--skip-build'], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(list(Path(d).iterdir()))

    def test_daemon_is_not_an_activation_command(self):
        status = ROOT / 'tools/EldenStatus'
        config = plistlib.loads((status / 'org.elden.npud.plist').read_bytes())
        self.assertEqual(config['Label'], 'org.elden.npud')
        self.assertEqual(config['ProgramArguments'], ['/usr/local/bin/elden-npud'])
        self.assertNotIn('EnvironmentVariables', config)

    def test_pair_kernel_objects_and_keep_dependencies(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            objects = root / 'new'
            objects.mkdir()
            for name in ('Sm8750Sensors', 'CdspProbe', 'Sm8750Scm'):
                (objects / (name + '.o')).write_bytes(b'object')
            native = root / 'native-kexts'
            (native / 'Sm8750Sensors').mkdir(parents=True)
            (native / 'ErhaiAdsp').mkdir()
            paths = native / 'ErhaiAdsp/objects.json'
            paths.write_text('["/build/native-kexts/ErhaiAdsp/Sm8750Scm.o"]')
            libs = native / 'ErhaiAdsp.json'
            libs.write_text('{"libraries":{"existing":"1"}}')
            with patch('tools.EldenMetalNPU.native.relink.check_slots') as check:
                install_objects(root, objects)
                check.assert_called_once()
                with self.assertRaisesRegex(ValueError, 'already contains'):
                    install_objects(root, objects)
            self.assertEqual(len(json.loads(paths.read_text())), 2)
            self.assertEqual(json.loads(libs.read_text())['libraries'],
                             {'existing': '1', 'org.erhai.driver.ARMPlatformStandIn': '1.0.0'})
            self.assertEqual((native / 'ErhaiAdsp/CdspProbe.o').read_bytes(), b'object')

    def test_existing_disk_layout_is_read_only(self):
        assembler = load('elden-assemble-macos')
        image = assembler.make_aligned_image_cls(SimpleNamespace(Image=object, PAGE=4096))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'disk.img'
            f.write_bytes(b'A'*32768)
            view = image(f, 4096, 8192, readonly=True)
            try:
                self.assertEqual(view.map[0], 65)
                with self.assertRaises(TypeError):
                    view.map[0] = 0
            finally:
                view.close()
            self.assertEqual(f.read_bytes(), b'A'*32768)
