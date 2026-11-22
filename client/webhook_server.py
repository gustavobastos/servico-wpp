#!/usr/bin/env python3
"""
Local webhook receiver daemon for Evolution API.
Binds strictly to 127.0.0.1:8090 using ThreadingHTTPServer to ingest, parse,
and log incoming WhatsApp messages and delivery events.
"""

import argparse
import json
import logging
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOGS_DIR / "webhook.log"
MAX_PAYLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

logger = logging.getLogger("webhook_receiver")


def setup_logging() -> None:
    """Configure structured logging to both stdout and logs/webhook.log."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] [Webhook] %(message)s"
        )

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)


setup_logging()


class WebhookHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Evolution API webhook dispatches and health checks."""

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress default stderr logging in favor of our structured logger."""
        return

    def _send_json(self, status: int, data: Dict[str, Any]) -> None:
        """Helper to serialize and respond with JSON payload."""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Handle GET requests (e.g. /health)."""
        clean_path = self.path.split("?")[0].rstrip("/")
        if clean_path == "/health":
            self._send_json(
                HTTPStatus.OK,
                {"status": "healthy", "service": "webhook_server"},
            )
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})

    def do_POST(self) -> None:
        """Handle incoming webhook events from Evolution API."""
        clean_path = self.path.split("?")[0].rstrip("/")
        if clean_path not in ("/webhook", ""):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})
            return

        content_length_hdr = self.headers.get("Content-Length")
        if not content_length_hdr:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Missing Content-Length header"},
            )
            return

        try:
            content_length = int(content_length_hdr)
        except ValueError:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Invalid Content-Length header"},
            )
            return

        if content_length > MAX_PAYLOAD_BYTES:
            logger.warning(
                "Received payload exceeding 10MB limit (%d bytes)", content_length
            )
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": "Payload Too Large: exceeds 10MB cap"},
            )
            return

        try:
            raw_body = self.rfile.read(content_length)
            payload = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError as e:
            logger.warning("Failed to parse JSON body: %s", e)
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Malformed JSON payload"},
            )
            return
        except Exception as e:
            logger.error("Error reading request body: %s", e)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "Internal server error"},
            )
            return

        # Parse Evolution API event payload
        event = payload.get("event", "UNKNOWN")
        instance = payload.get("instance", "UNKNOWN")
        sender = payload.get("sender", "")
        data = payload.get("data", {})

        summary = self._extract_event_summary(event, instance, sender, data)
        logger.info(
            "Event '%s' on instance '%s': %s",
            event,
            instance,
            summary,
        )

        self._send_json(HTTPStatus.OK, {"status": "SUCCESS"})

    def _extract_event_summary(
        self, event: str, instance: str, sender: str, data: Any
    ) -> str:
        """Extract human-readable description from event data."""
        normalized_event = event.upper().replace(".", "_").replace("-", "_")

        if not isinstance(data, dict):
            return f"Raw data: {str(data)[:200]}"

        if normalized_event in ("MESSAGES_UPSERT", "SEND_MESSAGE"):
            key = data.get("key", {})
            msg_id = key.get("id", "N/A")
            remote_jid = key.get("remoteJid", sender)
            msg_content = data.get("message", {})

            # Try extracting text across possible message structures
            text = (
                msg_content.get("conversation")
                or (msg_content.get("extendedTextMessage", {}).get("text") if isinstance(msg_content, dict) else None)
                or (msg_content.get("imageMessage", {}).get("caption") if isinstance(msg_content, dict) else None)
                or (msg_content.get("videoMessage", {}).get("caption") if isinstance(msg_content, dict) else None)
                or ""
            )

            push_name = data.get("pushName", "")
            from_str = f"{push_name} ({remote_jid})" if push_name else remote_jid
            preview = f'"{text}"' if text else "[Media/Non-text message]"
            return f"Msg ID: {msg_id} from {from_str} -> {preview}"

        if normalized_event == "MESSAGES_UPDATE":
            msg_id = data.get("id") or data.get("key", {}).get("id", "N/A")
            status = data.get("status", "N/A")
            return f"Msg ID: {msg_id} status changed to {status}"

        if normalized_event == "CONNECTION_UPDATE":
            state = data.get("state") or data.get("statusReason") or "N/A"
            return f"Connection status: {state}"

        return f"Payload keys: {list(data.keys()) if isinstance(data, dict) else type(data).__name__}"


def start_server(
    host: str = "127.0.0.1", port: int = 8090
) -> ThreadingHTTPServer:
    """Create and return a ThreadingHTTPServer bound to host and port."""
    setup_logging()
    server_address = (host, port)
    server = ThreadingHTTPServer(server_address, WebhookHandler)
    logger.info("Webhook server initialized and listening on http://%s:%d", host, port)
    return server


def main() -> None:
    """CLI entrypoint for running the webhook server daemon."""
    parser = argparse.ArgumentParser(
        description="Local webhook receiver for Evolution API"
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host address to bind strictly to (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8090,
        help="Port number to bind to (default: 8090)",
    )

    args = parser.parse_args()

    # Enforce loopback security check
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        logger.error(
            "Security policy violation: Server must bind to local loopback (127.0.0.1), got '%s'",
            args.host,
        )
        sys.exit(1)

    server = start_server(args.host, args.port)
    print(f"Webhook server running at http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutdown signal received, shutting down server...")
    finally:
        server.server_close()
        logger.info("Webhook server stopped.")


if __name__ == "__main__":
    main()
