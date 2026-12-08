# Roadmap: Local WhatsApp Gateway (Evolution API Bare-Metal)

## Overview

Build and configure a local, bare-metal WhatsApp gateway using Evolution API v2, native Node.js runtime, SQLite storage, and PM2 process management, complemented by a hardened security setup, pairing utility, and Python integration client with anti-ban protections.

## Phases

- [x] **Phase 1: Environment & Bare-Metal Setup** - Verify prerequisites, clone Evolution API repository, and build TypeScript core natively. (completed 2026-11-22)
- [x] **Phase 2: Hardened Configuration & Persistence** - Generate 32-byte secret key, bind to localhost, and configure embedded SQLite/local cache. (completed 2026-11-22)
- [x] **Phase 3: Process Management & QR Pairing** - Establish PM2 background process and automated instance creation with terminal/PNG QR pairing. (completed 2026-11-22)
- [x] **Phase 4: Client Library & Webhook Receiver** - Implement Python client with anti-ban jitter delays and local webhook listener. (completed 2026-11-22)

## Phase Details

### Phase 1: Environment & Bare-Metal Setup

**Goal**: Verify host environment prerequisites, clone Evolution API stable v2 tag, and build native TypeScript codebase.
**Depends on**: Nothing (first phase)
**Requirements**: ENV-01, ENV-02, ENV-03
**Success Criteria** (what must be TRUE):

1. Node.js (>=20) and PM2 availability confirmed in workspace.
2. Evolution API v2 source successfully cloned into `./evolution-api` and built with `npm run build`.
3. Root `.gitignore` correctly ignores `.env`, `node_modules/`, `instances/`, and `*.sqlite`.

**Plans**: TBD

Plans:

- [x] 01-01: Verify host dependencies, initialize .gitignore, clone Evolution API v2 tag and build native TypeScript assets.

### Phase 2: Hardened Configuration & Persistence

**Goal**: Generate secure credentials, establish local-only network isolation, and configure embedded SQLite storage.
**Depends on**: Phase 1
**Requirements**: SEC-01, SEC-02, SEC-03
**Success Criteria** (what must be TRUE):

1. Cryptographically secure 32-byte hex API key generated and stored in `.env`.
2. Evolution API configured strictly on `127.0.0.1:8080`.
3. Database and cache configured for local SQLite/file store with external DB dependencies disabled.

**Plans**: TBD

Plans:

- [x] 02-01: Create and validate hardened `.env` with secure API key, loopback network binding, and SQLite persistence.

### Phase 3: Process Management & QR Pairing

**Goal**: Establish background daemon process via PM2 and create automated WhatsApp session pairing workflow.
**Depends on**: Phase 2
**Requirements**: PAIR-01, PAIR-02
**Success Criteria** (what must be TRUE):

1. Evolution API running reliably as a PM2 process (`ecosystem.config.js`) returning HTTP 200 health check on `127.0.0.1:8080`.
2. Provisioning script (`scripts/pair.py`) creates the `pessoal` Baileys instance, renders the QR code to terminal and `qr.png`, and polls until state is connected/open.

**Plans**: TBD

Plans:
**Wave 1**

- [x] 03-01: Configure PM2 process management (`ecosystem.config.js`) and start service.

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 03-02: Create pairing script (`scripts/pair.py`) with terminal and image QR code rendering and connection polling.

### Phase 4: Client Library & Webhook Receiver

**Goal**: Provide reusable messaging client with anti-ban protections and local webhook event listener.
**Depends on**: Phase 3
**Requirements**: MSG-01, MSG-02, HOOK-01
**Success Criteria** (what must be TRUE):

1. `whatsapp_client.py` successfully sends individual text messages with automatic phone number formatting.
2. Bulk sending supported with randomized jitter delays (5–15 seconds) between messages.
3. Webhook listener (`webhook_server.py`) running on `127.0.0.1:28090` receives, parses, and logs incoming messages and delivery events.

**Plans**: TBD

Plans:

**Wave 1**

- [x] 04-01: Implement Python messaging client (`client/whatsapp_client.py`) with anti-ban randomized delays and phone sanitization.

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 04-02: Implement local webhook receiver (`client/webhook_server.py`) and verification tests.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Environment & Bare-Metal Setup | 1/1 | Complete   | 2026-11-22 |
| 2. Hardened Configuration & Persistence | 1/1 | Complete   | 2026-11-22 |
| 3. Process Management & QR Pairing | 2/2 | Complete   | 2026-11-22 |
| 4. Client Library & Webhook Receiver | 2/2 | Complete   | 2026-11-22 |
