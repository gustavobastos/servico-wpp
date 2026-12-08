# Especificação Técnica de Integração para Agentes de IA
## Gateway Local WhatsApp (Evolution API Bare-Metal)

> **Público-alvo:** Modelos de Linguagem (LLMs), Agentes Autônomos de IA e Desenvolvedores de Sistemas Integradores.
> **Versão do Gateway:** Evolution API v2.3.7 (Bare-metal) + Wrapper Python v1.0.
> **Última Atualização:** 2026-11-22.

---

## 1. Visão Geral da Arquitetura

O sistema opera localmente em modo bare-metal (sem Docker) gerenciado por PM2, vinculando todos os sockets exclusivamente à interface loopback `127.0.0.1`.

```
                    ┌────────────────────────────────────────────────────────┐
                    │                   MÁQUINA LOCAL (127.0.0.1)             │
                    │                                                        │
                    │   ┌────────────────┐         ┌──────────────────────┐  │
                    │   │ Agente de IA   │ ──────> │ Evolution API (v2)  │  │
                    │   │ (Consumidor)   │         │ Porta: 28080 (REST)  │  │
                    │   └────────────────┘         └──────────┬───────────┘  │
                    │          ▲                              │              │
                    │          │                              │ Disparo      │
                    │          │                              ▼ Webhook      │
                    │   ┌──────┴─────────┐         ┌──────────────────────┐  │
                    │   │ Fila / Handler │ <────── │ Servidor Webhook     │  │
                    │   │ de Eventos     │         │ Porta: 28090 (HTTP)   │  │
                    │   └────────────────┘         └──────────────────────┘  │
                    └────────────────────────────────────────────────────────┘
```

### Parâmetros Globais de Rede e Autenticação

| Parâmetro | Valor / Padrão | Descrição |
| :--- | :--- | :--- |
| **Evolution API Base URL** | `http://127.0.0.1:28080` | Endpoint REST para envio e controle |
| **Instância Padrão** | `pessoal` | Nome da sessão do WhatsApp pareada |
| **Header de Autenticação** | `apikey: <AUTHENTICATION_API_KEY>` | Chave hexadecimal de 32 bytes gerada criptograficamente |
| **Localização do Segredo** | `.env` na raiz do projeto | Variável `AUTHENTICATION_API_KEY` |
| **Webhook Receiver URL** | `http://127.0.0.1:28090/webhook` | Endpoint HTTP de recepção de eventos |
| **Webhook Healthcheck** | `http://127.0.0.1:28090/health` | Verificação de disponibilidade do receptor |

---

## 2. Caminho 1: Envio de Mensagens (Outbound Flow)

O envio de mensagens é síncrono via API REST HTTP ou através da biblioteca Python em `client/whatsapp_client.py`.

### 2.1. Regras Mandatórias para Agentes de IA

1. **Higienização de Números Brasileiros:**
   - O WhatsApp exige o formato internacional sem caracteres especiais: `55 + DDD (2 dígitos) + Número (8 ou 9 dígitos)`. Exemplo: `5511987654321`.
   - O agente **NUNCA** deve enviar pontuações (`-`, `(`, `)`, espaços) ou o prefixo `+`.
   - O sanitizador nativo valida se o DDD pertence à faixa oficial da Anatel (11 a 99).
2. **Prevenção Anti-Ban (Jitter Delay Obrigatório):**
   - Ao enviar mensagens em lote (bulk), o agente **DEVE OBRIGATORIAMENTE** aguardar uma pausa pseudoaleatória entre **5.0 e 15.0 segundos** entre cada disparo.
   - Disparar em rajada (*burst*) sem delay causará banimento temporário ou permanente do número pelo WhatsApp.
3. **Tratamento de Estado da Instância:**
   - Antes de tentar despachar, garanta que a instância esteja com status `open`. Se a API retornar código HTTP 400 com `Instance not connected`, o agente deve suspender novos envios e alertar o operador humano para religar/reparear a sessão.

---

### 2.2. Especificação da API REST (HTTP)

#### Endpoint de Disparo de Texto
- **Método:** `POST`
- **URL:** `http://127.0.0.1:28080/message/sendText/{instance}`
- **Headers:**
  ```http
  Content-Type: application/json
  apikey: <AUTHENTICATION_API_KEY>
  ```

#### Payload de Requisição (JSON Schema)
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "properties": {
    "number": {
      "type": "string",
      "description": "Número do destinatário no padrão 55 + DDD + dígitos (ex: 5511987654321)",
      "pattern": "^55[1-9]{2}9?[0-9]{8}$"
    },
    "text": {
      "type": "string",
      "description": "Texto em formato Markdown ou texto puro a ser enviado",
      "minLength": 1
    }
  },
  "required": ["number", "text"],
  "additionalProperties": false
}
```

#### Exemplo de Requisição cURL
```bash
curl -X POST http://127.0.0.1:28080/message/sendText/pessoal \
  -H "apikey: $AUTHENTICATION_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "number": "5511987654321",
    "text": "Olá! Sua solicitação foi processada com sucesso."
  }'
```

#### Respostas do Servidor

##### Sucesso (HTTP 200 / 201):
```json
{
  "key": {
    "remoteJid": "5511987654321@s.whatsapp.net",
    "fromMe": true,
    "id": "BAE59F2D304B76C1"
  },
  "message": {
    "conversation": "Olá! Sua solicitação foi processada com sucesso."
  },
  "messageTimestamp": 1700683200,
  "status": "PENDING"
}
```

##### Erro de Instância Desconectada (HTTP 400):
```json
{
  "status": 400,
  "error": "Bad Request",
  "response": {
    "message": ["Instance not connected"]
  }
}
```

##### Erro de Não Autorizado (HTTP 401):
```json
{
  "status": 401,
  "error": "Unauthorized",
  "response": {
    "message": "Unauthorized"
  }
}
```

---

### 2.3. Consumo via Wrapper Python (`WhatsAppClient`)

A forma recomendada para agentes executando em Python é utilizar o módulo `client.whatsapp_client.WhatsAppClient`.

#### Envio Individual:
```python
from client.whatsapp_client import WhatsAppClient

# Inicializa o cliente (lê automaticamente AUTHENTICATION_API_KEY do .env)
client = WhatsAppClient(base_url="http://127.0.0.1:28080", instance="pessoal")

try:
    # O método send_text aplica validação e sanitização automática do número
    resposta = client.send_text(
        to="(11) 98765-4321",
        text="Notificação automática gerada pela IA."
    )
    print("Mensagem enviada com sucesso:", resposta["key"]["id"])
except ValueError as val_err:
    print("Número inválido fornecido:", val_err)
except RuntimeError as api_err:
    print("Falha ao comunicar com Evolution API:", api_err)
```

#### Envio em Lote com Anti-Ban Jitter:
```python
from client.whatsapp_client import WhatsAppClient

client = WhatsAppClient()

lote = [
    {"to": "11987654321", "text": "Mensagem 1"},
    {"to": "21987654321", "text": "Mensagem 2"},
    {"to": "31987654321", "text": "Mensagem 3"}
]

# Dispara sequencialmente injetando pausa aleatória uniforme entre min_delay e max_delay
relatorio = client.send_bulk(lote, min_delay=5.0, max_delay=15.0)

for item in relatorio:
    if item["status"] == "sent":
        print(f"Sucesso: {item['recipient']} no timestamp {item['timestamp']}")
    else:
        print(f"Falha: {item['recipient']} - Erro: {item['error']}")
```

---

## 3. Caminho 2: Recepção de Mensagens (Inbound Flow & Webhooks)

A recepção é baseada em eventos via HTTP POST (Webhook) despachados pela Evolution API assim que chegam novos pacotes da rede do WhatsApp.

### 3.1. Registro do Webhook na API

Para que a Evolution API comece a encaminhar as mensagens recebidas para o receptor local:

#### Via Python:
```python
from client.whatsapp_client import WhatsAppClient

client = WhatsAppClient()
client.set_webhook(
    webhook_url="http://127.0.0.1:28090/webhook",
    enabled=True,
    events=[
        "MESSAGES_UPSERT",       # Novas mensagens recebidas ou enviadas
        "SEND_MESSAGE",         # Confirmação de mensagem despachada
        "MESSAGES_UPDATE",       # Atualizações de status (RECEBIDA, LIDA)
        "CONNECTION_UPDATE"     # Estado da conexão da sessão
    ]
)
```

#### Via Chamada HTTP REST Direta:
- **POST** `http://127.0.0.1:28080/webhook/set/pessoal`
- **Headers:** `apikey: <AUTHENTICATION_API_KEY>`, `Content-Type: application/json`
- **Body:**
```json
{
  "webhook": {
    "enabled": true,
    "url": "http://127.0.0.1:28090/webhook",
    "byEvents": false,
    "base64": false,
    "events": [
      "MESSAGES_UPSERT",
      "SEND_MESSAGE",
      "CONNECTION_UPDATE",
      "MESSAGES_UPDATE"
    ]
  }
}
```

---

### 3.2. Estrutura do Payload Recebido (`MESSAGES_UPSERT`)

Quando um contato envia uma mensagem, a Evolution API dispara um POST para o receptor contendo a seguinte estrutura JSON:

```json
{
  "event": "messages.upsert",
  "instance": "pessoal",
  "data": {
    "key": {
      "remoteJid": "5511987654321@s.whatsapp.net",
      "fromMe": false,
      "id": "3EB0483840E7A6E3F291"
    },
    "pushName": "João Silva",
    "message": {
      "conversation": "Olá, gostaria de saber o status do meu pedido."
    },
    "messageType": "conversation",
    "messageTimestamp": 1700683410
  },
  "destination": "http://127.0.0.1:28090/webhook",
  "date_time": "2026-11-22T17:09:00.000Z",
  "sender": "5511987654321@s.whatsapp.net"
}
```

---

### 3.3. Algoritmo Decisório para a IA no Processamento de Webhook

Ao receber um payload no webhook, o agente de IA **DEVE** seguir este fluxo estrito:

```mermaid
flowchart TD
    A[Recebe Evento POST] --> B{event == 'messages.upsert'?}
    B -- Não --> C[Logar ou ignorar eventos secundários]
    B -- Sim --> D{data.key.fromMe == true?}
    D -- Sim --> E[DESCARTAR: Mensagem enviada pelo próprio Gateway - Previne loop infinito]
    D -- Não --> F{remoteJid termina em '@g.us'?}
    F -- Sim --> G[Mensagem de Grupo: Tratar se grupo for suportado]
    F -- Não --> H[Extrair Telefone: remoteJid.split('@')[0]]
    H --> I[Extrair Conteúdo de Texto da Mensagem]
    I --> J{Texto não vazio?}
    J -- Não --> K[Ignorar ou tratar mídia se aplicável]
    J -- Sim --> L[Processar com Modelo de Linguagem / IA]
    L --> M[Enviar Resposta via client.send_text]
```

#### Regras Críticas de Parsing:
1. **Filtro Anti-Looping (`fromMe`):**
   - Se `data.key.fromMe == true`, a mensagem se originou do próprio bot/número. **IGNORE IMEDIATAMENTE**. Nunca responda a mensagens com `fromMe == true`.
2. **Extração de Conteúdo de Texto:**
   O texto pode estar encapsulado em diferentes chaves dependendo do tipo da mensagem no WhatsApp:
   ```python
   def extract_text_from_message(msg_payload: dict) -> str:
       message = msg_payload.get("data", {}).get("message", {})
       if not isinstance(message, dict):
           return ""
       
       # 1. Mensagem de texto simples
       if "conversation" in message and message["conversation"]:
           return message["conversation"]
       
       # 2. Mensagem longa ou com citação / preview de link
       if "extendedTextMessage" in message and isinstance(message["extendedTextMessage"], dict):
           return message["extendedTextMessage"].get("text", "")
       
       # 3. Legenda de imagem
       if "imageMessage" in message and isinstance(message["imageMessage"], dict):
           return message["imageMessage"].get("caption", "")
       
       # 4. Legenda de vídeo
       if "videoMessage" in message and isinstance(message["videoMessage"], dict):
           return message["videoMessage"].get("caption", "")
       
       return ""
   ```
3. **Extração do Remetente (`remoteJid`):**
   - Para chats individuais: `remoteJid` tem o formato `5511987654321@s.whatsapp.net`. O número do telefone limpo é obtido com `remoteJid.split("@")[0]`.
   - Para grupos: `remoteJid` termina em `@g.us` e o remetente real pode constar no campo `participant`.

---

## 4. Arquitetura de Conversação Completa (Bot / Loop Agêntico)

Abaixo está o padrão arquitetural completo para uma IA implementar um loop bidirecional de atendimento reativo:

```python
"""
Exemplo de Serviço Reativo de IA com WhatsApp Gateway.
Executa o Webhook Receiver na porta 28090 e responde mensagens recebidas.
"""

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from client.whatsapp_client import WhatsAppClient

# Inicializa o cliente de envio
whatsapp = WhatsAppClient(base_url="http://127.0.0.1:28080", instance="pessoal")

def generate_ai_response(user_text: str, sender_name: str) -> str:
    """
    Ponto de conexão com seu provedor de LLM (ex: Gemini, OpenAI, Claude).
    """
    # Lógica de prompt e inferência da IA
    return f"Olá {sender_name}! Sou um assistente de IA. Recebi sua mensagem: '{user_text}'"

class AIWebhookHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status": "ready"}')
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)
        payload = json.loads(body.decode("utf-8"))

        event = payload.get("event", "")
        data = payload.get("data", {})
        key = data.get("key", {})

        # 1. Filtrar apenas eventos de mensagens recebidas
        if event.lower() in ("messages.upsert", "messages_upsert"):
            # 2. Ignorar mensagens enviadas por nós mesmos
            if key.get("fromMe") is False:
                remote_jid = key.get("remoteJid", "")
                
                # Ignorar grupos se seu bot for apenas 1-a-1
                if not remote_jid.endswith("@g.us"):
                    phone_number = remote_jid.split("@")[0]
                    push_name = data.get("pushName", "Cliente")
                    
                    # 3. Extrair texto
                    msg_obj = data.get("message", {})
                    user_text = (
                        msg_obj.get("conversation") 
                        or msg_obj.get("extendedTextMessage", {}).get("text")
                        or ""
                    )

                    if user_text.strip():
                        # 4. Chamar LLM / Raciocínio
                        reply = generate_ai_response(user_text, push_name)
                        
                        # 5. Despachar resposta
                        whatsapp.send_text(to=phone_number, text=reply)

        # Responder 200 OK imediatamente para a Evolution API não reenviar
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status": "PROCESSED"}')

def run_agent_service():
    # 1. Configurar webhook na API
    whatsapp.set_webhook("http://127.0.0.1:28090/webhook", enabled=True)
    
    # 2. Iniciar servidor de escuta
    server = ThreadingHTTPServer(("127.0.0.1", 28090), AIWebhookHandler)
    print("Agente de IA ouvindo webhooks em http://127.0.0.1:28090/webhook...")
    server.serve_forever()

if __name__ == "__main__":
    run_agent_service()
```

---

## 5. Eventos Auxiliares de Ciclo de Vida

Além de `MESSAGES_UPSERT`, a IA pode assinar eventos adicionais para monitoramento:

### 5.1. `CONNECTION_UPDATE`
Informa mudanças na conexão do WhatsApp.
- `data.state == "open"`: Conectado e pronto para transmitir.
- `data.state == "close"`: Conexão caiu. A API tentará reconectar ou exigirá novo QR Code.
- `data.state == "connecting"`: Handshake em andamento.

### 5.2. `MESSAGES_UPDATE`
Informa mudanças na entrega e confirmação de leitura.
- `data.status`:
  - `SERVER_ACK`: Recebido pelo servidor do WhatsApp.
  - `DELIVERY_ACK`: Entregue no aparelho do contato (dois tracinhos cinzas).
  - `READ`: Lido pelo contato (dois tracinhos azuis).
  - `PLAYED`: Áudio reproduzido.

---

## 6. Checklist de Segurança e Resiliência para a IA

- [ ] **Loopback Obrigatório:** Nunca altere `SERVER_HOST` para `0.0.0.0`. Todo o tráfego deve permanecer em `127.0.0.1`.
- [ ] **Proteção de Segredo:** Nunca imprima em logs abertos ou exponha a `AUTHENTICATION_API_KEY`.
- [ ] **Tratamento de Exceções HTTP:** Trate falhas de rede (`ConnectionRefusedError`, `Timeout`) com retry exponencial simples (máx 3 tentativas).
- [ ] **Verificação de Healthcheck:** Antes de iniciar fluxos críticos, faça `GET /health` no Webhook Receiver e valide se o processo PM2 `evolution-api` está `online`.
- [ ] **Timeout Adequado:** Defina timeouts de 15 segundos em todas as requisições HTTP para a API para não prender threads do agente em caso de latência no banco embutido.
