---
quick_id: 261205-o5i
slug: publish-inbound-nutria-messages-to-dlx-n
date: 2026-12-05
status: in_progress
---

# Quick Task: Publish inbound Nutria messages to `dlx.nutria` with routing key `mensagem.do.usuario`

## Context
Updated RabbitMQ definitions for vhost `nutria_ext_wpp` bind exchange `dlx.nutria` (type `direct`) to queue `q.nutria.in.wpp` using routing key `mensagem.do.usuario` (with `x-delivery-limit: 3`). Previously `client/webhook_server.py` published directly to the default exchange `""` with routing key `q.nutria.in.wpp`.

## Plan
1. Add `RABBITMQ_IN_EXCHANGE=dlx.nutria`, `RABBITMQ_IN_ROUTING_KEY=mensagem.do.usuario`, and update `RABBITMQ_IN_DELIVERY_LIMIT=3` in `.env`.
2. Update `NutriaRouterConfig` and `RabbitMQInboundPublisher` in `client/webhook_server.py` to publish to `exchange=self.config.in_exchange` (`dlx.nutria`) with `routing_key=self.config.in_routing_key` (`mensagem.do.usuario`), and bind `in_queue` to `in_exchange` in `_ensure_topology`.
3. Update `tests/test_webhook.py` to verify exchange/routing_key publishing and topology binding, then run unit tests.
4. Restart `whatsapp-webhook` via PM2 and verify live webhook-to-RabbitMQ routing.
5. Write `SUMMARY.md`, update `.planning/STATE.md`, and commit changes.
