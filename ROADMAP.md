# Roadmap

- [ ] **Phase 1: Environment & Bare-Metal Setup**
  - Verify Node.js (>= 20), Git, and PM2 availability.
  - Clone Evolution API repository into `./evolution-api` and checkout latest stable v2 tag.
  - Install dependencies and build the TypeScript source.

- [ ] **Phase 2: Hardened Configuration (`.env`)**
  - Generate a 32-byte random `AUTHENTICATION_API_KEY`.
  - Configure `.env` for local-only binding (`SERVER_HOST=127.0.0.1`, `SERVER_PORT=28080`), local file/SQLite persistence (disabling mandatory Redis/Postgres if supported by version, or configuring embedded SQLite), and webhook receiver endpoint.

- [ ] **Phase 3: Process Management & Instance Pairing**
  - Start the Evolution API service via PM2 (`ecosystem.config.js`).
  - Create an initialization script (`setup-instance.sh` / `.py`) that creates the default instance (`pessoal`) and fetches the Base64/terminal QR Code for WhatsApp pairing.

- [ ] **Phase 4: Messaging Client & Webhook Receiver**
  - Create a reusable client script (`whatsapp_client.py`) supporting `send_text(phone, message)` and `send_batch(contacts, message)` with human-like random delays.
  - Create a minimal local webhook listener (`webhook_receiver.py`) to log incoming messages and delivery statuses.