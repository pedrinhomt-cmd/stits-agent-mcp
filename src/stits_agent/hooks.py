"""Batch memory sync and Git hook installation across workspace repositories."""

from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path

from .config import RESUMO_FILE_NAME, get_workspace_dirs
from .crawler import mapear_projeto

# Interpretador que instalou o pacote (o venv), para o hook não depender do PATH.
PYTHON = sys.executable.replace("\\", "/")

PRE_COMMIT_HOOK = f"""#!/bin/sh
"{PYTHON}" -m stits_agent.crawler . >/dev/null 2>&1 || python -m stits_agent.crawler . >/dev/null 2>&1
if [ -f "{RESUMO_FILE_NAME}" ]; then
    git add "{RESUMO_FILE_NAME}"
fi
"""

POST_COMMIT_HOOK = f"""#!/bin/sh
"{PYTHON}" -m stits_agent.crawler . >/dev/null 2>&1 || python -m stits_agent.crawler . >/dev/null 2>&1
"""


def _resolve_roots(paths: list[str] | None) -> list[Path]:
    if paths:
        return [Path(p).expanduser().resolve() for p in paths]
    return get_workspace_dirs()


def _iter_project_dirs(roots: list[Path]) -> list[Path]:
    targets: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        # If the user passed a Git repo directly, include it
        if (root / ".git").is_dir():
            if root not in seen:
                targets.append(root)
                seen.add(root)
            continue
        for item in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if not item.is_dir() or item.name.startswith((".", "_")):
                continue
            resolved = item.resolve()
            if resolved not in seen:
                targets.append(resolved)
                seen.add(resolved)
    return targets


def sync_all_main() -> None:
    parser = argparse.ArgumentParser(
        description="Run StitsAgent crawler across all projects in your workspace directories."
    )
    parser.add_argument(
        "dirs",
        nargs="*",
        help="Optional root directories to scan (defaults to STITS_WORKSPACE_DIRS).",
    )
    args = parser.parse_args()

    roots = _resolve_roots(args.dirs)
    projects = _iter_project_dirs(roots)

    print("=" * 60)
    print("  STITS AGENT — BATCH MEMORY SYNC")
    print("=" * 60)

    ok = 0
    for proj in projects:
        try:
            mapear_projeto(proj)
            print(f"  [OK] {proj.name}")
            ok += 1
        except Exception as e:
            print(f"  [FAIL] {proj.name}: {e}")

    print("=" * 60)
    print(f"Done: {ok}/{len(projects)} projects synchronized.")


def install_hooks_main() -> None:
    parser = argparse.ArgumentParser(
        description="Install pre-commit/post-commit auto-sync hooks on Git repositories."
    )
    parser.add_argument(
        "dirs",
        nargs="*",
        help="Optional root directories or Git repos (defaults to STITS_WORKSPACE_DIRS).",
    )
    args = parser.parse_args()

    roots = _resolve_roots(args.dirs)
    projects = _iter_project_dirs(roots)

    print("=" * 60)
    print("  STITS AGENT — GIT AUTO-SYNC HOOK INSTALLER")
    print("=" * 60)

    installed = 0
    git_repos = 0
    for proj in projects:
        hooks_dir = proj / ".git" / "hooks"
        if not hooks_dir.is_dir():
            continue
        git_repos += 1
        try:
            for name, content in (("pre-commit", PRE_COMMIT_HOOK), ("post-commit", POST_COMMIT_HOOK)):
                hook_path = hooks_dir / name
                with open(hook_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)
                if os.name != "nt":
                    mode = hook_path.stat().st_mode
                    hook_path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            print(f"  [HOOK INSTALLED] {proj.name}")
            installed += 1
        except Exception as e:
            print(f"  [ERROR] {proj.name}: {e}")

    print("=" * 60)
    print(f"Done: {installed}/{git_repos} Git repositories configured.")
