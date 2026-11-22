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

from client.webhook_server import LOG_FILE, start_server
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
            base_url="http://127.0.0.1:8080",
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
            webhook_url="http://127.0.0.1:8090/webhook",
            enabled=True,
            events=["MESSAGES_UPSERT", "SEND_MESSAGE"],
        )

        self.assertEqual(res, {"webhook": {"enabled": True}})
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "http://127.0.0.1:8080/webhook/set/pessoal")
        self.assertEqual(
            kwargs["json"],
            {
                "webhook": {
                    "enabled": True,
                    "url": "http://127.0.0.1:8090/webhook",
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
            "url": "http://127.0.0.1:8090/webhook",
        }
        mock_get.return_value = mock_response

        res = self.client.get_webhook()

        self.assertEqual(res["url"], "http://127.0.0.1:8090/webhook")
        mock_get.assert_called_once_with(
            "http://127.0.0.1:8080/webhook/find/pessoal",
            timeout=15,
        )


if __name__ == "__main__":
    unittest.main()
