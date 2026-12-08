---
quick_task: 20261204-rabbitmq-out-consumer
date: 2026-12-04
status: complete
---

# Summary: RabbitMQ Outbound Consumer (`q.nutria.out.wpp`)

## Changes Made
- Added `pika>=1.3.0` and `requests>=2.31.0` to `requirements.txt` and installed `pika` (1.5.1).
- Added RabbitMQ connection and queue settings to `.env` (`RABBITMQ_HOST=127.0.0.1`, `RABBITMQ_PORT=5672`, `RABBITMQ_VHOST=nutria_ext_wpp`, `RABBITMQ_USER=guest`, `RABBITMQ_PASS=guest`, `RABBITMQ_OUT_QUEUE=q.nutria.out.wpp`, `RABBITMQ_OUT_DLQ=q.nutria.out.wpp.dlq`, `RABBITMQ_DLX=dlx.nutria`, `RABBITMQ_OUT_DELIVERY_LIMIT=5`, `RABBITMQ_MIN_DELAY=5.0`, `RABBITMQ_MAX_DELAY=15.0`).
- Implemented `client/rabbitmq_consumer.py` (`RabbitMQConfig`, `parse_outbound_message`, `RabbitMQWhatsAppConsumer`) with quorum queue passive-check/fallback declaration, `prefetch_count=1`, DLQ routing on permanent errors (`requeue=False`), retry on transient errors (`requeue=True` up to `x-delivery-limit: 5`), anti-ban jitter (5–15s), reconnection backoff, and graceful SIGINT/SIGTERM shutdown.
- Registered `whatsapp-consumer` in `ecosystem.config.js` for PM2.
- Added unit tests in `tests/test_rabbitmq_consumer.py`.

## Verification
- `python3 -m unittest discover -s tests -v`: 26 tests passed.
- `node -c ecosystem.config.js`: exited with code 0.
- `python3 client/rabbitmq_consumer.py --help`: exited with code 0.
