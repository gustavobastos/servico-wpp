---
quick_task: 20261205-nutria-inbound-webhook
date: 2026-12-05
status: complete
---

# Summary: Nutria Inbound Webhook Router (`q.nutria.in.wpp`)

## Changes Made
- Added inbound routing config to `.env` (`RABBITMQ_IN_QUEUE=q.nutria.in.wpp`, `RABBITMQ_IN_DLQ=q.nutria.in.wpp.dlq`, `NUTRIA_ALLOWED_NUMBERS=31993142803`, `WEBHOOK_HOST=127.0.0.1`, `WEBHOOK_PORT=28090`).
- Updated `client/webhook_server.py` with `NutriaRouterConfig`, `build_allowed_number_map` (handling Brazilian 12/13-digit JID variants with/without the 9th digit), `resolve_registered_number` (including `remoteJidAlt` for LID fallback, rejecting group/broadcast JIDs), `strip_nutria_prefix` (case-insensitive `nutria` prefix stripping), `RabbitMQInboundPublisher` (thread-safe publishing to `q.nutria.in.wpp` with reconnect retry), and message ID deduplication.
- Added unit and integration tests in `tests/test_webhook.py` (`TestNutriaWebhookRouting`, `TestRabbitMQInboundPublisher`).
- Registered `whatsapp-webhook` in `ecosystem.config.js`, launched it in PM2, and configured Evolution API webhook for instance `pessoal` (`http://127.0.0.1:28090/webhook` with `MESSAGES_UPSERT`, `MESSAGES_UPDATE`, `CONNECTION_UPDATE`).

## Verification
- `python3 -m unittest discover -s tests -v`: 36 tests passed.
- `node -c ecosystem.config.js`: exited with code 0.
- Live E2E test: `POST http://127.0.0.1:28090/webhook` with `553193142803@s.whatsapp.net` and `"nutria teste integracao"` published `{"from": "5531993142803", "text": "teste integracao", "instance": "pessoal", "message_id": "E2E_VERIFY_NUTRIA_001", "timestamp": 1700000999}` to `q.nutria.in.wpp`.
