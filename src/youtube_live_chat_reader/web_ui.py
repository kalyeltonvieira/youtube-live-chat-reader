"""Interface local simples em português para acompanhar um chat do YouTube."""

# O HTML/CSS/JavaScript embutido usa linhas longas de propósito.
# ruff: noqa: E501

from __future__ import annotations

import json
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

from .session import LiveChatManager

# Carrega a mesma chave usada pelo servidor MCP, mesmo se o painel for aberto fora da pasta.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

manager = LiveChatManager()
messages: deque[dict] = deque(maxlen=500)
messages_lock = threading.Lock()
collector_started = False

PAGE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chat da Live — Leitor de comentários</title>
<style>
:root{color-scheme:dark;font-family:Arial,Helvetica,sans-serif;background:#111;color:#f4f4f5}
*{box-sizing:border-box}body{margin:0;background:#111;min-height:100vh}
main{max-width:920px;margin:0 auto;padding:28px 18px 56px}
header{margin-bottom:22px}h1{font-size:30px;margin:0 0 8px}p{color:#b8b8bd;line-height:1.5;margin:0}
.panel{background:#1b1b1f;border:1px solid #333338;border-radius:16px;padding:20px;margin:14px 0}
.step{font-size:13px;font-weight:bold;color:#bbb;margin-bottom:9px}
h2{font-size:19px;margin:0 0 12px}
input{width:100%;padding:14px;border-radius:10px;border:1px solid #555;background:#101014;color:#fff;font-size:15px}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
button{border:0;border-radius:10px;padding:13px 18px;font-size:15px;font-weight:bold;cursor:pointer}
button:disabled{opacity:.45;cursor:not-allowed}
.primary{background:#fff;color:#111}.secondary{background:#303037;color:#fff}
.note{font-size:13px;margin-top:10px}
#notice{margin-top:12px;color:#ddd;min-height:20px}
.status{display:inline-flex;align-items:center;gap:8px;border:1px solid #4a4a50;border-radius:999px;padding:7px 11px;font-size:13px;color:#ddd}
.dot{width:9px;height:9px;border-radius:50%;background:#777}
.status.live .dot{background:#48c78e}.status.bad .dot{background:#ff7777}
#liveTitle{font-weight:bold;margin-top:14px;font-size:17px}
#liveChannel{font-size:13px;color:#aaa;margin-top:4px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.stat{background:#151519;border:1px solid #333338;border-radius:12px;padding:14px}
.stat strong{display:block;font-size:26px;margin-bottom:4px}
.stat span{font-size:12px;color:#aaa}
.chat{min-height:220px;max-height:520px;overflow:auto;display:flex;flex-direction:column;gap:9px}
.message{border:1px solid #36363c;background:#151519;border-radius:11px;padding:11px 13px}
.author{font-size:13px;font-weight:bold;color:#fff;margin-bottom:5px;overflow-wrap:anywhere}
.messageText{font-size:14px;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere;color:#e4e4e7}
.empty{text-align:center;color:#aaa;padding:45px 15px}
.small{font-size:12px;color:#999;margin-top:12px}
@media(max-width:540px){main{padding:20px 12px 40px}h1{font-size:25px}.panel{padding:15px}.stats{grid-template-columns:1fr 1fr}.stats .stat:last-child{grid-column:span 2}}
</style>
</head>
<body>
<main>
<header>
  <h1>💬 Chat da Live</h1>
  <p>Conecte uma transmissão e veja os comentários aparecerem aqui, um por um.</p>
</header>
<section class="panel">
  <div class="step">PASSO 1</div>
  <h2>Cole o endereço da transmissão</h2>
  <input id="videoUrl" type="url" placeholder="https://www.youtube.com/watch?v=..." autocomplete="off">
  <div class="actions">
    <button class="primary" id="connectBtn">▶ Conectar e ler comentários</button>
    <button class="secondary" id="stopBtn" disabled>■ Parar leitura</button>
  </div>
  <p class="note">Vamos ler os comentários novos depois que você conectar.</p>
  <div id="notice" role="status">Ainda não estamos conectados a nenhuma live.</div>
</section>
<section class="panel">
  <div class="step">PASSO 2</div>
  <h2>Veja se está funcionando</h2>
  <div id="status" class="status"><span class="dot"></span><span id="statusText">Desconectado</span></div>
  <div id="liveTitle">Nenhuma transmissão selecionada</div>
  <div id="liveChannel"></div>
</section>
<section class="panel">
  <div class="step">CONTADOR</div>
  <h2>O que já chegou</h2>
  <div class="stats">
    <div class="stat"><strong id="received">0</strong><span>Comentários recebidos</span></div>
    <div class="stat"><strong id="waiting">0</strong><span>Esperando para mostrar</span></div>
    <div class="stat"><strong id="dropped">0</strong><span>Comentários perdidos</span></div>
  </div>
</section>
<section class="panel">
  <div class="step">PASSO 3</div>
  <h2>Comentários da transmissão</h2>
  <div id="chat" class="chat"><div class="empty">Quando alguém escrever no chat, o comentário vai aparecer aqui. 😊</div></div>
  <div class="small">Esta tela só lê mensagens. Ela não escreve, apaga nem modera o chat.</div>
</section>
</main>
<script>
const el = id => document.getElementById(id);
let lastSequence = 0;
let busy = false;
function showNotice(text){el("notice").textContent=text;}
function setStatus(status, detail){
  const names={
    idle:"Desconectado",starting:"Preparando a conexão",connecting:"Conectando ao YouTube",
    connected:"Lendo comentários",reconnecting:"Tentando reconectar",stopped:"Leitura parada",
    ended:"A transmissão terminou",error:"A conexão teve um problema"
  };
  el("statusText").textContent=names[status]||"Verificando conexão";
  el("status").className="status"+(status==="connected"?" live":"")+(status==="error"?" bad":"");
  const active=["starting","connecting","connected","reconnecting"].includes(status);
  el("connectBtn").disabled=active;
  el("stopBtn").disabled=!active;
  if(detail) showNotice(detail);
}
function addMessage(message){
  const chat=el("chat");
  const empty=chat.querySelector(".empty");
  if(empty) empty.remove();
  const card=document.createElement("div");
  card.className="message";
  const author=document.createElement("div");
  author.className="author";
  author.textContent=message.author||"Pessoa sem nome";
  const text=document.createElement("div");
  text.className="messageText";
  text.textContent=message.text||"(mensagem sem texto)";
  card.append(author,text);
  chat.append(card);
  while(chat.children.length>200) chat.removeChild(chat.firstChild);
  chat.scrollTop=chat.scrollHeight;
}
async function refresh(){
  if(busy) return;
  busy=true;
  try{
    const statusResponse=await fetch("/api/status");
    const status=await statusResponse.json();
    setStatus(status.status||"idle",status.status_detail||"");
    el("liveTitle").textContent=status.title||"Nenhuma transmissão selecionada";
    el("liveChannel").textContent=status.channel_title?("Canal: "+status.channel_title):"";
    el("received").textContent=status.messages_received??0;
    el("waiting").textContent=status.messages_waiting??0;
    el("dropped").textContent=status.messages_dropped??0;
    const response=await fetch("/api/messages?after="+lastSequence);
    const data=await response.json();
    for(const message of (data.messages||[])){
      addMessage(message);
      lastSequence=Math.max(lastSequence,Number(message.sequence)||0);
    }
  }catch(error){
    showNotice("Não consegui falar com o painel local. Atualize a página.");
  }finally{busy=false;}
}
el("connectBtn").addEventListener("click",async()=>{
  const videoUrl=el("videoUrl").value.trim();
  if(!videoUrl){showNotice("Primeiro, cole o link da transmissão.");el("videoUrl").focus();return;}
  el("connectBtn").disabled=true;
  showNotice("Estamos tentando conectar ao YouTube...");
  el("chat").innerHTML='<div class="empty">Aguardando os primeiros comentários...</div>';
  lastSequence=0;
  try{
    const response=await fetch("/api/start",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({video_url:videoUrl})});
    const data=await response.json();
    if(!response.ok||!data.ok) throw new Error(data.error||"Não foi possível conectar.");
    showNotice("Pedido enviado! Estamos conectando à transmissão.");
    await refresh();
  }catch(error){showNotice(error.message||"Não foi possível conectar. Confira o link e tente novamente.");}
  finally{el("connectBtn").disabled=false;}
});
el("stopBtn").addEventListener("click",async()=>{
  el("stopBtn").disabled=true;
  try{
    const response=await fetch("/api/stop",{method:"POST"});
    const data=await response.json();
    showNotice(data.ok?"A leitura foi encerrada.":"Não foi possível parar a leitura.");
    await refresh();
  }catch(error){showNotice("Não consegui parar a leitura.");}
});
refresh();
setInterval(refresh,1000);
</script>
</body>
</html>"""
 
def _collect_messages() -> None:
    """Move mensagens da fila do leitor para a lista mostrada no navegador."""
    while True:
        state = manager.status()
        if state.get("status") in {"idle", "stopped", "ended", "error"}:
            time.sleep(0.3)
            continue
        try:
            message = manager.next_message(0.5)
        except RuntimeError:
            time.sleep(0.3)
            continue
        if message is not None:
            with messages_lock:
                messages.append(message)


class Handler(BaseHTTPRequestHandler):
    server_version = "YouTubeLiveChatLocalUI/1.0"

    def log_message(self, format: str, *args) -> None:
        # Não imprimir links, credenciais ou dados do chat no terminal.
        return

    def _send(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/status":
            state = manager.status()
            safe_state = {
                key: state.get(key)
                for key in (
                    "status", "status_detail", "title", "channel_title", "video_url",
                    "messages_received", "messages_waiting", "messages_dropped",
                    "reconnect_count", "last_message_at",
                )
            }
            self._send({"ok": True, **safe_state})
            return

        if parsed.path == "/api/messages":
            query = parse_qs(parsed.query)
            try:
                after = int(query.get("after", ["0"])[0])
            except (ValueError, TypeError):
                after = 0
            with messages_lock:
                fresh = [item for item in messages if int(item.get("sequence", 0)) > after]
            self._send({"ok": True, "messages": fresh})
            return

        self._send({"ok": False, "error": "Página não encontrada."}, 404)

    def do_POST(self) -> None:
        if self.path not in {"/api/start", "/api/stop"}:
            self._send({"ok": False, "error": "Ação não encontrada."}, 404)
            return

        if self.path == "/api/stop":
            try:
                result = manager.stop()
                self._send({"ok": True, "status": result.get("status", "stopped")})
            except Exception:
                self._send({"ok": False, "error": "Não foi possível encerrar a leitura."}, 500)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 16_384:
                self._send({"ok": False, "error": "Envie um link válido."}, 400)
                return
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            video_url = str(body.get("video_url", "")).strip()
            if not video_url:
                self._send({"ok": False, "error": "Cole o link da transmissão primeiro."}, 400)
                return
            with messages_lock:
                messages.clear()
            result = manager.start(video_url, include_recent_history=False)
            safe_result = {
                key: result.get(key)
                for key in ("status", "title", "channel_title", "video_url", "already_running")
            }
            self._send({"ok": True, **safe_result})
        except (ValueError, RuntimeError) as exc:
            self._send({"ok": False, "error": str(exc)}, 400)
        except Exception:
            self._send(
                {"ok": False, "error": "Não foi possível conectar. Confira o link e tente de novo."},
                500,
            )


def main() -> None:
    global collector_started
    if not collector_started:
        threading.Thread(target=_collect_messages, name="chat-ui-collector", daemon=True).start()
        collector_started = True

    host, port = "127.0.0.1", 8765
    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"Painel do chat aberto em {url}")
    print("Deixe esta janela aberta enquanto estiver usando o painel.")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPainel encerrado.")
    finally:
        manager.stop()
        server.server_close()


if __name__ == "__main__":
    main()
