# Local WhatsApp Gateway (Evolution API Bare-Metal)

Gateway local, autohospedado e de baixo consumo de recursos para envio e recebimento programático de mensagens no WhatsApp via **Evolution API (v2.x)**, executado nativamente em Node.js (bare-metal) e gerenciado via PM2, com cliente Python integrado, proteção anti-ban e receptor de webhooks.

---

## 🎯 O que este projeto faz

Este projeto fornece uma infraestrutura pronta, segura e independente para integrar o WhatsApp a automações, scripts locais e sistemas internos, sem custos com APIs oficiais ou plataformas SaaS pagas.

- **Envio e Recebimento de Mensagens:** Permite disparar mensagens individuais, envios em massa e capturar eventos em tempo real via webhooks.
- **Proteção Anti-Ban:** Fila de disparos em lote com intervalo aleatório (*jitter*) configurável entre 5 e 15 segundos entre mensagens.
- **Sanitização de Números Brasileiros:** Validação rigorosa de DDDs e formatação automática para o padrão internacional (`55 + DDD + 8/9 dígitos`).
- **Execução Bare-Metal (Sem Docker):** Roda direto sobre o runtime Node.js LTS na máquina local, eliminando o overhead de memória e complexidade de contêineres Docker.
- **Banco de Dados Embutido (Zero Dependência Externa):** Utiliza um runner local com `embedded-postgres` ouvindo na porta `5433` com persistência em `./data/db`, dispensando servidores externos de PostgreSQL ou Redis.
- **Segurança Reforçada (Hardening):**
  - Servidor da API escuta **estritamente em `127.0.0.1:28080`** (loopback) e o webhook em `127.0.0.1:28090`.
  - Autenticação obrigatória por chave criptográfica forte de 32 bytes (64 hex), armazenada exclusivamente no arquivo `.env` (permissão `chmod 600`).
  - Restrição de CORS e proteção total de arquivos de sessão, credenciais e banco de dados via `.gitignore`.

---

## 🏗️ Arquitetura e Componentes

```
servico-wpp/
├── client/
│   ├── __init__.py           # Exportação do módulo Python
│   ├── whatsapp_client.py    # Cliente Python (envio individual, bulk, anti-ban, sanitização)
│   └── webhook_server.py     # Receptor local de webhooks (porta 28090, parsing de eventos)
├── docs/
│   ├── MANUAL_INTEGRACAO_API.md      # Manual completo de integração da API com outras aplicações
│   └── AI_AGENT_INTEGRATION_GUIDE.md # Especificação técnica para Agentes de IA e LLMs
├── evolution-api/            # Código-fonte da Evolution API (v2.3.7) compilado
│   ├── dist/main.js          # Ponto de entrada compilado da aplicação
│   └── .env                  # Configurações de runtime da API
├── scripts/
│   ├── embedded-db.js        # Gerenciador do PostgreSQL embutido (porta 5433)
│   └── pair.py               # Utilitário de pareamento via QR Code (terminal e qr.png)
├── tests/
│   ├── test_client.py        # Testes unitários do cliente e anti-ban jitter
│   └── test_webhook.py       # Testes unitários do servidor de webhooks
├── data/
│   └── db/                   # Dados locais do PostgreSQL (não versionados)
├── logs/                     # Logs de execução (PM2, API, DB e Webhook)
├── ecosystem.config.js       # Orquestração de processos via PM2
├── .env                      # Chave mestre de autenticação e variáveis raiz
├── package.json              # Dependências do orquestrador local
└── README.md                 # Este documento
```

---

## 🚀 Como Executar o Gateway

### Pré-requisitos

- **Node.js**: v20+ LTS
- **Python**: 3.10+ (com pacotes de `requirements.txt`)
- **PM2**: `npm install -g pm2` (recomendado para gerenciar os serviços em segundo plano)

---

### Instalação (Nova Máquina / Primeiro Setup)

1. **Clonar o repositório e a Evolution API (`v2.3.7`):**
```bash
git clone <URL_DO_REPOSITORIO>
cd servico-wpp

# Caso a pasta evolution-api esteja vazia (sem .gitmodules), clone a tag 2.3.7:
git clone --branch 2.3.7 --depth 1 https://github.com/EvolutionAPI/evolution-api.git evolution-api
```
*(Se já houver um `.env` dentro de `evolution-api/`, mova-o para `/tmp/evolution-api.env` antes do clone e restaure-o em seguida.)*

2. **Instalar dependências da raiz (Node.js e Python):**
```bash
npm install
pip install -r requirements.txt
# Em distribuições com PEP 668 (ex.: Ubuntu 24.04+), use:
# python3 -m pip install --break-system-packages -r requirements.txt
```

3. **Configurar as variáveis de ambiente:**
Garanta que os arquivos `.env` (raiz) e `evolution-api/.env` estejam preenchidos (usando `evolution-api/.env.example` como referência ou copiando de uma instância configurada) com permissão restrita (`chmod 600 .env evolution-api/.env`).

4. **Instalar dependências, gerar o Prisma e compilar a Evolution API (`dist/main.js`):**
```bash
cd evolution-api
npm install
npm run db:generate
npm run build
cd ..
```

---

### Opção 1: Início Rápido com PM2 (Recomendado)

O projeto inclui um arquivo de configuração unificado (`ecosystem.config.js`) que inicializa o banco embutido e a Evolution API simultaneamente:

```bash
# 1. Iniciar todos os serviços em segundo plano
pm2 start ecosystem.config.js

# 2. Verificar o status dos serviços
pm2 status

# 3. Visualizar os logs em tempo real
pm2 logs

# 4. Parar ou reiniciar os serviços
pm2 restart all
pm2 stop all
```

---

### Opção 2: Execução Manual dos Componentes

Caso prefira rodar os processos manualmente ou em terminais separados:

```bash
# Terminal 1: Iniciar o banco de dados embutido (porta 5433)
node scripts/embedded-db.js start

# Verificar status do banco
node scripts/embedded-db.js status

# Terminal 2: Iniciar a Evolution API
cd evolution-api
npm run start:prod
```

---

## 📱 Pareamento do WhatsApp (QR Code)

Após iniciar a Evolution API, conecte sua conta do WhatsApp escaneando o QR Code com o aplicativo no celular (**Dispositivos Conectados > Conectar um aparelho**):

```bash
# Executar o pareamento da instância padrão 'pessoal'
python3 scripts/pair.py --instance pessoal
```

- O QR Code será renderizado em modo texto diretamente no terminal.
- Uma cópia em imagem será salva como `qr.png` na raiz do projeto (removida automaticamente após o pareamento bem-sucedido).
- O script faz polling automático até que a conexão atinja o estado `open`.

> **Modo não-bloqueante (automação/testes):**
> ```bash
> python3 scripts/pair.py --instance pessoal --check-only
> ```

---

## 💡 Principais Casos de Uso

### Caso de Uso 1: Envio de Mensagem de Texto Individual

Envie mensagens simples diretamente via linha de comando (CLI) ou integrado em código Python:

#### Via Linha de Comando (CLI):
```bash
python3 client/whatsapp_client.py --to "11987654321" --message "Olá! Mensagem de teste do Gateway Local."
```

#### Via Código Python:
```python
from client.whatsapp_client import WhatsAppClient

# O cliente lê automaticamente a chave AUTHENTICATION_API_KEY do arquivo .env
client = WhatsAppClient(base_url="http://127.0.0.1:28080", instance="pessoal")

resposta = client.send_text(
    to="(11) 98765-4321",
    text="Olá! Sua solicitação foi recebida com sucesso."
)
print("Mensagem enviada:", resposta)
```

---

### Caso de Uso 2: Envio em Massa com Proteção Anti-Ban (Jitter)

Para evitar bloqueios pelo WhatsApp, o cliente implementa envio sequencial com pausas aleatórias (*jitter delay*) configuráveis (padrão: 5 a 15 segundos entre cada mensagem):

#### Via Linha de Comando com Arquivo JSON:
Crie um arquivo `disparos.json`:
```json
[
  {"to": "11987654321", "text": "Olá Maria, seu relatório já está pronto."},
  {"to": "21987654321", "text": "Olá João, sua fatura vence amanhã."},
  {"to": "31987654321", "text": "Olá Carlos, confirmação de agendamento."}
]
```

Dispare o lote especificando os intervalos mínimo e máximo em segundos:
```bash
python3 client/whatsapp_client.py --bulk-file disparos.json --min-delay 5 --max-delay 15
```

#### Via Código Python:
```python
from client.whatsapp_client import WhatsAppClient

client = WhatsAppClient()

lista_mensagens = [
    ("11987654321", "Olá Maria! Atualização importante."),
    ("21987654321", "Olá João! Lembrete do sistema."),
    ("31987654321", "Olá Carlos! Bem-vindo.")
]

# Dispara sequencialmente aplicando pausas entre 5s e 15s entre cada envio
relatorio = client.send_bulk(lista_mensagens, min_delay=5.0, max_delay=15.0)

for item in relatorio:
    print(f"Destinatário: {item['recipient']} | Status: {item['status']}")
```

---

### Caso de Uso 3: Sanitização e Validação Automática de Números Brasileiros

O módulo possui a função `sanitize_brazilian_number` que limpa caracteres não-numéricos, valida DDDs oficiais da Anatel e formata automaticamente para o padrão internacional:

```python
from client.whatsapp_client import sanitize_brazilian_number

# Formatos aceitos que são normalizados automaticamente:
sanitize_brazilian_number("(11) 98765-4321")   # -> '5511987654321'
sanitize_brazilian_number("11987654321")       # -> '5511987654321'
sanitize_brazilian_number("5511987654321")     # -> '5511987654321'
sanitize_brazilian_number("+55 (21) 9123-4567")# -> '552191234567'

# Dispara ValueError se o DDD for inválido ou o formato incorreto:
# sanitize_brazilian_number("00987654321") -> ValueError: Invalid Brazilian DDD
```

---

### Caso de Uso 4: Recepção de Mensagens e Captura de Respostas do Destinatário (Webhooks)

A solução é totalmente capaz de **capturar respostas enviadas pelos destinatários em tempo real** através do receptor local de webhooks integrado.

#### Como funciona a captura de respostas:
1. Quando um contato responde à sua mensagem no WhatsApp, a Evolution API emite imediatamente um evento HTTP POST `MESSAGES_UPSERT` para o servidor receptor local (`127.0.0.1:28090/webhook`).
2. O webhook analisa o payload e diferencia mensagens enviadas por você daquelas **recebidas de contatos externos** através da flag `fromMe`:
   - `data.key.fromMe == False`: **Resposta recebida do destinatário**.
   - `data.key.fromMe == True`: Mensagem disparada pelo seu próprio número.
3. O receptor extrai com precisão:
   - **Número do contato (`remoteJid`):** ex: `5511987654321@s.whatsapp.net`
   - **Nome do contato (`pushName`):** Nome do perfil do remetente
   - **Conteúdo da resposta (`text`):** Mensagem de texto direto (`conversation`), mensagens longas/citadas (`extendedTextMessage`) ou legendas de mídia
   - **Identificador e Timestamp:** `key.id` e `messageTimestamp` para rastreamento

---

#### Passo a Passo para Ativar a Captura de Respostas:

##### 1. Iniciar o Servidor Receptor de Webhook:
O servidor roda localmente na porta `28090` e grava todos os eventos formatados em `logs/webhook.log`:

```bash
python3 client/webhook_server.py --port 28090
```

> **Verificar se o receptor está ativo:**
> ```bash
> curl http://127.0.0.1:28090/health
> # Retorna: {"status": "healthy", "service": "webhook_server"}
> ```

##### 2. Registrar o Webhook na Evolution API:
Configure a instância do WhatsApp para encaminhar os eventos para o receptor local:

```python
from client.whatsapp_client import WhatsAppClient

client = WhatsAppClient(instance="pessoal")

# Registra os eventos de novas mensagens (recebidas e enviadas) e conexão
client.set_webhook(
    webhook_url="http://127.0.0.1:28090/webhook",
    enabled=True,
    events=["MESSAGES_UPSERT", "SEND_MESSAGE", "CONNECTION_UPDATE", "MESSAGES_UPDATE"]
)

# Consultar configuração atual
print(client.get_webhook())
```

##### 3. Acompanhar as Respostas Recebidas em Tempo Real:
Acompanhe os logs estruturados no terminal ou via arquivo:
```bash
tail -f logs/webhook.log
```
Exemplo de log registrado quando o destinatário responde:
```
2026-11-22 17:09:00 [INFO] [Webhook] Event 'messages.upsert' on instance 'pessoal': Msg ID: ABC123XYZ from Maria Silva (5511987654321@s.whatsapp.net) -> "Sim, confirmo o agendamento para amanhã!"
```

##### 4. Automação: Como Processar Respostas e Criar Respostas Automáticas (Chatbot)
Você pode processar as respostas dos clientes customizando o tratamento do payload em [client/webhook_server.py](file:///home/gustavo/projetos/servico-wpp/client/webhook_server.py):

```python
# Exemplo conceitual para responder automaticamente ao destinatário:
from client.whatsapp_client import WhatsAppClient

whatsapp = WhatsAppClient(instance="pessoal")

def on_message_received(sender_number: str, message_text: str, from_me: bool):
    # Ignora mensagens enviadas pelo próprio bot/usuário
    if from_me:
        return

    print(f"Resposta recebida de {sender_number}: {message_text}")

    # Exemplo: Lógica de chatbot ou resposta automática
    if "confirmar" in message_text.lower():
        whatsapp.send_text(sender_number, "Obrigado! Sua confirmação foi registrada.")
```

---

## 🔒 Testando a Conexão e Autenticação

Com o serviço rodando, teste a comunicação local via cURL:

```bash
# Obtenha a API Key gerada no arquivo .env
API_KEY=$(grep '^AUTHENTICATION_API_KEY=' .env | cut -d '=' -f2)

# Requisição autenticada (retorna status HTTP 200)
curl -s -o /dev/null -w "%{http_code}\n" -H "apikey: $API_KEY" http://127.0.0.1:28080/

# Requisição sem autenticação (retorna HTTP 401 Unauthorized)
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:28080/
```

---

## 🧪 Executando os Testes Automatizados

Para validar o funcionamento de todos os componentes do cliente e receptor de webhooks:

```bash
python3 -m unittest discover tests
```

---

## 📚 Documentação para Integração

Para integrar este gateway local com outros sistemas, serviços ou agentes:

- [Manual de Integração e Referência da API](file:///home/gustavo/projetos/servico-wpp/docs/MANUAL_INTEGRACAO_API.md): Guia passo a passo com referência de endpoints REST, portas (28080 e 28090), autenticação, estruturas de eventos de webhook e exemplos práticos prontos em Node.js, Python e cURL.
- [Especificação de Integração para Agentes de IA](file:///home/gustavo/projetos/servico-wpp/docs/AI_AGENT_INTEGRATION_GUIDE.md): Especificação e schemas JSON para agentes autônomos e LLMs.

---

## 🗺️ Roadmap do Projeto

- [x] **Fase 1: Ambiente & Setup Bare-Metal** — Validação do runtime Node.js, clone e build nativo em TypeScript da Evolution API v2.3.7.
- [x] **Fase 2: Configuração Segura & Persistência** — Chave de 32 bytes hex, PostgreSQL embutido (`embedded-postgres`), migrações Prisma aplicadas e binding restrito a `127.0.0.1`.
- [x] **Fase 3: Gerenciamento de Processos & Pareamento** — Configuração via PM2 (`ecosystem.config.js`) e script de inicialização de instância com geração de QR Code no terminal e em arquivo (`scripts/pair.py`).
- [x] **Fase 4: Biblioteca Cliente & Receptor de Webhooks** — Wrapper Python (`client/whatsapp_client.py`) com controle de jitter anti-ban (5–15s), sanitização de telefones brasileiros e receptor local de eventos (`client/webhook_server.py`).
