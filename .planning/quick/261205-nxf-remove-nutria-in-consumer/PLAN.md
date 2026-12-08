---
quick_task: 261205-nxf-remove-nutria-in-consumer
date: 2026-12-05
status: in-progress
---

# Quick Task: Remove `nutria-in-consumer`

## Goal
Remove the `nutria-in-consumer` service (`client/rabbitmq_in_consumer.py`), its unit tests, its PM2 registration in `ecosystem.config.js`, its PM2 process entry, and its `NUTRIA_API_*` environment variables from `.env` (preserving `RABBITMQ_IN_DELIVERY_LIMIT` used by `client/webhook_server.py`).

## Plan
1. Delete `nutria-in-consumer` from PM2 and remove its app entry from `ecosystem.config.js`.
2. Delete `client/rabbitmq_in_consumer.py` and `tests/test_rabbitmq_in_consumer.py`, and remove `NUTRIA_API_URL`, `NUTRIA_API_TOKEN`, and `NUTRIA_API_TIMEOUT` from `.env`.
3. Run `python3 -m unittest discover -s tests -v` and `node -c ecosystem.config.js` to verify everything remaining passes.
4. Record completion in `SUMMARY.md` and `.planning/STATE.md`.
