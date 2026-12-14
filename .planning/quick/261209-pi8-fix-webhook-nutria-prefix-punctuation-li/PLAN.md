---
phase: quick-261209-pi8
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - client/webhook_server.py
  - tests/test_webhook.py
autonomous: true
requirements:
  - QUICK-261209-PI8
must_haves:
  truths:
    - "Messages starting with 'nutria' or 'ivo' followed by punctuation (comma, colon, semicolon, dash, exclamation) are routed to their inbound queues."
    - "Self-sent 1:1 messages arriving with a '@lid' remoteJid (fromMe=True with registered sender, or matching configured allowed_lids) are routed instead of being dropped."
    - "Group messages (@g.us) and unregistered @lid senders continue to be ignored."
  artifacts:
    - path: client/webhook_server.py
      provides: "Updated command prefix regexes and @lid JID resolution"
    - path: tests/test_webhook.py
      provides: "Unit/integration tests for punctuation prefixes and @lid routing"
---

# Quick Task 261209-pi8: Fix webhook Nutria prefix punctuation and @lid JID routing

## Objective
Ensure valid `nutria` / `ivo` messages are not dropped by `webhook_server.py` when:
1. A punctuation mark (e.g. `,`, `:`, `-`, `!`) immediately follows the `nutria` or `ivo` prefix.
2. WhatsApp delivers a 1:1 `fromMe` message using `@lid` addressing without `remoteJidAlt`.

## Tasks

### Task 1: Update prefix regexes and `@lid` JID resolution in `client/webhook_server.py`
- Update `NUTRIA_PREFIX_RE` and `IVO_PREFIX_RE` to allow punctuation separators (`[\s,:;\-–—!]+`) in addition to whitespace.
- Add `allowed_lids` configuration (`NUTRIA_ALLOWED_LIDS` / `IVO_ALLOWED_LIDS`) to `NutriaRouterConfig`.
- Update `resolve_registered_number` to support `@lid` 1:1 JIDs when `lid` is in `allowed_lids` or when `fromMe` is `True` and `sender` matches `allowed_map`.

### Task 2: Add unit & integration tests in `tests/test_webhook.py` and restart `whatsapp-webhook`
- Add tests for `strip_nutria_prefix` / `strip_ivo_prefix` with punctuation.
- Add tests for `resolve_registered_number` with `@lid` JIDs (positive `fromMe` + `allowed_lids`, negative group `@g.us` and unknown `@lid`).
- Run `python3 -m unittest discover -s tests` and restart `whatsapp-webhook` via `pm2 restart whatsapp-webhook`.
