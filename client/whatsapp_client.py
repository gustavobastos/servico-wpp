#!/usr/bin/env python3
"""
Python WhatsApp client wrapper for local Evolution API gateway.
Includes Brazilian phone number sanitization, individual text dispatch,
and bulk sending with anti-ban randomized jitter delay queues.
"""

import argparse
import datetime
import json
import logging
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import requests

logger = logging.getLogger("whatsapp_client")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOTENV_PATH = PROJECT_ROOT / ".env"

# All valid Brazilian area codes (DDDs)
VALID_DDDS = {
    11, 12, 13, 14, 15, 16, 17, 18, 19,
    21, 22, 24, 27, 28,
    31, 32, 33, 34, 35, 37, 38,
    41, 42, 43, 44, 45, 46, 47, 48, 49,
    51, 53, 54, 55,
    61, 62, 63, 64, 65, 66, 67, 68, 69,
    71, 73, 74, 75, 77, 79,
    81, 82, 83, 84, 85, 86, 87, 88, 89,
    91, 92, 93, 94, 95, 96, 97, 98, 99,
}


def load_dotenv(dotenv_path: Path = DOTENV_PATH) -> Dict[str, str]:
    """Parse .env file directly into a dict."""
    env: Dict[str, str] = {}
    if not os.path.exists(dotenv_path):
        return env
    with open(dotenv_path, "r", encoding="utf-8") as f:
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


def sanitize_brazilian_number(number: str) -> str:
    """
    Sanitize and validate a Brazilian phone number to 55+DDD+number format.

    Rules:
    - Strips all non-digit characters.
    - 10 or 11 digits: validates DDD (11-99) and prepends country code '55'.
    - 12 or 13 digits: validates prefix '55' and subsequent DDD (11-99).
    - Raises ValueError for invalid length, non-existent DDD, or missing 55 country code.
    """
    if not isinstance(number, str):
        raise ValueError(f"Phone number must be a string, got {type(number).__name__}")

    digits = re.sub(r"\D", "", number)

    if not digits:
        raise ValueError("Phone number is empty or contains no digits")

    if len(digits) in (10, 11):
        ddd = int(digits[:2])
        if ddd not in VALID_DDDS:
            raise ValueError(f"Invalid Brazilian DDD area code: {ddd} in number '{number}'")
        return f"55{digits}"

    if len(digits) in (12, 13):
        if not digits.startswith("55"):
            raise ValueError(
                f"Number with {len(digits)} digits must start with country code '55': '{number}'"
            )
        ddd = int(digits[2:4])
        if ddd not in VALID_DDDS:
            raise ValueError(f"Invalid Brazilian DDD area code: {ddd} in number '{number}'")
        return digits

    raise ValueError(
        f"Invalid phone number length ({len(digits)} digits). Expected 10/11 digits (with DDD) or 12/13 digits (with 55+DDD): '{number}'"
    )


class WhatsAppClient:
    """
    Lightweight client wrapper for local Evolution API gateway.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        instance: str = "pessoal",
        timeout: int = 15,
    ):
        if not base_url:
            env = load_dotenv()
            server_url = env.get("SERVER_URL") or os.environ.get("SERVER_URL")
            if server_url:
                base_url = server_url
            else:
                port = env.get("SERVER_PORT") or os.environ.get("SERVER_PORT") or "28080"
                base_url = f"http://127.0.0.1:{port}"

        self.base_url = base_url.rstrip("/")
        self.instance = instance
        self.timeout = timeout

        if not api_key:
            env = load_dotenv()
            api_key = env.get("AUTHENTICATION_API_KEY") or os.environ.get(
                "AUTHENTICATION_API_KEY"
            )

        if not api_key:
            raise ValueError(
                "API key not provided and AUTHENTICATION_API_KEY not found in .env or environment"
            )

        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update(
            {
                "apikey": self.api_key,
                "Content-Type": "application/json",
                "Origin": self.base_url,
            }
        )

    def send_text(self, to: str, text: str) -> Dict[str, Any]:
        """
        Send a plain text message to a WhatsApp recipient.
        Automatically sanitizes Brazilian phone number.
        """
        sanitized_number = sanitize_brazilian_number(to)
        url = f"{self.base_url}/message/sendText/{self.instance}"
        payload = {
            "number": sanitized_number,
            "text": text,
        }

        try:
            response = self.session.post(url, json=payload, timeout=self.timeout)
        except requests.RequestException as e:
            logger.error("Failed to connect to Evolution API at %s: %s", url, e)
            raise RuntimeError(f"Network error sending message to {sanitized_number}: {e}") from e

        if response.status_code not in (200, 201):
            logger.error(
                "Evolution API returned HTTP %s: %s",
                response.status_code,
                response.text,
            )
            raise RuntimeError(
                f"Evolution API error ({response.status_code}) sending to {sanitized_number}: {response.text}"
            )

        try:
            return response.json()
        except Exception:
            return {"status": "SUCCESS", "raw_response": response.text}

    def send_bulk(
        self,
        messages: Union[List[Tuple[str, str]], List[Dict[str, str]]],
        min_delay: float = 5.0,
        max_delay: float = 15.0,
        delay_func: Optional[Callable[[float], None]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Send messages sequentially to multiple recipients with randomized anti-ban jitter delays.

        :param messages: List of (recipient, text) tuples or dicts with 'to' and 'text' keys
        :param min_delay: Minimum delay in seconds between messages (default 5.0)
        :param max_delay: Maximum delay in seconds between messages (default 15.0)
        :param delay_func: Custom delay function for testing (e.g. mock sleep)
        :return: Summary list of dispatch results
        """
        if min_delay < 0 or max_delay < min_delay:
            raise ValueError(
                f"Invalid delay bounds: min_delay={min_delay}, max_delay={max_delay}"
            )

        results: List[Dict[str, Any]] = []
        total = len(messages)
        sleep_action = delay_func if delay_func is not None else time.sleep

        for idx, item in enumerate(messages):
            if isinstance(item, (tuple, list)):
                recipient, text = item[0], item[1]
            elif isinstance(item, dict):
                recipient = item.get("to") or item.get("number") or ""
                text = item.get("text") or item.get("message") or ""
            else:
                logger.error("Invalid message item format at index %d: %s", idx, type(item))
                results.append(
                    {
                        "recipient": str(item),
                        "status": "error",
                        "response": None,
                        "error": f"Invalid message item type: {type(item).__name__}",
                        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    }
                )
                continue

            ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
            logger.info("[%d/%d] Dispatching message to %s...", idx + 1, total, recipient)

            try:
                resp = self.send_text(recipient, text)
                results.append(
                    {
                        "recipient": recipient,
                        "status": "sent",
                        "response": resp,
                        "error": None,
                        "timestamp": ts,
                    }
                )
                logger.info("[%d/%d] Message sent successfully to %s", idx + 1, total, recipient)
            except Exception as e:
                logger.warning("[%d/%d] Failed sending to %s: %s", idx + 1, total, recipient, e)
                results.append(
                    {
                        "recipient": recipient,
                        "status": "error",
                        "response": None,
                        "error": str(e),
                        "timestamp": ts,
                    }
                )

            # Apply anti-ban jitter delay if not the final message
            if idx < total - 1:
                jitter = random.uniform(min_delay, max_delay)
                logger.info(
                    "Anti-ban jitter delay: sleeping for %.2fs before next message...",
                    jitter,
                )
                sleep_action(jitter)

        return results

    def set_webhook(
        self,
        webhook_url: str = "http://127.0.0.1:28090/webhook",
        enabled: bool = True,
        events: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Configure webhook notification settings on Evolution API for this instance.

        :param webhook_url: Destination URL where Evolution API POSTs events
        :param enabled: Whether webhooks are enabled
        :param events: List of event types to forward (defaults to core message & connection events)
        """
        if events is None:
            events = [
                "MESSAGES_UPSERT",
                "SEND_MESSAGE",
                "CONNECTION_UPDATE",
                "MESSAGES_UPDATE",
            ]

        url = f"{self.base_url}/webhook/set/{self.instance}"
        payload = {
            "webhook": {
                "enabled": enabled,
                "url": webhook_url,
                "byEvents": False,
                "base64": False,
                "events": events,
            }
        }

        try:
            response = self.session.post(url, json=payload, timeout=self.timeout)
        except requests.RequestException as e:
            logger.error("Failed to connect to Evolution API webhook config: %s", e)
            raise RuntimeError(f"Network error setting webhook: {e}") from e

        if response.status_code not in (200, 201):
            logger.error(
                "Evolution API webhook config error HTTP %s: %s",
                response.status_code,
                response.text,
            )
            raise RuntimeError(
                f"Evolution API error ({response.status_code}) setting webhook: {response.text}"
            )

        try:
            return response.json()
        except Exception:
            return {"status": "SUCCESS", "raw_response": response.text}

    def get_webhook(self) -> Dict[str, Any]:
        """
        Retrieve current webhook configuration for this instance from Evolution API.
        """
        url = f"{self.base_url}/webhook/find/{self.instance}"
        try:
            response = self.session.get(url, timeout=self.timeout)
        except requests.RequestException as e:
            logger.error("Failed to retrieve webhook settings: %s", e)
            raise RuntimeError(f"Network error getting webhook: {e}") from e

        if response.status_code not in (200, 201):
            logger.error(
                "Evolution API returned HTTP %s getting webhook: %s",
                response.status_code,
                response.text,
            )
            raise RuntimeError(
                f"Evolution API error ({response.status_code}) getting webhook: {response.text}"
            )

        try:
            return response.json()
        except Exception:
            return {"raw_response": response.text}


def main() -> None:
    """CLI entrypoint for testing individual and bulk message dispatches."""
    parser = argparse.ArgumentParser(
        description="WhatsApp client CLI for local Evolution API gateway"
    )
    parser.add_argument("--to", help="Recipient phone number (e.g. (11) 98765-4321)")
    parser.add_argument("--message", help="Message text to send")
    parser.add_argument(
        "--bulk-file",
        help="JSON file containing array of recipient/text objects or tuples for batch send",
    )
    parser.add_argument(
        "--instance", default="pessoal", help="Evolution API instance name (default: pessoal)"
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:28080",
        help="Evolution API base URL (default: http://127.0.0.1:28080)",
    )
    parser.add_argument(
        "--min-delay",
        type=float,
        default=5.0,
        help="Minimum anti-ban jitter delay in seconds (default: 5.0)",
    )
    parser.add_argument(
        "--max-delay",
        type=float,
        default=15.0,
        help="Maximum anti-ban jitter delay in seconds (default: 15.0)",
    )

    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        client = WhatsAppClient(
            base_url=args.base_url,
            instance=args.instance,
        )
    except Exception as e:
        logger.error("Failed to initialize WhatsAppClient: %s", e)
        sys.exit(1)

    if args.bulk_file:
        try:
            with open(args.bulk_file, "r", encoding="utf-8") as f:
                batch_data = json.load(f)
            if not isinstance(batch_data, list):
                logger.error("Bulk file must contain a JSON list")
                sys.exit(1)
            results = client.send_bulk(
                batch_data, min_delay=args.min_delay, max_delay=args.max_delay
            )
            print(json.dumps(results, indent=2, ensure_ascii=False))
        except Exception as e:
            logger.error("Error during bulk sending: %s", e)
            sys.exit(1)
    elif args.to and args.message:
        try:
            resp = client.send_text(args.to, args.message)
            print(json.dumps(resp, indent=2, ensure_ascii=False))
        except Exception as e:
            logger.error("Failed to send message: %s", e)
            sys.exit(1)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
