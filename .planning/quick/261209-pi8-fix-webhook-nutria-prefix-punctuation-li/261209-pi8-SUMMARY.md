---
phase: quick-261209-pi8
plan: 01
status: complete
date: 2026-12-09
files_modified:
  - client/webhook_server.py
  - tests/test_webhook.py
---

# Quick Task 261209-pi8 Summary

## Root Cause & Changes
1. **Prefix punctuation support (`client/webhook_server.py`)**:
   - Updated `NUTRIA_PREFIX_RE` and `IVO_PREFIX_RE` to accept punctuation separators (`[\s,:;\-–—!]+`) after `nutria` / `ivo` (e.g. `Nutria, ...`, `Nutria: ...`, `Nutria - ...`, `Nutria! ...`), while still rejecting partial words like `nutriacao`.
2. **1:1 `@lid` JID resolution (`client/webhook_server.py`)**:
   - Added `extract_lid_digits` and `allowed_lids` (`NUTRIA_ALLOWED_LIDS` / `IVO_ALLOWED_LIDS`) on `NutriaRouterConfig`.
   - Updated `resolve_registered_number` so self-sent 1:1 `@lid` messages (`fromMe=True` with registered `sender`, or matching `allowed_lids`) resolve to the canonical registered number, while group `@g.us` and unregistered `@lid` JIDs remain ignored.
3. **Tests & Service Restart**:
   - Added unit test assertions in `tests/test_webhook.py` for prefix punctuation and `@lid` resolution.
   - Executed `python3 -m unittest discover -s tests` (43 tests passed).
   - Restarted `whatsapp-webhook` via PM2 and verified `/health` returns `{"status": "healthy", "service": "webhook_server"}`.
4. **Baileys `stream errored out` note**:
   - `logs/api-out.log` shows periodic (~50 min) `stream errored out` (`class="status"`) disconnects in Baileys/Evolution API, which cause brief delivery delays until auto-reconnect completes.
