"""Background daemon: checks the queue every N seconds and sends due messages."""
from __future__ import annotations

import logging
import os
import signal
import sys
import time
from pathlib import Path

import arrow

from . import storage
from .telegram import send_message

logger = logging.getLogger(__name__)


def _setup_logging() -> None:
    """Configure file + stderr logging."""
    storage.ensure_dirs()
    today = arrow.now().format("YYYY-MM-DD")
    log_file = storage.LOGS_DIR / f"{today}.log"

    handlers: list[logging.Handler] = [
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stderr),
    ]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def _write_pid() -> None:
    storage.PID_FILE.write_text(str(os.getpid()))


def _clear_pid() -> None:
    try:
        storage.PID_FILE.unlink()
    except FileNotFoundError:
        pass


def read_pid() -> int | None:
    """Return the daemon PID from the PID file, or None."""
    if not storage.PID_FILE.exists():
        return None
    try:
        return int(storage.PID_FILE.read_text().strip())
    except (ValueError, OSError):
        return None


def is_running() -> bool:
    """Check if the daemon process is alive."""
    pid = read_pid()
    if pid is None:
        return False
    try:
        os.kill(pid, 0)  # Signal 0 = check existence
        return True
    except (ProcessLookupError, PermissionError):
        _clear_pid()
        return False


def process_due_messages(config: dict) -> None:
    """Find and send all messages that are due."""
    due = storage.get_due_messages()
    if not due:
        return
    logger.info("Found %d due message(s)", len(due))
    token = config.get("telegram_bot_token") or os.environ.get("TG_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
    for msg in due:
        logger.info("Sending %s to %s", msg["id"], msg["to"])
        try:
            result = send_message(msg["to"], msg["message"], bot_token=token)
        except Exception as e:
            result = {"ok": False, "error": str(e)}

        if result.get("ok"):
            storage.update_status(msg["id"], "sent", sent_at=arrow.utcnow().isoformat())
            logger.info("✓ Sent %s", msg["id"])
        else:
            err = result.get("error", "Unknown error")
            storage.update_status(msg["id"], "failed", error=err)
            logger.error("✗ Failed %s: %s", msg["id"], err)


def run_daemon() -> None:
    """Main daemon loop. Blocks until SIGTERM/SIGINT."""
    _setup_logging()
    _write_pid()
    logger.info("Daemon started (PID %d)", os.getpid())

    def _shutdown(signum: int, frame: object) -> None:
        logger.info("Daemon shutting down (signal %d)", signum)
        _clear_pid()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    try:
        while True:
            config = storage.load_config()
            interval = max(10, int(config.get("check_interval_seconds", 60)))
            try:
                process_due_messages(config)
            except Exception as e:
                logger.exception("Unexpected error processing messages: %s", e)
            time.sleep(interval)
    finally:
        _clear_pid()
