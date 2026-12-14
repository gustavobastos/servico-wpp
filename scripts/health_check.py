#!/usr/bin/env python3
"""
Health monitor for the WhatsApp gateway.

Detects the "send works, receive silently broken" failure mode:
  1. Instance connection state is not 'open'.
  2. Burst of Signal decrypt errors in the API log.
  3. No 'messages.upsert' webhook event for too long (silence heartbeat).

Usage:
  python3 scripts/health_check.py          # one check, exit 1 if unhealthy
  python3 scripts/health_check.py --loop   # daemon mode (used by PM2)

Optional env (.env): HEALTH_INSTANCE (default 'pessoal'),
HEALTH_INTERVAL_SEC (300), HEALTH_DECRYPT_THRESHOLD (5),
HEALTH_DECRYPT_WINDOW_MIN (60), HEALTH_SILENCE_HOURS (6),
HEALTH_ALERT_COOLDOWN_MIN (60). Email alerts reuse PAIR_EMAIL_* / PAIR_SMTP_*.
"""

import argparse
import json
import os
import re
import smtplib
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
API_LOGS = [LOGS / "api-out.log", LOGS / "api-error.log"]
WEBHOOK_LOG = LOGS / "webhook-out.log"
STATE_FILE = LOGS / "health_state.json"
HEALTH_LOG = LOGS / "health.log"

TS_RE = re.compile(r"^(?:\d+\|[\w-]+\s*\|\s*)?(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}):")
DECRYPT_RE = re.compile(r"No session found to decrypt|Bad MAC|Failed to decrypt", re.I)
UPSERT_RE = re.compile(r"Event 'messages\.upsert'")


def load_env():
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"'")
    return {**env, **{k: v for k, v in os.environ.items() if k not in env}}


def tail_lines(path, max_bytes=2_000_000):
    if not path.exists():
        return []
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - max_bytes))
        return f.read().decode("utf-8", "replace").splitlines()


def parse_ts(line):
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def check_connection(env, instance):
    port = env.get("SERVER_PORT", "28080")
    key = env.get("AUTHENTICATION_API_KEY", "")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/instance/connectionState/{instance}",
        headers={"apikey": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            state = json.load(r).get("instance", {}).get("state")
    except Exception as e:
        return f"API inacessível: {e}"
    if state != "open":
        return f"Instância '{instance}' em estado '{state}' (esperado 'open')"
    return None


def check_decrypt(window_min, threshold):
    since = datetime.now() - timedelta(minutes=window_min)
    count = 0
    for path in API_LOGS:
        for line in tail_lines(path):
            ts = parse_ts(line)
            if ts and ts >= since and DECRYPT_RE.search(line):
                count += 1
    if count >= threshold:
        return (
            f"{count} erros de decifragem nos últimos {window_min} min "
            "(sessões Signal possivelmente dessincronizadas)"
        )
    return None


def check_silence(hours):
    last = None
    for line in tail_lines(WEBHOOK_LOG):
        if UPSERT_RE.search(line):
            ts = parse_ts(line)
            if ts:
                last = ts
    if last is None:
        return "Nenhum evento messages.upsert encontrado no log do webhook"
    age = datetime.now() - last
    if age > timedelta(hours=hours):
        return (
            f"Sem messages.upsert há {age.total_seconds() / 3600:.1f}h "
            f"(último: {last:%Y-%m-%d %H:%M:%S})"
        )
    return None


def send_email(env, subject, body):
    sender, to, pw = (
        env.get("PAIR_EMAIL_FROM"),
        env.get("PAIR_EMAIL_TO"),
        env.get("PAIR_EMAIL_APP_PASSWORD"),
    )
    if not (sender and to and pw):
        return False
    host = env.get("PAIR_SMTP_HOST") or "smtp.gmail.com"
    try:
        port = int(env.get("PAIR_SMTP_PORT") or 465)
    except ValueError:
        port = 465
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, to
    msg.set_content(body)
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as s:
                s.login(sender, pw)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as s:
                s.starttls()
                s.login(sender, pw)
                s.send_message(msg)
        return True
    except Exception as e:
        print(f"WARNING: falha ao enviar e-mail de alerta: {e}", file=sys.stderr)
        return False


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        LOGS.mkdir(exist_ok=True)
        with open(HEALTH_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def run_once(env):
    instance = env.get("HEALTH_INSTANCE", "pessoal")
    problems = [
        p
        for p in (
            check_connection(env, instance),
            check_decrypt(
                int(env.get("HEALTH_DECRYPT_WINDOW_MIN", 60)),
                int(env.get("HEALTH_DECRYPT_THRESHOLD", 5)),
            ),
            check_silence(float(env.get("HEALTH_SILENCE_HOURS", 6))),
        )
        if p
    ]
    if not problems:
        log("OK")
        return True

    for p in problems:
        log(f"PROBLEMA: {p}")

    cooldown = int(env.get("HEALTH_ALERT_COOLDOWN_MIN", 60)) * 60
    try:
        last_alert = json.loads(STATE_FILE.read_text()).get("last_alert", 0)
    except (OSError, ValueError):
        last_alert = 0
    if time.time() - last_alert >= cooldown:
        body = "\n".join(f"- {p}" for p in problems) + (
            "\n\nSugestão: pm2 restart evolution-api; se persistir, "
            "logout + python3 scripts/pair.py"
        )
        if send_email(env, f"[servico-wpp] Alerta de saúde ({instance})", body):
            log("Alerta enviado por e-mail")
        try:
            STATE_FILE.write_text(json.dumps({"last_alert": time.time()}))
        except OSError:
            pass
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    env = load_env()
    if not args.loop:
        sys.exit(0 if run_once(env) else 1)
    interval = int(env.get("HEALTH_INTERVAL_SEC", 300))
    while True:
        try:
            run_once(load_env())
        except Exception as e:
            log(f"ERRO no health check: {e}")
        time.sleep(interval)


if __name__ == "__main__":
    main()
