---
quick_task: 20261205-nutria-inbound-webhook
date: 2026-12-05
status: complete
---

# Quick Task: Nutria Inbound Webhook Router (`q.nutria.in.wpp`)

## Objective
Monitor WhatsApp conversations for registered user numbers (starting with `31993142803`) via Evolution API webhooks, detect messages starting with `nutria` (case-insensitive), strip the `nutria` prefix, and publish the structured JSON payload to RabbitMQ queue `q.nutria.in.wpp` in vhost `nutria_ext_wpp`.

## Plan
1. Add inbound queue and allowed-numbers configuration to `.env` (`RABBITMQ_IN_QUEUE=q.nutria.in.wpp`, `RABBITMQ_IN_DLQ=q.nutria.in.wpp.dlq`, `NUTRIA_ALLOWED_NUMBERS=31993142803`).
2. Update `client/webhook_server.py` (with a clean `NutriaRouterConfig`, `RabbitMQInboundPublisher`, number/JID matching including Brazilian 9th-digit variants, `nutria` prefix extraction, and `MESSAGES_UPSERT` routing).
3. Add unit and integration tests in `tests/test_webhook.py` covering number matching, `nutria` prefix stripping, non-matching chats/messages, and RabbitMQ publishing.
4. Register `whatsapp-webhook` in `ecosystem.config.js`, start it via PM2, and configure Evolution API's webhook for instance `pessoal` to `http://127.0.0.1:28090/webhook`.
5. Run the full test suite, verify live webhook + RabbitMQ queue delivery, and record `SUMMARY.md` + `.planning/STATE.md`.
