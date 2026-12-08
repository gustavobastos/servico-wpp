---
quick_task: 20261205-nutria-in-consumer
date: 2026-12-05
status: complete
---

# Quick Task: Nutria Inbound Queue Consumer (`q.nutria.in.wpp`)

## Objective
Add a dedicated PM2-managed consumer service (`nutria-in-consumer`) that continuously listens to `q.nutria.in.wpp`, forwards incoming Nutria messages via HTTP POST to `NUTRIA_API_URL`, and publishes any reply text back to `q.nutria.out.wpp`.

## Plan
1. Add `NUTRIA_API_URL`, `NUTRIA_API_TOKEN`, `NUTRIA_API_TIMEOUT`, and `RABBITMQ_IN_DELIVERY_LIMIT` to `.env`.
2. Implement `client/rabbitmq_in_consumer.py` (`InboundConsumerConfig`, `parse_inbound_message`, `extract_reply_payload`, `RabbitMQInboundConsumer`) with quorum topology check, `prefetch_count=1`, HTTP forwarding, optional reply publishing to `q.nutria.out.wpp`, ack/nack semantics, reconnection backoff, and graceful shutdown.
3. Add unit tests in `tests/test_rabbitmq_in_consumer.py`.
4. Register `nutria-in-consumer` in `ecosystem.config.js` and start it via PM2.
5. Run the full test suite, record `SUMMARY.md`, and update `.planning/STATE.md`.
