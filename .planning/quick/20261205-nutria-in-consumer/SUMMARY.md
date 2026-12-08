---
quick_task: 20261205-nutria-in-consumer
date: 2026-12-05
status: complete
---

# Summary: Nutria Inbound Queue Consumer (`q.nutria.in.wpp`)

## Changes Made
- Added `RABBITMQ_IN_DELIVERY_LIMIT=5`, `NUTRIA_API_URL=`, `NUTRIA_API_TOKEN=`, and `NUTRIA_API_TIMEOUT=15` to `.env`.
- Implemented `client/rabbitmq_in_consumer.py` (`InboundConsumerConfig`, `parse_inbound_message`, `extract_reply_payload`, `RabbitMQInboundConsumer`) to consume `q.nutria.in.wpp` (`prefetch_count=1`), forward payloads via HTTP POST to `NUTRIA_API_URL` (with optional Bearer token), publish any returned reply (`reply`/`text`/`message`/`response`) to `q.nutria.out.wpp`, requeue transient 5xx/network errors, and dead-letter permanent errors (`q.nutria.in.wpp.dlq`).
- Added unit tests in `tests/test_rabbitmq_in_consumer.py`.
- Registered `nutria-in-consumer` in `ecosystem.config.js` and started it via PM2.

## Verification
- `python3 -m unittest discover -s tests -v`: 44 tests passed.
- `node -c ecosystem.config.js`: exited with code 0.
- `pm2 start ecosystem.config.js --only nutria-in-consumer`: `nutria-in-consumer` is `online` and connected to `127.0.0.1:5672/nutria_ext_wpp` consuming `q.nutria.in.wpp`.
