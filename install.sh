#!/bin/bash
# Installs Zeichenknecht on a Raspberry Pi (or any Debian/Ubuntu computer with systemd) and starts it.
#
#   ./install.sh                         page on port 80: http://raspberrypi.local
#   ./install.sh --port 8000             page on another port
#   ./install.sh --saxi /usr/bin/saxi    also add saxi (already installed) to the menu of the page
#
# Run it as your normal user, it asks for sudo itself. Run it again after an update; drawings and settings stay.
set -euo pipefail

PORT=80 SAXI="" SAXI_PORT=8080
UNITS=${ZEICHENKNECHT_UNITS:-/etc/systemd/system}       # other folders are only for the tests
SUDOERS=${ZEICHENKNECHT_SUDOERS:-/etc/sudoers.d}
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=${ZEICHENKNECHT_DATA:-$HOME/zeichenknecht-data}
PY=/usr/bin/python3

say() { printf '\n%s\n' "$*"; }
die() { printf '\nNot installed: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --port) PORT=${2:-}; shift 2 || die "--port needs a number." ;;
    --saxi) SAXI=${2:-}; shift 2 || die "--saxi needs the path of the program." ;;
    -h | --help) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) die "unknown option $1. See ./install.sh --help" ;;
  esac
done

# ---- Checks: nothing is changed before all of them have passed ----
[ "$(uname -s)" = Linux ] || die "this script is for the Raspberry Pi. To try Zeichenknecht on this computer, use ./demo.sh"
[ "$(id -u)" != 0 ] || die "please run it as your normal user, without sudo."
command -v systemctl > /dev/null || die "systemd is needed."
command -v sudo > /dev/null || die "sudo is needed."
case $PORT in '' | *[!0-9]*) die "--port needs a number." ;; esac
[ "$PORT" -ge 1 ] && [ "$PORT" -le 65535 ] || die "the port has to be between 1 and 65535."
case "$HERE$DATA$SAXI" in *[\"%\\\$]*) die "the folder name contains one of the characters \" % \\ \$, please move Zeichenknecht." ;; esac
if [ -n "$SAXI" ]; then
  [ -x "$SAXI" ] && [ "${SAXI#/}" != "$SAXI" ] || die "$SAXI is not a program. Please give the full path, see: command -v saxi"
  [ "$PORT" != "$SAXI_PORT" ] || die "port $SAXI_PORT is needed for saxi. Please choose another --port."
fi
command -v curl > /dev/null || { say "Installing curl ..."; sudo apt-get update -q; sudo apt-get install -y -q curl; }
for p in "$PORT" 80 8080; do
  if curl -sf -m 5 "http://localhost:$p/api/status" 2> /dev/null | grep -q '"job": {'; then
    die "a plot is running. Please try again when it has finished."
  fi
done
if ! systemctl is-active -q zeichenknecht-web && curl -s -o /dev/null -m 5 "http://localhost:$PORT/"; then
  die "another program is using port $PORT. Stop it, or choose another one: ./install.sh --port 8000"
fi

# ---- Programs ----
if ! "$PY" -c 'import numpy' 2> /dev/null; then
  say "Installing Python and numpy ..."
  sudo apt-get update -q
  sudo apt-get install -y -q python3 python3-numpy
fi
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' || die "Python 3.9 or newer is needed (Raspberry Pi OS 11 or newer)."
"$PY" -c 'import numpy' || die "numpy could not be installed."
mkdir -p "$DATA"

# ---- Services ----
# The motor control runs on its own, with priority: nothing the page does can disturb a plot.
TMP=$(mktemp -d)
trap 'rm -rf "${TMP:?}"' EXIT
ME=$(id -un)
unit() { cat > "$TMP/$1.service"; }

unit zeichenknecht-motor << EOF
[Unit]
Description=Zeichenknecht: motor control
StartLimitIntervalSec=0

[Service]
User=$ME
SupplementaryGroups=dialout
ExecStart=$PY -u "$HERE/zeichenknecht/motor.py" "$DATA"
Restart=always
RestartSec=2
CPUWeight=1000

[Install]
WantedBy=multi-user.target
EOF

unit zeichenknecht-web << EOF
[Unit]
Description=Zeichenknecht: web page
After=network.target
StartLimitIntervalSec=0

[Service]
User=$ME
AmbientCapabilities=CAP_NET_BIND_SERVICE
ExecStart=$PY -u "$HERE/zeichenknecht/web.py" "$DATA" $PORT
Restart=always
RestartSec=2
Nice=5
CPUWeight=50
MemoryMax=70%
OOMPolicy=continue

[Install]
WantedBy=multi-user.target
EOF

SYSTEMCTL=$(command -v systemctl)
ALLOWED="$SYSTEMCTL poweroff, $SYSTEMCTL reboot"
SWITCH="$SYSTEMCTL start zeichenknecht-saxi, $SYSTEMCTL stop zeichenknecht-saxi, $SYSTEMCTL start zeichenknecht-motor"
if [ -n "$SAXI" ]; then
  NODE=$(command -v node || echo /usr/bin/node)
  unit zeichenknecht-saxi << EOF
[Unit]
Description=Zeichenknecht: saxi, started from the page
Conflicts=zeichenknecht-motor.service
After=zeichenknecht-motor.service

[Service]
User=$ME
SupplementaryGroups=dialout
Environment="PATH=$(dirname "$SAXI"):$(dirname "$NODE"):/usr/local/bin:/usr/bin:/bin"
ExecStartPre=$PY "$HERE/zeichenknecht/release.py" "$DATA"
ExecStart="$SAXI" --port $SAXI_PORT
Restart=on-failure
RestartSec=3
EOF
  ALLOWED="$ALLOWED, $SWITCH"
elif [ -e "$UNITS/zeichenknecht-saxi.service" ]; then      # keep what an earlier installation has set up
  ALLOWED="$ALLOWED, $SWITCH"
fi

# The page may only do this: shut down, restart, and switch between Zeichenknecht and saxi.
echo "$ME ALL=(root) NOPASSWD: $ALLOWED" > "$TMP/zeichenknecht"
sudo visudo -cqf "$TMP/zeichenknecht" || die "the rule for shutting down is not valid. Please report this."

say "Setting up the services ..."
sudo install -m 644 "$TMP"/zeichenknecht-*.service "$UNITS/"
sudo install -m 440 "$TMP/zeichenknecht" "$SUDOERS/zeichenknecht"
sudo systemctl daemon-reload
sudo systemctl enable -q zeichenknecht-motor zeichenknecht-web
[ ! -e "$UNITS/zeichenknecht-saxi.service" ] || sudo systemctl stop zeichenknecht-saxi
sudo systemctl restart zeichenknecht-motor zeichenknecht-web

for _ in $(seq 40); do
  curl -sf -o /dev/null -m 2 "http://localhost:$PORT/api/config" && break
  sleep 0.5
done
curl -sf -o /dev/null -m 2 "http://localhost:$PORT/api/config" || {
  sudo journalctl -u zeichenknecht-web -n 15 --no-pager || true
  echo "Zeichenknecht is installed, but the page does not answer. The lines above may show why." >&2
  exit 1
}

SUFFIX=$([ "$PORT" = 80 ] || echo ":$PORT")
say "Zeichenknecht is running. Open one of these addresses in a browser in your home network:"
echo "  http://$(hostname).local$SUFFIX"
for ip in $(hostname -I 2> /dev/null || true); do
  case $ip in *:* | 172.17.*) ;; *) echo "  http://$ip$SUFFIX" ;; esac
done
