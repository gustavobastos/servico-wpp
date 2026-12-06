---
id: 261206-gl2
type: quick
status: complete
date: 2026-12-06
files_modified:
  - client/webhook_server.py
  - tests/test_webhook.py
  - .env
---

# Quick Task 261206-gl2 Summary

## What Was Done
1. **Ivo Inbound Webhook Routing (`client/webhook_server.py`)**
   - Added `IVO_PREFIX_RE`, `_strip_prefix_regex()`, and `strip_ivo_prefix()` alongside `strip_nutria_prefix()`.
   - Extended `NutriaRouterConfig` with `message_ttl` and nullable `delivery_limit`, plus `NutriaRouterConfig.ivo_from_env()` targeting vhost `ivo_ext_wpp`, exchange `dlx.ivo`, queue `q.ivo.in.wpp`, DLQ `q.ivo.in.wpp.dlq`, routing key `ivo.in.mensagemdousuario`, and TTL `120`.
   - Updated `NutriaWebhookServer` and `WebhookHandler._route_inbound_if_applicable()` to route messages from registered user numbers prefixed with `ivo` to `q.ivo.in.wpp` (while keeping `nutria` -> `q.nutria.in.wpp`).
2. **Environment Configuration (`.env`)**
   - Added `RABBITMQ_IVO_IN_QUEUE`, `RABBITMQ_IVO_IN_DLQ`, `RABBITMQ_IVO_IN_EXCHANGE`, `RABBITMQ_IVO_IN_ROUTING_KEY`, and `RABBITMQ_IVO_IN_TTL`.
3. **Unit & Integration Tests (`tests/test_webhook.py`)**
   - Added `TestIvoWebhookRouting` covering `strip_ivo_prefix`, `NutriaRouterConfig.ivo_from_env()`, and HTTP webhook routing to `q.ivo.in.wpp`.
   - Ran `python3 -m unittest discover -s tests -v`: 43 tests passed (`OK`).
4. **PM2 Restart & Verification**
   - Restarted `whatsapp-webhook` via `pm2 restart whatsapp-webhook --update-env` and confirmed listening on `http://127.0.0.1:28090` in `logs/webhook.log`.
