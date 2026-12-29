# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Host tests for the Gunyah virtualization research baseline and its check scripts."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import check_virt_port as port  # noqa: E402
from scripts import check_virt_upstream as upstream  # noqa: E402

PULL_WATCH = {
    "id": "pr858", "kind": "pull", "repo": "o/r", "number": 858,
    "url": "https://example.invalid/pr/858", "baseline_state": "open",
    "baseline_merged": False, "baseline_head_sha": "aaaa1111",
}


class FakeApi:
    def __init__(self, json_map=None, status_map=None):
        self.json_map = json_map or {}
        self.status_map = status_map or {}

    def get_json(self, repo, suffix):
        key = (repo, suffix)
        if key not in self.json_map:
            raise upstream.ApiError(f"no fake for {key}")
        return self.json_map[key]

    def get_status(self, repo, suffix):
        return self.status_map[(repo, suffix)]


class VirtResearchBaselineTest(unittest.TestCase):
    def test_baseline_pins_key_upstream_artifacts(self):
        data = upstream.load_baseline()
        self.assertEqual(data["schema"], 1)
        watch = {w["id"]: w for w in data["watch"]}
        for wid in ("pr858", "issue859", "issue500", "dev-has-virt-driver",
                    "linux-mainline-has-gunyah", "unixnu-gunyah-head", "qemu-gunyah-head"):
            self.assertIn(wid, watch)
        self.assertEqual(watch["pr858"]["baseline_state"], "open")
        self.assertFalse(watch["pr858"]["baseline_merged"])
        self.assertEqual(watch["pr858"]["baseline_head_sha"], "490580ff615646c17072fccf57d9bae7520f336d")
        self.assertEqual(watch["issue859"]["baseline_comments"], 5)
        comps = {c["id"]: c for c in data["components"]}
        for cid in ("xnu-pr858", "unixnu-gunyah", "gunyah-kvm-bridge", "qemu-gunyah", "android-stack"):
            self.assertIn(cid, comps)

    def test_research_doc_is_present_and_cites_pr858_and_gaps(self):
        doc = (ROOT / "docs/VIRT_GUNYAH_RESEARCH.md").read_text(encoding="utf-8")
        self.assertIn("PR #858", doc)
        self.assertIn("Hypervisor.framework", doc)
        self.assertIn("check_virt_upstream.py", doc)
        self.assertIn("check_virt_port.py", doc)

    def test_evaluate_pull_detects_merge_and_head_change(self):
        api = FakeApi({("o/r", "pulls/858"): {"state": "open", "merged": False, "head": {"sha": "aaaa1111"}}})
        same = upstream.evaluate(PULL_WATCH, api)
        self.assertFalse(same["changed"])
        self.assertNotIn("error", same)

        merged = FakeApi({("o/r", "pulls/858"): {"state": "closed", "merged": True, "head": {"sha": "bbbb2222"}}})
        res = upstream.evaluate(PULL_WATCH, merged)
        self.assertTrue(res["changed"])
        self.assertIn("state", res["detail"])
        self.assertIn("merged", res["detail"])
        self.assertIn("head_sha", res["detail"])

    def test_evaluate_issue_branch_and_absent_path(self):
        issue_watch = {"id": "i", "kind": "issue", "repo": "o/r", "number": 859, "url": "https://example.invalid/i",
                       "baseline_state": "open", "baseline_comments": 5}
        res = upstream.evaluate(issue_watch, FakeApi({("o/r", "issues/859"): {"state": "closed", "comments": 6}}))
        self.assertTrue(res["changed"])
        self.assertEqual(upstream.evaluate(issue_watch, FakeApi({("o/r", "issues/859"): {"state": "open", "comments": 5}}))["changed"], False)

        branch_watch = {"id": "b", "kind": "branch", "repo": "o/r", "branch": "main", "url": "https://example.invalid/b",
                        "baseline_sha": "cccc3333"}
        self.assertFalse(upstream.evaluate(branch_watch, FakeApi({("o/r", "commits/main"): {"sha": "cccc3333"}}))["changed"])
        self.assertTrue(upstream.evaluate(branch_watch, FakeApi({("o/r", "commits/main"): {"sha": "dddd4444"}}))["changed"])

        path_watch = {"id": "p", "kind": "path_absent", "repo": "o/r", "ref": "dev", "path": "drivers/soc/virt",
                      "url": "https://example.invalid/p"}
        absent = FakeApi(status_map={("o/r", "contents/drivers/soc/virt?ref=dev"): 404})
        self.assertFalse(upstream.evaluate(path_watch, absent)["changed"])
        present = FakeApi(status_map={("o/r", "contents/drivers/soc/virt?ref=dev"): 200})
        self.assertTrue(upstream.evaluate(path_watch, present)["changed"])

    def test_evaluate_reports_api_errors_without_raising(self):
        class Broken:
            def get_json(self, repo, suffix):
                raise upstream.ApiError("boom")

        res = upstream.evaluate(PULL_WATCH, Broken())
        self.assertEqual(res["error"], "boom")
        self.assertFalse(res["changed"])

    def test_main_strict_and_error_exit_codes(self):
        live_ok = {"state": "open", "merged": False, "head": {"sha": "aaaa1111"}}
        live_changed = {"state": "closed", "merged": True, "head": {"sha": "aaaa1111"}}
        baseline = {"meta": {"checked_at": "2026-12-29"}, "watch": [PULL_WATCH]}
        for live, strict, expected in ((live_ok, True, 0), (live_changed, True, 1), (live_changed, False, 0)):
            fake_cls = lambda timeout, live=live: FakeApi({("o/r", "pulls/858"): live})
            with mock.patch.object(upstream, "load_baseline", return_value=baseline), \
                    mock.patch.object(upstream, "GitHubApi", fake_cls):
                out = io.StringIO()
                argv = ["--json"] + (["--strict"] if strict else [])
                with contextlib.redirect_stdout(out):
                    rc = upstream.main(argv)
                self.assertEqual(rc, expected)
                json.loads(out.getvalue())

        class Boom:
            def get_json(self, repo, suffix):
                raise upstream.ApiError("offline")

        with mock.patch.object(upstream, "load_baseline", return_value=baseline), \
                mock.patch.object(upstream, "GitHubApi", lambda timeout: Boom()):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upstream.main([]), 2)

    def test_cli_offline_json(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/check_virt_upstream.py"), "--offline", "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["offline"])
        self.assertEqual(data["watch"], len(upstream.load_baseline()["watch"]))


class VirtPortCheckTest(unittest.TestCase):
    def test_this_repo_is_patch_mode_and_not_yet_ported(self):
        report = port.evaluate(ROOT)
        self.assertEqual(report["mode"], "patch")
        self.assertFalse(report["complete"])
        states = {i["id"]: i["state"] for i in report["items"]}
        for item in ("driver", "vmm", "boot-rm", "module", "build-virt"):
            self.assertEqual(states[item], "missing", item)
        # 01-board-and-pins.patch already keeps IOUserEthernet for USB host networking.
        self.assertEqual(states["kc-ioethernet"], "present")

    def test_complete_source_tree_is_detected(self):
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            (tree / "tools/build-support").mkdir(parents=True)
            (tree / "tools/build").write_text(
                "SHARED_DRIVERS = {'virt': (lambda: extra_version('virt'), ['Sm8750Gunyah'])}\n", encoding="utf-8")
            (tree / "tools/build-support/drivers.py").write_text("if name in ('torch', 'virt', 'dp'):\n", encoding="utf-8")
            for rel in port.DRIVER_FILES:
                p = tree / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("// stub\n", encoding="utf-8")
            (tree / "userland/virt").mkdir(parents=True)
            (tree / "userland/virt/Virtio.h").write_text("// stub\n", encoding="utf-8")
            (tree / "userland/virt/Devices.h").write_text("// stub\n", encoding="utf-8")
            (tree / "userland/virt/erhai-virt.c").write_text("// stub\n", encoding="utf-8")
            (tree / "boot/darwin").mkdir(parents=True)
            (tree / "boot/darwin/DarwinLoader.c").write_text(
                'property = "gunyah-resource-manager"; em_find_gunyah_rm(...);\n', encoding="utf-8")
            (tree / "boards/elden").mkdir(parents=True)
            (tree / "boards/elden/modules.toml").write_text('modules = ["Sm8750Gunyah"]\n', encoding="utf-8")
            (tree / "kernel/config").mkdir(parents=True)
            (tree / "kernel/config/desktop-kc-keep.txt").write_text(
                "com.apple.iokit.IOUserEthernet\n", encoding="utf-8")
            report = port.evaluate(tree)
            self.assertEqual(report["mode"], "source")
            self.assertTrue(report["complete"], report)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(port.main(["--tree", str(tree), "--strict"]), 0)

    def test_complete_patch_repo_is_detected(self):
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            pdir = tree / "patches/v1.0.0-elden"
            pdir.mkdir(parents=True)
            (pdir / "series").write_text("01-virt.patch\n", encoding="utf-8")
            body = [
                *(f"diff --git a/{rel} b/{rel}\n+stub\n" for rel in port.DRIVER_FILES),
                "diff --git a/userland/virt/Virtio.h b/userland/virt/Virtio.h\n",
                "diff --git a/userland/virt/Devices.h b/userland/virt/Devices.h\n",
                "diff --git a/userland/virt/erhai-virt.c b/userland/virt/erhai-virt.c\n",
                "+property gunyah-resource-manager; em_find_gunyah_rm();\n",
                "+extra_version('virt')\n+com.apple.iokit.IOUserEthernet\n",
            ]
            (pdir / "01-virt.patch").write_text("\n".join(body), encoding="utf-8")
            (tree / "boards/elden").mkdir(parents=True)
            (tree / "boards/elden/modules.toml").write_text('modules = ["Sm8750Gunyah"]\n', encoding="utf-8")
            report = port.evaluate(tree)
            self.assertEqual(report["mode"], "patch")
            self.assertTrue(report["complete"], report)

    def test_unknown_tree_and_strict_exit(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(port.TreeError):
                port.evaluate(Path(td))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(port.main(["--tree", td]), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(port.main(["--strict"]), 1)
            self.assertEqual(port.main([]), 0)


if __name__ == "__main__":
    unittest.main()
