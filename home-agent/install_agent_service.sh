#!/bin/bash
# ==============================================================================
# Script instalasi otomatis Home Agent di Raspberry Pi agar aktif 24/7 saat boot
# ==============================================================================

set -e

if [ "$EUID" -ne 0 ]; then
  echo "Harap jalankan dengan sudo: sudo ./install_agent_service.sh"
  exit 1
fi

AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_NAME="wifi-home-agent"
CURRENT_USER="${SUDO_USER:-$USER}"

echo ">>> [1/4] Memeriksa paket pendukung sistem Raspberry Pi..."
PACKAGES_TO_INSTALL=()
for pkg in python3-venv python3-pip wireless-tools speedtest-cli espeak-ng iproute2; do
    if ! dpkg -s "$pkg" >/dev/null 2>&1; then
        PACKAGES_TO_INSTALL+=("$pkg")
    fi
done

if [ ${#PACKAGES_TO_INSTALL[@]} -gt 0 ]; then
    echo "Menginstal paket yang dibutuhkan: ${PACKAGES_TO_INSTALL[*]}..."
    apt-get update -y && apt-get install -y "${PACKAGES_TO_INSTALL[@]}"
else
    echo "Semua paket pendukung sistem telah terpasang."
fi

echo ">>> [2/4] Menyiapkan virtualenv Python dan dependencies..."
cd "$AGENT_DIR"
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo ">>> [3/4] Mendaftarkan systemd service: ${SERVICE_NAME}..."
cat <<EOF > /etc/systemd/system/${SERVICE_NAME}.service
[Unit]
Description=Huawei Wi-Fi Remote Home Agent
After=network.target network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${CURRENT_USER}
WorkingDirectory=${AGENT_DIR}
EnvironmentFile=${AGENT_DIR}/agent_config.env
ExecStart=${AGENT_DIR}/venv/bin/python ${AGENT_DIR}/agent.py
Restart=always
RestartSec=5
# Izinkan non-root user melakukan packet sniffing (RAW) dan tc traffic shaping (ADMIN)
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW

[Install]
WantedBy=multi-user.target
EOF

echo ">>> [4/4] Memuat ulang dan menjalankan service..."
systemctl daemon-reload
systemctl enable ${SERVICE_NAME}
systemctl restart ${SERVICE_NAME}

echo "=============================================================================="
echo "✅ Berhasil! Home Agent telah terdaftar dan berjalan otomatis 24/7."
echo "Periksa status: sudo systemctl status ${SERVICE_NAME}"
echo "Pantau log:     sudo journalctl -u ${SERVICE_NAME} -f"
echo "=============================================================================="
