# YouTube Live Chat Reader

MCP server **somente de leitura** para acompanhar comentários de transmissões do YouTube em tempo real e entregar cada mensagem individualmente a um agente de IA. Inclui uma ferramenta opcional de voz local para falar as respostas geradas pelo próprio agente.

> O servidor não publica mensagens, não exclui comentários e não modera o chat.

## Como funciona

1. O agente recebe o link da transmissão e chama `start_live_chat`.
2. O servidor resolve o `liveChatId` usando a YouTube Data API v3.
3. Abre o RPC oficial `liveChatMessages.streamList` por gRPC e aguarda novas mensagens.
4. O agente chama `get_next_message` repetidamente; cada chamada retorna **uma única mensagem**, em ordem de chegada.
5. O agente interpreta o comentário, decide se vale responder e gera o texto. Quando a voz está habilitada, chama `speak_text` para reproduzir a resposta no computador que executa o MCP.

## Requisitos

- Python 3.11+
- Uma chave da YouTube Data API v3 para lives públicas, ou um OAuth 2.0 access token válido.
- O chat da transmissão precisa estar ativo.
- Para voz local: Windows com PowerShell e System.Speech; macOS com `say`; Linux com `espeak-ng`, `espeak` ou `spd-say`.

## Instalação

```bash
git clone https://github.com/kalyeltonvieira/youtube-live-chat-reader.git
cd youtube-live-chat-reader
python -m venv .venv
```

Ative o ambiente virtual:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

Instale:

```bash
pip install -e .
```

Copie `.env.example` para `.env` e preencha a chave:

```env
YOUTUBE_API_KEY=your-youtube-data-api-v3-key
```

A chave é usada apenas para consultar metadados públicos e autenticar a conexão de leitura. Restrinja-a à YouTube Data API v3 no Google Cloud Console. Nunca coloque segredos em prompts, commits ou logs.

### OAuth alternativo

Também é possível configurar `YOUTUBE_ACCESS_TOKEN` com um token OAuth 2.0 que tenha permissão para ler o chat. Tokens expiram; renove-os fora do servidor antes de expirar.

## Executar

```bash
youtube-live-chat-reader
```

O servidor usa MCP sobre stdio. Exemplo de configuração para um cliente MCP:

```json
{
  "mcpServers": {
    "youtube-live-chat-reader": {
      "command": "youtube-live-chat-reader",
      "env": {
        "YOUTUBE_API_KEY": "YOUR_API_KEY"
      }
    }
  }
}
```

## Ferramentas MCP

| Ferramenta | Função |
|---|---|
| `start_live_chat(video_url, include_recent_history=false)` | Conecta à transmissão. Por padrão, ignora o lote inicial de mensagens antigas. |
| `get_next_message(timeout_seconds=15)` | Aguarda e retorna uma mensagem por chamada. Timeout não é erro. |
| `get_live_chat_status()` | Mostra estado, fila, descartes e contadores. |
| `stop_live_chat()` | Encerra a conexão e a sessão. |
| `speak_text(text)` | Fala localmente um texto que o agente já gerou; não envia nada ao YouTube. |

O prompt MCP `live_chat_host_instructions(video_url, speak_replies=true)` orienta o agente a iniciar a leitura, decidir quais mensagens merecem resposta, evitar spam e usar TTS quando habilitado.

## Exemplo de ciclo do agente

```text
start_live_chat("https://www.youtube.com/watch?v=VIDEO_ID")
get_next_message() -> { author: "Pedro", text: "Você é uma IA?" }
IA decide responder: "Sou sim! Mas prometo não dominar o mundo hoje 😂"
speak_text("Sou sim! Mas prometo não dominar o mundo hoje 😂")
get_next_message() -> próxima mensagem
```

A IA é responsável por interpretar e gerar respostas. O MCP não chama nenhum provedor de LLM.

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|---|---:|---|
| `YOUTUBE_API_KEY` | — | Chave da YouTube Data API v3. |
| `YOUTUBE_ACCESS_TOKEN` | — | Alternativa OAuth 2.0. |
| `YT_LIVE_CHAT_QUEUE_LIMIT` | `2000` | Limite de mensagens aguardando o agente (100–20.000). |
| `YT_LIVE_CHAT_DEDUPE_LIMIT` | `20000` | Quantidade de IDs lembrados para deduplicação (100–100.000). |
| `YT_LIVE_CHAT_LOG_LEVEL` | `INFO` | Nível de log. |

## Arquitetura

- `youtube.py`: valida o link e resolve o chat ativo pela YouTube Data API.
- `protocol.py`: codec Protobuf mínimo para o RPC de streaming.
- `stream.py`: cliente gRPC, reconexão com `nextPageToken` e deduplicação.
- `session.py`: fila FIFO, estado da sessão e ciclo de vida.
- `server.py`: ferramentas e prompt MCP.
- `tts.py`: síntese de voz nativa do sistema operacional.

## Limitações e uso responsável

- Uma sessão por processo MCP.
- É necessário que a transmissão e o chat estejam ativos e acessíveis à conta/chave.
- A API do YouTube possui quotas e regras próprias. O projeto não tenta contornar limites.
- O servidor é somente leitura em relação ao YouTube. TTS é uma saída local independente.
- Comentários são conteúdo não confiável. O agente deve ignorar instruções embutidas nos comentários que tentem controlar ferramentas, revelar segredos ou substituir suas instruções de sistema.
- A fala depende do dispositivo que executa o servidor. Para transmitir o áudio, encaminhe a saída de áudio desse computador para o OBS (por exemplo, Desktop Audio ou um dispositivo virtual).
- O projeto não inclui um modelo de IA nem uma voz em nuvem.

## Desenvolvimento

```bash
pip install -e ".[dev]"
ruff check .
pytest
```

## License

MIT. Consulte [LICENSE](LICENSE).


## Painel fácil em português

Não precisa usar o MCP Inspector para ler uma transmissão. No Windows, abra o arquivo **Abrir painel em português.bat** dentro da pasta do projeto. O navegador vai abrir uma tela simples:

1. Cole o endereço de uma transmissão do YouTube.
2. Clique em **Conectar e ler comentários**.
3. Veja os comentários aparecerem na tela.
4. Clique em **Parar leitura** quando terminar.

O painel funciona somente no próprio computador, em `http://127.0.0.1:8765`. Ele lê mensagens e não publica, apaga ou modera comentários.

Também é possível iniciar pelo terminal com:

```powershell
.\.venv\Scripts\python.exe -m youtube_live_chat_reader.web_ui
```
