# Phase 3: Process Management & QR Pairing - Research

**Researched:** 2026-11-22
**Domain:** PM2 Process Management, Express/Nest Baileys WhatsApp Gateway, CLI Instance Provisioning & QR Pairing
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md provided — planning guided by PROJECT.md, REQUIREMENTS.md, and ROADMAP.md directives:
- **PM2 Service**: Evolution API must run as a managed PM2 background service configured via `ecosystem.config.js` bound to loopback `127.0.0.1:8080` [VERIFIED: ROADMAP.md].
- **Embedded Database Orchestration**: Evolution API relies on Embedded PostgreSQL (port 5433); PM2 ecosystem must coordinate or guarantee the persistence backend lifecycle [VERIFIED: Phase 2 SUMMARY.md].
- **Pairing Script**: `scripts/pair.py` creates instance `pessoal`, renders QR code to terminal and `qr.png`, and polls status until `open` [VERIFIED: REQUIREMENTS.md PAIR-02].
- **Zero External SaaS**: No paid SaaS or external container dependencies [VERIFIED: PROJECT.md].
</user_constraints>

<architectural_responsibility_map>
## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Process Supervision (`ecosystem.config.js`) | Daemon Supervisor / OS | API/Backend | PM2 keeps Evolution API and Embedded DB active across reboots with log rotation and auto-restart |
| WhatsApp Gateway API (`evolution-api`) | API/Backend | Network Loopback | Listens strictly on `127.0.0.1:8080`, handling WhatsApp Baileys socket lifecycle |
| Local Persistence (`embedded-db.js`) | Database/Storage | File System | Zero-container embedded PostgreSQL listening on `127.0.0.1:5433`, storing state in `./data/db` |
| Instance Pairing & QR Display (`scripts/pair.py`) | Client / CLI Utility | Terminal / FS | Automated provisioning script calling Evolution API REST endpoints, decoding Base64 QR to PNG & terminal ASCII |
</architectural_responsibility_map>

<research_summary>
## Summary

Phase 3 operationalizes the bare-metal WhatsApp gateway by establishing resilient process management with PM2 and implementing an automated session pairing workflow. 

Evolution API requires two primary services to operate locally without Docker:
1. The **Embedded PostgreSQL** database (`scripts/embedded-db.js` running `__run_daemon` on port 5433).
2. The **Evolution API** Node.js server (`evolution-api/dist/main.js` running on `127.0.0.1:8080`).

By structuring `ecosystem.config.js` to manage both `evolution-db` and `evolution-api`, PM2 provides a unified control interface (`pm2 start ecosystem.config.js`, `pm2 status`, `pm2 logs`, `pm2 stop all`).

For pairing, Evolution API exposes:
- `POST /instance/create`: Creates the `pessoal` instance with `qrcode: true` and `integration: "WHATSAPP-BAILEYS"`. Returns credentials and initial QR code data.
- `GET /instance/connect/{instance}`: Refreshes or retrieves QR code payload containing `{ base64, code }` when status is `connecting`.
- `GET /instance/connectionState/{instance}`: Returns the connection status (`connecting`, `open`, `close`, `refused`).

The provisioning utility `scripts/pair.py` reads the secret `AUTHENTICATION_API_KEY` from `.env`, creates/connects the instance, writes `qr.png` from the base64 data URI, renders a scannable ASCII QR code in the terminal (using `qrcode` or delegating to local `qrcode-terminal`), and continuously polls `/instance/connectionState/pessoal` until the WhatsApp session status transitions to `open`.
</research_summary>

<standard_stack>
## Standard Stack

### Core
| Library / Tool | Version | Purpose | Why Standard |
|----------------|---------|---------|--------------|
| `pm2` | 7.1.2 | Process supervision & daemon management | Node.js production process manager with restart policies, logging, and daemonization [VERIFIED: host environment] |
| `evolution-api` (dist) | 2.3.7 | WhatsApp Baileys gateway service | High-performance open-source WhatsApp API built on Baileys [VERIFIED: codebase] |
| `python3` | 3.14.x | CLI automation script runner | Universal host scripting runtime [VERIFIED: host environment] |
| `requests` | 2.32.5 | Python HTTP client | Standard HTTP client installed on host Python [VERIFIED: pip list] |

### Supporting
| Library / Tool | Version | Purpose | When to Use |
|----------------|---------|---------|-------------|
| `qrcode-terminal` | 0.12.0 | Terminal ASCII QR code rendering | Local npm binary in `evolution-api/node_modules/.bin/qrcode-terminal` used for CLI QR display [VERIFIED: codebase] |
| Python standard library (`base64`, `time`, `pathlib`, `os`) | 3.14 | Decoding base64 image data URI to `qr.png` file | Zero-dependency file handling for QR image export [VERIFIED: python3 stdlib] |
</standard_stack>

<architecture_patterns>
## Architecture Patterns

### Process & Pairing Interaction Flow

```mermaid
sequenceDiagram
    autonumber
    actor User as Operator / Developer
    participant PM2 as PM2 Daemon
    participant DB as Embedded Postgres (5433)
    participant API as Evolution API (8080)
    participant Pair as scripts/pair.py
    participant WA as WhatsApp Mobile App

    User->>PM2: pm2 start ecosystem.config.js
    PM2->>DB: Spawns evolution-db (__run_daemon)
    PM2->>API: Spawns evolution-api (dist/main.js)
    API->>DB: Prisma Client connects to localhost:5433
    API-->>PM2: Ready (HTTP 200 on /)

    User->>Pair: python3 scripts/pair.py
    Pair->>API: GET / (Health Check)
    API-->>Pair: 200 OK (Server Online)
    Pair->>API: POST /instance/create {instanceName: "pessoal", integration: "WHATSAPP-BAILEYS", qrcode: true}
    API-->>Pair: 201 Created + { qrcode: { base64, code } }
    Pair->>Pair: Write qr.png & render ASCII QR to Terminal
    Pair->>User: Displays QR in terminal & saves qr.png
    User->>WA: Scans QR code with WhatsApp phone
    loop Poll Connection State
        Pair->>API: GET /instance/connectionState/pessoal
        API-->>Pair: { instance: { state: "connecting" | "open" } }
    end
    API-->>Pair: { instance: { state: "open" } }
    Pair-->>User: "Successfully connected! Instance pessoal is open."
```

### PM2 Multi-App Ecosystem Pattern

```javascript
// ecosystem.config.js
const path = require('path');
const dotenv = require('dotenv');

dotenv.config({ path: path.join(__dirname, '.env') });

module.exports = {
  apps: [
    {
      name: 'evolution-db',
      script: './scripts/embedded-db.js',
      args: '__run_daemon',
      cwd: __dirname,
      autorestart: true,
      max_restarts: 10,
      restart_delay: 2000,
      log_file: './logs/pm2-db.log',
      time: true,
    },
    {
      name: 'evolution-api',
      script: './dist/main.js',
      cwd: path.join(__dirname, 'evolution-api'),
      autorestart: true,
      max_restarts: 10,
      restart_delay: 3000,
      wait_ready: true,
      listen_timeout: 15000,
      env: {
        NODE_ENV: 'production',
        SERVER_HOST: '127.0.0.1',
        SERVER_PORT: '8080',
        ...process.env,
      },
      log_file: '../logs/pm2-api.log',
      time: true,
    },
  ],
};
```
</architecture_patterns>

<dont_hand_roll>
## Don't Hand-Roll

- **Do NOT manually manage background PID files for Evolution API**: PM2 handles process lifecycle, auto-restart, log redirection, and environment inheritance.
- **Do NOT hand-roll image processing for `qr.png`**: Evolution API's Baileys provider already generates a fully valid base64 PNG data URL (`data:image/png;base64,...`). Decoding via Python's standard `base64.b64decode` and writing bytes produces an image without Pillow.
- **Do NOT implement custom polling sockets without timeout**: Polling `/instance/connectionState/pessoal` should use an explicit interval (e.g. 2-3 seconds) and a reasonable timeout (e.g. 120 seconds) to prevent infinite loops if the QR expires.
</dont_hand_roll>

<common_pitfalls>
## Common Pitfalls

1. **Race Condition: Evolution API Starting Before Database is Ready**:
   - *Issue*: If PM2 starts both apps concurrently, `evolution-api` might attempt Prisma queries before PostgreSQL on port 5433 has completed initialization.
   - *Solution*: `scripts/pair.py` checks API health `/` before creating instances. In `ecosystem.config.js`, `evolution-api` has `restart_delay: 3000` and retries automatically if database connection is temporarily pending. Additionally, a helper check or wait-for-port script ensures port 5433 is listening before API launch.

2. **Existing Instance Conflict on Re-running `pair.py`**:
   - *Issue*: Calling `POST /instance/create` when instance `pessoal` already exists in the database returns 400 Bad Request or 403.
   - *Solution*: `pair.py` should check existing instances (`GET /instance/fetchInstances`) or handle 400 gracefully by querying `GET /instance/connectionState/pessoal`. If already `open`, print success immediately. If `close` or `connecting`, call `GET /instance/connect/pessoal` to retrieve current QR code.

3. **QR Code Expiration & Refresh**:
   - *Issue*: WhatsApp QR codes expire after ~20-30 seconds (limit of ~3-5 QR refreshes).
   - *Solution*: When polling connection state, if state is still `connecting` and QR refreshes, update `qr.png` and inform the user.

4. **Terminal QR Formatting on Different Shell Widths**:
   - *Issue*: Printing standard inverted blocks in small terminal windows causes line wrapping and unreadable QR scans.
   - *Solution*: Use compact block rendering (half-blocks `\u2580`, `\u2584` or `qrcode-terminal` with `{ small: true }`) and advise opening `qr.png` in an image viewer as a guaranteed fallback.
</common_pitfalls>

<code_examples>
## Code Examples

### 1. Python Pair Script Logic (`scripts/pair.py`)

```python
import os
import sys
import time
import base64
import subprocess
from pathlib import Path
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"

def load_env():
    env_vars = {}
    if ENV_FILE.exists():
        with open(ENV_FILE, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip('"').strip("'")
    return env_vars

def render_qr_terminal(qr_code_str):
    try:
        # Attempt to use local qrcode-terminal from evolution-api node_modules
        node_script = f"require('{ROOT_DIR}/evolution-api/node_modules/qrcode-terminal').generate(process.argv[1], {{small: true}});"
        subprocess.run(["node", "-e", node_script, qr_code_str], check=True)
    except Exception:
        print(f"\n[Raw QR String]: {qr_code_str}\n(Scan via qr.png if terminal blocks render distorted)")

def save_qr_png(base64_data_url, dest_path):
    if "base64," in base64_data_url:
        raw_b64 = base64_data_url.split("base64,")[1]
    else:
        raw_b64 = base64_data_url
    image_bytes = base64.b64decode(raw_b64)
    with open(dest_path, "wb") as f:
        f.write(image_bytes)
    print(f"Saved QR code image to: {dest_path}")
```

### 2. Testing PM2 & Evolution API Health via Curl

```bash
# Check PM2 process list
pm2 status

# Verify loopback health check returns HTTP 200
curl -s -i http://127.0.0.1:8080/ | grep "HTTP/1.1 200 OK"
```
</code_examples>

<validation_architecture>
## Validation Architecture

1. **PM2 Daemon Validation**:
   - `pm2 status` shows `evolution-db` (online) and `evolution-api` (online).
   - `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/` returns `200`.
   - `curl -s http://127.0.0.1:8080/ | grep "Welcome to the Evolution API"` confirms service identity.

2. **Automated Instance Lifecycle Validation**:
   - Run `python3 scripts/pair.py --check-only` or verify `scripts/pair.py` successfully provisions the `pessoal` Baileys instance.
   - Verify `qr.png` is generated with non-zero byte size (> 1000 bytes).
   - Verify `GET /instance/connectionState/pessoal` with `apikey` returns HTTP 200 with JSON state.
</validation_architecture>

<security_threat_model>
## Security Threat Model (ASVS L1)

| Threat | Impact | Mitigation in Phase 3 |
|--------|--------|-----------------------|
| Unauthorized instance creation | High (attacker creates instances on host) | `POST /instance/create` is protected by `authGuard['apikey']` requiring the 32-byte secret generated in Phase 2. `scripts/pair.py` passes `apikey: <key>`. |
| Unintended LAN exposure of PM2 processes | Critical (remote actor connects without auth) | `evolution-api` is bound strictly to `127.0.0.1:8080` via `SERVER_HOST=127.0.0.1`. Embedded DB is bound to `127.0.0.1:5433`. |
| Insecure storage of session credentials in pairing script | Medium (secrets leaked via script) | `pair.py` reads `AUTHENTICATION_API_KEY` dynamically from `.env` (chmod 600) rather than hardcoding. |
| QR Code leakage to git | Medium (WhatsApp session hijacks) | `qr.png` is explicitly listed in `.gitignore`. |
</security_threat_model>
