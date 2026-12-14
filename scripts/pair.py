#!/usr/bin/env python3
"""
WhatsApp session pairing CLI for Evolution API.
Provisions instance, renders QR code to terminal and qr.png,
and polls connection status until authenticated.
"""

import argparse
import base64
from email.message import EmailMessage
from email.utils import make_msgid
import html
import json
import os
import re
import smtplib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOTENV_PATH = PROJECT_ROOT / ".env"
QR_PNG_PATH = PROJECT_ROOT / "qr.png"
EVOLUTION_DIR = PROJECT_ROOT / "evolution-api"
DEFAULT_LOG_FILES = [
    PROJECT_ROOT / "logs" / "api-out.log",
    PROJECT_ROOT / "logs" / "api-error.log",
]
DEFAULT_WEBHOOK_EVENTS = (
    "MESSAGES_UPSERT",
    "SEND_MESSAGE",
    "CONNECTION_UPDATE",
    "MESSAGES_UPDATE",
)

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")
PM2_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T(\d{2}:\d{2}:\d{2})):\s*(.*)$")
EVOLUTION_LOG_RE = re.compile(
    r"\[Evolution API\]\s*(?:\[(?P<inst>[^\]]+)\])?.*?\b(?P<level>INFO|WARN|ERROR|DEBUG|LOG)\b\s*\[(?P<svc>[^\]]+)\]\s*(?:\[[^\]]+\]\s*)?(?P<msg>.+)$"
)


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
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme and parsed.netloc:
        headers["Origin"] = f"{parsed.scheme}://{parsed.netloc}"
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


def resolve_webhook_url(env_vars, override=None):
    """Resolve the local Evolution API webhook destination URL."""
    if override:
        return override.strip()
    webhook_host = (
        os.environ.get("WEBHOOK_HOST")
        or env_vars.get("WEBHOOK_HOST")
        or "127.0.0.1"
    ).strip()
    webhook_port = (
        os.environ.get("WEBHOOK_PORT")
        or env_vars.get("WEBHOOK_PORT")
        or "28090"
    ).strip()
    return f"http://{webhook_host}:{webhook_port}/webhook"


def ensure_webhook(
    base_url,
    instance,
    apikey,
    webhook_url,
    events=None,
):
    """Ensure the Evolution API instance has the local webhook configured and enabled."""
    desired_events = list(events or DEFAULT_WEBHOOK_EVENTS)

    find_url = f"{base_url}/webhook/find/{instance}"
    code, existing = api_request(find_url, apikey=apikey)
    if code == 200 and isinstance(existing, dict):
        existing_events = existing.get("events") or []
        if (
            existing.get("enabled") is True
            and existing.get("url") == webhook_url
            and existing.get("webhookByEvents") is False
            and set(desired_events).issubset(set(existing_events))
        ):
            print(f"Webhook already configured for '{instance}' -> {webhook_url}")
            return True

    set_url = f"{base_url}/webhook/set/{instance}"
    payload = {
        "webhook": {
            "enabled": True,
            "url": webhook_url,
            "byEvents": False,
            "base64": False,
            "events": desired_events,
        }
    }
    code, res = api_request(set_url, method="POST", data=payload, apikey=apikey)
    if code in (200, 201):
        print(f"Webhook configured for '{instance}' -> {webhook_url}")
        return True

    print(
        f"WARNING: Failed to configure webhook for '{instance}' (HTTP {code}): {res}",
        file=sys.stderr,
    )
    return False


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


def send_qr_email(
    env_vars,
    instance,
    qr_png_path=QR_PNG_PATH,
    qr_code_str=None,
):
    """Send the pairing QR code image via SMTP email if configured."""
    email_from = env_vars.get("PAIR_EMAIL_FROM") or os.environ.get("PAIR_EMAIL_FROM")
    email_to = env_vars.get("PAIR_EMAIL_TO") or os.environ.get("PAIR_EMAIL_TO")
    app_password = env_vars.get("PAIR_EMAIL_APP_PASSWORD") or os.environ.get(
        "PAIR_EMAIL_APP_PASSWORD"
    )
    if not (email_from and email_to and app_password):
        return False

    smtp_host = (
        env_vars.get("PAIR_SMTP_HOST")
        or os.environ.get("PAIR_SMTP_HOST")
        or "smtp.gmail.com"
    )
    smtp_port_raw = (
        env_vars.get("PAIR_SMTP_PORT")
        or os.environ.get("PAIR_SMTP_PORT")
        or "465"
    )
    try:
        smtp_port = int(smtp_port_raw)
    except ValueError:
        smtp_port = 465

    png_bytes = None
    if qr_png_path is not None:
        png_path = Path(qr_png_path)
        if png_path.exists():
            try:
                png_bytes = png_path.read_bytes()
            except OSError as e:
                print(
                    f"WARNING: Failed to read {png_path} for email: {e}",
                    file=sys.stderr,
                )

    if not png_bytes and not qr_code_str:
        return False

    msg = EmailMessage()
    msg["Subject"] = f"[servico-wpp] QR Code WhatsApp - instância '{instance}'"
    msg["From"] = email_from
    msg["To"] = email_to

    safe_instance = html.escape(str(instance))
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    plain_lines = [
        f"QR Code para pareamento da instância '{instance}' ({timestamp}).",
        "Abra o WhatsApp no celular -> Dispositivos conectados -> Conectar dispositivo e escaneie o QR Code em anexo.",
    ]
    if qr_code_str and not png_bytes:
        plain_lines.append(f"\nQR string: {qr_code_str}")
    msg.set_content("\n".join(plain_lines))

    if png_bytes:
        cid = make_msgid(domain="servico-wpp.local")
        cid_clean = cid[1:-1]
        html_body = (
            "<html><body>"
            f"<p>QR Code para pareamento da instância <strong>{safe_instance}</strong> ({timestamp}).</p>"
            "<p>Abra o WhatsApp no celular → <em>Dispositivos conectados</em> → <em>Conectar dispositivo</em>:</p>"
            f'<p><img src="cid:{cid_clean}" alt="WhatsApp QR Code" style="max-width:320px;" /></p>'
            "</body></html>"
        )
        msg.add_alternative(html_body, subtype="html")
        msg.get_payload()[1].add_related(
            png_bytes, maintype="image", subtype="png", cid=cid
        )
        msg.add_attachment(
            png_bytes, maintype="image", subtype="png", filename="qr.png"
        )

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                server.login(email_from, app_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.starttls()
                server.login(email_from, app_password)
                server.send_message(msg)
        print(f"QR code email sent to {email_to}")
        return True
    except Exception as e:
        print(f"WARNING: Failed to send QR code email: {e}", file=sys.stderr)
        return False


def now_hms():
    """Return current local time as HH:MM:SS."""
    return datetime.now().strftime("%H:%M:%S")


class LogTailer:
    """Non-blocking tailer for Evolution API PM2 log files."""

    def __init__(self, paths=None):
        self.paths = [Path(p) for p in (paths or DEFAULT_LOG_FILES)]
        self.offsets = {}
        self.buffers = {}

    def seek_to_end(self):
        """Position offsets at the current end of each existing log file."""
        for path in self.paths:
            if path.exists():
                try:
                    self.offsets[path] = path.stat().st_size
                except OSError:
                    self.offsets[path] = 0
            else:
                self.offsets[path] = 0
            self.buffers[path] = ""

    def read_new_lines(self):
        """Read any newly appended complete lines from tracked log files."""
        lines = []
        for path in self.paths:
            if not path.exists():
                continue
            try:
                size = path.stat().st_size
                offset = self.offsets.get(path, 0)
                if size < offset:
                    offset = 0
                    self.buffers[path] = ""
                if size == offset:
                    continue
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    f.seek(offset)
                    chunk = f.read()
                    self.offsets[path] = f.tell()
            except OSError:
                continue

            if not chunk:
                continue
            combined = self.buffers.get(path, "") + chunk
            parts = combined.splitlines(keepends=True)
            complete = []
            remainder = ""
            for part in parts:
                if part.endswith(("\n", "\r")):
                    complete.append(part.rstrip("\r\n"))
                else:
                    remainder = part
            self.buffers[path] = remainder
            for line in complete:
                if line.strip():
                    lines.append((path.name, line))
        return lines


def parse_api_log_line(source_name, raw_line, instance, raw=False):
    """Parse and format an Evolution API log line for terminal display.

    Returns a tuple (formatted_message, diagnostic_key) or None if filtered out.
    """
    clean = ANSI_ESCAPE_RE.sub("", raw_line).strip()
    if not clean:
        return None

    ts = now_hms()
    payload = clean
    m_ts = PM2_TS_RE.match(clean)
    if m_ts:
        ts = m_ts.group(2)
        payload = m_ts.group(3).strip()

    if raw:
        return f"[{ts}] [{source_name}] {payload}", None

    # JSON pino logs (Baileys / socket errors)
    if payload.startswith("{"):
        try:
            obj = json.loads(payload)
        except json.JSONDecodeError:
            return f"[{ts}] [API] {payload}", None
        level_num = obj.get("level", 30)
        level_tag = "API ERROR" if level_num >= 50 else ("API WARN" if level_num >= 40 else "API")
        msg = obj.get("msg") or obj.get("message") or "event"
        err = obj.get("err")
        diag_key = None
        if isinstance(err, dict):
            err_msg = err.get("message", "")
            status_code = None
            output = err.get("output")
            if isinstance(output, dict):
                status_code = output.get("statusCode")
            details = []
            if status_code is not None:
                details.append(f"HTTP {status_code}")
                diag_key = str(status_code)
            if err_msg:
                details.append(err_msg)
            suffix = f" ({': '.join(details)})" if details else ""
            return f"[{ts}] [{level_tag}] {msg}{suffix}", diag_key
        return f"[{ts}] [{level_tag}] {msg}", None

    # Standard Evolution API formatted logs
    m_evo = EVOLUTION_LOG_RE.match(payload)
    if m_evo:
        log_inst = m_evo.group("inst")
        level = m_evo.group("level")
        svc = m_evo.group("svc")
        msg = m_evo.group("msg").strip()
        if log_inst and log_inst != instance and level not in ("ERROR", "WARN"):
            return None
        # Skip noisy repetitive startup lines unless they carry useful info
        if svc == "ChannelStartupService" and msg.startswith(("Browser:", "Group Ignore:")):
            return None
        diag_key = None
        for code in ("401", "428", "515"):
            if code in msg:
                diag_key = code
                break
        return f"[{ts}] [{svc}/{level}] {msg}", diag_key

    # Error log stream
    if "error" in source_name:
        return f"[{ts}] [STDERR] {payload}", None

    # Fallback: show lines mentioning the instance or connection/QR keywords
    lowered = payload.lower()
    if instance.lower() in lowered or any(
        kw in lowered for kw in ("qr", "connect", "socket", "baileys", "error", "close", "open")
    ):
        return f"[{ts}] [LOG] {payload}", None

    return None


def get_diagnostic_hint(diag_key):
    """Return an actionable Portuguese hint for known WhatsApp/Baileys status codes."""
    hints = {
        "428": (
            "Dica: erro 428 (Connection Closed) indica falha no handshake com o WhatsApp Web "
            "(verifique rede/firewall/relógio do sistema ou versão do Baileys)."
        ),
        "401": (
            "Dica: erro 401 (Unauthorized) indica sessão invalidada no aparelho; "
            "remova a instância e pareie novamente."
        ),
        "515": (
            "Dica: erro 515 (restart required) costuma ocorrer logo após ler o QR Code; "
            "aguarde a reconexão automática da Evolution API."
        ),
    }
    return hints.get(diag_key)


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
        default=None,
        help="Host:port of Evolution API (default: 127.0.0.1:28080 or from .env)",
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
    parser.add_argument(
        "--no-logs",
        action="store_true",
        help="Disable real-time Evolution API connection log tailing in terminal",
    )
    parser.add_argument(
        "--raw-logs",
        action="store_true",
        help="Show raw unparsed log lines from logs/api-out.log and logs/api-error.log",
    )
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Do not send the generated QR code via email",
    )
    parser.add_argument(
        "--webhook-url",
        default=None,
        help="Webhook URL to configure on the instance (default: http://<WEBHOOK_HOST>:<WEBHOOK_PORT>/webhook)",
    )
    parser.add_argument(
        "--no-webhook",
        action="store_true",
        help="Skip automatic webhook configuration on the Evolution API instance",
    )

    args = parser.parse_args()

    env_vars = parse_dotenv(DOTENV_PATH)
    apikey = env_vars.get("AUTHENTICATION_API_KEY")
    if not apikey:
        print(
            "ERROR: AUTHENTICATION_API_KEY not found in .env file.", file=sys.stderr
        )
        sys.exit(1)

    host = args.host
    if not host:
        port = env_vars.get("SERVER_PORT", "28080")
        host = f"127.0.0.1:{port}"

    base_url = f"http://{host}"
    webhook_url = resolve_webhook_url(env_vars, override=args.webhook_url)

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
        if not args.no_webhook:
            ensure_webhook(base_url, args.instance, apikey, webhook_url)
        sys.exit(0)

    tailer = None if args.no_logs else LogTailer()
    if tailer is not None:
        tailer.seek_to_end()

    log_state = {
        "last_body": None,
        "repeat_count": 0,
        "shown_hints": set(),
    }

    def flush_logs():
        if tailer is None:
            return
        for source_name, raw_line in tailer.read_new_lines():
            parsed = parse_api_log_line(
                source_name, raw_line, args.instance, raw=args.raw_logs
            )
            if not parsed:
                continue
            formatted, diag_key = parsed
            # Collapse identical consecutive messages (ignoring leading [HH:MM:SS])
            body = formatted.split("] ", 1)[1] if "] " in formatted else formatted
            if body == log_state["last_body"]:
                log_state["repeat_count"] += 1
                continue
            if log_state["repeat_count"] > 0:
                print(
                    f"[{now_hms()}] (mensagem anterior repetida {log_state['repeat_count']}x)",
                    flush=True,
                )
                log_state["repeat_count"] = 0
            log_state["last_body"] = body
            print(formatted, flush=True)
            if diag_key and diag_key not in log_state["shown_hints"]:
                hint = get_diagnostic_hint(diag_key)
                if hint:
                    print(f"[{now_hms()}] [DIAG] {hint}", flush=True)
                    log_state["shown_hints"].add(diag_key)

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

    if not args.no_webhook:
        ensure_webhook(base_url, args.instance, apikey, webhook_url)

    # If QR data wasn't in the initial response, give it up to 5 seconds to generate
    if not qr_b64 and not qr_code_str:
        for _ in range(5):
            time.sleep(1)
            flush_logs()
            code, res = api_request(
                f"{base_url}/instance/connect/{args.instance}", apikey=apikey
            )
            qr_code_str, qr_b64 = extract_qr_data(res)
            if qr_b64 or qr_code_str:
                break

    flush_logs()

    # Save and render QR
    if qr_b64:
        save_qr_png(qr_b64)
    if qr_code_str:
        rendered = render_ascii_qr(qr_code_str)
        if not rendered and not qr_b64:
            print(f"QR String: {qr_code_str}")
    elif not qr_b64:
        print("Note: No QR code returned yet (instance may already be connecting or open).")

    if not args.no_email and (qr_b64 or qr_code_str):
        send_qr_email(
            env_vars,
            args.instance,
            qr_png_path=QR_PNG_PATH,
            qr_code_str=qr_code_str,
        )

    if args.check_only:
        flush_logs()
        print("Check-only mode requested. Instance validated successfully.")
        sys.exit(0)

    # Polling loop with real-time log monitoring
    print(f"Waiting for WhatsApp mobile pairing (timeout: {args.timeout}s)...")
    if tailer is not None:
        print(f"[{now_hms()}] [LOG] Acompanhando logs da Evolution API em tempo real (Ctrl+C para sair)...")
    start_time = time.time()
    last_poll = 0.0
    last_state = current_state
    try:
        while time.time() - start_time < args.timeout:
            flush_logs()
            now = time.time()
            if now - last_poll >= args.interval:
                last_poll = now
                code, res = api_request(state_url, apikey=apikey)
                if code == 200 and isinstance(res, dict):
                    state = res.get("instance", {}).get("state")
                    if state and state != last_state:
                        prev = last_state or "unknown"
                        print(f"[{now_hms()}] [STATE] {prev} -> {state}", flush=True)
                        last_state = state
                    if state == "open":
                        flush_logs()
                        print(f"\nSUCCESS: Instance '{args.instance}' is now connected and OPEN!")
                        if QR_PNG_PATH.exists():
                            try:
                                QR_PNG_PATH.unlink()
                            except Exception:
                                pass
                        sys.exit(0)
            time.sleep(0.5)
    except KeyboardInterrupt:
        if log_state["repeat_count"] > 0:
            print(
                f"\n[{now_hms()}] (mensagem anterior repetida {log_state['repeat_count']}x)",
                flush=True,
            )
        print(f"\n[{now_hms()}] Pareamento interrompido pelo usuário.")
        sys.exit(130)

    if log_state["repeat_count"] > 0:
        print(
            f"[{now_hms()}] (mensagem anterior repetida {log_state['repeat_count']}x)",
            flush=True,
        )
    print(
        f"\nTIMEOUT: Did not receive open connection state within {args.timeout}s.",
        file=sys.stderr,
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
