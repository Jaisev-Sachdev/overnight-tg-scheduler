"""Click CLI for tg-schedule."""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
from typing import Optional

import arrow
import click

from . import storage
from .daemon import is_running, read_pid
from .scheduler import parse_time
from .telegram import send_message

logger = logging.getLogger(__name__)


def _get_token() -> Optional[str]:
    cfg = storage.load_config()
    return cfg.get("telegram_bot_token") or os.environ.get("TG_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")


def _format_row(m: dict) -> str:
    """Format a message for tabular display."""
    msg_preview = (m["message"][:40] + "…") if len(m["message"]) > 40 else m["message"]
    sched = arrow.get(m["scheduled_at"]).to("local").format("YYYY-MM-DD HH:mm")
    status_icons = {"pending": "⏳", "sent": "✅", "failed": "❌", "cancelled": "🚫"}
    icon = status_icons.get(m["status"], "?")
    return f"{m['id']}  {icon} {m['status']:<10}  to={m['to']:<15}  at={sched}  msg={msg_preview}"


@click.group()
@click.version_option()
def cli() -> None:
    """Telegram Message Scheduler — schedule messages for later delivery."""
    pass


# ──────────────────────────────────────────────
# send
# ──────────────────────────────────────────────
@cli.command()
@click.option("--to", "recipient", required=True, help="Telegram user ID or @username")
@click.option("--message", "-m", required=True, help="Message text")
@click.option("--at", "at_time", default=None, help='Absolute time, e.g. "2026-02-27 10:00"')
@click.option("--in", "in_time", default=None, help='Relative time, e.g. "2h", "30m", "1d"')
def send(recipient: str, message: str, at_time: Optional[str], in_time: Optional[str]) -> None:
    """Schedule a message for later delivery."""
    if at_time and in_time:
        raise click.UsageError("Provide either --at or --in, not both.")
    if not at_time and not in_time:
        raise click.UsageError("Provide --at <time> or --in <duration>.")

    time_str = at_time if at_time else in_time
    try:
        scheduled = parse_time(time_str)  # type: ignore[arg-type]
    except ValueError as e:
        raise click.ClickException(str(e))

    now = arrow.utcnow()
    if scheduled < now:
        click.echo(f"⚠️  Scheduled time is in the past ({scheduled.humanize()}). Sending immediately instead.")
        scheduled = now.shift(seconds=5)

    entry = storage.add_message(recipient, message, scheduled)
    local_time = scheduled.to("local").format("YYYY-MM-DD HH:mm:ss")
    click.echo(f"✅ Scheduled [{entry['id']}] → {recipient} at {local_time} ({scheduled.humanize()})")


# ──────────────────────────────────────────────
# list
# ──────────────────────────────────────────────
@cli.command(name="list")
@click.option("--pending", "status_filter", flag_value="pending", help="Show only pending messages")
@click.option("--sent", "status_filter", flag_value="sent", help="Show only sent messages")
@click.option("--failed", "status_filter", flag_value="failed", help="Show only failed messages")
@click.option("--cancelled", "status_filter", flag_value="cancelled", help="Show only cancelled messages")
@click.option("--all", "status_filter", flag_value="", default=True, help="Show all messages (default)")
def list_cmd(status_filter: str) -> None:
    """List scheduled messages."""
    msgs = storage.list_messages(status_filter or None)
    if not msgs:
        click.echo("No messages found.")
        return
    click.echo(f"{'ID':<30}  {'STATUS':<10}  {'TO':<15}  {'SCHEDULED':<16}  MESSAGE")
    click.echo("-" * 100)
    for m in sorted(msgs, key=lambda x: x["scheduled_at"]):
        click.echo(_format_row(m))


# ──────────────────────────────────────────────
# cancel
# ──────────────────────────────────────────────
@cli.command()
@click.argument("msg_id")
def cancel(msg_id: str) -> None:
    """Cancel a pending message."""
    if storage.cancel_message(msg_id):
        click.echo(f"🚫 Cancelled {msg_id}")
    else:
        m = storage.get_message(msg_id)
        if m is None:
            raise click.ClickException(f"Message '{msg_id}' not found.")
        raise click.ClickException(f"Cannot cancel: message is '{m['status']}'")


# ──────────────────────────────────────────────
# now (send immediately)
# ──────────────────────────────────────────────
@cli.command()
@click.argument("msg_id")
def now(msg_id: str) -> None:
    """Send a scheduled message immediately (bypass schedule)."""
    m = storage.get_message(msg_id)
    if m is None:
        raise click.ClickException(f"Message '{msg_id}' not found.")
    if m["status"] != "pending":
        raise click.ClickException(f"Message is already '{m['status']}'.")

    token = _get_token()
    if not token:
        raise click.ClickException("No bot token configured. Run: tg-schedule configure")

    click.echo(f"Sending {msg_id}…")
    try:
        result = send_message(m["to"], m["message"], bot_token=token)
    except Exception as e:
        result = {"ok": False, "error": str(e)}

    if result.get("ok"):
        storage.update_status(msg_id, "sent", sent_at=arrow.utcnow().isoformat())
        click.echo(f"✅ Sent {msg_id}")
    else:
        err = result.get("error", "Unknown error")
        storage.update_status(msg_id, "failed", error=err)
        raise click.ClickException(f"Send failed: {err}")


# ──────────────────────────────────────────────
# daemon control
# ──────────────────────────────────────────────
@cli.command()
def start() -> None:
    """Start the background daemon."""
    if is_running():
        click.echo(f"Daemon is already running (PID {read_pid()}).")
        return
    # Spawn as background process detached from current session
    env = os.environ.copy()
    proc = subprocess.Popen(
        [sys.executable, "-m", "tg_scheduler.daemon_entry"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        env=env,
        cwd=str(storage.DATA_DIR.parent),
    )
    # Brief wait to verify it starts
    import time
    time.sleep(1)
    if is_running():
        click.echo(f"✅ Daemon started (PID {read_pid()})")
    else:
        raise click.ClickException("Daemon failed to start. Check logs in ~/.tg-scheduler/logs/")


@cli.command()
def stop() -> None:
    """Stop the background daemon."""
    pid = read_pid()
    if pid is None or not is_running():
        click.echo("Daemon is not running.")
        return
    try:
        os.kill(pid, signal.SIGTERM)
        import time
        time.sleep(1)
        click.echo("✅ Daemon stopped.")
    except ProcessLookupError:
        click.echo("Daemon was not running (stale PID file cleaned up).")


@cli.command()
def status() -> None:
    """Check daemon status."""
    if is_running():
        click.echo(f"✅ Daemon is running (PID {read_pid()})")
    else:
        click.echo("❌ Daemon is not running.")

    pending = storage.list_messages("pending")
    click.echo(f"   Pending messages: {len(pending)}")


@cli.command()
def daemon() -> None:
    """Run the daemon in the foreground (used by systemd)."""
    from .daemon import run_daemon
    run_daemon()


# ──────────────────────────────────────────────
# configure
# ──────────────────────────────────────────────
@cli.command()
@click.option("--token", prompt="Telegram Bot Token", hide_input=True, help="Your bot token from @BotFather")
@click.option("--chat-id", prompt="Default Chat ID (leave blank to skip)", default="", help="Your Telegram user/chat ID")
@click.option("--interval", default=60, show_default=True, help="Check interval in seconds")
def configure(token: str, chat_id: str, interval: int) -> None:
    """Interactive setup: save bot token and config."""
    storage.ensure_dirs()
    cfg = {
        "telegram_bot_token": token,
        "default_chat_id": chat_id,
        "check_interval_seconds": interval,
    }
    with storage.CONFIG_FILE.open("w") as f:
        json.dump(cfg, f, indent=2)
    storage.CONFIG_FILE.chmod(0o600)
    click.echo(f"✅ Config saved to {storage.CONFIG_FILE}")
