# Local WhatsApp Gateway (Evolution API Bare-Metal)

## What This Is

A zero-cost, self-hosted, bare-metal (non-Docker) instance of Evolution API (v2.x) running locally via Node.js and managed by PM2, paired with a lightweight client wrapper and security hardening to send and receive WhatsApp messages programmatically.

## Core Value

Provide a rock-solid, secure, local WhatsApp messaging gateway without container overhead or external paid SaaS dependencies.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Bare-metal Node.js (v20+) environment setup and Evolution API v2 source build
- [ ] Hardened local-only configuration (bind 127.0.0.1, 32-byte API key in .env, local SQLite persistence)
- [ ] PM2 process definition and QR code pairing script for WhatsApp session linking
- [ ] Python/Node.js client wrapper with anti-ban jitter delays (5–15s) and local webhook receiver

### Out of Scope

- Docker / Container orchestration — explicitly excluded to run lightweight bare-metal on local machine
- External PostgreSQL / Redis services — using embedded SQLite / local file store to maintain zero extra service dependencies
- Direct WAN / Public exposure — strictly bound to 127.0.0.1 for maximum local security

## Context

- Operating System: Linux (x86_64)
- Evolution API v2.x cloned from official repo
- Node.js LTS and PM2 process management
- Initial specs derived from workspace specification files (PROJECT.md, ROADMAP.md, TASKS.md)

## Constraints

- **Tech Stack**: Node.js v20+, PM2, Python 3 / Node.js client — lightweight local footprint
- **Security**: Strict binding to `127.0.0.1`; API key generated cryptographically (32-byte hex) and stored in `.env`
- **Hygiene**: Anti-ban jitter delays between 5 and 15 seconds on batch dispatches
- **Dependencies**: No external DB/cache servers (Redis/Postgres); SQLite or local memory/files only

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Bare-metal over Docker | Avoid container resource overhead and simplify direct file/port management locally | — Pending |
| SQLite / Local Store | Eliminates requirement to run Postgres/Redis services | — Pending |
| Strict Localhost Binding | Prevents accidental exposure of WhatsApp instance to local network or Internet | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-11-22 after initialization*
