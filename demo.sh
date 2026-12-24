#!/bin/bash
# Try PlotPi on any Linux or Mac computer, with a simulated AxiDraw instead of a real one.
#
#   ./demo.sh [port] [speed-up]       for example ./demo.sh 8000 20
#
# Drawings and settings end up in ./demo-data. Stop with Ctrl-C.
set -euo pipefail
cd "$(dirname "$0")"
PORT=${1:-8000} SPEED=${2:-1} DATA=${PLOTPI_DATA:-$PWD/demo-data}

PY=${PYTHON:-}
[ -n "$PY" ] || { [ -x .venv/bin/python ] && PY=.venv/bin/python || PY=python3; }
if ! "$PY" -c 'import sys, numpy; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  echo "PlotPi needs Python 3.9 or newer with numpy. Set it up like this:"
  echo "  python3 -m venv .venv && .venv/bin/pip install numpy"
  exit 1
fi

mkdir -p "$DATA"
trap 'trap - EXIT; kill $(jobs -p) 2>/dev/null; wait' EXIT
trap 'exit 0' INT TERM

"$PY" tests/fake_ebb.py "$DATA/ebb" "$DATA/ebb.json" "$SPEED" > /dev/null &
for _ in $(seq 50); do [ -L "$DATA/ebb" ] && break; sleep 0.1; done
PLOTPI_PORT="$DATA/ebb" "$PY" -u plotpi/motor.py "$DATA" &
PLOTPI_DRYRUN=1 "$PY" -u plotpi/web.py "$DATA" "$PORT" &

URL="http://localhost:$PORT"
for _ in $(seq 50); do curl -sf "$URL/api/files" > /dev/null && break; sleep 0.2; done
if [ "$(curl -sf "$URL/api/files")" = "[]" ]; then       # first start: load the example drawings
  for f in examples/*.svg; do
    curl -sf -o /dev/null -H 'X-PlotPi: 1' --data-binary "@$f" "$URL/api/files?name=$(basename "$f")"
  done
fi
echo
echo "  PlotPi is running with a simulated plotter: $URL"
echo "  Stop with Ctrl-C."
echo
wait
