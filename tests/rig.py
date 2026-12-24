"""Helpers for the tests: a motor process with a simulated plotter, and geometry to compare drawings."""
import atexit
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "zeichenknecht")
EXAMPLES = os.path.join(ROOT, "examples")
sys.path.insert(0, SRC)

passed = 0
running = []          # everything that has to be stopped at the end


@atexit.register
def stop_all():
    for p in reversed(running):      # motor before plotter
        if p.poll() is None:
            p.kill()
            p.wait()


def folder():
    d = tempfile.mkdtemp(prefix="zk-")
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def start(*args, output=subprocess.PIPE, **env):
    p = subprocess.Popen([sys.executable, *args], env={**os.environ, **env}, stdout=output)
    running.append(p)
    return p


def check(name, good, info=""):
    global passed
    print("ok    " if good else "FAILED", name, info, flush=True)
    if not good:
        sys.exit(1)
    passed += 1


def finish():
    print(f"{passed} checks passed", flush=True)


class Rig:
    """Motor process plus simulated plotter. speed = how many times faster than real time."""

    def __init__(self, data, speed=1, model="a3"):
        os.makedirs(data, exist_ok=True)
        if not os.path.exists(data + "/config.json"):
            with open(data + "/config.json", "w") as f:
                json.dump({"model": model}, f)
        self.data, self.link, self.log, self.speed = data, data + "/ebb", data + "/ebb.json", speed
        self.start_plotter()
        self.start_motor()

    def start_plotter(self):
        self.plotter = start(HERE + "/fake_ebb.py", self.link, self.log, str(self.speed))
        self.plotter.stdout.readline()

    def start_motor(self, program=SRC + "/motor.py"):
        with open(self.data + "/motor.log", "ab") as log:
            self.motor = start("-u", program, self.data, output=log, ZEICHENKNECHT_PORT=self.link)
        self.wait(lambda s: s["connected"], 15)

    def kill(self, p):
        """Crash of the motor process, or the cable of the plotter is pulled out."""
        if p is self.plotter and os.path.lexists(self.link):
            os.unlink(self.link)    # first: the name could at once belong to the plotter of another test
        p.kill()
        p.wait()

    def cmd(self, cmd, **k):
        for _ in range(60):
            try:
                s = socket.socket(socket.AF_UNIX)
                s.connect(self.data + "/motor.sock")
                break
            except OSError:
                time.sleep(0.1)
        with s:
            f = s.makefile("rwb")
            f.write(json.dumps({"cmd": cmd, **k}).encode() + b"\n")
            f.flush()
            return json.loads(f.readline())

    def status(self):
        return self.cmd("status")

    def wait(self, condition, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            s = self.status()
            if condition(s):
                return s
            time.sleep(0.02)
        raise AssertionError("Timeout: " + json.dumps(s))

    def plot(self, seconds=60, **k):
        """Plot from beginning to end. The answer to "start" comes when the plot has begun."""
        r = self.cmd("start", **k)
        assert r["ok"], r
        s = self.idle(seconds)
        if key(s["msg"]) not in ("motor.done", "motor.done_off"):
            with open(self.data + "/motor.log") as f:
                raise AssertionError(f"The plot did not finish: {s}\n{f.read()}")
        return s

    def idle(self, seconds=60):
        """Wait until the plot has ended."""
        return self.wait(lambda s: s["state"] == "ready" and not s["job"], seconds)

    def ebb(self):
        """What the simulated board has recorded so far."""
        try:
            os.unlink(self.log)
        except FileNotFoundError:
            pass
        self.plotter.send_signal(signal.SIGUSR1)
        while not os.path.exists(self.log):
            time.sleep(0.02)
        with open(self.log) as f:
            return json.load(f)

    def progress(self, layer):
        with open(self.data + "/progress/a.json") as f:
            return json.load(f)["layers"].get(str(layer))

    def resume(self, layer, **k):
        p = self.progress(layer)
        return self.cmd("start", layers=[layer], path=p["path"], slice=p["slice"], elapsed=p["elapsed"], **k)


def key(message):
    return (message or {}).get("key")


def write_svg(path, body, width=180, height=140):
    with open(path, "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
                f'width="{width}mm" height="{height}mm" viewBox="0 0 {width} {height}">{body}</svg>')


def make_plan(svg, out, settings, cache):
    """Run the planner like the web server does."""
    os.makedirs(out, exist_ok=True)
    with open(out + ".settings.json", "w") as f:
        json.dump(settings, f)
    subprocess.run([sys.executable, SRC + "/planner.py", svg, out + ".settings.json", out, cache],
                   check=True, stdout=subprocess.DEVNULL)
    with open(out + "/meta.json") as f:
        return json.load(f)


def dense(segments, step=0.02):
    """Points along line segments, close enough together to compare drawings."""
    out = []
    for a, b in segments:
        a, b = np.asarray(a), np.asarray(b)
        n = max(2, int(np.hypot(*(b - a)) / step))
        out.append(a + (b - a) * np.linspace(0, 1, n)[:, None])
    return np.concatenate(out)


def drawn(trace, begin=0):
    """Everything drawn with the pen down since entry number "begin", in mm."""
    t = np.array(trace)
    return dense([(t[i - 1, 1:], t[i, 1:]) for i in range(max(1, begin), len(t)) if t[i, 0]])


def planned(plan, *layers):
    """All lines of these layers as the plan has them, in mm."""
    out = []
    for l in layers:
        begin, off, slices = (np.load(f"{plan}/l{l}_{x}.npy") for x in ("start", "off", "slices"))
        for i in range(len(begin)):
            steps = np.cumsum(slices[off[i]:off[i + 1], 1:].astype(int), 0)
            q = np.vstack((begin[i], begin[i] + steps)) / 80
            out += list(zip(q[:-1], q[1:]))
    return dense(out)


def difference(a, b):
    """Largest distance between two drawings in mm: (missing, too much)."""
    return cKDTree(b).query(a)[0].max(), cKDTree(a).query(b)[0].max()
