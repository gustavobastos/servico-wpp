---
id: 261206-giu
type: quick
status: complete
date: 2026-12-06
files_modified:
  - client/rabbitmq_consumer.py
  - tests/test_rabbitmq_consumer.py
  - .env
---

# Quick Task 261206-giu Summary

## What Was Done
1. **Multi-vhost RabbitMQ Outbound Consumer (`client/rabbitmq_consumer.py`)**
   - Extended `RabbitMQConfig` with optional `message_ttl`, `queue_routing_key`, and nullable `delivery_limit`.
   - Added `RabbitMQConfig.ivo_from_env()` and `load_consumer_configs()` to load both `nutria_ext_wpp` (`q.nutria.out.wpp`) and `ivo_ext_wpp` (`q.ivo.out.wpp`) configurations.
   - Updated `ensure_topology()` to support `x-message-ttl` and `queue_routing_key` binding on `dlx.ivo` -> `q.ivo.out.wpp` when declaring missing queues.
   - Added `send_lock` serialization across consumer threads so `nutria` and `ivo` dispatches share anti-ban jitter safely, each with its own `WhatsAppClient`, and thread-safe shutdown via `add_callback_threadsafe`.
2. **Environment Configuration (`.env`)**
   - Added `RABBITMQ_IVO_ENABLED=true`, `RABBITMQ_IVO_VHOST=ivo_ext_wpp`, `RABBITMQ_IVO_OUT_QUEUE=q.ivo.out.wpp`, `RABBITMQ_IVO_OUT_DLQ=q.ivo.out.wpp.dlq`, `RABBITMQ_IVO_DLX=dlx.ivo`, `RABBITMQ_IVO_OUT_ROUTING_KEY=ivo.out.mensagemparaousuario`, `RABBITMQ_IVO_OUT_TTL=120`.
3. **Unit Tests (`tests/test_rabbitmq_consumer.py`)**
   - Added tests for `ivo_from_env()`, `load_consumer_configs()`, `ensure_topology()` with `x-message-ttl` + `queue_routing_key`, and `send_lock` acquisition.
   - Ran `python3 -m unittest discover -s tests -v`: 40 tests passed (`OK`).
4. **PM2 Restart & Verification**
   - Restarted `whatsapp-consumer` with `--update-env`.
   - Verified in `logs/rabbitmq_consumer.log` that both `q.nutria.out.wpp` (`nutria_ext_wpp`) and `q.ivo.out.wpp` (`ivo_ext_wpp`) are connected and consuming.
