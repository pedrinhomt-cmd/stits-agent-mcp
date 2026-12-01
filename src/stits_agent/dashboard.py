"""StitsAgent Local Web Dashboard — Project Explorer, Diagrams, Git, Timers & Gemini Chat."""

from __future__ import annotations

import argparse
import html as html_lib
import http.server
import json
import os
import socketserver
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import (
    LOGS_DIR_NAME,
    RESUMO_FILE_NAME,
    discover_projects,
    get_dashboard_port,
    get_gemini_api_key,
    get_gemini_fallback_model,
    get_gemini_model,
    get_preferences_path,
    resolve_project_path,
)

genai_client = None
GEMINI_KEY = get_gemini_api_key()
if GEMINI_KEY:
    try:
        from google import genai

        genai_client = genai.Client(api_key=GEMINI_KEY)
    except ImportError:
        genai_client = None


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass  # Silence HTTP request logs

    def _send_json(self, payload: object, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def do_GET(self) -> None:
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        q = parse_qs(parsed_url.query)
        nome = q.get("nome", [None])[0]
        projeto = q.get("projeto", [None])[0]

        if path == "/":
            self.serve_dashboard()
        elif path in ("/landing", "/sobre", "/about"):
            self.serve_landing_page()
        elif path == "/api/projeto":
            self.serve_projeto_data(nome)
        elif path == "/api/status":
            self.serve_api_status(projeto)
        elif path == "/api/run-crawler":
            self.handle_run_crawler(nome)
        elif path == "/api/search":
            self.handle_search(projeto, q.get("q", [""])[0])
        elif path == "/api/git-log":
            self.handle_git_log(nome, int(q.get("limit", ["15"])[0]))
        elif path == "/api/resumo-age":
            self.handle_resumo_age(nome)
        elif path == "/api/save-session":
            self.handle_save_session(nome, q.get("sessao", ["0"])[0], q.get("codigo", ["0"])[0])
        elif path == "/api/prefs-get":
            self.handle_prefs_get()
        elif path == "/api/logs-stats":
            self.handle_logs_stats(nome)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        parsed_url = urlparse(self.path)
        q = parse_qs(parsed_url.query)
        nome = q.get("nome", [None])[0]
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length)

        if parsed_url.path == "/api/prefs-save":
            self.handle_prefs_save(post_data)
        elif parsed_url.path == "/api/chat":
            self.handle_chat(nome, post_data)
        else:
            self.send_error(404)

    def serve_landing_page(self) -> None:
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        pkg_root = Path(__file__).resolve().parents[2]
        candidates = [
            pkg_root / "landing" / "index.html",
            Path.cwd() / "landing" / "index.html",
        ]
        for candidate in candidates:
            if candidate.exists():
                self.wfile.write(candidate.read_text(encoding="utf-8").encode("utf-8"))
                return

        self.wfile.write("<h1>Landing Page não encontrada.</h1>".encode("utf-8"))

    def serve_dashboard(self) -> None:
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        projetos = discover_projects()
        projeto_atual = Path.cwd().name
        opcoes = " ".join(
            f'<option value="{html_lib.escape(str(p["nome"]), quote=True)}" '
            f'{"selected" if p["nome"] == projeto_atual else ""}>'
            f'{html_lib.escape(str(p["nome"]))}{" (Atual)" if p.get("atual") else ""}</option>'
            for p in projetos
        )

        page_html = f"""<!DOCTYPE html>
<html lang="pt-BR" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>STITS Agent — Painel de Controle</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='1' y='1' width='30' height='30' rx='5' fill='%23131217' stroke='%23222224' stroke-width='1.5'/%3E%3Ctext x='8' y='22.5' font-family='Arial Black,sans-serif' font-weight='900' font-size='18' fill='%23ffffff'%3ES%3C/text%3E%3Crect x='21.5' y='18.5' width='4' height='4' fill='%234a8ad6'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@800;900&family=Public+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
mermaid.initialize({{ startOnLoad: false, theme: 'base' }});
window.mermaid = mermaid;
</script>
<script src="https://cdn.jsdelivr.net/npm/svg-pan-zoom@3.6.1/dist/svg-pan-zoom.min.js"></script>
<style>
/* StitsAgent Control Panel — Data Terminal style (tasteskill + ui-ux-pro-max + Emil Kowalski motion)
   Desktop 1440px grid arithmetic:
   rail 56px + canvas 1384px (padding 32px left + 32px right = 1320px content width)
   main workspace 956px + gutter 24px + right rail 340px = 1320px */
:root {{
  color-scheme: dark;
  --ground: #171719;
  --surface: #131217;
  --raised: #212023;
  --border: #222224;
  --rule: #1b1a1f;
  --control: #3a3a3e;
  --text: #ffffff;
  --muted: #9a9ca3;
  --accent: #4a8ad6;
  --primary: #ffffff;
  --primary-ink: #111113;
  --positive: #44a282;
  --negative: #e5566f;
  --warning: #d9a441;
  --chart-1: #4a8ad6;
  --chart-2: #5a5c63;
  --pill-positive-bg: #1b2828;
  --pill-positive-ink: #5fc39c;
  --pill-negative-bg: #2c1a20;
  --pill-negative-ink: #e5566f;
  --pill-warning-bg: #2a2416;
  --pill-warning-ink: #d9a441;
  --pill-neutral-bg: #212023;
  --pill-neutral-ink: #bdbdc0;

  --radius-card: 6px;
  --radius-control: 6px;
  --radius-pill: 999px;
  --rail-width: 56px;
  --gap: 20px;
  --pad: 24px;
  --card-pad: 18px;
  --control-height: 34px;
  --row-height: 42px;

  --font: "Public Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-brand: "Archivo", "Public Sans", system-ui, sans-serif;
  --fs-title: 26px;
  --fs-section: 16px;
  --fs-kpi: 20px;
  --fs-body: 13px;
  --fs-small: 12px;

  --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
  --t-fast: 150ms;
  --t-ui: 180ms;
}}

:root[data-theme="light"] {{
  color-scheme: light;
  --ground: #f6f6f7;
  --surface: #ffffff;
  --raised: #efefef;
  --border: #e4e4e7;
  --rule: #ededef;
  --control: #c7c9ce;
  --text: #111113;
  --muted: #595c64;
  --accent: #1d5fbf;
  --primary: #111113;
  --primary-ink: #ffffff;
  --positive: #247b50;
  --negative: #c4242a;
  --warning: #92400e;
  --chart-1: #1d5fbf;
  --chart-2: #b9bcc4;
  --pill-positive-bg: #dcfae5;
  --pill-positive-ink: #04250e;
  --pill-negative-bg: #ffedea;
  --pill-negative-ink: #831c1e;
  --pill-warning-bg: #fffbeb;
  --pill-warning-ink: #92400e;
  --pill-neutral-bg: #ededef;
  --pill-neutral-ink: #3a3c42;
}}

*, *::before, *::after {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }}
body {{
  margin: 0;
  background: var(--ground);
  color: var(--text);
  font-family: var(--font);
  font-size: var(--fs-body);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}}
h1, h2, h3, p {{ margin: 0; }}
button, input, select, textarea {{ font: inherit; color: inherit; }}
svg {{ display: block; flex: none; }}
:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }}
.num {{ font-variant-numeric: tabular-nums; }}

/* SCROLLBARS (INTEGRADAS AO FUNDO DARK/LIGHT) */
html, body, * {{
  scrollbar-width: thin;
  scrollbar-color: var(--control) var(--ground);
}}
::-webkit-scrollbar {{
  width: 8px;
  height: 8px;
}}
::-webkit-scrollbar-track {{
  background: var(--ground);
}}
::-webkit-scrollbar-thumb {{
  background: var(--control);
  border-radius: 4px;
  border: 2px solid var(--ground);
}}
::-webkit-scrollbar-thumb:hover {{
  background: var(--muted);
}}
::-webkit-scrollbar-corner {{
  background: var(--ground);
}}
.chat-msgs::-webkit-scrollbar-track,
.code-view::-webkit-scrollbar-track,
#commits-container::-webkit-scrollbar-track,
.chat-msgs::-webkit-scrollbar-corner,
.code-view::-webkit-scrollbar-corner,
#commits-container::-webkit-scrollbar-corner {{
  background: var(--surface);
}}
.chat-msgs::-webkit-scrollbar-thumb,
.code-view::-webkit-scrollbar-thumb,
#commits-container::-webkit-scrollbar-thumb {{
  border-color: var(--surface);
}}
.chat-msgs, .code-view, #commits-container {{
  scrollbar-color: var(--control) var(--surface);
}}

/* SHELL: 56px ICON RAIL + FLUID CANVAS */
.app {{
  display: grid;
  grid-template-columns: var(--rail-width) minmax(0, 1fr);
  min-height: 100svh;
}}

.rail {{
  position: sticky;
  top: 0;
  height: 100svh;
  background: var(--ground);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 16px 0;
  gap: 6px;
  z-index: 50;
}}
.rail-brand {{
  width: 34px;
  height: 34px;
  border-radius: var(--radius-card);
  border: 1px solid var(--border);
  background: var(--surface);
  display: inline-flex;
  align-items: baseline;
  justify-content: center;
  gap: 1px;
  padding-top: 6px;
  color: var(--text);
  margin-bottom: 12px;
  text-decoration: none;
  transition: border-color var(--t-fast) var(--ease-out);
}}
.rail-brand:hover {{ border-color: var(--control); }}
.rail-mark-s {{
  font-family: var(--font-brand);
  font-weight: 900;
  font-size: 16px;
  line-height: 1;
  letter-spacing: -0.04em;
}}
.rail-mark-dot {{
  width: 4px;
  height: 4px;
  background: var(--accent);
  display: inline-block;
  flex: none;
}}
.rail-group {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  width: 100%;
}}
.rail-divider {{
  width: 20px;
  height: 1px;
  background: var(--border);
  margin: 10px 0;
}}
.rail-bottom {{
  margin-top: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  width: 100%;
}}
.rail-btn {{
  position: relative;
  width: 100%;
  height: 40px;
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 0;
  transition: color var(--t-fast) var(--ease-out), background-color var(--t-fast) var(--ease-out);
}}
.rail-btn:hover {{ color: var(--text); background: var(--raised); }}
.rail-btn[aria-current="page"] {{ color: var(--text); }}
.rail-btn[aria-current="page"]::after {{
  content: "";
  position: absolute;
  right: -1px;
  top: 8px;
  bottom: 8px;
  width: 1px;
  background: var(--accent);
}}
.rail-lbl {{ display: none; font-size: 11px; line-height: 1; }}

/* CANVAS */
.canvas {{
  min-width: 0;
  padding: 16px var(--pad) var(--pad);
  display: flex;
  flex-direction: column;
  gap: var(--gap);
}}

/* TOP UTILITY BAR (SCOPE + SEARCH + CLOCK) */
.topbar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--border);
  flex-wrap: wrap;
}}
.scope-left {{
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}}
.brand-wordmark {{
  display: inline-flex;
  align-items: baseline;
  white-space: nowrap;
  text-decoration: none;
  line-height: 1;
}}
.brand-stits {{
  font-family: var(--font-brand);
  font-weight: 900;
  font-size: 16px;
  letter-spacing: -0.04em;
  color: var(--text);
}}
.brand-dot {{
  width: 4px;
  height: 4px;
  background: var(--accent);
  display: inline-block;
  margin: 0 5px 0 2px;
  flex: none;
}}
.brand-agent {{
  font-family: var(--font);
  font-weight: 400;
  font-size: 15px;
  letter-spacing: -0.01em;
  color: var(--muted);
}}
.scope-sep {{ color: var(--muted); }}
.proj-select {{
  height: var(--control-height);
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--control);
  border-radius: var(--radius-control);
  padding: 0 28px 0 10px;
  font-size: var(--fs-body);
  font-weight: 500;
  cursor: pointer;
  transition: border-color var(--t-fast) var(--ease-out);
}}
.proj-select:hover {{ border-color: var(--muted); }}
.proj-select option {{ background: var(--surface); color: var(--text); }}

.topbar-right {{
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}}
.search-wrap {{
  position: relative;
  display: flex;
  align-items: center;
}}
.search-icon {{
  position: absolute;
  left: 10px;
  color: var(--muted);
  pointer-events: none;
}}
.search-input {{
  height: var(--control-height);
  width: 260px;
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--control);
  border-radius: var(--radius-control);
  padding: 0 56px 0 32px;
  font-size: var(--fs-body);
  transition: border-color var(--t-fast) var(--ease-out);
}}
.search-input::placeholder {{ color: var(--muted); }}
.search-input:focus {{ border-color: var(--accent); outline: none; }}
.search-kbd {{
  position: absolute;
  right: 8px;
  font-size: 11px;
  color: var(--muted);
  border: 1px solid var(--border);
  background: var(--ground);
  border-radius: 4px;
  padding: 1px 5px;
  pointer-events: none;
}}
.clock {{
  font-size: var(--fs-small);
  color: var(--muted);
  white-space: nowrap;
  padding-left: 6px;
}}

/* TITLE ROW */
.title-row {{
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}}
.title-main {{
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}}
.title-line {{
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}}
.title-line h1 {{
  font-size: var(--fs-title);
  line-height: 1.2;
  font-weight: 600;
  letter-spacing: -0.015em;
  color: var(--text);
}}
.finding {{
  font-size: var(--fs-body);
  color: var(--muted);
}}
.title-actions {{
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}}

/* BUTTONS */
.btn {{
  height: var(--control-height);
  padding: 0 14px;
  border-radius: var(--radius-control);
  border: 1px solid var(--control);
  background: transparent;
  color: var(--text);
  font-size: var(--fs-body);
  font-weight: 500;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  white-space: nowrap;
  transition: background-color var(--t-fast) var(--ease-out), border-color var(--t-fast) var(--ease-out), opacity var(--t-fast) var(--ease-out);
}}
.btn:hover {{ background: var(--raised); border-color: var(--muted); }}
.btn:active {{ opacity: 0.85; }}
.btn:disabled {{ opacity: 0.55; cursor: not-allowed; }}
.btn-primary {{
  background: var(--primary);
  color: var(--primary-ink);
  border-color: var(--primary);
}}
.btn-primary:hover {{
  background: var(--primary);
  border-color: var(--primary);
  opacity: 0.88;
}}
.btn-icon {{
  width: var(--control-height);
  padding: 0;
}}
.text-action {{
  background: none;
  border: 0;
  padding: 0;
  color: var(--accent);
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
}}
.text-action:hover {{ text-decoration: underline; text-underline-offset: 3px; }}

/* STATUS PILLS */
.pill {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 22px;
  padding: 0 9px;
  border-radius: var(--radius-pill);
  font-size: var(--fs-small);
  font-weight: 500;
  background: var(--pill-neutral-bg);
  color: var(--pill-neutral-ink);
  white-space: nowrap;
  flex: none;
}}
.pill.pos {{ background: var(--pill-positive-bg); color: var(--pill-positive-ink); }}
.pill.warn {{ background: var(--pill-warning-bg); color: var(--pill-warning-ink); }}
.pill.neg {{ background: var(--pill-negative-bg); color: var(--pill-negative-ink); }}
.pill-btn {{ border: 0; cursor: pointer; }}
.pill-btn:hover {{ opacity: 0.88; }}

/* DIVIDED TELEMETRY KPI STRIP */
.kpis {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
}}
.kpi {{
  padding: 16px var(--card-pad);
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}}
.kpi + .kpi {{ border-left: 1px solid var(--border); }}
.kpi-label {{
  font-size: var(--fs-small);
  color: var(--muted);
  font-weight: 400;
}}
.kpi-value {{
  font-size: var(--fs-kpi);
  line-height: 1.25;
  font-weight: 500;
  color: var(--text);
  letter-spacing: -0.01em;
}}
.kpi-value small {{
  font-size: 12px;
  font-weight: 400;
  color: var(--muted);
  margin-left: 3px;
}}
.kpi-meta {{
  font-size: var(--fs-small);
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.kpi-meta.pos {{ color: var(--positive); }}
.kpi-meta.warn {{ color: var(--warning); }}

/* STITSAGENT SIGNATURE: CONTEXT COMPOSITION BAR */
.comp-track {{
  display: flex;
  width: 100%;
  height: 3px;
  background: var(--rule);
  margin-top: 4px;
  gap: 2px;
  overflow: hidden;
}}
.comp-seg-l {{ background: var(--accent); height: 100%; }}
.comp-seg-n {{ background: var(--muted); height: 100%; }}
.comp-seg-e {{ background: var(--control); height: 100%; }}

/* MAIN WORKSPACE GRID */
.workspace-grid {{
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: var(--gap);
  align-items: stretch;
}}

.panel {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  padding: var(--card-pad);
  min-width: 0;
  display: flex;
  flex-direction: column;
}}
.panel-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}}
.panel-head h2 {{
  font-size: var(--fs-section);
  line-height: 1.3;
  font-weight: 600;
  color: var(--text);
}}
.panel-meta {{
  font-size: var(--fs-small);
  color: var(--muted);
}}

/* PRIMARY PANEL & UNDERLINE TABS (DATA-TERMINAL 1PX ACCENT MOVE) */
.main-panel {{
  padding: 0;
  overflow: hidden;
}}
.tabs-bar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 var(--card-pad);
  border-bottom: 1px solid var(--border);
  min-height: 44px;
}}
.tabs {{
  display: flex;
  align-items: stretch;
  gap: 20px;
  overflow-x: auto;
  scrollbar-width: none;
}}
.tabs::-webkit-scrollbar {{ display: none; }}
.tab {{
  position: relative;
  border: 0;
  background: transparent;
  padding: 12px 0;
  font-size: var(--fs-body);
  font-weight: 500;
  color: var(--muted);
  cursor: pointer;
  white-space: nowrap;
  transition: color var(--t-fast) var(--ease-out);
}}
.tab:hover {{ color: var(--text); }}
.tab[aria-selected="true"] {{ color: var(--text); }}
.tab[aria-selected="true"]::after {{
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 1px;
  background: var(--accent);
}}
.view-area {{
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 420px;
}}

/* CHAT VIEW */
#chat-container {{
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 420px;
}}
.chat-msgs {{
  flex: 1;
  padding: var(--card-pad);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-height: 440px;
}}
.starter-block {{
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 4px;
}}
.starter-label {{
  font-size: var(--fs-small);
  color: var(--muted);
}}
.starter-grid {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}}
.starter-btn {{
  text-align: left;
  padding: 12px 14px;
  background: var(--ground);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  color: var(--text);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: border-color var(--t-fast) var(--ease-out), background-color var(--t-fast) var(--ease-out);
}}
.starter-btn:hover {{ border-color: var(--control); background: var(--raised); }}
.starter-title {{ font-size: var(--fs-body); font-weight: 500; color: var(--text); }}
.starter-sub {{ font-size: var(--fs-small); color: var(--muted); line-height: 1.4; }}
.context-preview {{
  margin-top: 4px;
  padding: 12px 14px;
  background: var(--ground);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  display: flex;
  flex-direction: column;
  gap: 6px;
}}
.context-preview-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--fs-small);
  color: var(--muted);
}}
.context-preview-rows {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 16px;
  font-size: var(--fs-small);
}}
.ctx-row {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  border-top: 1px solid var(--rule);
  min-width: 0;
}}
.ctx-row-name {{
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}
.ctx-row-val {{ color: var(--muted); white-space: nowrap; }}
.msg {{
  max-width: 82%;
  padding: 12px 14px;
  border-radius: var(--radius-card);
  font-size: 14px;
  line-height: 1.55;
  word-wrap: break-word;
}}
.msg-role {{
  font-size: var(--fs-small);
  color: var(--muted);
  margin-bottom: 4px;
  font-weight: 500;
}}
.msg.ai {{
  align-self: flex-start;
  background: var(--ground);
  border: 1px solid var(--border);
  color: var(--text);
}}
.msg.user {{
  align-self: flex-end;
  background: var(--raised);
  border: 1px solid var(--control);
  color: var(--text);
}}
.msg.err {{
  border-color: var(--negative);
  color: var(--negative);
}}
.chat-composer {{
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px var(--card-pad);
  border-top: 1px solid var(--border);
  background: var(--surface);
  margin-top: auto;
}}
.chat-input {{
  flex: 1;
  height: 38px;
  background: var(--ground);
  border: 1px solid var(--control);
  border-radius: var(--radius-control);
  padding: 0 12px;
  color: var(--text);
  font-size: 14px;
  transition: border-color var(--t-fast) var(--ease-out);
}}
.chat-input::placeholder {{ color: var(--muted); }}
.chat-input:focus {{ border-color: var(--accent); outline: none; }}

/* TEXT / RESUMO VIEW */
#text-container {{
  display: none;
  flex: 1;
  flex-direction: column;
}}
.search-banner {{
  display: none;
  align-items: center;
  justify-content: space-between;
  padding: 10px var(--card-pad);
  border-bottom: 1px solid var(--border);
  background: var(--ground);
  font-size: var(--fs-small);
  color: var(--muted);
}}
.search-banner.on {{ display: flex; }}
.code-view {{
  margin: 0;
  padding: var(--card-pad);
  background: var(--surface);
  color: var(--text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; /* taste-skill-ignore */
  font-size: 12.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  overflow: auto;
  flex: 1;
  max-height: 520px;
}}

/* MERMAID DIAGRAM VIEW */
#mermaid-container {{
  display: none;
  position: relative;
  flex: 1;
  min-height: 460px;
  background: var(--ground);
  overflow: hidden;
}}
#mermaid-content {{
  width: 100%;
  height: 480px;
  display: flex;
  align-items: center;
  justify-content: center;
}}
.diag-controls {{
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 10;
  display: flex;
  gap: 6px;
}}
.diag-btn {{
  height: 30px;
  min-width: 30px;
  padding: 0 10px;
  border-radius: var(--radius-control);
  border: 1px solid var(--control);
  background: var(--surface);
  color: var(--text);
  font-size: var(--fs-small);
  font-weight: 500;
  cursor: pointer;
  transition: background-color var(--t-fast) var(--ease-out);
}}
.diag-btn:hover {{ background: var(--raised); }}

/* GIT COMMITS TABLE VIEW */
#commits-container {{
  display: none;
  flex: 1;
  overflow: auto;
  max-height: 520px;
}}
.commits-table {{
  width: 100%;
  border-collapse: collapse;
}}
.commits-table th {{
  height: 36px;
  padding: 0 var(--card-pad);
  text-align: left;
  font-size: var(--fs-small);
  font-weight: 400;
  color: var(--muted);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}}
.commits-table td {{
  padding: 11px var(--card-pad);
  border-bottom: 1px solid var(--rule);
  vertical-align: baseline;
  font-size: var(--fs-body);
}}
.commits-table tbody tr:last-child td {{ border-bottom: 0; }}
.commits-table th.r, .commits-table td.r {{ text-align: right; white-space: nowrap; color: var(--muted); }}
.commit-sha {{
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; /* taste-skill-ignore */
  font-size: var(--fs-small);
  color: var(--accent);
  white-space: nowrap;
}}

/* CHARTS VIEW (CUSTOM CLEAN SVG) */
#charts-container {{
  display: none;
  flex: 1;
  padding: var(--card-pad);
  flex-direction: column;
  gap: 16px;
}}
.chart-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}}
.chart-legend {{
  display: flex;
  align-items: center;
  gap: 16px;
  font-size: var(--fs-small);
  color: var(--muted);
}}
.legend-item {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
}}
.legend-swatch {{
  width: 8px;
  height: 8px;
  border-radius: 2px;
  display: inline-block;
}}
.chart-stage {{
  width: 100%;
  min-height: 260px;
}}
.chart-empty {{
  border: 1px dashed var(--control);
  border-radius: var(--radius-card);
  padding: 16px;
  font-size: var(--fs-body);
  color: var(--muted);
}}

/* RIGHT SIDE RAIL */
.side-column {{
  display: flex;
  flex-direction: column;
  gap: var(--gap);
  min-width: 0;
}}
.panel.focus-active {{ border-color: var(--accent); }}

/* POMODORO */
.pomo-readout {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
}}
.pomo-time {{
  font-size: 32px;
  line-height: 1.1;
  font-weight: 500;
  letter-spacing: -0.02em;
  color: var(--text);
}}
.pomo-time.active {{ color: var(--accent); }}
.pomo-time.done {{ color: var(--positive); }}
.pg-track {{
  width: 100%;
  height: 4px;
  background: var(--rule);
  border-radius: 2px;
  overflow: hidden;
  margin-bottom: 14px;
}}
.pg-fill {{
  height: 100%;
  width: 0%;
  background: var(--accent);
  transition: width 300ms linear;
}}
.pomo-actions {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}}

/* GIT WORKING TREE PANEL */
.path-line {{
  font-size: var(--fs-small);
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 10px;
}}
.git-pre {{
  margin: 0;
  padding: 10px 12px;
  background: var(--ground);
  border: 1px solid var(--rule);
  border-radius: var(--radius-card);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; /* taste-skill-ignore */
  font-size: 12px;
  line-height: 1.55;
  color: var(--text);
  min-height: 76px;
  max-height: 112px;
  overflow: auto;
  white-space: pre;
}}

/* AGENT STATUS PANEL */
.agent-panel {{
  flex: 1;
}}
.kv-list {{
  display: flex;
  flex-direction: column;
  margin-bottom: 14px;
}}
.kv-row {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 34px;
  font-size: var(--fs-small);
}}
.kv-row + .kv-row {{ border-top: 1px solid var(--rule); }}
.kv-k {{ color: var(--muted); }}
.kv-v {{ color: var(--text); text-align: right; }}
.agent-foot {{ margin-top: auto; }}

/* SPINNER */
.spin {{
  width: 13px;
  height: 13px;
  border: 1.5px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  display: none;
  animation: stits-spin 650ms linear infinite;
}}
.spin.on {{ display: inline-block; }}
@keyframes stits-spin {{ to {{ transform: rotate(360deg); }} }}

/* TOASTS */
#toast-container {{
  position: fixed;
  bottom: 20px;
  right: 20px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  z-index: 900;
}}
.toast {{
  background: var(--raised);
  color: var(--text);
  border: 1px solid var(--control);
  border-left: 2px solid var(--accent);
  border-radius: var(--radius-card);
  padding: 10px 14px;
  font-size: var(--fs-body);
  max-width: 360px;
  opacity: 0;
  transform: translateY(6px);
  transition: opacity var(--t-ui) var(--ease-out), transform var(--t-ui) var(--ease-out);
}}
.toast.show {{ opacity: 1; transform: translateY(0); }}
.toast.success {{ border-left-color: var(--positive); }}
.toast.error {{ border-left-color: var(--negative); }}

/* MODAL PREFERENCES */
.modal-overlay {{
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  z-index: 1000;
  align-items: center;
  justify-content: center;
  padding: 16px;
}}
.modal-overlay.open {{ display: flex; }}
.modal {{
  background: var(--surface);
  border: 1px solid var(--control);
  border-radius: var(--radius-card);
  padding: 20px;
  width: 460px;
  max-width: 100%;
  display: flex;
  flex-direction: column;
  gap: 14px;
}}
.modal-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}}
.modal-head h2 {{ font-size: var(--fs-section); font-weight: 600; }}
.field-label {{
  display: block;
  font-size: var(--fs-small);
  color: var(--muted);
  margin-bottom: 6px;
}}
#prefs-textarea {{
  width: 100%;
  height: 220px;
  background: var(--ground);
  color: var(--text);
  border: 1px solid var(--control);
  border-radius: var(--radius-control);
  padding: 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; /* taste-skill-ignore */
  font-size: 12.5px;
  line-height: 1.5;
  resize: vertical;
}}
#prefs-textarea:focus {{ border-color: var(--accent); outline: none; }}
.modal-actions {{
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}}

/* MOBILE UTILITIES ROW (HIDDEN ON DESKTOP) */
.mobile-utils {{ display: none; gap: 6px; }}

/* TABLET & PHONE BREAKPOINTS */
@media (max-width: 1100px) {{
  .workspace-grid {{ grid-template-columns: 1fr; }}
  .kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .kpi:nth-child(3) {{ border-left: 0; border-top: 1px solid var(--border); }}
  .kpi:nth-child(4) {{ border-top: 1px solid var(--border); }}
}}

@media (max-width: 768px) {{
  .app {{ grid-template-columns: 1fr; }}
  .rail {{
    position: fixed;
    top: auto;
    bottom: 0;
    left: 0;
    right: 0;
    height: 60px;
    width: 100%;
    flex-direction: row;
    justify-content: space-around;
    padding: 0 8px;
    border-right: 0;
    border-top: 1px solid var(--border);
  }}
  .rail-brand, .rail-divider, .rail-bottom {{ display: none; }}
  .rail-group {{
    flex-direction: row;
    justify-content: space-around;
    height: 100%;
    gap: 0;
  }}
  .rail-btn {{
    min-width: 48px;
    height: 100%;
    gap: 4px;
  }}
  .rail-btn[aria-current="page"]::after {{
    right: 12px;
    left: 12px;
    top: -1px;
    bottom: auto;
    width: auto;
    height: 1px;
  }}
  .rail-lbl {{ display: block; }}
  .mobile-utils {{ display: inline-flex; align-items: center; }}
  .canvas {{ padding: 14px 16px 76px; gap: 16px; }}
  .topbar {{ gap: 10px; padding-bottom: 12px; }}
  .scope-left {{ width: 100%; justify-content: space-between; }}
  .proj-select {{ flex: 1; min-width: 0; }}
  .topbar-right {{ width: 100%; flex-wrap: nowrap; }}
  .search-wrap {{ flex: 1; min-width: 0; }}
  .search-input {{ width: 100%; }}
  .search-kbd, .clock, #view-label {{ display: none; }}
  .title-line h1 {{ font-size: 22px; }}
  .btn, .proj-select, .search-input, .chat-input {{ min-height: 44px; font-size: 16px; }}
  .btn-icon {{ width: 44px; }}
  .view-area, #chat-container {{ min-height: 360px; }}
  .starter-grid {{ grid-template-columns: 1fr; }}
  .context-preview-rows {{ grid-template-columns: 1fr; }}
  .tabs {{ gap: 16px; }}
  #toast-container {{ bottom: 72px; right: 16px; left: 16px; }}
  .toast {{ max-width: none; }}
}}

@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }}
}}
</style>
</head>
<body>
<div class="app">
  <!-- ICON RAIL (56px desktop / bottom bar phone) -->
  <nav class="rail" aria-label="Navegação principal">
    <a class="rail-brand" href="/" aria-label="STITS Agent Início" title="STITS Agent">
      <span class="rail-mark-s" aria-hidden="true">S</span><span class="rail-mark-dot" aria-hidden="true"></span>
    </a>

    <div class="rail-group">
      <button type="button" class="rail-btn" id="nav-chat" aria-current="page" aria-label="Assistente" title="Assistente" onclick="switchView('chat')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
        <span class="rail-lbl">Chat</span>
      </button>
      <button type="button" class="rail-btn" id="nav-text" aria-label="Resumo do projeto" title="Resumo" onclick="switchView('text')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
        <span class="rail-lbl">Resumo</span>
      </button>
      <button type="button" class="rail-btn" id="nav-diag" aria-label="Diagrama de pastas" title="Diagrama" onclick="switchView('diag')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="6" height="6" rx="1"/><rect x="15" y="3" width="6" height="6" rx="1"/><rect x="15" y="15" width="6" height="6" rx="1"/><path d="M9 6h6M12 6v12h3"/></svg>
        <span class="rail-lbl">Mapa</span>
      </button>
      <button type="button" class="rail-btn" id="nav-git" aria-label="Histórico Git" title="Histórico Git" onclick="switchView('commits')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><line x1="3" y1="12" x2="9" y2="12"/><line x1="15" y1="12" x2="21" y2="12"/></svg>
        <span class="rail-lbl">Git</span>
      </button>
      <button type="button" class="rail-btn" id="nav-chart" aria-label="Produtividade" title="Produtividade" onclick="switchView('chart')">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>
        <span class="rail-lbl">Horas</span>
      </button>
    </div>

    <div class="rail-divider" role="separator"></div>

    <div class="rail-bottom">
      <button type="button" class="rail-btn" onclick="salvarSessao()" aria-label="Salvar sessão do dia" title="Salvar sessão">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>
      </button>
      <button type="button" class="rail-btn" onclick="abrirPreferencias()" aria-label="Preferências do agente" title="Preferências">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
      </button>
      <button type="button" class="rail-btn" id="btn-theme" onclick="toggleTheme()" aria-label="Alternar tema claro ou escuro" title="Alternar tema (Ctrl+T)">
        <svg id="theme-ico" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>
      </button>
      <button type="button" class="rail-btn" onclick="window.open('/landing', '_blank')" aria-label="Abrir página institucional" title="Página StitsAgent">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
      </button>
    </div>
  </nav>

  <!-- MAIN CANVAS -->
  <main class="canvas">
    <div class="topbar">
      <div class="scope-left">
        <a class="brand-wordmark" href="/" aria-label="STITS Agent">
          <span class="brand-stits">STITS</span><span class="brand-dot" aria-hidden="true"></span><span class="brand-agent">Agent</span>
        </a>
        <span class="scope-sep">/</span>
        <select class="proj-select" id="proj-sel" aria-label="Selecionar projeto" onchange="carregarProjeto(this.value)">{opcoes}</select>
      </div>
      <div class="topbar-right">
        <div class="search-wrap">
          <svg class="search-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
          <input class="search-input" type="search" id="search-input" aria-label="Buscar no contexto do projeto" placeholder="Buscar no contexto..." onkeyup="if(event.key==='Enter')buscarConteudo()">
          <span class="search-kbd" aria-hidden="true">Ctrl+B</span>
        </div>
        <div class="mobile-utils">
          <button type="button" class="btn btn-icon" onclick="toggleTheme()" aria-label="Alternar tema">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>
          </button>
          <button type="button" class="btn btn-icon" onclick="abrirPreferencias()" aria-label="Preferências">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>
          </button>
        </div>
        <span id="hclock" class="clock num" aria-label="Hora local">--:--:--</span>
      </div>
    </div>

    <!-- TITLE ROW + ONE FINDING + PRIMARY ACTION -->
    <div class="title-row">
      <div class="title-main">
        <div class="title-line">
          <h1 id="project-title">{html_lib.escape(projeto_atual)}</h1>
          <button type="button" id="git-pill" class="pill pill-btn" onclick="switchView('commits')" title="Ver histórico Git">Verificando Git</button>
          <button type="button" id="age-pill" class="pill warn pill-btn" style="display:none;" onclick="rodarCrawler()">Contexto desatualizado</button>
        </div>
        <p class="finding" id="finding-line">Carregando contexto e status do repositório...</p>
      </div>
      <div class="title-actions">
        <button type="button" class="btn" onclick="salvarSessao()">Salvar sessão</button>
        <button type="button" class="btn btn-primary" id="btn-craw" onclick="rodarCrawler()" title="Atalho: Ctrl+S">
          <span class="spin" id="spin-craw" aria-hidden="true"></span>
          <span>Sincronizar</span>
        </button>
      </div>
    </div>

    <!-- DIVIDED 4-COLUMN TELEMETRY STRIP -->
    <section class="kpis" aria-label="Resumo da sessão e contexto">
      <div class="kpi">
        <span class="kpi-label">Sessão aberta</span>
        <span class="kpi-value num" id="timer-sessao">00:00:00</span>
        <span class="kpi-meta num" id="session-started">Iniciada agora</span>
      </div>
      <div class="kpi">
        <span class="kpi-label">Tempo codando</span>
        <span class="kpi-value num" id="timer-codigo">00:00:00</span>
        <span class="kpi-meta" id="label-codigo">Aguardando alterações</span>
      </div>
      <div class="kpi">
        <span class="kpi-label">Contexto indexado</span>
        <span class="kpi-value num"><span id="stat-total">0</span><small>caract.</small></span>
        <span class="kpi-meta num" id="stat-breakdown">0 letras · 0 núm. · 0 símb.</span>
        <div class="comp-track" aria-hidden="true">
          <div class="comp-seg-l" id="seg-letras" style="width:0%"></div>
          <div class="comp-seg-n" id="seg-numeros" style="width:0%"></div>
          <div class="comp-seg-e" id="seg-especiais" style="width:0%"></div>
        </div>
      </div>
      <div class="kpi">
        <span class="kpi-label">Alterações Git</span>
        <span class="kpi-value num"><span id="stat-git-count">0</span><small>arquivos</small></span>
        <span class="kpi-meta" id="stat-age">Verificando idade do resumo</span>
      </div>
    </section>

    <!-- MAIN TWO-COLUMN WORKSPACE -->
    <div class="workspace-grid">
      <!-- LEFT PRIMARY PANEL -->
      <section class="panel main-panel" aria-label="Área principal de trabalho">
        <div class="tabs-bar">
          <div class="tabs" role="tablist" aria-label="Visões do projeto">
            <button type="button" class="tab" role="tab" id="tab-chat" aria-selected="true" onclick="switchView('chat')">Assistente</button>
            <button type="button" class="tab" role="tab" id="tab-text" aria-selected="false" onclick="switchView('text')">Resumo</button>
            <button type="button" class="tab" role="tab" id="tab-diag" aria-selected="false" onclick="switchView('diag')">Diagrama</button>
            <button type="button" class="tab" role="tab" id="tab-git" aria-selected="false" onclick="switchView('commits')">Histórico Git</button>
            <button type="button" class="tab" role="tab" id="tab-chart" aria-selected="false" onclick="switchView('chart')">Produtividade</button>
          </div>
          <span class="panel-meta" id="view-label">Contexto Gemini</span>
        </div>

        <div class="view-area">
          <!-- CHAT -->
          <div id="chat-container">
            <div class="chat-msgs" id="chat-msgs">
              <div class="msg ai">
                <div class="msg-role">StitsAgent</div>
                <div>Conectado ao contexto estrutural do projeto selecionado. Pergunte sobre módulos, arquivos ou histórico Git.</div>
              </div>
              <div class="starter-block" id="chat-starters">
                <div class="starter-label">Consultas rápidas sobre este repositório</div>
                <div class="starter-grid">
                  <button type="button" class="starter-btn" onclick="enviarPromptRapido('Explique a arquitetura principal e os diretórios deste projeto.')">
                    <span class="starter-title">Arquitetura geral</span>
                    <span class="starter-sub">Mapa de pastas, módulos e responsabilidades</span>
                  </button>
                  <button type="button" class="starter-btn" onclick="enviarPromptRapido('Quais scripts, ferramentas e TODOs estão registrados no contexto atual?')">
                    <span class="starter-title">Scripts e pendências</span>
                    <span class="starter-sub">Automação disponível e itens em aberto</span>
                  </button>
                  <button type="button" class="starter-btn" onclick="enviarPromptRapido('Resuma o que preciso saber antes de alterar o código deste projeto.')">
                    <span class="starter-title">Guia de entrada</span>
                    <span class="starter-sub">Pontos críticos e fluxo de trabalho</span>
                  </button>
                </div>
                <div class="context-preview" id="context-preview">
                  <div class="context-preview-head">
                    <span>Estrutura indexada no contexto</span>
                    <button type="button" class="text-action" onclick="switchView('text')">Abrir resumo completo</button>
                  </div>
                  <div class="context-preview-rows" id="context-preview-rows">
                    <div class="ctx-row"><span class="ctx-row-name">Carregando estrutura...</span><span class="ctx-row-val">—</span></div>
                  </div>
                </div>
                <div class="context-preview" id="commits-preview">
                  <div class="context-preview-head">
                    <span>Commits recentes</span>
                    <button type="button" class="text-action" onclick="switchView('commits')">Ver histórico Git</button>
                  </div>
                  <div id="commits-preview-rows">
                    <div class="ctx-row"><span class="ctx-row-name">Carregando commits...</span><span class="ctx-row-val">—</span></div>
                  </div>
                </div>
              </div>
            </div>
            <div class="chat-composer">
              <input class="chat-input" type="text" id="chat-input" aria-label="Mensagem para o StitsAgent" placeholder="Pergunte sobre a arquitetura, scripts ou pendências do projeto..." onkeyup="if(event.key==='Enter')enviarChat()">
              <button type="button" class="btn btn-primary" onclick="enviarChat()">Enviar</button>
            </div>
          </div>

          <!-- RESUMO / BUSCA -->
          <div id="text-container">
            <div class="search-banner" id="search-banner">
              <span id="search-banner-txt">Exibindo resultados da busca</span>
              <button type="button" class="text-action" onclick="limparBusca()">Limpar filtro</button>
            </div>
            <pre class="code-view" id="resumo-content">Carregando resumo do projeto...</pre>
          </div>

          <!-- DIAGRAMA -->
          <div id="mermaid-container">
            <div class="diag-controls">
              <button type="button" class="diag-btn" onclick="diagZoom(1.2)" aria-label="Aumentar zoom">+</button>
              <button type="button" class="diag-btn" onclick="diagZoom(0.8)" aria-label="Diminuir zoom">-</button>
              <button type="button" class="diag-btn" onclick="diagReset()">Ajustar</button>
            </div>
            <div id="mermaid-content"></div>
          </div>

          <!-- HISTÓRICO GIT -->
          <div id="commits-container">
            <table class="commits-table">
              <thead>
                <tr>
                  <th>Commit</th>
                  <th>Mensagem</th>
                  <th class="r">Data</th>
                </tr>
              </thead>
              <tbody id="clist">
                <tr><td colspan="3" style="color:var(--muted);">Carregando histórico Git...</td></tr>
              </tbody>
            </table>
          </div>

          <!-- GRÁFICO DE PRODUTIVIDADE -->
          <div id="charts-container">
            <div class="chart-head">
              <span class="panel-meta" id="chart-summary">Últimas 7 datas registradas</span>
              <div class="chart-legend">
                <span class="legend-item"><span class="legend-swatch" style="background:var(--chart-1);"></span>Horas codando</span>
                <span class="legend-item"><span class="legend-swatch" style="background:var(--chart-2);"></span>Sessão total</span>
              </div>
            </div>
            <div class="chart-stage" id="chart-stage"></div>
          </div>
        </div>
      </section>

      <!-- RIGHT RAIL -->
      <aside class="side-column" aria-label="Ferramentas da sessão">
        <!-- POMODORO -->
        <section class="panel" id="pomo-panel" aria-label="Temporizador de foco">
          <div class="panel-head">
            <h2>Modo foco</h2>
            <span class="panel-meta" id="plbl">Pronto</span>
          </div>
          <div class="pomo-readout">
            <span class="pomo-time num" id="ptime">25:00</span>
            <span class="panel-meta num" id="pomo-pct">0%</span>
          </div>
          <div class="pg-track" aria-hidden="true"><div class="pg-fill" id="pfill"></div></div>
          <div class="pomo-actions">
            <button type="button" class="btn" id="pstart" onclick="pomoCtrl('start')">Iniciar</button>
            <button type="button" class="btn" onclick="pomoCtrl('reset')">Reiniciar</button>
          </div>
        </section>

        <!-- GIT WORKING TREE -->
        <section class="panel" aria-label="Status do Git">
          <div class="panel-head">
            <h2>Árvore de trabalho</h2>
            <span class="panel-meta num" id="git-files-meta">0 itens</span>
          </div>
          <div class="path-line" id="proj-path" title="">Carregando caminho...</div>
          <pre class="git-pre" id="git-stat">Verificando status...</pre>
        </section>

        <!-- AGENT STATUS -->
        <section class="panel agent-panel" aria-label="Estado do agente">
          <div class="panel-head">
            <h2>Estado do agente</h2>
            <span class="pill pos">Operacional</span>
          </div>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-k">Monitoramento Git</span>
              <span class="kv-v num">15 s</span>
            </div>
            <div class="kv-row">
              <span class="kv-k">Preferências globais</span>
              <button type="button" class="text-action" onclick="abrirPreferencias()">Editar JSON</button>
            </div>
            <div class="kv-row">
              <span class="kv-k">Atalhos</span>
              <span class="kv-v">Ctrl+B · Ctrl+S · Ctrl+T</span>
            </div>
          </div>
          <div class="agent-foot">
            <button type="button" class="btn" style="width:100%;" onclick="window.location.reload()">Recarregar painel</button>
          </div>
        </section>
      </aside>
    </div>
  </main>
</div>

<div id="toast-container" aria-live="polite"></div>

<!-- MODAL PREFERÊNCIAS -->
<div class="modal-overlay" id="modal-prefs" role="dialog" aria-modal="true" aria-labelledby="modal-prefs-title">
  <div class="modal">
    <div class="modal-head">
      <h2 id="modal-prefs-title">Preferências do agente</h2>
      <button type="button" class="btn btn-icon" onclick="fecharPreferencias()" aria-label="Fechar preferências">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </button>
    </div>
    <p class="panel-meta">Regras aplicadas pelo StitsAgent em todos os projetos. Mantenha um JSON válido.</p>
    <div>
      <label class="field-label" for="prefs-textarea">Configuração (JSON)</label>
      <textarea id="prefs-textarea" spellcheck="false"></textarea>
    </div>
    <div class="modal-actions">
      <button type="button" class="btn" onclick="fecharPreferencias()">Cancelar</button>
      <button type="button" class="btn btn-primary" onclick="salvarPreferencias()">
        <span class="spin" id="spin-prefs" aria-hidden="true"></span>
        <span>Salvar preferências</span>
      </button>
    </div>
  </div>
</div>

<script>
const two = n => (n < 10 ? '0' : '') + n;
function escHtml(s) {{
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}
function fmtInt(n) {{
  return Number(n || 0).toLocaleString('pt-BR');
}}

// ── TOASTS ──────────────────────────────────────────────
function showToast(msg, type='info') {{
  const container = document.getElementById('toast-container');
  const toast = document.createElement('div');
  toast.className = 'toast ' + type;
  toast.textContent = String(msg || '').trim();
  container.appendChild(toast);
  requestAnimationFrame(() => toast.classList.add('show'));
  setTimeout(() => {{
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 200);
  }}, 3200);
}}

// ── PREFERÊNCIAS ────────────────────────────────────────
async function abrirPreferencias() {{
  document.getElementById('modal-prefs').classList.add('open');
  try {{
    const d = await (await fetch('/api/prefs-get')).json();
    document.getElementById('prefs-textarea').value = JSON.stringify(d, null, 2);
  }} catch(e) {{ showToast('Erro ao carregar preferências.', 'error'); }}
}}
function fecharPreferencias() {{
  document.getElementById('modal-prefs').classList.remove('open');
}}
async function salvarPreferencias() {{
  const txt = document.getElementById('prefs-textarea').value;
  try {{
    const p = JSON.parse(txt);
    document.getElementById('spin-prefs').classList.add('on');
    const res = await (await fetch('/api/prefs-save', {{
      method: 'POST', body: JSON.stringify(p), headers: {{'Content-Type': 'application/json'}}
    }})).json();
    showToast(res.message, 'success');
    fecharPreferencias();
  }} catch(e) {{
    showToast('Formato JSON inválido.', 'error');
  }} finally {{
    document.getElementById('spin-prefs').classList.remove('on');
  }}
}}

// ── ESTADO GLOBAL ───────────────────────────────────────
let projetoAtivo = "", rawResumo = "", isDark = true, lastGitCount = 0, lastAgeHours = 0, totalChars = 0;
let panZoomInst = null;
const startSession = Date.now();
let sCodando = 0, codandoAtivo = false;
(function initStartedStamp() {{
  const d = new Date(startSession);
  document.getElementById('session-started').textContent = 'Desde ' + two(d.getHours()) + ':' + two(d.getMinutes());
}})();

// ── RELÓGIO ─────────────────────────────────────────────
function tic() {{
  const n = new Date();
  document.getElementById('hclock').textContent = two(n.getHours()) + ':' + two(n.getMinutes()) + ':' + two(n.getSeconds());
}}
setInterval(tic, 1000); tic();

// ── TEMA ────────────────────────────────────────────────
function updateThemeIcon() {{
  const ico = document.getElementById('theme-ico');
  if (!ico) return;
  ico.innerHTML = isDark
    ? '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>'
    : '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';
}}
function toggleTheme() {{
  isDark = !isDark;
  document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  updateThemeIcon();
  if (document.getElementById('tab-diag').getAttribute('aria-selected') === 'true') gerarDiagrama();
  if (document.getElementById('tab-chart').getAttribute('aria-selected') === 'true') gerarGrafico();
}}

// ── ATALHOS ─────────────────────────────────────────────
document.addEventListener('keydown', e => {{
  if (e.key === 'Escape') fecharPreferencias();
  if (e.ctrlKey && e.key.toLowerCase() === 'b') {{ e.preventDefault(); document.getElementById('search-input').focus(); }}
  if (e.ctrlKey && e.key.toLowerCase() === 's') {{ e.preventDefault(); rodarCrawler(); }}
  if (e.ctrlKey && e.key.toLowerCase() === 't') {{ e.preventDefault(); toggleTheme(); }}
}});

// ── TIMERS ──────────────────────────────────────────────
function fmtT(s) {{
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return two(h) + ':' + two(m) + ':' + two(sec);
}}
setInterval(() => {{
  const elapsed = Math.floor((Date.now() - startSession) / 1000);
  document.getElementById('timer-sessao').textContent = fmtT(elapsed);
}}, 1000);
setInterval(() => {{
  if (codandoAtivo) {{
    sCodando++;
    document.getElementById('timer-codigo').textContent = fmtT(sCodando);
  }}
}}, 1000);

// ── POMODORO ────────────────────────────────────────────
let pomoState = 'idle', pomoRem = 25 * 60, pomoTot = 25 * 60, pomoIV = null;
function pomoCtrl(a) {{
  const panel = document.getElementById('pomo-panel');
  const tEl = document.getElementById('ptime');
  if (a === 'start') {{
    if (pomoState === 'idle' || pomoState === 'pause') {{
      pomoState = 'focus';
      if (pomoRem === 0) pomoRem = 25 * 60;
      pomoTot = 25 * 60;
      document.getElementById('pstart').textContent = 'Pausar';
      document.getElementById('plbl').textContent = 'Em foco';
      tEl.className = 'pomo-time num active';
      panel.classList.add('focus-active');
      pomoIV = setInterval(pomoTick, 1000);
    }} else if (pomoState === 'focus') {{
      pomoState = 'pause';
      clearInterval(pomoIV);
      document.getElementById('pstart').textContent = 'Retomar';
      document.getElementById('plbl').textContent = 'Pausado';
      panel.classList.remove('focus-active');
    }}
  }} else {{
    clearInterval(pomoIV);
    pomoState = 'idle'; pomoRem = 25 * 60; pomoTot = 25 * 60;
    tEl.textContent = '25:00';
    tEl.className = 'pomo-time num';
    document.getElementById('plbl').textContent = 'Pronto';
    document.getElementById('pomo-pct').textContent = '0%';
    document.getElementById('pfill').style.width = '0%';
    document.getElementById('pstart').textContent = 'Iniciar';
    panel.classList.remove('focus-active');
  }}
}}
function pomoTick() {{
  pomoRem--;
  const panel = document.getElementById('pomo-panel');
  const tEl = document.getElementById('ptime');
  if (pomoRem <= 0) {{
    clearInterval(pomoIV);
    pomoState = 'idle'; pomoRem = 25 * 60;
    tEl.textContent = '00:00';
    tEl.className = 'pomo-time num done';
    document.getElementById('plbl').textContent = 'Concluído · pausa 5 min';
    document.getElementById('pomo-pct').textContent = '100%';
    document.getElementById('pfill').style.width = '100%';
    document.getElementById('pstart').textContent = 'Novo ciclo';
    panel.classList.remove('focus-active');
    showToast('Ciclo Pomodoro concluído.', 'success');
    return;
  }}
  const m = Math.floor(pomoRem / 60), s = pomoRem % 60;
  const pct = Math.round(((pomoTot - pomoRem) / pomoTot) * 100);
  tEl.textContent = two(m) + ':' + two(s);
  document.getElementById('pomo-pct').textContent = pct + '%';
  document.getElementById('pfill').style.width = pct + '%';
}}

// ── FINDING LINE (RECONCILED FROM LIVE STATE) ───────────
function atualizarFinding() {{
  const gitTxt = lastGitCount > 0
    ? lastGitCount + (lastGitCount === 1 ? ' arquivo modificado' : ' arquivos modificados')
    : 'Repositório limpo';
  let ageTxt = 'Resumo atualizado recentemente';
  if (lastAgeHours >= 24) ageTxt = 'Resumo com ' + Math.floor(lastAgeHours / 24) + ' d sem sincronizar';
  else if (lastAgeHours >= 2) ageTxt = 'Resumo desatualizado há ' + Math.round(lastAgeHours) + ' h';
  else if (lastAgeHours >= 0.1) ageTxt = 'Sincronizado há ' + Math.max(1, Math.round(lastAgeHours * 60)) + ' min';
  document.getElementById('finding-line').textContent =
    gitTxt + ' · ' + ageTxt + ' · ' + fmtInt(totalChars) + ' caracteres no contexto';
}}

// ── CARREGAR PROJETO ────────────────────────────────────
async function carregarProjeto(nome) {{
  projetoAtivo = nome;
  document.getElementById('project-title').textContent = nome;
  document.getElementById('search-banner').classList.remove('on');
  const q = encodeURIComponent(nome);
  try {{
    const d = await (await fetch('/api/projeto?nome=' + q)).json();
    rawResumo = d.resumo || '';
    document.getElementById('resumo-content').textContent = rawResumo;
    const pEl = document.getElementById('proj-path');
    pEl.textContent = d.caminho || '';
    pEl.title = d.caminho || '';
    calcularStats(rawResumo);
  }} catch(e) {{
    document.getElementById('resumo-content').textContent = 'Não foi possível carregar RESUMO_PROJETO.md.';
  }}
  try {{
    const g = await (await fetch('/api/status?projeto=' + q)).json();
    document.getElementById('git-stat').textContent = g.git || 'Git não detectado.';
    atualizarBadgeGit(g.git);
  }} catch(e) {{}}
  await verificarIdade();
  atualizarFinding();
  carregarCommitsPreview();
  if (document.getElementById('tab-diag').getAttribute('aria-selected') === 'true') gerarDiagrama();
  if (document.getElementById('tab-git').getAttribute('aria-selected') === 'true') carregarCommits();
  if (document.getElementById('tab-chart').getAttribute('aria-selected') === 'true') gerarGrafico();
}}

function atualizarBadgeGit(txt) {{
  const raw = (txt || '').trim();
  const isNoGit = raw === 'Git não detectado.' || !raw;
  const isClean = raw === 'Repositório limpo.';
  const linhas = (isNoGit || isClean) ? [] : raw.split('\\n').filter(Boolean);
  lastGitCount = linhas.length;
  codandoAtivo = lastGitCount > 0;

  const pill = document.getElementById('git-pill');
  if (isNoGit) {{
    pill.className = 'pill pill-btn';
    pill.textContent = 'Sem Git';
  }} else if (lastGitCount > 0) {{
    pill.className = 'pill warn pill-btn';
    pill.textContent = lastGitCount + (lastGitCount === 1 ? ' alteração' : ' alterações');
  }} else {{
    pill.className = 'pill pos pill-btn';
    pill.textContent = 'Repositório limpo';
  }}

  document.getElementById('stat-git-count').textContent = fmtInt(lastGitCount);
  document.getElementById('git-files-meta').textContent = lastGitCount + (lastGitCount === 1 ? ' item' : ' itens');
  const lblCod = document.getElementById('label-codigo');
  lblCod.textContent = codandoAtivo ? 'Em atividade' : 'Pausado';
  lblCod.className = 'kpi-meta' + (codandoAtivo ? ' pos' : '');
  atualizarFinding();
}}

async function verificarIdade() {{
  try {{
    const d = await (await fetch('/api/resumo-age?nome=' + encodeURIComponent(projetoAtivo))).json();
    lastAgeHours = Number(d.horas || 0);
    const stale = lastAgeHours >= 2;
    const agePill = document.getElementById('age-pill');
    agePill.style.display = stale ? 'inline-flex' : 'none';
    agePill.textContent = 'Desatualizado há ' + Math.round(lastAgeHours) + ' h';
    const statAge = document.getElementById('stat-age');
    statAge.textContent = stale
      ? 'Atualizar (' + Math.round(lastAgeHours) + ' h)'
      : 'Contexto em dia';
    statAge.className = 'kpi-meta' + (stale ? ' warn' : '');
  }} catch(e) {{}}
}}

// ── ESTATÍSTICAS DO CONTEXTO (SEM ANIMAÇÃO FAKE) ────────
function calcularStats(txt) {{
  let l = 0, n = 0, e = 0;
  for (const c of (txt || '')) {{
    if (/[a-zA-Z\u00C0-\u00FA]/.test(c)) l++;
    else if (/[0-9]/.test(c)) n++;
    else if (c.trim() !== '') e++;
  }}
  totalChars = l + n + e;
  document.getElementById('stat-total').textContent = fmtInt(totalChars);
  document.getElementById('stat-breakdown').textContent =
    fmtInt(l) + ' L · ' + fmtInt(n) + ' N · ' + fmtInt(e) + ' S';
  const den = totalChars || 1;
  document.getElementById('seg-letras').style.width = ((l / den) * 100).toFixed(1) + '%';
  document.getElementById('seg-numeros').style.width = ((n / den) * 100).toFixed(1) + '%';
  document.getElementById('seg-especiais').style.width = ((e / den) * 100).toFixed(1) + '%';
  renderContextPreview(txt);
}}

function renderContextPreview(txt) {{
  const box = document.getElementById('context-preview-rows');
  if (!box) return;
  const lines = (txt || '').split('\\n');
  const folders = [];
  let rootFiles = 0;
  let curFolder = null;
  for (const line of lines) {{
    const cl = line.replace(/\\r/g, '');
    const m = cl.match(/^(\\s*)- (.+)$/);
    if (!m) continue;
    const lvl = Math.floor(m[1].length / 4);
    const name = m[2].trim();
    if (lvl === 1 && name.endsWith('/')) {{
      curFolder = {{ name: name, files: 0 }};
      folders.push(curFolder);
    }} else if (lvl === 1 && !name.endsWith('/')) {{
      rootFiles++;
    }} else if (lvl >= 2 && !name.endsWith('/') && curFolder) {{
      curFolder.files++;
    }}
  }}
  const items = [];
  if (rootFiles > 0) items.push({{ name: './ (raiz)', val: rootFiles + (rootFiles === 1 ? ' arquivo' : ' arquivos') }});
  folders
    .filter(f => !f.name.startsWith('__') && !f.name.startsWith('.'))
    .slice(0, 3)
    .forEach(f => items.push({{ name: f.name, val: f.files + (f.files === 1 ? ' arquivo' : ' arquivos') }}));
  if (!items.length) {{
    box.innerHTML = '<div class="ctx-row"><span class="ctx-row-name">Execute Sincronizar para mapear diretórios</span><span class="ctx-row-val">—</span></div>';
    return;
  }}
  box.innerHTML = items.map(it =>
    '<div class="ctx-row"><span class="ctx-row-name">' + escHtml(it.name) + '</span><span class="ctx-row-val num">' + escHtml(it.val) + '</span></div>'
  ).join('');
}}

async function carregarCommitsPreview() {{
  const box = document.getElementById('commits-preview-rows');
  if (!box) return;
  try {{
    const d = await (await fetch('/api/git-log?nome=' + encodeURIComponent(projetoAtivo) + '&limit=3')).json();
    if (!d.commits || !d.commits.length) {{
      box.innerHTML = '<div class="ctx-row"><span class="ctx-row-name">Sem histórico Git neste projeto</span><span class="ctx-row-val">—</span></div>';
      return;
    }}
    box.innerHTML = d.commits.map(c =>
      '<div class="ctx-row"><span class="ctx-row-name"><code class="commit-sha">' + escHtml(c.hash) + '</code> &nbsp;' + escHtml(c.msg) + '</span><span class="ctx-row-val num">' + escHtml(c.date) + '</span></div>'
    ).join('');
  }} catch(e) {{
    box.innerHTML = '<div class="ctx-row"><span class="ctx-row-name">Git indisponível</span><span class="ctx-row-val">—</span></div>';
  }}
}}

function enviarPromptRapido(texto) {{
  const inp = document.getElementById('chat-input');
  if (!inp) return;
  inp.value = texto;
  enviarChat();
}}

// ── TROCAR VISÃO ────────────────────────────────────────
const VIEW_META = {{
  chat: {{ tab: 'tab-chat', nav: 'nav-chat', box: 'chat-container', display: 'flex', label: 'Contexto Gemini' }},
  text: {{ tab: 'tab-text', nav: 'nav-text', box: 'text-container', display: 'flex', label: 'RESUMO_PROJETO.md' }},
  diag: {{ tab: 'tab-diag', nav: 'nav-diag', box: 'mermaid-container', display: 'block', label: 'Mapa de diretórios' }},
  commits: {{ tab: 'tab-git', nav: 'nav-git', box: 'commits-container', display: 'block', label: 'Últimos 15 commits' }},
  chart: {{ tab: 'tab-chart', nav: 'nav-chart', box: 'charts-container', display: 'flex', label: 'Sessões registradas' }}
}};

function switchView(v) {{
  const cfg = VIEW_META[v];
  if (!cfg) return;
  document.querySelectorAll('.tab').forEach(t => t.setAttribute('aria-selected', 'false'));
  document.querySelectorAll('.rail-btn[id^="nav-"]').forEach(b => b.removeAttribute('aria-current'));
  Object.values(VIEW_META).forEach(m => {{ document.getElementById(m.box).style.display = 'none'; }});

  document.getElementById(cfg.tab).setAttribute('aria-selected', 'true');
  document.getElementById(cfg.nav).setAttribute('aria-current', 'page');
  document.getElementById(cfg.box).style.display = cfg.display;
  document.getElementById('view-label').textContent = cfg.label;

  if (v === 'diag') gerarDiagrama();
  if (v === 'commits') carregarCommits();
  if (v === 'chart') gerarGrafico();
}}

// ── CHAT ────────────────────────────────────────────────
async function enviarChat() {{
  const inp = document.getElementById('chat-input');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';

  const msgs = document.getElementById('chat-msgs');
  const starters = document.getElementById('chat-starters');
  if (starters) starters.remove();
  msgs.innerHTML += '<div class="msg user"><div class="msg-role">Você</div><div>' + escHtml(txt) + '</div></div>';
  msgs.innerHTML += '<div class="msg ai" id="ai-typing"><div class="msg-role">StitsAgent</div><div>Processando contexto...</div></div>';
  msgs.scrollTop = msgs.scrollHeight;

  try {{
    const res = await (await fetch('/api/chat?nome=' + encodeURIComponent(projetoAtivo), {{
      method: 'POST', body: JSON.stringify({{ mensagem: txt }}), headers: {{ 'Content-Type': 'application/json' }}
    }})).json();
    const typing = document.getElementById('ai-typing');
    if (typing) typing.remove();
    const r = escHtml(res.resposta).replace(/\\n/g, '<br>');
    msgs.innerHTML += '<div class="msg ai"><div class="msg-role">StitsAgent</div><div>' + r + '</div></div>';
  }} catch(e) {{
    const typing = document.getElementById('ai-typing');
    if (typing) typing.remove();
    msgs.innerHTML += '<div class="msg ai err"><div class="msg-role">StitsAgent</div><div>Não foi possível conectar ao motor Gemini.</div></div>';
  }}
  msgs.scrollTop = msgs.scrollHeight;
}}

// ── HISTÓRICO GIT ───────────────────────────────────────
async function carregarCommits() {{
  const tbody = document.getElementById('clist');
  tbody.innerHTML = '<tr><td colspan="3" style="color:var(--muted);">Carregando commits...</td></tr>';
  try {{
    const d = await (await fetch('/api/git-log?nome=' + encodeURIComponent(projetoAtivo) + '&limit=15')).json();
    if (!d.commits || !d.commits.length) {{
      tbody.innerHTML = '<tr><td colspan="3" style="color:var(--muted);">Nenhum commit encontrado neste diretório.</td></tr>';
      return;
    }}
    tbody.innerHTML = d.commits.map(c =>
      '<tr><td><code class="commit-sha">' + escHtml(c.hash) + '</code></td>' +
      '<td>' + escHtml(c.msg) + '</td>' +
      '<td class="r num">' + escHtml(c.date) + '</td></tr>'
    ).join('');
  }} catch(e) {{
    tbody.innerHTML = '<tr><td colspan="3" style="color:var(--muted);">Git indisponível neste projeto.</td></tr>';
  }}
}}

// ── DIAGRAMA MERMAID (NEUTRO + 1 ACENTO, SEM EMOJI) ─────
function diagZoom(factor) {{ if (panZoomInst) panZoomInst.zoomBy(factor); }}
function diagReset() {{ if (panZoomInst) {{ panZoomInst.fit(); panZoomInst.center(); }} }}

async function gerarDiagrama() {{
  const c = document.getElementById('mermaid-content');
  c.innerHTML = '<p class="panel-meta">Montando diagrama...</p>';
  panZoomInst = null;
  try {{
    const lines = rawResumo.split('\\n');
    const folders = [{{ id: 'Root', name: projetoAtivo, parentId: null, fc: 0 }}];
    const lf = {{ 0: 0 }};
    const MAX = 3;
    for (const line of lines) {{
      const cl = line.replace(/\\r/g, '');
      const m = cl.match(/^(\\s*)- (.+)$/);
      if (!m) continue;
      const lvl = Math.floor(m[1].length / 4) + 1;
      const name = m[2].trim();
      if (lvl > MAX) continue;
      const pi = lf[lvl - 1] !== undefined ? lf[lvl - 1] : 0;
      if (name.endsWith('/')) {{
        const id = 'F' + folders.length + name.replace(/[^a-zA-Z0-9]/g, '');
        folders.push({{ id, name, parentId: folders[pi].id, fc: 0 }});
        lf[lvl] = folders.length - 1;
      }} else {{
        folders[pi].fc += 1;
      }}
    }}
    const cs = getComputedStyle(document.documentElement);
    const surf = cs.getPropertyValue('--surface').trim();
    const txt = cs.getPropertyValue('--text').trim();
    const ctrl = cs.getPropertyValue('--control').trim();
    const acc = cs.getPropertyValue('--accent').trim();

    mermaid.initialize({{
      startOnLoad: false,
      theme: 'base',
      themeVariables: {{
        primaryColor: surf,
        primaryTextColor: txt,
        primaryBorderColor: ctrl,
        lineColor: acc,
        fontFamily: 'Public Sans, system-ui, sans-serif',
        fontSize: '13px'
      }}
    }});

    let g = 'graph LR\\n';
    for (const f of folders) {{
      const lbl = f.name.replace(/"/g, "'") + (f.fc > 0 ? ' (' + f.fc + ')' : '');
      g += '    ' + f.id + '["' + lbl + '"]\\n';
    }}
    for (const f of folders) {{
      if (f.parentId) g += '    ' + f.parentId + ' --> ' + f.id + '\\n';
    }}
    const {{ svg }} = await mermaid.render('mg' + Date.now(), g);
    c.innerHTML = svg;
    const svgEl = c.querySelector('svg');
    if (svgEl) {{
      svgEl.style.width = '100%';
      svgEl.style.height = '480px';
      svgEl.style.maxWidth = 'none';
      if (window.svgPanZoom) {{
        panZoomInst = window.svgPanZoom(svgEl, {{
          zoomEnabled: true,
          controlIconsEnabled: false,
          fit: true,
          center: true,
          minZoom: 0.2
        }});
      }}
    }}
  }} catch(err) {{
    c.innerHTML = '<div style="text-align:center;padding:28px;"><p>Diagrama indisponível para este projeto.</p><p class="panel-meta" style="margin-top:6px;">Consulte a aba Resumo ou Histórico Git.</p></div>';
  }}
}}

// ── GRÁFICO SVG LIMPO (1 HUE + NEUTRO, ZERO RAINBOW) ────
async function gerarGrafico() {{
  const stage = document.getElementById('chart-stage');
  const summary = document.getElementById('chart-summary');
  try {{
    const d = await (await fetch('/api/logs-stats?nome=' + encodeURIComponent(projetoAtivo))).json();
    const dates = d.dates || [];
    if (!dates.length) {{
      summary.textContent = '0 sessões registradas';
      stage.innerHTML = '<div class="chart-empty">Nenhuma sessão salva neste projeto. Clique em Salvar sessão para registrar o histórico diário.</div>';
      return;
    }}
    const sesH = (d.sessao || []).map(v => +(v / 3600).toFixed(2));
    const codH = (d.codigo || []).map(v => +(v / 3600).toFixed(2));
    const totalCod = codH.reduce((a, b) => a + b, 0);
    summary.textContent = dates.length + (dates.length === 1 ? ' dia registrado · ' : ' dias registrados · ') + totalCod.toFixed(1) + ' h codando';

    const maxVal = Math.max(1, ...sesH, ...codH);
    const step = maxVal <= 2 ? 0.5 : maxVal <= 4 ? 1 : Math.ceil(maxVal / 4);
    const topTick = Math.ceil(maxVal / step) * step;
    const ticks = [];
    for (let v = 0; v <= topTick + 0.001; v += step) ticks.push(+v.toFixed(1));

    const W = 720, H = 260, padL = 42, padR = 16, padT = 16, padB = 30;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const cs = getComputedStyle(document.documentElement);
    const gridCol = cs.getPropertyValue('--border').trim();
    const mutedCol = cs.getPropertyValue('--muted').trim();
    const c1 = cs.getPropertyValue('--chart-1').trim();
    const c2 = cs.getPropertyValue('--chart-2').trim();

    let out = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="260" role="img" aria-label="Horas de sessão e tempo codando por dia">';
    ticks.forEach(t => {{
      const y = padT + plotH - (t / topTick) * plotH;
      out += '<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + gridCol + '" stroke-width="1"/>';
      out += '<text x="' + (padL - 8) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" fill="' + mutedCol + '" font-size="11">' + t + 'h</text>';
    }});

    const slotW = plotW / dates.length;
    const barW = Math.min(24, Math.max(8, (slotW - 14) / 2));
    dates.forEach((dt, i) => {{
      const cx = padL + i * slotW + slotW / 2;
      const hSes = (sesH[i] / topTick) * plotH;
      const hCod = (codH[i] / topTick) * plotH;
      const ySes = padT + plotH - hSes;
      const yCod = padT + plotH - hCod;
      out += '<rect x="' + (cx - barW - 2).toFixed(1) + '" y="' + ySes.toFixed(1) + '" width="' + barW.toFixed(1) + '" height="' + hSes.toFixed(1) + '" fill="' + c2 + '"><title>' + dt + ' · Sessão: ' + sesH[i] + ' h</title></rect>';
      out += '<rect x="' + (cx + 2).toFixed(1) + '" y="' + yCod.toFixed(1) + '" width="' + barW.toFixed(1) + '" height="' + hCod.toFixed(1) + '" fill="' + c1 + '"><title>' + dt + ' · Codando: ' + codH[i] + ' h</title></rect>';
      const shortDt = dt.slice(5);
      out += '<text x="' + cx.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" fill="' + mutedCol + '" font-size="11">' + escHtml(shortDt) + '</text>';
    }});
    out += '</svg>';
    stage.innerHTML = out;
  }} catch(e) {{
    stage.innerHTML = '<div class="chart-empty">Não foi possível carregar os registros de sessão.</div>';
  }}
}}

// ── SINCRONIZAR / BUSCAR / SALVAR ───────────────────────
async function rodarCrawler() {{
  const btn = document.getElementById('btn-craw');
  const sp = document.getElementById('spin-craw');
  btn.disabled = true; sp.classList.add('on');
  try {{
    const d = await (await fetch('/api/run-crawler?nome=' + encodeURIComponent(projetoAtivo))).json();
    showToast(d.message, 'success');
    await carregarProjeto(projetoAtivo);
  }} catch(e) {{
    showToast('Erro ao sincronizar projeto.', 'error');
  }} finally {{
    btn.disabled = false; sp.classList.remove('on');
  }}
}}

async function buscarConteudo() {{
  const t = document.getElementById('search-input').value.trim();
  if (!t) {{ limparBusca(); return; }}
  try {{
    const d = await (await fetch('/api/search?projeto=' + encodeURIComponent(projetoAtivo) + '&q=' + encodeURIComponent(t))).json();
    if (d.resultados) {{
      document.getElementById('resumo-content').textContent = d.resultados;
      document.getElementById('search-banner-txt').textContent = 'Filtro ativo: "' + t + '"';
      document.getElementById('search-banner').classList.add('on');
      switchView('text');
    }} else {{
      showToast('Nenhum resultado encontrado.', 'error');
    }}
  }} catch(e) {{
    showToast('Erro ao buscar no contexto.', 'error');
  }}
}}

function limparBusca() {{
  document.getElementById('search-input').value = '';
  document.getElementById('search-banner').classList.remove('on');
  document.getElementById('resumo-content').textContent = rawResumo;
}}

async function salvarSessao() {{
  const el = Math.floor((Date.now() - startSession) / 1000);
  try {{
    const d = await (await fetch('/api/save-session?nome=' + encodeURIComponent(projetoAtivo) + '&sessao=' + el + '&codigo=' + sCodando)).json();
    showToast(d.message, 'success');
    if (document.getElementById('tab-chart').getAttribute('aria-selected') === 'true') gerarGrafico();
  }} catch(e) {{
    showToast('Erro ao salvar sessão.', 'error');
  }}
}}

// ── POLLING GIT 15s ─────────────────────────────────────
setInterval(async () => {{
  if (!projetoAtivo) return;
  try {{
    const g = await (await fetch('/api/status?projeto=' + encodeURIComponent(projetoAtivo))).json();
    document.getElementById('git-stat').textContent = g.git || 'Git não detectado.';
    atualizarBadgeGit(g.git);
  }} catch(e) {{}}
}}, 15000);

window.onload = () => {{
  const sel = document.getElementById('proj-sel');
  if (sel && sel.value) carregarProjeto(sel.value);
}};
</script>
</body></html>"""
        self.wfile.write(page_html.encode("utf-8"))

    def serve_projeto_data(self, nome: str | None) -> None:
        caminho = resolve_project_path(nome)
        resumo = f"Nenhum {RESUMO_FILE_NAME} encontrado. Clique em 'Sincronizar' ou rode 'stits-crawler'."
        try:
            p = caminho / RESUMO_FILE_NAME
            if p.exists():
                resumo = p.read_text(encoding="utf-8")
        except Exception as e:
            resumo = f"Erro: {e}"
        self._send_json({"resumo": resumo, "caminho": str(caminho)})

    def serve_api_status(self, nome: str | None) -> None:
        caminho = resolve_project_path(nome)
        git = "Git não detectado."
        try:
            r = subprocess.check_output(
                ["git", "-C", str(caminho), "status", "--short"],
                stderr=subprocess.STDOUT,
            ).decode("utf-8", errors="replace")
            git = r if r.strip() else "Repositório limpo."
        except Exception:
            pass
        self._send_json({"git": git})

    def handle_run_crawler(self, nome: str | None) -> None:
        caminho = resolve_project_path(nome)
        try:
            subprocess.check_call([sys.executable, "-m", "stits_agent.crawler", str(caminho)])
            msg = "Sincronização concluída."
        except Exception as e:
            msg = f"Erro ao sincronizar: {e}"
        self._send_json({"message": msg})

    def handle_search(self, nome: str | None, termo: str) -> None:
        caminho = resolve_project_path(nome)
        resultados: list[str] = []
        try:
            p = caminho / RESUMO_FILE_NAME
            if p.exists():
                linhas = p.read_text(encoding="utf-8").splitlines()
                resultados = [l.strip() for l in linhas if termo.lower() in l.lower()]
        except Exception:
            pass
        msg = (
            f"--- Resultados para '{termo}' ---\n\n" + "\n".join(resultados)
            if resultados
            else f"Nenhum resultado para '{termo}'."
        )
        self._send_json({"resultados": msg})

    def handle_git_log(self, nome: str | None, limit: int = 15) -> None:
        caminho = resolve_project_path(nome)
        commits: list[dict[str, str]] = []
        try:
            raw = subprocess.check_output(
                ["git", "-C", str(caminho), "log", f"-n{limit}", "--pretty=format:%h|%s|%ad", "--date=short"],
                stderr=subprocess.STDOUT,
            ).decode("utf-8", errors="replace")
            for linha in raw.strip().splitlines():
                if "|" in linha:
                    partes = linha.split("|", 2)
                    commits.append(
                        {"hash": partes[0], "msg": partes[1], "date": partes[2] if len(partes) > 2 else ""}
                    )
        except Exception:
            pass
        self._send_json({"commits": commits})

    def handle_resumo_age(self, nome: str | None) -> None:
        caminho = resolve_project_path(nome)
        horas = 0.0
        try:
            p = caminho / RESUMO_FILE_NAME
            if p.exists():
                horas = (datetime.now().timestamp() - p.stat().st_mtime) / 3600
        except Exception:
            pass
        self._send_json({"horas": round(horas, 2)})

    def handle_save_session(self, nome: str | None, sessao_seg: str, codigo_seg: str) -> None:
        caminho = resolve_project_path(nome)
        logs_dir = caminho / LOGS_DIR_NAME
        logs_dir.mkdir(parents=True, exist_ok=True)
        hoje = datetime.now().strftime("%Y-%m-%d")
        log_path = logs_dir / f"sessao_{hoje}.json"
        try:
            s_int = int(sessao_seg)
            c_int = int(codigo_seg)
            registro = {
                "data": hoje,
                "hora": datetime.now().strftime("%H:%M:%S"),
                "projeto": nome or caminho.name,
                "sessao_seg": s_int,
                "codigo_seg": c_int,
                "sessao_fmt": self._fmts(s_int),
                "codigo_fmt": self._fmts(c_int),
            }
            historico: list[dict[str, object]] = []
            if log_path.exists():
                historico = json.loads(log_path.read_text(encoding="utf-8"))
            historico.append(registro)
            log_path.write_text(json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8")
            msg = f"Sessão salva ({registro['sessao_fmt']} total · {registro['codigo_fmt']} codando)."
        except Exception as e:
            msg = f"Erro ao salvar: {e}"
        self._send_json({"message": msg})

    @staticmethod
    def _fmts(s: int) -> str:
        return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"

    def handle_prefs_get(self) -> None:
        prefs_path = get_preferences_path()
        data: dict[str, object] = {"idioma_explicacoes": "Português do Brasil"}
        if prefs_path.exists():
            try:
                data = json.loads(prefs_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        self._send_json(data)

    def handle_prefs_save(self, post_data: bytes) -> None:
        prefs_path = get_preferences_path()
        try:
            data = json.loads(post_data.decode("utf-8"))
            prefs_path.parent.mkdir(parents=True, exist_ok=True)
            prefs_path.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
            msg = f"Preferências atualizadas."
        except Exception as e:
            msg = f"Erro ao salvar: {e}"
        self._send_json({"message": msg})

    def handle_logs_stats(self, nome: str | None) -> None:
        caminho = resolve_project_path(nome)
        logs_dir = caminho / LOGS_DIR_NAME
        stats: dict[str, list[object]] = {"dates": [], "sessao": [], "codigo": []}
        if logs_dir.exists():
            arquivos = sorted(
                f for f in os.listdir(logs_dir) if f.startswith("sessao_") and f.endswith(".json")
            )
            for arq in arquivos[-7:]:
                data_str = arq.replace("sessao_", "").replace(".json", "")
                try:
                    dados = json.loads((logs_dir / arq).read_text(encoding="utf-8"))
                    stats["dates"].append(data_str)
                    stats["sessao"].append(sum(int(d.get("sessao_seg", 0)) for d in dados))
                    stats["codigo"].append(sum(int(d.get("codigo_seg", 0)) for d in dados))
                except Exception:
                    pass
        self._send_json(stats)

    def handle_chat(self, nome: str | None, post_data: bytes) -> None:
        try:
            data = json.loads(post_data.decode("utf-8"))
            pergunta = data.get("mensagem", "")
            caminho = resolve_project_path(nome)
            resumo = ""
            p = caminho / RESUMO_FILE_NAME
            if p.exists():
                resumo = p.read_text(encoding="utf-8")

            if not genai_client:
                msg = (
                    "Chave do Gemini não configurada. Defina GEMINI_API_KEY no arquivo .env "
                    "e certifique-se de ter o pacote google-genai instalado."
                )
            else:
                projetos_globais = discover_projects()
                nomes_projetos = [str(proj["nome"]) for proj in projetos_globais]
                lista_projetos = ", ".join(nomes_projetos) if nomes_projetos else caminho.name

                prompt = (
                    "Você é o StitsAgent, um assistente de engenharia de software conectado localmente ao workspace.\n"
                    f"Projetos detectados no workspace ({len(nomes_projetos)}): {lista_projetos}.\n"
                    f"Projeto selecionado no momento: '{nome or caminho.name}'.\n\n"
                    f"--- INÍCIO DO CONTEXTO DE '{nome or caminho.name}' ---\n"
                    f"{resumo[:15000]}\n"
                    "--- FIM DO CONTEXTO ---\n\n"
                    f"Pergunta do usuário: {pergunta}"
                )

                try:
                    response = genai_client.models.generate_content(
                        model=get_gemini_model(),
                        contents=prompt,
                    )
                except Exception:
                    response = genai_client.models.generate_content(
                        model=get_gemini_fallback_model(),
                        contents=prompt,
                    )
                msg = response.text or "(Sem resposta do modelo)"
        except Exception as e:
            traceback.print_exc()
            msg = f"Erro interno no chat: {e}"

        self._send_json({"resposta": msg})


def main() -> None:
    parser = argparse.ArgumentParser(description="StitsAgent Local Web Dashboard")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=get_dashboard_port(), help="HTTP port (default: 8080)")
    args = parser.parse_args()

    httpd = ReusableTCPServer((args.host, args.port), DashboardHandler)
    print(f"StitsAgent Dashboard rodando em http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
