#!/bin/bash
# Removes the Zeichenknecht services. Your drawings, your settings and this folder stay.
set -euo pipefail
UNITS=${ZEICHENKNECHT_UNITS:-/etc/systemd/system}
SUDOERS=${ZEICHENKNECHT_SUDOERS:-/etc/sudoers.d}
DATA=${ZEICHENKNECHT_DATA:-$HOME/zeichenknecht-data}

[ "$(id -u)" != 0 ] || { echo "Please run it as your normal user, without sudo." >&2; exit 1; }
PORT=$(sed -n 's/^ExecStart=.*web\.py".* \([0-9]*\)$/\1/p' "$UNITS/zeichenknecht-web.service" 2> /dev/null || true)
if curl -sf -m 5 "http://localhost:${PORT:-80}/api/status" 2> /dev/null | grep -q '"job": {'; then
  echo "A plot is running. Please try again when it has finished." >&2
  exit 1
fi
for s in zeichenknecht-web zeichenknecht-saxi zeichenknecht-motor; do
  [ -e "$UNITS/$s.service" ] || continue
  sudo systemctl disable -q --now "$s" || true
  sudo rm -f "${UNITS:?}/${s:?}.service"
done
sudo rm -f "${SUDOERS:?}/zeichenknecht"
sudo systemctl daemon-reload
echo "Zeichenknecht is removed. Your drawings and settings are still in $DATA"
echo "You can delete that folder and this one if you do not need them any more."
