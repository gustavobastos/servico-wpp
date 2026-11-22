---
phase: 02-hardened-configuration-persistence
plan: 01
subsystem: security
tags:
  - authentication
  - encryption
  - embedded-postgres
  - prisma
  - loopback
  - hardening

requires:
  - phase: 01-environment-bare-metal-setup
    provides: Node.js runtime and built Evolution API v2.3.7 codebase
provides:
  - Cryptographically secure 32-byte hex API key in hardened .env files
  - Strict loopback network binding (127.0.0.1:8080) for Evolution API
  - Zero-dependency local embedded PostgreSQL runner in scripts/embedded-db.js
  - Deployed Prisma schema migrations in local data/db store
  - Validated API key authentication rejecting unauthorized access
affects:
  - 03-process-management-qr-pairing
  - 04-client-library-webhook-receiver

tech-stack:
  added:
    - embedded-postgres (v1.6.0)
  patterns:
    - Zero-container embedded database lifecycle runner with start/stop/status daemon
    - Strict 127.0.0.1 network interface binding with restricted CORS handling
    - Cryptographic 32-byte hex secret management via restricted mode 0600

key-files:
  created:
    - scripts/embedded-db.js
    - .env
    - evolution-api/.env
    - package.json
    - package-lock.json
  modified:
    - .gitignore
    - evolution-api/src/config/env.config.ts
    - evolution-api/src/main.ts

key-decisions:
  - "Configured embedded-postgres on port 5433 storing state in data/db to avoid external PostgreSQL/Docker dependencies"
  - "Added SERVER_HOST support to Evolution API configuration to enforce strict 127.0.0.1 binding rather than default 0.0.0.0"
  - "Updated Express CORS handler in Evolution API to allow server-to-server and curl requests lacking Origin headers while enforcing restricted origins"

patterns-established:
  - "Local DB Lifecycle: manage embedded PostgreSQL via scripts/embedded-db.js daemon"
  - "Local API Security: all HTTP endpoints listen exclusively on 127.0.0.1 with mandatory apikey header"

requirements-completed:
  - SEC-01
  - SEC-02
  - SEC-03

duration: 12 min
completed: 2026-11-22
---

# Phase 02 Plan 01: Hardened Configuration & Persistence Summary

**Cryptographic 32-byte hex credential generation, strict 127.0.0.1 loopback network binding, and zero-dependency local embedded PostgreSQL persistence with Prisma migrations.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-11-22T19:10:00Z
- **Completed:** 2026-11-22T19:22:00Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments
- Generated cryptographically secure 32-byte (64-character) hex API key and created hardened root and `evolution-api/.env` files (chmod 600) with disabled telemetry, local in-memory cache, and disabled Redis.
- Implemented `scripts/embedded-db.js` providing a zero-container, zero-sudo embedded PostgreSQL runner on port 5433 managing `./data/db` with `start`, `stop`, and `status` subcommands.
- Applied all 57 Prisma migrations against local `evolution_db` without requiring Docker or external PostgreSQL servers.
- Enhanced Evolution API to support `SERVER_HOST` configuration, binding HTTP listener strictly to `127.0.0.1:8080`, and verified unauthenticated requests return 401 while valid `apikey` returns 200.

## Task Commits

Each task was committed atomically:

1. **Task 1: Generate cryptographic 32-byte hex API key and construct hardened .env files** - `8121f22` (feat)
2. **Task 2: Setup zero-dependency local embedded database runner and deploy Prisma migrations** - `4a1d002` (feat)
3. **Task 3: Validate end-to-end server startup, loopback binding, and API key authentication** - `18813fa` (feat)

## Files Created/Modified
- `scripts/embedded-db.js` - Embedded PostgreSQL daemon lifecycle runner with start/stop/status CLI
- `.env` & `evolution-api/.env` - Hardened environment configurations with 64-char key and localhost bindings
- `package.json` & `package-lock.json` - Workspace dependencies including `embedded-postgres`
- `.gitignore` - Protected `data/` and `data/db/` stores
- `evolution-api/src/config/env.config.ts` - Added `HOST` configuration mapping `SERVER_HOST`
- `evolution-api/src/main.ts` - Enforced loopback host binding and server-to-server CORS handling

## Decisions Made
- Embedded PostgreSQL runner daemonizes via detached Node.js process and unbinds on shutdown to allow CLI execution in background scripts.
- Express CORS middleware in Evolution API was updated so server-side requests (curl, python scripts) without an `Origin` header are permitted while browser-based requests remain restricted.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Evolution API server listened on 0.0.0.0 instead of loopback**
- **Found during:** Task 3 (Validate end-to-end server startup)
- **Issue:** Evolution API `server.listen` only accepted `PORT` without passing `HOST`, causing Node to bind to `0.0.0.0`.
- **Fix:** Added `HOST` property to `HttpServer` config and updated `server.listen(httpServer.PORT, httpServer.HOST || '127.0.0.1')`.
- **Files modified:** `evolution-api/src/config/env.config.ts`, `evolution-api/src/main.ts`
- **Verification:** Verified with `ss -tlpn` that port 8080 was listening strictly on `127.0.0.1:8080`.
- **Committed in:** `18813fa`

**2. [Rule 1 - Bug] Evolution API CORS rejected requests lacking Origin header**
- **Found during:** Task 3 (Validate end-to-end server startup)
- **Issue:** Evolution API CORS configuration threw error on requests without `Origin` header (such as curl or backend clients).
- **Fix:** Added `!requestOrigin` check to allow non-browser server-to-server calls.
- **Files modified:** `evolution-api/src/main.ts`
- **Verification:** `curl` calls returned proper HTTP 200 / 401 instead of 500 CORS error.
- **Committed in:** `18813fa`

---

**Total deviations:** 2 auto-fixed (2 bugs)
**Impact on plan:** Both fixes necessary to satisfy strict loopback isolation and API client connectivity.

## Issues Encountered
None that were not resolved cleanly via automated deviation fixes.

## User Setup Required
None - local configuration is pre-generated and operational out of the box.

## Next Phase Readiness
- Hardened database and environment ready for PM2 process management and WhatsApp QR pairing (Phase 03).
- Local persistence and loopback API verified.

---
*Phase: 02-hardened-configuration-persistence*
*Completed: 2026-11-22*
