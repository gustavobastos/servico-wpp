---
quick_id: 261209-pt7
slug: send-pair-qr-email
date: 2026-12-09
---

# Quick Task: Send WhatsApp Pairing QR Code via Email

## Objective
Update `scripts/pair.py` so that when pairing/logging in, the generated QR code (`qr.png` / QR string) is emailed from `gustavosoad@gmail.com` to `gustavosoad@gmail.com` using Gmail SMTP and the app password stored in `.env`.

## Plan
1. Add `PAIR_EMAIL_FROM`, `PAIR_EMAIL_TO`, `PAIR_EMAIL_APP_PASSWORD`, `PAIR_SMTP_HOST`, and `PAIR_SMTP_PORT` to `.env`.
2. Add `send_qr_email` helper and `--no-email` CLI flag to `scripts/pair.py`, invoking it when QR data is generated.
3. Add unit tests in `tests/test_pair.py` with mocked SMTP to verify email construction, PNG attachment, and error handling.
4. Run `tests/test_pair.py`, test `pair.py --check-only` (and/or live email send), and record `SUMMARY.md` + `STATE.md`.
