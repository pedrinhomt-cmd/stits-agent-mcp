"""Project crawler that maps repository structure, docs, utility scripts, and TODOs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pathspec

from .config import RESUMO_FILE_NAME

DEFAULT_IGNORE_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".pytest_cache",
    ".mypy_cache",
    "coverage",
}

# Tudo depois deste marcador é memória durável e o crawler preserva.
MEMORIA_MARKER = "<!-- STITS:MEMORIA -->"


def ler_memoria_existente(output_path: Path) -> str:
    """Retorna o bloco de memória já gravado, se existir."""
    try:
        if not output_path.exists():
            return ""
        texto = output_path.read_text(encoding="utf-8", errors="ignore")
        if MEMORIA_MARKER in texto:
            return texto.split(MEMORIA_MARKER, 1)[1]
    except OSError:
        pass
    return ""

GUIDE_CANDIDATES = (
    "README.md",
    "TECHNICAL_GUIDE.md",
    "ARCHITECTURE.md",
    "CONTRIBUTING.md",
)

TODO_EXTENSIONS = (".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".md", ".go", ".rs", ".java")
TODO_MARKERS = ("TODO" + ":", "FIXME" + ":", "// TODO")


def carregar_gitignore(diretorio_raiz: str | Path) -> pathspec.PathSpec | None:
    """Load .gitignore rules if present in the target directory."""
    caminho_gitignore = os.path.join(str(diretorio_raiz), ".gitignore")
    if os.path.exists(caminho_gitignore):
        with open(caminho_gitignore, "r", encoding="utf-8", errors="ignore") as f:
            return pathspec.PathSpec.from_lines("gitwildmatch", f.readlines())
    return None


def extrair_guia_rapido(diretorio_raiz: str | Path) -> str:
    """Extract opening highlights from key documentation files."""
    info = ["## 📖 Guia de Contexto Rápido\n"]
    encontrou = False

    for guia in GUIDE_CANDIDATES:
        caminho = os.path.join(str(diretorio_raiz), guia)
        if os.path.exists(caminho):
            encontrou = True
            info.append(f"### Destaques de `{guia}`:")
            with open(caminho, "r", encoding="utf-8", errors="ignore") as f:
                linhas = f.readlines()[:15]
                info.extend([l.strip() for l in linhas if l.strip()])
            info.append("")

    return "\n".join(info) if encontrou else ""


def mapear_projeto(diretorio_raiz: str | Path = ".") -> Path:
    """Scan a project directory and write RESUMO_PROJETO.md."""
    root_path = Path(diretorio_raiz).resolve()
    root_str = str(root_path)
    especificacao = carregar_gitignore(root_path)
    nome_projeto = root_path.name

    resumo = [f"# RESUMO DO PROJETO - {nome_projeto} (Contexto StitsAgent)\n"]

    guia = extrair_guia_rapido(root_path)
    if guia:
        resumo.append(guia)

    resumo.append("## 📂 Estrutura de Arquivos\n")

    scripts_utilitarios: dict[str, list[str]] = {
        "check": [],
        "fix": [],
        "debug": [],
        "test": [],
        "apply": [],
        "migrate": [],
        "diagnose": [],
    }
    todos_encontrados: list[str] = []

    for raiz, diretorios, arquivos in os.walk(root_str):
        rel_raiz = os.path.relpath(raiz, root_str)
        rel_raiz_posix = "" if rel_raiz == "." else rel_raiz.replace(os.sep, "/")

        # Filter ignored directories
        filtered_dirs = []
        for d in sorted(diretorios):
            if d in DEFAULT_IGNORE_DIRS or d.endswith(".egg-info"):
                continue
            rel_d = f"{rel_raiz_posix}/{d}/" if rel_raiz_posix else f"{d}/"
            if especificacao and especificacao.match_file(rel_d):
                continue
            filtered_dirs.append(d)
        diretorios[:] = filtered_dirs

        # Filter ignored files
        filtered_files = []
        for f in sorted(arquivos):
            rel_f = f"{rel_raiz_posix}/{f}" if rel_raiz_posix else f
            if especificacao and especificacao.match_file(rel_f):
                continue
            filtered_files.append(f)

        nivel = 0 if rel_raiz == "." else rel_raiz.count(os.sep) + 1
        indentacao = " " * 4 * nivel
        label_dir = "./" if rel_raiz == "." else f"{os.path.basename(raiz)}/"
        resumo.append(f"{indentacao}- {label_dir}")

        sub_indentacao = " " * 4 * (nivel + 1)
        for f in filtered_files:
            resumo.append(f"{sub_indentacao}- {f}")
            rel_path = os.path.relpath(os.path.join(raiz, f), root_str)

            for prefixo in scripts_utilitarios:
                if f.startswith(prefixo) or f.startswith(f"_{prefixo}"):
                    scripts_utilitarios[prefixo].append(f"{f} ({rel_path})")

            if f.endswith(TODO_EXTENSIONS) and f != RESUMO_FILE_NAME:
                caminho_arq = os.path.join(raiz, f)
                try:
                    with open(caminho_arq, "r", encoding="utf-8", errors="ignore") as file_obj:
                        for i, linha in enumerate(file_obj):
                            upper_line = linha.upper()
                            if any(marker in upper_line for marker in TODO_MARKERS):
                                stripped = linha.strip()
                                if not stripped.startswith("-"):
                                    clean_todo = (
                                        stripped.replace("//", "")
                                        .replace("#", "")
                                        .replace("<!--", "")
                                        .strip()
                                    )
                                    todos_encontrados.append(f"- [ ] `{f}:{i + 1}` - {clean_todo}")
                except OSError:
                    pass

    has_utils = any(scripts_utilitarios.values())
    if has_utils:
        resumo.append("\n## 🛠️ Scripts e Ferramentas Identificadas")
        for categoria, lista in scripts_utilitarios.items():
            if lista:
                resumo.append(f"\n### {categoria.capitalize()}:")
                resumo.extend([f"- {item}" for item in sorted(lista)])

    if todos_encontrados:
        resumo.append("\n## 📌 Pendências de Código (TODOs)")
        todos_unicos = list(dict.fromkeys(todos_encontrados))[:30]
        resumo.extend(todos_unicos)

    output_path = root_path / RESUMO_FILE_NAME
    memoria = ler_memoria_existente(output_path)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(resumo) + "\n")
        if memoria.strip():
            f.write("\n" + MEMORIA_MARKER + "\n" + memoria.strip() + "\n")

    print(f"{RESUMO_FILE_NAME} em '{root_path}' gerado com sucesso!")
    return output_path


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "."
    mapear_projeto(path)


if __name__ == "__main__":
    main()
