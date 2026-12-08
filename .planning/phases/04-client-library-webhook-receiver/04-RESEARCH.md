# Phase 4: Client Library & Webhook Receiver - Research

**Researched:** 2026-11-22
**Domain:** Python WhatsApp Client Wrapper, Anti-Ban Rate Limiting, HTTP Webhook Server & Event Processing
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md provided — planning guided by PROJECT.md, REQUIREMENTS.md, and ROADMAP.md directives:
- **Client Wrapper (`whatsapp_client.py`)**: Provide a reusable Python client with `send_text` that automatically formats Brazilian phone numbers (`55 + DDD + number`) [VERIFIED: REQUIREMENTS.md MSG-01].
- **Anti-Ban Jitter**: Support bulk message sending (`send_bulk`) with randomized delays between 5 and 15 seconds to prevent spam detection and automated account bans [VERIFIED: REQUIREMENTS.md MSG-02, PROJECT.md].
- **Local Webhook Receiver (`webhook_server.py`)**: Run a local HTTP webhook server bound strictly to loopback `127.0.0.1:28090` that logs incoming messages and delivery statuses [VERIFIED: REQUIREMENTS.md HOOK-01].
- **Zero Heavyweight/External Dependencies**: Minimal local footprint using host Python 3 and standard library or existing `requests` library [VERIFIED: PROJECT.md].
- **Security Boundary**: All communication strictly over loopback `127.0.0.1` authenticated via `AUTHENTICATION_API_KEY` from `.env` [VERIFIED: PROJECT.md, SEC-01, SEC-02].
</user_constraints>

<architectural_responsibility_map>
## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Phone Sanitization & Formatting | Client Library (`whatsapp_client.py`) | Application Layer | Normalizes varied input formats (e.g. `(11) 98765-4321`, `11987654321`, `+55...`) into standard WhatsApp E.164 without `+` before API dispatch |
| Message Dispatch & Anti-Ban Rate Limiting | Client Library (`whatsapp_client.py`) | Network Loopback | Handles HTTP communication with Evolution API `/message/sendText/:instance` and enforces randomized jitter intervals (5-15s) |
| Webhook Event Ingestion & Parsing | Local Server (`webhook_server.py`) | Daemon Supervisor / App | Binds to `127.0.0.1:28090`, ingests Evolution API webhook events (`MESSAGES_UPSERT`, `SEND_MESSAGE`, `CONNECTION_UPDATE`), extracts relevant payloads, and logs output |
| Webhook Subscription Configuration | Client / Config Utility | API/Backend | Configures Evolution API instance webhook endpoint via `POST /webhook/set/:instance` |
</architectural_responsibility_map>

<research_summary>
## Summary

Phase 4 completes the local WhatsApp gateway milestone by delivering a Python integration client and an event listener.

Evolution API v2 exposes REST endpoints for messaging and event webhooks:
1. **Send Text Message**: `POST /message/sendText/:instanceName`
   - Headers: `apikey: <AUTHENTICATION_API_KEY>`, `Content-Type: application/json`
   - Body: `{"number": "<sanitized_number>", "text": "<message_content>"}`
   - Successful response: HTTP 201 Created with message ID and Baileys dispatch metadata.
2. **Webhook Configuration**: `POST /webhook/set/:instanceName`
   - Headers: `apikey: <AUTHENTICATION_API_KEY>`, `Content-Type: application/json`
   - Body:
     ```json
     {
       "webhook": {
         "enabled": true,
         "url": "http://127.0.0.1:28090/webhook",
         "byEvents": false,
         "base64": false,
         "events": ["MESSAGES_UPSERT", "SEND_MESSAGE", "CONNECTION_UPDATE"]
       }
     }
     ```
3. **Webhook Reception**: Evolution API forwards events as HTTP POST requests to `http://127.0.0.1:28090/webhook`.
   - Event types include `MESSAGES_UPSERT` (new incoming and outgoing messages), `SEND_MESSAGE` (dispatched message ack), and `MESSAGES_UPDATE` (delivery/read status ticks).

The client implementation requires two distinct components:
- `client/whatsapp_client.py`: An ergonomic Python class `WhatsAppClient` that reads `.env` configuration, sanitizes phone numbers, sends single messages, executes bulk queues with 5-15s randomized sleep intervals, and manages webhook registration.
- `client/webhook_server.py`: A lightweight, robust HTTP server using Python's built-in `http.server.ThreadingHTTPServer` running on port 28090 that logs received payloads to console and `logs/webhook.log`.
</research_summary>

<standard_stack>
## Standard Stack

### Core
| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| `python3` | 3.14.x | Runtime execution for client and webhook server | Standard system runtime, already configured in workspace |
| `requests` | 2.32.5 | Synchronous HTTP communication with Evolution API | Pre-installed, battle-tested HTTP library with clean session and timeout management |
| `http.server` (Python stdlib) | 3.14.x | Local HTTP webhook listener | Zero external dependencies, built-in threading server (`ThreadingHTTPServer`), highly reliable for local IPC |
| `logging` (Python stdlib) | 3.14.x | Event logging | Formatted, structured console and file outputs (`logs/webhook.log`) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `http.server` | `FastAPI` / `Flask` | Requires additional pip dependencies; unnecessary overhead for receiving local webhook POST callbacks |
| Synchronous `requests` with jitter sleep | `asyncio` / `aiohttp` | Jitter delays for WhatsApp anti-ban are intentionally sequential (bursting multiple messages concurrently triggers spam bans) |
</standard_stack>

<architecture_patterns>
## Architecture Patterns

### Messaging & Anti-Ban Jitter Flow

```mermaid
sequenceDiagram
    autonumber
    actor App as Caller Script / User
    participant Client as WhatsAppClient (client/whatsapp_client.py)
    participant API as Evolution API (127.0.0.1:8080)
    participant Receiver as Webhook Server (127.0.0.1:28090)

    Note over Client: Step 1: Sanitize phone numbers (55 + DDD + 8/9 digits)
    App->>Client: send_bulk([("11987654321", "Msg 1"), ("21987654321", "Msg 2")])
    loop For each message in batch
        Client->>API: POST /message/sendText/pessoal {"number": "5511987654321", "text": "Msg 1"}
        API-->>Client: 201 Created (Message Sent)
        API->>Receiver: POST /webhook {"event": "SEND_MESSAGE", "data": {...}}
        Receiver-->>API: 200 OK
        Note over Client: Enforce anti-ban jitter: sleep(random(5.0, 15.0))
    end
    Client-->>App: Results summary [successes, failures]
```

### Brazilian Phone Number Normalization Specification

1. **Extraction**: Filter all non-digit characters (`re.sub(r'\D', '', raw_number)`).
2. **DDI Validation & Injection**:
   - If length is 10 (2-digit DDD + 8-digit landline/legacy) or 11 (2-digit DDD + 9-digit mobile starting with 9): prepend `55` -> resulting in 12 or 13 digits.
   - If length is 12 or 13 and starts with `55`: already has country code.
   - If length is less than 10 or greater than 13: raise `ValueError` (invalid number).
3. **Area Code (DDD) Validation**:
   - Brazilian DDDs are 2 digits between 11 and 99 (valid codes: 11-19, 21-24, 27-28, 31-35, 37-38, 41-46, 47-49, 51-55, 61-69, 71-77, 79, 81-89, 91-99).
4. **Final WhatsApp Destination**: E.164 digits without `+` (e.g. `5511987654321`).

### Anti-Ban Rate Limiting Specification

- Single dispatches (`send_text`): Dispatched immediately.
- Bulk dispatches (`send_bulk`):
  - Iterates over items sequentially.
  - Between each consecutive dispatch, calculates: `delay = random.uniform(min_delay, max_delay)` where default `min_delay=5.0` and `max_delay=15.0`.
  - Executes `time.sleep(delay)` and logs the scheduled delay.
  - Returns a structured result report detailing per-recipient status, latency, and any exceptions.

### Local Webhook Receiver Specification

- Server class: `ThreadingHTTPServer(('127.0.0.1', 28090), WebhookHandler)`
- Endpoints:
  - `POST /webhook` and `POST /`: Reads `Content-Length`, decodes JSON body, logs event metadata (event type, instance, sender, text summary), and returns HTTP 200 `{"status": "ok"}`.
  - `GET /health`: Returns HTTP 200 `{"status": "healthy"}` for automated tests.
- Logging:
  - Both stdout (for terminal viewing) and file `logs/webhook.log` with rotating or append logger.
- CLI execution:
  - Can be run in foreground (`python3 client/webhook_server.py`) or in background via script/daemon.

### Recommended Directory Structure

```
client/
├── __init__.py            # Package initialization
├── whatsapp_client.py     # Main WhatsApp client class & CLI interface
└── webhook_server.py      # Local webhook HTTP listener
tests/
├── test_client.py         # Unit tests for phone sanitization & client methods
└── test_webhook.py        # Integration test for webhook receiver
```

### Anti-Patterns to Avoid
- **Hardcoding host/port or API keys**: Always read from `.env` with fallback to `127.0.0.1:8080` / `127.0.0.1:28090`.
- **Parallel bulk bursting**: Never use `ThreadPoolExecutor` or async concurrent requests for batch sending to WhatsApp; simultaneous requests from the same session cause immediate anti-spam flags.
- **Dropping the Brazilian area code (DDD) or country code (55)**: WhatsApp Baileys rejects or routes incorrectly without full country and area codes.
</architecture_patterns>

<dont_hand_roll>
## Don't Hand-Roll

- **Don't hand-roll custom HTTP parsers**: Use Python's `http.server.BaseHTTPRequestHandler` or `requests`.
- **Don't skip number sanitization**: Do not rely on end-users passing clean digits. Strip parentheses, hyphens, and whitespace defensively.
- **Don't omit the jitter window**: Enforce 5-15 seconds jitter delays in `send_bulk` by default.
</dont_hand_roll>

<threat_model>
## Threat Model Analysis

| Threat | Severity | Mitigation |
|--------|----------|------------|
| Unauthorized Webhook Ingestion | Medium | Webhook server binds strictly to `127.0.0.1:28090`; rejects external connections. |
| API Key Leakage | High | Client reads `AUTHENTICATION_API_KEY` from `.env` without printing keys to console logs or error traces. |
| Denial of Service / Memory Leak via Webhook Payloads | Low | Limit max payload size read in `BaseHTTPRequestHandler` (e.g. 10MB limit). |
| Account Ban / Spam Flagging | High | Sequential execution with 5-15s randomized sleep delays in `send_bulk`. |
</threat_model>
