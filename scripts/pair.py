#!/usr/bin/env python3
"""
WhatsApp session pairing CLI for Evolution API.
Provisions instance, renders QR code to terminal and qr.png,
and polls connection status until authenticated.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOTENV_PATH = PROJECT_ROOT / ".env"
QR_PNG_PATH = PROJECT_ROOT / "qr.png"
EVOLUTION_DIR = PROJECT_ROOT / "evolution-api"


def parse_dotenv(path):
    """Load key-values from .env file directly."""
    if not os.path.exists(path):
        return {}
    env = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if (v.startswith('"') and v.endswith('"')) or (
                    v.startswith("'") and v.endswith("'")
                ):
                    v = v[1:-1]
                env[k] = v
    return env


def api_request(url, method="GET", data=None, apikey=None, timeout=15):
    """Execute HTTP request with optional json body and apikey header."""
    headers = {"Content-Type": "application/json"}
    if apikey:
        headers["apikey"] = apikey

    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            res_body = response.read().decode("utf-8")
            if res_body:
                try:
                    return response.status, json.loads(res_body)
                except json.JSONDecodeError:
                    return response.status, res_body
            return response.status, {}
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(err_body)
        except Exception:
            return e.code, {"error": err_body}
    except Exception as e:
        return 0, {"error": str(e)}


def render_ascii_qr(qr_string):
    """Render QR code to terminal using node qrcode-terminal."""
    if not qr_string:
        return False
    node_script = f"""
    try {{
        const qrcode = require('{EVOLUTION_DIR}/node_modules/qrcode-terminal');
        qrcode.generate({json.dumps(qr_string)}, {{ small: true }}, (qr) => console.log(qr));
    }} catch(e) {{
        process.exit(1);
    }}
    """
    try:
        proc = subprocess.run(
            ["node", "-e", node_script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            print("\nScan the QR code below using WhatsApp (Linked Devices):")
            print(proc.stdout)
            return True
    except Exception:
        pass
    return False


def save_qr_png(qr_base64_or_data_uri):
    """Decode base64 and write image to qr.png."""
    if not qr_base64_or_data_uri:
        return False
    data = qr_base64_or_data_uri
    if "," in data:
        data = data.split(",", 1)[1]
    try:
        raw_bytes = base64.b64decode(data)
        with open(QR_PNG_PATH, "wb") as f:
            f.write(raw_bytes)
        print(f"QR code image saved to {QR_PNG_PATH}")
        return True
    except Exception as e:
        print(f"Failed to save {QR_PNG_PATH}: {e}", file=sys.stderr)
        return False


def extract_qr_data(res_data):
    """Extract code string and base64 representation from API response."""
    code = None
    base64_img = None
    if isinstance(res_data, dict):
        qr_obj = res_data.get("qrcode")
        if isinstance(qr_obj, dict):
            code = qr_obj.get("code")
            base64_img = qr_obj.get("base64")
        elif isinstance(res_data.get("base64"), str):
            base64_img = res_data.get("base64")
            code = res_data.get("code")
    return code, base64_img


def main():
    parser = argparse.ArgumentParser(
        description="WhatsApp session pairing utility for Evolution API."
    )
    parser.add_argument(
        "--instance",
        default="pessoal",
        help="Instance name to pair (default: pessoal)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1:8080",
        help="Host:port of Evolution API (default: 127.0.0.1:8080)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Timeout in seconds for pairing poll (default: 120)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=3,
        help="Polling interval in seconds (default: 3)",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Non-blocking test mode: create instance/export QR without waiting for mobile scan",
    )

    args = parser.parse_args()

    env_vars = parse_dotenv(DOTENV_PATH)
    apikey = env_vars.get("AUTHENTICATION_API_KEY")
    if not apikey:
        print(
            "ERROR: AUTHENTICATION_API_KEY not found in .env file.", file=sys.stderr
        )
        sys.exit(1)

    base_url = f"http://{args.host}"

    # Step 1: Health check
    code, res = api_request(f"{base_url}/")
    if code != 200:
        print(
            f"ERROR: Evolution API is unreachable at {base_url} (HTTP {code}): {res}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Step 2: Check current instance state
    state_url = f"{base_url}/instance/connectionState/{args.instance}"
    code, res = api_request(state_url, apikey=apikey)
    current_state = None
    if code == 200 and isinstance(res, dict):
        inst_info = res.get("instance", {})
        current_state = inst_info.get("state")

    if current_state == "open":
        print(f"Instance '{args.instance}' is already authenticated and OPEN.")
        sys.exit(0)

    qr_code_str = None
    qr_b64 = None

    # Step 3: Create or Connect instance
    if current_state is None:
        # Create instance
        create_url = f"{base_url}/instance/create"
        payload = {
            "instanceName": args.instance,
            "qrcode": True,
            "integration": "WHATSAPP-BAILEYS",
        }
        print(f"Creating instance '{args.instance}'...")
        code, res = api_request(
            create_url, method="POST", data=payload, apikey=apikey
        )
        if code not in (200, 201):
            # If already exists in DB but wasn't running in memory, try connect
            err_msg = str(res)
            if "already in use" in err_msg or "already exists" in err_msg:
                print(f"Instance '{args.instance}' exists in DB. Connecting...")
                code, res = api_request(
                    f"{base_url}/instance/connect/{args.instance}",
                    apikey=apikey,
                )
            else:
                print(
                    f"ERROR: Failed to create instance (HTTP {code}): {res}",
                    file=sys.stderr,
                )
                sys.exit(1)
        qr_code_str, qr_b64 = extract_qr_data(res)
    else:
        # Already exists, connect to get QR
        print(f"Instance '{args.instance}' found (state: {current_state}). Connecting...")
        code, res = api_request(
            f"{base_url}/instance/connect/{args.instance}", apikey=apikey
        )
        qr_code_str, qr_b64 = extract_qr_data(res)

    # If QR data wasn't in the initial response, give it up to 5 seconds to generate
    if not qr_b64 and not qr_code_str:
        for _ in range(5):
            time.sleep(1)
            code, res = api_request(
                f"{base_url}/instance/connect/{args.instance}", apikey=apikey
            )
            qr_code_str, qr_b64 = extract_qr_data(res)
            if qr_b64 or qr_code_str:
                break

    # Save and render QR
    if qr_b64:
        save_qr_png(qr_b64)
    if qr_code_str:
        rendered = render_ascii_qr(qr_code_str)
        if not rendered and not qr_b64:
            print(f"QR String: {qr_code_str}")
    elif not qr_b64:
        print("Note: No QR code returned yet (instance may already be connecting or open).")

    if args.check_only:
        print("Check-only mode requested. Instance validated successfully.")
        sys.exit(0)

    # Polling loop
    print(f"Waiting for WhatsApp mobile pairing (timeout: {args.timeout}s)...")
    start_time = time.time()
    while time.time() - start_time < args.timeout:
        time.sleep(args.interval)
        code, res = api_request(state_url, apikey=apikey)
        if code == 200 and isinstance(res, dict):
            state = res.get("instance", {}).get("state")
            if state == "open":
                print(f"\nSUCCESS: Instance '{args.instance}' is now connected and OPEN!")
                if QR_PNG_PATH.exists():
                    try:
                        QR_PNG_PATH.unlink()
                    except Exception:
                        pass
                sys.exit(0)
            elif state:
                print(f"State: {state}...", end="\r", flush=True)

    print(
        f"\nTIMEOUT: Did not receive open connection state within {args.timeout}s.",
        file=sys.stderr,
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
