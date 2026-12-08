# Requirements: Local WhatsApp Gateway (Evolution API Bare-Metal)

**Defined:** 2026-11-22
**Core Value:** Provide a rock-solid, secure, local WhatsApp messaging gateway without container overhead or external paid SaaS dependencies.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Environment & Core

- [ ] **ENV-01**: System checks and verifies Node.js (>=20) and PM2 runtime requirements on the host.
- [ ] **ENV-02**: Evolution API v2 stable tag is checked out and built natively via TypeScript.
- [ ] **ENV-03**: Workspace `.gitignore` strictly protects `.env`, `node_modules/`, `instances/`, and `*.sqlite`.

### Security & Configuration

- [x] **SEC-01**: Cryptographically secure 32-byte hex API key is generated and stored in `.env`.
- [x] **SEC-02**: Server configuration is bound strictly to localhost (`SERVER_HOST=127.0.0.1`, `SERVER_PORT=28080`).
- [x] **SEC-03**: Embedded SQLite and local cache enabled without external PostgreSQL or Redis dependencies.

### Process Management & Pairing

- [ ] **PAIR-01**: Evolution API is managed as a PM2 service (`ecosystem.config.js`) with verified health status.
- [ ] **PAIR-02**: Pairing script creates WhatsApp Baileys instance (`pessoal`), renders terminal/PNG QR code, and polls connection state until open.

### Messaging Client & Webhooks

- [x] **MSG-01**: Client wrapper (`whatsapp_client.py`) supports `send_text` with automatic Brazilian phone number sanitization (`55 + DDD + number`).
- [x] **MSG-02**: Client wrapper supports `send_bulk` with randomized anti-ban jitter delays (5–15s).
- [x] **HOOK-01**: Local webhook server (`webhook_server.py`) on `127.0.0.1:28090` logs incoming messages and delivery statuses.

## v2 Requirements

### Advanced Messaging & Multi-tenant

- **MULTI-01**: Multi-instance management for simultaneous phone numbers.
- **MEDIA-01**: Media dispatch support (images, documents, voice audio).
- **AUTO-01**: Inbound rule router and auto-reply dispatcher.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Docker containerization | Explicit requirement for lightweight, bare-metal local execution |
| External Postgres / Redis | SQLite & memory store suffice for single-user local gateway |
| Public WAN exposure | Security boundary strictly limits HTTP endpoints to 127.0.0.1 |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| ENV-01 | Phase 1 | Pending |
| ENV-02 | Phase 1 | Pending |
| ENV-03 | Phase 1 | Pending |
| SEC-01 | Phase 2 | Complete |
| SEC-02 | Phase 2 | Complete |
| SEC-03 | Phase 2 | Complete |
| PAIR-01 | Phase 3 | Pending |
| PAIR-02 | Phase 3 | Pending |
| MSG-01 | Phase 4 | Complete |
| MSG-02 | Phase 4 | Complete |
| HOOK-01 | Phase 4 | Complete |

**Coverage:**
- v1 requirements: 11 total
- Mapped to phases: 11
- Unmapped: 0 ✓

---
*Requirements defined: 2026-11-22*
*Last updated: 2026-11-22 after initialization*
