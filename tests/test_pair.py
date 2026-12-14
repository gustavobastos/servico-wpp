import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import pair  # noqa: E402


class TestPairLogMonitor(unittest.TestCase):
    def test_parse_pino_json_error_with_428(self):
        line = (
            '2026-12-05T11:26:18: {"level":50,"time":1796480778462,'
            '"err":{"type":"Error","message":"Connection Closed",'
            '"output":{"statusCode":428,"payload":{"statusCode":428,"error":"Precondition Required","message":"Connection Closed"}}},'
            '"msg":"error in validating connection"}'
        )
        parsed = pair.parse_api_log_line("api-out.log", line, "pessoal")
        self.assertIsNotNone(parsed)
        formatted, diag_key = parsed
        self.assertEqual(formatted, "[11:26:18] [API ERROR] error in validating connection (HTTP 428: Connection Closed)")
        self.assertEqual(diag_key, "428")
        self.assertIn("428", pair.get_diagnostic_hint(diag_key))

    def test_parse_evolution_log_filters_other_instance_info(self):
        other_line = "2026-12-05T11:26:18: [Evolution API]  [outra]  v2.3.7  16409   -  Sat Dec 05 2026 11:26:18     INFO   [ChannelStartupService]  [string]  Baileys version: 2.3000.1057547456"
        self.assertIsNone(pair.parse_api_log_line("api-out.log", other_line, "pessoal"))

        own_line = "2026-12-05T11:26:18: [Evolution API]  [pessoal]  v2.3.7  16409   -  Sat Dec 05 2026 11:26:18     INFO   [ChannelStartupService]  [string]  Baileys version: 2.3000.1057547456"
        parsed = pair.parse_api_log_line("api-out.log", own_line, "pessoal")
        self.assertEqual(
            parsed,
            ("[11:26:18] [ChannelStartupService/INFO] Baileys version: 2.3000.1057547456", None),
        )

    def test_parse_skips_noisy_startup_lines(self):
        noisy = "2026-12-05T11:26:18: [Evolution API]  [pessoal]  v2.3.7  16409   -  Sat Dec 05 2026 11:26:18     INFO   [ChannelStartupService]  [string]  Browser: Evolution API,Chrome"
        self.assertIsNone(pair.parse_api_log_line("api-out.log", noisy, "pessoal"))

    def test_raw_mode_preserves_payload(self):
        line = "2026-12-05T11:26:18: \x1b[32mhello world\x1b[0m"
        parsed = pair.parse_api_log_line("api-out.log", line, "pessoal", raw=True)
        self.assertEqual(parsed, ("[11:26:18] [api-out.log] hello world", None))

    def test_log_tailer_reads_appended_lines_and_handles_truncation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "api-out.log"
            log_path.write_text("old line\n", encoding="utf-8")

            tailer = pair.LogTailer([log_path])
            tailer.seek_to_end()
            self.assertEqual(tailer.read_new_lines(), [])

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("partial ")
            self.assertEqual(tailer.read_new_lines(), [])

            with open(log_path, "a", encoding="utf-8") as f:
                f.write("line\nsecond line\n")
            new_lines = tailer.read_new_lines()
            self.assertEqual(
                new_lines,
                [("api-out.log", "partial line"), ("api-out.log", "second line")],
            )

            # Truncation / rotation resets offset
            log_path.write_text("rotated\n", encoding="utf-8")
            self.assertEqual(tailer.read_new_lines(), [("api-out.log", "rotated")])

    @patch("urllib.request.urlopen")
    def test_api_request_sets_origin_header(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"status": 200}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        status, body = pair.api_request("http://127.0.0.1:28080/instance/connectionState/pessoal", apikey="secret")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": 200})

        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.get_header("Origin"), "http://127.0.0.1:28080")
        self.assertEqual(req.get_header("Apikey"), "secret")


class TestSendQrEmail(unittest.TestCase):
    def test_skips_when_email_config_missing(self):
        self.assertFalse(pair.send_qr_email({}, "pessoal", qr_code_str="qr-data"))

    def test_sends_email_with_qr_png_attachment_via_ssl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            qr_path = Path(tmpdir) / "qr.png"
            qr_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-png")
            env_vars = {
                "PAIR_EMAIL_FROM": "gustavosoad@gmail.com",
                "PAIR_EMAIL_TO": "gustavosoad@gmail.com",
                "PAIR_EMAIL_APP_PASSWORD": "app-password-test",
                "PAIR_SMTP_HOST": "smtp.gmail.com",
                "PAIR_SMTP_PORT": "465",
            }
            mock_server = MagicMock()
            with patch("pair.smtplib.SMTP_SSL") as mock_smtp_ssl:
                mock_smtp_ssl.return_value.__enter__.return_value = mock_server
                ok = pair.send_qr_email(
                    env_vars,
                    "pessoal",
                    qr_png_path=qr_path,
                    qr_code_str="qr-string-123",
                )

            self.assertTrue(ok)
            mock_smtp_ssl.assert_called_once_with("smtp.gmail.com", 465, timeout=15)
            mock_server.login.assert_called_once_with(
                "gustavosoad@gmail.com", "app-password-test"
            )
            mock_server.send_message.assert_called_once()
            sent_msg = mock_server.send_message.call_args[0][0]
            self.assertEqual(sent_msg["From"], "gustavosoad@gmail.com")
            self.assertEqual(sent_msg["To"], "gustavosoad@gmail.com")
            self.assertIn("pessoal", sent_msg["Subject"])
            attachments = [
                part.get_filename()
                for part in sent_msg.iter_attachments()
            ]
            self.assertIn("qr.png", attachments)

    def test_returns_false_on_smtp_error(self):
        env_vars = {
            "PAIR_EMAIL_FROM": "gustavosoad@gmail.com",
            "PAIR_EMAIL_TO": "gustavosoad@gmail.com",
            "PAIR_EMAIL_APP_PASSWORD": "bad-password",
        }
        with patch("pair.smtplib.SMTP_SSL", side_effect=OSError("network error")):
            ok = pair.send_qr_email(
                env_vars,
                "pessoal",
                qr_png_path=None,
                qr_code_str="qr-string-123",
            )
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
