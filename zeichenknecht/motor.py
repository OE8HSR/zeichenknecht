"""Plotter control: a small process of its own. It is the only one that talks to the AxiDraw.

The web server reaches it through a local socket. If the web server crashes or
restarts, the plot keeps running.
"""
import gc
import glob
import json
import math
import os
import queue
import select
import socket
import sys
import termios
import threading
import time
import tty

import numpy as np

import config
from messages import Fault, describe, msg, text

STEPS = 80                # motor steps per mm at 1/16 microstepping, the same on every AxiDraw
MARK = (5.0, 5.0)         # where the cross is drawn, mm from the paper corner
REACH = 4.0               # mm, largest correction of the zero point. Less than MARK: nobody can take the paper corner for the cross
COOKIE = 173              # stored in the plotter: proves that it was not restarted
SLOWEST = 0.15
START_TIME = 4            # seconds, less than the web server waits
SERVO = {"standard": (9855, 27831, 4), "brushless": (5400, 12600, 5)}


class LinkError(Fault):
    pass


class Refused(Fault):
    pass


class EStop(Exception):
    pass


class Cancel(Exception):
    pass


class Board:
    """Serial connection to the EBB controller (firmware 2.6.2 or newer)."""

    def __init__(self, port):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.buf = b""
        try:
            tty.setraw(self.fd)
            time.sleep(0.15)
            termios.tcflush(self.fd, termios.TCIOFLUSH)
            for _ in range(4):
                self.write("V")
                line = self.line(1.5, soft=True)
                if line and "EBB" in line:
                    break
                time.sleep(0.2)
                self.drain()
            else:
                raise LinkError("link.no_answer")
            self.version = line.rsplit(" ", 1)[-1]
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def drain(self):
        while select.select([self.fd], [], [], 0.05)[0]:
            if not os.read(self.fd, 4096):
                break
        self.buf = b""

    def write(self, s):
        data, end = (s + "\r").encode(), time.monotonic() + 5
        try:
            while data:
                if not select.select([], [self.fd], [], max(0, end - time.monotonic()))[1]:
                    raise LinkError("link.stuck")
                try:
                    data = data[os.write(self.fd, data):]
                except BlockingIOError:      # just not ready, the cable is still there
                    time.sleep(0.001)
        except (OSError, TypeError, ValueError) as e:
            raise LinkError("link.lost") from e

    def line(self, timeout=8.0, soft=False):
        end = time.monotonic() + timeout
        while True:
            for i, c in enumerate(self.buf):
                if c in b"\r\n":
                    out, self.buf = self.buf[:i], self.buf[i + 1:]
                    if out.strip():
                        return out.decode("ascii", "replace").strip()
                    break
            else:
                left = end - time.monotonic()
                try:
                    if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                        if soft:
                            return None
                        raise LinkError("link.no_answer")
                    data = os.read(self.fd, 4096)
                except BlockingIOError:
                    time.sleep(0.001)
                    continue
                except (OSError, TypeError, ValueError) as e:
                    raise LinkError("link.lost") from e
                if not data:
                    raise LinkError("link.lost")
                self.buf += data

    def cmd(self, s):
        """Command that ends with OK; returns the data lines before it."""
        self.write(s)
        out = []
        while True:
            line = self.line()
            if line == "OK":
                return out
            if line.startswith("!"):
                raise LinkError("link.error", line=line, command=s)
            out.append(line)

    def pair(self, s):
        return tuple(int(x) for x in self.cmd(s)[-1].split(",")[:2])

    def moving(self):
        self.write("QM")
        p = self.line().split(",")
        return "1" in (p[1], p[-1])


class Motor:
    def __init__(self, data, port=None):
        self.data, self.port = data, port
        self.configure()
        os.makedirs(os.path.join(data, "progress"), exist_ok=True)
        self.file = os.path.join(data, "motor.json")
        s = self.read(self.file) or {}
        self.zero = s.get("zero", [0.0, 0.0])
        # The zero point belongs to the sheet of one drawing: {file: {"shift": [x, y], "cross": drawn}}.
        # It is the cross, or the paper corner if there is none, and it applies to every pen.
        self.sheets = s.get("sheets", {})
        self.sheet = s.get("sheet", "")
        self.pen = s.get("pen") or {"id": "", "up": 60, "down": 30, "servo": "standard"}
        self.homed = False
        self.board = None
        self.on = False
        self.pos = [0, 0]            # steps, counted from the home corner
        self.qs0 = [0, 0]
        self.down = None             # unknown until the pen has moved once
        self.at_zero = False         # the zero point may only be set after driving there
        self.state, self.msg, self.err = "disconnected", None, None
        self.volt = 0.0
        self.k, self.feed = 1.0, 1.0
        self.lift, self.drop = 0.15, 0.15
        self.tv, self.ta = 150.0, 400.0
        self.want_pause = self.want_cancel = self.want_stop = False
        self.job = None
        self.q = queue.Queue()
        self.starting = False        # a plot has been accepted but is not drawing yet
        self.start_lock = threading.Lock()
        self.dirty = threading.Event()
        self.lock = threading.Lock()
        self.last = time.monotonic()

    def configure(self):
        """Read model and idle time from the settings."""
        cfg = config.load(self.data)
        self.size = config.model(cfg)["size"]
        self.idle_off = cfg["idleOff"] * 60

    # ---- Files ----
    @staticmethod
    def read(p):
        try:
            with open(p) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    @staticmethod
    def store(p, d):
        t = p + ".tmp"
        with open(t, "w") as f:
            json.dump(d, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(t, p)

    def save(self):
        with self.lock:
            self.store(self.file, {"zero": self.zero, "sheets": self.sheets, "sheet": self.sheet, "pen": self.pen,
                                   "homed": self.homed, "pos": self.pos, "qs0": self.qs0})
            j = self.job
            if j:
                p = os.path.join(self.data, "progress", j["file"] + ".json")
                d = self.read(p) or {}
                if d.get("plan") != j["plan"]:
                    d = {"plan": j["plan"], "layers": {}}
                d["layers"][str(j["layer"])] = {"path": j["path"], "slice": j["slice"], "paths": j["paths"],
                                                "done": j["path"] >= j["paths"], "elapsed": round(j["elapsed"])}
                self.store(p, d)

    def saver(self):
        """Writes the progress on the side, so that the SD card never slows down the plot."""
        while True:
            self.dirty.wait(3)
            if self.dirty.is_set() or self.state in ("drawing", "stopping"):
                self.dirty.clear()
                try:
                    self.save()
                except Exception as e:
                    print("Saving failed:", e, flush=True)

    # ---- Connection ----
    def connect(self):
        ports = [self.port] if self.port else sorted(glob.glob("/dev/serial/by-id/*EiBotBoard*")) or \
            sorted(glob.glob("/dev/ttyACM*"))
        ports = [p for p in ports if os.path.exists(p)]
        if not ports:
            self.err = msg("link.none")
            return False
        try:
            b = Board(ports[0])
            v = [int(x) for x in b.version.split(".")]
            if v < [2, 6, 2]:
                b.close()
                self.err = msg("link.old_firmware", version=b.version)
                return False
            self.board = b
            self.power()
            qs = b.pair("QS")
            # Firmware 2.x keeps the value signed: 173 comes back as -83
            alive = int(b.cmd("QL")[-1]) & 0xFF == COOKIE and self.volt > 6
            s = self.read(self.file) or {}
            if alive and (s.get("homed") or self.homed):
                self.qs0 = s.get("qs0", [0, 0])
                self.from_counter(qs)
                self.homed = self.on = True
            else:
                b.cmd("EM,0,0")          # the switch in the browser must match reality
                self.homed = self.on = False
                self.pos = [0, 0]
                self.dirty.set()
            self.down = None
            self.err = None
            self.state = "ready"
            if self.homed:
                self.pen_up()        # after a crash, do not keep resting on the paper
            print("Connected, firmware", b.version, "position known:", self.homed, flush=True)
            return True
        except (LinkError, OSError, ValueError, IndexError) as e:
            self.err = describe(e)
            self.drop_link()
            return False

    def drop_link(self):
        if self.board:
            self.board.close()
        self.board = None
        self.state = "disconnected"

    def from_counter(self, qs):
        a, b = qs[0] + self.qs0[0], qs[1] + self.qs0[1]
        self.pos = [round((a + b) / 2), round((a - b) / 2)]

    def power(self):
        v = self.board.pair("QC")[1]
        self.volt = v / 1023 * 3.3 * 9.2 + 0.3
        if self.volt < 6 and self.homed:
            self.homed = self.on = False
            self.dirty.set()

    # ---- Basic moves ----
    @property
    def shift(self):
        return self.sheets.get(self.sheet, {}).get("shift", [0.0, 0.0])

    def crossed(self):
        return self.sheets.get(self.sheet, {}).get("cross", False)

    def origin(self):
        """The zero point as people see it: the cross, or the paper corner if none has been drawn."""
        return MARK if self.crossed() else (0.0, 0.0)

    def set_sheet(self, shift, cross=None):
        old = self.sheets.pop(self.sheet, {})
        self.sheets[self.sheet] = {"shift": shift, "cross": old.get("cross", False) if cross is None else cross}
        for k in list(self.sheets)[:-50]:
            del self.sheets[k]

    def org(self):
        return [round((self.zero[i] + self.shift[i]) * STEPS) for i in (0, 1)]

    def enable(self):
        if self.volt < 6:
            raise Refused("motor.no_power")
        if not self.on:
            self.board.cmd("SR,0,1")
            self.board.cmd("EM,1,1")
            self.on, self.homed = True, False
            self.pos, self.qs0 = [0, 0], [0, 0]

    def sm(self, ms, dx, dy):
        if self.want_stop:
            raise EStop
        a, b = dx + dy, dx - dy
        ms = max(1, ms, math.ceil(max(abs(a), abs(b)) / 24))
        self.board.cmd(f"SM,{ms},{a},{b}")
        self.pos[0] += dx
        self.pos[1] += dy

    def idle(self):
        while self.board.moving():
            if self.want_stop:
                raise EStop
            time.sleep(0.01)

    def travel(self, x, y, v=None, acc=None):
        """Go to a machine position in steps, pen raised or lowered."""
        v, acc = v or self.tv, acc or self.ta
        if self.homed and not (-0.3 * STEPS <= x <= (self.size[0] + 0.3) * STEPS and
                               -0.3 * STEPS <= y <= (self.size[1] + 0.3) * STEPS):
            raise Refused("motor.out_of_range")
        x0, y0 = self.pos
        d = math.hypot(x - x0, y - y0) / STEPS
        if d == 0:
            return
        vp = min(v, math.sqrt(acc * d))
        ta = vp / acc
        la = vp * ta / 2
        tc = max(0.0, d - 2 * la) / vp
        T = 2 * ta + tc
        marks = [ta * i / n for n in [max(1, math.ceil(ta / 0.025))] for i in range(1, n + 1)]
        marks += [ta + tc * i / n for n in [math.ceil(tc / 0.1)] for i in range(1, n + 1)]
        marks += [ta + tc + ta * i / n for n in [max(1, math.ceil(ta / 0.025))] for i in range(1, n + 1)]
        prev = 0
        for i, t in enumerate(marks):
            if t <= ta:
                s = acc * t * t / 2
            elif t <= ta + tc:
                s = la + vp * (t - ta)
            else:
                s = d - acc * (T - t) ** 2 / 2
            ms = round(t * 1000)
            if ms - prev < 8 and i + 1 < len(marks):
                continue
            f = 1.0 if i + 1 == len(marks) else s / d
            self.sm(max(1, ms - prev), round(x0 + (x - x0) * f) - self.pos[0], round(y0 + (y - y0) * f) - self.pos[1])
            prev = ms

    def servo(self, pct, secs):
        lo, hi, pin = SERVO.get(self.pen.get("servo"), SERVO["standard"])
        p = round(lo + (hi - lo) * min(100, max(0, pct)) / 100)
        ms = max(20, round(secs * 1000))
        span = abs(self.pen["up"] - self.pen["down"]) / 100 * (hi - lo)
        rate = max(1, round(span * 24 / ms))
        self.board.cmd(f"S2,{p},{pin},{rate},{ms}")

    def pen_up(self):
        if self.down is not False:
            # position unknown (start, emergency stop): allow plenty of time
            self.servo(self.pen["up"], self.lift if self.down else max(0.5, self.lift))
            self.down = False

    def pen_down(self):
        if not self.down:
            self.servo(self.pen["down"], self.drop)
            self.down = True

    # ---- Drawing ----
    def target(self):
        return 0.0 if self.want_pause or self.want_cancel else self.feed

    def draw(self, ms, dx, dy):
        """A piece of a line; slows down and speeds up gently on pause or speed changes."""
        if self.k == 1.0 and self.target() == 1.0:
            self.sm(ms, dx, dy)
            return
        n = max(1, math.ceil(ms / 20))
        px = py = 0
        for i in range(1, n + 1):
            t = self.target()
            self.k += min(0.08, max(-0.08, t - self.k))
            if t == 0 and self.k <= SLOWEST:
                self.k = SLOWEST
                self.hold(True)
            self.k = max(self.k, SLOWEST)
            if abs(self.k - 1) < 1e-6:
                self.k = 1.0
            x, y = round(dx * i / n), round(dy * i / n)
            self.sm(max(1, round(ms / n / self.k)), x - px, y - py)
            px, py = x, y

    def hold(self, midline):
        """Paused: pen up, manual control allowed, then continue exactly here."""
        o = self.org()
        spot = [self.pos[0] - o[0], self.pos[1] - o[1]]
        self.pen_up()
        self.idle()
        self.state = "paused"
        self.dirty.set()
        t0 = time.monotonic()
        while not self.want_cancel:
            if not self.want_pause:
                if self.homed:
                    break
                self.want_pause = True
                self.err = msg("motor.home_before_resume")
            self.serve(0.1)
            if self.board.pair("QB")[0]:
                self.want_pause = False
        self.job["started"] += time.monotonic() - t0
        if self.want_cancel:
            raise Cancel
        self.err = None
        self.state = "drawing"
        if midline:
            o = self.org()
            self.travel(spot[0] + o[0], spot[1] + o[1])
            self.pen_down()
            self.k = SLOWEST

    def check(self, bbox):
        o = self.org()
        for i, key in ((0, "motor.too_wide"), (1, "motor.too_deep")):
            lo, hi = bbox[i] + o[i] / STEPS, bbox[i + 2] + o[i] / STEPS
            if lo < -0.3 or hi > self.size[i] + 0.3:
                over = max(-lo, hi - self.size[i])
                raise Refused(key, mm=round(over, 1))

    def plot(self, c):
        d = c["dir"]
        meta = self.read(os.path.join(d, "meta.json"))
        s = meta["settings"]
        info = {l["id"]: l for l in meta["layers"]}
        layers = [l for l in c["layers"] if info[l]["paths"]]
        if not layers:
            raise Refused("motor.empty_layer")
        for l in layers:
            self.check(info[l]["bbox"])
        self.lift, self.drop = s["liftMs"] / 1000, s["dropMs"] / 1000
        self.tv, self.ta = s["travelSpeed"], s["travelAccel"]
        self.want_pause = self.want_cancel = False
        self.k, checked = 1.0, 0.0
        for l in layers:
            st = np.load(os.path.join(d, f"l{l}_start.npy"), mmap_mode="r")
            off = np.load(os.path.join(d, f"l{l}_off.npy"), mmap_mode="r")
            sl = np.load(os.path.join(d, f"l{l}_slices.npy"), mmap_mode="r")
            # Several passes: the whole layer, then again from the start. "path" counts on through all rounds.
            passes = min(10, max(1, int((c.get("passes") or {}).get(str(l), 1))))
            n, total = len(st), len(st) * passes
            p0 = min(max(0, int(c.get("path", 0))), total - 1) if l == layers[0] else 0
            k0 = max(0, int(c.get("slice", 0)) - 3) if l == layers[0] else 0
            old = float(c.get("elapsed", 0)) if l == layers[0] else 0
            self.job = j = {"file": c["file"], "name": c.get("name", ""), "plan": os.path.basename(d), "layer": l,
                            "layerName": (c.get("labels") or {}).get(str(l)) or c.get("label") or info[l]["name"],
                            "path": p0, "slice": k0, "paths": total,
                            "elapsed": old, "started": time.monotonic() - old, "layers": layers, "passes": passes}
            self.state, self.starting = "drawing", False
            self.pen_up()
            for p in range(p0, total):
                if self.board.pair("QB")[0]:
                    self.want_pause = True
                if time.monotonic() - checked > 2:
                    checked = time.monotonic()
                    self.power()
                    if not self.homed:
                        raise LinkError("motor.power_lost")
                if self.want_pause or self.want_cancel:
                    self.hold(False)
                o = self.org()
                q = p % n
                line = sl[int(off[q]):int(off[q + 1])]
                x, y = int(st[q, 0]) + o[0], int(st[q, 1]) + o[1]
                if k0:
                    k0 = min(k0, max(0, len(line) - 1))
                    x += int(line[:k0, 1].sum(dtype=np.int64))
                    y += int(line[:k0, 2].sum(dtype=np.int64))
                    self.k = SLOWEST
                else:
                    self.k = self.feed
                self.travel(x, y)
                self.pen_down()
                for c0 in range(k0, len(line), 512):
                    for i, (ms, dx, dy) in enumerate(line[c0:c0 + 512].tolist()):
                        j["slice"] = c0 + i
                        self.draw(ms, dx, dy)
                    j["elapsed"] = time.monotonic() - j["started"]
                k0 = 0
                self.pen_up()
                j["path"], j["slice"] = p + 1, 0
                j["elapsed"] = time.monotonic() - j["started"]
            self.idle()
            self.save()
        name = self.job["layerName"]
        self.finish(msg("motor.done", layer=name))
        if c.get("off"):
            self.do({"cmd": "motorsOff"})
            self.msg = msg("motor.done_off", layer=name)

    def finish(self, message):
        self.save()
        self.job = None
        self.state = "moving"
        self.travel(0, 0)
        self.idle()
        self.msg = message

    def halt(self):
        """Emergency stop: halt at once and take the position from the step counter."""
        self.board.cmd("ES")
        time.sleep(0.05)
        self.from_counter(self.board.pair("QS"))
        self.want_stop = self.want_pause = self.want_cancel = False
        self.down = None
        self.pen_up()
        self.msg = msg("motor.stopped_resumable" if self.job else "motor.stopped")

    # ---- Commands ----
    def need_home(self):
        if not self.homed:
            raise Refused("motor.home_first")

    def do(self, c):
        """One command from the browser; always runs in the motor thread."""
        n = c["cmd"]
        if c.get("file") and not self.job and self.sheet != str(c["file"]):
            self.sheet, self.at_zero = str(c["file"]), False
        paused = self.state == "paused"
        if n == "home":
            self.idle()
            self.enable()
            self.board.cmd("EM,1,1")
            self.board.cmd(f"SL,{COOKIE}")
            self.pos, self.qs0, self.homed, self.at_zero = [0, 0], [0, 0], True, False
            self.msg = msg("motor.homed")
        elif n == "motorsOff":
            if self.down:
                self.pen_up()
            self.idle()
            self.board.cmd("EM,0,0")
            self.board.cmd("SR,60000")
            self.on = self.homed = False
            self.msg = msg("motor.off")
        elif n == "motorsOn":
            self.enable()
            self.msg = msg("motor.on")
        elif n == "jog":
            self.enable()
            dx, dy = (max(-50.0, min(50.0, float(c.get(a, 0)))) for a in ("dx", "dy"))
            x, y = self.pos[0] + round(dx * STEPS), self.pos[1] + round(dy * STEPS)
            if self.homed:
                x = min(max(x, 0), round(self.size[0] * STEPS))
                y = min(max(y, 0), round(self.size[1] * STEPS))
            self.travel(x, y, 40, 200)
        elif n == "pen":
            self.enable()
            self.pen_down() if c["down"] else self.pen_up()
        elif n == "setPen":
            old = dict(self.pen)
            self.pen = {"id": str(c.get("id", "")), "up": float(c["up"]), "down": float(c["down"]),
                        "servo": c.get("servo", "standard")}
            if old["id"] != self.pen["id"]:
                self.at_zero = False
            if c.get("feed"):
                self.set_feed(c["feed"])
            if c.get("show") and self.on:      # show the height while it is being adjusted
                self.down = c["show"] == "down"
                self.servo(self.pen[c["show"]], 0.15)
            elif self.on and self.down and old["down"] != self.pen["down"]:
                self.servo(self.pen["down"], 0.15)
        elif n == "goto":
            self.need_home()
            self.pen_up()
            o = self.org()
            t = {"home": (0, 0), "corner": o, "zero": [o[i] + round(self.origin()[i] * STEPS) for i in (0, 1)]}[c["to"]]
            self.travel(*t)
            self.at_zero = c["to"] == "zero"
        elif n == "mark":
            self.need_home()
            self.set_sheet([0.0, 0.0], False)
            o = self.org()
            mx, my = (o[i] + round(MARK[i] * STEPS) for i in (0, 1))
            for dx, dy in ((1, 0), (0, 1)):
                self.pen_up()
                self.travel(mx - 160 * dx, my - 160 * dy)
                self.pen_down()
                self.travel(mx + 160 * dx, my + 160 * dy, 20, 200)
            self.pen_up()
            self.travel(mx, my)
            self.set_sheet([0.0, 0.0], True)
            self.at_zero = True
        elif n == "setZero":
            self.need_home()
            here = [p / STEPS for p in self.pos]
            if c.get("scope") == "paper":
                self.zero = [round(v, 4) for v in here]
                self.set_sheet([0.0, 0.0], False)
                self.msg = msg("motor.zero_paper")
            else:
                if not self.at_zero:
                    raise Refused("motor.not_at_zero")
                shift = [round(here[i] - self.origin()[i] - self.zero[i], 4) for i in (0, 1)]
                if max(map(abs, shift)) > REACH:
                    raise Refused("motor.zero_far", x=round(shift[0], 1), y=round(shift[1], 1))
                self.set_sheet(shift)
                self.msg = msg("motor.zero_set")
        elif n == "resetZero":
            if c.get("scope") == "paper":
                self.zero = [0.0, 0.0]
                self.set_sheet([0.0, 0.0], False)
            else:
                self.set_sheet([0.0, 0.0])
            self.msg = msg("motor.zero_reset")
        elif n == "frame":
            self.need_home()
            self.check(c["bbox"])
            self.pen_up()
            o = self.org()
            x0, y0, x1, y1 = (round(v * STEPS) + o[i % 2] for i, v in enumerate(c["bbox"]))
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)):
                self.travel(x, y, 100, 300)
        elif n == "start":
            if paused:
                raise Refused("motor.still_paused")
            self.need_home()
            self.at_zero = False
            self.plot(c)
        else:
            raise Refused("error.unknown_command")
        self.dirty.set()

    def set_feed(self, f):
        self.feed = min(1.0, max(0.2, float(f)))

    def serve(self, wait):
        """Run one waiting command."""
        try:
            c, done = self.q.get(timeout=wait)
        except queue.Empty:
            if self.want_stop:
                raise EStop
            return False
        self.last = time.monotonic()
        before, self.err = self.state, None
        if c["cmd"] != "start" and before == "ready":
            self.state = "moving"
        try:
            self.do(c)
            done.append(None)
        except Refused as e:
            self.err = e.message
            done.append(e.message)
            if c["cmd"] == "start" and before == "ready" and self.job:
                self.pen_up()
                self.save()
                self.job = None
        finally:
            self.last = time.monotonic()
            if c["cmd"] == "start":
                self.starting = False
            if not done:
                done.append(msg("motor.aborted"))
            if self.board and self.state in ("moving", "drawing") and before in ("ready", "paused"):
                self.state = before
        return True

    def loop(self):
        gc.collect()
        gc.freeze()
        gc.disable()                 # no forced breaks for garbage collection
        polled = 0.0
        while True:
            if not self.board:
                self.reject()
                if not self.connect():
                    time.sleep(2)
                    continue
            try:
                self.serve(0.2)
                now = time.monotonic()
                if now - polled > 2:
                    polled = now
                    self.power()
                    self.board.pair("QB")          # discard an old button press
                    gc.collect()
                    if self.on and now - self.last > self.idle_off:
                        self.do({"cmd": "motorsOff"})
                        self.msg = msg("motor.idle_off")
            except Cancel:
                self.want_cancel = self.want_pause = False
                try:
                    self.pen_up()
                    self.finish(msg("motor.cancelled"))
                    self.state = "ready"
                except (LinkError, Refused) as e:
                    self.fail(e)
                except EStop:
                    self.stopped()
            except EStop:
                self.stopped()
            except LinkError as e:
                self.fail(e)
            except Exception as e:           # never crash, keep the progress
                print("Unexpected error:", repr(e), flush=True)
                self.fail(e)

    def stopped(self):
        try:
            self.halt()
            self.save()
            self.job, self.state = None, "ready"
        except (LinkError, EStop) as e:
            self.fail(e)

    def fail(self, e):
        had_job = self.job is not None
        try:
            self.save()
        except Exception:
            pass
        self.job = None
        self.want_stop = self.want_pause = self.want_cancel = False
        self.drop_link()
        self.err = msg("motor.progress_saved", reason=describe(e)) if had_job else describe(e)
        print("Connection closed:", text(self.err), repr(e), repr(e.__cause__), flush=True)
        time.sleep(1)

    def reject(self):
        while True:
            try:
                c, done = self.q.get_nowait()
            except queue.Empty:
                return
            if c["cmd"] == "start":
                self.starting = False
            done.append(msg("link.not_connected"))

    # ---- Interface ----
    def status(self):
        j = self.job
        return {"state": self.state, "connected": self.board is not None and self.state != "disconnected",
                "firmware": self.board.version if self.board else "", "volt": round(self.volt, 1),
                "homed": self.homed, "motors": self.on, "down": bool(self.down), "feed": self.feed,
                "pos": [round(p / STEPS, 3) for p in self.pos], "zero": self.zero, "shift": self.shift, "mark": MARK,
                "sheet": self.sheet, "sheets": self.sheets, "cross": self.crossed(), "origin": self.origin(), "atZero": self.at_zero,
                "pen": self.pen, "msg": self.msg, "err": self.err,
                "job": {k: v for k, v in j.items() if k != "started"} if j else None}

    def handle(self, c):
        n = c.get("cmd")
        if n == "status":
            return {"ok": True, **self.status()}
        if n == "reload":
            if self.job:
                return {"ok": False, "error": msg("motor.locked")}
            self.configure()
            return {"ok": True}
        if n == "feed":
            self.set_feed(c["value"])
            return {"ok": True}
        if n == "newSheet":             # a new sheet of paper has no cross and no correction
            if self.job and self.job["file"] == c["file"]:
                return {"ok": False, "error": msg("motor.locked")}
            self.sheets.pop(str(c["file"]), None)
            self.at_zero = False
            self.dirty.set()
            return {"ok": True}
        if n == "stop":
            self.want_stop = True
            return {"ok": True}
        if n in ("pause", "resume", "cancel"):
            if not self.job:
                return {"ok": False, "error": msg("motor.no_job")}
            if n == "pause":
                self.want_pause = True
                if self.state == "drawing":
                    self.state = "stopping"
            elif n == "resume":
                self.want_pause = False
                if self.state == "stopping":
                    self.state = "drawing"
            else:
                self.want_cancel = True
            return {"ok": True}
        if n == "motorsOff" and c.get("force") and self.job:
            self.want_stop = True        # first stop safely and save the progress
            end = time.monotonic() + 6
            while self.job and time.monotonic() < end:
                time.sleep(0.01)
            if self.job:
                return {"ok": False, "error": msg("motor.cannot_stop")}
        if self.starting or self.state in ("drawing", "stopping"):
            if n == "setPen" and str(c.get("id", "")) == self.pen.get("id"):
                # same pen: new heights apply from the next pen move
                self.pen = {**self.pen, "up": float(c["up"]), "down": float(c["down"])}
                self.dirty.set()
                return {"ok": True}
            return {"ok": False, "error": msg("motor.locked")}
        if self.q.qsize() > 3:
            return {"ok": False, "error": msg("motor.busy")}
        if n == "start":                 # a second click must not draw everything twice
            with self.start_lock:
                if self.starting:
                    return {"ok": False, "error": msg("motor.locked")}
                self.starting = True
        done, before = [], self.job
        self.q.put((c, done))
        # The answer to "start" comes as soon as the plot is running or has been refused
        end = time.monotonic() + (START_TIME if n == "start" else 1.5)
        while not done and time.monotonic() < end and not (n == "start" and self.job is not before):
            time.sleep(0.01)
        return {"ok": not (done and done[0]), "error": done[0] if done else None}

    def client(self, s):
        with s:
            s.settimeout(10)
            try:
                f = s.makefile("rwb")
                line = f.readline(65536)
                try:
                    r = self.handle(json.loads(line))
                except (KeyError, ValueError, TypeError, AttributeError) as e:
                    r = {"ok": False, "error": msg("error.bad_request", detail=str(e))}
                f.write(json.dumps(r).encode() + b"\n")
                f.flush()
            except OSError:
                pass

    def listen(self, path):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(path)
        os.chmod(path, 0o600)
        srv.listen(16)
        while True:
            s, _ = srv.accept()
            threading.Thread(target=self.client, args=(s,), daemon=True).start()


if __name__ == "__main__":
    sys.setswitchinterval(0.001)
    data = os.path.abspath(sys.argv[1])
    m = Motor(data, os.environ.get("ZEICHENKNECHT_PORT"))
    threading.Thread(target=m.listen, args=(os.path.join(data, "motor.sock"),), daemon=True).start()
    threading.Thread(target=m.saver, daemon=True).start()
    m.loop()
