---
quick_id: 261214-qx0
slug: auto-configure-webhook-in-pair-py-after-
date: 2026-12-14
status: complete
commit: 626d3c2
---

# Quick Task 261214-qx0 Summary: Auto-configure webhook in pair.py

## Changes Made

1. **Automatic idempotent webhook setup in `scripts/pair.py`:**
   - Added `DEFAULT_WEBHOOK_EVENTS` (`MESSAGES_UPSERT`, `SEND_MESSAGE`, `CONNECTION_UPDATE`, `MESSAGES_UPDATE`).
   - Added `resolve_webhook_url(env_vars, override=None)` resolving `http://{WEBHOOK_HOST}:{WEBHOOK_PORT}/webhook` (default `http://127.0.0.1:28090/webhook`).
   - Added `ensure_webhook(base_url, instance, apikey, webhook_url, events=None)` that checks `GET /webhook/find/{instance}` and configures/updates via `POST /webhook/set/{instance}` whenever missing, disabled, using a different URL, or lacking required events (non-fatal warning on failure).
   - Added CLI flags `--webhook-url` and `--no-webhook`.
   - Wired `ensure_webhook(...)` both when an instance is already `open` and immediately after creating/connecting an instance in `main()`.

2. **Unit tests in `tests/test_pair.py`:**
   - Added `TestAutoConfigureWebhook` with 5 tests covering URL resolution, missing webhook creation, idempotent skip when already configured, reconfiguration when disabled/incomplete, and error handling.

## Verification

- `python3 -m unittest discover -s tests -v`: **52/52 tests passed**.
- `./scripts/pair.py --instance pessoal`: verified already-open instance and confirmed `Webhook already configured for 'pessoal' -> http://127.0.0.1:28090/webhook`.
