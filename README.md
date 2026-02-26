# tg-scheduler — Telegram Message Scheduler

Schedule Telegram messages for later delivery via a lightweight Python CLI + background daemon.

## Features

- Schedule messages with **absolute** or **relative** times
- Background daemon checks every minute, sends due messages automatically
- JSON queue persisted at `~/.tg-scheduler/queue.json`
- Systemd service for production use
- Daily rotating logs at `~/.tg-scheduler/logs/`
- Simple, zero-dependency CLI powered by Click

---

## Quick Start

### 1. Install

```bash
bash setup.sh
```

### 2. Configure

```bash
tg-schedule configure
# Enter your bot token (from @BotFather) and your Telegram chat ID
```

Or manually:
```bash
cp config.example.json ~/.tg-scheduler/config.json
# Edit the file with your values
chmod 600 ~/.tg-scheduler/config.json
```

**Getting your bot token:**  
Talk to [@BotFather](https://t.me/botfather) → `/newbot` → copy the token.

**Getting your chat ID:**  
Send a message to your bot, then visit:  
`https://api.telegram.org/bot<TOKEN>/getUpdates`

### 3. Start the daemon

```bash
tg-schedule start
# or via systemd:
systemctl start tg-scheduler
```

---

## CLI Reference

### Schedule a message

```bash
# Absolute time
tg-schedule send --to 123456789 --message "Hello!" --at "2026-02-27 10:00"

# Relative time
tg-schedule send --to @username --message "Don't forget!" --in 30m
tg-schedule send --to 123456789 --message "Meeting in an hour" --in 1h
tg-schedule send --to 123456789 --message "Tomorrow reminder" --in 1d
```

### List messages

```bash
tg-schedule list            # all messages
tg-schedule list --pending  # pending only
tg-schedule list --sent     # sent only
tg-schedule list --failed   # failed only
```

### Cancel a message

```bash
tg-schedule cancel msg_1709062800_abc123
```

### Send immediately (bypass schedule)

```bash
tg-schedule now msg_1709062800_abc123
```

### Daemon control

```bash
tg-schedule start    # start background daemon
tg-schedule stop     # stop daemon
tg-schedule status   # check if running + pending count
```

### Run in foreground (for systemd)

```bash
tg-schedule daemon
```

---

## Time Formats

| Format | Example |
|--------|---------|
| Relative minutes | `30m`, `in 30m` |
| Relative hours | `2h`, `in 2h` |
| Relative days | `1d`, `in 1d` |
| Relative weeks | `1w`, `in 1w` |
| Absolute datetime | `2026-02-27 10:00` |
| ISO 8601 | `2026-02-27T10:00:00` |

---

## File Locations

| File | Purpose |
|------|---------|
| `~/.tg-scheduler/config.json` | Bot token and settings |
| `~/.tg-scheduler/queue.json` | Message queue |
| `~/.tg-scheduler/logs/YYYY-MM-DD.log` | Daily logs |
| `~/.tg-scheduler/daemon.pid` | Daemon PID file |

---

## Configuration

`~/.tg-scheduler/config.json`:

```json
{
  "telegram_bot_token": "YOUR_BOT_TOKEN",
  "default_chat_id": "123456789",
  "check_interval_seconds": 60
}
```

| Key | Default | Description |
|-----|---------|-------------|
| `telegram_bot_token` | — | **Required.** From @BotFather. |
| `default_chat_id` | — | Optional default recipient |
| `check_interval_seconds` | 60 | How often daemon checks queue |

---

## Systemd Service

```bash
# Install (done by setup.sh)
cp tg-scheduler.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable tg-scheduler
systemctl start tg-scheduler

# Logs
journalctl -u tg-scheduler -f
```

---

## Error Handling

- **Past scheduled time**: Message is sent immediately
- **Invalid Telegram chat ID**: Marked as `failed`, daemon continues
- **Network errors**: Retried once, then marked `failed`
- **Corrupted queue**: Backed up to `queue.json.bak`, queue reset
- **Daemon crash**: Systemd auto-restarts after 10 seconds

---

## License

MIT — use freely.
