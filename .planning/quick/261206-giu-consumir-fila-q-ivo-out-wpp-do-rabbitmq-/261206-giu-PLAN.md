---
id: 261206-giu
type: quick
title: Consumir fila q.ivo.out.wpp do RabbitMQ para enviar mensagens WhatsApp
date: 2026-12-06
status: planned
files_modified:
  - client/rabbitmq_consumer.py
  - tests/test_rabbitmq_consumer.py
  - .env
---

# Quick Task 261206-giu: Consumir fila q.ivo.out.wpp (ivo_ext_wpp)

## Goal
Enable the local WhatsApp gateway's RabbitMQ outbound consumer (`whatsapp-consumer`) to consume from `q.ivo.out.wpp` on virtual host `ivo_ext_wpp` (for the "controle de investimentos" project) alongside the existing `q.nutria.out.wpp` consumer on `nutria_ext_wpp`.

## RabbitMQ Topology (`ivo_ext_wpp`)
- **Virtual Host:** `ivo_ext_wpp`
- **Exchange:** `dlx.ivo` (type `direct`, durable)
- **Outbound Queue:** `q.ivo.out.wpp` (quorum, durable, `x-dead-letter-exchange: dlx.ivo`, `x-message-ttl: 120`)
- **Outbound DLQ:** `q.ivo.out.wpp.dlq` (quorum, durable, bound to `dlx.ivo` with routing key `q.ivo.out.wpp.dlq`)
- **Outbound Binding:** `dlx.ivo` -> `q.ivo.out.wpp` (routing key `ivo.out.mensagemparaousuario`)

## Tasks

### Task 1: Extend `client/rabbitmq_consumer.py` for multi-vhost outbound consumption & `ivo_ext_wpp` topology
- Add optional `message_ttl: Optional[int] = None` and `queue_routing_key: Optional[str] = None` to `RabbitMQConfig`, and make `delivery_limit: Optional[int] = 5`.
- Update `ensure_topology` so that when declaring a missing queue (404 fallback), it includes `x-message-ttl` when `message_ttl` is set, `x-delivery-limit` and `x-dead-letter-routing-key` when `delivery_limit` is set, and binds the queue to `dlx` with `queue_routing_key` when `queue_routing_key` is set.
- Add `RabbitMQConfig.ivo_from_env()` and `load_consumer_configs()` to load both the primary (`nutria_ext_wpp`) and `ivo` (`ivo_ext_wpp`) consumer configurations.
- Support thread-safe shutdown (`add_callback_threadsafe`) and optional shared `send_lock` in `RabbitMQWhatsAppConsumer` so multiple consumer threads share anti-ban jitter safely without concurrent `requests.Session` access (each thread gets its own `WhatsAppClient`).
- Update `main()` to spawn one consumer thread per configured target (with `--vhost` / `--queue` CLI flags if single-target override is desired).

### Task 2: Configure `.env` and add unit tests in `tests/test_rabbitmq_consumer.py`
- Add `RABBITMQ_IVO_*` environment variables to `.env`.
- Add unit tests for `RabbitMQConfig.ivo_from_env()`, `load_consumer_configs()`, `ensure_topology` with `x-message-ttl` and `queue_routing_key` binding, and `send_lock` serialization.
- Run `python3 -m unittest discover -s tests -v` and verify all tests pass.

### Task 3: Restart `whatsapp-consumer` via PM2 and verify live RabbitMQ consumption
- Run `pm2 restart whatsapp-consumer` and inspect `logs/rabbitmq_consumer.log` to confirm both `nutria_ext_wpp` (`q.nutria.out.wpp`) and `ivo_ext_wpp` (`q.ivo.out.wpp`) are actively consuming.
