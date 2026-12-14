---
quick_id: 261209-pt7
slug: send-pair-qr-email
date: 2026-12-09
status: complete
---

# Summary: Send WhatsApp Pairing QR Code via Email

## Changes
- Added SMTP/email configuration to `.env` (`PAIR_EMAIL_FROM`, `PAIR_EMAIL_TO`, `PAIR_EMAIL_APP_PASSWORD`, `PAIR_SMTP_HOST`, `PAIR_SMTP_PORT`).
- Updated [scripts/pair.py](file:///home/gustavo/projetos/servico-wpp/scripts/pair.py) with `send_qr_email(...)` (using `smtplib.SMTP_SSL` / `SMTP` + `starttls`, inline HTML image + `qr.png` attachment) and `--no-email` CLI flag.
- Added unit tests in [tests/test_pair.py](file:///home/gustavo/projetos/servico-wpp/tests/test_pair.py) (`TestSendQrEmail`) covering missing config, SSL email + `qr.png` attachment, and SMTP error handling.

## Verification
- `python3 -m unittest tests/test_pair.py -v`: 8/8 tests passed.
- `python3 scripts/pair.py --check-only`: generated `qr.png` and sent email to `gustavosoad@gmail.com`.
