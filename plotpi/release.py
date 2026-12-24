"""Forget the stored position before saxi starts, because saxi moves the carriage on its own."""
import json
import os
import sys

p = os.path.join(sys.argv[1], "motor.json")
try:
    with open(p) as f:
        d = json.load(f)
except (OSError, ValueError):
    sys.exit(0)
d["homed"] = False
with open(p + ".tmp", "w") as f:
    json.dump(d, f)
    f.flush()
    os.fsync(f.fileno())
os.replace(p + ".tmp", p)
