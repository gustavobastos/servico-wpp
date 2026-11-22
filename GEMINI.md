<!-- GSD:project-start source:PROJECT.md -->
## Project

**Local WhatsApp Gateway (Evolution API Bare-Metal)**

A zero-cost, self-hosted, bare-metal (non-Docker) instance of Evolution API (v2.x) running locally via Node.js and managed by PM2, paired with a lightweight client wrapper and security hardening to send and receive WhatsApp messages programmatically.

**Core Value:** Provide a rock-solid, secure, local WhatsApp messaging gateway without container overhead or external paid SaaS dependencies.

### Constraints

- **Tech Stack**: Node.js v20+, PM2, Python 3 / Node.js client — lightweight local footprint
- **Security**: Strict binding to `127.0.0.1`; API key generated cryptographically (32-byte hex) and stored in `.env`
- **Hygiene**: Anti-ban jitter delays between 5 and 15 seconds on batch dispatches
- **Dependencies**: No external DB/cache servers (Redis/Postgres); SQLite or local memory/files only
<!-- GSD:project-end -->

<!-- GSD:stack-start source:STACK.md -->
## Technology Stack

Technology stack not yet documented. Will populate after codebase mapping or first phase.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
