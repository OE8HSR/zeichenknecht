#!/bin/bash
# Removes the PlotPi services. Your drawings, your settings and this folder stay.
set -euo pipefail
UNITS=${PLOTPI_UNITS:-/etc/systemd/system}
SUDOERS=${PLOTPI_SUDOERS:-/etc/sudoers.d}
DATA=${PLOTPI_DATA:-$HOME/plotpi-data}

[ "$(id -u)" != 0 ] || { echo "Please run it as your normal user, without sudo." >&2; exit 1; }
PORT=$(sed -n 's/^ExecStart=.*web\.py".* \([0-9]*\)$/\1/p' "$UNITS/plotpi-web.service" 2> /dev/null || true)
if curl -sf -m 5 "http://localhost:${PORT:-80}/api/status" 2> /dev/null | grep -q '"job": {'; then
  echo "A plot is running. Please try again when it has finished." >&2
  exit 1
fi
for s in plotpi-web plotpi-saxi plotpi-motor; do
  [ -e "$UNITS/$s.service" ] || continue
  sudo systemctl disable -q --now "$s" || true
  sudo rm -f "${UNITS:?}/${s:?}.service"
done
sudo rm -f "${SUDOERS:?}/plotpi"
sudo systemctl daemon-reload
echo "PlotPi is removed. Your drawings and settings are still in $DATA"
echo "You can delete that folder and this one if you do not need them any more."
