#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Compare the Gunyah virtualization upstream baseline with live GitHub state.

The baseline lives in config/virt_research.toml (watch[] entries). This script
only reads the baseline and GitHub; it never modifies a repository.

Usage:
  python3 scripts/check_virt_upstream.py --offline          # validate baseline only
  python3 scripts/check_virt_upstream.py                   # live check (gh or GITHUB_TOKEN)
  python3 scripts/check_virt_upstream.py --strict          # exit 1 if anything changed
  python3 scripts/check_virt_upstream.py --json            # machine-readable report
  python3 scripts/check_virt_upstream.py --timeout 15

Exit codes: 0 ok; 1 baseline invalid or (with --strict) a change was found;
2 a live query failed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = REPO_ROOT / "config/virt_research.toml"

KINDS = ("pull", "issue", "branch", "path_absent")


class BaselineError(ValueError):
    """Invalid config/virt_research.toml."""


class ApiError(RuntimeError):
    """A GitHub API query failed for a reason other than 404."""


def load_baseline(path: Path = BASELINE_PATH) -> dict:
    """Load and validate config/virt_research.toml."""
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise BaselineError(f"cannot read {path}: {exc}") from exc
    if data.get("schema") != 1:
        raise BaselineError(f"unsupported schema {data.get('schema')!r} (expected 1)")
    if not isinstance(data.get("meta"), dict) or not data["meta"].get("checked_at"):
        raise BaselineError("missing [meta].checked_at")
    if not isinstance(data.get("watch"), list) or not data["watch"]:
        raise BaselineError("missing [[watch]] entries")
    seen: set[str] = set()
    for i, w in enumerate(data["watch"]):
        if not isinstance(w, dict):
            raise BaselineError(f"watch[{i}] is not a table")
        wid = w.get("id")
        if not isinstance(wid, str) or not wid:
            raise BaselineError(f"watch[{i}] has no id")
        if wid in seen:
            raise BaselineError(f"duplicate watch id {wid!r}")
        seen.add(wid)
        kind = w.get("kind")
        if kind not in KINDS:
            raise BaselineError(f"watch {wid}: bad kind {kind!r}")
        repo = w.get("repo", "")
        if not isinstance(repo, str) or repo.count("/") != 1 or " " in repo:
            raise BaselineError(f"watch {wid}: bad repo {repo!r}")
        url = w.get("url", "")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise BaselineError(f"watch {wid}: url must start with https://")
        required = {
            "pull": ("number", "baseline_state", "baseline_head_sha"),
            "issue": ("number", "baseline_state", "baseline_comments"),
            "branch": ("branch", "baseline_sha"),
            "path_absent": ("ref", "path"),
        }[kind]
        for field in required:
            if field not in w:
                raise BaselineError(f"watch {wid}: missing {field}")
        if kind in ("pull", "issue"):
            if not isinstance(w["number"], int) or w["number"] <= 0:
                raise BaselineError(f"watch {wid}: number must be a positive integer")
    return data


class GitHubApi:
    """Minimal GitHub REST accessor: `gh api` first, urllib fallback."""

    def __init__(self, timeout: float = 20.0):
        self.timeout = timeout
        self._gh = shutil.which("gh")
        self._token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    @staticmethod
    def _endpoint(repo: str, suffix: str) -> str:
        return f"repos/{repo}/{suffix.lstrip('/')}"

    def _via_gh(self, endpoint: str, attempts: int = 2):
        last = ""
        for _ in range(attempts):
            proc = subprocess.run(
                [self._gh, "api", endpoint],
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            if proc.returncode == 0:
                return json.loads(proc.stdout) if proc.stdout.strip() else None
            blob = proc.stdout + proc.stderr
            if "HTTP 404" in blob or "Not Found" in blob:
                return None
            last = proc.stderr.strip() or proc.stdout.strip()
        raise ApiError(f"gh api {endpoint}: {last}")

    def _via_urllib(self, endpoint: str):
        req = urllib.request.Request(
            f"https://api.github.com/{endpoint}",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "elden-virt-research/1",
                "X-GitHub-Api-Version": "2022-11-28",
                **({"Authorization": f"Bearer {self._token}"} if self._token else {}),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise ApiError(f"GET {endpoint}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"GET {endpoint}: {exc}") from exc

    def get_json(self, repo: str, suffix: str):
        endpoint = self._endpoint(repo, suffix)
        if self._gh:
            return self._via_gh(endpoint)
        return self._via_urllib(endpoint)

    def get_status(self, repo: str, suffix: str) -> int:
        """Return 200 if the endpoint exists, 404 otherwise; raise on other errors."""
        return 200 if self.get_json(repo, suffix) is not None else 404


def _compare(watch: dict, live: dict, pairs: list[tuple[str, object]]) -> list[str]:
    diffs = []
    for label, live_value in pairs:
        base = watch.get(f"baseline_{label}")
        if base is not None and base != live_value:
            diffs.append(f"{label} {base!r} -> {live_value!r}")
    return diffs


def evaluate(watch: dict, api) -> dict:
    """Evaluate one watch entry against a live API (duck-typed: get_json/get_status)."""
    wid = watch["id"]
    result = {"id": wid, "kind": watch["kind"], "repo": watch["repo"], "url": watch["url"], "changed": False, "detail": ""}
    try:
        kind = watch["kind"]
        if kind == "pull":
            data = api.get_json(watch["repo"], f"pulls/{watch['number']}")
            if data is None:
                raise ApiError(f"pull #{watch['number']} returned 404")
            live = {
                "state": data.get("state"),
                "merged": bool(data.get("merged")),
                "head_sha": (data.get("head") or {}).get("sha", ""),
            }
            diffs = _compare(watch, live, [(k, live[k]) for k in ("state", "merged", "head_sha")])
            result.update(
                changed=bool(diffs),
                detail="; ".join(diffs) if diffs else f"open={live['state']=='open'} merged={live['merged']} head={live['head_sha'][:8]}",
                live=live,
            )
        elif kind == "issue":
            data = api.get_json(watch["repo"], f"issues/{watch['number']}")
            if data is None:
                raise ApiError(f"issue #{watch['number']} returned 404")
            live = {"state": data.get("state"), "comments": int(data.get("comments", 0))}
            diffs = _compare(watch, live, [(k, live[k]) for k in ("state", "comments")])
            result.update(
                changed=bool(diffs),
                detail="; ".join(diffs) if diffs else f"state={live['state']} comments={live['comments']}",
                live=live,
            )
        elif kind == "branch":
            data = api.get_json(watch["repo"], f"commits/{watch['branch']}")
            if data is None:
                raise ApiError(f"branch {watch['branch']!r} returned 404")
            live = {"sha": data.get("sha", "")}
            diffs = _compare(watch, live, [("sha", live["sha"])])
            result.update(
                changed=bool(diffs),
                detail="; ".join(diffs) if diffs else f"sha={live['sha'][:8]}",
                live=live,
            )
        elif kind == "path_absent":
            status = api.get_status(watch["repo"], f"contents/{watch['path']}?ref={watch['ref']}")
            present = status == 200
            result.update(
                changed=present,
                detail=f"{watch['path']}@{watch['ref']} is now present" if present else f"{watch['path']}@{watch['ref']} still absent",
                live={"http_status": status},
            )
        else:  # validated earlier; defensive
            raise ApiError(f"unknown kind {kind!r}")
    except (ApiError, OSError, subprocess.SubprocessError, ValueError) as exc:
        result.update(error=str(exc), detail=str(exc))
    return result


def summarize(results: list[dict]) -> dict:
    counts = {
        "total": len(results),
        "changed": sum(1 for r in results if r.get("changed")),
        "errors": sum(1 for r in results if r.get("error")),
        "unchanged": sum(1 for r in results if not r.get("changed") and not r.get("error")),
    }
    return counts


def render_text(results: list[dict], counts: dict) -> str:
    lines = []
    for r in results:
        if r.get("error"):
            tag = "ERROR"
        elif r.get("changed"):
            tag = "CHANGED"
        else:
            tag = "ok"
        lines.append(f"[{tag:7s}] {r['id']:24s} {r['detail']}")
        if r.get("changed") and r.get("url"):
            lines.append(f"          {r['url']}")
    lines.append(
        f"summary: {counts['total']} targets, {counts['unchanged']} unchanged, "
        f"{counts['changed']} changed, {counts['errors']} errors"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="validate the baseline file without network access")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any target changed since the baseline")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable JSON report")
    parser.add_argument("--timeout", type=float, default=20.0, help="per-request timeout in seconds (default: 20)")
    args = parser.parse_args(argv)

    try:
        baseline = load_baseline()
    except BaselineError as exc:
        print(f"check_virt_upstream: {exc}", file=sys.stderr)
        return 1

    if args.offline:
        report = {
            "offline": True,
            "checked_at": baseline["meta"]["checked_at"],
            "watch": len(baseline["watch"]),
            "components": len(baseline.get("components", [])),
            "ids": [w["id"] for w in baseline["watch"]],
        }
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(
                f"baseline OK: {report['watch']} watch targets, {report['components']} components, "
                f"checked_at={report['checked_at']}"
            )
        return 0

    api = GitHubApi(timeout=args.timeout)
    results = [evaluate(w, api) for w in baseline["watch"]]
    counts = summarize(results)
    report = {"offline": False, "checked_at": baseline["meta"]["checked_at"], "results": results, "counts": counts}
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_text(results, counts))
    if counts["errors"]:
        return 2
    if args.strict and counts["changed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
