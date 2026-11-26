#!/usr/bin/env bash
set -euo pipefail
TASK_USER="$(id -un)"
TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
sudo apt-get install -y python3-smbus python3-serial iw network-manager
if [[ ! "$TASK_USER" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*\$?$ ]]; then
    echo "Unsupported account name for Wi-Fi helper installation" >&2; exit 1
fi
sudo install -o root -g root -m 0755 "$TASK_DIR/pi_wifi_setup.py" /usr/local/sbin/stem-wifi-helper
TASK_SUDO_RULE="$(mktemp)"
trap 'rm -f -- "$TASK_SUDO_RULE"' EXIT
printf '%s ALL=(root) NOPASSWD: /usr/local/sbin/stem-wifi-helper ""\n' "$TASK_USER" > "$TASK_SUDO_RULE"
sudo visudo -cf "$TASK_SUDO_RULE"
sudo install -o root -g root -m 0440 "$TASK_SUDO_RULE" /etc/sudoers.d/stem-wifi-helper
sudo systemctl stop stem-bracelet.service 2>/dev/null || true
sudo tee /etc/systemd/system/stem-bracelet.service >/dev/null <<EOF
[Unit]
Description=STEM bracelet sensors and experimental school alerts
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$TASK_USER
SupplementaryGroups=i2c dialout
WorkingDirectory=$TASK_DIR
ExecStart=/usr/bin/python3 -u "$TASK_DIR/sensor_stream.py" --daemon --runtime-dir /run/stem-bracelet --state-dir "$TASK_DIR/bracelet_state"
Restart=always
RestartSec=3
RuntimeDirectory=stem-bracelet
RuntimeDirectoryMode=0700
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now stem-bracelet.service
sudo systemctl --no-pager --full status stem-bracelet.service
echo "Bracelet service installed. It continues reading sensors when laptop SSH disconnects."
echo "Restricted network/device helper installed: WPA2/WPA3 handover, rollback and confirmed power/service actions."
