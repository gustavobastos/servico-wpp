#!/usr/bin/env python3
"""
Unit tests for the RabbitMQ outbound WhatsApp consumer.
"""

import json
import os
import unittest
from unittest.mock import MagicMock, patch

import pika.exceptions

from client.rabbitmq_consumer import (
    RabbitMQConfig,
    RabbitMQWhatsAppConsumer,
    load_consumer_configs,
    parse_outbound_message,
)


class TestRabbitMQConfig(unittest.TestCase):
    """Test suite for RabbitMQConfig loading and validation."""

    def test_defaults_match_nutria_topology(self):
        """Config defaults match the provided RabbitMQ definitions."""
        cfg = RabbitMQConfig()
        self.assertEqual(cfg.host, "127.0.0.1")
        self.assertEqual(cfg.port, 5672)
        self.assertEqual(cfg.vhost, "nutria_ext_wpp")
        self.assertEqual(cfg.user, "guest")
        self.assertEqual(cfg.password, "guest")
        self.assertEqual(cfg.queue, "q.nutria.out.wpp")
        self.assertEqual(cfg.dlq, "q.nutria.out.wpp.dlq")
        self.assertEqual(cfg.dlx, "dlx.nutria")
        self.assertEqual(cfg.delivery_limit, 5)

    def test_from_env_overrides(self):
        """Environment variables override .env and defaults."""
        with patch.dict(
            os.environ,
            {
                "RABBITMQ_HOST": "localhost",
                "RABBITMQ_PORT": "5673",
                "RABBITMQ_VHOST": "nutria_ext_wpp",
                "RABBITMQ_OUT_QUEUE": "q.nutria.out.wpp",
                "RABBITMQ_MIN_DELAY": "1.0",
                "RABBITMQ_MAX_DELAY": "2.0",
            },
            clear=False,
        ):
            cfg = RabbitMQConfig.from_env()
            self.assertEqual(cfg.host, "localhost")
            self.assertEqual(cfg.port, 5673)
            self.assertEqual(cfg.min_delay, 1.0)
            self.assertEqual(cfg.max_delay, 2.0)

    def test_invalid_delay_bounds_raises(self):
        """Negative or inverted delay bounds raise ValueError."""
        with patch.dict(
            os.environ,
            {"RABBITMQ_MIN_DELAY": "10.0", "RABBITMQ_MAX_DELAY": "5.0"},
            clear=False,
        ):
            with self.assertRaises(ValueError):
                RabbitMQConfig.from_env()

    def test_ivo_from_env_defaults_match_ivo_topology(self):
        """Ivo config defaults match the ivo_ext_wpp RabbitMQ definitions."""
        with patch.dict(os.environ, {}, clear=False):
            cfg = RabbitMQConfig.ivo_from_env()
            self.assertEqual(cfg.vhost, "ivo_ext_wpp")
            self.assertEqual(cfg.queue, "q.ivo.out.wpp")
            self.assertEqual(cfg.dlq, "q.ivo.out.wpp.dlq")
            self.assertEqual(cfg.dlx, "dlx.ivo")
            self.assertEqual(cfg.queue_routing_key, "ivo.out.mensagemparaousuario")
            self.assertEqual(cfg.message_ttl, 120)
            self.assertIsNone(cfg.delivery_limit)

    def test_load_consumer_configs_includes_nutria_and_ivo(self):
        """load_consumer_configs returns both nutria and ivo when enabled, or only nutria when disabled."""
        with patch.dict(os.environ, {"RABBITMQ_IVO_ENABLED": "true"}, clear=False):
            configs = load_consumer_configs()
            self.assertEqual([c.queue for c in configs], ["q.nutria.out.wpp", "q.ivo.out.wpp"])
            self.assertEqual([c.vhost for c in configs], ["nutria_ext_wpp", "ivo_ext_wpp"])

        with patch.dict(os.environ, {"RABBITMQ_IVO_ENABLED": "false"}, clear=False):
            configs = load_consumer_configs()
            self.assertEqual([c.queue for c in configs], ["q.nutria.out.wpp"])


class TestParseOutboundMessage(unittest.TestCase):
    """Test suite for parse_outbound_message helper."""

    def test_valid_payload_variants(self):
        """Supports to/number/phone and text/message/body keys."""
        p1 = json.dumps({"to": "11987654321", "text": "Olá!"}).encode("utf-8")
        self.assertEqual(parse_outbound_message(p1), ("11987654321", "Olá!", None))

        p2 = json.dumps(
            {"number": "5511987654321", "message": "Oi", "instance": "nutria"}
        ).encode("utf-8")
        self.assertEqual(
            parse_outbound_message(p2), ("5511987654321", "Oi", "nutria")
        )

        p3 = json.dumps({"phone": "(11) 3333-4444", "body": "Teste"}).encode("utf-8")
        self.assertEqual(
            parse_outbound_message(p3), ("(11) 3333-4444", "Teste", None)
        )

    def test_invalid_payloads_raise_value_error(self):
        """Malformed JSON, non-object, or missing fields raise ValueError."""
        for bad in [
            b"not-json",
            b'["list"]',
            b'{"to": "11987654321"}',
            b'{"text": "missing recipient"}',
            b'{"to": "   ", "text": "empty recipient"}',
            b'{"to": "11987654321", "text": "   "}',
        ]:
            with self.assertRaises(ValueError):
                parse_outbound_message(bad)


class TestRabbitMQWhatsAppConsumer(unittest.TestCase):
    """Test suite for message processing, ack/nack, and topology setup."""

    def setUp(self):
        self.config = RabbitMQConfig(min_delay=5.0, max_delay=15.0)
        self.mock_client = MagicMock()
        self.mock_client.instance = "pessoal"
        self.mock_client.base_url = "http://127.0.0.1:28080"
        self.mock_client.api_key = "test-key"
        self.mock_client.timeout = 15
        self.delay_calls = []
        self.consumer = RabbitMQWhatsAppConsumer(
            config=self.config,
            client=self.mock_client,
            delay_func=lambda s: self.delay_calls.append(s),
        )
        self.channel = MagicMock()
        self.method = MagicMock()
        self.method.delivery_tag = 42

    def test_process_message_success_acks_and_applies_jitter(self):
        """Valid message dispatches via send_text, acks, and sleeps jitter."""
        self.mock_client.send_text.return_value = {"key": {"id": "MSG_1"}}
        body = json.dumps({"to": "11987654321", "text": "Olá Nutria"}).encode("utf-8")

        self.consumer.process_message(self.channel, self.method, None, body)

        self.mock_client.send_text.assert_called_once_with("11987654321", "Olá Nutria")
        self.channel.basic_ack.assert_called_once_with(delivery_tag=42)
        self.channel.basic_nack.assert_not_called()
        self.assertEqual(len(self.delay_calls), 1)
        self.assertGreaterEqual(self.delay_calls[0], 5.0)
        self.assertLessEqual(self.delay_calls[0], 15.0)

    def test_process_message_malformed_json_dead_letters(self):
        """Malformed JSON is nacked with requeue=False so it goes to DLQ."""
        self.consumer.process_message(self.channel, self.method, None, b"{bad")

        self.mock_client.send_text.assert_not_called()
        self.channel.basic_nack.assert_called_once_with(delivery_tag=42, requeue=False)
        self.channel.basic_ack.assert_not_called()
        self.assertEqual(self.delay_calls, [])

    def test_process_message_invalid_phone_dead_letters(self):
        """ValueError from phone sanitization is nacked with requeue=False."""
        self.mock_client.send_text.side_effect = ValueError("Invalid Brazilian DDD")
        body = json.dumps({"to": "00123", "text": "Hi"}).encode("utf-8")

        self.consumer.process_message(self.channel, self.method, None, body)

        self.channel.basic_nack.assert_called_once_with(delivery_tag=42, requeue=False)
        self.channel.basic_ack.assert_not_called()

    def test_process_message_transient_error_requeues(self):
        """RuntimeError from Evolution API is nacked with requeue=True."""
        self.mock_client.send_text.side_effect = RuntimeError("Evolution API timeout")
        body = json.dumps({"to": "11987654321", "text": "Retry me"}).encode("utf-8")

        self.consumer.process_message(self.channel, self.method, None, body)

        self.channel.basic_nack.assert_called_once_with(delivery_tag=42, requeue=True)
        self.channel.basic_ack.assert_not_called()
        self.assertEqual(self.delay_calls, [])

    def test_ensure_topology_passive_success(self):
        """When queue already exists, passive declare succeeds without redeclaring."""
        conn = MagicMock()
        ch = MagicMock()
        result_ch = self.consumer.ensure_topology(conn, ch)
        ch.queue_declare.assert_called_once_with(queue="q.nutria.out.wpp", passive=True)
        self.assertIs(result_ch, ch)

    def test_ensure_topology_declares_when_missing(self):
        """When passive declare raises 404, declares DLX, DLQ, binding, and quorum queue."""
        conn = MagicMock()
        ch = MagicMock()
        new_ch = MagicMock()
        conn.channel.return_value = new_ch
        ch.queue_declare.side_effect = pika.exceptions.ChannelClosedByBroker(
            404, "NOT_FOUND"
        )

        result_ch = self.consumer.ensure_topology(conn, ch)

        self.assertIs(result_ch, new_ch)
        new_ch.exchange_declare.assert_called_once_with(
            exchange="dlx.nutria", exchange_type="direct", durable=True
        )
        new_ch.queue_declare.assert_any_call(
            queue="q.nutria.out.wpp.dlq",
            durable=True,
            arguments={"x-queue-type": "quorum"},
        )
        new_ch.queue_bind.assert_called_once_with(
            queue="q.nutria.out.wpp.dlq",
            exchange="dlx.nutria",
            routing_key="q.nutria.out.wpp.dlq",
        )
        new_ch.queue_declare.assert_any_call(
            queue="q.nutria.out.wpp",
            durable=True,
            arguments={
                "x-queue-type": "quorum",
                "x-dead-letter-exchange": "dlx.nutria",
                "x-dead-letter-routing-key": "q.nutria.out.wpp.dlq",
                "x-delivery-limit": 5,
            },
        )

    def test_ensure_topology_declares_ivo_ttl_and_binding_when_missing(self):
        """When passive declare raises 404 for ivo, declares TTL queue and routing key binding."""
        ivo_cfg = RabbitMQConfig(
            vhost="ivo_ext_wpp",
            queue="q.ivo.out.wpp",
            dlq="q.ivo.out.wpp.dlq",
            dlx="dlx.ivo",
            delivery_limit=None,
            message_ttl=120,
            queue_routing_key="ivo.out.mensagemparaousuario",
        )
        ivo_consumer = RabbitMQWhatsAppConsumer(
            config=ivo_cfg,
            client=self.mock_client,
            delay_func=lambda s: self.delay_calls.append(s),
        )
        conn = MagicMock()
        ch = MagicMock()
        new_ch = MagicMock()
        conn.channel.return_value = new_ch
        ch.queue_declare.side_effect = pika.exceptions.ChannelClosedByBroker(
            404, "NOT_FOUND"
        )

        result_ch = ivo_consumer.ensure_topology(conn, ch)

        self.assertIs(result_ch, new_ch)
        new_ch.exchange_declare.assert_called_once_with(
            exchange="dlx.ivo", exchange_type="direct", durable=True
        )
        new_ch.queue_declare.assert_any_call(
            queue="q.ivo.out.wpp.dlq",
            durable=True,
            arguments={"x-queue-type": "quorum"},
        )
        new_ch.queue_bind.assert_any_call(
            queue="q.ivo.out.wpp.dlq",
            exchange="dlx.ivo",
            routing_key="q.ivo.out.wpp.dlq",
        )
        new_ch.queue_declare.assert_any_call(
            queue="q.ivo.out.wpp",
            durable=True,
            arguments={
                "x-queue-type": "quorum",
                "x-dead-letter-exchange": "dlx.ivo",
                "x-message-ttl": 120,
            },
        )
        new_ch.queue_bind.assert_any_call(
            queue="q.ivo.out.wpp",
            exchange="dlx.ivo",
            routing_key="ivo.out.mensagemparaousuario",
        )

    def test_process_message_acquires_send_lock(self):
        """When send_lock is provided, it is acquired and released during dispatch."""
        lock = MagicMock()
        lock.__enter__ = MagicMock(return_value=None)
        lock.__exit__ = MagicMock(return_value=False)
        consumer = RabbitMQWhatsAppConsumer(
            config=self.config,
            client=self.mock_client,
            delay_func=lambda s: self.delay_calls.append(s),
            send_lock=lock,
        )
        self.mock_client.send_text.return_value = {"key": {"id": "MSG_LOCK"}}
        body = json.dumps({"to": "11987654321", "text": "Olá Ivo"}).encode("utf-8")

        consumer.process_message(self.channel, self.method, None, body)

        lock.__enter__.assert_called_once()
        lock.__exit__.assert_called_once()
        self.channel.basic_ack.assert_called_once_with(delivery_tag=42)


if __name__ == "__main__":
    unittest.main()
