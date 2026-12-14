#!/usr/bin/env python3
"""
Unit tests for WhatsAppClient and Brazilian phone number sanitization.
"""

import unittest
from unittest.mock import MagicMock, call, patch

from client.whatsapp_client import WhatsAppClient, sanitize_brazilian_number


class TestPhoneSanitization(unittest.TestCase):
    """Test suite for sanitize_brazilian_number helper."""

    def test_mobile_11_digits(self):
        """Standard 11-digit mobile number formatting."""
        result = sanitize_brazilian_number("(11) 98765-4321")
        self.assertEqual(result, "5511987654321")

        result2 = sanitize_brazilian_number("11987654321")
        self.assertEqual(result2, "5511987654321")

    def test_landline_10_digits(self):
        """Standard 10-digit landline number formatting."""
        result = sanitize_brazilian_number("1133334444")
        self.assertEqual(result, "551133334444")

        result2 = sanitize_brazilian_number("(21) 2222-3333")
        self.assertEqual(result2, "552122223333")

    def test_already_formatted_with_ddi(self):
        """Numbers already having 55 DDI prefix."""
        result = sanitize_brazilian_number("+55 (21) 98888-7777")
        self.assertEqual(result, "5521988887777")

        result2 = sanitize_brazilian_number("5511987654321")
        self.assertEqual(result2, "5511987654321")

        result3 = sanitize_brazilian_number("+55 11 3333-4444")
        self.assertEqual(result3, "551133334444")

    def test_invalid_cases(self):
        """Invalid inputs must raise ValueError."""
        invalid_numbers = [
            "123",  # Too short
            "5511999999999999",  # Too long
            "00999999999",  # Invalid DDD 00
            "05999999999",  # Invalid DDD 05
            "20999999999",  # Invalid DDD 20
            "",  # Empty string
            "abcdefghijk",  # Non-digit string
            "12987654321098",  # 14 digits
        ]
        for num in invalid_numbers:
            with self.subTest(num=num):
                with self.assertRaises(ValueError):
                    sanitize_brazilian_number(num)


class TestWhatsAppClientSend(unittest.TestCase):
    """Test suite for WhatsAppClient individual send operations."""

    def setUp(self):
        self.client = WhatsAppClient(
            base_url="http://127.0.0.1:28080",
            api_key="test-api-key-12345",
            instance="pessoal",
        )

    @patch("requests.Session.post")
    def test_send_text_success(self, mock_post):
        """send_text sends correctly structured POST request and returns JSON."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "key": {"id": "MSG_ID_123"},
            "message": {"conversation": "Hello World"},
        }
        mock_post.return_value = mock_response

        res = self.client.send_text("(11) 98765-4321", "Hello World")

        self.assertEqual(res["key"]["id"], "MSG_ID_123")
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "http://127.0.0.1:28080/message/sendText/pessoal")
        self.assertEqual(
            kwargs["json"],
            {
                "number": "5511987654321",
                "text": "Hello World",
            },
        )
        self.assertEqual(self.client.session.headers.get("apikey"), "test-api-key-12345")
        self.assertEqual(self.client.session.headers.get("Origin"), "http://127.0.0.1:28080")

    @patch("requests.Session.post")
    def test_send_text_http_error(self, mock_post):
        """send_text raises RuntimeError on non-200/201 status code."""
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = '{"error": "Instance not connected"}'
        mock_post.return_value = mock_response

        with self.assertRaises(RuntimeError) as ctx:
            self.client.send_text("11987654321", "Hello")

        self.assertIn("Evolution API error (400)", str(ctx.exception))
        self.assertIn("Instance not connected", str(ctx.exception))


class TestBulkSendJitter(unittest.TestCase):
    """Test suite for anti-ban jitter delays in send_bulk."""

    def setUp(self):
        self.client = WhatsAppClient(
            base_url="http://127.0.0.1:28080",
            api_key="test-key",
            instance="pessoal",
        )

    def test_bulk_send_success_and_jitter(self):
        """send_bulk iterates through messages and applies jitter between sends."""
        messages = [
            ("(11) 98765-4321", "Message 1"),
            ("(11) 98765-4322", "Message 2"),
            ("(11) 98765-4323", "Message 3"),
        ]

        delays = []

        def mock_delay(jitter_sec: float):
            delays.append(jitter_sec)

        with patch.object(self.client, "send_text") as mock_send_text:
            mock_send_text.side_effect = [
                {"status": "ok", "id": "1"},
                {"status": "ok", "id": "2"},
                {"status": "ok", "id": "3"},
            ]

            results = self.client.send_bulk(
                messages, min_delay=5.0, max_delay=15.0, delay_func=mock_delay
            )

            self.assertEqual(len(results), 3)
            self.assertEqual(mock_send_text.call_count, 3)

            # Jitter should only be called between 1->2 and 2->3, NOT after 3
            self.assertEqual(len(delays), 2)
            for d in delays:
                self.assertGreaterEqual(d, 5.0)
                self.assertLessEqual(d, 15.0)

            for res in results:
                self.assertEqual(res["status"], "sent")
                self.assertIsNone(res["error"])

    def test_bulk_send_partial_failure(self):
        """send_bulk continues dispatching even if one recipient encounters an error."""
        messages = [
            {"to": "(11) 98765-4321", "text": "Message 1"},
            {"to": "invalid-number", "text": "Message 2"},
            {"to": "(11) 98765-4323", "text": "Message 3"},
        ]

        delays = []

        with patch.object(self.client, "send_text") as mock_send_text:
            mock_send_text.side_effect = [
                {"status": "ok", "id": "1"},
                ValueError("Invalid Brazilian DDD"),
                {"status": "ok", "id": "3"},
            ]

            results = self.client.send_bulk(
                messages, min_delay=5.0, max_delay=15.0, delay_func=lambda d: delays.append(d)
            )

            self.assertEqual(len(results), 3)
            self.assertEqual(results[0]["status"], "sent")
            self.assertEqual(results[1]["status"], "error")
            self.assertIn("Invalid Brazilian DDD", results[1]["error"])
            self.assertEqual(results[2]["status"], "sent")

            # 2 delays for 3 items
            self.assertEqual(len(delays), 2)


if __name__ == "__main__":
    unittest.main()
