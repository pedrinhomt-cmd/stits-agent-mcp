"""StitsAgent FastMCP Server — Local project memory, Git tools, preferences & versioning."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from rich.console import Console

from . import version_tool
from .config import (
    RESUMO_FILE_NAME,
    SNAPSHOT_FILE_NAME,
    get_preferences_path,
    get_workspace_dirs,
)

# Direct logs to stderr so JSON-RPC over stdout stays clean
console = Console(stderr=True)

mcp = FastMCP("StitsAgentMCP_Memoria")


def get_resumo_path(project_hint: str = "") -> str:
    """Locate RESUMO_PROJETO.md in the current directory or configured workspace dirs."""
    cwd = Path.cwd()
    local_resumo = cwd / RESUMO_FILE_NAME
    if local_resumo.exists() and not project_hint:
        return str(local_resumo)

    candidates: list[tuple[float, str, str]] = []
    if local_resumo.exists():
        candidates.append((local_resumo.stat().st_mtime, str(local_resumo), cwd.name))

    for ws_dir in get_workspace_dirs(cwd):
        if not ws_dir.exists():
            continue
        try:
            for item in ws_dir.iterdir():
                if not item.is_dir() or item.name.startswith((".", "_")):
                    continue
                candidate = item / RESUMO_FILE_NAME
                if candidate.exists():
                    candidates.append((candidate.stat().st_mtime, str(candidate), item.name))
        except OSError:
            continue

    if candidates:
        if project_hint:
            hint_lower = project_hint.lower()
            for _, cpath, name in candidates:
                if hint_lower in name.lower():
                    return cpath
        if local_resumo.exists():
            return str(local_resumo)
        candidates.sort(reverse=True)
        return candidates[0][1]

    return ""


@mcp.resource("contexto://projeto")
def obter_resumo() -> str:
    """Retorna o estado atual da arquitetura do projeto (RESUMO_PROJETO.md)."""
    path = get_resumo_path()
    if path:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return (
        f"StitsAgent: Nenhum '{RESUMO_FILE_NAME}' encontrado em {os.getcwd()}. "
        "Execute a ferramenta 'executar_crawler' ou rode 'stits-crawler' nesta pasta."
    )


@mcp.tool()
def mostrar_diretorio_trabalho() -> str:
    """Mostra o diretório onde o StitsAgent está operando agora."""
    return f"O agente está operando em: {os.getcwd()}"


@mcp.tool()
def buscar_contexto_projeto(query: str) -> str:
    """Busca termos técnicos, arquivos e regras de negócio no resumo do projeto."""
    console.log(f"[bold blue]Busca solicitada:[/bold blue] {query}")
    path = get_resumo_path(query)
    if not path:
        return f"Erro: O arquivo de resumo ({RESUMO_FILE_NAME}) ainda não foi gerado neste projeto."

    with open(path, "r", encoding="utf-8") as f:
        linhas = f.readlines()

    resultados = [l.strip() for l in linhas if query.lower() in l.lower()]
    if resultados:
        return "\n".join(resultados)
    return f"Nenhum contexto direto encontrado para '{query}' no resumo."


@mcp.tool()
def atualizar_memoria(conteudo: str) -> str:
    """Adiciona notas e decisões arquiteturais ao arquivo de resumo do projeto atual."""
    cwd = Path.cwd()
    path = cwd / RESUMO_FILE_NAME

    if not path.exists():
        path.write_text(f"# RESUMO DO PROJETO - {cwd.name}\n", encoding="utf-8")

    texto = path.read_text(encoding="utf-8")
    with open(path, "a", encoding="utf-8") as f:
        if "<!-- STITS:MEMORIA -->" not in texto:
            f.write("\n\n<!-- STITS:MEMORIA -->\n")
        f.write(f"\n### Memória ({datetime.now():%Y-%m-%d})\n{conteudo}\n")

    console.log(f"[bold green]Memória em {path} atualizada![/bold green]")
    return "Memória do projeto atualizada com sucesso!"


@mcp.tool()
def consultar_git_status() -> str:
    """Retorna o status do Git no projeto atual (CWD)."""
    try:
        resultado = subprocess.check_output(
            ["git", "status", "--short"], stderr=subprocess.STDOUT
        ).decode("utf-8", errors="replace")
        return resultado if resultado.strip() else "Repositório limpo ou sem alterações pendentes."
    except Exception as e:
        return f"Git não detectado ou erro no diretório {os.getcwd()}: {e}"


@mcp.tool()
def consultar_historico_git(limit: int = 5) -> str:
    """Retorna os últimos commits do projeto atual (CWD)."""
    try:
        resultado = subprocess.check_output(
            ["git", "log", f"-n{limit}", "--oneline"], stderr=subprocess.STDOUT
        ).decode("utf-8", errors="replace")
        return resultado if resultado.strip() else "Nenhum commit encontrado."
    except Exception as e:
        return f"Erro ao acessar Git no diretório {os.getcwd()}: {e}"


@mcp.tool()
def executar_crawler() -> str:
    """Executa o crawler no diretório atual para atualizar o RESUMO_PROJETO.md."""
    cwd = os.getcwd()
    try:
        resultado = subprocess.run(
            [sys.executable, "-m", "stits_agent.crawler", cwd],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
        )
        if resultado.returncode != 0:
            return f"Erro ao executar o crawler: {(resultado.stderr or resultado.stdout).strip()}"
        return f"Crawler executado com sucesso em {cwd}. O resumo foi atualizado."
    except Exception as e:
        return f"Erro ao executar o crawler: {e}"


@mcp.tool()
def ler_snapshot() -> str:
    """Lê o arquivo SITUATION_SNAPSHOT.md do projeto atual ou mais recente do workspace."""
    cwd = Path.cwd()
    local_snap = cwd / SNAPSHOT_FILE_NAME
    if local_snap.exists():
        return local_snap.read_text(encoding="utf-8")

    candidates: list[tuple[float, Path]] = []
    for ws_dir in get_workspace_dirs(cwd):
        if not ws_dir.exists():
            continue
        try:
            for item in ws_dir.iterdir():
                if not item.is_dir() or item.name.startswith((".", "_")):
                    continue
                p = item / SNAPSHOT_FILE_NAME
                if p.exists():
                    candidates.append((p.stat().st_mtime, p))
        except OSError:
            continue

    if candidates:
        candidates.sort(reverse=True)
        return candidates[0][1].read_text(encoding="utf-8")

    return f"Nenhum {SNAPSHOT_FILE_NAME} encontrado no diretório atual."


@mcp.tool()
def consultar_preferencias() -> str:
    """Retorna as preferências de código e regras pessoais salvas do usuário."""
    prefs_path = get_preferences_path()
    if prefs_path.exists():
        with open(prefs_path, "r", encoding="utf-8") as f:
            prefs = json.load(f)
        return json.dumps(prefs, indent=4, ensure_ascii=False)
    return "Nenhuma preferência pessoal salva ainda."


@mcp.tool()
def memorizar_preferencia(chave: str, valor: str) -> str:
    """Salva uma preferência ou regra de código do usuário na memória persistente.

    Exemplo de chave: 'banco_de_dados', 'framework_favorito', 'padrao_css'.
    """
    prefs_path = get_preferences_path()
    prefs: dict[str, object] = {}
    if prefs_path.exists():
        with open(prefs_path, "r", encoding="utf-8") as f:
            try:
                prefs = json.load(f)
            except json.JSONDecodeError:
                pass

    prefs[chave] = valor
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    with open(prefs_path, "w", encoding="utf-8") as f:
        json.dump(prefs, f, indent=4, ensure_ascii=False)

    console.log(f"[bold magenta]Nova preferência salva:[/bold magenta] {chave} -> {valor}")
    return f"Memória de preferência atualizada! {chave} = {valor}"


@mcp.tool()
def promover_versao(tipo: str = "patch", versao_explicita: str | None = None) -> str:
    """Promove a versão do projeto atual em package.json, App.tsx, build.gradle e manifest.json."""
    return version_tool.run_bump(os.getcwd(), tipo, versao_explicita)


def main() -> None:
    console.print("[bold cyan]Servidor StitsAgentMCP Iniciado![/bold cyan]")
    mcp.run()


if __name__ == "__main__":
    main()
