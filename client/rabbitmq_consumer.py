#!/usr/bin/env python3
"""
RabbitMQ outbound consumer for the local WhatsApp gateway.
Consumes messages from configured outbound queues (e.g. `q.nutria.out.wpp` in
vhost `nutria_ext_wpp` and `q.ivo.out.wpp` in vhost `ivo_ext_wpp`) and
dispatches them to WhatsApp via WhatsAppClient (Evolution API).
"""

import argparse
import contextlib
import json
import logging
import os
import random
import signal
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pika
import pika.exceptions

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from client.whatsapp_client import WhatsAppClient, load_dotenv

LOGS_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOGS_DIR / "rabbitmq_consumer.log"

logger = logging.getLogger("rabbitmq_consumer")


def setup_logging() -> None:
    """Configure structured logging to stdout and logs/rabbitmq_consumer.log."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] [RabbitMQ] %(message)s"
        )

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)


@dataclass(frozen=True)
class RabbitMQConfig:
    """Connection and queue configuration for a RabbitMQ outbound consumer."""

    host: str = "127.0.0.1"
    port: int = 5672
    vhost: str = "nutria_ext_wpp"
    user: str = "guest"
    password: str = "guest"
    queue: str = "q.nutria.out.wpp"
    dlq: str = "q.nutria.out.wpp.dlq"
    dlx: str = "dlx.nutria"
    delivery_limit: Optional[int] = 5
    message_ttl: Optional[int] = None
    queue_routing_key: Optional[str] = None
    min_delay: float = 5.0
    max_delay: float = 15.0
    heartbeat: int = 60

    @staticmethod
    def _read_env(dotenv_path: Optional[Path] = None) -> Callable[[str, str], str]:
        env_file = load_dotenv(dotenv_path) if dotenv_path else load_dotenv()

        def get_val(key: str, default: str) -> str:
            return os.environ.get(key) or env_file.get(key) or default

        return get_val

    @staticmethod
    def _validate_delays(min_delay: float, max_delay: float) -> None:
        if min_delay < 0 or max_delay < min_delay:
            raise ValueError(
                f"Invalid delay bounds: min_delay={min_delay}, max_delay={max_delay}"
            )

    @classmethod
    def from_env(cls, dotenv_path: Optional[Path] = None) -> "RabbitMQConfig":
        """Load primary (Nutria) RabbitMQ configuration from environment variables and .env."""
        get_val = cls._read_env(dotenv_path)

        min_delay = float(get_val("RABBITMQ_MIN_DELAY", "5.0"))
        max_delay = float(get_val("RABBITMQ_MAX_DELAY", "15.0"))
        cls._validate_delays(min_delay, max_delay)

        return cls(
            host=get_val("RABBITMQ_HOST", "127.0.0.1"),
            port=int(get_val("RABBITMQ_PORT", "5672")),
            vhost=get_val("RABBITMQ_VHOST", "nutria_ext_wpp"),
            user=get_val("RABBITMQ_USER", "guest"),
            password=get_val("RABBITMQ_PASS", "guest"),
            queue=get_val("RABBITMQ_OUT_QUEUE", "q.nutria.out.wpp"),
            dlq=get_val("RABBITMQ_OUT_DLQ", "q.nutria.out.wpp.dlq"),
            dlx=get_val("RABBITMQ_DLX", "dlx.nutria"),
            delivery_limit=int(get_val("RABBITMQ_OUT_DELIVERY_LIMIT", "5")),
            min_delay=min_delay,
            max_delay=max_delay,
            heartbeat=int(get_val("RABBITMQ_HEARTBEAT", "60")),
        )

    @classmethod
    def ivo_from_env(cls, dotenv_path: Optional[Path] = None) -> "RabbitMQConfig":
        """Load Controle de Investimentos (Ivo) RabbitMQ outbound configuration."""
        get_val = cls._read_env(dotenv_path)

        min_delay = float(get_val("RABBITMQ_MIN_DELAY", "5.0"))
        max_delay = float(get_val("RABBITMQ_MAX_DELAY", "15.0"))
        cls._validate_delays(min_delay, max_delay)

        ttl_raw = get_val("RABBITMQ_IVO_OUT_TTL", "120").strip()
        message_ttl = int(ttl_raw) if ttl_raw else None

        dl_raw = get_val("RABBITMQ_IVO_OUT_DELIVERY_LIMIT", "").strip()
        delivery_limit = int(dl_raw) if dl_raw else None

        rk_raw = get_val("RABBITMQ_IVO_OUT_ROUTING_KEY", "ivo.out.mensagemparaousuario").strip()
        queue_routing_key = rk_raw or None

        return cls(
            host=get_val("RABBITMQ_HOST", "127.0.0.1"),
            port=int(get_val("RABBITMQ_PORT", "5672")),
            vhost=get_val("RABBITMQ_IVO_VHOST", "ivo_ext_wpp"),
            user=get_val("RABBITMQ_USER", "guest"),
            password=get_val("RABBITMQ_PASS", "guest"),
            queue=get_val("RABBITMQ_IVO_OUT_QUEUE", "q.ivo.out.wpp"),
            dlq=get_val("RABBITMQ_IVO_OUT_DLQ", "q.ivo.out.wpp.dlq"),
            dlx=get_val("RABBITMQ_IVO_DLX", "dlx.ivo"),
            delivery_limit=delivery_limit,
            message_ttl=message_ttl,
            queue_routing_key=queue_routing_key,
            min_delay=min_delay,
            max_delay=max_delay,
            heartbeat=int(get_val("RABBITMQ_HEARTBEAT", "60")),
        )


def load_consumer_configs(dotenv_path: Optional[Path] = None) -> List[RabbitMQConfig]:
    """Load all enabled outbound RabbitMQ consumer configurations."""
    configs = [RabbitMQConfig.from_env(dotenv_path)]
    get_val = RabbitMQConfig._read_env(dotenv_path)
    ivo_enabled = get_val("RABBITMQ_IVO_ENABLED", "true").strip().lower()
    if ivo_enabled in ("1", "true", "yes", "on"):
        configs.append(RabbitMQConfig.ivo_from_env(dotenv_path))
    return configs


def parse_outbound_message(body: bytes) -> Tuple[str, str, Optional[str]]:
    """
    Parse and validate an outbound RabbitMQ message payload.

    Accepts UTF-8 JSON object with recipient (`to` | `number` | `phone`),
    message body (`text` | `message` | `body`), and optional `instance`.
    Raises ValueError on malformed or incomplete payloads.
    """
    try:
        raw_text = body.decode("utf-8")
        payload = json.loads(raw_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Malformed JSON payload: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(
            f"Payload must be a JSON object, got {type(payload).__name__}"
        )

    recipient = payload.get("to") or payload.get("number") or payload.get("phone")
    text = payload.get("text") or payload.get("message") or payload.get("body")
    instance = payload.get("instance")

    if not isinstance(recipient, str) or not recipient.strip():
        raise ValueError("Missing or empty recipient field ('to'/'number'/'phone')")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing or empty message field ('text'/'message'/'body')")
    if instance is not None and (not isinstance(instance, str) or not instance.strip()):
        raise ValueError("Optional 'instance' field must be a non-empty string")

    return recipient.strip(), text, instance.strip() if instance else None


class RabbitMQWhatsAppConsumer:
    """
    Consumes outbound WhatsApp messages from RabbitMQ and sends them via Evolution API.
    """

    def __init__(
        self,
        config: RabbitMQConfig,
        client: WhatsAppClient,
        delay_func: Optional[Callable[[float], None]] = None,
        send_lock: Optional[threading.Lock] = None,
    ):
        self.config = config
        self.client = client
        self.delay_func = delay_func if delay_func is not None else time.sleep
        self.send_lock = send_lock
        self._stopping = False
        self._owner_thread_id: Optional[int] = None
        self._connection: Optional[pika.BlockingConnection] = None
        self._channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None
        self._instance_clients: Dict[str, WhatsAppClient] = {
            client.instance: client
        }

    def _get_client(self, instance: Optional[str]) -> WhatsAppClient:
        """Return WhatsAppClient for the target instance, caching per instance."""
        if not instance or instance == self.client.instance:
            return self.client
        if instance not in self._instance_clients:
            self._instance_clients[instance] = WhatsAppClient(
                base_url=self.client.base_url,
                api_key=self.client.api_key,
                instance=instance,
                timeout=self.client.timeout,
            )
        return self._instance_clients[instance]

    def _build_connection_params(self) -> pika.ConnectionParameters:
        """Construct pika ConnectionParameters from config."""
        credentials = pika.PlainCredentials(self.config.user, self.config.password)
        return pika.ConnectionParameters(
            host=self.config.host,
            port=self.config.port,
            virtual_host=self.config.vhost,
            credentials=credentials,
            heartbeat=self.config.heartbeat,
            blocked_connection_timeout=30,
        )

    def ensure_topology(
        self, connection: pika.BlockingConnection, channel: Any
    ) -> Any:
        """
        Verify target queue exists via passive declare; if absent, declare
        the DLX, DLQ, binding, and quorum outbound queue matching definitions.
        """
        try:
            channel.queue_declare(queue=self.config.queue, passive=True)
            return channel
        except pika.exceptions.ChannelClosedByBroker as exc:
            if exc.reply_code != 404:
                raise
            logger.info(
                "Queue '%s' not found on vhost '%s'; declaring topology...",
                self.config.queue,
                self.config.vhost,
            )
            channel = connection.channel()
            channel.exchange_declare(
                exchange=self.config.dlx,
                exchange_type="direct",
                durable=True,
            )
            channel.queue_declare(
                queue=self.config.dlq,
                durable=True,
                arguments={"x-queue-type": "quorum"},
            )
            channel.queue_bind(
                queue=self.config.dlq,
                exchange=self.config.dlx,
                routing_key=self.config.dlq,
            )
            queue_args: Dict[str, Any] = {
                "x-queue-type": "quorum",
                "x-dead-letter-exchange": self.config.dlx,
            }
            if self.config.delivery_limit is not None:
                queue_args["x-dead-letter-routing-key"] = self.config.dlq
                queue_args["x-delivery-limit"] = self.config.delivery_limit
            if self.config.message_ttl is not None:
                queue_args["x-message-ttl"] = self.config.message_ttl

            channel.queue_declare(
                queue=self.config.queue,
                durable=True,
                arguments=queue_args,
            )
            if self.config.queue_routing_key:
                channel.queue_bind(
                    queue=self.config.queue,
                    exchange=self.config.dlx,
                    routing_key=self.config.queue_routing_key,
                )
            return channel

    def process_message(
        self, channel: Any, method: Any, properties: Any, body: bytes
    ) -> None:
        """Handle a single delivery from the configured outbound queue."""
        delivery_tag = method.delivery_tag
        try:
            recipient, text, instance = parse_outbound_message(body)
        except ValueError as exc:
            logger.error(
                "Permanent payload error on '%s' (tag=%s), dead-lettering: %s",
                self.config.queue,
                delivery_tag,
                exc,
            )
            channel.basic_nack(delivery_tag=delivery_tag, requeue=False)
            return

        target_client = self._get_client(instance)
        lock_ctx = self.send_lock if self.send_lock is not None else contextlib.nullcontext()
        with lock_ctx:
            try:
                resp = target_client.send_text(recipient, text)
            except ValueError as exc:
                logger.error(
                    "Invalid recipient '%s' on '%s' (tag=%s), dead-lettering: %s",
                    recipient,
                    self.config.queue,
                    delivery_tag,
                    exc,
                )
                channel.basic_nack(delivery_tag=delivery_tag, requeue=False)
                return
            except Exception as exc:
                logger.warning(
                    "Transient failure sending to '%s' on '%s' (tag=%s), requeueing: %s",
                    recipient,
                    self.config.queue,
                    delivery_tag,
                    exc,
                )
                channel.basic_nack(delivery_tag=delivery_tag, requeue=True)
                return

            channel.basic_ack(delivery_tag=delivery_tag)
            logger.info(
                "Dispatched message from '%s' to '%s' via instance '%s' (tag=%s): %s",
                self.config.queue,
                recipient,
                target_client.instance,
                delivery_tag,
                resp.get("key", {}).get("id", "OK") if isinstance(resp, dict) else "OK",
            )

            if self.config.max_delay > 0:
                jitter = random.uniform(self.config.min_delay, self.config.max_delay)
                logger.info("Anti-ban jitter delay: sleeping %.2fs...", jitter)
                self.delay_func(jitter)

    def _stop_consuming_safe(self) -> None:
        """Stop consuming on the connection's owning I/O thread."""
        if self._channel and self._channel.is_open:
            try:
                self._channel.stop_consuming()
            except Exception:
                pass
        if self._connection and self._connection.is_open:
            try:
                self._connection.close()
            except Exception:
                pass

    def stop(self) -> None:
        """Request graceful shutdown of the consumer loop."""
        self._stopping = True
        if (
            self._connection
            and self._connection.is_open
            and self._owner_thread_id is not None
            and threading.get_ident() != self._owner_thread_id
        ):
            try:
                self._connection.add_callback_threadsafe(self._stop_consuming_safe)
                return
            except Exception:
                pass
        self._stop_consuming_safe()

    def run(self) -> None:
        """Run the consumer loop with automatic reconnection on broker errors."""
        self._owner_thread_id = threading.get_ident()
        backoff = 2.0
        while not self._stopping:
            try:
                params = self._build_connection_params()
                logger.info(
                    "Connecting to RabbitMQ at %s:%d (vhost='%s', queue='%s')...",
                    self.config.host,
                    self.config.port,
                    self.config.vhost,
                    self.config.queue,
                )
                self._connection = pika.BlockingConnection(params)
                self._channel = self._connection.channel()
                self._channel = self.ensure_topology(self._connection, self._channel)
                self._channel.basic_qos(prefetch_count=1)
                self._channel.basic_consume(
                    queue=self.config.queue,
                    on_message_callback=self.process_message,
                    auto_ack=False,
                )
                backoff = 2.0
                logger.info(
                    "Consuming outbound WhatsApp messages from '%s'...",
                    self.config.queue,
                )
                self._channel.start_consuming()
            except (
                pika.exceptions.AMQPConnectionError,
                pika.exceptions.StreamLostError,
                pika.exceptions.ChannelWrongStateError,
                pika.exceptions.ConnectionClosedByBroker,
            ) as exc:
                if self._stopping:
                    break
                logger.warning(
                    "RabbitMQ connection error: %s. Reconnecting in %.1fs...",
                    exc,
                    backoff,
                )
                self.delay_func(backoff)
                backoff = min(backoff * 2, 30.0)
            except KeyboardInterrupt:
                self.stop()
                break
            finally:
                if self._connection and self._connection.is_open:
                    try:
                        self._connection.close()
                    except Exception:
                        pass


def main() -> None:
    """CLI entrypoint for the RabbitMQ outbound WhatsApp consumers."""
    setup_logging()

    parser = argparse.ArgumentParser(
        description="RabbitMQ outbound consumer for local Evolution API WhatsApp gateway"
    )
    parser.add_argument(
        "--instance",
        default=os.environ.get("EVOLUTION_INSTANCE", "pessoal"),
        help="Default Evolution API instance name (default: pessoal)",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Evolution API base URL override",
    )
    parser.add_argument(
        "--vhost",
        default=None,
        help="Run only for a specific RabbitMQ vhost override",
    )
    parser.add_argument(
        "--queue",
        default=None,
        help="Run only for a specific RabbitMQ queue override",
    )
    args = parser.parse_args()

    try:
        configs = load_consumer_configs()
        if args.vhost or args.queue:
            base_cfg = configs[0]
            configs = [
                RabbitMQConfig(
                    host=base_cfg.host,
                    port=base_cfg.port,
                    vhost=args.vhost or base_cfg.vhost,
                    user=base_cfg.user,
                    password=base_cfg.password,
                    queue=args.queue or base_cfg.queue,
                    dlq=base_cfg.dlq,
                    dlx=base_cfg.dlx,
                    delivery_limit=base_cfg.delivery_limit,
                    message_ttl=base_cfg.message_ttl,
                    queue_routing_key=base_cfg.queue_routing_key,
                    min_delay=base_cfg.min_delay,
                    max_delay=base_cfg.max_delay,
                    heartbeat=base_cfg.heartbeat,
                )
            ]

        send_lock = threading.Lock()
        consumers: List[RabbitMQWhatsAppConsumer] = []
        for cfg in configs:
            client = WhatsAppClient(
                base_url=args.base_url,
                instance=args.instance,
            )
            consumers.append(
                RabbitMQWhatsAppConsumer(
                    config=cfg,
                    client=client,
                    send_lock=send_lock,
                )
            )
    except Exception as exc:
        logger.error("Failed to initialize consumer: %s", exc)
        sys.exit(1)

    def _handle_signal(signum: int, _frame: Any) -> None:
        logger.info("Received signal %s, shutting down consumers...", signum)
        for c in consumers:
            c.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if len(consumers) == 1:
        consumers[0].run()
        return

    threads: List[threading.Thread] = []
    for c in consumers:
        t = threading.Thread(
            target=c.run,
            name=f"rmq-{c.config.vhost}-{c.config.queue}",
            daemon=False,
        )
        t.start()
        threads.append(t)

    try:
        while any(t.is_alive() for t in threads):
            for t in threads:
                t.join(timeout=0.5)
    except KeyboardInterrupt:
        for c in consumers:
            c.stop()
        for t in threads:
            t.join(timeout=5.0)


if __name__ == "__main__":
    main()
