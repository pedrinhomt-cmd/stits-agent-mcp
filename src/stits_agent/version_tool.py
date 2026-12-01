"""Universal semantic version bumper for web & mobile projects."""

from __future__ import annotations

import argparse
import json
import os
import re

IGNORE_DIRS = {"node_modules", ".git", ".venv", "venv", "dist", "build", "__pycache__"}


def find_files_by_pattern(directory: str, pattern: str) -> list[str]:
    matches: list[str] = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for file in files:
            if re.match(pattern, file):
                matches.append(os.path.join(root, file))
    return matches


def get_next_version(current: str, v_type: str) -> str:
    parts = current.split(".")
    try:
        if v_type == "major" and len(parts) >= 1:
            parts[0] = str(int(parts[0]) + 1)
            for i in range(1, len(parts)):
                parts[i] = "0"
        elif v_type == "minor" and len(parts) >= 2:
            parts[1] = str(int(parts[1]) + 1)
            for i in range(2, len(parts)):
                parts[i] = "0"
        else:
            last_idx = len(parts) - 1
            parts[last_idx] = str(int(parts[last_idx]) + 1)
        return ".".join(parts)
    except ValueError:
        return current


def run_bump(cwd: str, tipo: str = "patch", versao_explicita: str | None = None) -> str:
    pkgs = find_files_by_pattern(cwd, r"package\.json$")
    if not pkgs:
        return "Erro: Nenhum package.json encontrado para basear a versão."

    try:
        with open(pkgs[0], "r", encoding="utf-8") as f:
            pkg_data = json.load(f)
            current_version = pkg_data.get("version", "0.0.0")
    except Exception as e:
        return f"Erro ao ler package.json: {e}"

    next_version = versao_explicita or get_next_version(current_version, tipo)
    report = [f"Promovendo {current_version} -> {next_version}"]

    # package.json
    for p in pkgs:
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["version"] = next_version
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            report.append(f"Atualizado: {os.path.relpath(p, cwd)}")
        except Exception as e:
            report.append(f"Erro em {p}: {e}")

    # App.tsx / App.jsx / App.js
    apps = find_files_by_pattern(cwd, r"App\.(tsx|jsx|js)$")
    for a in apps:
        try:
            with open(a, "r", encoding="utf-8") as f:
                content = f.read()
            new_content = re.sub(
                r'const APP_VERSION = ["\']([^"\']+)["\']',
                f'const APP_VERSION = "{next_version}"',
                content,
            )
            if new_content != content:
                with open(a, "w", encoding="utf-8") as f:
                    f.write(new_content)
                report.append(f"Atualizado: {os.path.relpath(a, cwd)}")
        except Exception as e:
            report.append(f"Erro em {a}: {e}")

    # build.gradle
    gradles = find_files_by_pattern(cwd, r"build\.gradle$")
    for g in gradles:
        try:
            with open(g, "r", encoding="utf-8") as f:
                content = f.read()
            new_content = re.sub(
                r"versionCode\s+(\d+)",
                lambda m: f"versionCode {int(m.group(1)) + 1}",
                content,
            )
            new_content = re.sub(
                r'versionName\s+["\']([^"\']+)["\']',
                f'versionName "{next_version}"',
                new_content,
            )
            if new_content != content:
                with open(g, "w", encoding="utf-8") as f:
                    f.write(new_content)
                report.append(f"Atualizado: {os.path.relpath(g, cwd)}")
        except Exception as e:
            report.append(f"Erro em {g}: {e}")

    # manifest.json
    manifests = find_files_by_pattern(cwd, r"manifest\.json$")
    for m in manifests:
        try:
            with open(m, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "version" in data:
                data["version"] = next_version
                with open(m, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                    f.write("\n")
                report.append(f"Atualizado: {os.path.relpath(m, cwd)}")
        except Exception:
            pass

    return "\n".join(report)


def main() -> None:
    parser = argparse.ArgumentParser(description="StitsAgent Universal Version Bumper")
    parser.add_argument("--type", default="patch", choices=["major", "minor", "patch"])
    parser.add_argument("--version", default=None)
    parser.add_argument("--path", default=os.getcwd())
    args = parser.parse_args()
    print(run_bump(args.path, args.type, args.version))


if __name__ == "__main__":
    main()
