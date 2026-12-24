"""A simulated AxiDraw (EBB 2.7.0) on a pseudo terminal, for tests and for the demo.

Models the timing and the tiny command buffer of the board and records everything it draws.
Usage: fake_ebb.py <link> <log.json> [speed-up]
The log is written on SIGUSR1. A file <link>.nopower simulates a missing motor power supply.
"""
import json
import os
import select
import signal
import sys
import time
import tty

link, log = sys.argv[1:3]
SPEED = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
m, s = os.openpty()
tty.setraw(m)
tty.setraw(s)
if os.path.lexists(link):
    os.unlink(link)
os.symlink(os.ttyname(s), link)
a = b = 0
active = []          # (end, start, da, db)
ql, pen, volt = 0, None, 301
trace, gaps, n, worst, maxrate = [], [], 0, 0.0, 0.0
buf = b""


def now():
    return time.monotonic() * SPEED


def dump(*_):
    with open(log + ".tmp", "w") as f:
        json.dump({"pos": [a, b], "trace": trace, "gaps": gaps, "n": n, "maxrate": maxrate}, f)
    os.replace(log + ".tmp", log)


def clean():
    t = now()
    while active and active[0][0] <= t:
        active.pop(0)


def push(dur, da=0, db=0):
    clean()
    if len(active) >= 2:                      # buffer full: OK only comes when there is room
        time.sleep(max(0, active[0][0] - now()) / SPEED)
        clean()
    t = now()
    last = active[-1][0] if active else push.last
    if pen_down and (da or db) and push.move and t - last > 0.001:
        gaps.append(round((t - last) * 1000, 1))
    st = max(t, last)
    active.append((st + dur, st, da, db))
    push.last, push.move = st + dur, bool(da or db)


push.last, push.move, pen_down = 0, False, False
signal.signal(signal.SIGUSR1, dump)
signal.signal(signal.SIGTERM, lambda *_: (dump(), os._exit(0)))
out = lambda x: os.write(m, x.encode())
print("ready", flush=True)
while True:
    if b"\r" not in buf:
        try:
            if select.select([m], [], [], 1)[0]:
                buf += os.read(m, 4096)
        except InterruptedError:
            pass
        except OSError:
            time.sleep(0.05)
        continue
    raw, buf = buf.split(b"\r", 1)
    c = raw.decode().split(",")
    k = c[0]
    if k == "V":
        out("EBBv13_and_above EB Firmware Version 2.7.0\r\n")
    elif k == "QM":
        clean()
        out("QM,%d,0,0,%d\n\r" % (bool(active), len(active) > 1))
    elif k == "QS":
        out(f"{a},{b}\n\rOK\r\n")
    elif k == "QC":
        volt = 0 if os.path.exists(link + ".nopower") else 301
        out(f"0585,{volt:04d}\r\nOK\r\n")
    elif k == "QL":
        out(f"{ql}\r\nOK\r\n")
    elif k == "QB":
        out("0\r\nOK\r\n")
    elif k == "SM":
        d, da, db = int(c[1]), int(c[2]), int(c[3])
        r = max(abs(da), abs(db)) / d
        if d < 1 or r > 25:
            out("!5 Err: Bad parameter value\r\n")
            continue
        maxrate = max(maxrate, r)
        push(d / 1000, da, db)
        a += da
        b += db
        n += 1
        trace.append((int(pen_down), (a + b) / 160, (a - b) / 160))
        out("OK\r\n")
    elif k == "S2":
        push(int(c[4]) / 1000)
        pen_down = int(c[1]) < 18000
        out("OK\r\n")
    elif k == "ES":
        t = now()
        for e, st, da, db in active:           # take back the steps that were not made
            f = 1 - min(1, max(0, (t - st) / (e - st)))
            a -= round(da * f)
            b -= round(db * f)
        was, active = bool(active), []
        push.last = t
        trace.append((0, (a + b) / 160, (a - b) / 160))
        out(f"{int(was)}\n\rOK\r\n")
    elif k == "EM":
        a = b = 0
        out("OK\r\n")
    elif k == "SL":
        ql = (int(c[1]) + 128) % 256 - 128      # firmware 2.7.0 keeps it signed: 173 comes back as -83
        out("OK\r\n")
    elif k == "SR":
        out("OK\r\n")
    else:
        out(f"!8 Err: Unknown command '{k}'\r\n")
