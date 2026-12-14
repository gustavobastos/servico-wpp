---
quick_id: 261214-q3p
slug: fix-evolution-api-cors-and-embedded-post
date: 2026-12-14
status: complete
---

# Quick Task 261214-q3p Summary: Fix Evolution API CORS & Embedded Postgres SHM

## Root Causes Resolved

1. **CORS 500 on non-browser local clients:** Evolution API v2.3.7 rejects requests lacking an `Origin` header when `CORS_ORIGIN` does not include `*`. Added an explicit `Origin` header matching the target server origin to:
   - `scripts/pair.py` (`api_request`)
   - `client/whatsapp_client.py` (`WhatsAppClient.__init__` session headers)
   This preserves strict browser CORS enforcement (`http://127.0.0.1:28080,http://localhost:28080`) without modifying the `evolution-api` submodule.

2. **Embedded PostgreSQL `/dev/shm` failure:** Linux `systemd-logind` IPC cleanup removed PostgreSQL's POSIX shared memory segments under `/dev/shm`, causing `FATAL: could not open shared memory segment "/PostgreSQL.*": No such file or directory`. Added `'-c', 'dynamic_shared_memory_type=mmap'` to `postgresFlags` in `scripts/embedded-db.js` and restarted `evolution-db` via PM2 so dynamic shared memory lives in `data/db/pg_dynshmem/`.

3. **Missing Prisma tables (`P2021`):** Deployed all 57 Prisma PostgreSQL migrations (`npm run db:deploy` inside `evolution-api`) to `evolution_db` and restarted `evolution-api`, `whatsapp-consumer`, and `whatsapp-webhook`.

## Verification

- `python3 -m unittest discover -s tests -v`: **44/44 tests passed** (including new `Origin` header assertions in `tests/test_pair.py` and `tests/test_client.py`).
- `GET /instance/fetchInstances` with `Origin` + `apikey`: **HTTP 200**.
- `./scripts/pair.py --check-only`: created `pessoal` instance, connected to Baileys, saved `qr.png`, rendered terminal QR code, and exited 0.
