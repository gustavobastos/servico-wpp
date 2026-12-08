---
quick_task: 261205-nxf-remove-nutria-in-consumer
date: 2026-12-05
status: complete
---

# Summary: Remove `nutria-in-consumer`

## Changes Made
- Deleted `nutria-in-consumer` from PM2 (`pm2 delete nutria-in-consumer` + `pm2 save --force`) and removed its app block from `ecosystem.config.js`.
- Removed `client/rabbitmq_in_consumer.py` and `tests/test_rabbitmq_in_consumer.py`.
- Removed `NUTRIA_API_URL`, `NUTRIA_API_TOKEN`, and `NUTRIA_API_TIMEOUT` from `.env` (kept `RABBITMQ_IN_DELIVERY_LIMIT=5`, which is used by `client/webhook_server.py`).

## Verification
- `python3 -m unittest discover -s tests -v`: 36 tests passed.
- `node -c ecosystem.config.js`: exited with code 0.
- `pm2 list`: `nutria-in-consumer` is no longer present.
