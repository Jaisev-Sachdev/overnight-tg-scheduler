"""Telegram Bot API wrapper."""
from __future__ import annotations

import logging
import os
from typing import Optional

import requests

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_RETRIES = 2
TIMEOUT = 10


def send_message(chat_id: str, text: str, bot_token: Optional[str] = None) -> dict:
    """
    Send a message via Telegram Bot API.

    Args:
        chat_id: Telegram user/chat ID or @username.
        text: Message text (Markdown supported).
        bot_token: Bot token. Falls back to TG_BOT_TOKEN env var.

    Returns:
        dict with keys: ok (bool), result or error (str).

    Raises:
        ValueError: If no bot token is available.
    """
    token = bot_token or os.environ.get("TG_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("No Telegram bot token provided. Set TG_BOT_TOKEN or configure ~/.tg-scheduler/config.json")

    url = TELEGRAM_API.format(token=token)
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}

    last_error: Optional[str] = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.post(url, json=payload, timeout=TIMEOUT)
            data = resp.json()
            if data.get("ok"):
                logger.info("Sent to %s (attempt %d)", chat_id, attempt)
                return {"ok": True, "result": data.get("result")}
            last_error = data.get("description", "Unknown Telegram error")
            logger.warning("Telegram error (attempt %d): %s", attempt, last_error)
            if resp.status_code in (400, 403):
                # Bad request or forbidden — no point retrying
                break
        except requests.RequestException as e:
            last_error = str(e)
            logger.warning("Network error (attempt %d): %s", attempt, last_error)

    return {"ok": False, "error": last_error}
