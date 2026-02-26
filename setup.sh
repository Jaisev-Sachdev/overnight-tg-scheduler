#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_PATH="/usr/local/bin/tg-schedule"
SERVICE_NAME="tg-scheduler"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

echo "=== Telegram Message Scheduler Setup ==="

# 1. Install Python dependencies
echo "Installing Python dependencies..."
pip3 install --break-system-packages -r "${SCRIPT_DIR}/requirements.txt" -q

# 2. Install package
echo "Installing tg-scheduler package..."
pip3 install --break-system-packages -e "${SCRIPT_DIR}" -q

# 3. Ensure symlink exists
if [[ ! -f "${BIN_PATH}" ]]; then
    ln -sf "$(which tg-schedule 2>/dev/null || echo "${SCRIPT_DIR}/tg_scheduler/cli.py")" "${BIN_PATH}" || true
fi

# 4. Create config directory
mkdir -p ~/.tg-scheduler/logs

# 5. Install systemd service
if command -v systemctl &>/dev/null; then
    echo "Installing systemd service..."
    cp "${SCRIPT_DIR}/tg-scheduler.service" "${SERVICE_FILE}"
    systemctl daemon-reload
    systemctl enable "${SERVICE_NAME}" 2>/dev/null || true
    echo "Systemd service installed (not started). Run: systemctl start ${SERVICE_NAME}"
else
    echo "systemctl not found — skipping service installation."
fi

echo ""
echo "=== Setup complete! ==="
echo ""
echo "Next: Configure your bot token:"
echo "  tg-schedule configure"
echo ""
echo "Or copy config manually:"
echo "  cp ${SCRIPT_DIR}/config.example.json ~/.tg-scheduler/config.json"
echo "  # then edit with your bot token"
echo ""
echo "Usage:"
echo "  tg-schedule send --to 123456789 --message 'Hello' --in 30m"
echo "  tg-schedule list"
echo "  tg-schedule start"
