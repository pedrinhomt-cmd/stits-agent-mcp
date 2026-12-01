"""Scaffold a new Git project pre-integrated with StitsAgent."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .crawler import mapear_projeto


def print_step(msg: str) -> None:
    print(f"[StitsAgent] {msg}")


def init_project(project_name: str, target_dir: Path | None = None) -> Path:
    base_path = (target_dir or Path.cwd()) / project_name

    print_step(f"Criando diretório para o projeto '{project_name}'...")
    base_path.mkdir(parents=True, exist_ok=True)

    print_step("Inicializando repositório Git...")
    subprocess.run(["git", "init"], cwd=base_path, check=False)

    print_step("Criando script de release automático (release.ps1)...")
    release_script = """# Auto-release script powered by StitsAgent
param(
    [string]$type = "patch",
    [string]$target = "main"
)

Write-Host "Iniciando release automático para $target..." -ForegroundColor Cyan

# 1. Atualizar memória do projeto
python -m stits_agent.crawler .
if ($LASTEXITCODE -ne 0) { Write-Warning "Falha ao atualizar memória, continuando..." }

# 2. Promover versão (descomente se o projeto possuir package.json)
# python -m stits_agent.version_tool --type $type

# 3. Commit e Push
git add .
git commit -m "chore: auto-sync via StitsAgent ($type)"
git push origin $target

Write-Host "Release e sincronização concluídos!" -ForegroundColor Green
"""
    (base_path / "release.ps1").write_text(release_script, encoding="utf-8")

    print_step("Criando estrutura .agent/workflows...")
    agent_workflows_dir = base_path / ".agent" / "workflows"
    agent_workflows_dir.mkdir(parents=True, exist_ok=True)
    (agent_workflows_dir / "setup.md").write_text(
        "# Workflow Padrão\n\nProjeto inicializado com StitsAgent.\n",
        encoding="utf-8",
    )

    print_step("Gerando a memória inicial do projeto (RESUMO_PROJETO.md)...")
    mapear_projeto(base_path)

    print_step(f"Pronto! Projeto '{project_name}' criado em {base_path}")
    return base_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a new StitsAgent-ready project.")
    parser.add_argument("project_name", help="Name of the project directory to create")
    args = parser.parse_args()
    init_project(args.project_name)


if __name__ == "__main__":
    main()
