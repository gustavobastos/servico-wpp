# Plan 03-02 Summary: WhatsApp Session Pairing CLI

## Overview
Implemented an automated WhatsApp instance provisioning and session pairing CLI in `scripts/pair.py`. The utility creates or connects to the `pessoal` Baileys instance via Evolution API REST endpoints, saves the QR code image locally as `qr.png` (9.8KB), renders an ASCII QR code directly into stdout using `qrcode-terminal`, and polls connection status until authenticated.

## Key Changes
- Created `scripts/pair.py` with:
  - Command-line arguments: `--instance` (default: `pessoal`), `--host` (default: `127.0.0.1:8080`), `--timeout` (default: `120`), `--interval` (default: `3`), and `--check-only`.
  - Secure credential ingestion from root `.env` (`AUTHENTICATION_API_KEY`).
  - Automated instance creation via `POST /instance/create` (`WHATSAPP-BAILEYS` integration).
  - Terminal QR code rendering using local `qrcode-terminal` from `evolution-api/node_modules`.
  - Binary QR code image export to `qr.png` at project root.
  - Connection status polling loop on `/instance/connectionState/{instance}` until `open` or timeout.
- Verified that `qr.png` and session files are ignored in `.gitignore`.
- Validated `--check-only` mode against live Evolution API gateway running under PM2.

## Verification Results
- `scripts/pair.py --help` verified with full argument documentation.
- `python3 scripts/pair.py --check-only` exited 0.
- `qr.png` successfully generated (file size 9.8KB).
- `curl -H "apikey: ..." http://127.0.0.1:8080/instance/connectionState/pessoal` returned:
  ```json
  {"instance":{"instanceName":"pessoal","state":"connecting"}}
  ```

## Commits
- `9a4cb84` feat(03-02): implement WhatsApp instance provisioning and pairing CLI
