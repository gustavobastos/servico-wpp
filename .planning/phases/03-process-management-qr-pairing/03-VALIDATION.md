---
phase: 3
slug: process-management-qr-pairing
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-11-22
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | bash / curl + python3 unittest / cli verification |
| **Config file** | `ecosystem.config.js` |
| **Quick run command** | `pm2 status && curl -s http://127.0.0.1:8080/ | grep -q "Welcome to the Evolution API"` |
| **Full suite command** | `pm2 status && curl -s -f http://127.0.0.1:8080/ > /dev/null && python3 scripts/pair.py --check-only` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run quick health check
- **After every plan wave:** Run full suite command
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | PAIR-01 | T-03-01 | Loopback strictly bound to 127.0.0.1 | integration | `pm2 status && curl -s http://127.0.0.1:8080/ \| grep -q "Welcome to the Evolution API"` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | PAIR-01 | T-03-02 | Embedded DB starts before API | integration | `pm2 describe evolution-db \| grep -q "online" && pm2 describe evolution-api \| grep -q "online"` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 2 | PAIR-02 | T-03-03 | API key read securely from .env | unit/cli | `python3 scripts/pair.py --check-only` | ❌ W0 | ⬜ pending |
| 03-02-02 | 02 | 2 | PAIR-02 | T-03-04 | QR written to qr.png with non-zero size | integration | `test -f qr.png && test -s qr.png` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `ecosystem.config.js` — PM2 ecosystem definition for `evolution-db` and `evolution-api`
- [ ] `scripts/pair.py` — Pairing automation script supporting CLI execution and `--check-only` mode

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Physical WhatsApp QR Scan | PAIR-02 | Requires scanning via physical smartphone camera | Run `python3 scripts/pair.py`, scan displayed terminal or `qr.png` QR code with WhatsApp, verify status changes to `open` |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 5s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-22
