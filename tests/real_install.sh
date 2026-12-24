#!/bin/bash
# Really installs Zeichenknecht with systemd, plots on a simulated plotter and removes everything again.
# Only for throw-away machines: the GitHub workflow runs it. It changes system services.
set -euo pipefail
[ "${CI:-}" = true ] || { echo "Only for the automatic tests on GitHub, it changes system services."; exit 1; }
cd "$(dirname "$0")/.."
step() { printf '\n==== %s\n' "$*"; }
api() { curl -sf -m 30 -H 'X-Zeichenknecht: 1' "http://localhost/api/$1" "${@:2}"; }
value() { python3 -c "import json, sys; d = json.load(sys.stdin); print($1)"; }
until_true() { for _ in $(seq 100); do [ "$(api "$1" | value "$2" 2> /dev/null)" = True ] && return; sleep 0.3; done; api "$1"; return 1; }
trap 'sudo journalctl -u zeichenknecht-motor -u zeichenknecht-web -n 40 --no-pager || true' ERR

step "install"
./install.sh
systemctl is-active zeichenknecht-motor zeichenknecht-web
systemctl is-enabled zeichenknecht-motor zeichenknecht-web
curl -sf http://localhost/ | grep -q app.js

step "connect the simulated plotter"
python3 tests/fake_ebb.py "$HOME/ebb" "$HOME/ebb.json" 5 &
sudo mkdir -p /etc/systemd/system/zeichenknecht-motor.service.d
printf '[Service]\nEnvironment="ZEICHENKNECHT_PORT=%s"\n' "$HOME/ebb" | sudo tee /etc/systemd/system/zeichenknecht-motor.service.d/test.conf
sudo systemctl daemon-reload
sudo systemctl restart zeichenknecht-motor
until_true status 'd["connected"]'

step "plot"
api config -X PUT -d '{"model": "a3"}'
FILE=$(api "files?name=three-colors.svg" --data-binary @examples/three-colors.svg | value 'd["id"]')
until_true "files/$FILE" 'd["planner"]["state"] == "done"'
PLAN=$(api "files/$FILE" | value 'd["plan"]')
api cmd -d '{"cmd": "home"}'
api plot -d "{\"file\": \"$FILE\", \"plan\": \"$PLAN\", \"layers\": [0], \"pen\": \"A\", \"label\": \"test\"}"
until_true status 'bool(d["job"])'

step "installing and removing are refused during a plot"
if ./install.sh; then exit 1; fi
if ./uninstall.sh; then exit 1; fi

step "the plot survives a restart of the page"
sudo systemctl restart zeichenknecht-web
until_true status 'bool(d["job"])'
api cmd -d '{"cmd": "cancel"}'
until_true status 'not d["job"] and d["state"] == "ready"'

step "install again: the drawing is still there"
./install.sh
until_true files "any(f['id'] == '$FILE' for f in d)"

step "only the expected commands work without a password"
sudo grep -h NOPASSWD /etc/sudoers.d/zeichenknecht
sudo visudo -cf /etc/sudoers.d/zeichenknecht

step "uninstall"
./uninstall.sh
if systemctl is-active -q zeichenknecht-motor || systemctl is-active -q zeichenknecht-web; then exit 1; fi
[ ! -e /etc/sudoers.d/zeichenknecht ]
[ -d "$HOME/zeichenknecht-data/files" ]
step "everything worked"
