# StitsAgent

> **Servidor MCP de Memória Local, Crawler de Projetos, Git Hooks de Auto-Sync e Dashboard Web para desenvolvimento multi-projeto com IA.**

🌐 **Idiomas:** [English](README.md) | **Português (Brasil)**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Protocol: MCP](https://img.shields.io/badge/Protocol-FastMCP-purple.svg)](https://modelcontextprotocol.io/)

O **StitsAgent** oferece memória persistente entre repositórios, preferências pessoais unificadas, contexto Git, versionamento semântico e um painel web leve para assistentes de IA em IDEs (Cursor, Claude Desktop, VS Code, Antigravity, Windsurf etc.) — tudo 100% local e privado.

---

## Prévia Visual

![Dashboard do StitsAgent — Chat IA, Pomodoro, Análise de Contexto e Git Status](docs/images/dashboard-main.png)

<details>
<summary><strong>Diagrama de Arquitetura Mermaid Interativo (clique para expandir)</strong></summary>

![Dashboard do StitsAgent — Diagrama Mermaid Interativo](docs/images/dashboard-diagram.png)

</details>

---

## Principais Recursos

- **Servidor MCP de Memória (`stits-mcp`)**: Expõe o recurso `contexto://projeto` e 10 ferramentas para busca de contexto, atualização de memória, leitura de snapshots, status/histórico Git, preferências pessoais e promoção de versão.
- **Crawler Inteligente (`stits-crawler`)**: Mapeia a estrutura do projeto respeitando o `.gitignore`, extrai destaques de `README.md`/guias, cataloga scripts utilitários, lista `TODO`/`FIXME` e gera o `RESUMO_PROJETO.md`.
- **Dashboard Web Local sem Build (`stits-dashboard`)**: Servidor HTTP em Python puro (`http://127.0.0.1:8080`) com:
  - Alternância entre múltiplos projetos do workspace
  - Chat com Gemini (BYOK — `gemini-2.5-flash` / `gemini-2.5-pro`) usando o contexto do projeto ativo
  - Diagramas Mermaid interativos da estrutura de pastas (com zoom e pan)
  - Monitoramento de `git status` em tempo real e histórico de commits
  - Pomodoro, contadores de tempo de sessão/codificação e gráficos Chart.js dos últimos 7 dias
  - Editor visual em modal para preferências globais da IA
- **Automação com Git Hooks (`stits-install-hooks` e `stits-sync-all`)**: Atualiza o `RESUMO_PROJETO.md` automaticamente a cada `git commit` em todos os repositórios do workspace.
- **Versionador Multi-Stack (`stits-bump`)**: Promove versões (`major`, `minor`, `patch`) em sincronia entre `package.json`, `App.(tsx|jsx|js)`, `build.gradle` e `manifest.json`.
- **Inicializador de Projetos (`stits-init`)**: Cria novos projetos Git já com `.agent/workflows/`, `release.ps1` e memória inicial gerada.

---

## Início Rápido

### 1. Instalação

```bash
git clone https://github.com/pedrinhomt-cmd/stits-agent-mcp.git
cd stits-agent-mcp
pip install -e .
```

### 2. Configuração (Opcional)

Copie `.env.example` para `.env`:

```bash
cp .env.example .env
```

- Defina `STITS_WORKSPACE_DIRS` para listar suas pastas de projetos (separadas por `;` no Windows ou `:` no Linux/macOS).
- Defina `GEMINI_API_KEY` para habilitar a aba de Chat com IA no dashboard.

### 3. Mapeie seu Projeto e Abra o Dashboard

```bash
cd /caminho/do/seu-projeto
stits-crawler
stits-dashboard
```

Acesse **http://127.0.0.1:8080** no navegador (ou `/landing` para a página de apresentação).

---

## Conectando na sua IDE (MCP)

Adicione o servidor MCP nas configurações da sua IDE (Antigravity, Cursor, Claude Desktop, VS Code etc.):

```json
{
  "mcpServers": {
    "stits-agent": {
      "command": "stits-mcp",
      "env": {
        "STITS_WORKSPACE_DIRS": "C:\\Users\\seu-usuario\\projetos"
      }
    }
  }
}
```

> **Dica:** Se a IDE não herdar o `PATH` do seu ambiente virtual Python, use o caminho completo do executável `python` em `"command"` e passe `"args": ["-m", "stits_agent.mcp_server"]`.

### Ferramentas e Recursos MCP Disponíveis

| Tipo | Nome | Descrição |
| :--- | :--- | :--- |
| Recurso | `contexto://projeto` | Lê o `RESUMO_PROJETO.md` do projeto atual |
| Tool | `mostrar_diretorio_trabalho` | Mostra o diretório ativo do agente |
| Tool | `buscar_contexto_projeto` | Busca termos técnicos e regras no resumo |
| Tool | `atualizar_memoria` | Registra decisões arquiteturais no resumo |
| Tool | `executar_crawler` | Atualiza o `RESUMO_PROJETO.md` instantaneamente |
| Tool | `ler_snapshot` | Lê o `SITUATION_SNAPSHOT.md` do projeto |
| Tool | `consultar_git_status` | Retorna o `git status --short` |
| Tool | `consultar_historico_git` | Lista os commits recentes |
| Tool | `consultar_preferencias` | Lê suas preferências globais de desenvolvimento |
| Tool | `memorizar_preferencia` | Salva uma nova regra pessoal de código |
| Tool | `promover_versao` | Atualiza versão em projetos web e mobile |

## Memória Persistente (`RESUMO_PROJETO.md`)

O resumo do projeto é dividido em duas zonas:

- **Zona gerada** — tudo acima do marcador: árvore de arquivos, destaques dos guias, scripts utilitários e `TODO`s. É reescrita pelo crawler a cada execução.
- **Zona durável** — tudo abaixo de `<!-- STITS:MEMORIA -->`: decisões salvas com `atualizar_memoria`. O crawler e os hooks de Git **nunca** a descartam.

```markdown
# RESUMO DO PROJETO - meu-projeto (Contexto StitsAgent)

## 📂 Estrutura de Arquivos
...

<!-- STITS:MEMORIA -->
### Memória (2026-12-05)
2026-12-05 — ROI fixado em 60% central; mesmo recorte no treino e na inferência.
```

Mantenha as entradas curtas e datadas. Nunca grave segredos, tokens ou dados pessoais.

---

## Comandos CLI

| Comando | O que faz |
| :--- | :--- |
| `stits-mcp` | Inicia o servidor FastMCP |
| `stits-dashboard [--port 8080]` | Inicia o painel web local |
| `stits-crawler [caminho]` | Gera ou atualiza o `RESUMO_PROJETO.md` |
| `stits-sync-all [pastas...]` | Atualiza em lote todos os projetos do workspace |
| `stits-install-hooks [pastas...]` | Instala hooks `pre-commit` e `post-commit` nos repositórios |
| `stits-bump [--type patch\|minor\|major]` | Promove a versão semântica dos arquivos do projeto |
| `stits-init <nome-projeto>` | Cria um novo projeto já integrado ao StitsAgent |

---

## Privacidade e Armazenamento Local

- Suas preferências pessoais são salvas fora dos repositórios em `~/.stits_agent/user_preferences.json` (configurável via `STITS_PREFS_PATH`).
- Logs de sessão ficam localmente em `stits_logs/` (já ignorados no `.gitignore`).
- Zero telemetria; o chat opcional usa exclusivamente a sua própria chave de API (BYOK).

---

## Licença

Distribuído sob a [Licença MIT](LICENSE).
