"""JSON queue management for scheduled messages."""
from __future__ import annotations

import json
import logging
import os
import random
import shutil
import string
import time
from pathlib import Path
from typing import List, Optional

import arrow

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.environ.get("TG_SCHEDULER_DIR", Path.home() / ".tg-scheduler"))
QUEUE_FILE = DATA_DIR / "queue.json"
LOGS_DIR = DATA_DIR / "logs"
PID_FILE = DATA_DIR / "daemon.pid"
CONFIG_FILE = DATA_DIR / "config.json"


def ensure_dirs() -> None:
    """Create required directories if they don't exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def _generate_id() -> str:
    """Generate a unique message ID."""
    ts = int(time.time())
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    return f"msg_{ts}_{suffix}"


def _load_queue() -> dict:
    """Load the queue from disk; reinitialize if corrupted."""
    if not QUEUE_FILE.exists():
        return {"messages": []}
    try:
        with QUEUE_FILE.open() as f:
            data = json.load(f)
        if not isinstance(data, dict) or "messages" not in data:
            raise ValueError("Invalid queue format")
        return data
    except (json.JSONDecodeError, ValueError) as e:
        logger.error("Queue file corrupted (%s); backing up and reinitializing.", e)
        backup = QUEUE_FILE.with_suffix(".json.bak")
        shutil.copy2(QUEUE_FILE, backup)
        return {"messages": []}


def _save_queue(data: dict) -> None:
    """Atomically write queue to disk."""
    tmp = QUEUE_FILE.with_suffix(".json.tmp")
    with tmp.open("w") as f:
        json.dump(data, f, indent=2)
    tmp.replace(QUEUE_FILE)


def add_message(to: str, message: str, scheduled_at: arrow.Arrow) -> dict:
    """Add a new pending message to the queue. Returns the created entry."""
    ensure_dirs()
    data = _load_queue()
    entry = {
        "id": _generate_id(),
        "to": to,
        "message": message,
        "scheduled_at": scheduled_at.isoformat(),
        "created_at": arrow.utcnow().isoformat(),
        "status": "pending",
        "sent_at": None,
        "error": None,
    }
    data["messages"].append(entry)
    _save_queue(data)
    logger.info("Queued message %s to %s at %s", entry["id"], to, scheduled_at)
    return entry


def list_messages(status_filter: Optional[str] = None) -> List[dict]:
    """Return messages, optionally filtered by status."""
    ensure_dirs()
    data = _load_queue()
    msgs = data["messages"]
    if status_filter:
        msgs = [m for m in msgs if m["status"] == status_filter]
    return msgs


def get_message(msg_id: str) -> Optional[dict]:
    """Return a single message by ID, or None."""
    data = _load_queue()
    for m in data["messages"]:
        if m["id"] == msg_id:
            return m
    return None


def update_status(msg_id: str, status: str, sent_at: Optional[str] = None, error: Optional[str] = None) -> bool:
    """Update status of a message. Returns True if found."""
    data = _load_queue()
    for m in data["messages"]:
        if m["id"] == msg_id:
            m["status"] = status
            if sent_at is not None:
                m["sent_at"] = sent_at
            if error is not None:
                m["error"] = error
            _save_queue(data)
            return True
    return False


def cancel_message(msg_id: str) -> bool:
    """Cancel a pending message. Returns True if cancelled."""
    data = _load_queue()
    for m in data["messages"]:
        if m["id"] == msg_id:
            if m["status"] != "pending":
                return False
            m["status"] = "cancelled"
            _save_queue(data)
            return True
    return False


def get_due_messages() -> List[dict]:
    """Return all pending messages whose scheduled_at <= now."""
    data = _load_queue()
    now = arrow.utcnow()
    return [
        m for m in data["messages"]
        if m["status"] == "pending" and arrow.get(m["scheduled_at"]) <= now
    ]


def load_config() -> dict:
    """Load config; return defaults if missing."""
    ensure_dirs()
    defaults = {
        "telegram_bot_token": "",
        "default_chat_id": "",
        "check_interval_seconds": 60,
    }
    if not CONFIG_FILE.exists():
        return defaults
    try:
        with CONFIG_FILE.open() as f:
            cfg = json.load(f)
        return {**defaults, **cfg}
    except (json.JSONDecodeError, OSError) as e:
        logger.error("Failed to read config: %s", e)
        return defaults
