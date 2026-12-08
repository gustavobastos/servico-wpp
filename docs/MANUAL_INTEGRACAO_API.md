# Manual de Integração e Referência da API WhatsApp
## Gateway Local WhatsApp (Evolution API Bare-Metal)

Este documento fornece as diretrizes técnicas, arquitetura de comunicação, referência completa de endpoints e exemplos de código para integrar qualquer aplicação externa ao gateway local de WhatsApp.

---

## 1. Visão Geral da Arquitetura

O sistema opera localmente em modo bare-metal (sem Docker) gerenciado por PM2. Por motivos de segurança, todos os serviços são vinculados exclusivamente à interface de loopback local (`127.0.0.1`), garantindo isolamento total contra acessos externos da rede local ou internet.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                          MÁQUINA LOCAL (127.0.0.1)                              │
│                                                                                 │
│   ┌────────────────────────┐                   ┌────────────────────────────┐   │
│   │   Sua Aplicação        │ ──(Envio REST)──> │  Evolution API (v2)        │   │
│   │ (Node, Python, PHP, etc)                   │  Porta: 28080              │   │
│   └────────────────────────┘                   └─────────────┬──────────────┘   │
│               ▲                                              │                  │
│               │                                              │ POST Eventos     │
│               │                                              ▼                  │
│               │        ┌────────────────────────┐      ┌────────────────────┐   │
│               └─────── │ Fila / Processamento   │ <─── │ Receptor Webhook   │   │
│                        │ Interno do seu App     │      │ Porta: 28090       │   │
│                        └────────────────────────┘      └────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### Portas e Serviços em Execução

| Serviço | Host | Porta | Protocolo | Descrição |
| :--- | :--- | :--- | :--- | :--- |
| **Evolution API** | `127.0.0.1` | **28080** | HTTP REST | API principal para envio de mensagens, gerenciamento de instâncias e sessões. |
| **Webhook Receiver** | `127.0.0.1` | **28090** | HTTP | Servidor receptor para captura de mensagens recebidas e status de entrega. |
| **PostgreSQL Embutido** | `127.0.0.1` | **5433** | TCP | Banco de dados local embutido para persistência das sessões e dados do WhatsApp. |

---

## 2. Autenticação e Configuração

Todas as chamadas para a **Evolution API (porta 28080)** exigem autenticação via Header HTTP com a chave mestre definida no arquivo `.env`.

### Headers Obrigatórios

```http
Content-Type: application/json
apikey: <AUTHENTICATION_API_KEY>
```

> **Onde encontrar a chave:** No arquivo `.env` na raiz do projeto (`AUTHENTICATION_API_KEY`). Trata-se de uma chave hexadecimal criptograficamente segura de 32 bytes (64 caracteres).

### Nome da Instância

- A instância padrão configurada no gateway é: `pessoal`
- Os endpoints de ação utilizam o nome da instância no caminho da URL (ex: `/message/sendText/pessoal`).

---

## 3. Endpoints REST da Evolution API (Porta 28080)

### 3.1. Verificar Estado da Conexão
Permite saber se o WhatsApp está conectado e pronto para envio.

- **Método:** `GET`
- **URL:** `http://127.0.0.1:28080/instance/connectionState/pessoal`
- **Headers:** `apikey: <SUA_CHAVE>`
- **Resposta Sucesso (`200 OK`):**
```json
{
  "instance": {
    "instanceName": "pessoal",
    "state": "open"
  }
}
```
*Estados possíveis:* `open` (conectado), `connecting` (conectando), `close` (desconectado).

---

### 3.2. Conectar / Obter QR Code
Caso a instância esteja desconectada, este endpoint inicia o pareamento e retorna o QR Code em Base64.

- **Método:** `GET`
- **URL:** `http://127.0.0.1:28080/instance/connect/pessoal`
- **Headers:** `apikey: <SUA_CHAVE>`
- **Resposta Sucesso (`200 OK`):**
```json
{
  "pairingCode": null,
  "code": "2@q1w2e3r4t5...",
  "base64": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA...",
  "count": 1
}
```

---

### 3.3. Envio de Mensagem de Texto
Endpoint principal para disparar mensagens de texto.

- **Método:** `POST`
- **URL:** `http://127.0.0.1:28080/message/sendText/pessoal`
- **Headers:**
  ```http
  Content-Type: application/json
  apikey: <SUA_CHAVE>
  ```
- **Corpo da Requisição (JSON):**
```json
{
  "number": "5511987654321",
  "text": "Olá! Esta é uma mensagem de teste enviada pela aplicação integrada."
}
```

- **Resposta Sucesso (`201 Created`):**
```json
{
  "key": {
    "remoteJid": "5511987654321@s.whatsapp.net",
    "fromMe": true,
    "id": "BAE59A8356E7"
  },
  "message": {
    "conversation": "Olá! Esta é uma mensagem de teste enviada pela aplicação integrada."
  },
  "messageTimestamp": 1700683000,
  "status": "PENDING"
}
```

- **Respostas de Erro Comuns:**
  - `400 Bad Request`: Instância não conectada (`{"error": "Instance not connected"}`) ou número inválido.
  - `401 Unauthorized`: Header `apikey` ausente ou incorreto.

---

### 3.4. Configurar Destino de Webhook
Configura a Evolution API para enviar eventos em tempo real para um receptor HTTP.

- **Método:** `POST`
- **URL:** `http://127.0.0.1:28080/webhook/set/pessoal`
- **Headers:**
  ```http
  Content-Type: application/json
  apikey: <SUA_CHAVE>
  ```
- **Corpo da Requisição (JSON):**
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
> **Nota de Integração:** Se a sua aplicação tiver seu próprio servidor HTTP escutando (por exemplo, na porta 3000 ou 8000), você pode apontar o webhook diretamente para a sua URL interna: `http://127.0.0.1:3000/api/whatsapp-webhook`.

---

### 3.5. Consultar Configuração Atual de Webhook
- **Método:** `GET`
- **URL:** `http://127.0.0.1:28080/webhook/find/pessoal`
- **Headers:** `apikey: <SUA_CHAVE>`

---

## 4. Receptor de Webhooks (Porta 28090)

O projeto inclui um receptor daemon nativo em Python (`client/webhook_server.py`) que escuta na porta **28090**.

### 4.1. Endpoints do Webhook Server

#### Healthcheck
- **Método:** `GET`
- **URL:** `http://127.0.0.1:28090/health`
- **Resposta:**
```json
{
  "status": "healthy",
  "service": "webhook_server"
}
```

#### Recepção de Eventos
- **Método:** `POST`
- **URL:** `http://127.0.0.1:28090/webhook`
- **Payload Recebido:** JSON enviado automaticamente pela Evolution API contendo `event`, `instance` e `data`.
- **Logs:** Todos os eventos recebidos são formatados e gravados em `logs/webhook.log`.

---

### 4.2. Estrutura dos Eventos Recebidos

#### Evento: `messages.upsert` (Nova Mensagem Recebida)
Emitido quando um contato envia uma mensagem para o seu número:
```json
{
  "event": "messages.upsert",
  "instance": "pessoal",
  "data": {
    "key": {
      "remoteJid": "5511987654321@s.whatsapp.net",
      "fromMe": false,
      "id": "3EB0C8B1B85D3D"
    },
    "pushName": "João Silva",
    "message": {
      "conversation": "Olá, gostaria de saber o status do meu pedido."
    },
    "messageType": "conversation",
    "messageTimestamp": 1700683100
  }
}
```

*Como extrair os dados na sua aplicação:*
- **Número do Remetente:** `data.key.remoteJid.replace("@s.whatsapp.net", "")`
- **Nome do Contato:** `data.pushName`
- **Texto da Mensagem:** `data.message.conversation` ou `data.message.extendedTextMessage.text`
- **Direção da Mensagem:** `data.key.fromMe` (`false` = recebida do cliente, `true` = enviada por você)

#### Evento: `messages.update` (Confirmação de Entrega / Leitura)
Emitido quando o status de uma mensagem enviada é atualizado:
```json
{
  "event": "messages.update",
  "instance": "pessoal",
  "data": {
    "id": "BAE59A8356E7",
    "remoteJid": "5511987654321@s.whatsapp.net",
    "status": "READ"
  }
}
```
*Status possíveis:* `DELIVERY_ACK` (entregue no aparelho - dois risquinhos cinzas), `READ` (lida - dois risquinhos azuis).

#### Evento: `connection.update` (Estado da Conexão)
Emitido quando a sessão do WhatsApp muda de estado:
```json
{
  "event": "connection.update",
  "instance": "pessoal",
  "data": {
    "state": "open",
    "statusReason": 200
  }
}
```

---

## 5. Regras Críticas de Negócio e Boas Práticas

### 5.1. Higienização de Números Brasileiros
O WhatsApp exige estritamente o formato numérico internacional sem caracteres especiais.
- **Formato correto:** `55` + DDD (2 dígitos) + Número (8 ou 9 dígitos). Exemplo: `5511987654321`.
- **Regras:**
  1. Remover todos os caracteres não numéricos (`-`, `(`, `)`, espaços, `+`).
  2. Se o número possuir 10 ou 11 dígitos, validar o DDD (faixa 11 a 99) e adicionar o prefixo `55`.
  3. Se o número possuir 12 ou 13 dígitos, validar se inicia com `55` e se o DDD subsequente é válido.

### 5.2. Prevenção Anti-Ban (Jitter Delay Obrigatório)
- Se a sua aplicação enviar mensagens em lote (disparo para múltiplos destinatários), **NUNCA faça disparos simultâneos ou em rajada sem intervalo**.
- **Regra obrigatória:** Insira um delay aleatório entre **5.0 e 15.0 segundos** entre cada mensagem enviada.
- Isso simula o comportamento humano e evita bloqueios temporários ou permanentes da linha pela Meta.

---

## 6. Exemplos Práticos de Código para Integração

### Exemplo 1: Em Python (utilizando o Wrapper nativo do projeto)

O projeto já disponibiliza uma classe pronta em [client/whatsapp_client.py](file:///home/gustavo/projetos/servico-wpp/client/whatsapp_client.py) com sanitização automática e proteção anti-ban.

```python
from client.whatsapp_client import WhatsAppClient

# Inicializa o cliente lendo automaticamente a chave do arquivo .env
client = WhatsAppClient(base_url="http://127.0.0.1:28080", instance="pessoal")

# 1. Enviar mensagem individual (sanitização de número é automática)
resposta = client.send_text(
    to="(11) 98765-4321",
    text="Olá! Sua fatura mensal já está disponível para pagamento."
)
print("Mensagem enviada com sucesso:", resposta["key"]["id"])

# 2. Envio em lote com proteção Anti-Ban (jitter aleatório de 5s a 15s)
contatos = [
    {"to": "11987654321", "text": "Mensagem 1 para cliente A"},
    {"to": "21998765432", "text": "Mensagem 2 para cliente B"},
    {"to": "31988887777", "text": "Mensagem 3 para cliente C"},
]

resultados = client.send_bulk(contatos, min_delay=5.0, max_delay=15.0)
print(f"Total disparado: {len(resultados)}")
```

---

### Exemplo 2: Em Node.js / TypeScript (Fetch / Axios nativo)

Se sua outra aplicação for desenvolvida em Node.js:

```javascript
// servico_envio.js
const API_URL = 'http://127.0.0.1:28080';
const API_KEY = process.env.WHATSAPP_API_KEY || 'c0092202ff31e947131a058cd9dc656dac3e2c780a17d83292fcc2019893e726';
const INSTANCE = 'pessoal';

// Função para sanitizar números do Brasil
function sanitizarNumero(telefone) {
  const digitos = telefone.replace(/\D/g, '');
  if (digitos.length === 10 || digitos.length === 11) {
    return '55' + digitos;
  }
  if ((digitos.length === 12 || digitos.length === 13) && digitos.startsWith('55')) {
    return digitos;
  }
  throw new Error(`Número inválido: ${telefone}`);
}

// Função de envio de mensagem de texto
async function enviarMensagem(para, texto) {
  const numeroFormatado = sanitizarNumero(para);
  
  const response = await fetch(`${API_URL}/message/sendText/${INSTANCE}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'apikey': API_KEY
    },
    body: JSON.stringify({
      number: numeroFormatado,
      text: texto
    })
  });

  if (!response.ok) {
    const errorBody = await response.text();
    throw new Error(`Erro ao enviar WhatsApp (${response.status}): ${errorBody}`);
  }

  return await response.json();
}

// Exemplo de uso:
(async () => {
  try {
    const res = await enviarMensagem('11987654321', 'Olá via Node.js!');
    console.log('Mensagem despachada ID:', res.key.id);
  } catch (err) {
    console.error('Falha:', err.message);
  }
})();
```

---

### Exemplo 3: Criando um Receptor de Mensagens Recebidas em Express (Node.js)

Se a sua aplicação quiser receber as mensagens recebidas diretamente:

```javascript
// webhook_listener.js
const express = require('express');
const app = express();

app.use(express.json());

app.post('/webhook', (req, res) => {
  const { event, instance, data } = req.body;

  if (event === 'messages.upsert') {
    const isFromMe = data.key?.fromMe;
    const sender = data.key?.remoteJid?.replace('@s.whatsapp.net', '');
    const pushName = data.pushName;
    const messageText = data.message?.conversation || data.message?.extendedTextMessage?.text;

    if (!isFromMe && messageText) {
      console.log(`[Nova Mensagem] De: ${pushName} (${sender}) -> "${messageText}"`);
      // TODO: Disparar lógica da sua aplicação (ex: IA, bot de resposta, salvar em banco)
    }
  }

  res.status(200).json({ status: 'SUCCESS' });
});

// Inicia na porta 3000 (ou qualquer porta da sua escolha)
app.listen(3000, '127.0.0.1', () => {
  console.log('Servidor webhook escutando em http://127.0.0.1:3000/webhook');
});
```

> **Atenção:** Se usar sua própria porta para webhook (ex: 3000), lembre-se de configurar a Evolution API via `POST http://127.0.0.1:28080/webhook/set/pessoal` apontando `"url": "http://127.0.0.1:3000/webhook"`. Se preferir manter o padrão do projeto, use o servidor embutido na porta `28090`.

---

### Exemplo 4: Em cURL / Bash

```bash
# 1. Checar status da conexão
curl -s -X GET "http://127.0.0.1:28080/instance/connectionState/pessoal" \
     -H "apikey: c0092202ff31e947131a058cd9dc656dac3e2c780a17d83292fcc2019893e726"

# 2. Enviar mensagem de texto
curl -s -X POST "http://127.0.0.1:28080/message/sendText/pessoal" \
     -H "Content-Type: application/json" \
     -H "apikey: c0092202ff31e947131a058cd9dc656dac3e2c780a17d83292fcc2019893e726" \
     -d '{
       "number": "5511987654321",
       "text": "Mensagem de teste disparada via cURL."
     }'

# 3. Testar a saúde do servidor de webhook local (porta 28090)
curl -s -X GET "http://127.0.0.1:28090/health"
```

---

## 7. Comandos de Operação e Gestão dos Serviços

Para garantir que todos os serviços estejam ativos antes de iniciar a sua aplicação integradora:

```bash
# Verificar status dos serviços gerenciados por PM2 (Evolution API e DB)
pm2 status

# Iniciar ou reiniciar os serviços do gateway
pm2 start ecosystem.config.js
# ou
pm2 restart all

# Acompanhar logs em tempo real
pm2 logs

# Iniciar o servidor local de webhook (se não estiver rodando como serviço)
python3 client/webhook_server.py --port 28090

# Acompanhar logs de eventos recebidos no webhook
tail -f logs/webhook.log
```

---

## 8. Diagnóstico de Problemas Comuns

| Sintoma | Causa Mais Provável | Solução |
| :--- | :--- | :--- |
| `Connection refused` na porta 28080 | Evolution API parada no PM2 | Execute `pm2 restart evolution-api` e verifique `pm2 logs`. |
| `401 Unauthorized` | Header `apikey` incorreto ou ausente | Obtenha o valor exato de `AUTHENTICATION_API_KEY` no arquivo `.env`. |
| `Instance not connected` | WhatsApp desconectado no aparelho | Execute `python3 scripts/pair.py` e leia o QR Code gerado para restabelecer a sessão. |
| Webhooks não chegam na porta 28090 | Webhook receiver desligado ou URL desatualizada | Inicie o receptor com `python3 client/webhook_server.py --port 28090` e reconfirme a URL com `WhatsAppClient().set_webhook()`. |
