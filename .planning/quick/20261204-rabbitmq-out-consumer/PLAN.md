---
quick_task: 20261204-rabbitmq-out-consumer
date: 2026-12-04
status: in-progress
---

# Quick Task: RabbitMQ Outbound Consumer (`q.nutria.out.wpp`)

## Objective
Integrate a RabbitMQ consumer into the local WhatsApp gateway so outbound WhatsApp messages are consumed from queue `q.nutria.out.wpp` in vhost `nutria_ext_wpp` (user `guest`/`guest` on `127.0.0.1:5672`) and dispatched via `WhatsAppClient` to Evolution API.

## Plan
1. Add RabbitMQ connection and queue configuration variables to `.env` and `requirements.txt`.
2. Implement `client/rabbitmq_consumer.py` using `pika` with:
   - Connection to `127.0.0.1:5672`, vhost `nutria_ext_wpp`, credentials `guest`/`guest`
   - Passive queue check with fallback declaration matching the provided RabbitMQ definitions (`quorum` queue, `dlx.nutria`, `q.nutria.out.wpp.dlq`, `x-delivery-limit: 5`)
   - Sequential consumption (`prefetch_count=1`) and anti-ban jitter delay (5–15s)
   - Proper ack/nack semantics (permanent validation/JSON errors -> `requeue=False` to DLQ; transient send errors -> `requeue=True` up to delivery limit 5)
   - Automatic reconnection with backoff and graceful SIGINT/SIGTERM shutdown
3. Register `whatsapp-consumer` in `ecosystem.config.js` for PM2 management.
4. Add unit tests in `tests/test_rabbitmq_consumer.py` and run the full test suite.
5. Record `SUMMARY.md` and update `.planning/STATE.md`.
