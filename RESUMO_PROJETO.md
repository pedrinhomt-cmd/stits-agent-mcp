# RESUMO DO PROJETO - stits-agent-mcp (Contexto StitsAgent)

## 📖 Guia de Contexto Rápido

### Destaques de `README.md`:
# StitsAgent
> **Local MCP Memory Server, Project Crawler, Git Auto-Sync Hooks & Developer Dashboard for Multi-Project AI Workflows.**
🌐 **Languages:** **English** | [Português (Brasil)](README.pt-BR.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Protocol: MCP](https://img.shields.io/badge/Protocol-FastMCP-purple.svg)](https://modelcontextprotocol.io/)
**StitsAgent** gives your AI coding assistants (Cursor, Claude Desktop, VS Code, Antigravity, Windsurf, etc.) persistent memory across repositories, personal coding preferences, Git context, semantic version bumping, and a lightweight local web dashboard — all 100% local and privacy-first.
---
## Preview


## 📂 Estrutura de Arquivos

- ./
    - .env.example
    - .gitignore
    - LICENSE
    - pyproject.toml
    - README.md
    - README.pt-BR.md
    - user_preferences.example.json
    - docs/
        - brand/
            - logo-mark.svg
            - logo-wordmark-dark.svg
            - logo-wordmark-light.svg
        - images/
            - dashboard-diagram.png
            - dashboard-main.png
    - landing/
        - index.html
    - src/
        - stits_agent/
            - config.py
            - crawler.py
            - dashboard.py
            - hooks.py
            - init_project.py
            - mcp_server.py
            - version_tool.py
            - __init__.py
            - __pycache__/

## 🛠️ Scripts e Ferramentas Identificadas

## 📌 Pendências de Código (TODOs)
- [ ] `crawler.py:52` - TODO_MARKERS = ("TODO" + ":", "FIXME" + ":", " TODO")