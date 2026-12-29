#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Unit tests for config/contributors.toml, scripts/update_contributors.py, and /credit workflow."""
from __future__ import annotations

import copy
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import update_contributors  # noqa: E402


class ContributorsTests(unittest.TestCase):
    def test_repo_contributors_md_in_sync(self) -> None:
        rc = update_contributors.main(["--check"])
        self.assertEqual(rc, 0)

    def test_add_credit_idempotent_and_merges_roles(self) -> None:
        base = tomllib.loads((REPO_ROOT / "config/contributors.toml").read_text(encoding="utf-8"))
        data = copy.deepcopy(base)

        self.assertTrue(update_contributors.add_credit(data, "@TestUser-1", "hw-test", "Verified microSD soak", "#34"))
        self.assertFalse(update_contributors.add_credit(data, "testuser-1", "hw-test", "Verified microSD soak", "#34"))
        self.assertTrue(update_contributors.add_credit(data, "TestUser-1", "docs", "Added troubleshooting guide", "#40"))

        user_entry = next(c for c in data["contributors"] if c["github"] == "TestUser-1")
        self.assertEqual(user_entry["roles"], ["hw-test", "docs"])
        self.assertEqual(len(user_entry["highlights"]), 2)
        self.assertEqual(update_contributors.validate_data(data), [])

        # Round-trip through TOML serialization and Markdown render
        with tempfile.TemporaryDirectory() as td:
            toml_p = Path(td) / "contributors.toml"
            md_p = Path(td) / "CONTRIBUTORS.md"
            toml_p.write_text(update_contributors.serialize_toml(data), encoding="utf-8")
            rc = update_contributors.main(["--toml", str(toml_p), "--md", str(md_p)])
            self.assertEqual(rc, 0)
            rendered = md_p.read_text(encoding="utf-8")
            self.assertIn("[@TestUser-1](https://github.com/TestUser-1)", rendered)
            self.assertIn("Verified microSD soak ([#34](", rendered)
            self.assertEqual(update_contributors.main(["--toml", str(toml_p), "--md", str(md_p), "--check"]), 0)

    def test_add_credit_rejects_invalid_inputs(self) -> None:
        data = tomllib.loads((REPO_ROOT / "config/contributors.toml").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            update_contributors.add_credit(copy.deepcopy(data), "bad user!", "hw-test", "x", "#1")
        with self.assertRaises(ValueError):
            update_contributors.add_credit(copy.deepcopy(data), "alice", "invalid-role", "x", "#1")
        with self.assertRaises(ValueError):
            update_contributors.add_credit(copy.deepcopy(data), "alice", "hw-test", "", "#1")
        with self.assertRaises(ValueError):
            update_contributors.add_credit(copy.deepcopy(data), "alice", "hw-test", "ok", "badref")

    def test_credit_workflow_enforces_maintainer_gate_and_no_shell_interpolation(self) -> None:
        wf = (REPO_ROOT / ".github/workflows/credit-contributor.yml").read_text(encoding="utf-8")
        self.assertIn("OWNER", wf)
        self.assertIn("COLLABORATOR", wf)
        self.assertIn("scripts/update_contributors.py --add", wf)
        self.assertNotIn("${{ github.event.comment.body", wf)
        self.assertNotIn("${{ github.event.issue.body", wf)


if __name__ == "__main__":
    unittest.main()
