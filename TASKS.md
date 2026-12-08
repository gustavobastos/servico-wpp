# Actionable Tasks (Execute Sequentially)

## Task 1: Workspace & Repository Initialization
1. Create root directory `whatsapp-gateway` and initialize `.gitignore` ignoring `.env`, `node_modules/`, `evolution-api/instances/`, and `*.sqlite`.
2. Verify `node -v` (require >= 20.x) and `pm2 -v` (install globally via `npm install -g pm2` if missing).
3. Clone `https://github.com/EvolutionAPI/evolution-api.git` into `./evolution-api`.
4. Fetch tags and checkout the latest stable v2 release (e.g., `v2.2.3` or latest `v2.*` tag).
5. Run `npm install` and `npm run build` inside `./evolution-api`.

## Task 2: Security & Environment Configuration
1. Generate a secure random hex key using Node or Python (`secrets.token_hex(32)`).
2. Create `./evolution-api/.env` based on `.env.example` with the following enforced overrides:
   - `SERVER_TYPE=http`
   - `SERVER_HOST=127.0.0.1`
   - `SERVER_PORT=28080`
   - `AUTHENTICATION_TYPE=apikey`
   - `AUTHENTICATION_API_KEY=<GENERATED_KEY>`
   - `AUTHENTICATION_EXPOSE_IN_FETCH_INSTANCES=false`
   - `DATABASE_ENABLED=true`
   - `DATABASE_PROVIDER=sqlite` (or local file store compatible with the checked-out v2 tag so no external DB server is needed)
   - `CACHE_REDIS_ENABLED=false`
   - `CACHE_LOCAL_ENABLED=true`
   - `WEBHOOK_GLOBAL_ENABLED=true`
   - `WEBHOOK_GLOBAL_URL=http://127.0.0.1:28090/webhook`
3. Save a copy of the generated API key in root `.env` for client scripts.

## Task 3: PM2 Process Definition
1. Create `ecosystem.config.js` in the project root configured to run `./evolution-api` (`npm run start:prod`) under the PM2 app name `evolution-whatsapp`.
2. Start the process with `pm2 start ecosystem.config.js` and verify health via `GET http://127.0.0.1:28080/`.

## Task 4: Instance Provisioning & QR Pairing Script
1. Create `scripts/pair.py` that:
   - Reads `API_KEY` from `.env`.
   - Calls `POST http://127.0.0.1:28080/instance/create` with `{"instanceName": "pessoal", "qrcode": true, "integration": "WHATSAPP-BAILEYS"}`.
   - Extracts the QR code string/base64 and renders it directly in the terminal (using `qrcode` library) AND saves `qr.png` locally so the user can scan it immediately with their phone.
   - Polls `GET http://127.0.0.1:28080/instance/connectionState/pessoal` until status equals `"open"`.

## Task 5: Sender Client & Incoming Webhook Listener
1. Create `client/whatsapp_client.py` implementing:
   - `send_text(phone: str, text: str) -> dict`: sanitizes phone number to `55 + DDD + number` format and calls `POST http://127.0.0.1:28080/message/sendText/pessoal`.
   - `send_bulk(recipients: list[dict], template: str, min_delay=5, max_delay=15)`: formats personalized messages and sleeps randomly between sends to prevent WhatsApp spam flags.
2. Create `client/webhook_server.py` (FastAPI or Flask on `127.0.0.1:28090`) with endpoint `POST /webhook` that parses incoming `messages.upsert` events and prints sender number + message text to stdout/log file.

## Task 6: Verification & Handoff
1. Run a dry-run syntax/import check on all Python and JS files.
2. Output a concise `README.md` with exact terminal commands for:
   - Starting/stopping PM2
   - Running `python scripts/pair.py` to scan the QR Code
   - Sending a test message via CLI.