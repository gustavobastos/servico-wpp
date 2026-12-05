---
quick_id: 261205-o5i
slug: publish-inbound-nutria-messages-to-dlx-n
date: 2026-12-05
status: complete
---

# Summary: Publish Inbound Nutria Messages to `dlx.nutria` (`mensagem.do.usuario`)

## Changes Made
- **`.env`**: Added `RABBITMQ_IN_EXCHANGE=dlx.nutria` and `RABBITMQ_IN_ROUTING_KEY=mensagem.do.usuario`, and updated `RABBITMQ_IN_DELIVERY_LIMIT=3` to match the updated RabbitMQ cluster definitions.
- **`client/webhook_server.py`**:
  - Added `in_exchange` (default `"dlx.nutria"`) and `in_routing_key` (default `"mensagem.do.usuario"`) to `NutriaRouterConfig` and `from_env()`, and updated default `delivery_limit` to `3`.
  - Updated `RabbitMQInboundPublisher.publish` to publish to `exchange=self.config.in_exchange` with `routing_key=self.config.in_routing_key`.
  - Updated `RabbitMQInboundPublisher._ensure_topology` to bind `in_queue` to `in_exchange` with `routing_key=in_routing_key` when declaring the queue from scratch.
- **`tests/test_webhook.py`**: Updated `TestRabbitMQInboundPublisher.test_publish_sends_json_to_in_queue` to assert `exchange="dlx.nutria"` and `routing_key="mensagem.do.usuario"`.

## Verification
- `python3 -m unittest tests/test_webhook.py -v`: 12/12 tests passed.
- `pm2 restart whatsapp-webhook --update-env` + `curl -s http://127.0.0.1:28090/health`: `{"status": "healthy", "service": "webhook_server"}`.
- `NutriaRouterConfig.from_env()` confirmed `dlx.nutria`, `mensagem.do.usuario`, `q.nutria.in.wpp`, `3`.
