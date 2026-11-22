---
phase: 01-environment-bare-metal-setup
plan: 01
subsystem: infra
tags: [nodejs, pm2, evolution-api, typescript, gitignore, prisma]

# Dependency graph
requires: []
provides:
  - Node.js >= 20 and PM2 runtime verification
  - Root .gitignore protecting secrets, sessions, and SQLite databases
  - Evolution API v2.3.7 checked out and dependencies installed
  - Compiled native TypeScript distribution artifacts in evolution-api/dist/
affects:
  - 02-hardened-configuration-persistence
  - 03-process-management-qr-pairing

# Tech tracking
tech-stack:
  added: [pm2, evolution-api, typescript, tsup, prisma]
  patterns: [bare-metal process execution, gitlink isolation, native typescript build]

key-files:
  created:
    - .gitignore
    - evolution-api
    - evolution-api/dist/main.js
  modified: []

key-decisions:
  - "Targeted Evolution API release 2.3.7 as the latest stable v2 tag"
  - "Configured root .gitignore to isolate secrets (.env), sessions (instances/), SQLite databases (*.sqlite), and node_modules"
  - "Executed Prisma client generation (`npm run db:generate`) to unblock native TypeScript compilation"

patterns-established:
  - "Native non-Docker execution on local host runtime via PM2"

requirements-completed:
  - ENV-01
  - ENV-02
  - ENV-03

# Metrics
duration: 10 min
completed: 2026-11-22
---

# Phase 01 Plan 01: Environment & Bare-Metal Setup Summary

**Validated Node.js 20 & PM2 runtime, secured workspace via root .gitignore, cloned Evolution API at stable release 2.3.7, and compiled the native TypeScript codebase into dist/main.js.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-11-22T18:35:00Z
- **Completed:** 2026-11-22T18:41:00Z
- **Tasks:** 3
- **Files modified:** 2

## Accomplishments

- Verified Node.js runtime (v20.20.2) and PM2 process manager (v7.1.2)
- Hardened git tracking via root `.gitignore` to prevent leakage of credentials, session keys, and database files
- Cloned official Evolution API repository and checked out stable release tag `2.3.7`
- Installed dependencies and compiled TypeScript codebase natively with `tsup`, generating `dist/main.js` (475 KB)

## Task Commits

Each task was committed atomically:

1. **Task 1: Verify host runtime prerequisites and configure root .gitignore** - `8059534` (chore)
2. **Task 2: Clone Evolution API v2 repository and checkout latest stable tag** - `d881872` (feat)
3. **Task 3: Build native TypeScript codebase and validate compiled distribution** - `32819d2` (feat)

## Files Created/Modified

- `.gitignore` - Workspace git exclusions protecting `.env*`, `instances/`, `*.sqlite*`, and `node_modules/`
- `evolution-api/` - Embedded gitlink checkout of Evolution API v2.3.7
- `evolution-api/dist/main.js` - Production server compiled entry point

## Decisions Made

- Upstream git tags for Evolution API v2 use semantic numbers (`2.3.7` rather than `v2.3.7`). Detached HEAD at stable tag `2.3.7`.
- Executed `npm run db:generate` inside `./evolution-api` prior to `npm run build` to satisfy Prisma client type dependencies during `tsc --noEmit`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Prisma Client type exports missing during TypeScript build**
- **Found during:** Task 3 (Build native TypeScript codebase and validate compiled distribution)
- **Issue:** `npm run build` (`tsc --noEmit && tsup`) failed with TS2305 missing Prisma model types because the Prisma Client was not generated after `npm install`.
- **Fix:** Ran `npm run db:generate` (`node runWithProvider.js "npx prisma generate --schema ./prisma/DATABASE_PROVIDER-schema.prisma"`) inside `evolution-api`.
- **Files modified:** `evolution-api/node_modules/@prisma/client`
- **Verification:** `npm run build` succeeded with exit code 0 and generated `dist/main.js`.
- **Committed in:** `32819d2` (Task 3 commit)

---

**Total deviations:** 1 auto-fixed (Rule 3 - Blocking)
**Impact on plan:** Essential to compile the TypeScript distribution without errors.

## Issues Encountered

None beyond the auto-fixed Prisma client generation.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 1 environment and bare-metal foundation complete.
- Ready for Phase 2: Hardened Configuration & Persistence (`.env` generation with 32-byte secret key, loopback binding on `127.0.0.1:8080`, and SQLite database setup).

---
*Phase: 01-environment-bare-metal-setup*
*Completed: 2026-11-22*
