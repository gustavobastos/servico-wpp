#!/usr/bin/env python3
"""
Integration and unit tests for local webhook receiver and WhatsAppClient webhook configuration.
"""

import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

from client.webhook_server import (
    LOG_FILE,
    NutriaRouterConfig,
    RabbitMQInboundPublisher,
    build_allowed_number_map,
    resolve_registered_number,
    start_server,
    strip_ivo_prefix,
    strip_nutria_prefix,
)
from client.whatsapp_client import WhatsAppClient


class TestWebhookServerIntegration(unittest.TestCase):
    """Integration test suite running live ThreadingHTTPServer in a background thread."""

    @classmethod
    def setUpClass(cls):
        # Bind to 127.0.0.1 on port 0 to let OS assign an available port
        cls.server = start_server(host="127.0.0.1", port=0)
        cls.host, cls.port = cls.server.server_address
        cls.server_url = f"http://{cls.host}:{cls.port}"

        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        time.sleep(0.1)  # Allow thread to start listening

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2.0)

    def _http_request(
        self, endpoint: str, method: str = "GET", data: dict = None, raw_data: bytes = None
    ):
        """Helper to send HTTP request to test server."""
        url = f"{self.server_url}{endpoint}"
        body = None
        headers = {}
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(body))
        elif raw_data is not None:
            body = raw_data
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(body))

        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        return urllib.request.urlopen(req, timeout=5)

    def test_health_endpoint(self):
        """GET /health returns HTTP 200 and healthy status."""
        with self._http_request("/health") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data.get("status"), "healthy")
            self.assertEqual(data.get("service"), "webhook_server")

    def test_not_found_endpoint(self):
        """GET /nonexistent returns HTTP 404."""
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._http_request("/nonexistent")
        self.assertEqual(ctx.exception.code, 404)

    def test_post_messages_upsert(self):
        """POST /webhook with Evolution API MESSAGES_UPSERT event returns HTTP 200."""
        payload = {
            "event": "messages.upsert",
            "instance": "pessoal",
            "data": {
                "key": {
                    "remoteJid": "5511987654321@s.whatsapp.net",
                    "fromMe": False,
                    "id": "MSG_TEST_999",
                },
                "pushName": "Teste Usuario",
                "message": {
                    "conversation": "Olá mundo via webhook!",
                },
                "messageType": "conversation",
                "messageTimestamp": 1700000000,
            },
            "sender": "5511987654321@s.whatsapp.net",
        }

        with self._http_request("/webhook", method="POST", data=payload) as resp:
            self.assertEqual(resp.status, 200)
            res_json = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(res_json.get("status"), "SUCCESS")

        # Verify entry in logs/webhook.log
        self.assertTrue(LOG_FILE.exists())
        log_content = LOG_FILE.read_text(encoding="utf-8")
        self.assertIn("MSG_TEST_999", log_content)
        self.assertIn("Olá mundo via webhook!", log_content)

    def test_post_messages_update_and_send_message(self):
        """POST /webhook with MESSAGES_UPDATE and SEND_MESSAGE payloads."""
        status_payload = {
            "event": "messages.update",
            "instance": "pessoal",
            "data": {
                "id": "MSG_STATUS_123",
                "status": "READ",
            },
        }

        with self._http_request("/webhook", method="POST", data=status_payload) as resp:
            self.assertEqual(resp.status, 200)
            res_json = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(res_json.get("status"), "SUCCESS")

        conn_payload = {
            "event": "connection.update",
            "instance": "pessoal",
            "data": {
                "state": "open",
                "statusReason": 200,
            },
        }

        with self._http_request("/webhook", method="POST", data=conn_payload) as resp:
            self.assertEqual(resp.status, 200)

    def test_post_malformed_json(self):
        """POST /webhook with invalid JSON returns HTTP 400 Bad Request."""
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._http_request("/webhook", method="POST", raw_data=b"INVALID_NOT_JSON{")
        self.assertEqual(ctx.exception.code, 400)


class TestWhatsAppClientWebhookConfig(unittest.TestCase):
    """Unit tests for WhatsAppClient.set_webhook and get_webhook methods."""

    def setUp(self):
        self.client = WhatsAppClient(
            base_url="http://127.0.0.1:28080",
            api_key="mock-api-key",
            instance="pessoal",
        )

    @patch("requests.Session.post")
    def test_set_webhook(self, mock_post):
        """set_webhook posts expected webhook structure to Evolution API."""
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"webhook": {"enabled": True}}
        mock_post.return_value = mock_response

        res = self.client.set_webhook(
            webhook_url="http://127.0.0.1:28090/webhook",
            enabled=True,
            events=["MESSAGES_UPSERT", "SEND_MESSAGE"],
        )

        self.assertEqual(res, {"webhook": {"enabled": True}})
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "http://127.0.0.1:28080/webhook/set/pessoal")
        self.assertEqual(
            kwargs["json"],
            {
                "webhook": {
                    "enabled": True,
                    "url": "http://127.0.0.1:28090/webhook",
                    "byEvents": False,
                    "base64": False,
                    "events": ["MESSAGES_UPSERT", "SEND_MESSAGE"],
                }
            },
        )

    @patch("requests.Session.get")
    def test_get_webhook(self, mock_get):
        """get_webhook queries Evolution API webhook configuration endpoint."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "enabled": True,
            "url": "http://127.0.0.1:28090/webhook",
        }
        mock_get.return_value = mock_response

        res = self.client.get_webhook()

        self.assertEqual(res["url"], "http://127.0.0.1:28090/webhook")
        mock_get.assert_called_once_with(
            "http://127.0.0.1:28080/webhook/find/pessoal",
            timeout=15,
        )


class _RecordingPublisher:
    def __init__(self):
        self.published = []

    def publish(self, payload):
        self.published.append(payload)


class TestNutriaWebhookRouting(unittest.TestCase):
    """Unit and HTTP integration tests for Nutria conversation filtering and routing."""

    def test_allowed_number_map_handles_brazilian_ninth_digit(self):
        allowed = build_allowed_number_map(["31993142803"])
        self.assertEqual(allowed.get("5531993142803"), "5531993142803")
        self.assertEqual(allowed.get("553193142803"), "5531993142803")

    def test_resolve_registered_number(self):
        allowed = build_allowed_number_map(["31993142803"])
        self.assertEqual(
            resolve_registered_number(
                {"remoteJid": "553193142803@s.whatsapp.net"}, "", allowed
            ),
            "5531993142803",
        )
        self.assertEqual(
            resolve_registered_number(
                {"remoteJid": "123456@lid", "remoteJidAlt": "5531993142803@s.whatsapp.net"},
                "",
                allowed,
            ),
            "5531993142803",
        )
        self.assertIsNone(
            resolve_registered_number(
                {"remoteJid": "5531993142803-12345@g.us"}, "5531993142803@s.whatsapp.net", allowed
            )
        )
        self.assertIsNone(
            resolve_registered_number(
                {"remoteJid": "5511999999999@s.whatsapp.net"}, "", allowed
            )
        )
        # Self-sent 1:1 @lid message with registered sender
        self.assertEqual(
            resolve_registered_number(
                {"remoteJid": "256525612384302@lid", "fromMe": True},
                "553193142803@s.whatsapp.net",
                allowed,
            ),
            "5531993142803",
        )
        # Configured allowed_lids match
        self.assertEqual(
            resolve_registered_number(
                {"remoteJid": "256525612384302@lid", "fromMe": False},
                "",
                allowed,
                allowed_lids=("256525612384302",),
            ),
            "5531993142803",
        )
        # Unknown @lid without fromMe=True -> None
        self.assertIsNone(
            resolve_registered_number(
                {"remoteJid": "999999999999999@lid", "fromMe": False},
                "553193142803@s.whatsapp.net",
                allowed,
            )
        )
        # Group JID with fromMe=True must still be ignored
        self.assertIsNone(
            resolve_registered_number(
                {"remoteJid": "5531993142803-12345@g.us", "fromMe": True},
                "553193142803@s.whatsapp.net",
                allowed,
            )
        )

    def test_strip_nutria_prefix(self):
        self.assertEqual(strip_nutria_prefix("nutria bom dia"), "bom dia")
        self.assertEqual(strip_nutria_prefix("  Nutria   olá\nmundo "), "olá\nmundo")
        self.assertEqual(strip_nutria_prefix("Nutria, comi uma banana"), "comi uma banana")
        self.assertEqual(strip_nutria_prefix("Nutria: tomei café"), "tomei café")
        self.assertEqual(strip_nutria_prefix("Nutria - almoço 500kcal"), "almoço 500kcal")
        self.assertEqual(strip_nutria_prefix("Nutria! quanto consumi?"), "quanto consumi?")
        self.assertIsNone(strip_nutria_prefix("nutria"))
        self.assertIsNone(strip_nutria_prefix("nutria,"))
        self.assertIsNone(strip_nutria_prefix("nutria   "))
        self.assertIsNone(strip_nutria_prefix("nutriacao hoje"))
        self.assertIsNone(strip_nutria_prefix("oi nutria"))

    def test_http_routing_publishes_only_matching_nutria_messages(self):
        publisher = _RecordingPublisher()
        config = NutriaRouterConfig(allowed_numbers=("31993142803",))
        server = start_server(
            host="127.0.0.1", port=0, router_config=config, publisher=publisher
        )
        host, port = server.server_address
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        time.sleep(0.05)

        def post_event(payload):
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                f"http://{host}:{port}/webhook",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": str(len(body)),
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

        try:
            # 1. Matching chat (12-digit Brazilian JID, fromMe=True) with nutria prefix
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "553193142803@s.whatsapp.net",
                            "fromMe": True,
                            "id": "NUTRIA_MSG_1",
                        },
                        "message": {"conversation": "nutria registrar almoço 500kcal"},
                        "messageTimestamp": 1700000100,
                    },
                }
            )
            # Duplicate msg id should be ignored
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "553193142803@s.whatsapp.net",
                            "fromMe": True,
                            "id": "NUTRIA_MSG_1",
                        },
                        "message": {"conversation": "nutria registrar almoço 500kcal"},
                        "messageTimestamp": 1700000100,
                    },
                }
            )
            # 2. Matching chat (13-digit JID, fromMe=False) with Nutria extendedTextMessage
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "5531993142803@s.whatsapp.net",
                            "fromMe": False,
                            "id": "NUTRIA_MSG_2",
                        },
                        "message": {"extendedTextMessage": {"text": "Nutria café da manhã"}},
                        "messageTimestamp": 1700000200,
                    },
                }
            )
            # 3. Matching chat WITHOUT nutria prefix -> ignored
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "553193142803@s.whatsapp.net",
                            "fromMe": True,
                            "id": "NON_NUTRIA_MSG",
                        },
                        "message": {"conversation": "mensagem normal"},
                    },
                }
            )
            # 4. Unregistered number WITH nutria prefix -> ignored
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "5511987654321@s.whatsapp.net",
                            "fromMe": False,
                            "id": "OTHER_USER_MSG",
                        },
                        "message": {"conversation": "nutria intruso"},
                    },
                }
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2.0)

        self.assertEqual(len(publisher.published), 2)
        self.assertEqual(
            publisher.published[0],
            {
                "from": "5531993142803",
                "text": "registrar almoço 500kcal",
                "instance": "pessoal",
                "message_id": "NUTRIA_MSG_1",
                "timestamp": 1700000100,
            },
        )
        self.assertEqual(
            publisher.published[1],
            {
                "from": "5531993142803",
                "text": "café da manhã",
                "instance": "pessoal",
                "message_id": "NUTRIA_MSG_2",
                "timestamp": 1700000200,
            },
        )


class TestRabbitMQInboundPublisher(unittest.TestCase):
    """Unit tests for RabbitMQInboundPublisher."""

    @patch("client.webhook_server.pika.BlockingConnection")
    def test_publish_sends_json_to_in_queue(self, mock_conn_cls):
        mock_conn = MagicMock()
        mock_conn.is_closed = False
        mock_conn.is_open = True
        mock_channel = MagicMock()
        mock_channel.is_closed = False
        mock_conn.channel.return_value = mock_channel
        mock_conn_cls.return_value = mock_conn

        pub = RabbitMQInboundPublisher(NutriaRouterConfig())
        pub.publish({"from": "5531993142803", "text": "teste"})

        mock_channel.queue_declare.assert_called_once_with(
            queue="q.nutria.in.wpp", passive=True
        )
        mock_channel.basic_publish.assert_called_once()
        _, kwargs = mock_channel.basic_publish.call_args
        self.assertEqual(kwargs["exchange"], "dlx.nutria")
        self.assertEqual(kwargs["routing_key"], "mensagem.do.usuario")
        self.assertEqual(
            json.loads(kwargs["body"].decode("utf-8")),
            {"from": "5531993142803", "text": "teste"},
        )
        pub.close()


class TestIvoWebhookRouting(unittest.TestCase):
    """Unit and HTTP routing tests for `ivo` prefix messages -> q.ivo.in.wpp."""

    def test_strip_ivo_prefix(self):
        self.assertEqual(strip_ivo_prefix("ivo saldo"), "saldo")
        self.assertEqual(strip_ivo_prefix("  IVO   aportes do mês\nlinha 2"), "aportes do mês\nlinha 2")
        self.assertEqual(strip_ivo_prefix("Ivo, qual meu saldo?"), "qual meu saldo?")
        self.assertEqual(strip_ivo_prefix("Ivo: posição"), "posição")
        self.assertIsNone(strip_ivo_prefix("ivo"))
        self.assertIsNone(strip_ivo_prefix("ivo:"))
        self.assertIsNone(strip_ivo_prefix("ivo   "))
        self.assertIsNone(strip_ivo_prefix("ivonaldo oi"))
        self.assertIsNone(strip_ivo_prefix("nutria almoço"))

    def test_ivo_from_env_defaults(self):
        cfg = NutriaRouterConfig.ivo_from_env()
        self.assertEqual(cfg.vhost, "ivo_ext_wpp")
        self.assertEqual(cfg.in_queue, "q.ivo.in.wpp")
        self.assertEqual(cfg.in_dlq, "q.ivo.in.wpp.dlq")
        self.assertEqual(cfg.in_exchange, "dlx.ivo")
        self.assertEqual(cfg.in_routing_key, "ivo.in.mensagemdousuario")
        self.assertEqual(cfg.message_ttl, 120)
        self.assertIsNone(cfg.delivery_limit)

    def test_http_routing_publishes_ivo_messages_to_ivo_publisher(self):
        nutria_pub = _RecordingPublisher()
        ivo_pub = _RecordingPublisher()
        nutria_cfg = NutriaRouterConfig(allowed_numbers=("31993142803",))
        ivo_cfg = NutriaRouterConfig(
            vhost="ivo_ext_wpp",
            in_queue="q.ivo.in.wpp",
            in_dlq="q.ivo.in.wpp.dlq",
            in_exchange="dlx.ivo",
            in_routing_key="ivo.in.mensagemdousuario",
            dlx="dlx.ivo",
            delivery_limit=None,
            message_ttl=120,
            allowed_numbers=("31993142803",),
        )
        server = start_server(
            "127.0.0.1",
            0,
            router_config=nutria_cfg,
            publisher=nutria_pub,
            ivo_router_config=ivo_cfg,
            ivo_publisher=ivo_pub,
        )
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def post_event(payload):
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook",
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

        try:
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "553193142803@s.whatsapp.net",
                            "fromMe": True,
                            "id": "IVO_MSG_1",
                        },
                        "message": {"conversation": "ivo qual meu saldo?"},
                        "messageTimestamp": 1700000300,
                    },
                }
            )
            # Duplicate should be skipped
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "553193142803@s.whatsapp.net",
                            "fromMe": True,
                            "id": "IVO_MSG_1",
                        },
                        "message": {"conversation": "ivo qual meu saldo?"},
                        "messageTimestamp": 1700000300,
                    },
                }
            )
            # Unregistered number with ivo prefix -> ignored
            post_event(
                {
                    "event": "messages.upsert",
                    "instance": "pessoal",
                    "data": {
                        "key": {
                            "remoteJid": "5511987654321@s.whatsapp.net",
                            "fromMe": False,
                            "id": "IVO_INTRUSO",
                        },
                        "message": {"conversation": "ivo intruso"},
                    },
                }
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2.0)

        self.assertEqual(len(nutria_pub.published), 0)
        self.assertEqual(len(ivo_pub.published), 1)
        self.assertEqual(
            ivo_pub.published[0],
            {
                "from": "5531993142803",
                "text": "qual meu saldo?",
                "instance": "pessoal",
                "message_id": "IVO_MSG_1",
                "timestamp": 1700000300,
            },
        )


if __name__ == "__main__":
    unittest.main()
