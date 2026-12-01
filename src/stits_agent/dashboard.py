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
<html lang="pt-br" data-theme="dark">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>StitsAgent | Dashboard</title>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet">
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';
mermaid.initialize({{startOnLoad:false,theme:'dark'}});
window.mermaid=mermaid;
</script>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script src="https://cdn.jsdelivr.net/npm/svg-pan-zoom@3.6.1/dist/svg-pan-zoom.min.js"></script>
<style>
:root{{--p:#6366f1;--ph:#4f46e5;--card:rgba(17,24,39,.75);--bg3:rgba(0,0,0,.3);--border:rgba(255,255,255,.07);--text:#f3f4f6;--dim:#6b7280;--acc:#818cf8;--ok:#10b981;--warn:#f59e0b;--err:#f87171;}}
[data-theme=light]{{--card:rgba(255,255,255,.9);--bg3:rgba(0,0,0,.04);--border:rgba(0,0,0,.08);--text:#0f172a;--dim:#64748b;}}
*{{box-sizing:border-box;margin:0;padding:0;}}
body{{font-family:'Outfit',sans-serif;background:var(--bg1,#030712);color:var(--text);min-height:100vh;padding:18px;transition:background .3s,color .3s;}}
[data-theme=dark] body{{background:radial-gradient(circle at 0% 0%,#1e1b4b,#030712 50%),radial-gradient(circle at 100% 100%,#312e81,#030712 50%);}}
[data-theme=light] body{{background:#e2e8f0;}}
.container{{max-width:1500px;margin:0 auto;}}

header{{position:sticky;top:12px;z-index:1000;display:flex;align-items:center;gap:12px;flex-wrap:wrap;justify-content:space-between;margin-bottom:18px;backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);background:rgba(17,24,39,.82);padding:14px 24px;border-radius:20px;border:1px solid var(--border);box-shadow:0 8px 32px rgba(0,0,0,.35);transition:all .3s cubic-bezier(0.4, 0, 0.2, 1);}}
header.scrolled{{background:rgba(15,23,42,.94);border-color:rgba(99,102,241,.4);box-shadow:0 12px 36px rgba(0,0,0,.65),0 0 20px rgba(99,102,241,.18);padding:11px 24px;}}
[data-theme=light] header{{background:rgba(255,255,255,.88);}}
[data-theme=light] header.scrolled{{background:rgba(255,255,255,.96);border-color:rgba(99,102,241,.3);box-shadow:0 12px 30px rgba(0,0,0,.15);}}
.logo{{display:flex;align-items:center;gap:10px;flex-shrink:0;}}
.logo h1{{font-size:1.4rem;background:linear-gradient(to right,#818cf8,#c084fc);-webkit-background-clip:text;-webkit-text-fill-color:transparent;font-weight:700;}}
.badge{{background:var(--p);padding:3px 9px;border-radius:8px;font-size:.7rem;font-weight:700;color:#fff;}}
.hclock{{font-family:'JetBrains Mono';font-size:1rem;color:var(--acc);letter-spacing:2px;flex-shrink:0;}}
.hcontrols{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;}}
.gbadge,.abadge{{display:none;align-items:center;gap:6px;padding:5px 11px;border-radius:10px;font-size:.78rem;font-weight:600;}}
.gbadge{{background:rgba(245,158,11,.15);border:1px solid var(--warn);color:var(--warn);}}
.abadge{{background:rgba(248,113,113,.15);border:1px solid var(--err);color:var(--err);cursor:pointer;animation:blink 2s infinite;}}
.gbadge.on,.abadge.on{{display:flex;}}
@keyframes blink{{0%,100%{{opacity:1}}50%{{opacity:.55}}}}

select,input{{background:var(--bg3);color:var(--text);border:1px solid var(--border);padding:8px 13px;border-radius:11px;font-family:inherit;font-size:.88rem;transition:all .2s;}}
select:focus,input:focus{{border-color:var(--p);outline:none;box-shadow:0 0 0 3px rgba(99,102,241,.2);}}
select option {{ background: #1e293b; color: #f8fafc; }}
[data-theme=light] select option {{ background: #f8fafc; color: #0f172a; }}
.btn{{background:var(--p);color:#fff;border:none;padding:8px 16px;border-radius:11px;font-weight:600;cursor:pointer;transition:all .2s;display:flex;align-items:center;gap:6px;font-size:.86rem;white-space:nowrap;}}
.btn:hover{{background:var(--ph);transform:translateY(-1px);}}
.btn:active{{transform:translateY(0);}}
.bsm{{padding:6px 11px;font-size:.78rem;border-radius:9px;}}
.bico{{background:var(--bg3);border:1px solid var(--border);color:var(--text);width:36px;height:36px;justify-content:center;padding:0;font-size:1rem;}}
.bico:hover{{background:var(--border);}}
.bsec{{background:var(--bg3);border:1px solid var(--border);color:var(--text);}}

.grid{{display:grid;grid-template-columns:1fr 380px;gap:18px;align-items:start;}}
@media(max-width:1024px){{.grid{{grid-template-columns:1fr;}}}}
.card{{background:var(--card);backdrop-filter:blur(18px);padding:22px;border-radius:20px;border:1px solid var(--border);display:flex;flex-direction:column;gap:16px;}}
.slbl{{font-size:.68rem;color:var(--dim);text-transform:uppercase;letter-spacing:1.5px;font-weight:600;margin-bottom:8px;}}

.tabs{{display:flex;gap:6px;border-bottom:2px solid var(--border);padding-bottom:8px;flex-wrap:wrap;}}
.tab{{padding:6px 16px;cursor:pointer;font-weight:600;color:var(--dim);transition:color .3s;border-radius:9px 9px 0 0;font-size:.86rem;}}
.tab.active{{color:var(--acc);border-bottom:2px solid var(--acc);margin-bottom:-10px;background:var(--bg3);}}

pre{{background:var(--bg3);padding:16px;border-radius:13px;overflow-x:auto;font-family:'JetBrains Mono',monospace;font-size:.82rem;border:1px solid var(--border);white-space:pre-wrap;color:var(--text);flex:1;min-height:380px;}}
#mermaid-container{{display:none;background:var(--bg3);border-radius:13px;padding:16px;overflow:hidden;min-height:500px;}}
#commits-container{{display:none;flex:1;overflow:auto;min-height:380px;}}
#charts-container{{display:none;flex:1;background:var(--bg3);border-radius:13px;padding:24px;min-height:380px;}}

.tgrid{{display:grid;grid-template-columns:1fr 1fr;gap:8px;}}
.tcard{{background:var(--card);border-radius:12px;padding:11px 8px;text-align:center;border:1px solid var(--border);transition:transform .2s;}}
.tcard:hover{{transform:translateY(-2px);}}
.tdisp{{font-size:1.1rem;font-weight:700;font-family:'JetBrains Mono';letter-spacing:1px;}}
.tses{{color:#60a5fa;}}.tact{{color:#34d399;}}
.tlbl{{font-size:.6rem;color:var(--dim);margin-top:3px;text-transform:uppercase;letter-spacing:1px;}}
.tdot{{width:7px;height:7px;border-radius:50%;display:inline-block;margin-right:3px;animation:pulse 1.5s infinite;}}
.dact{{background:#34d399;box-shadow:0 0 6px #34d399;}}.dses{{background:#60a5fa;box-shadow:0 0 6px #60a5fa;animation:none;}}.dpau{{background:var(--warn);box-shadow:0 0 6px var(--warn);animation:none;}}
@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.3}}}}

.sgrid{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:7px;}}
.scard{{background:var(--card);border-radius:11px;padding:9px 5px;text-align:center;border:1px solid var(--border);transition:transform .2s;}}
.scard:hover{{transform:translateY(-2px);}}
.sval{{font-size:1.35rem;font-weight:700;font-family:'JetBrains Mono';}}.slb{{font-size:.58rem;color:var(--dim);margin-top:3px;text-transform:uppercase;letter-spacing:1px;}}
.cb{{color:#60a5fa;}}.cg{{color:#34d399;}}.cv{{color:#c084fc;}}.cy{{color:#fbbf24;}}

.pdisp{{text-align:center;padding:8px 0;}}
.ptime{{font-size:2.4rem;font-weight:700;font-family:'JetBrains Mono';letter-spacing:3px;}}
.pf{{color:var(--err);}}.pp{{color:var(--ok);}}.pi{{color:var(--dim);}}
.pbtns{{display:flex;gap:8px;justify-content:center;margin-top:8px;}}
.pgbar{{width:100%;height:4px;background:var(--border);border-radius:4px;margin-top:8px;overflow:hidden;}}
.pgfill{{height:100%;background:var(--err);border-radius:4px;transition:width 1s linear;width:0%;}}

.clist{{display:flex;flex-direction:column;gap:9px;padding:4px;}}
.citem{{display:flex;gap:9px;align-items:flex-start;font-size:.78rem;}}
.cdot{{width:9px;height:9px;background:var(--p);border-radius:50%;flex-shrink:0;margin-top:3px;box-shadow:0 0 5px var(--p);}}
.cmsg{{color:var(--text);font-weight:500;line-height:1.3;}}
.chash{{color:var(--dim);font-family:'JetBrains Mono';font-size:.68rem;}}

body.fmode header{{border-color:rgba(248,113,113,.4);box-shadow:0 0 30px rgba(248,113,113,.12);}}
.foverlay{{display:none;position:fixed;bottom:18px;right:18px;background:rgba(248,113,113,.15);border:1px solid var(--err);border-radius:14px;padding:10px 18px;color:var(--err);font-weight:700;backdrop-filter:blur(10px);z-index:999;font-family:'JetBrains Mono';}}

::-webkit-scrollbar{{width:6px;}}::-webkit-scrollbar-thumb{{background:var(--border);border-radius:6px;}}
.spin{{width:13px;height:13px;border:2px solid rgba(255,255,255,.3);border-radius:50%;border-top-color:#fff;animation:sp 1s linear infinite;display:none;}}
@keyframes sp{{to{{transform:rotate(360deg);}}}}

#toast-container {{ position: fixed; bottom: 20px; right: 20px; display: flex; flex-direction: column; gap: 10px; z-index: 9999; }}
.toast {{ background: var(--card); border: 1px solid var(--border); color: var(--text); padding: 12px 20px; border-radius: 12px; font-weight: 600; box-shadow: 0 10px 30px rgba(0,0,0,0.5); backdrop-filter: blur(10px); display: flex; align-items: center; gap: 10px; transform: translateX(120%); transition: transform 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275); font-size: 0.88rem; }}
.toast.show {{ transform: translateX(0); }}
.toast.success {{ border-left: 4px solid var(--ok); }}
.toast.error {{ border-left: 4px solid var(--err); }}
.toast.info {{ border-left: 4px solid var(--p); }}

.modal-overlay {{ display: none; position: fixed; top:0; left:0; width:100%; height:100%; background: rgba(0,0,0,0.6); backdrop-filter: blur(5px); z-index: 10000; justify-content: center; align-items: center; }}
.modal {{ background: var(--card); border: 1px solid var(--border); padding: 24px; border-radius: 16px; width: 440px; max-width: 90vw; display: flex; flex-direction: column; gap: 16px; box-shadow: 0 20px 50px rgba(0,0,0,0.5); }}
.modal-header {{ display: flex; justify-content: space-between; align-items: center; font-weight: bold; font-size: 1.2rem; }}
.close-modal {{ cursor: pointer; color: var(--dim); transition: 0.2s; }}
.close-modal:hover {{ color: var(--err); }}
#prefs-textarea {{ width: 100%; height: 220px; background: var(--bg3); color: var(--text); border: 1px solid var(--border); padding: 14px; border-radius: 8px; font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; resize: none; outline: none; }}
#prefs-textarea:focus {{ border-color: var(--p); }}

#chat-container {{ display:none; flex:1; background:var(--bg3); border-radius:13px; overflow:hidden; min-height:380px; flex-direction:column; border:1px solid var(--border); font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
.chat-msgs {{ flex:1; padding:20px; overflow-y:auto; display:flex; flex-direction:column; gap:16px; }}
.msg {{ padding:14px 18px; border-radius:16px; max-width:85%; font-size:0.92rem; line-height:1.6; word-wrap:break-word; letter-spacing: 0.2px; }}
.msg.user {{ background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%); color:#ffffff; align-self:flex-end; border-bottom-right-radius:4px; box-shadow: 0 4px 15px rgba(99, 102, 241, 0.2); }}
.msg.ai {{ background: rgba(30, 41, 59, 0.7); border:1px solid rgba(255,255,255,0.08); color:#e2e8f0; align-self:flex-start; border-bottom-left-radius:4px; box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1); }}
[data-theme=light] .msg.ai {{ background: #ffffff; color: #0f172a; border-color: rgba(0,0,0,0.08); }}
.chat-input-area {{ display:flex; gap:10px; padding:16px; background:var(--card); border-top:1px solid var(--border); }}
#chat-input {{ flex:1; background:var(--bg3); border:1px solid var(--border); color:var(--text); padding:12px 18px; border-radius:24px; outline:none; font-family:inherit; font-size: 0.95rem; transition: all 0.3s ease; }}
#chat-input:focus {{ border-color:var(--p); background:rgba(0,0,0,0.3); box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.2); }}
</style>
</head>
<body>
<div class="container">
<header>
  <div class="logo"><h1>StitsAgent</h1><span class="badge">OSS</span></div>
  <div id="hclock" class="hclock">--:--:--</div>
  <div id="gbadge" class="gbadge"><span>⚡</span><span id="gbadge-txt">0 alterações</span></div>
  <div id="abadge" class="abadge" onclick="rodarCrawler()" title="Clique para sincronizar"><span>⚠️</span><span id="abadge-txt">Contexto desatualizado</span></div>
  <div class="hcontrols">
    <input type="text" id="search-input" placeholder="Buscar… (Ctrl+B)" onkeyup="if(event.key==='Enter')buscarConteudo()">
    <button class="btn bsm" onclick="buscarConteudo()">🔍</button>
    <div style="width:1px;height:26px;background:var(--border);"></div>
    <select id="proj-sel" onchange="carregarProjeto(this.value)">{opcoes}</select>
    <button class="btn bsm" id="btn-craw" onclick="rodarCrawler()" title="Ctrl+S"><span class="spin" id="spin-craw"></span>🚀 Sincronizar</button>
    <button class="btn bico" id="btn-theme" onclick="toggleTheme()" title="Ctrl+T">🌙</button>
    <button class="btn bico" onclick="salvarSessao()" title="Salvar relatório do dia">💾</button>
    <button class="btn bico" onclick="window.open('/landing', '_blank')" title="Abrir Landing Page">🌐</button>
    <button class="btn bico" onclick="abrirPreferencias()" title="Preferências da IA">⚙️</button>
  </div>
</header>

<div class="grid">
  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <div class="tabs">
        <div class="tab active" id="tab-chat"  onclick="switchView('chat')">💬 StitsAgent</div>
        <div class="tab"        id="tab-text"  onclick="switchView('text')">Texto</div>
        <div class="tab"        id="tab-diag"  onclick="switchView('diag')">Diagrama</div>
        <div class="tab"        id="tab-git"   onclick="switchView('commits')">Histórico Git</div>
        <div class="tab"        id="tab-chart" onclick="switchView('chart')">📈 Gráficos</div>
      </div>
      <span id="view-label" style="font-size:.78rem;color:var(--dim);"></span>
    </div>
    <pre id="resumo-content" style="display:none;">Carregando...</pre>
    <div id="mermaid-container"><div id="mermaid-content"></div></div>
    <div id="commits-container"><div class="clist" id="clist"><p style="color:var(--dim);text-align:center;padding:28px;">Carregando...</p></div></div>
    <div id="charts-container"><canvas id="prodChart"></canvas></div>
    <div id="chat-container" style="display:flex;">
      <div class="chat-msgs" id="chat-msgs">
        <div class="msg ai">Olá! Eu sou o <b>StitsAgent</b>. Conectado à sua API do Gemini com o contexto do projeto selecionado. Como posso ajudar hoje?</div>
      </div>
      <div class="chat-input-area">
        <input type="text" id="chat-input" placeholder="Pergunte algo sobre o projeto (ex: como funciona o módulo X?)" onkeyup="if(event.key==='Enter')enviarChat()">
        <button class="btn" onclick="enviarChat()">Enviar</button>
      </div>
    </div>
  </div>

  <div style="display:flex;flex-direction:column;gap:14px;">
    <div class="card" style="padding:18px;">
      <div class="slbl">🍅 MODO FOCO — POMODORO</div>
      <div class="pdisp">
        <div class="ptime pi" id="ptime">25:00</div>
        <div style="font-size:.72rem;color:var(--dim);margin-top:4px;" id="plbl">Pronto para começar</div>
        <div class="pgbar"><div class="pgfill" id="pfill"></div></div>
      </div>
      <div class="pbtns">
        <button class="btn bsm" id="pstart" onclick="pomoCtrl('start')">▶ Iniciar</button>
        <button class="btn bsm bsec" onclick="pomoCtrl('reset')">↺ Reset</button>
      </div>
    </div>

    <div class="card" style="padding:18px;">
      <div class="slbl">⏱️ CONTADORES DE TRABALHO</div>
      <div class="tgrid">
        <div class="tcard">
          <div class="tdisp tses"><span class="tdot dses"></span><span id="timer-sessao">00:00:00</span></div>
          <div class="tlbl">Sessão Aberta</div>
        </div>
        <div class="tcard">
          <div class="tdisp tact"><span class="tdot dact" id="dot-codigo"></span><span id="timer-codigo">00:00:00</span></div>
          <div class="tlbl" id="label-codigo">Codando</div>
        </div>
      </div>
    </div>

    <div class="card" style="padding:18px;">
      <div class="slbl">📊 ANÁLISE DO CONTEXTO</div>
      <div class="sgrid">
        <div class="scard"><div class="sval cb" id="stat-letras">-</div><div class="slb">Letras</div></div>
        <div class="scard"><div class="sval cg" id="stat-numeros">-</div><div class="slb">Números</div></div>
        <div class="scard"><div class="sval cv" id="stat-especiais">-</div><div class="slb">Especiais</div></div>
      </div>
      <div class="scard" style="margin-top:7px;">
        <div class="sval cy" id="stat-total">-</div><div class="slb">Total de Caracteres</div>
      </div>
    </div>

    <div class="card" style="padding:18px;">
      <div class="slbl">⚡ GIT STATUS</div>
      <div style="font-size:.7rem;color:var(--dim);margin-bottom:6px;word-break:break-all;" id="proj-path"></div>
      <pre id="git-stat" style="font-size:.72rem;min-height:50px;border:none;background:var(--bg3);padding:10px;border-radius:10px;">Carregando...</pre>
    </div>

    <div class="card" style="padding:18px;">
      <div class="slbl">🤖 MODO AGENTE</div>
      <div style="display:flex;align-items:center;gap:8px;color:var(--ok);">
        <div style="width:9px;height:9px;background:var(--ok);border-radius:50%;box-shadow:0 0 8px var(--ok);"></div>
        <span style="font-weight:600;">Operacional</span>
      </div>
      <p style="font-size:.72rem;color:var(--dim);margin-top:7px;">Memória ativa · Sync Git a cada 15s</p>
      <div style="display:flex;gap:8px;margin-top:8px;">
        <button class="btn bsec" style="flex:1;justify-content:center;" onclick="window.location.reload()">🔄 Recarregar</button>
      </div>
      <div style="font-size:.65rem;color:var(--dim);margin-top:6px;">
        <span style="background:var(--bg3);border:1px solid var(--border);padding:1px 5px;border-radius:4px;font-family:'JetBrains Mono';">Ctrl+B</span> Buscar &nbsp;
        <span style="background:var(--bg3);border:1px solid var(--border);padding:1px 5px;border-radius:4px;font-family:'JetBrains Mono';">Ctrl+S</span> Sync &nbsp;
        <span style="background:var(--bg3);border:1px solid var(--border);padding:1px 5px;border-radius:4px;font-family:'JetBrains Mono';">Ctrl+T</span> Tema
      </div>
    </div>
  </div>
</div>
</div>

<div class="foverlay" id="foverlay">🍅 FOCO ATIVO &nbsp;—&nbsp; <span id="fcnt"></span></div>
<div id="toast-container"></div>

<div class="modal-overlay" id="modal-prefs">
  <div class="modal">
    <div class="modal-header">
      <span>⚙️ Memória de Preferências</span>
      <span class="close-modal" onclick="fecharPreferencias()">✖</span>
    </div>
    <p style="font-size: 0.8rem; color: var(--dim);">O StitsAgent lembrará dessas regras de código e comportamento em qualquer projeto. Edite em formato JSON válido.</p>
    <textarea id="prefs-textarea" spellcheck="false"></textarea>
    <button class="btn" style="justify-content: center;" onclick="salvarPreferencias()"><span class="spin" id="spin-prefs"></span>💾 Salvar Preferências</button>
  </div>
</div>

<script>
function escHtml(s) {{
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function showToast(msg, type='info') {{
  const container = document.getElementById('toast-container');
  const toast = document.createElement('div');
  toast.className = `toast ${{type}}`;
  let icon = 'ℹ️';
  if(type==='success') icon = '✅';
  if(type==='error') icon = '❌';
  toast.innerHTML = `<span>${{icon}}</span><span>${{escHtml(msg.replace(/✅|❌/g, '').trim())}}</span>`;
  container.appendChild(toast);
  setTimeout(() => toast.classList.add('show'), 10);
  setTimeout(() => {{
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 300);
  }}, 3000);
}}

async function abrirPreferencias() {{
  document.getElementById('modal-prefs').style.display = 'flex';
  try {{
    const d = await (await fetch('/api/prefs-get')).json();
    document.getElementById('prefs-textarea').value = JSON.stringify(d, null, 4);
  }} catch(e) {{ showToast('Erro ao ler preferências', 'error'); }}
}}
function fecharPreferencias() {{ document.getElementById('modal-prefs').style.display = 'none'; }}
async function salvarPreferencias() {{
  const txt = document.getElementById('prefs-textarea').value;
  try {{
    const p = JSON.parse(txt);
    document.getElementById('spin-prefs').style.display='inline-block';
    const res = await (await fetch('/api/prefs-save', {{
      method: 'POST', body: JSON.stringify(p), headers: {{'Content-Type': 'application/json'}}
    }})).json();
    showToast(res.message, 'success');
    fecharPreferencias();
  }} catch(e) {{
    showToast('Erro: Formato JSON inválido.', 'error');
  }} finally {{
    document.getElementById('spin-prefs').style.display='none';
  }}
}}

let projetoAtivo = "", rawResumo = "", isDark = true;
const startSession = Date.now();
let sCodando = 0, codandoAtivo = false;

function tic() {{
  const n = new Date();
  document.getElementById('hclock').innerText =
    [n.getHours(),n.getMinutes(),n.getSeconds()].map(x=>String(x).padStart(2,'0')).join(':');
}}
setInterval(tic, 1000); tic();

function toggleTheme() {{
  isDark = !isDark;
  document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  document.getElementById('btn-theme').innerText = isDark ? '🌙' : '☀️';
}}

document.addEventListener('keydown', e => {{
  if (e.ctrlKey && e.key === 'b') {{ e.preventDefault(); document.getElementById('search-input').focus(); }}
  if (e.ctrlKey && e.key === 's') {{ e.preventDefault(); rodarCrawler(); }}
  if (e.ctrlKey && e.key === 't') {{ e.preventDefault(); toggleTheme(); }}
}});

function fmtT(s) {{
  const h=Math.floor(s/3600), m=Math.floor((s%3600)/60), sec=s%60;
  return [h,m,sec].map(n=>String(n).padStart(2,'0')).join(':');
}}
setInterval(() => {{
  const elapsed = Math.floor((Date.now() - startSession) / 1000);
  document.getElementById('timer-sessao').innerText = fmtT(elapsed);
}}, 1000);
setInterval(() => {{
  if (codandoAtivo) {{ sCodando++; document.getElementById('timer-codigo').innerText = fmtT(sCodando); }}
}}, 1000);

let pomoState='idle', pomoRem=25*60, pomoTot=25*60, pomoIV=null;
function pomoCtrl(a) {{
  if (a==='start') {{
    if (pomoState==='idle'||pomoState==='pause') {{
      pomoState='focus'; pomoTot=pomoRem;
      document.getElementById('pstart').innerText='⏸ Pausar';
      document.getElementById('ptime').className='ptime pf';
      document.getElementById('pfill').style.background='var(--err)';
      document.getElementById('foverlay').style.display='block';
      document.body.classList.add('fmode');
      pomoIV=setInterval(pomoTick,1000);
    }} else if (pomoState==='focus') {{
      pomoState='pause'; clearInterval(pomoIV);
      document.getElementById('pstart').innerText='▶ Retomar';
      document.getElementById('foverlay').style.display='none';
      document.body.classList.remove('fmode');
    }}
  }} else {{
    clearInterval(pomoIV); pomoState='idle'; pomoRem=25*60; pomoTot=25*60;
    document.getElementById('ptime').innerText='25:00';
    document.getElementById('ptime').className='ptime pi';
    document.getElementById('plbl').innerText='Pronto para começar';
    document.getElementById('pfill').style.width='0%';
    document.getElementById('pstart').innerText='▶ Iniciar';
    document.getElementById('foverlay').style.display='none';
    document.body.classList.remove('fmode');
  }}
}}
function pomoTick() {{
  pomoRem--;
  if (pomoRem<=0) {{
    clearInterval(pomoIV); pomoState='idle'; pomoRem=25*60; pomoTot=25*60;
    document.getElementById('ptime').innerText='00:00';
    document.getElementById('ptime').className='ptime pp';
    document.getElementById('plbl').innerText='✅ Ciclo concluído! Descanse 5 min.';
    document.getElementById('pfill').style.width='100%';
    document.getElementById('pstart').innerText='▶ Novo Ciclo';
    document.getElementById('foverlay').style.display='none';
    document.body.classList.remove('fmode');
    return;
  }}
  const m=Math.floor(pomoRem/60), s=pomoRem%60;
  const disp=String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');
  document.getElementById('ptime').innerText=disp;
  document.getElementById('fcnt').innerText=disp;
  document.getElementById('plbl').innerText='🎯 Foco! '+Math.ceil(pomoRem/60)+' min restantes';
  document.getElementById('pfill').style.width=((pomoTot-pomoRem)/pomoTot*100).toFixed(1)+'%';
}}

async function carregarProjeto(nome) {{
  projetoAtivo=nome;
  const q = encodeURIComponent(nome);
  const d=await (await fetch('/api/projeto?nome='+q)).json();
  rawResumo=d.resumo;
  document.getElementById('resumo-content').innerText=rawResumo;
  document.getElementById('proj-path').innerText=d.caminho;
  calcularStats(rawResumo);
  const g=await (await fetch('/api/status?projeto='+q)).json();
  document.getElementById('git-stat').innerText=g.git;
  atualizarBadgeGit(g.git);
  verificarIdade();
  if(document.getElementById('tab-diag').classList.contains('active')) gerarDiagrama();
  if(document.getElementById('tab-git').classList.contains('active')) carregarCommits();
  if(document.getElementById('tab-chart').classList.contains('active')) gerarGrafico();
}}

function atualizarBadgeGit(txt) {{
  const linhas=(txt||'').trim().split('\\n').filter(l=>l&&l!=='Git não detectado.'&&l!=='Repositório limpo.');
  codandoAtivo=linhas.length>0;
  document.getElementById('gbadge').classList.toggle('on',linhas.length>0);
  document.getElementById('gbadge-txt').innerText=linhas.length+' alteração(ões)';
  document.getElementById('dot-codigo').className='tdot '+(linhas.length>0?'dact':'dpau');
  document.getElementById('label-codigo').innerText=linhas.length>0?'Codando':'Pausado';
}}

async function verificarIdade() {{
  try {{
    const d=await (await fetch('/api/resumo-age?nome='+encodeURIComponent(projetoAtivo))).json();
    document.getElementById('abadge').classList.toggle('on',d.horas>=2);
    document.getElementById('abadge-txt').innerText='Contexto desatualizado ('+Math.round(d.horas)+'h)';
  }} catch(e) {{}}
}}

async function carregarCommits() {{
  const list=document.getElementById('clist');
  list.innerHTML='<p style="color:var(--dim);text-align:center;padding:24px;">Carregando...</p>';
  try {{
    const d=await (await fetch('/api/git-log?nome='+encodeURIComponent(projetoAtivo)+'&limit=15')).json();
    if(!d.commits||!d.commits.length) {{ list.innerHTML='<p style="color:var(--dim);text-align:center;padding:24px;">Nenhum commit encontrado.</p>'; return; }}
    list.innerHTML=d.commits.map(c=>`
      <div class="citem"><div class="cdot"></div>
      <div><div class="cmsg">${{escHtml(c.msg)}}</div><div class="chash">${{escHtml(c.hash)}} · ${{escHtml(c.date)}}</div></div></div>`).join('');
  }} catch(e) {{ list.innerHTML='<p style="color:var(--dim);text-align:center;padding:24px;">Git não disponível.</p>'; }}
}}

function switchView(v) {{
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  ['resumo-content','mermaid-container','commits-container','charts-container','chat-container'].forEach(id=>{{
    document.getElementById(id).style.display='none';
  }});
  if(v==='text') {{ document.getElementById('tab-text').classList.add('active'); document.getElementById('resumo-content').style.display='block'; }}
  if(v==='diag') {{ document.getElementById('tab-diag').classList.add('active'); document.getElementById('mermaid-container').style.display='block'; gerarDiagrama(); }}
  if(v==='commits') {{ document.getElementById('tab-git').classList.add('active'); document.getElementById('commits-container').style.display='flex'; carregarCommits(); }}
  if(v==='chart') {{ document.getElementById('tab-chart').classList.add('active'); document.getElementById('charts-container').style.display='block'; gerarGrafico(); }}
  if(v==='chat') {{ document.getElementById('tab-chat').classList.add('active'); document.getElementById('chat-container').style.display='flex'; }}
}}

async function enviarChat() {{
  const inp = document.getElementById('chat-input');
  const txt = inp.value.trim();
  if(!txt) return;
  inp.value = '';

  const msgs = document.getElementById('chat-msgs');
  msgs.innerHTML += `<div class="msg user">${{escHtml(txt)}}</div>`;
  msgs.innerHTML += `<div class="msg ai" id="ai-typing"><span class="spin" style="display:inline-block; border-top-color:var(--p); width:10px; height:10px; margin-right:5px;"></span>Pensando...</div>`;
  msgs.scrollTop = msgs.scrollHeight;

  try {{
    const res = await (await fetch('/api/chat?nome='+encodeURIComponent(projetoAtivo), {{
      method: 'POST', body: JSON.stringify({{mensagem: txt}}), headers: {{'Content-Type': 'application/json'}}
    }})).json();
    if(document.getElementById('ai-typing')) document.getElementById('ai-typing').remove();
    const r = escHtml(res.resposta).replace(/\\n/g, '<br>');
    msgs.innerHTML += `<div class="msg ai">${{r}}</div>`;
  }} catch(e) {{
    if(document.getElementById('ai-typing')) document.getElementById('ai-typing').remove();
    msgs.innerHTML += `<div class="msg ai" style="color:var(--err);">❌ Erro ao conectar com o motor de IA.</div>`;
  }}
  msgs.scrollTop = msgs.scrollHeight;
}}

let prodChartInst = null;
async function gerarGrafico() {{
  try {{
    const d = await (await fetch('/api/logs-stats?nome='+encodeURIComponent(projetoAtivo))).json();
    const ctx = document.getElementById('prodChart').getContext('2d');
    if(prodChartInst) prodChartInst.destroy();
    prodChartInst = new Chart(ctx, {{
      type: 'bar',
      data: {{
        labels: d.dates,
        datasets: [
          {{ label: 'Horas Totais (Sessão)', data: d.sessao.map(v=>v/3600), backgroundColor: '#60a5fa', borderRadius: 4 }},
          {{ label: 'Horas Codando', data: d.codigo.map(v=>v/3600), backgroundColor: '#34d399', borderRadius: 4 }}
        ]
      }},
      options: {{
        responsive: true, maintainAspectRatio: false,
        plugins: {{ legend: {{ labels: {{ color: isDark ? '#f3f4f6' : '#0f172a' }} }} }},
        scales: {{
          y: {{ beginAtZero: true, grid: {{ color: 'rgba(255,255,255,0.05)' }}, ticks: {{ color: '#94a3b8' }} }},
          x: {{ grid: {{ display: false }}, ticks: {{ color: '#94a3b8' }} }}
        }}
      }}
    }});
  }} catch(e) {{ console.error('Erro ao gerar gráfico:', e); }}
}}

function animCount(el, val) {{
  let cur=0; const steps=30, inc=val/steps;
  const fmt=n=>n>=1000?(n/1000).toFixed(1)+'k':String(n);
  const iv=setInterval(()=>{{ cur=Math.min(cur+inc,val); el.innerText=fmt(Math.round(cur)); if(cur>=val)clearInterval(iv); }},18);
}}
function calcularStats(txt) {{
  let l=0,n=0,e=0;
  for(const c of txt){{
    if(/[a-zA-Z\u00C0-\u00FA]/.test(c))l++;
    else if(/[0-9]/.test(c))n++;
    else if(c.trim()!=='')e++;
  }}
  animCount(document.getElementById('stat-letras'),l);
  animCount(document.getElementById('stat-numeros'),n);
  animCount(document.getElementById('stat-especiais'),e);
  animCount(document.getElementById('stat-total'),l+n+e);
}}

async function gerarDiagrama() {{
  const c=document.getElementById('mermaid-content');
  c.innerHTML='<p style="color:var(--dim);text-align:center;padding:36px;">Gerando diagrama...</p>';
  try {{
    const lines=rawResumo.split('\\n');
    const folders=[{{id:'Root',name:'📁 '+projetoAtivo,parentId:null,fc:0}}];
    const lf={{0:0}}; const MAX=3;
    for(const line of lines) {{
      const cl=line.replace(/\\r/g,'');
      const m=cl.match(/^(\\s*)- (.+)$/);
      if(!m) continue;
      const lvl=Math.floor(m[1].length/4)+1, name=m[2].trim();
      if(lvl>MAX) continue;
      const pi=lf[lvl-1]!==undefined?lf[lvl-1]:0;
      if(name.endsWith('/')) {{
        const id='F'+folders.length+name.replace(/[^a-zA-Z0-9]/g,'');
        folders.push({{id,name:'📁 '+name,parentId:folders[pi].id,fc:0}});
        lf[lvl]=folders.length-1;
      }} else {{ folders[pi].fc+=1; }}
    }}
    let g='graph LR\\n';
    mermaid.initialize({{startOnLoad:false, theme: isDark ? 'dark' : 'default', themeVariables: {{ primaryColor: '#6366f1', primaryTextColor: isDark ? '#f3f4f6' : '#0f172a', primaryBorderColor: '#4f46e5', lineColor: '#818cf8' }}}});
    for(const f of folders) {{ const lbl=f.name.replace(/"/g,"'")+(f.fc>0?' ('+f.fc+' arqs)':''); g+='    '+f.id+'["'+lbl+'"]\\n'; }}
    for(const f of folders) {{ if(f.parentId) g+='    '+f.parentId+' --> '+f.id+'\\n'; }}
    const {{svg}}=await mermaid.render('mg'+Date.now(),g);
    c.innerHTML=svg;
    const svgEl = c.querySelector('svg');
    if(svgEl) {{
      svgEl.style.width='100%'; svgEl.style.height='500px'; svgEl.style.maxWidth='none';
      if (window.svgPanZoom) {{
        window.svgPanZoom(svgEl, {{ zoomEnabled:true, controlIconsEnabled:true, fit:true, center:true, minZoom:0.1 }});
      }}
    }}
  }} catch(err) {{
    c.innerHTML='<div style="color:var(--err);text-align:center;padding:28px;"><p>⚠️ Diagrama indisponível para este projeto</p><p style="opacity:.5;font-size:.75rem;margin-top:7px;">Use a aba Texto ou Histórico Git</p></div>';
  }}
}}

async function rodarCrawler() {{
  const btn=document.getElementById('btn-craw'),sp=document.getElementById('spin-craw');
  btn.disabled=true; sp.style.display='inline-block';
  try {{
    const d=await (await fetch('/api/run-crawler?nome='+encodeURIComponent(projetoAtivo))).json();
    showToast(d.message, 'success'); carregarProjeto(projetoAtivo);
  }} catch(e){{ showToast('Erro ao sincronizar.', 'error'); }}
  finally {{ btn.disabled=false; sp.style.display='none'; }}
}}

async function buscarConteudo() {{
  const t=document.getElementById('search-input').value;
  if(!t){{ carregarProjeto(projetoAtivo); return; }}
  const d=await (await fetch('/api/search?projeto='+encodeURIComponent(projetoAtivo)+'&q='+encodeURIComponent(t))).json();
  if(d.resultados){{ document.getElementById('resumo-content').innerText=d.resultados; switchView('text'); }}
  else showToast('Nenhum resultado.', 'error');
}}

async function salvarSessao() {{
  const el=Math.floor((Date.now()-startSession)/1000);
  const d=await (await fetch('/api/save-session?nome='+encodeURIComponent(projetoAtivo)+'&sessao='+el+'&codigo='+sCodando)).json();
  showToast(d.message, 'success');
}}

setInterval(async()=>{{
  try {{
    const g=await (await fetch('/api/status?projeto='+encodeURIComponent(projetoAtivo))).json();
    document.getElementById('git-stat').innerText=g.git;
    atualizarBadgeGit(g.git);
  }} catch(e){{}}
}},15000);

window.addEventListener('scroll', () => {{
  const hdr = document.querySelector('header');
  if (hdr) hdr.classList.toggle('scrolled', window.scrollY > 15);
}});

window.onload=()=>carregarProjeto(document.getElementById('proj-sel').value);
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
            msg = "✅ Sincronização concluída com sucesso!"
        except Exception as e:
            msg = f"❌ Erro: {e}"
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
            msg = f"✅ Sessão salva! Sessão: {registro['sessao_fmt']} | Codando: {registro['codigo_fmt']}"
        except Exception as e:
            msg = f"❌ Erro ao salvar: {e}"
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
            msg = f"✅ Preferências salvas em {prefs_path}"
        except Exception as e:
            msg = f"❌ Erro ao salvar: {e}"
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
                    "⚠️ Chave do Gemini não configurada. Defina GEMINI_API_KEY no arquivo .env "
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
            msg = f"❌ Erro interno no Chat: {e}"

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
