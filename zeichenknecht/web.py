"""Web server: files, settings, preview. Never talks to the plotter itself."""
import functools
import glob
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np

import config
import planner
from messages import Fault, msg

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/zeichenknecht-data"))
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 80
SAXI_PORT = int(os.environ.get("ZEICHENKNECHT_SAXI_PORT", 8080))
FALLBACK_PORT = 8080       # used when port 80 is not allowed
SYSTEMCTL = os.environ.get("ZEICHENKNECHT_SYSTEMCTL", "sudo -n systemctl").split()
UNITS = os.environ.get("ZEICHENKNECHT_UNITS", "/etc/systemd/system")
DRYRUN = bool(os.environ.get("ZEICHENKNECHT_DRYRUN"))
# Names this page may be opened with. Protects against foreign websites that point their name to the Pi.
HOSTS = re.compile(r"[\d.]+|\[[0-9a-f:.]+\]|[\w-]+(\.(local|lan|home|internal|localdomain|home\.arpa|fritz\.box))?")
EXTRA_HOSTS = os.environ.get("ZEICHENKNECHT_HOSTS", "").lower().split()
FILES = os.path.join(DATA, "files")
MAX_UPLOAD = 300 * 1024 * 1024
VERSION = "1.0.0"
PLAN_VERSION = "1"        # raise it when the planner changes, old plans are then computed again
LIMITS = {"margin": (0, 200), "scale": (1, 2000), "dx": (-500, 500), "dy": (-500, 500), "rotate": (-360, 360),
          "join": (0, 5), "minLen": (0, 50), "speed": (2, 150), "accel": (20, 1500), "travelSpeed": (10, 200),
          "travelAccel": (50, 2000), "liftMs": (30, 2000), "dropMs": (30, 2000)}
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8"}


class Bad(Fault):
    def __init__(self, key, code=400, **args):
        super().__init__(key, **args)
        self.code = code


class Relay(Bad):
    """Pass on a message from the motor process."""

    def __init__(self, message):
        super().__init__(message["key"], 409, **message.get("args", {}))


def read(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def store(p, d):
    t = f"{p}.{threading.get_ident()}.tmp"
    with open(t, "w") as f:
        json.dump(d, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, p)


def folder(fid):
    if not re.fullmatch(r"[0-9a-f]{12}", fid or ""):
        raise Bad("file.gone", 404)
    d = os.path.join(FILES, fid)
    if not os.path.isdir(d):
        raise Bad("file.gone", 404)
    return d


def motor(cmd, **k):
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(os.path.join(DATA, "motor.sock"))
            f = s.makefile("rwb")
            f.write(json.dumps({"cmd": cmd, **k}).encode() + b"\n")
            f.flush()
            return json.loads(f.readline())
    except (OSError, ValueError):
        return {"ok": False, "error": msg("motor.restarting"), "state": "disconnected",
                "connected": False, "job": None}


def defaults():
    """Settings of a new drawing."""
    return {**planner.DEFAULTS, "paper": list(config.model(config.load(DATA))["paper"])}


def clean(s):
    """Check settings, only known values within sensible limits."""
    out = defaults()
    for k, v in (s or {}).items():
        if k in LIMITS:
            v = float(v)
            lo, hi = LIMITS[k]
            if not lo <= v <= hi:
                raise Bad("settings.range", low=lo, high=hi)
            out[k] = v
        elif k in ("fit", "center", "clip", "sort"):
            out[k] = bool(v)
        elif k == "layerMode" and v in ("auto", "color", "group", "one"):
            out[k] = v
        elif k == "orient" and v in ("auto", "portrait", "landscape"):
            out[k] = v
        elif k == "paper":
            w, h = (float(x) for x in v)
            if not (20 <= w <= 1000 and 20 <= h <= 1000):
                raise Bad("settings.paper_range")
            out[k] = sorted([w, h])
        elif k == "areas" and v:
            if len(v) > 60:
                raise Bad("settings.too_many_areas")
            out[k] = [{"to": str(a["to"])[:40],
                       "poly": [[round(float(x), 2), round(float(y), 2)] for x, y in a["poly"][:200]]} for a in v]
            if any(len(a["poly"]) < 3 for a in out[k]):
                raise Bad("settings.area_too_small")
    return out


def machine():
    return config.model(config.load(DATA))["size"]


def for_machine(settings):
    """The same drawing needs a different plan on a different AxiDraw."""
    return {**settings, "machine": machine()}


def plan_id(settings):
    text = PLAN_VERSION + json.dumps(for_machine(settings), sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:12]


class Planner(threading.Thread):
    """Computes one plan at a time, the latest request wins."""

    def __init__(self):
        super().__init__(daemon=True)
        self.cv = threading.Condition()
        self.todo, self.now, self.proc = [], None, None
        self.info, self.errors = {}, {}

    def ask(self, fid, pid):
        with self.cv:
            self.errors.pop((fid, pid), None)
            if self.now == (fid, pid):
                self.todo = [t for t in self.todo if t[0] != fid]
                return
            self.todo = [t for t in self.todo if t[0] != fid] + [(fid, pid)]
            if self.now and self.now[0] == fid and self.proc:
                self.proc.terminate()
            self.cv.notify()

    def state(self, fid, pid):
        with self.cv:
            if (fid, pid) in self.errors:
                return {"state": "error", "error": self.errors[(fid, pid)]}
            if self.now == (fid, pid):
                return {"state": "computing", **self.info}
            if (fid, pid) in self.todo:
                return {"state": "waiting", "stage": "stage.waiting", "pct": 0}
        return None

    def run(self):
        while True:
            with self.cv:
                while not self.todo:
                    self.cv.wait()
                self.now = fid, pid = self.todo.pop(0)
                self.info = {"stage": "stage.start", "pct": 0}
            try:
                err = self.work(fid, pid)
            except Exception as e:
                err = msg("plan.failed", detail=str(e))
            with self.cv:
                self.now = self.proc = None
                if err and not any(t[0] == fid for t in self.todo):
                    self.errors[(fid, pid)] = err

    def work(self, fid, pid):
        d = os.path.join(FILES, fid)
        out = os.path.join(d, "plans", pid)
        if os.path.exists(os.path.join(out, "meta.json")):
            return None
        prune(fid, pid)
        os.makedirs(out, exist_ok=True)
        store(os.path.join(out, "settings.json"), for_machine(read(os.path.join(d, "settings.json"))))
        p = subprocess.Popen(["nice", "-n", "15", sys.executable, os.path.join(HERE, "planner.py"),
                              os.path.join(d, "original.svg"), os.path.join(out, "settings.json"), out,
                              os.path.join(d, "cache.npz")], stdout=subprocess.PIPE, text=True)
        with self.cv:
            self.proc = p
            if any(t[0] == fid for t in self.todo):
                p.terminate()
        err = None
        for line in p.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if "error" in m:
                err = m["error"]
            else:
                with self.cv:
                    self.info = m
        code = p.wait()
        if code == 0:
            return None
        shutil.rmtree(out, ignore_errors=True)
        return err or (msg("plan.out_of_memory") if code in (-9, 137) else msg("plan.failed", detail=f"code {code}"))


def prune(fid, keep):
    """Remove old plans, except running ones and those with unfinished progress."""
    base = os.path.join(FILES, fid, "plans")
    hold = {keep, (read(os.path.join(DATA, "progress", fid + ".json"), {}) or {}).get("plan")}
    job = motor("status").get("job")
    if job and job["file"] == fid:
        hold.add(job["plan"])
    try:
        old = sorted((e for e in os.scandir(base) if e.name not in hold), key=lambda e: -e.stat().st_mtime)
    except FileNotFoundError:
        return
    for e in old[4:]:
        shutil.rmtree(e.path, ignore_errors=True)


@functools.lru_cache(maxsize=4)
def line_shares(plan, layer, line):
    """How much of a line is drawn after each of its commands: share of the time and share of the length."""
    off = np.load(os.path.join(plan, f"l{layer}_off.npy"), mmap_mode="r")
    sl = np.load(os.path.join(plan, f"l{layer}_slices.npy"), mmap_mode="r")[int(off[line]):int(off[line + 1])]
    both = np.stack((sl[:, 0].astype(float), np.hypot(sl[:, 1].astype(float), sl[:, 2])))
    both = np.cumsum(both, axis=1)
    return (both / np.maximum(both[:, -1:], 1e-9)).astype(np.float32)


def with_part(fid, plan, layer, p):
    """Add how far the current line is drawn. A drawing can be one single line that takes an hour."""
    part = way = 0.0
    try:
        if p["slice"] > 0 and p["path"] < p["paths"]:
            d = os.path.join(FILES, fid, "plans", plan)
            lines = next(l["paths"] for l in read(os.path.join(d, "meta.json"))["layers"] if l["id"] == int(layer))
            shares = line_shares(d, int(layer), p["path"] % lines)
            part, way = (float(x) for x in shares[:, min(p["slice"], shares.shape[1]) - 1])
    except Exception as e:                      # only for the display, must never disturb a plot
        print("Progress within the line:", repr(e), file=sys.stderr)
    return {**p, "part": round(part, 5), "way": round(way, 6)}


def detail(fid):
    d = folder(fid)
    s = read(os.path.join(d, "settings.json"), defaults())
    pid = plan_id(s)
    meta = read(os.path.join(d, "plans", pid, "meta.json"))
    st = {"state": "done"} if meta else PLAN.state(fid, pid)
    if st is None:
        PLAN.ask(fid, pid)
        st = {"state": "waiting", "stage": "stage.waiting", "pct": 0}
    pr = read(os.path.join(DATA, "progress", fid + ".json"), {})
    return {"id": fid, **read(os.path.join(d, "info.json"), {}), "settings": s, "plan": pid, "planner": st,
            "meta": meta, "ui": read(os.path.join(d, "ui.json"), {}),
            "progress": {l: with_part(fid, pid, l, p) for l, p in pr["layers"].items()} if pr.get("plan") == pid else {}}


def listing():
    out = []
    for e in os.scandir(FILES):
        i = read(os.path.join(e.path, "info.json"))
        if i:
            out.append({"id": e.name, **i})
            pid = plan_id(read(os.path.join(e.path, "settings.json"), defaults()))
            pictures = glob.glob(os.path.join(e.path, "plans", "*", "thumb.png"))
            for p in sorted(pictures, key=lambda p: (pid not in p, p))[:1]:      # an older picture is better than none
                out[-1]["thumb"] = os.path.basename(os.path.dirname(p))
    return sorted(out, key=lambda x: -x["added"])


def pens():
    p = read(os.path.join(DATA, "pens.json"))
    if p:
        return p
    cols = ["#1d3fbb", "#c8321f", "#1f8a4c", "#111111"]
    # without a name the browser shows "Pen 1", "Pen 2" ... in the chosen language
    return {"pens": [{"id": c, "name": "", "color": cols[i], "up": 60, "down": 30, "feed": 1.0}
                     for i, c in enumerate("ABCD")]}


def set_pens(b):
    ps = []
    for p in b["pens"][:30]:
        up, down = float(p["up"]), float(p["down"])
        if not (0 <= up <= 100 and 0 <= down <= 100):
            raise Bad("settings.range", low=0, high=100)
        ps.append({"id": str(p["id"])[:20], "name": str(p["name"])[:40], "color": str(p["color"])[:7],
                   "up": up, "down": down, "feed": min(1, max(.2, float(p.get("feed", 1))))})
    if not ps:
        raise Bad("pens.last")
    d = {"pens": ps}
    store(os.path.join(DATA, "pens.json"), d)
    return d


def pen_cmd(pid, **k):
    d = pens()
    p = next((p for p in d["pens"] if p["id"] == pid), d["pens"][0])
    return motor("setPen", id=p["id"], up=p["up"], down=p["down"], servo=config.load(DATA)["penLift"], **k), p


def start(b):
    fid = b["file"]
    d = folder(fid)
    pid = b["plan"]
    if not re.fullmatch(r"[0-9a-f]{12}", pid) or not os.path.exists(os.path.join(d, "plans", pid, "meta.json")):
        raise Bad("plan.not_ready", 409)
    if not config.load(DATA)["model"]:
        raise Bad("settings.choose_model", 409)
    if (read(os.path.join(d, "plans", pid, "meta.json")) or {}).get("machine") != machine():
        raise Bad("plan.other_machine", 409)
    r, p = pen_cmd(b.get("pen"))
    if not r["ok"]:
        raise Relay(r["error"])
    motor("feed", value=p["feed"])
    k = {"path": int(b.get("path", 0))}
    if b.get("resume"):
        pr = read(os.path.join(DATA, "progress", fid + ".json"), {})
        l = pr.get("layers", {}).get(str(b["layers"][0])) if pr.get("plan") == pid else None
        if l and not l["done"]:
            k = {"path": l["path"], "slice": l["slice"], "elapsed": l["elapsed"]}
    return motor("start", dir=os.path.join(d, "plans", pid), file=fid,
                 name=read(os.path.join(d, "info.json"), {}).get("name", ""),
                 layers=[int(x) for x in b["layers"]], label=str(b.get("label", ""))[:80],
                 labels={str(i): str(v)[:80] for i, v in (b.get("labels") or {}).items()},
                 passes={str(int(i)): min(10, max(1, int(v))) for i, v in (b.get("passes") or {}).items()},
                 off=bool(b.get("off")), **k)


SAXI = {"t": 0.0, "v": "off"}


def unit(*a):
    run = SYSTEMCTL[-1:] if a[0] == "is-active" else SYSTEMCTL      # asking needs no special rights
    return subprocess.run([*run, *a], capture_output=True, text=True, timeout=25)


def saxi_installed():
    return os.path.exists(os.path.join(UNITS, "zeichenknecht-saxi.service"))


def saxi_state():
    """off, starting or on. Only asked when our own motor process does not answer."""
    if not saxi_installed():
        return "off"
    if time.monotonic() - SAXI["t"] > 1.5:
        v = "off"
        try:
            if unit("is-active", "zeichenknecht-saxi").stdout.strip() in ("active", "activating"):
                v = "starting"
                with socket.create_connection(("localhost", SAXI_PORT), 1):
                    v = "on"
        except (OSError, subprocess.SubprocessError):
            pass
        SAXI.update(t=time.monotonic(), v=v)
    return SAXI["v"]


def saxi(b):
    """Hand the plotter over to saxi or take it back. Only one of them has access at a time."""
    if not saxi_installed():
        raise Bad("saxi.missing", 404)
    SAXI["t"] = 0.0
    if b["action"] == "on":
        if PORT == SAXI_PORT:
            raise Bad("saxi.port", 409, port=SAXI_PORT)
        st = motor("status")
        if st.get("job"):
            raise Bad("error.plot_running", 409)
        if st.get("connected") and st.get("motors"):
            m = motor("motorsOff")
            if not m["ok"]:
                raise Relay(m["error"])
        r = unit("start", "zeichenknecht-saxi")
    elif b["action"] == "off":
        if not b.get("force"):
            try:
                with urllib.request.urlopen(f"http://localhost:{SAXI_PORT}/plot/status", timeout=3) as h:
                    if json.load(h).get("plotting"):
                        raise Bad("saxi.plotting", 409)
            except (OSError, ValueError):
                pass
        unit("stop", "zeichenknecht-saxi")
        r = unit("start", "zeichenknecht-motor")
    else:
        raise Bad("error.unknown_command")
    if r.returncode:
        raise Bad("saxi.failed", 500, detail=r.stderr.strip()[:200])
    return {"ok": True}


SYS = {"t": 0, "v": {}}


def system():
    if time.monotonic() - SYS["t"] > 5:
        SYS["t"] = time.monotonic()
        v = {"free": shutil.disk_usage(DATA).free}
        try:
            v["temp"] = int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000
            v["lowVolt"] = bool(int(subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True,
                                                   timeout=2).stdout.strip().split("=")[1], 16) & 1)
        except Exception:
            pass
        SYS["v"] = v
    return SYS["v"]


def power(b):
    act = b["action"]
    if act not in ("poweroff", "reboot"):
        raise Bad("error.unknown_command")
    st = motor("status")
    if st.get("job"):
        if not b.get("force"):
            raise Bad("error.plot_running", 409)
        motor("stop")
        for _ in range(50):
            if not motor("status").get("job"):
                break
            time.sleep(0.1)
    if st.get("connected") and st.get("motors"):
        motor("motorsOff")
    store(os.path.join(DATA, "shutdown.json"), {"at": time.time(), "action": act})
    if DRYRUN:
        return {"ok": True}
    r = subprocess.run([*SYSTEMCTL, act], capture_output=True, text=True, timeout=15)
    if r.returncode:
        raise Bad("system.not_allowed", 500, detail=r.stderr.strip()[:200])
    return {"ok": True}


def set_config(b):
    if motor("status").get("job"):
        raise Bad("motor.locked", 409)
    old = config.load(DATA)
    new = config.clean({**old, **b})
    store(config.path(DATA), new)
    motor("reload")                       # if it does not answer, it reads the file on its next start
    if new["model"] != old["model"]:      # the next upload starts with a format that fits
        last = os.path.join(DATA, "last.json")
        store(last, {**(read(last) or {}), "paper": config.model(new)["paper"]})
    return get_config()


def get_config():
    cfg = config.load(DATA)
    return {"ok": True, "config": cfg, "models": config.MODELS, "languages": config.LANGUAGES,
            "penLifts": config.PEN_LIFTS, "idleMinutes": config.IDLE_MINUTES, "machine": config.model(cfg)["size"],
            "version": VERSION, "saxi": saxi_installed()}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Zeichenknecht", ""
    timeout = 60

    def log_message(self, *a):
        pass

    def send(self, data, code=200, mime="application/json; charset=utf-8", cache="no-store"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1 << 20:
            self.close_connection = True
            raise Bad("error.too_much_data", 413)
        return json.loads(self.rfile.read(n) or b"{}")

    def go(self, method):
        try:
            host = re.sub(r":\d+$", "", (self.headers.get("Host") or "").lower())
            if not HOSTS.fullmatch(host) and host not in EXTRA_HOSTS:
                raise Bad("error.unknown_host", 403)
            if method != "GET" and self.headers.get("X-Zeichenknecht") != "1":
                self.close_connection = True      # protects against requests from foreign websites
                raise Bad("error.not_allowed", 403)
            u = urlsplit(self.path)
            self.route(method, [unquote(p) for p in u.path.strip("/").split("/")], parse_qs(u.query))
        except Bad as e:
            self.send({"ok": False, "error": e.message}, e.code)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except (KeyError, ValueError, TypeError, IndexError) as e:
            self.send({"ok": False, "error": msg("error.bad_request", detail=str(e))}, 400)
        except OSError as e:
            self.close_connection = True
            print("Error:", repr(e), flush=True)
            self.send({"ok": False, "error": msg("error.internal", detail=str(e.strerror))}, 500)

    do_GET = lambda self: self.go("GET")
    do_POST = lambda self: self.go("POST")
    do_PUT = lambda self: self.go("PUT")
    do_DELETE = lambda self: self.go("DELETE")

    def route(self, m, p, q):
        if p[0] != "api":
            name = "/".join(p) or "index.html"
            f = os.path.join(HERE, "static", name)
            if m != "GET" or not re.fullmatch(r"(locales/)?[\w-]+\.\w+", name) or not os.path.isfile(f):
                raise Bad("error.not_found", 404)
            with open(f, "rb") as h:
                return self.send(h.read(), mime=MIME.get(os.path.splitext(name)[1], "application/octet-stream"),
                                 cache="no-cache")
        r = (m, *p[1:])
        if r == ("GET", "status"):
            st = motor("status")
            j = st.get("job")
            if j:
                st["job"] = with_part(j["file"], j["plan"], j["layer"], j)
            return self.send({**st, "ok": True, "system": system(), "saxiPort": SAXI_PORT,
                              "saxi": "off" if st.get("connected") else saxi_state()})
        if r == ("GET", "config"):
            return self.send(get_config())
        if r == ("PUT", "config"):
            return self.send(set_config(self.body()))
        if r == ("GET", "files"):
            return self.send(listing())
        if r == ("POST", "files"):
            return self.upload(q["name"][0])
        if r == ("GET", "pens"):
            return self.send(pens())
        if r == ("PUT", "pens"):
            return self.send(set_pens(self.body()))
        if r == ("POST", "plot"):
            return self.send(start(self.body()))
        if r == ("POST", "pen"):
            b = self.body()
            k = {"show": b["show"]} if b.get("show") in ("up", "down") else {}
            return self.send(pen_cmd(b["id"], **k)[0])
        if r == ("POST", "cmd"):
            b = self.body()
            if b.get("cmd") in ("start", "setPen", "status", "reload"):
                raise Bad("error.not_allowed")
            return self.send(motor(**b))
        if r == ("POST", "saxi"):
            return self.send(saxi(self.body()))
        if r == ("POST", "system"):
            return self.send(power(self.body()))
        if p[1] == "files" and len(p) >= 3:
            d = folder(p[2])
            if m == "GET" and len(p) == 3:
                return self.send(detail(p[2]))
            if m == "DELETE" and len(p) == 3:
                job = motor("status").get("job")
                if job and job["file"] == p[2]:
                    raise Bad("file.plotting", 409)
                shutil.rmtree(d)
                try:
                    os.unlink(os.path.join(DATA, "progress", p[2] + ".json"))
                except FileNotFoundError:
                    pass
                motor("newSheet", file=p[2])
                return self.send({"ok": True})
            if m == "DELETE" and p[3:] == ["progress"]:
                job = motor("status").get("job")
                if job and job["file"] == p[2]:
                    raise Bad("file.plotting", 409)
                try:
                    os.unlink(os.path.join(DATA, "progress", p[2] + ".json"))
                except FileNotFoundError:
                    pass
                motor("newSheet", file=p[2])        # no cross and no correction on a new sheet
                return self.send(detail(p[2]))
            if m == "POST" and p[3:] == ["forget"]:       # these layers start again from the beginning, the sheet stays
                layers = {str(int(x)) for x in self.body()["layers"]}
                job = motor("status").get("job")
                if job and job["file"] == p[2]:
                    raise Bad("file.plotting", 409)
                f = os.path.join(DATA, "progress", p[2] + ".json")
                pr = read(f)
                if pr:
                    store(f, {**pr, "layers": {k: v for k, v in pr["layers"].items() if k not in layers}})
                return self.send(detail(p[2]))
            if m == "PUT" and p[3:] == ["settings"]:
                s = clean(self.body())
                store(os.path.join(d, "settings.json"), s)
                store(os.path.join(DATA, "last.json"), {k: v for k, v in s.items() if k != "areas"})
                return self.send(detail(p[2]))
            if m == "PUT" and p[3:] == ["ui"]:
                store(os.path.join(d, "ui.json"), self.body())
                return self.send({"ok": True})
            if m == "GET" and len(p) == 6 and p[3] == "plans" and re.fullmatch(r"[0-9a-f]{12}", p[4]) \
                    and p[5] == "thumb.png":
                try:
                    with open(os.path.join(d, "plans", p[4], p[5]), "rb") as h:
                        return self.send(h.read(), mime="image/png", cache="max-age=86400")
                except FileNotFoundError:
                    raise Bad("error.not_found", 404)
            if m == "GET" and len(p) == 6 and p[3] == "plans" and re.fullmatch(r"[0-9a-f]{12}", p[4]) \
                    and re.fullmatch(r"l\d+\.bin", p[5]):
                try:
                    with open(os.path.join(d, "plans", p[4], p[5]), "rb") as h:
                        return self.send(h.read(), mime="application/octet-stream", cache="max-age=86400")
                except FileNotFoundError:
                    raise Bad("error.not_found", 404)
        raise Bad("error.not_found", 404)

    def upload(self, name):
        n = int(self.headers.get("Content-Length") or 0)
        self.close_connection = True
        if n <= 0:
            raise Bad("file.empty")
        if n > MAX_UPLOAD:
            raise Bad("file.too_big", 413)
        if shutil.disk_usage(DATA).free < n * 6 + 200e6:
            raise Bad("file.no_space", 507)
        fid = secrets.token_hex(6)
        tmp = os.path.join(DATA, "upload-" + fid)
        os.makedirs(tmp)
        try:
            left = n
            with open(os.path.join(tmp, "original.svg"), "wb") as f:
                while left:
                    c = self.rfile.read(min(left, 1 << 18))
                    if not c:
                        raise Bad("file.interrupted")
                    f.write(c)
                    left -= len(c)
            with open(os.path.join(tmp, "original.svg"), "rb") as f:
                if b"<svg" not in f.read(1 << 20):
                    raise Bad("svg.not_svg")
            s = clean({**read(os.path.join(DATA, "last.json"), {}), "dx": 0, "dy": 0, "rotate": 0, "scale": 100,
                       "orient": "auto", "layerMode": "auto"})
            store(os.path.join(tmp, "settings.json"), s)
            store(os.path.join(tmp, "info.json"), {"name": os.path.basename(name)[:120], "size": n,
                                                    "added": time.time()})
            os.replace(tmp, os.path.join(FILES, fid))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        PLAN.ask(fid, plan_id(s))
        self.send({"ok": True, "id": fid})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, request, client_address):
        pass


if __name__ == "__main__":
    os.makedirs(FILES, exist_ok=True)
    os.makedirs(os.path.join(DATA, "progress"), exist_ok=True)
    for e in os.scandir(DATA):                     # leftovers of interrupted uploads
        if e.name.startswith("upload-"):
            shutil.rmtree(e.path, ignore_errors=True)
    PLAN = Planner()
    PLAN.start()
    try:
        srv = Server(("", PORT), Handler)
    except PermissionError:
        print(f"Port {PORT} is not allowed, using {FALLBACK_PORT} instead.", flush=True)
        PORT = FALLBACK_PORT
        srv = Server(("", PORT), Handler)
    print(f"Zeichenknecht {VERSION} is listening on port {PORT}", flush=True)
    srv.serve_forever()
