#!/usr/bin/env python3
"""
Local webhook receiver daemon for Evolution API.
Binds strictly to 127.0.0.1:28090 using ThreadingHTTPServer to ingest, parse,
and log incoming WhatsApp messages and delivery events, and routes `nutria`
commands from registered user conversations to RabbitMQ (`q.nutria.in.wpp`).
"""

import argparse
from collections import deque
from dataclasses import dataclass
import json
import logging
import os
import re
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Sequence, Tuple

import pika
import pika.exceptions

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from client.whatsapp_client import load_dotenv, sanitize_brazilian_number

LOGS_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOGS_DIR / "webhook.log"
MAX_PAYLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

NUTRIA_PREFIX_RE = re.compile(r"^\s*nutria(?:[\s,:;\-–—!]+|$)(.*)$", re.IGNORECASE | re.DOTALL)
IVO_PREFIX_RE = re.compile(r"^\s*ivo(?:[\s,:;\-–—!]+|$)(.*)$", re.IGNORECASE | re.DOTALL)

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


@dataclass(frozen=True)
class NutriaRouterConfig:
    """Configuration for inbound webhook prefix filtering and RabbitMQ publishing."""

    host: str = "127.0.0.1"
    port: int = 5672
    vhost: str = "nutria_ext_wpp"
    user: str = "guest"
    password: str = "guest"
    in_queue: str = "q.nutria.in.wpp"
    in_dlq: str = "q.nutria.in.wpp.dlq"
    in_exchange: str = "dlx.nutria"
    in_routing_key: str = "mensagem.do.usuario"
    dlx: str = "dlx.nutria"
    delivery_limit: Optional[int] = 3
    message_ttl: Optional[int] = None
    heartbeat: int = 60
    allowed_numbers: Tuple[str, ...] = ("31993142803",)
    allowed_lids: Tuple[str, ...] = ()

    @staticmethod
    def _parse_allowed_numbers(raw_numbers: str) -> Tuple[str, ...]:
        return tuple(n.strip() for n in raw_numbers.split(",") if n.strip())

    @staticmethod
    def _parse_allowed_lids(raw_lids: str) -> Tuple[str, ...]:
        return tuple(re.sub(r"\D", "", lid) for lid in raw_lids.split(",") if re.sub(r"\D", "", lid))

    @classmethod
    def from_env(cls, dotenv_path: Optional[Path] = None) -> "NutriaRouterConfig":
        """Load Nutria router and RabbitMQ configuration from env and .env."""
        env_file = load_dotenv(dotenv_path) if dotenv_path else load_dotenv()

        def get_val(key: str, default: str) -> str:
            return os.environ.get(key) or env_file.get(key) or default

        return cls(
            host=get_val("RABBITMQ_HOST", "127.0.0.1"),
            port=int(get_val("RABBITMQ_PORT", "5672")),
            vhost=get_val("RABBITMQ_VHOST", "nutria_ext_wpp"),
            user=get_val("RABBITMQ_USER", "guest"),
            password=get_val("RABBITMQ_PASS", "guest"),
            in_queue=get_val("RABBITMQ_IN_QUEUE", "q.nutria.in.wpp"),
            in_dlq=get_val("RABBITMQ_IN_DLQ", "q.nutria.in.wpp.dlq"),
            in_exchange=get_val("RABBITMQ_IN_EXCHANGE", get_val("RABBITMQ_DLX", "dlx.nutria")),
            in_routing_key=get_val("RABBITMQ_IN_ROUTING_KEY", "mensagem.do.usuario"),
            dlx=get_val("RABBITMQ_DLX", "dlx.nutria"),
            delivery_limit=int(get_val("RABBITMQ_IN_DELIVERY_LIMIT", "3")),
            heartbeat=int(get_val("RABBITMQ_HEARTBEAT", "60")),
            allowed_numbers=cls._parse_allowed_numbers(
                get_val("NUTRIA_ALLOWED_NUMBERS", "31993142803")
            ),
            allowed_lids=cls._parse_allowed_lids(get_val("NUTRIA_ALLOWED_LIDS", "")),
        )

    @classmethod
    def ivo_from_env(cls, dotenv_path: Optional[Path] = None) -> "NutriaRouterConfig":
        """Load Controle de Investimentos (Ivo) inbound router and RabbitMQ configuration."""
        env_file = load_dotenv(dotenv_path) if dotenv_path else load_dotenv()

        def get_val(key: str, default: str) -> str:
            return os.environ.get(key) or env_file.get(key) or default

        ttl_raw = get_val("RABBITMQ_IVO_IN_TTL", "120").strip()
        message_ttl = int(ttl_raw) if ttl_raw else None

        dl_raw = get_val("RABBITMQ_IVO_IN_DELIVERY_LIMIT", "").strip()
        delivery_limit = int(dl_raw) if dl_raw else None

        dlx = get_val("RABBITMQ_IVO_DLX", "dlx.ivo")
        allowed_raw = get_val(
            "IVO_ALLOWED_NUMBERS",
            get_val("NUTRIA_ALLOWED_NUMBERS", "31993142803"),
        )

        return cls(
            host=get_val("RABBITMQ_HOST", "127.0.0.1"),
            port=int(get_val("RABBITMQ_PORT", "5672")),
            vhost=get_val("RABBITMQ_IVO_VHOST", "ivo_ext_wpp"),
            user=get_val("RABBITMQ_USER", "guest"),
            password=get_val("RABBITMQ_PASS", "guest"),
            in_queue=get_val("RABBITMQ_IVO_IN_QUEUE", "q.ivo.in.wpp"),
            in_dlq=get_val("RABBITMQ_IVO_IN_DLQ", "q.ivo.in.wpp.dlq"),
            in_exchange=get_val("RABBITMQ_IVO_IN_EXCHANGE", dlx),
            in_routing_key=get_val("RABBITMQ_IVO_IN_ROUTING_KEY", "ivo.in.mensagemdousuario"),
            dlx=dlx,
            delivery_limit=delivery_limit,
            message_ttl=message_ttl,
            heartbeat=int(get_val("RABBITMQ_HEARTBEAT", "60")),
            allowed_numbers=cls._parse_allowed_numbers(allowed_raw),
            allowed_lids=cls._parse_allowed_lids(
                get_val("IVO_ALLOWED_LIDS", get_val("NUTRIA_ALLOWED_LIDS", ""))
            ),
        )


def build_allowed_number_map(numbers: Sequence[str]) -> Dict[str, str]:
    """
    Build a lookup map from Brazilian JID digit variants (with/without 9th digit)
    to the canonical 55+DDD+number form.
    """
    allowed_map: Dict[str, str] = {}
    for raw in numbers:
        canonical = sanitize_brazilian_number(raw)
        allowed_map[canonical] = canonical
        if len(canonical) == 13 and canonical[4] == "9":
            without_nine = canonical[:4] + canonical[5:]
            allowed_map.setdefault(without_nine, canonical)
        elif len(canonical) == 12:
            with_nine = canonical[:4] + "9" + canonical[4:]
            allowed_map.setdefault(with_nine, canonical)
    return allowed_map


def extract_jid_digits(jid: Any) -> Optional[str]:
    """
    Extract phone digits from a 1:1 WhatsApp JID (e.g. '553193142803@s.whatsapp.net').
    Returns None for group, broadcast, newsletter, or LID JIDs.
    """
    if not isinstance(jid, str) or not jid.strip():
        return None
    cleaned = jid.strip()
    if "@" in cleaned:
        user_part, domain = cleaned.split("@", 1)
        if domain.lower() not in ("s.whatsapp.net", "c.us"):
            return None
    else:
        user_part = cleaned

    user_part = user_part.split(":", 1)[0]
    digits = re.sub(r"\D", "", user_part)
    return digits or None


def extract_lid_digits(jid: Any) -> Optional[str]:
    """Extract digits from a 1:1 WhatsApp LID JID (e.g. '256525612384302@lid')."""
    if not isinstance(jid, str) or not jid.strip():
        return None
    cleaned = jid.strip()
    if "@" not in cleaned:
        return None
    user_part, domain = cleaned.split("@", 1)
    if domain.lower() != "lid":
        return None
    user_part = user_part.split(":", 1)[0]
    digits = re.sub(r"\D", "", user_part)
    return digits or None


def resolve_registered_number(
    key: Dict[str, Any],
    sender: str,
    allowed_map: Dict[str, str],
    allowed_lids: Sequence[str] = (),
) -> Optional[str]:
    """
    Return the canonical registered number if the conversation JID belongs to
    a registered number (or an authorized 1:1 @lid JID), otherwise None.
    """
    candidates = [key.get("remoteJid"), key.get("remoteJidAlt")]
    if not any(candidates):
        candidates.append(sender)

    for candidate in candidates:
        digits = extract_jid_digits(candidate)
        if digits and digits in allowed_map:
            return allowed_map[digits]

    lid_digits = extract_lid_digits(key.get("remoteJid"))
    if lid_digits:
        if key.get("fromMe") is True:
            sender_digits = extract_jid_digits(sender)
            if sender_digits and sender_digits in allowed_map:
                return allowed_map[sender_digits]
        if allowed_lids and lid_digits in set(allowed_lids) and allowed_map:
            sender_digits = extract_jid_digits(sender)
            if sender_digits and sender_digits in allowed_map:
                return allowed_map[sender_digits]
            return next(iter(allowed_map.values()))
    return None


def extract_message_text(data: Dict[str, Any]) -> str:
    """Extract text or caption from an Evolution API message payload."""
    msg_content = data.get("message")
    if not isinstance(msg_content, dict):
        return ""

    if isinstance(msg_content.get("ephemeralMessage"), dict):
        inner = msg_content["ephemeralMessage"].get("message")
        if isinstance(inner, dict):
            msg_content = inner
    elif isinstance(msg_content.get("viewOnceMessage"), dict):
        inner = msg_content["viewOnceMessage"].get("message")
        if isinstance(inner, dict):
            msg_content = inner

    return (
        msg_content.get("conversation")
        or (
            msg_content.get("extendedTextMessage", {}).get("text")
            if isinstance(msg_content.get("extendedTextMessage"), dict)
            else None
        )
        or (
            msg_content.get("imageMessage", {}).get("caption")
            if isinstance(msg_content.get("imageMessage"), dict)
            else None
        )
        or (
            msg_content.get("videoMessage", {}).get("caption")
            if isinstance(msg_content.get("videoMessage"), dict)
            else None
        )
        or ""
    )


def _strip_prefix_regex(text: str, pattern: re.Pattern) -> Optional[str]:
    """Strip a compiled command prefix regex and return non-empty remainder, else None."""
    if not isinstance(text, str) or not text:
        return None
    match = pattern.match(text)
    if not match:
        return None
    cleaned = match.group(1).strip()
    return cleaned or None


def strip_nutria_prefix(text: str) -> Optional[str]:
    """
    If text starts with 'nutria' (case-insensitive, followed by whitespace or EOL),
    return the remaining message stripped of surrounding whitespace; otherwise None.
    Returns None if nothing remains after stripping the prefix.
    """
    return _strip_prefix_regex(text, NUTRIA_PREFIX_RE)


def strip_ivo_prefix(text: str) -> Optional[str]:
    """
    If text starts with 'ivo' (case-insensitive, followed by whitespace or EOL),
    return the remaining message stripped of surrounding whitespace; otherwise None.
    Returns None if nothing remains after stripping the prefix.
    """
    return _strip_prefix_regex(text, IVO_PREFIX_RE)


class RabbitMQInboundPublisher:
    """Thread-safe RabbitMQ publisher for inbound Nutria messages (`q.nutria.in.wpp`)."""

    def __init__(self, config: NutriaRouterConfig):
        self.config = config
        self._lock = threading.Lock()
        self._connection: Optional[pika.BlockingConnection] = None
        self._channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None

    def _connect(self) -> None:
        credentials = pika.PlainCredentials(self.config.user, self.config.password)
        params = pika.ConnectionParameters(
            host=self.config.host,
            port=self.config.port,
            virtual_host=self.config.vhost,
            credentials=credentials,
            heartbeat=self.config.heartbeat,
        )
        self._connection = pika.BlockingConnection(params)
        self._channel = self._connection.channel()
        self._ensure_topology()

    def _ensure_topology(self) -> None:
        assert self._channel is not None
        assert self._connection is not None
        try:
            self._channel.queue_declare(queue=self.config.in_queue, passive=True)
        except pika.exceptions.ChannelClosedByBroker:
            self._channel = self._connection.channel()
            self._channel.exchange_declare(
                exchange=self.config.dlx, exchange_type="direct", durable=True
            )
            self._channel.queue_declare(
                queue=self.config.in_dlq,
                durable=True,
                arguments={"x-queue-type": "quorum"},
            )
            self._channel.queue_bind(
                queue=self.config.in_dlq,
                exchange=self.config.dlx,
                routing_key=self.config.in_dlq,
            )
            queue_args: Dict[str, Any] = {
                "x-queue-type": "quorum",
                "x-dead-letter-exchange": self.config.dlx,
            }
            if self.config.delivery_limit is not None:
                queue_args["x-dead-letter-routing-key"] = self.config.in_dlq
                queue_args["x-delivery-limit"] = self.config.delivery_limit
            if self.config.message_ttl is not None:
                queue_args["x-message-ttl"] = self.config.message_ttl
            self._channel.queue_declare(
                queue=self.config.in_queue,
                durable=True,
                arguments=queue_args,
            )
            if self.config.in_exchange != self.config.dlx:
                self._channel.exchange_declare(
                    exchange=self.config.in_exchange, exchange_type="direct", durable=True
                )
            self._channel.queue_bind(
                queue=self.config.in_queue,
                exchange=self.config.in_exchange,
                routing_key=self.config.in_routing_key,
            )

    def _close_unlocked(self) -> None:
        if self._connection is not None:
            try:
                if self._connection.is_open:
                    self._connection.close()
            except Exception:
                pass
        self._connection = None
        self._channel = None

    def close(self) -> None:
        """Close RabbitMQ connection if open."""
        with self._lock:
            self._close_unlocked()

    def publish(self, payload: Dict[str, Any]) -> None:
        """Publish a JSON payload to the configured inbound RabbitMQ queue."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        props = pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json",
        )
        with self._lock:
            for attempt in range(2):
                try:
                    if (
                        self._connection is None
                        or self._connection.is_closed
                        or self._channel is None
                        or self._channel.is_closed
                    ):
                        self._connect()
                    assert self._channel is not None
                    self._channel.basic_publish(
                        exchange=self.config.in_exchange,
                        routing_key=self.config.in_routing_key,
                        body=body,
                        properties=props,
                    )
                    return
                except pika.exceptions.AMQPError:
                    self._close_unlocked()
                    if attempt == 1:
                        raise


class NutriaWebhookServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying Nutria and Ivo routing state and RabbitMQ publishers."""

    def __init__(
        self,
        server_address: Tuple[str, int],
        RequestHandlerClass: Any,
        router_config: Optional[NutriaRouterConfig] = None,
        publisher: Optional[Any] = None,
        ivo_router_config: Optional[NutriaRouterConfig] = None,
        ivo_publisher: Optional[Any] = None,
    ):
        self.router_config = router_config or NutriaRouterConfig.from_env()
        self.allowed_number_map = build_allowed_number_map(
            self.router_config.allowed_numbers
        )
        self.publisher = (
            publisher
            if publisher is not None
            else RabbitMQInboundPublisher(self.router_config)
        )

        self.ivo_router_config = ivo_router_config or NutriaRouterConfig.ivo_from_env()
        self.ivo_allowed_number_map = build_allowed_number_map(
            self.ivo_router_config.allowed_numbers
        )
        self.ivo_publisher = (
            ivo_publisher
            if ivo_publisher is not None
            else RabbitMQInboundPublisher(self.ivo_router_config)
        )

        self._seen_msg_ids: Deque[str] = deque(maxlen=512)
        self._seen_lock = threading.Lock()
        super().__init__(server_address, RequestHandlerClass)

    def mark_message_seen(self, msg_id: str) -> bool:
        """
        Record msg_id and return True if it has NOT been seen before.
        Returns True always if msg_id is empty.
        """
        if not msg_id:
            return True
        with self._seen_lock:
            if msg_id in self._seen_msg_ids:
                return False
            self._seen_msg_ids.append(msg_id)
            return True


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

        self._route_inbound_if_applicable(event, instance, sender, data)

        self._send_json(HTTPStatus.OK, {"status": "SUCCESS"})

    def _route_inbound_if_applicable(
        self, event: str, instance: str, sender: str, data: Any
    ) -> None:
        """
        If event is MESSAGES_UPSERT from a registered conversation and text
        starts with 'nutria' or 'ivo', strip the prefix and publish to the
        corresponding inbound RabbitMQ queue.
        """
        normalized_event = event.upper().replace(".", "_").replace("-", "_")
        if normalized_event != "MESSAGES_UPSERT" or not isinstance(data, dict):
            return

        server = self.server
        if not isinstance(server, NutriaWebhookServer):
            return

        key = data.get("key")
        if not isinstance(key, dict):
            return

        raw_text = extract_message_text(data)
        if not raw_text:
            return

        routes = (
            ("Nutria", strip_nutria_prefix, server.allowed_number_map, server.router_config, server.publisher),
            ("Ivo", strip_ivo_prefix, server.ivo_allowed_number_map, server.ivo_router_config, server.ivo_publisher),
        )

        for label, strip_fn, allowed_map, cfg, pub in routes:
            if pub is None:
                continue
            cleaned_text = strip_fn(raw_text)
            if not cleaned_text:
                continue

            registered_number = resolve_registered_number(
                key, sender, allowed_map, cfg.allowed_lids
            )
            if not registered_number:
                continue

            msg_id = str(key.get("id") or "")
            if not server.mark_message_seen(msg_id):
                logger.info("Skipping duplicate %s message id=%s", label, msg_id)
                return

            outbound_payload = {
                "from": registered_number,
                "text": cleaned_text,
                "instance": instance,
                "message_id": msg_id,
                "timestamp": data.get("messageTimestamp"),
            }

            try:
                pub.publish(outbound_payload)
                logger.info(
                    "Routed %s message id=%s from=%s to queue '%s'",
                    label,
                    msg_id or "N/A",
                    registered_number,
                    cfg.in_queue,
                )
            except Exception as exc:
                logger.error(
                    "Failed to publish %s message id=%s to queue '%s': %s",
                    label,
                    msg_id or "N/A",
                    cfg.in_queue,
                    exc,
                )
            return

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
            text = extract_message_text(data)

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
    host: str = "127.0.0.1",
    port: int = 28090,
    router_config: Optional[NutriaRouterConfig] = None,
    publisher: Optional[Any] = None,
    ivo_router_config: Optional[NutriaRouterConfig] = None,
    ivo_publisher: Optional[Any] = None,
) -> NutriaWebhookServer:
    """Create and return a NutriaWebhookServer bound to host and port."""
    setup_logging()
    server_address = (host, port)
    server = NutriaWebhookServer(
        server_address,
        WebhookHandler,
        router_config=router_config,
        publisher=publisher,
        ivo_router_config=ivo_router_config,
        ivo_publisher=ivo_publisher,
    )
    logger.info("Webhook server initialized and listening on http://%s:%d", host, port)
    return server


def main() -> None:
    """CLI entrypoint for running the webhook server daemon."""
    env = load_dotenv()
    default_host = os.environ.get("WEBHOOK_HOST") or env.get("WEBHOOK_HOST") or "127.0.0.1"
    default_port = int(os.environ.get("WEBHOOK_PORT") or env.get("WEBHOOK_PORT") or "28090")

    parser = argparse.ArgumentParser(
        description="Local webhook receiver for Evolution API"
    )
    parser.add_argument(
        "--host",
        default=default_host,
        help=f"Host address to bind strictly to (default: {default_host})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=default_port,
        help=f"Port number to bind to (default: {default_port})",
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
        if isinstance(server.publisher, RabbitMQInboundPublisher):
            server.publisher.close()
        if isinstance(server.ivo_publisher, RabbitMQInboundPublisher):
            server.ivo_publisher.close()
        server.server_close()
        logger.info("Webhook server stopped.")


if __name__ == "__main__":
    main()
