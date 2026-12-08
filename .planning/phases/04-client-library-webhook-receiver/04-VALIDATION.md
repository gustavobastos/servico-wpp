---
phase: 4
slug: client-library-webhook-receiver
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-11-22
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | python3 -m unittest |
| **Config file** | none (standard library unittest) |
| **Quick run command** | `python3 -m unittest discover -s tests -p "test_*.py"` |
| **Full suite command** | `python3 -m unittest discover -s tests -p "test_*.py" -v` |
| **Estimated runtime** | ~3 seconds |

---

## Sampling Rate

- **After every task commit:** Run quick test command
- **After every plan wave:** Run full test suite
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | MSG-01 | T-04-01 | Sanitizes Brazilian numbers to 55+DDD+number | unit | `python3 -m unittest tests/test_client.py -k TestPhoneSanitization` | ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | MSG-01 | T-04-02 | Client connects to Evolution API with API key | unit | `python3 -m unittest tests/test_client.py -k TestWhatsAppClientSend` | ❌ W0 | ⬜ pending |
| 04-01-03 | 01 | 1 | MSG-02 | T-04-03 | Bulk send enforces 5-15s randomized delays | unit | `python3 -m unittest tests/test_client.py -k TestBulkSendJitter` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 2 | HOOK-01 | T-04-04 | Webhook server binds strictly to 127.0.0.1:28090 | integration | `python3 -m unittest tests/test_webhook.py -k TestWebhookServer` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 2 | HOOK-01 | T-04-05 | Webhook server logs incoming messages & delivery events | integration | `python3 -m unittest tests/test_webhook.py -k TestWebhookEventLogging` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `client/whatsapp_client.py` — Python client library for Evolution API
- [ ] `client/webhook_server.py` — Local HTTP webhook listener
- [ ] `tests/test_client.py` — Unit tests for phone formatting, sending, and jitter
- [ ] `tests/test_webhook.py` — Integration tests for webhook server endpoints and logging

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real WhatsApp End-to-End Delivery | MSG-01, HOOK-01 | Requires paired active WhatsApp session on physical smartphone | With PM2 services online and instance paired, run `python3 client/whatsapp_client.py --to <my_number> --message "Test"`, verify message arrival on phone and event logged in `logs/webhook.log` |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 5s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-22
