"""Centralized, cross-platform configuration for StitsAgent."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

RESUMO_FILE_NAME = os.getenv("STITS_SUMMARY_FILE", "RESUMO_PROJETO.md")
SNAPSHOT_FILE_NAME = os.getenv("STITS_SNAPSHOT_FILE", "SITUATION_SNAPSHOT.md")
LOGS_DIR_NAME = os.getenv("STITS_LOGS_DIR", "stits_logs")


def get_dashboard_port() -> int:
    try:
        return int(os.getenv("STITS_DASHBOARD_PORT", "8080"))
    except ValueError:
        return 8080


def get_gemini_api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or None


def get_gemini_model() -> str:
    return os.getenv("STITS_GEMINI_MODEL", "gemini-2.5-flash")


def get_gemini_fallback_model() -> str:
    return os.getenv("STITS_GEMINI_FALLBACK_MODEL", "gemini-2.5-pro")


def get_preferences_path() -> Path:
    """Return the path to user_preferences.json outside tracked source code."""
    env_path = os.getenv("STITS_PREFS_PATH")
    if env_path:
        return Path(env_path).expanduser().resolve()

    local_cwd = Path.cwd() / "user_preferences.json"
    if local_cwd.exists():
        return local_cwd

    return Path.home() / ".stits_agent" / "user_preferences.json"


def get_workspace_dirs(cwd: str | Path | None = None) -> list[Path]:
    """Return directories to scan for sibling/managed projects.

    Configure via STITS_WORKSPACE_DIRS using your OS path separator
    (';' on Windows, ':' on Linux/macOS). Defaults to the parent of cwd.
    """
    raw = os.getenv("STITS_WORKSPACE_DIRS", "").strip()
    dirs: list[Path] = []

    if raw:
        separators = [os.pathsep]
        if ";" not in separators:
            separators.append(";")
        tokens = [raw]
        for sep in separators:
            next_tokens: list[str] = []
            for t in tokens:
                next_tokens.extend(t.split(sep))
            tokens = next_tokens

        for token in tokens:
            cleaned = token.strip()
            if not cleaned:
                continue
            p = Path(cleaned).expanduser().resolve()
            if p.exists() and p.is_dir() and p not in dirs:
                dirs.append(p)
    else:
        base = Path(cwd or os.getcwd()).resolve().parent
        if base.exists() and base.is_dir():
            dirs.append(base)

    return dirs


def discover_projects(cwd: str | Path | None = None) -> list[dict[str, object]]:
    """Discover the current project and other projects containing RESUMO_PROJETO.md."""
    current = Path(cwd or os.getcwd()).resolve()
    projects: list[dict[str, object]] = [
        {"nome": current.name, "caminho": str(current), "atual": True}
    ]
    seen_names = {current.name}
    seen_paths = {current}

    for base in get_workspace_dirs(current):
        try:
            for item in sorted(base.iterdir(), key=lambda p: p.name.lower()):
                if not item.is_dir() or item.name.startswith((".", "_")):
                    continue
                resolved = item.resolve()
                if resolved in seen_paths or item.name in seen_names:
                    continue
                if (resolved / RESUMO_FILE_NAME).exists():
                    projects.append(
                        {"nome": item.name, "caminho": str(resolved), "atual": False}
                    )
                    seen_names.add(item.name)
                    seen_paths.add(resolved)
        except OSError:
            continue

    return projects


def resolve_project_path(nome: str | None, cwd: str | Path | None = None) -> Path:
    """Resolve a project name to its directory path safely."""
    current = Path(cwd or os.getcwd()).resolve()
    if not nome or nome == current.name:
        return current

    for proj in discover_projects(current):
        if proj["nome"] == nome:
            return Path(str(proj["caminho"]))

    for base in get_workspace_dirs(current):
        candidate = (base / nome).resolve()
        if candidate.exists() and candidate.is_dir():
            return candidate

    return current
