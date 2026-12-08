# Project: Local WhatsApp Gateway (Evolution API Bare-Metal)

## 1. Objective
Deploy and configure a zero-cost, self-hosted, bare-metal (non-Docker) instance of **Evolution API** (v2.x) running locally via Node.js and managed by PM2, paired with a lightweight client wrapper and security hardening to send and receive WhatsApp messages programmatically.

## 2. Constraints & Guardrails
- **NO DOCKER:** Must run natively on Node.js (v20+ LTS) using local filesystem/SQLite storage (no external PostgreSQL/Redis dependencies required for lightweight single-instance usage).
- **SECURITY FIRST:**
  - Bind the HTTP server strictly to `127.0.0.1` (localhost) so the WhatsApp session is never exposed to the LAN or WAN.
  - Generate a cryptographically secure `AUTHENTICATION_API_KEY` (32-byte hex) stored exclusively in `.env` (never hardcoded).
  - Add `.env`, `instances/`, and `store/` to `.gitignore`.
- **ANTI-BAN HYGIENE:** Include a helper client script with randomized jitter delays (5–15 seconds) between batch sends.

## 3. Tech Stack
- **Runtime:** Node.js v20+ & npm/yarn
- **Core Engine:** Evolution API (cloned from official GitHub repository, pinned to a stable v2 release tag)
- **Process Manager:** PM2 (for background execution and auto-restart)
- **Client / Integration:** Python (`requests`) and/or Node.js (`fetch`) helper module + cURL examples