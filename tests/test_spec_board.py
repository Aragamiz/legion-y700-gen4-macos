#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Static regression guards for the GitHub Spec Task Board templates & workflow."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_FORM = REPO_ROOT / ".github/ISSUE_TEMPLATE/spec_task.yml"
TEMPLATE_CONFIG = REPO_ROOT / ".github/ISSUE_TEMPLATE/config.yml"
WORKFLOW = REPO_ROOT / ".github/workflows/spec-board.yml"


class SpecBoardTests(unittest.TestCase):
    def test_issue_form_has_required_fields_and_claim_modes(self) -> None:
        text = SPEC_FORM.read_text(encoding="utf-8")
        self.assertIn('labels: ["spec-task"]', text)
        for field_id in ("claim_mode", "task_scope", "hardware_needed", "goal", "acceptance", "preflight"):
            self.assertRegex(text, rf"(?m)^\s+id:\s*{re.escape(field_id)}\s*$")
        self.assertIn("Open to claim", text)
        self.assertIn("Self-claim", text)
        self.assertIn("Needs spec review", text)

    def test_template_config_links_to_spec_board(self) -> None:
        text = TEMPLATE_CONFIG.read_text(encoding="utf-8")
        self.assertIn("blank_issues_enabled: true", text)
        self.assertIn("label%3Aspec-task", text)
        self.assertIn("config/roadmap.toml", text)

    def test_workflow_supports_claim_lifecycle_and_safe_permissions(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("issues: write", text)
        self.assertIn("actions/github-script@v7", text)
        self.assertIn("github.event.sender.type != 'Bot'", text)
        for label in (
            "status: needs-spec",
            "status: ready",
            "status: claimed",
            "status: needs-hw-test",
            "community-proposal",
            "scope: kernel",
            "scope: userspace",
            "scope: installer",
            "scope: hw-test",
            "scope: cross-gen",
            "scope: docs",
        ):
            self.assertIn(label, text)
        for cmd in ("claim", "take", "unclaim", "release", "ready", "needs-hw-test"):
            self.assertIn(cmd, text)
        self.assertIn("PROJECT_SYNC_TOKEN", text)
        self.assertIn("addProjectV2ItemById", text)
        # Ensure untrusted issue/comment content is never shell-interpolated
        self.assertNotIn("${{ github.event.comment.body", text)
        self.assertNotIn("${{ github.event.issue.body", text)
        self.assertNotIn("${{ github.event.issue.title", text)


if __name__ == "__main__":
    unittest.main()
